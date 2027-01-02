#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

class TestDockMenus : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    QVariantList dockMenu(const QString& side, bool hides)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "dockMenu", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, side), Q_ARG(QVariant, hides));
        return called ? result.toList() : QVariantList{};
    }

    // facts is a JavaScript object of what the dock knows of the program
    QVariantList programMenuWith(const QString& facts, bool running)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "menuWith", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, facts), Q_ARG(QVariant, running));
        return called ? result.toList() : QVariantList{};
    }

    QVariantList windowMenu()
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "windowMenu", Q_RETURN_ARG(QVariant, result));
        return called ? result.toList() : QVariantList{};
    }

    static QStringList labels(const QVariantList& items)
    {
        QStringList result;
        for (const QVariant& item : items) {
            const QVariantMap map = item.toMap();
            result << (map.value(QStringLiteral("separator")).toBool() ? QStringLiteral("-")
                                                                        : map.value(QStringLiteral("label")).toString());
        }
        return result;
    }

    static QVariantMap labelled(const QVariantList& items, const QString& label)
    {
        for (const QVariant& item : items) {
            if (item.toMap().value(QStringLiteral("label")) == label) {
                return item.toMap();
            }
        }
        return {};
    }

    int id(const char* name)
    {
        return probe->property("menus").value<QObject*>()->property(name).toInt();
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "\"\n"
                          "QtObject {\n"
                          "  property DockMenus menus: DockMenus {\n"
                          "    config: ({ settings_command: [\"settings\"] })\n"
                          "    words: ({})\n"
                          "    dockFolders: QtObject {\n"
                          "      function isClipboard(place) { return false }\n"
                          "      function isProgramFolder(place) { return false }\n"
                          "      function viewOf(place) { return \"grid\" }\n"
                          "      function displayOf(place) { return \"stack\" }\n"
                          "      readonly property var views: [\"fan\", \"grid\", \"list\", \"automatic\"]\n"
                          "      readonly property var orders: [\"name\"]\n"
                          "      readonly property var displays: [\"stack\", \"folder\"]\n"
                          "      readonly property var clipboard: ({ total: 2, pinnedCount: 0 })\n"
                          "    }\n"
                          "  }\n"
                          "  function dockMenu(side, hides) {\n"
                          "    menus.side = side\n"
                          "    menus.hidesItself = hides\n"
                          "    return menus.forDock()\n"
                          "  }\n"
                          "  function gridMenu(folders) {\n"
                          "    menus.appGridCategories = folders\n"
                          "    const place = { isSeparator: false, isTrash: false, window: null,\n"
                          "                    custom: { shell: \"app_grid\" }, listedAs: \"mavernix-app-grid\", kept: true }\n"
                          "    return menus.forPlace(place, { windows: [], running: false, entry: null })\n"
                          "  }\n"
                          "  function greyed(locks) {\n"
                          "    menus.sizeLocked = locks.includes(\"size\")\n"
                          "    menus.contentsLocked = locks.includes(\"contents\")\n"
                          "    menus.positionLocked = locks.includes(\"position\")\n"
                          "    menus.resizedByUser = true\n"
                          "    menus.addableFolders = [{ label: \"Music\", kept: false }]\n"
                          "    const tile = running => ({ windows: [], running: running, entry: null })\n"
                          "    const place = custom => ({ isSeparator: false, isTrash: false, window: null,\n"
                          "                               custom: custom, listedAs: \"foot\", kept: true })\n"
                          "    const all = [menus.forDock(), menus.forPlace(place(undefined), tile(true)),\n"
                          "                 menus.forPlace(place(undefined), tile(false)), menus.forFolder({ name: \"Home\" }),\n"
                          "                 menus.forClipboard({})]\n"
                          "    menus.resizedByUser = false\n"
                          "    menus.addableFolders = []\n"
                          "    menus.sizeLocked = menus.contentsLocked = menus.positionLocked = false\n"
                          "    return all.map(items => items.filter(item => !item.enabled && item.id >= 0 || item.children.length > 0 && !item.enabled)\n"
                          "                                 .map(item => item.label).join(\", \"))\n"
                          "  }\n"
                          "  function menuWith(facts, running) {\n"
                          "    const place = { isSeparator: false, isTrash: false, window: null,\n"
                          "                    custom: undefined, listedAs: \"foot\", kept: true }\n"
                          "    return menus.forPlace(place, { windows: [], running: running, entry: null },\n"
                          "                          Function('return (' + facts + ')')())\n"
                          "  }\n"
                          "  function folderMenu(programs) {\n"
                          "    return menus.forFolder(programs ? { name: 'Home', programs: true } : { name: 'Home', folder: '~' })\n"
                          "  }\n"
                          "  function windowMenu() {\n"
                          "    const one = { title: 'One', activated: false }, two = { title: 'Two', activated: false }\n"
                          "    const place = { isSeparator: false, isTrash: false, window: two, custom: undefined, listedAs: undefined, kept: false }\n"
                          "    return menus.forPlace(place, { windows: [one, two], running: true, entry: { actions: [{ name: 'New Window' }] } }, {})\n"
                          "  }\n"
                          "  function programMenu() {\n"
                          "    const place = { isSeparator: false, isTrash: false, window: null,\n"
                          "                    custom: undefined, listedAs: \"foot\", kept: true }\n"
                          "    return menus.forPlace(place, { windows: [], running: false, entry: null })\n"
                          "  }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    // as on Mavericks: hiding, magnification, the position, then the settings
    void theDockMenuOffersItsPositionAfterHidingAndMagnification()
    {
        QCOMPARE(labels(dockMenu(QStringLiteral("bottom"), false)),
            QStringList({QStringLiteral("Turn hiding on"), QStringLiteral("Turn magnification on"),
                QStringLiteral("Position on screen"), QStringLiteral("-"), QStringLiteral("Dock settings…")}));
        QCOMPARE(labelled(dockMenu(QStringLiteral("bottom"), true), QStringLiteral("Turn hiding off"))
                     .value(QStringLiteral("id"))
                     .toInt(),
            id("hidingId"));
    }

    void thePositionsAreTickedWhereTheDockIs()
    {
        for (const QString& side : {QStringLiteral("left"), QStringLiteral("bottom"), QStringLiteral("right")}) {
            const QVariantList children =
                labelled(dockMenu(side, false), QStringLiteral("Position on screen")).value(QStringLiteral("children")).toList();
            QCOMPARE(labels(children), QStringList({QStringLiteral("Left"), QStringLiteral("Bottom"), QStringLiteral("Right")}));
            const QStringList sides = {QStringLiteral("left"), QStringLiteral("bottom"), QStringLiteral("right")};
            for (int number = 0; number < 3; number++) {
                const QVariantMap item = children[number].toMap();
                QCOMPARE(item.value(QStringLiteral("checked")).toBool(), sides[number] == side);
                QCOMPARE(item.value(QStringLiteral("id")).toInt(), id("positionBaseId") + number);
            }
        }
    }

    QVariantList gridMenu(bool folders)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(
            probe.get(), "gridMenu", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, folders));
        return called ? result.toList() : QVariantList{};
    }

    QStringList greyed(const QStringList& locks)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(
            probe.get(), "greyed", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, locks));
        return called ? result.toStringList() : QStringList{QStringLiteral("not called")};
    }

    // the dock's own menu, a running program's, a closed one's, a folder's and the clipboard's
    void aLockGreysWhatItLocksAndNothingElse()
    {
        QCOMPARE(greyed({}), QStringList({QString(), QString(), QString(), QString(), QString()}));
        QCOMPARE(greyed({QStringLiteral("size")}),
            QStringList({QStringLiteral("Reset to Original Size"), QString(), QString(), QString(), QString()}));
        QCOMPARE(greyed({QStringLiteral("position")}),
            QStringList({QStringLiteral("Position on screen"), QString(), QString(), QString(), QString()}));
        const QString remove = QStringLiteral("Remove from dock");
        QCOMPARE(greyed({QStringLiteral("contents")}),
            QStringList({QStringLiteral("Music"), QStringLiteral("Keep in dock"), remove, remove, remove}));
    }

    // what the dock knows of a program decides its rows, and a row that could do nothing is left out
    void aProgramsMenuHoldsWhatCanBeDone_data()
    {
        QTest::addColumn<QString>("facts");
        QTest::addColumn<bool>("running");
        QTest::addColumn<QStringList>("rows");
        const QString keep = QStringLiteral("Keep in dock"), quit = QStringLiteral("Quit"), line = QStringLiteral("-");
        QTest::newRow("nothing known") << "{}" << true << QStringList{keep, line, quit};
        QTest::newRow("idle") << "{}" << false << QStringList{QStringLiteral("Remove from dock"), line, QStringLiteral("Open")};
        QTest::newRow("everything")
            << "{ hides: true, others: true, launcher: '/x.desktop', atLogin: false, recents: [{name: 'a.txt', path: '/a.txt'}] }"
            << true
            << QStringList{QStringLiteral("Open Recent"), line, keep, QStringLiteral("Open at Login"),
                   QStringLiteral("Show in Finder"), line, QStringLiteral("Hide"), quit};
        QTest::newRow("hidden") << "{ hides: true, hidden: true }" << true
                                << QStringList{keep, line, QStringLiteral("Show"), quit};
        QTest::newRow("an idle one is not hidden, but found and started")
            << "{ hides: true, launcher: '/x.desktop', atLogin: true, recents: [{name: 'a.txt', path: '/a.txt'}] }" << false
            << QStringList{QStringLiteral("Open Recent"), line, QStringLiteral("Remove from dock"),
                   QStringLiteral("Open at Login"), QStringLiteral("Show in Finder"), line, QStringLiteral("Open")};
        QTest::newRow("running with no window")
            << "{ hides: true, others: true, alive: true }" << false << QStringList{keep, line, QStringLiteral("Open"), quit};
        QTest::newRow("hanging") << "{ hides: true, hangs: true, launcher: '/x.desktop' }" << true
                                 << QStringList{QStringLiteral("Application Not Responding"), line, keep, QStringLiteral("Show in Finder"),
                                        line, QStringLiteral("Hide"), QStringLiteral("Force Quit")};
    }

    // nothing but force ends a program that does not answer
    void aHangingProgramIsForcedToQuit()
    {
        const QVariantList menu = programMenuWith(QStringLiteral("{ hangs: true, stops: true }"), true);
        QCOMPARE(labelled(menu, QStringLiteral("Force Quit")).value(QStringLiteral("id")).toInt(), id("forceQuitId"));
        QVERIFY(!labelled(menu, QStringLiteral("Force Quit")).contains(QStringLiteral("alternate")));
        QCOMPARE(menu.first().toMap().value(QStringLiteral("enabled")).toBool(), false);
    }

    void aProgramWithNoWindowCanBeForcedToo()
    {
        const QVariantMap quit = labelled(programMenuWith(QStringLiteral("{ alive: true, stops: true }"), false), QStringLiteral("Quit"));
        QCOMPARE(quit.value(QStringLiteral("alternate")).toMap().value(QStringLiteral("id")).toInt(), id("forceQuitId"));
    }

    void aProgramsMenuHoldsWhatCanBeDone()
    {
        QFETCH(QString, facts);
        QFETCH(bool, running);
        QFETCH(QStringList, rows);
        QCOMPARE(labels(programMenuWith(facts, running)), rows);
    }

    void aProgramIsGivenADesktop_data()
    {
        QTest::addColumn<QString>("desktop");
        QTest::addColumn<QStringList>("rows");
        QTest::addColumn<QString>("ticked");
        const QString all = QStringLiteral("All Desktops"), here = QStringLiteral("This Desktop"), none = QStringLiteral("None");
        QTest::newRow("no desktop") << "{ shown: 2 }" << QStringList{all, here, none} << none;
        QTest::newRow("all") << "{ shown: 2, given: 'all' }" << QStringList{all, here, none} << all;
        QTest::newRow("this one") << "{ shown: 2, given: 2 }" << QStringList{all, here, none} << here;
        QTest::newRow("another one") << "{ shown: 2, given: 3 }"
                                     << QStringList{all, here, QStringLiteral("Desktop 3"), none} << QStringLiteral("Desktop 3");
    }

    void aProgramIsGivenADesktop()
    {
        QFETCH(QString, desktop);
        QFETCH(QStringList, rows);
        QFETCH(QString, ticked);
        const QVariantList menu = programMenuWith(QStringLiteral("{ launcher: '/x.desktop', desktop: %1 }").arg(desktop), true);
        QCOMPARE(labels(menu).mid(0, 3), QStringList({QStringLiteral("Keep in dock"), QStringLiteral("Show in Finder"), QStringLiteral("Assign To")}));
        const QVariantList places = labelled(menu, QStringLiteral("Assign To")).value(QStringLiteral("children")).toList();
        QCOMPARE(labels(places), rows);
        for (const QVariant& row : places)
        {
            const QVariantMap place = row.toMap();
            QCOMPARE(place.value(QStringLiteral("checked")).toBool(), place.value(QStringLiteral("label")).toString() == ticked);
        }
        QCOMPARE(labelled(places, QStringLiteral("All Desktops")).value(QStringLiteral("id")).toInt(), id("allDesktopsId"));
        QCOMPARE(labelled(places, QStringLiteral("This Desktop")).value(QStringLiteral("id")).toInt(), id("thisDesktopId"));
        QCOMPARE(labelled(places, QStringLiteral("None")).value(QStringLiteral("id")).toInt(), id("noDesktopId"));
    }

    void withOneDesktopThereIsNothingToAssign()
    {
        QVERIFY(!labels(programMenuWith(QStringLiteral("{ launcher: '/x.desktop' }"), true)).contains(QStringLiteral("Assign To")));
    }

    void optionTurnsHideAndQuitAround()
    {
        const auto other = [](const QVariantList& menu, const char* label) {
            return labelled(menu, QString::fromLatin1(label)).value(QStringLiteral("alternate")).toMap();
        };
        QVariantList menu = programMenuWith(QStringLiteral("{ hides: true, others: true, stops: true }"), true);
        QCOMPARE(other(menu, "Hide").value(QStringLiteral("label")).toString(), QStringLiteral("Hide Others"));
        QCOMPARE(other(menu, "Hide").value(QStringLiteral("id")).toInt(), id("hideOthersId"));
        QCOMPARE(other(menu, "Quit").value(QStringLiteral("label")).toString(), QStringLiteral("Force Quit"));
        QCOMPARE(other(menu, "Quit").value(QStringLiteral("id")).toInt(), id("forceQuitId"));
        // with no other program to hide and none to force, the rows stay as they are
        menu = programMenuWith(QStringLiteral("{ hides: true }"), true);
        QVERIFY(other(menu, "Hide").isEmpty());
        QVERIFY(other(menu, "Quit").isEmpty());
    }

    void recentDocumentsAreOneRowWithTheirNames()
    {
        const QVariantList menu = programMenuWith(
            QStringLiteral("{ recents: [{name: 'a.txt', path: '/a.txt', icon: 'file:///t.png'}, {name: 'b.txt', path: '/b.txt'}] }"), true);
        const QVariantMap row = labelled(menu, QStringLiteral("Open Recent"));
        const QVariantList documents = row.value(QStringLiteral("children")).toList();
        QCOMPARE(labels(documents), QStringList({QStringLiteral("a.txt"), QStringLiteral("b.txt")}));
        QCOMPARE(documents[1].toMap().value(QStringLiteral("id")).toInt(), id("recentBaseId") + 1);
        QCOMPARE(documents[0].toMap().value(QStringLiteral("icon")).toString(), QStringLiteral("file:///t.png"));
    }

    void openAtLoginIsTickedWhenItIsSo()
    {
        for (const bool on : {false, true}) {
            const QVariantMap row = labelled(programMenuWith(QStringLiteral("{ atLogin: %1 }")
                .arg(on ? QStringLiteral("true") : QStringLiteral("false")), true), QStringLiteral("Open at Login"));
            QCOMPARE(row.value(QStringLiteral("checkable")).toBool(), true);
            QCOMPARE(row.value(QStringLiteral("checked")).toBool(), on);
        }
    }

    void theDocksMenuPicksTheMinimizeEffect()
    {
        const auto effects = [&] {
            return labelled(dockMenu(QStringLiteral("bottom"), false), QStringLiteral("Minimize Using"));
        };
        QObject* menus = probe->property("menus").value<QObject*>();
        QVERIFY(effects().isEmpty());
        menus->setProperty("minimizeEffect", QStringLiteral("scale"));
        const QVariantList rows = effects().value(QStringLiteral("children")).toList();
        menus->setProperty("minimizeEffect", QString());
        QCOMPARE(labels(rows), QStringList({QStringLiteral("Genie Effect"), QStringLiteral("Scale Effect"), QStringLiteral("Suck Effect")}));
        for (int number = 0; number < 3; number++) {
            QCOMPARE(rows[number].toMap().value(QStringLiteral("id")).toInt(), id("minimizeBaseId") + number);
            QCOMPARE(rows[number].toMap().value(QStringLiteral("checked")).toBool(), number == 1);
        }
    }

    void aFolderIsFoundAndItsViewCanFollowItsSize()
    {
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "folderMenu", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, false));
        const QStringList rows = labels(result.toList());
        QCOMPARE(rows.mid(rows.indexOf(QStringLiteral("Show contents as"))),
            QStringList({QStringLiteral("Show contents as"), QStringLiteral("Fan"), QStringLiteral("Grid"), QStringLiteral("List"),
                QStringLiteral("Automatic"), QStringLiteral("-"), QStringLiteral("Remove from dock"), QStringLiteral("Show in Finder"),
                QStringLiteral("-"), QStringLiteral("Open “Home”")}));
        // the folder of all programs is no folder on the disk
        QMetaObject::invokeMethod(probe.get(), "folderMenu", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, true));
        QVERIFY(!labels(result.toList()).contains(QStringLiteral("Show in Finder")));
    }

    // a minimized window's tile has its program's windows and entries above its own row
    void aWindowsTileHasItsProgramsRows()
    {
        const QVariantList menu = windowMenu();
        QCOMPARE(labels(menu), QStringList({QStringLiteral("One"), QStringLiteral("Two"), QStringLiteral("-"),
                                   QStringLiteral("New Window"), QStringLiteral("-"), QStringLiteral("Open “Two”")}));
    }

    // the tile keeps a program's menu and adds the switch that the Dock pane has too
    void theAppGridsTileSwitchesItsFolders()
    {
        QCOMPARE(labels(gridMenu(false)), QStringList({QStringLiteral("Remove from dock"), QStringLiteral("-"),
                                              QStringLiteral("Open"), QStringLiteral("-"),
                                              QStringLiteral("Show categories as folders")}));
        for (const bool folders : {false, true}) {
            const QVariantMap item = labelled(gridMenu(folders), QStringLiteral("Show categories as folders"));
            QCOMPARE(item.value(QStringLiteral("checkable")).toBool(), true);
            QCOMPARE(item.value(QStringLiteral("checked")).toBool(), folders);
            QCOMPARE(item.value(QStringLiteral("id")).toInt(), id("appGridCategoriesId"));
        }
    }

    void anotherProgramsTileHasNoSuchSwitch()
    {
        QVERIFY(!gridMenu(true).isEmpty());
        QVariant other;
        const bool called = QMetaObject::invokeMethod(probe.get(), "programMenu", Q_RETURN_ARG(QVariant, other));
        QVERIFY(called);
        QVERIFY(labelled(other.toList(), QStringLiteral("Show categories as folders")).isEmpty());
        QCOMPARE(labels(other.toList()).last(), QStringLiteral("Open"));
    }
};

QTEST_GUILESS_MAIN(TestDockMenus)
#include "test-dock-menus.moc"
