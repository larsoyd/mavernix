// A Picture-in-Picture window names no program of its own, the dock still has
// to show it under its browser or under the picture-in-picture icon

#include <QDir>
#include <QFile>
#include <QGuiApplication>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QProcess>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QtEndian>
#include <QtTest>

#include <memory>

#include <sched.h>
#include <unistd.h>

#include "window-games.hpp"

namespace
{
const QString PIP_ICON = "mavernix-pip";

bool write(const QString& path, const QByteArray& text)
{
    QDir().mkpath(QFileInfo(path).path());
    QFile file(path);
    return file.open(QIODevice::WriteOnly) && file.write(text) == text.size();
}

QByteArray contents(const QString& path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

// children would inherit the app-*.service unit of whoever runs the test, which names a launcher
bool hideOwnUnit()
{
    const QByteArray uid = QByteArray::number(getuid());
    const QByteArray gid = QByteArray::number(getgid());
    if (unshare(CLONE_NEWUSER | CLONE_NEWCGROUP) != 0)
    {
        return false;
    }
    auto map = [](const char* path, const QByteArray& text) {
        QFile file(path);
        return file.open(QIODevice::WriteOnly | QIODevice::Unbuffered) && file.write(text) == text.size();
    };
    return map("/proc/self/setgroups", "deny") && map("/proc/self/uid_map", uid + ' ' + uid + " 1") &&
           map("/proc/self/gid_map", gid + ' ' + gid + " 1") && !contents("/proc/self/cgroup").contains("app-");
}

// Quickshell and the native module, as little of them as the dock's files ask for
const QList<QPair<QString, QByteArray>> MOCKS{
    {"Quickshell/qmldir", "module Quickshell\n"
                          "Singleton 1.0 Singleton.qml\n"
                          "singleton Quickshell 1.0 Quickshell.qml\n"
                          "singleton DesktopEntries 1.0 DesktopEntries.qml\n"
                          "singleton World 1.0 World.qml\n"},
    {"Quickshell/Singleton.qml", "import QtQml\n"
                                 "QtObject { default property list<QtObject> children }\n"},
    {"Quickshell/World.qml", "pragma Singleton\n"
                             "import QtQml\n"
                             "QtObject {\n"
                             "  property var launchers: ({})\n"
                             "  property var shortcuts: ({})\n"
                             "}\n"},
    {"Quickshell/Quickshell.qml", "pragma Singleton\n"
                                  "import QtQml\n"
                                  "QtObject {\n"
                                  "  function iconPath(name, fallback) { return 'image://missing/' + name }\n"
                                  "  function execDetached(command) {}\n"
                                  "}\n"},
    {"Quickshell/DesktopEntries.qml",
     "pragma Singleton\n"
     "import QtQml\n"
     "QtObject {\n"
     "  readonly property var firefox: ({ id: 'firefox', name: 'Firefox', icon: 'firefox',\n"
     "                                    command: ['firefox'], categories: ['Network'] })\n"
     "  property var applications: ({ values: [firefox] })\n"
     "  function byId(id) { return id === 'firefox' ? firefox : null }\n"
     "  function heuristicLookup(appId) { return appId === 'firefox' ? firefox : null }\n"
     "}\n"},
    {"Quickshell/Wayland/qmldir", "module Quickshell.Wayland\n"
                                  "singleton ToplevelManager 1.0 ToplevelManager.qml\n"},
    {"Quickshell/Wayland/ToplevelManager.qml", "pragma Singleton\n"
                                               "import QtQml\n"
                                               "QtObject {\n"
                                               "  property var toplevels: ({ values: [] })\n"
                                               "  property var activeToplevel: null\n"
                                               "}\n"},
    {"Shell/Native/qmldir", "module Shell.Native\n"
                            "WindowGames 1.0 WindowGames.qml\n"
                            "IconFiles 1.0 IconFiles.qml\n"
                            "FolderContents 1.0 FolderContents.qml\n"},
    {"Shell/Native/WindowGames.qml",
     "import QtQml\n"
     "import Quickshell\n"
     "QtObject {\n"
     "  property int revision: 0\n"
     "  property string shortcutFolder\n"
     "  function launcherEntries(appId) { return World.launchers[appId] ?? [] }\n"
     "  function windowLauncherEntries(appId, title) {\n"
     "    return World.launchers[appId + ' ' + title] ?? World.launchers[appId] ?? []\n"
     "  }\n"
     "  function steamId() { return '' }\n"
     "  function gameName() { return '' }\n"
     "  function steamName() { return '' }\n"
     "  function steamIcon() { return '' }\n"
     "  function lutrisIcon() { return '' }\n"
     "  function shortcutName() { return '' }\n"
     "  function shortcutIcon(appId) { return World.shortcuts[appId] ?? '' }\n"
     "  function programIcon() { return '' }\n"
     "}\n"},
    {"Shell/Native/IconFiles.qml",
     "import QtQml\n"
     "QtObject {\n"
     "  property int revision: 0\n"
     "  property string today\n"
     "  property bool datePagesShown: false\n"
     "  readonly property var themed: ['mavernix-pip', 'firefox', 'application-x-executable']\n"
     "  function sourceFor(name) { return themed.includes(name) ? 'image://themed/' + name : '' }\n"
     "  function isThemeOwn() { return true }\n"
     "  function isDatePage() { return false }\n"
     "}\n"},
    {"Shell/Native/FolderContents.qml", "import QtQml\n"
                                        "QtObject {\n"
                                        "  property string path\n"
                                        "  property string order\n"
                                        "  property var entries: []\n"
                                        "}\n"},
};

const char* HARNESS = R"(
import QtQuick
import Quickshell
import Quickshell.Wayland
import "shell"
import "shell/DockLayout.js" as DockLayout

Item {
    Component { id: tileComponent; DockTile {} }

    function world(launchers, windows) {
        World.launchers = launchers
        ToplevelManager.toplevels = { values: windows }
    }
    function entryId(appId, title) {
        return WindowPrograms.entry(appId, title)?.id ?? ""
    }
    function icon(appId, title) {
        return String(WindowPrograms.icon(appId, title))
    }
    function tileSource(properties) {
        const tile = tileComponent.createObject(this, Object.assign({
            entry: null, margin: 4, pressedDarken: 1,
            bounce: { height: [0, 0], half_period_ms: 1, longest_ms: 1 }
        }, properties))
        const source = tile.liveIconSource
        tile.destroy()
        return source
    }
    function shortcutTile(appId, icon) {
        World.shortcuts = { [appId]: icon }
        const source = tileSource({ appId: appId })
        World.shortcuts = {}
        return String(source)
    }
    function leaves(open) {
        const place = { key: "pip 1", isSeparator: false, kept: false, runsAs: "",
                        windowTitle: "Picture-in-Picture" }
        const places = DockLayout.withLeaving([place], [], true, open)
        return places.length === 1 && places[0].leaving === true
    }
    function running(launchers, windows) {
        world(launchers, windows)
        const places = DockLayout.runningPlaces(windows, [], WindowPrograms.entry, WindowPrograms.isPip)
        return places.map(DockLayout.placeKey).join(", ")
    }
    function minimized(launchers, window) {
        world(launchers, [window])
        const place = DockLayout.minimizedPlace(window, WindowPrograms.entry(window.appId, window.title))
        return [place.entry?.id ?? "", place.appId, place.windowTitle, place.window === window].join("|")
    }
}
)";

// Wayfire's IPC as far as WindowGames talks to it
struct Compositor
{
    QTemporaryDir directory;
    QLocalServer server;
    std::unique_ptr<WindowGames> games;
    QLocalSocket* socket = nullptr;

    bool start()
    {
        if (!server.listen(directory.filePath("ipc")))
        {
            return false;
        }
        qputenv("WAYFIRE_SOCKET", server.fullServerName().toUtf8());
        games = std::make_unique<WindowGames>();
        if (!QTest::qWaitFor([this] { return server.hasPendingConnections(); }, 1000))
        {
            return false;
        }
        socket = server.nextPendingConnection();
        return socket != nullptr;
    }

    void send(const QString& event, int id, const QString& appId, const QString& title, qint64 pid)
    {
        const QJsonObject view{{"id", id}, {"role", "toplevel"}, {"app-id", appId}, {"title", title}, {"pid", pid}};
        const QByteArray body =
            QJsonDocument(QJsonObject{{"event", event}, {"view", view}}).toJson(QJsonDocument::Compact);
        QByteArray frame(4, '\0');
        qToLittleEndian<quint32>(body.size(), frame.data());
        socket->write(frame + body);
        socket->flush();
    }

    QStringList launchers(const QString& appId) const
    {
        return games->launcherEntries(appId, games->revision());
    }
};

bool runs(QProcess& process, const QString& program)
{
    process.start(program, {"20"});
    const QString exe = QStringLiteral("/proc/%1/exe");
    return process.waitForStarted(1000) && QTest::qWaitFor([&] {
        return QFileInfo(exe.arg(process.processId())).symLinkTarget() == QFileInfo(program).canonicalFilePath();
    }, 2000);
}
}

class TestPipDock : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir directory;
    QQmlEngine engine;
    std::unique_ptr<QObject> harness;

    QString browser() const
    {
        return directory.filePath("bin/firefox");
    }

    void world(const QVariantMap& launchers, const QVariantList& windows = {})
    {
        QVERIFY(QMetaObject::invokeMethod(harness.get(), "world", Q_ARG(QVariant, launchers),
                                          Q_ARG(QVariant, windows)));
    }

    QString ask(const char* function, const QVariant& first, const QVariant& second)
    {
        QVariant answer;
        if (!QMetaObject::invokeMethod(harness.get(), function, Q_RETURN_ARG(QVariant, answer),
                                       Q_ARG(QVariant, first), Q_ARG(QVariant, second)))
        {
            return "harness call failed";
        }
        return answer.toString();
    }

    static QVariantMap window(const QString& appId, const QString& title)
    {
        return {{"appId", appId}, {"title", title}};
    }

  private slots:
    void initTestCase()
    {
        for (const auto& [name, text] : MOCKS)
        {
            QVERIFY(write(directory.filePath("imports/" + name), text));
        }
        // the shell's own files, with the qmldir Quickshell would make up for them
        QByteArray types;
        const QDir shell(SHELL_DIR);
        QVERIFY(QDir().mkpath(directory.filePath("shell")));
        for (const QString& name : shell.entryList({"*.qml", "*.js"}, QDir::Files))
        {
            QVERIFY(QFile::copy(shell.filePath(name), directory.filePath("shell/" + name)));
            if (name.endsWith(".qml") && name.at(0).isUpper())
            {
                const bool single = contents(shell.filePath(name)).contains("pragma Singleton");
                types += (single ? "singleton " : "") + name.chopped(4).toUtf8() + " 1.0 " + name.toUtf8() + "\n";
            }
        }
        QVERIFY(write(directory.filePath("shell/qmldir"), types));

        QVERIFY(QDir().mkpath(directory.filePath("bin")));
        QVERIFY(QFile::copy("/usr/bin/sleep", browser()));

        engine.addImportPath(directory.filePath("imports"));
        QQmlComponent component(&engine);
        component.setData(HARNESS, QUrl::fromLocalFile(directory.filePath("harness.qml")));
        harness.reset(component.create());
        QVERIFY2(harness != nullptr, qPrintable(component.errorString()));
    }

    void aSiblingWindowOfTheProcessNamesTheBrowser()
    {
        Compositor compositor;
        QVERIFY(compositor.start());
        QProcess process;
        QVERIFY(runs(process, "/usr/bin/sleep"));
        compositor.send("view-mapped", 1, "firefox", "Mozilla Firefox", process.processId());
        compositor.send("view-mapped", 2, "Toolkit", "Picture-in-Picture", process.processId());
        QTRY_COMPARE_WITH_TIMEOUT(compositor.launchers("Toolkit"), QStringList{"firefox"}, 1000);
    }

    void aBrowsersOwnProgramNamesItWithoutAUnit()
    {
        Compositor compositor;
        QVERIFY(compositor.start());
        QProcess process;
        QVERIFY(runs(process, browser()));
        QVERIFY(!contents(QString("/proc/%1/cgroup").arg(process.processId())).contains("app-"));
        compositor.send("view-mapped", 3, "Picture-in-Picture", "Picture in picture", process.processId());
        QTRY_COMPARE_WITH_TIMEOUT(compositor.launchers("Picture-in-Picture"), QStringList{"firefox"}, 1000);
    }

    void titleAndAppIdChangesAreAskedFor()
    {
        Compositor compositor;
        QVERIFY(compositor.start());
        QByteArray asked;
        QVERIFY(QTest::qWaitFor([&] {
            asked += compositor.socket->readAll();
            return asked.contains("window-rules/list-views");
        }, 1000));
        QVERIFY2(asked.contains("\"view-title-changed\""), asked.constData());
        QVERIFY2(asked.contains("\"view-app-id-changed\""), asked.constData());
    }

    void aWindowNamedAfterItMappedIsResolved()
    {
        Compositor compositor;
        QVERIFY(compositor.start());
        QProcess process;
        auto environment = QProcessEnvironment::systemEnvironment();
        environment.insert("GAME_NAME", "Firewatch");
        process.setProcessEnvironment(environment);
        QVERIFY(runs(process, browser()));
        compositor.send("view-mapped", 4, "", "", process.processId());
        QTest::qWait(100);
        QSignalSpy changed(compositor.games.get(), &WindowGames::changed);
        compositor.send("view-title-changed", 4, "", "Picture-in-Picture", process.processId());
        compositor.send("view-app-id-changed", 4, "Toolkit", "Picture-in-Picture", process.processId());
        QTRY_VERIFY_WITH_TIMEOUT(!changed.isEmpty(), 1000);
        QTRY_COMPARE_WITH_TIMEOUT(compositor.launchers("Toolkit"), QStringList{"firefox"}, 1000);
        const WindowGames& games = *compositor.games;
        QCOMPARE(games.gameName("Toolkit", games.revision()), QString("Firewatch"));
        QCOMPARE(games.gameName("", games.revision()), QString());
    }

    void aParentLauncherGivesTheEntry_data()
    {
        QTest::addColumn<QString>("appId");
        QTest::newRow("no app id") << "";
        QTest::newRow("Toolkit") << "Toolkit";
    }

    void aParentLauncherGivesTheEntry()
    {
        QFETCH(QString, appId);
        world({{appId, QStringList{"firefox"}}}, {window(appId, "Downloads")});
        QCOMPARE(ask("entryId", appId, "Downloads"), QString("firefox"));
    }

    void pictureInPictureKeepsItsOwnIconEvenWithAParentBrowser_data()
    {
        QTest::addColumn<QString>("appId");
        QTest::addColumn<QString>("title");
        QTest::newRow("chrome nameless") << "" << "Picture in picture";
        QTest::newRow("firefox own app id") << "firefox" << "Picture-in-Picture";
        QTest::newRow("firefox Toolkit") << "Toolkit" << "Picture-in-Picture";
    }

    void pictureInPictureKeepsItsOwnIconEvenWithAParentBrowser()
    {
        QFETCH(QString, appId);
        QFETCH(QString, title);
        world({{appId, QStringList{"firefox"}}}, {window("firefox", "Mozilla Firefox"), window(appId, title)});
        QCOMPARE(ask("entryId", appId, title), QString(""));
        QCOMPARE(ask("icon", appId, title), PIP_ICON);
    }

    void withoutAParentTheIconIsPictureInPicture_data()
    {
        QTest::addColumn<QString>("appId");
        QTest::addColumn<QString>("title");
        QTest::newRow("no app id") << "" << "Picture-in-Picture";
        QTest::newRow("own app id") << "Picture-in-Picture" << "Picture in picture";
        QTest::newRow("Toolkit") << "Toolkit" << "Picture-in-Picture";
    }

    void withoutAParentTheIconIsPictureInPicture()
    {
        QFETCH(QString, appId);
        QFETCH(QString, title);
        world({}, {window(appId, title)});
        QCOMPARE(ask("icon", appId, title), PIP_ICON);
    }

    void anotherNamelessWindowIsNotPictureInPicture()
    {
        world({}, {window("", "Untitled")});
        QVERIFY(ask("icon", "", "Untitled") != PIP_ICON);
    }

    void theTileDrawsThePictureInPictureIcon_data()
    {
        QTest::addColumn<QVariantMap>("properties");
        QTest::addColumn<QVariantMap>("open");
        const QString title = "Picture-in-Picture";
        QTest::newRow("no app id") << QVariantMap{{"appId", ""}, {"windowTitle", title}} << window("", title);
        QTest::newRow("own app id") << QVariantMap{{"appId", title}, {"windowTitle", title}} << window(title, title);
        QTest::newRow("minimized") << QVariantMap{{"appId", ""}, {"minimizedWindow", window("", title)}}
                                   << window("", title);
    }

    void theTileDrawsThePictureInPictureIcon()
    {
        QFETCH(QVariantMap, properties);
        QFETCH(QVariantMap, open);
        world({}, {open});
        QVariant source;
        QVERIFY(QMetaObject::invokeMethod(harness.get(), "tileSource", Q_RETURN_ARG(QVariant, source),
                                          Q_ARG(QVariant, properties)));
        QCOMPARE(source.toString(), "image://themed/" + PIP_ICON);
    }

    void onlyATileWithAProgramDrawsAShortcutsIcon()
    {
        world({}, {});
        QCOMPARE(ask("shortcutTile", "tool", "firefox"), QString("image://themed/firefox"));
        QCOMPARE(ask("shortcutTile", "", "firefox"), QString());
    }

    void aPictureInPicturePlaceLeavesWithItsWindow_data()
    {
        QTest::addColumn<QString>("openTitle");
        QTest::addColumn<bool>("leaving");
        QTest::newRow("still open") << "Picture-in-Picture" << false;
        QTest::newRow("only another nameless window") << "Other" << true;
    }

    void aPictureInPicturePlaceLeavesWithItsWindow()
    {
        QFETCH(QString, openTitle);
        QFETCH(bool, leaving);
        QVariant answer;
        QVERIFY(QMetaObject::invokeMethod(harness.get(), "leaves", Q_RETURN_ARG(QVariant, answer),
                                          Q_ARG(QVariant, QVariantList{window("", openTitle)})));
        QCOMPARE(answer.toBool(), leaving);
    }

    void twoNamelessWindowsKeepTheirOwnLauncher()
    {
        Compositor compositor;
        QVERIFY(compositor.start());
        QProcess known;
        QProcess unknown;
        QVERIFY(runs(known, browser()));
        QVERIFY(runs(unknown, "/usr/bin/sleep"));
        compositor.send("view-mapped", 5, "", "Other", unknown.processId());
        compositor.send("view-mapped", 6, "", "Picture-in-Picture", known.processId());
        const WindowGames& games = *compositor.games;
        QTRY_COMPARE_WITH_TIMEOUT(games.windowLauncherEntries("", "Picture-in-Picture", games.revision()),
                                  QStringList{"firefox"}, 1000);
        QTest::qWait(100);
        QCOMPARE(games.windowLauncherEntries("", "Other", games.revision()), QStringList());
        QCOMPARE(games.windowLauncherEntries("", "Not yet told", games.revision()), QStringList());
    }

    void aProgramNamesItsEntry_data()
    {
        QTest::addColumn<QString>("program");
        QTest::addColumn<QString>("id");
        QTest::newRow("desktop id") << "org.chromium" << "org.chromium";
        QTest::newRow("command") << "chrome" << "org.chromium";
        QTest::newRow("a terminal") << "konsole" << "";
        QTest::newRow("a loader") << "wine" << "";
        QTest::newRow("an interpreter") << "python3" << "";
        QTest::newRow("unknown") << "nothing" << "";
    }

    void aProgramNamesItsEntry()
    {
        QFETCH(QString, program);
        QFETCH(QString, id);
        using game_facts::shortcutOf;
        const QList<game_facts::Shortcut> entries{
            shortcutOf("/a/org.chromium.desktop", "[Desktop Entry]\nExec=/usr/bin/chrome %U\n"),
            shortcutOf("/a/konsole.desktop", "[Desktop Entry]\nExec=konsole\nCategories=System;TerminalEmulator;\n"),
            shortcutOf("/a/wine.desktop", "[Desktop Entry]\nExec=wine %f\nMimeType=application/x-msdownload;\n"),
            shortcutOf("/a/tool.desktop", "[Desktop Entry]\nExec=python3 /opt/tool.py\n"),
        };
        QCOMPARE(game_facts::entryOfProgram(program, entries), id);
    }

    void runningWindowsGetTheirPlaces()
    {
        const QVariantList windows{window("", "Picture-in-Picture"), window("", "Picture-in-Picture"),
                                   window("", "Untitled"), window("foo", "Foo")};
        QCOMPARE(ask("running", QVariantMap(), windows), QString("pip Picture-in-Picture, program foo"));
        // picture-in-picture keeps its own dock tile even with its browser open
        QCOMPARE(ask("running", QVariantMap{{"", QStringList{"firefox"}}},
                     QVariantList{window("firefox", "Mozilla Firefox"), windows.first()}),
                 QString("entry firefox, pip Picture-in-Picture"));
        QCOMPARE(ask("running", QVariantMap(),
                     QVariantList{window("firefox", "Mozilla Firefox"), window("firefox", "Picture-in-Picture")}),
                 QString("entry firefox, pip Picture-in-Picture"));
    }

    void aMinimizedWindowKeepsWhatNamesIt()
    {
        const QVariantMap pip = window("", "Picture-in-Picture");
        QCOMPARE(ask("minimized", QVariantMap{{" Picture-in-Picture", QStringList{"firefox"}}}, pip),
                 QString("||Picture-in-Picture|true"));
        const QVariantMap other = window("", "Downloads");
        QCOMPARE(ask("minimized", QVariantMap{{" Downloads", QStringList{"firefox"}}}, other),
                 QString("firefox||Downloads|true"));
    }

    void thePictureInPictureIconIsShipped()
    {
        const QFileInfo icon(DATA_DIR "/icons/mavernix-pip.png");
        const QImage picture(icon.filePath());
        QVERIFY2(!picture.isNull(), qPrintable("does not load: " + icon.filePath()));
        int top = picture.height();
        int bottom = -1;
        for (int y = 0; y < picture.height(); ++y)
        {
            for (int x = 0; x < picture.width(); ++x)
            {
                if (qAlpha(picture.pixel(x, y)) > 32)
                {
                    top = qMin(top, y);
                    bottom = qMax(bottom, y);
                }
            }
        }
        QVERIFY2(bottom > top, "icon has no visible pixels");
        QVERIFY2((bottom - top + 1) * 100 >= picture.height() * 80, "icon is too short for the dock");
    }
};

int main(int argc, char** argv)
{
    // before Qt starts any thread
    if (!hideOwnUnit())
    {
        qCritical("[test] refused: cannot enter a private user and cgroup namespace");
        return 1;
    }
    const QTemporaryDir home;
    if (!write(home.filePath("data/applications/firefox.desktop"),
               "[Desktop Entry]\nType=Application\nName=Firefox\nExec=firefox %u\nIcon=firefox\n"))
    {
        qCritical("[test] refused: cannot write the private desktop entry");
        return 1;
    }
    for (const char* name : {"HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_DIRS"})
    {
        qputenv(name, QFile::encodeName(home.filePath(name)));
    }
    qputenv("XDG_DATA_HOME", QFile::encodeName(home.filePath("data")));

    QGuiApplication application(argc, argv);
    TestPipDock test;
    return QTest::qExec(&test, argc, argv);
}

#include "test-pip-dock.moc"
