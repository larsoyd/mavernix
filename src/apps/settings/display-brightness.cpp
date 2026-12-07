#include "display-brightness.hpp"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDebug>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QLibrary>
#include <QMutex>
#include <QRegularExpression>
#include <QThread>

#include <cerrno>
#include <ddcutil_c_api.h>
#include <ddcutil_status_codes.h>

namespace
{
// ddcutil's own codes are zero or negative
constexpr int missing_library = 1;
constexpr int timed_out = 2;
constexpr int first_write_ms = 50;
// some monitors save every change to their own memory, so a drag writes at most twice a second
constexpr int ddc_spacing_ms = 500;
constexpr DDCA_Vcp_Feature_Code brightness_code = 0x10;

// ddcutil keeps one detection for the whole process
QMutex library_lock;
bool library_ready = false;
QHash<int, DDCA_Display_Ref> library_refs;

QByteArray contents(const QString& path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

bool builtIn(const QString& name)
{
    return name.startsWith("eDP-") || name.startsWith("LVDS-") || name.startsWith("DSI-");
}
}

struct DdcWorker::Api
{
    QLibrary file;
    decltype(&ddca_init2) init = nullptr;
    decltype(&ddca_enable_verify) enable_verify = nullptr;
    decltype(&ddca_redetect_displays) redetect = nullptr;
    decltype(&ddca_get_display_info_list2) list = nullptr;
    decltype(&ddca_free_display_info_list) free_list = nullptr;
    decltype(&ddca_get_display_info2) info = nullptr;
    decltype(&ddca_free_display_info2) free_info = nullptr;
    decltype(&ddca_open_display2) open = nullptr;
    decltype(&ddca_close_display) close = nullptr;
    decltype(&ddca_get_non_table_vcp_value) get = nullptr;
    decltype(&ddca_set_non_table_vcp_value) set = nullptr;
};

DdcWorker::DdcWorker(const QString& library) : path(library) {}

DdcWorker::~DdcWorker() = default;

bool DdcWorker::load()
{
    auto loaded = std::make_unique<Api>();
    loaded->file.setFileName(path);
    if (!loaded->file.load())
    {
        qWarning().noquote() << "[brightness] library=" << path << "error=" << loaded->file.errorString();
        return false;
    }
    bool ok = true;
    const auto resolve = [&](auto& function, const char* name) {
        function = reinterpret_cast<std::remove_reference_t<decltype(function)>>(loaded->file.resolve(name));
        if (function == nullptr)
        {
            qWarning().noquote() << "[brightness] library=" << path << "missing=" << name;
            ok = false;
        }
    };
    resolve(loaded->init, "ddca_init2");
    resolve(loaded->enable_verify, "ddca_enable_verify");
    resolve(loaded->redetect, "ddca_redetect_displays");
    resolve(loaded->list, "ddca_get_display_info_list2");
    resolve(loaded->free_list, "ddca_free_display_info_list");
    resolve(loaded->info, "ddca_get_display_info2");
    resolve(loaded->free_info, "ddca_free_display_info2");
    resolve(loaded->open, "ddca_open_display2");
    resolve(loaded->close, "ddca_close_display");
    resolve(loaded->get, "ddca_get_non_table_vcp_value");
    resolve(loaded->set, "ddca_set_non_table_vcp_value");
    if (!ok)
        return false;
    // per thread in ddcutil, and the pane reads back once a drag settles
    loaded->enable_verify(false);
    api = std::move(loaded);
    return true;
}

void DdcWorker::run(const DdcJob& job)
{
    DdcResult result;
    result.id = job.id;
    if (!api && !load())
    {
        result.status = missing_library;
        emit done(result);
        return;
    }
    QMutexLocker locked(&library_lock);
    switch (job.kind)
    {
    case DdcJob::Detect:
    case DdcJob::Redetect:
        result.status = detect(job.kind == DdcJob::Redetect, result.displays);
        break;
    case DdcJob::Read:
        result.status = read(job.bus, result.current, result.maximum);
        break;
    case DdcJob::Write:
        result.status = write(job.bus, job.value);
        break;
    }
    emit done(result);
}

int DdcWorker::detect(bool again, QList<DdcDisplay>& displays)
{
    int status = DDCRC_OK;
    if (!library_ready)
        status = api->init(nullptr, DDCA_SYSLOG_NEVER, DDCA_INIT_OPTIONS_DISABLE_CONFIG_FILE, nullptr);
    else if (again)
        status = api->redetect();
    if (status != DDCRC_OK)
        return status;
    library_ready = true;
    library_refs.clear();
    DDCA_Display_Info_List* list = nullptr;
    if ((status = api->list(true, &list)) != DDCRC_OK)
        return status;
    for (int i = 0; i < list->ct; ++i)
    {
        const DDCA_Display_Info& info = list->info[i];
        if (info.path.io_mode != DDCA_IO_I2C)
            continue;
        DdcDisplay display;
        display.supported = info.dispno > 0;
        display.bus = info.path.path.i2c_busno;
        display.edid = QByteArray(reinterpret_cast<const char*>(info.edid_bytes), sizeof info.edid_bytes);
        DDCA_Display_Info2* more = nullptr;
        if (api->info(info.dref, &more) == DDCRC_OK && more != nullptr)
        {
            display.connector = QString::fromUtf8(more->drm_card_connector);
            api->free_info(more);
        }
        library_refs.insert(display.bus, info.dref);
        displays.append(display);
    }
    api->free_list(list);
    return DDCRC_OK;
}

int DdcWorker::read(int bus, int& current, int& maximum)
{
    DDCA_Display_Handle handle = nullptr;
    int status = library_refs.contains(bus) ? api->open(library_refs.value(bus), true, &handle) : DDCRC_INVALID_DISPLAY;
    if (status != DDCRC_OK)
        return status;
    DDCA_Non_Table_Vcp_Value value{};
    status = api->get(handle, brightness_code, &value);
    api->close(handle);
    current = value.sh << 8 | value.sl;
    maximum = value.mh << 8 | value.ml;
    return status;
}

int DdcWorker::write(int bus, int value)
{
    DDCA_Display_Handle handle = nullptr;
    int status = library_refs.contains(bus) ? api->open(library_refs.value(bus), true, &handle) : DDCRC_INVALID_DISPLAY;
    if (status != DDCRC_OK)
        return status;
    status = api->set(handle, brightness_code, value >> 8 & 0xff, value & 0xff);
    api->close(handle);
    return status;
}

DisplayBrightness::DisplayBrightness(QObject* parent) : DisplayBrightness(Options{}, parent) {}

DisplayBrightness::DisplayBrightness(const Options& options, QObject* parent) : QObject(parent), options(options)
{
    pace.setSingleShot(true);
    connect(&pace, &QTimer::timeout, this, &DisplayBrightness::send);
}

DisplayBrightness::~DisplayBrightness()
{
    if (thread == nullptr)
        return;
    disconnect(worker, nullptr, this, nullptr);
    thread->quit();
    if (thread->wait(options.timeout))
        delete thread;
    else
        qWarning() << "[brightness] worker still busy at exit, left running";
}

void DisplayBrightness::select(const QString& name)
{
    ++generation;
    screen = name;
    pace.stop();
    wanted = expected = confirmed = -1;
    status = Checking;
    identify();
    emit changed();
}

void DisplayBrightness::retry()
{
    detected = false;
    redetect = true;
    select(screen);
}

void DisplayBrightness::fail(State state, int code)
{
    status = state;
    wanted = expected = -1;
    pace.stop();
    qWarning().nospace() << "[brightness] screen=" << screen << " state=" << int(state) << " code=" << code;
    emit changed();
}

void DisplayBrightness::failWith(int code)
{
    if (code == missing_library)
        return fail(MissingTool, code);
    if (code == -EACCES || code == -EPERM)
        return fail(PermissionDenied, code);
    if (code == DDCRC_REPORTED_UNSUPPORTED || code == DDCRC_DETERMINED_UNSUPPORTED)
        return fail(Unsupported, code);
    fail(Unavailable, code);
}

void DisplayBrightness::identify()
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
    if (edid.size() < 128)
        return fail(Unavailable);
    detected ? match(false) : detect(redetect);
}

void DisplayBrightness::detect(bool again)
{
    const quint64 started = generation;
    run({again ? DdcJob::Redetect : DdcJob::Detect}, [this, started](const DdcResult& result) {
        known.clear();
        found = result.displays;
        detected = result.status == DDCRC_OK;
        if (detected)
            redetect = false;
        if (started == generation)
            detected ? match(true) : failWith(result.status);
        if (detected)
            readAhead();
    });
}

void DisplayBrightness::match(bool fresh)
{
    const QRegularExpression busName(QStringLiteral("/i2c-(\\d+)$"));
    const auto linked = busName.match(ddc_link);
    const int linkedBus = linked.hasMatch() ? linked.captured(1).toInt() : -1;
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
    if (identical == 0 && !fresh)
        return detect(true);
    if (matches.size() > 1 || (linkedBus < 0 && identical > 1))
        return fail(Ambiguous);
    if (matches.isEmpty())
        return fail(Unsupported);
    bus = matches.first();
    if (known.contains(bus))
    {
        const auto [current, largest] = known.value(bus);
        maximum = largest;
        confirmed = percentOf(current, largest);
        status = Ready;
        emit changed();
    }
    read();
}

void DisplayBrightness::readAhead()
{
    for (const auto& display : std::as_const(found))
    {
        if (!display.supported || display.bus == bus || known.contains(display.bus))
            continue;
        const int ahead = display.bus;
        run({DdcJob::Read, 0, ahead}, [this, ahead](const DdcResult& result) {
            if (result.status == DDCRC_OK && percentOf(result.current, result.maximum) >= 0)
                known.insert(ahead, {result.current, result.maximum});
        });
    }
}

bool DisplayBrightness::attached() const
{
    return !connector.isEmpty() && contents(connector + "/status").trimmed() == "connected"
        && contents(connector + "/edid") == edid
        && QFileInfo(connector + "/ddc").canonicalFilePath() == ddc_link;
}

int DisplayBrightness::raw(int percent) const
{
    return qMax(1, qRound(maximum * percent / 100.0));
}

int DisplayBrightness::percentOf(int current, int largest) const
{
    if (largest <= 0 || current < 0 || current > largest)
        return -1;
    return qRound(100.0 * current / largest);
}

void DisplayBrightness::read()
{
    if (!attached())
        return fail(Unavailable);
    if (!backlight.isEmpty())
    {
        bool currentOk, largestOk;
        const int current = contents(backlight + "/brightness").trimmed().toInt(&currentOk);
        const int largest = contents(backlight + "/max_brightness").trimmed().toInt(&largestOk);
        if (!currentOk || !largestOk || percentOf(current, largest) < 0)
            return fail(Unavailable);
        maximum = largest;
        confirmed = percentOf(current, largest);
        status = Ready;
        emit changed();
        return;
    }
    const quint64 started = generation;
    const int from = bus;
    run({DdcJob::Read, 0, from}, [this, started, from](const DdcResult& result) {
        const int percent = percentOf(result.current, result.maximum);
        if (result.status == DDCRC_OK && percent >= 0)
            known.insert(from, {result.current, result.maximum});
        if (started != generation)
            return;
        if (result.status != DDCRC_OK)
            return failWith(result.status);
        if (percent < 0)
            return fail(Unavailable);
        maximum = result.maximum;
        confirmed = percent;
        status = Ready;
        emit changed();
    });
}

void DisplayBrightness::setPercent(int percent)
{
    if (status != Ready)
        return;
    wanted = qBound(5, percent, 100);
    if (!writing && !pace.isActive())
        pace.start(first_write_ms);
}

void DisplayBrightness::send()
{
    if (writing || status != Ready)
        return;
    if (wanted < 0)
        return verify();
    if (!attached())
        return fail(Unavailable);
    const int percent = std::exchange(wanted, -1);
    const int value = raw(percent);
    const quint64 started = generation;
    writing = true;
    if (backlight.isEmpty())
    {
        run({DdcJob::Write, 0, bus, value}, [this, started, percent, value](const DdcResult& result) {
            wrote(started, percent, value, result.status);
        });
        return;
    }
    QDBusMessage message = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.login1"),
        QStringLiteral("/org/freedesktop/login1/session/auto"), QStringLiteral("org.freedesktop.login1.Session"),
        QStringLiteral("SetBrightness"));
    message << QStringLiteral("backlight") << QFileInfo(backlight).fileName() << uint(value);
    auto* watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(message, options.timeout), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, started, percent, value](QDBusPendingCallWatcher* watcher) {
        const QDBusPendingReply<> reply = *watcher;
        watcher->deleteLater();
        wrote(started, percent, value, !reply.isError() ? DDCRC_OK
            : reply.error().type() == QDBusError::AccessDenied ? -EACCES : DDCRC_OTHER);
    });
}

void DisplayBrightness::wrote(quint64 started, int percent, int value, int code)
{
    writing = false;
    if (started != generation)
    {
        if (wanted >= 0 && !pace.isActive())
            pace.start(first_write_ms);
        return;
    }
    if (code != DDCRC_OK)
        return failWith(code);
    if (backlight.isEmpty())
        known.insert(bus, {value, maximum});
    expected = value;
    confirmed = percent;
    pace.start(backlight.isEmpty() ? ddc_spacing_ms : 0);
    emit changed();
}

void DisplayBrightness::verify()
{
    if (expected < 0)
        return;
    const int target = std::exchange(expected, -1);
    if (!attached())
        return fail(Unavailable);
    if (!backlight.isEmpty())
    {
        bool currentOk, largestOk;
        const int current = contents(backlight + "/brightness").trimmed().toInt(&currentOk);
        const int largest = contents(backlight + "/max_brightness").trimmed().toInt(&largestOk);
        return confirm(target, currentOk ? current : -1, largestOk ? largest : 0);
    }
    const quint64 started = generation;
    verifying = true;
    run({DdcJob::Read, 0, bus}, [this, started, target](const DdcResult& result) {
        verifying = false;
        if (started != generation)
            return;
        if (result.status != DDCRC_OK)
            return failWith(result.status);
        confirm(target, result.current, result.maximum);
    });
}

void DisplayBrightness::confirm(int target, int current, int largest)
{
    const int percent = percentOf(current, largest);
    if (percent < 0)
        return fail(Unavailable);
    if (backlight.isEmpty())
        known.insert(bus, {current, largest});
    maximum = largest;
    confirmed = percent;
    if (current != target)
        return fail(Unavailable);
    emit changed();
}

void DisplayBrightness::run(DdcJob job, std::function<void(const DdcResult&)> done)
{
    if (thread == nullptr)
    {
        thread = new QThread;
        worker = new DdcWorker(options.library);
        worker->moveToThread(thread);
        connect(thread, &QThread::finished, worker, &QObject::deleteLater);
        connect(this, &DisplayBrightness::requested, worker, &DdcWorker::run);
        connect(worker, &DdcWorker::done, this, &DisplayBrightness::finished);
        thread->start();
    }
    job.id = ++next_job;
    waiting.insert(job.id, std::move(done));
    QTimer::singleShot(options.timeout, this, [this, id = job.id]() {
        if (!waiting.contains(id))
            return;
        qWarning() << "[brightness] timeout job=" << id << "after_ms=" << options.timeout;
        abandon();
    });
    emit requested(job);
}

void DisplayBrightness::finished(const DdcResult& result)
{
    if (const auto done = waiting.take(result.id))
        done(result);
}

void DisplayBrightness::abandon()
{
    // a call that never returns keeps its thread, later jobs get a fresh one
    disconnect(this, &DisplayBrightness::requested, worker, nullptr);
    disconnect(worker, nullptr, this, nullptr);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->quit();
    thread = nullptr;
    worker = nullptr;
    const auto stranded = std::exchange(waiting, {});
    for (auto it = stranded.cbegin(); it != stranded.cend(); ++it)
    {
        DdcResult result;
        result.id = it.key();
        result.status = timed_out;
        it.value()(result);
    }
}
