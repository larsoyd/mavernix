#include <QDBusConnection>
#include <QDBusContext>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusObjectPath>
#include <QProcess>
#include <QtTest>

#include <memory>

#include "program-life.hpp"
#include "program-names.hpp"

struct Unit
{
    QString name, description, loaded, active, sub, following;
    QDBusObjectPath path;
    uint job = 0;
    QString jobType;
    QDBusObjectPath jobPath{"/"};
};
Q_DECLARE_METATYPE(Unit)
Q_DECLARE_METATYPE(QList<Unit>)

QDBusArgument& operator<<(QDBusArgument& out, const Unit& unit)
{
    out.beginStructure();
    out << unit.name << unit.description << unit.loaded << unit.active << unit.sub << unit.following << unit.path << unit.job << unit.jobType
        << unit.jobPath;
    out.endStructure();
    return out;
}
const QDBusArgument& operator>>(const QDBusArgument& in, Unit& unit)
{
    in.beginStructure();
    in >> unit.name >> unit.description >> unit.loaded >> unit.active >> unit.sub >> unit.following >> unit.path >> unit.job >> unit.jobType >>
        unit.jobPath;
    in.endStructure();
    return in;
}

// stands in for the user's service manager
class Manager : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.freedesktop.systemd1.Manager")

  public:
    QList<Unit> units;
    QStringList patterns;
    int subscribed = 0;

  public slots:
    void Subscribe() { subscribed++; }
    QList<Unit> ListUnitsByPatterns(const QStringList&, const QStringList& wanted)
    {
        patterns = wanted;
        return units;
    }

  signals:
    void UnitNew(const QString& name, const QDBusObjectPath& path);
    void UnitRemoved(const QString& name, const QDBusObjectPath& path);
};

class Service : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.freedesktop.systemd1.Service")
    Q_PROPERTY(uint MainPID MEMBER pid)

  public:
    uint pid = 0;
};

// stands in for the tray, which the shell keeps itself
class Tray : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.StatusNotifierWatcher")
    Q_PROPERTY(QStringList RegisteredStatusNotifierItems MEMBER items)

  public:
    QStringList items;

  signals:
    void StatusNotifierItemRegistered(const QString& item);
    void StatusNotifierItemUnregistered(const QString& item);
};

class Item : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.StatusNotifierItem")
    Q_PROPERTY(QString Id MEMBER id)
    Q_PROPERTY(QDBusObjectPath Menu MEMBER menu)

  public:
    QString id;
    QDBusObjectPath menu{"/menu"};
};

class TestProgramLife : public QObject
{
    Q_OBJECT

  private:
    std::unique_ptr<Manager> manager;
    std::unique_ptr<Tray> tray;
    std::vector<std::unique_ptr<QProcess>> started;

    QDBusConnection bus() { return QDBusConnection::sessionBus(); }

    int program()
    {
        started.push_back(std::make_unique<QProcess>());
        started.back()->start(QStringLiteral("sleep"), {QStringLiteral("60")});
        started.back()->waitForStarted();
        return int(started.back()->processId());
    }

    static QList<int> pids(const ProgramLife& life, const QString& entry, const QString& windowClass = {})
    {
        QList<int> found;
        for (const QVariant& one : life.find(entry, windowClass, life.revision()))
        {
            found.append(one.toMap().value(QStringLiteral("pid")).toInt());
        }
        return found;
    }

    static Unit scope(const QString& name, int number)
    {
        Unit unit;
        unit.name = QStringLiteral("app-%1-%2.scope").arg(name).arg(number);
        unit.path = QDBusObjectPath("/unit/scope");
        return unit;
    }

  private slots:
    void initTestCase()
    {
        qDBusRegisterMetaType<Unit>();
        qDBusRegisterMetaType<QList<Unit>>();
    }

    void init()
    {
        manager = std::make_unique<Manager>();
        tray = std::make_unique<Tray>();
        QVERIFY(bus().registerObject("/org/freedesktop/systemd1", manager.get(), QDBusConnection::ExportAllSlots | QDBusConnection::ExportAllSignals));
        QVERIFY(bus().registerService("org.freedesktop.systemd1"));
    }

    void cleanup()
    {
        bus().unregisterService("org.freedesktop.systemd1");
        bus().unregisterService("org.kde.StatusNotifierWatcher");
        for (const char* path : {"/org/freedesktop/systemd1", "/StatusNotifierWatcher", "/unit/service", "/item"})
        {
            bus().unregisterObject(path);
        }
        for (auto& one : started)
        {
            one->kill();
            one->waitForFinished();
        }
        started.clear();
    }

    void openTray(const QStringList& items)
    {
        tray->items = items;
        QVERIFY(bus().registerObject("/StatusNotifierWatcher", tray.get(), QDBusConnection::ExportAllProperties | QDBusConnection::ExportAllSignals));
        QVERIFY(bus().registerService("org.kde.StatusNotifierWatcher"));
    }

    void aNameIsAPrograms_data()
    {
        QTest::addColumn<QString>("name");
        QTest::addColumn<QString>("entry");
        QTest::addColumn<QString>("windowClass");
        QTest::addColumn<bool>("same");
        QTest::newRow("the same") << "steam" << "steam" << "" << true;
        QTest::newRow("other signs between") << "net_lutris_Lutris" << "net.lutris.Lutris" << "" << true;
        QTest::newRow("the last word of an id") << "qBittorrent" << "org.qbittorrent.qBittorrent" << "" << true;
        QTest::newRow("its window's class") << "gimp-3" << "org.gimp.GIMP" << "GIMP-3" << true;
        QTest::newRow("a status icon's") << "Mullvad VPN_status_icon_1" << "mullvad-vpn" << "" << true;
        QTest::newRow("its maker's name too") << "com.google.Chrome" << "google-chrome" << "" << true;
        QTest::newRow("its maker's name in the entry") << "google-chrome" << "com.google.Chrome" << "" << true;
        QTest::newRow("another program") << "steam" << "steamtinkerlaunch" << "" << false;
        QTest::newRow("two of one maker") << "org.kde.kate" << "org.kde.kwrite" << "" << false;
        QTest::newRow("only the vendor") << "org.kde" << "org.kde.dolphin" << "" << false;
        QTest::newRow("no name") << "" << "steam" << "" << false;
        QTest::newRow("no class either") << "" << "steam" << "-" << false;
        QTest::newRow("signs alone") << "--" << "org.gimp.--" << "" << false;
    }

    void aNameIsAPrograms()
    {
        QFETCH(QString, name);
        QFETCH(QString, entry);
        QFETCH(QString, windowClass);
        QFETCH(bool, same);
        QCOMPARE(program_names::is_program(name, entry, windowClass), same);
    }

    void aProgramInAUnitLivesAsLongAsItsFirstProcess()
    {
        const int pid = program();
        manager->units = {scope("discord", pid), scope("gone", 999999999), scope("org.kde.kwi", 0)};
        // the end of a random name may be the number of some process
        manager->units[2].name = QStringLiteral("app-org.kde.kwi-71b90428fc4241c39cf69fbd39fe%1.scope").arg(pid);
        ProgramLife life;
        QCOMPARE(pids(life, "discord"), QList<int>());
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "discord"), QList<int>{pid}, 3000);
        QCOMPARE(manager->subscribed, 1);
        QCOMPARE(manager->patterns, QStringList({"app-*.service", "app-*.scope"}));
        QCOMPARE(pids(life, "gone"), QList<int>());
        QCOMPARE(pids(life, "org.kde.kwi"), QList<int>());
        QSignalSpy changes(&life, &ProgramLife::changed);
        started.front()->kill();
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "discord"), QList<int>(), 3000);
        QCOMPARE(changes.size(), 1);
    }

    void aServiceThatStartsLaterIsFound()
    {
        ProgramLife life;
        QTRY_COMPARE_WITH_TIMEOUT(manager->subscribed, 1, 3000);
        QTest::qWait(100);
        Service service;
        service.pid = uint(program());
        QVERIFY(bus().registerObject("/unit/service", &service, QDBusConnection::ExportAllProperties));
        const QString name = QStringLiteral("app-mavernix-org.gimp.GIMP@0123456789abcdef.service");
        QSignalSpy changes(&life, &ProgramLife::changed);
        // a unit that is no program's is none of ours
        emit manager->UnitNew("dbus.service", QDBusObjectPath("/unit/service"));
        emit manager->UnitNew(name, QDBusObjectPath("/unit/service"));
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "org.gimp.GIMP"), QList<int>{int(service.pid)}, 3000);
        QCOMPARE(changes.size(), 1);
        emit manager->UnitRemoved(name, QDBusObjectPath("/unit/service"));
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "org.gimp.GIMP"), QList<int>(), 3000);
    }

    // it is told of before its process runs
    void aServiceWithoutAProcessYetIsAskedAgain()
    {
        ProgramLife life;
        QTRY_COMPARE_WITH_TIMEOUT(manager->subscribed, 1, 3000);
        QTest::qWait(100);
        Service service;
        QVERIFY(bus().registerObject("/unit/service", &service, QDBusConnection::ExportAllProperties));
        emit manager->UnitNew("app-mavernix-slow@0123456789abcdef.service", QDBusObjectPath("/unit/service"));
        QTest::qWait(200);
        QCOMPARE(pids(life, "slow"), QList<int>());
        service.pid = uint(program());
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "slow"), QList<int>{int(service.pid)}, 3000);
    }

    void aProgramInTheTrayIsFoundByItsId()
    {
        Item item;
        item.id = QStringLiteral("net_lutris_Lutris");
        QVERIFY(bus().registerObject("/item", &item, QDBusConnection::ExportAllProperties));
        const QString name = bus().baseService() + QStringLiteral("/item");
        ProgramLife life;
        QTest::qWait(100);
        // the tray opens after us
        openTray({name});
        const int self = int(QCoreApplication::applicationPid());
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "net.lutris.Lutris"), QList<int>{self}, 3000);
        const QVariantMap menu = life.find("net.lutris.Lutris", "", 0).first().toMap().value(QStringLiteral("menu")).toMap();
        QCOMPARE(menu.value(QStringLiteral("service")).toString(), bus().baseService());
        QCOMPARE(menu.value(QStringLiteral("path")).toString(), QStringLiteral("/menu"));
        emit tray->StatusNotifierItemUnregistered(name);
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "net.lutris.Lutris"), QList<int>(), 3000);
        emit tray->StatusNotifierItemRegistered(name);
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "net.lutris.Lutris"), QList<int>{self}, 3000);
    }

    // "indicator-solaar" belongs to solaar
    void aProgramInTheTrayIsAlsoFoundByItsProcess()
    {
        Item item;
        item.id = QStringLiteral("indicator-something");
        QVERIFY(bus().registerObject("/item", &item, QDBusConnection::ExportAllProperties));
        openTray({bus().baseService() + QStringLiteral("/item")});
        QFile own(QStringLiteral("/proc/self/comm"));
        QVERIFY(own.open(QIODevice::ReadOnly));
        const QString name = QString::fromUtf8(own.readAll()).trimmed();
        ProgramLife life;
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, name), QList<int>{int(QCoreApplication::applicationPid())}, 3000);
    }

    void aProgramInAUnitAndTheTrayIsOneWithItsMenu_data()
    {
        QTest::addColumn<QString>("service");
        QTest::newRow("by its connection") << bus().baseService();
        QTest::newRow("by a name of its own") << "org.kde.StatusNotifierItem-4711-1";
    }

    // one process, told of twice
    void aProgramInAUnitAndTheTrayIsOneWithItsMenu()
    {
        QFETCH(QString, service);
        QVERIFY(service.startsWith(':') || bus().registerService(service));
        const int self = int(QCoreApplication::applicationPid());
        manager->units = {scope("lutris", self)};
        Item item;
        item.id = QStringLiteral("lutris");
        QVERIFY(bus().registerObject("/item", &item, QDBusConnection::ExportAllProperties));
        openTray({service + QStringLiteral("/item")});
        ProgramLife life;
        QTRY_VERIFY_WITH_TIMEOUT(!life.find("lutris", "", 0).isEmpty() && !life.find("lutris", "", 0).first().toMap().value("menu").toMap().isEmpty(), 3000);
        QTest::qWait(200);
        QCOMPARE(pids(life, "lutris"), QList<int>{self});
    }

    void aProgramIsAskedToEnd()
    {
        const int pid = program();
        manager->units = {scope("player", pid)};
        ProgramLife life;
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "player"), QList<int>{pid}, 3000);
        // not one it does not know
        QVERIFY(!life.end(program()));
        QVERIFY(life.end(pid));
        QVERIFY(started.front()->waitForFinished(3000));
        QCOMPARE(started.back()->state(), QProcess::Running);
        QTRY_COMPARE_WITH_TIMEOUT(pids(life, "player"), QList<int>(), 3000);
        QVERIFY(!life.end(pid));
    }
};

QTEST_GUILESS_MAIN(TestProgramLife)
#include "test-program-life.moc"
