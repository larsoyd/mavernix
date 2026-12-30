#include "launcher-counts.hpp"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusError>
#include <QDBusReply>
#include <QDebug>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

#include <tuple>

namespace
{
// some programs send to this name alone, and others only once it is taken
const QString LAUNCHER_NAME = QStringLiteral("com.canonical.Unity");
const QString ENTRY_INTERFACE = QStringLiteral("com.canonical.Unity.LauncherEntry");
const QChar DOT(0x2022);

// "application://discord.desktop" to "discord"
QString program_of(const QString& address)
{
    QString program = address;
    if (program.startsWith(QLatin1String("application://")))
    {
        program = program.mid(int(qstrlen("application://")));
    }
    if (program.endsWith(QLatin1String(".desktop")))
    {
        program.chop(int(qstrlen(".desktop")));
    }
    return program;
}

// tells one login's bus from the next, whose connections get the same names again
QString bus_id()
{
    const QDBusReply<QString> id = QDBusConnection::sessionBus().interface()->call(QStringLiteral("GetId"));
    return id.isValid() ? id.value() : QString();
}
} // namespace

LauncherCounts::LauncherCounts(QObject* parent) : QObject(parent)
{
    auto bus = QDBusConnection::sessionBus();
    senders.setConnection(bus);
    senders.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
    connect(&senders, &QDBusServiceWatcher::serviceUnregistered, this, &LauncherCounts::forget);
    if (!bus.connect({}, {}, ENTRY_INTERFACE, QStringLiteral("Update"), this, SLOT(update(QString, QVariantMap))))
    {
        qWarning().noquote() << "Shell.Native: counts for dock icons go unheard:" << bus.lastError().message();
        return;
    }
    named = bus.registerService(LAUNCHER_NAME);
    if (!named)
    {
        qWarning().noquote() << "Shell.Native: could not take" << LAUNCHER_NAME << bus.lastError().message();
    }
}

LauncherCounts::~LauncherCounts()
{
    if (named)
    {
        QDBusConnection::sessionBus().unregisterService(LAUNCHER_NAME);
    }
}

bool LauncherCounts::Entry::operator==(const Entry& other) const
{
    return std::tie(sender, count, visible, urgent, told) ==
           std::tie(other.sender, other.count, other.visible, other.urgent, other.told);
}

int LauncherCounts::revision() const
{
    return changes;
}

QString LauncherCounts::keptIn() const
{
    return file;
}

void LauncherCounts::setKeptIn(const QString& path)
{
    if (path == file)
    {
        return;
    }
    file = path;
    takeBack();
    emit keptInChanged();
}

QStringList LauncherCounts::programs(int) const
{
    return entries.keys();
}

QString LauncherCounts::label(const QString& program, int) const
{
    const Entry entry = entries.value(program);
    if (entry.visible && entry.count > 0)
    {
        return QString::number(entry.count);
    }
    return entry.urgent ? QString(DOT) : QString();
}

bool LauncherCounts::tellsCounts(const QString& program, int) const
{
    return entries.value(program).told;
}

void LauncherCounts::update(const QString& address, const QVariantMap& properties)
{
    const QString program = program_of(address);
    const auto count = properties.constFind(QStringLiteral("count"));
    const auto visible = properties.constFind(QStringLiteral("count-visible"));
    const auto urgent = properties.constFind(QStringLiteral("urgent"));
    const bool tells = count != properties.cend() || visible != properties.cend();
    if (program.isEmpty() || (!tells && urgent == properties.cend()))
    {
        return;
    }
    const QString sender = message().service();
    const auto known = entries.constFind(program);
    // a program started anew has yet to say anything
    Entry entry;
    entry.sender = sender;
    if (known != entries.cend() && known->sender == sender)
    {
        entry = *known;
    }
    if (count != properties.cend())
    {
        entry.count = count->toLongLong();
    }
    if (visible != properties.cend())
    {
        entry.visible = visible->toBool();
    }
    if (urgent != properties.cend())
    {
        entry.urgent = urgent->toBool();
    }
    entry.told = entry.told || tells;
    if (known != entries.cend() && *known == entry)
    {
        return;
    }
    entries.insert(program, entry);
    if (!senders.watchedServices().contains(sender))
    {
        senders.addWatchedService(sender);
    }
    noteChange();
}

void LauncherCounts::forget(const QString& sender)
{
    senders.removeWatchedService(sender);
    if (entries.removeIf([&sender](auto entry) { return entry.value().sender == sender; }) > 0)
    {
        noteChange();
    }
}

void LauncherCounts::noteChange()
{
    keep();
    changes += 1;
    emit changed();
}

void LauncherCounts::keep() const
{
    if (file.isEmpty())
    {
        return;
    }
    QJsonArray counts;
    for (const auto& [program, entry] : entries.asKeyValueRange())
    {
        counts.append(QJsonObject{{"program", program}, {"sender", entry.sender}, {"count", entry.count},
            {"visible", entry.visible}, {"urgent", entry.urgent}, {"told", entry.told}});
    }
    // written in place, a new file here makes the shell read every desktop entry again
    QFile kept(file);
    if (!kept.open(QIODevice::WriteOnly | QIODevice::Truncate) ||
        kept.write(QJsonDocument(QJsonObject{{"bus", bus_id()}, {"counts", counts}}).toJson(QJsonDocument::Compact)) <
            0)
    {
        qWarning().noquote() << "Shell.Native: could not keep the dock counts in" << file << kept.errorString();
    }
}

void LauncherCounts::takeBack()
{
    QFile kept(file);
    if (file.isEmpty() || !kept.open(QIODevice::ReadOnly))
    {
        return;
    }
    const QJsonObject read = QJsonDocument::fromJson(kept.readAll()).object();
    const QString bus = bus_id();
    if (bus.isEmpty() || read.value("bus").toString() != bus)
    {
        return;
    }
    const auto* connections = QDBusConnection::sessionBus().interface();
    for (const QJsonValue& value : read.value("counts").toArray())
    {
        const QString program = value["program"].toString();
        const QString sender = value["sender"].toString();
        if (program.isEmpty() || entries.contains(program) || !connections->isServiceRegistered(sender))
        {
            continue;
        }
        entries.insert(program, {sender, value["count"].toInteger(), value["visible"].toBool(),
                                    value["urgent"].toBool(), value["told"].toBool()});
        senders.addWatchedService(sender);
    }
    changes += 1;
    emit changed();
}
