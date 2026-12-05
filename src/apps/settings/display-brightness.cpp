#include "display-brightness.hpp"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QRegularExpression>
#include <QStandardPaths>
#include <QDebug>

static QByteArray contents(const QString& path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

static bool builtIn(const QString& name)
{
    return name.startsWith("eDP-") || name.startsWith("LVDS-") || name.startsWith("DSI-");
}

struct DdcDisplay
{
    bool supported = false;
    int bus = -1;
    QString connector;
    QByteArray edid;
};

static QList<DdcDisplay> displays(const QByteArray& output)
{
    QList<DdcDisplay> found;
    const QRegularExpression bus(QStringLiteral("^I2C bus:\\s*/dev/i2c-(\\d+)$"));
    const QRegularExpression connector(QStringLiteral("^DRM[ _]connector:\\s*(\\S+)$"));
    const QRegularExpression bytes(QStringLiteral("^\\+([0-9a-fA-F]{4})\\s+((?:[0-9a-fA-F]{2} ){15}[0-9a-fA-F]{2})(?:\\s|$)"));
    for (const auto& raw : output.split('\n'))
    {
        const QString line = QString::fromUtf8(raw).trimmed();
        if (line.startsWith("Display ") || line.startsWith("Invalid display") || line.startsWith("Phantom display"))
        {
            found.append(DdcDisplay{});
            found.last().supported = line.startsWith("Display ");
        }
        if (found.isEmpty())
            continue;
        auto match = bus.match(line);
        if (match.hasMatch())
            found.last().bus = match.captured(1).toInt();
        match = connector.match(line);
        if (match.hasMatch())
            found.last().connector = match.captured(1);
        match = bytes.match(line);
        if (match.hasMatch() && match.captured(1).toInt(nullptr, 16) == found.last().edid.size())
            found.last().edid += QByteArray::fromHex(match.captured(2).toLatin1());
    }
    return found;
}

DisplayBrightness::DisplayBrightness(QObject* parent) : DisplayBrightness(Options{}, parent) {}

DisplayBrightness::DisplayBrightness(const Options& options, QObject* parent) : QObject(parent), options(options)
{
    delay.setSingleShot(true);
    delay.setInterval(50);
    connect(&delay, &QTimer::timeout, this, &DisplayBrightness::apply);
}

void DisplayBrightness::select(const QString& name)
{
    ++generation;
    screen = name;
    delay.stop();
    wanted = expected = confirmed = -1;
    status = Checking;
    emit changed();
    if (!busy)
        discover();
}

void DisplayBrightness::fail(State state)
{
    status = state;
    wanted = expected = -1;
    delay.stop();
    qWarning().nospace() << "[brightness] screen=" << screen << " state=" << int(state);
    emit changed();
}

void DisplayBrightness::discover()
{
    connector.clear();
    ddc_link.clear();
    backlight.clear();
    edid.clear();
    bus = -1;
    const QDir drm(options.sys + "/class/drm");
    for (const auto& name : drm.entryList(QDir::Dirs | QDir::NoDotAndDotDot))
    {
        if (!name.endsWith('-' + screen) || contents(drm.filePath(name) + "/status").trimmed() != "connected")
            continue;
        if (!connector.isEmpty())
            return fail(Ambiguous);
        connector = drm.filePath(name);
    }
    if (connector.isEmpty())
        return fail(Unsupported);
    edid = contents(connector + "/edid");
    ddc_link = QFileInfo(connector + "/ddc").canonicalFilePath();
    if (builtIn(screen))
    {
        const QDir lights(options.sys + "/class/backlight");
        const QStringList names = lights.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
        QStringList matches;
        const QString panel = QFileInfo(connector).canonicalFilePath();
        for (const auto& name : names)
        {
            const QString device = QFileInfo(lights.filePath(name) + "/device").canonicalFilePath();
            if (!device.isEmpty() && device == panel)
                matches.append(name);
        }
        if (matches.isEmpty() && names.size() == 1)
        {
            int panels = 0;
            for (const auto& name : drm.entryList(QDir::Dirs | QDir::NoDotAndDotDot))
                if (builtIn(name.mid(name.indexOf('-') + 1)) && contents(drm.filePath(name) + "/status").trimmed() == "connected")
                    ++panels;
            if (panels == 1)
                matches = names;
        }
        if (matches.size() != 1)
            return fail(matches.isEmpty() ? Unsupported : Ambiguous);
        backlight = lights.filePath(matches.first());
        return read();
    }
    if (QStandardPaths::findExecutable(options.program).isEmpty())
        return fail(MissingTool);
    if (edid.size() < 128)
        return fail(Unavailable);

    command({"detect", "--verbose"}, [this](bool ok, const QByteArray& output) {
        if (!ok)
            return;
        const auto found = displays(output);
        const QRegularExpression busName(QStringLiteral("/i2c-(\\d+)$"));
        const auto match = busName.match(ddc_link);
        const int linkedBus = match.hasMatch() ? match.captured(1).toInt() : -1;
        QList<int> matches;
        int identical = 0;
        for (const auto& display : found)
        {
            if (display.edid.left(128) != edid.left(128) || display.bus < 0)
                continue;
            ++identical;
            if (!display.supported)
                continue;
            if (linkedBus >= 0 ? display.bus == linkedBus
                               : (display.connector.isEmpty() || display.connector == QFileInfo(connector).fileName()))
                matches.append(display.bus);
        }
        if (matches.size() > 1 || (linkedBus < 0 && identical > 1))
            return fail(Ambiguous);
        if (matches.isEmpty())
            return fail(Unsupported);
        bus = matches.first();
        read();
    });
}

bool DisplayBrightness::attached() const
{
    return !connector.isEmpty() && contents(connector + "/status").trimmed() == "connected"
        && contents(connector + "/edid") == edid
        && QFileInfo(connector + "/ddc").canonicalFilePath() == ddc_link;
}

void DisplayBrightness::command(const QStringList& arguments, std::function<void(bool, const QByteArray&)> done)
{
    if (!attached())
        return fail(Unavailable);
    busy = true;
    const quint64 started = generation;
    auto* process = new QProcess(this);
    auto* timer = new QTimer(process);
    timer->setSingleShot(true);
    auto environment = QProcessEnvironment::systemEnvironment();
    environment.insert("LC_ALL", "C");
    process->setProcessEnvironment(environment);
    process->setStandardInputFile(QProcess::nullDevice());
    connect(timer, &QTimer::timeout, process, [process]() {
        qWarning() << "[brightness] timeout pid=" << process->processId();
        process->kill();
    });
    const auto finish = [this, process, timer, started, done](bool ok) {
        if (process->property("finished").toBool())
            return;
        process->setProperty("finished", true);
        timer->stop();
        const QByteArray output = process->readAllStandardOutput();
        const QByteArray error = process->readAllStandardError().toLower();
        process->deleteLater();
        busy = false;
        if (started != generation)
            return discover();
        if (!attached())
            return fail(Unavailable);
        if (!ok)
        {
            if (error.contains("permission denied") || error.contains("operation not permitted"))
                fail(PermissionDenied);
            else if (error.contains("unsupported") || error.contains("not supported"))
                fail(Unsupported);
            else
                fail(Unavailable);
        }
        done(ok, output);
    };
    connect(process, &QProcess::finished, this, [finish](int code, QProcess::ExitStatus status) {
        finish(code == 0 && status == QProcess::NormalExit);
    });
    connect(process, &QProcess::errorOccurred, this, [finish](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart)
            finish(false);
    });
    process->start(options.program, arguments + QStringList{"--noconfig"});
    timer->start(options.timeout);
}

void DisplayBrightness::read()
{
    if (!attached())
        return fail(Unavailable);
    const auto accept = [this](int current, int largest) {
        if (largest <= 0 || current < 0 || current > largest)
            return fail(Unavailable);
        maximum = largest;
        confirmed = qRound(100.0 * current / maximum);
        const bool mismatch = expected >= 0 && expected != current;
        expected = -1;
        if (mismatch)
            return fail(Unavailable);
        status = Ready;
        if (wanted >= 0)
            apply();
        emit changed();
    };
    if (!backlight.isEmpty())
    {
        bool currentOk, maxOk;
        const int current = contents(backlight + "/brightness").trimmed().toInt(&currentOk);
        const int largest = contents(backlight + "/max_brightness").trimmed().toInt(&maxOk);
        return accept(currentOk ? current : -1, maxOk ? largest : 0);
    }
    command({"getvcp", "10", "--brief", "--bus", QString::number(bus)},
        [this, accept](bool ok, const QByteArray& output) {
            if (!ok)
                return;
            const QRegularExpression value(QStringLiteral("^VCP 10 C (\\d+) (\\d+)$"));
            const auto match = value.match(QString::fromUtf8(output).trimmed());
            if (!match.hasMatch())
                return fail(Unavailable);
            bool currentOk, maxOk;
            const int current = match.captured(1).toInt(&currentOk);
            const int largest = match.captured(2).toInt(&maxOk);
            accept(currentOk ? current : -1, maxOk ? largest : 0);
        });
}

void DisplayBrightness::setPercent(int percent)
{
    if (status != Ready)
        return;
    wanted = qBound(5, percent, 100);
    if (!delay.isActive())
        delay.start();
}

void DisplayBrightness::flush()
{
    delay.stop();
    apply();
}

void DisplayBrightness::apply()
{
    if (busy || wanted < 0 || status != Ready)
        return;
    if (!attached())
        return fail(Unavailable);
    const int value = qMax(1, qRound(maximum * wanted / 100.0));
    wanted = -1;
    expected = value;
    if (backlight.isEmpty())
    {
        command({"setvcp", "10", QString::number(value), "--bus", QString::number(bus), "--noverify"},
            [this](bool ok, const QByteArray&) { if (ok) read(); });
        return;
    }
    QDBusMessage message = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.login1"),
        QStringLiteral("/org/freedesktop/login1/session/auto"), QStringLiteral("org.freedesktop.login1.Session"),
        QStringLiteral("SetBrightness"));
    message << QStringLiteral("backlight") << QFileInfo(backlight).fileName() << uint(value);
    busy = true;
    const quint64 started = generation;
    auto* watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(message, options.timeout), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, started](QDBusPendingCallWatcher* watcher) {
        const QDBusPendingReply<> reply = *watcher;
        watcher->deleteLater();
        busy = false;
        if (started != generation)
            return discover();
        if (reply.isError())
            return fail(reply.error().type() == QDBusError::AccessDenied ? PermissionDenied : Unavailable);
        read();
    });
}
