#include "program-life.hpp"

#include <QDBusArgument>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDebug>
#include <QFile>
#include <QTimer>

#include <csignal>
#include <sys/pidfd.h>
#include <unistd.h>

#include "game-facts.hpp"
#include "program-names.hpp"

static const QString BUS_NAME = QStringLiteral("mavernix-program-life");
static const QString MANAGER = QStringLiteral("org.freedesktop.systemd1");
static const QString MANAGER_PATH = QStringLiteral("/org/freedesktop/systemd1");
static const QString MANAGER_INTERFACE = QStringLiteral("org.freedesktop.systemd1.Manager");
static const QString TRAY = QStringLiteral("org.kde.StatusNotifierWatcher");
static const QString TRAY_PATH = QStringLiteral("/StatusNotifierWatcher");
static const QString PROPERTIES = QStringLiteral("org.freedesktop.DBus.Properties");

// calls back with the answer, unless it is an error or the asker is gone
template <typename Then> static void ask(const QDBusConnection& bus, QObject* asker, const QDBusMessage& question, Then then)
{
    auto* watcher = new QDBusPendingCallWatcher(bus.asyncCall(question), asker);
    QObject::connect(watcher, &QDBusPendingCallWatcher::finished, asker, [then](QDBusPendingCallWatcher* finished) {
        finished->deleteLater();
        const QDBusMessage answer = finished->reply();
        if (answer.type() == QDBusMessage::ReplyMessage)
        {
            then(answer.arguments());
        }
    });
}

static QDBusMessage value_of(const QString& service, const QString& path, const QString& interface, const QString& name)
{
    QDBusMessage question = QDBusMessage::createMethodCall(service, path, PROPERTIES, QStringLiteral("Get"));
    question << interface << name;
    return question;
}

// a connection of its own, as the shell itself keeps the tray and would be asking itself
ProgramLife::ProgramLife(QObject* parent)
    : QObject(parent), bus(QDBusConnection::connectToBus(QDBusConnection::SessionBus, BUS_NAME)),
      services(QString(), bus, QDBusServiceWatcher::WatchForRegistration)
{
    bus.connect(MANAGER, MANAGER_PATH, MANAGER_INTERFACE, QStringLiteral("UnitNew"), this, SLOT(unitCame(QString, QDBusObjectPath)));
    bus.connect(MANAGER, MANAGER_PATH, MANAGER_INTERFACE, QStringLiteral("UnitRemoved"), this, SLOT(drop(QString)));
    bus.connect(TRAY, TRAY_PATH, TRAY, QStringLiteral("StatusNotifierItemRegistered"), this, SLOT(itemCame(QString)));
    bus.connect(TRAY, TRAY_PATH, TRAY, QStringLiteral("StatusNotifierItemUnregistered"), this, SLOT(drop(QString)));
    connect(&services, &QDBusServiceWatcher::serviceRegistered, this, &ProgramLife::listItems);
    services.addWatchedService(TRAY);
    listUnits();
    listItems();
}

ProgramLife::~ProgramLife()
{
    for (const QString& key : programs.keys())
    {
        drop(key);
    }
    QDBusConnection::disconnectFromBus(BUS_NAME);
}

void ProgramLife::listUnits()
{
    // without this the manager tells of no unit
    bus.asyncCall(QDBusMessage::createMethodCall(MANAGER, MANAGER_PATH, MANAGER_INTERFACE, QStringLiteral("Subscribe")));
    QDBusMessage question =
        QDBusMessage::createMethodCall(MANAGER, MANAGER_PATH, MANAGER_INTERFACE, QStringLiteral("ListUnitsByPatterns"));
    question << QStringList{QStringLiteral("active")} << QStringList{QStringLiteral("app-*.service"), QStringLiteral("app-*.scope")};
    ask(bus, this, question, [this](const QVariantList& answer) {
        const QDBusArgument units = answer.value(0).value<QDBusArgument>();
        units.beginArray();
        while (!units.atEnd())
        {
            QString name, description, loaded, active, sub, following, jobType;
            QDBusObjectPath path, jobPath;
            uint job = 0;
            units.beginStructure();
            units >> name >> description >> loaded >> active >> sub >> following >> path >> job >> jobType >> jobPath;
            units.endStructure();
            unitCame(name, path);
        }
        units.endArray();
    });
}

void ProgramLife::unitCame(const QString& name, const QDBusObjectPath& path)
{
    if (!name.startsWith(QLatin1String("app-")))
    {
        return;
    }
    if (name.endsWith(QLatin1String(".service")))
    {
        askForProcess(name, path.path(), 3);
    }
    // what a program leaves behind keeps its scope, so only the process it is named after counts
    else if (const int pid = program_names::first_process(name); pid > 0)
    {
        hold(name, pid, game_facts::entryIdsOfCgroup("0::/" + name.toUtf8()), {});
    }
}

void ProgramLife::askForProcess(const QString& unit, const QString& path, int triesLeft)
{
    const QDBusMessage question =
        value_of(MANAGER, path, QStringLiteral("org.freedesktop.systemd1.Service"), QStringLiteral("MainPID"));
    ask(bus, this, question, [=, this](const QVariantList& answer) {
        const int pid = answer.value(0).value<QDBusVariant>().variant().toInt();
        if (pid > 0)
        {
            hold(unit, pid, game_facts::entryIdsOfCgroup("0::/" + unit.toUtf8()), {});
        }
        // a new unit is told of before its program runs
        else if (triesLeft > 0)
        {
            QTimer::singleShot(500, this, [=, this] { askForProcess(unit, path, triesLeft - 1); });
        }
    });
}

void ProgramLife::listItems()
{
    ask(bus, this, value_of(TRAY, TRAY_PATH, TRAY, QStringLiteral("RegisteredStatusNotifierItems")), [this](const QVariantList& answer) {
        for (const QString& item : answer.value(0).value<QDBusVariant>().variant().toStringList())
        {
            itemCame(item);
        }
    });
}

void ProgramLife::itemCame(const QString& item)
{
    // ":1.36/StatusNotifierItem", or the connection alone
    const qsizetype slash = item.indexOf('/');
    const QString service = slash < 0 ? item : item.left(slash);
    const QString path = slash < 0 ? QStringLiteral("/StatusNotifierItem") : item.mid(slash);
    QDBusMessage whose = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.DBus"), QStringLiteral("/org/freedesktop/DBus"),
        QStringLiteral("org.freedesktop.DBus"), QStringLiteral("GetConnectionUnixProcessID"));
    whose << service;
    ask(bus, this, whose, [=, this](const QVariantList& process) {
        const int pid = process.value(0).toInt();
        QDBusMessage all = QDBusMessage::createMethodCall(service, path, PROPERTIES, QStringLiteral("GetAll"));
        all << QStringLiteral("org.kde.StatusNotifierItem");
        ask(bus, this, all, [=, this](const QVariantList& answer) {
            const QVariantMap told = qdbus_cast<QVariantMap>(answer.value(0));
            const QString menu = told.value(QStringLiteral("Menu")).value<QDBusObjectPath>().path();
            QFile group(QStringLiteral("/proc/%1/cgroup").arg(pid));
            QFile program(QStringLiteral("/proc/%1/comm").arg(pid));
            QStringList names{told.value(QStringLiteral("Id")).toString()};
            if (group.open(QIODevice::ReadOnly))
            {
                names += game_facts::entryIdsOfCgroup(group.readAll());
            }
            if (program.open(QIODevice::ReadOnly))
            {
                const QString own = QString::fromUtf8(program.readAll()).trimmed();
                names += game_facts::isInterpreter(own) ? QString() : own;
            }
            hold(item, pid, names, menu.size() > 1 ? QVariantMap{{"service", service}, {"path", menu}} : QVariantMap{});
        });
    });
}

void ProgramLife::hold(const QString& key, int pid, const QStringList& names, const QVariantMap& menu)
{
    const int handle = pidfd_open(pid, 0);
    if (handle < 0 || programs.contains(key))
    {
        if (handle >= 0)
        {
            close(handle);
        }
        return;
    }
    // readable once the process has ended
    auto ended = std::make_shared<QSocketNotifier>(handle, QSocketNotifier::Read);
    connect(ended.get(), &QSocketNotifier::activated, this, [this, key] { drop(key); }, Qt::QueuedConnection);
    programs.insert(key, {pid, names, menu, handle, ended});
    changes += 1;
    emit changed();
}

void ProgramLife::drop(const QString& key)
{
    const auto found = programs.constFind(key);
    if (found == programs.cend())
    {
        return;
    }
    const Running gone = *found;
    programs.erase(found);
    gone.ended->setEnabled(false);
    close(gone.handle);
    changes += 1;
    emit changed();
}

QVariantList ProgramLife::find(const QString& entryId, const QString& windowClass, int) const
{
    QMap<int, QVariantMap> menus;
    for (const Running& program : programs)
    {
        const bool wanted = std::any_of(program.names.cbegin(), program.names.cend(),
            [&](const QString& name) { return program_names::is_program(name, entryId, windowClass); });
        if (wanted && (!menus.contains(program.pid) || !program.menu.isEmpty()))
        {
            menus.insert(program.pid, program.menu);
        }
    }
    QVariantList found;
    for (const auto& [pid, menu] : menus.asKeyValueRange())
    {
        found.append(QVariantMap{{QStringLiteral("pid"), pid}, {QStringLiteral("menu"), menu}});
    }
    return found;
}

bool ProgramLife::end(int pid)
{
    for (const Running& program : std::as_const(programs))
    {
        if (program.pid == pid)
        {
            const bool sent = pidfd_send_signal(program.handle, SIGTERM, nullptr, 0) == 0;
            qInfo().noquote() << "[life] end pid=" + QString::number(pid) + " result=" + (sent ? "ok" : "failed");
            return sent;
        }
    }
    return false;
}
