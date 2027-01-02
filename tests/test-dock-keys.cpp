#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// what the keys do while the dock has the keyboard
class TestDockKeys : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    QString ask(const char* function, const QVariantList& with)
    {
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "ask", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, QString::fromLatin1(function)), Q_ARG(QVariant, with));
        return result.toString();
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        // capitals stand for tiles, | for a separator, . for a spacer, x for a tile on its way out
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockKeys.js\" as DockKeys\n"
                          "QtObject {\n"
                          "  function row(text) {\n"
                          "    return text.split('').map((letter, at) => ({ key: letter === '|' || letter === '.' ? letter + at : letter,\n"
                          "        stops: !'|.x'.includes(letter), divides: letter === '|',\n"
                          "        label: ({ F: 'Finder', G: 'Google Chrome', C: 'Clock', c: 'Chess', T: 'Trash', x: 'Xcode' })[letter] ?? '' }))\n"
                          "  }\n"
                          "  function ask(name, given) {\n"
                          "    if (name === 'does') {\n"
                          "      const words = given[1].split(' ')\n"
                          "      const does = DockKeys.does({ name: words[0], command: words.includes('command'), option: words.includes('option'),\n"
                          "          control: words.includes('control'), shift: words.includes('shift'), typing: words.includes('typing') }, given[0])\n"
                          "      return does.act + (does.onward === undefined ? '' : does.onward ? ' on' : ' back')\n"
                          "    }\n"
                          "    return given[0] === '' ? DockKeys[name](...given.slice(1)) : DockKeys[name](row(given[0]), ...given.slice(1))\n"
                          "  }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void aKeyDoes_data()
    {
        QTest::addColumn<QString>("side");
        QTest::addColumn<QString>("key");
        QTest::addColumn<QString>("does");
        const auto row = [](const char* side, const char* key, const char* does) {
            QTest::addRow("%s %s", side, key) << QString::fromLatin1(side) << QString::fromLatin1(key) << QString::fromLatin1(does);
        };
        row("bottom", "right", "next on");
        row("bottom", "left", "next back");
        row("bottom", "up", "menu");
        row("bottom", "down", "");
        row("left", "down", "next on");
        row("left", "up", "next back");
        row("left", "right", "menu");
        row("left", "left", "");
        row("right", "down", "next on");
        row("right", "up", "next back");
        row("right", "left", "menu");
        row("right", "right", "");
        row("bottom", "tab", "next on");
        row("bottom", "tab shift", "next back");
        row("bottom", "tab control", "section on");
        row("bottom", "tab control shift", "section back");
        row("bottom", "pagedown", "section on");
        row("bottom", "pageup", "section back");
        row("bottom", "home", "first");
        row("bottom", "end", "last");
        row("bottom", "right option", "move on");
        row("bottom", "left option", "move back");
        row("left", "down option", "move on");
        row("bottom", "up option", "menu");
        row("bottom", "pagedown option", "moveend on");
        row("bottom", "pageup option", "moveend back");
        row("bottom", "return", "open");
        row("bottom", "return command", "open");
        row("bottom", "space", "open");
        row("bottom", "space typing", "type");
        row("bottom", "escape", "leave");
        row("bottom", ". command", "leave");
        row("bottom", ".", "type");
        row("bottom", "q command", "quit");
        row("bottom", "q", "type");
        row("bottom", "h command", "hide");
        row("bottom", "h", "type");
        row("bottom", "x command", "");
        row("bottom", "x control", "");
        row("bottom", "backspace typing", "erase");
        row("bottom", "backspace", "");
    }

    void aKeyDoes()
    {
        QFETCH(QString, side);
        QFETCH(QString, key);
        QFETCH(QString, does);
        QCOMPARE(ask("does", {side, key}), does);
    }

    void arrowsGoRoundAndPastWhatHoldsNothing_data()
    {
        QTest::addColumn<QString>("row");
        QTest::addColumn<QString>("from");
        QTest::addColumn<bool>("onward");
        QTest::addColumn<QString>("to");
        QTest::newRow("on") << "FGC|T" << "F" << true << "G";
        QTest::newRow("back") << "FGC|T" << "C" << false << "G";
        QTest::newRow("past the separator") << "FGC|T" << "C" << true << "T";
        QTest::newRow("back past it") << "FGC|T" << "T" << false << "C";
        QTest::newRow("past two that hold nothing") << "FG..|T" << "G" << true << "T";
        QTest::newRow("round at the end") << "FGC|T" << "T" << true << "F";
        QTest::newRow("round at the start") << "FGC|T" << "F" << false << "T";
        QTest::newRow("from nowhere") << "FGC|T" << "" << true << "F";
        QTest::newRow("back from nowhere") << "FGC|T" << "" << false << "T";
        QTest::newRow("from one that has gone") << "FGC|T" << "x" << true << "F";
        QTest::newRow("with nothing to stop at") << "|." << "" << true << "";
        QTest::newRow("with one") << "|T" << "T" << true << "T";
    }

    void arrowsGoRoundAndPastWhatHoldsNothing()
    {
        QFETCH(QString, row);
        QFETCH(QString, from);
        QFETCH(bool, onward);
        QFETCH(QString, to);
        QCOMPARE(ask("next", {row, from, onward}), to);
    }

    void sectionsBeginAfterASeparatorAndEndWithTheLast_data()
    {
        QTest::addColumn<QString>("row");
        QTest::addColumn<QString>("from");
        QTest::addColumn<bool>("onward");
        QTest::addColumn<QString>("to");
        QTest::newRow("from the first") << "FGC|ABT" << "F" << true << "A";
        QTest::newRow("from among the programs") << "FGC|ABT" << "G" << true << "A";
        QTest::newRow("from the files") << "FGC|ABT" << "B" << true << "T";
        QTest::newRow("round from the last") << "FGC|ABT" << "T" << true << "F";
        QTest::newRow("back from the last") << "FGC|ABT" << "T" << false << "A";
        QTest::newRow("back among the files") << "FGC|ABT" << "B" << false << "A";
        QTest::newRow("back from the first file") << "FGC|ABT" << "A" << false << "F";
        QTest::newRow("back among the programs") << "FGC|ABT" << "C" << false << "F";
        QTest::newRow("round from the first") << "FGC|ABT" << "F" << false << "T";
        QTest::newRow("the trash alone after it") << "FGC|T" << "T" << false << "F";
        QTest::newRow("two separators") << "FG|C|AT" << "C" << true << "A";
        QTest::newRow("from nowhere") << "FGC|ABT" << "" << true << "F";
    }

    void sectionsBeginAfterASeparatorAndEndWithTheLast()
    {
        QFETCH(QString, row);
        QFETCH(QString, from);
        QFETCH(bool, onward);
        QFETCH(QString, to);
        QCOMPARE(ask("section", {row, from, onward}), to);
    }

    void lettersFindALabel_data()
    {
        QTest::addColumn<QString>("typed");
        QTest::addColumn<QString>("to");
        QTest::newRow("its beginning") << "goo" << "G";
        QTest::newRow("the first that begins so") << "c" << "C";
        QTest::newRow("a beginning before a word in another") << "ch" << "c";
        QTest::newRow("a word in it") << "chr" << "G";
        QTest::newRow("capitals or not") << "TRA" << "T";
        QTest::newRow("not one on its way out") << "xc" << "";
        QTest::newRow("nothing like it") << "zebra" << "";
    }

    void lettersFindALabel()
    {
        QFETCH(QString, typed);
        QFETCH(QString, to);
        QCOMPARE(ask("labelled", {"FGxCc|T", typed}), to);
    }

    // Option and an arrow move a tile among those kept beside it, and no further
    void aKeptTileMovesInItsGroup_data()
    {
        QTest::addColumn<int>("at");
        QTest::addColumn<int>("count");
        QTest::addColumn<QString>("does");
        QTest::addColumn<int>("to");
        QTest::newRow("on") << 1 << 4 << "on" << 2;
        QTest::newRow("back") << 1 << 4 << "back" << 0;
        QTest::newRow("no further on") << 3 << 4 << "on" << 3;
        QTest::newRow("no further back") << 0 << 4 << "back" << 0;
        QTest::newRow("to the end") << 1 << 4 << "end on" << 3;
        QTest::newRow("to the start") << 2 << 4 << "end back" << 0;
    }

    void aKeptTileMovesInItsGroup()
    {
        QFETCH(int, at);
        QFETCH(int, count);
        QFETCH(QString, does);
        QFETCH(int, to);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "ask", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, "movedTo"),
            Q_ARG(QVariant, (QVariantList{"", at, count, does.contains("on"), does.contains("end")})));
        QCOMPARE(result.toInt(), to);
    }

    // past a quarter of the screen from an edge, the lower one first, and nowhere in the middle
    void theSeparatorDraggedWithShiftFindsAnEdge_data()
    {
        QTest::addColumn<double>("x");
        QTest::addColumn<double>("y");
        QTest::addColumn<QString>("side");
        QTest::newRow("low") << 960.0 << 1000.0 << "bottom";
        QTest::newRow("left") << 100.0 << 500.0 << "left";
        QTest::newRow("right") << 1900.0 << 500.0 << "right";
        QTest::newRow("the middle") << 960.0 << 400.0 << "";
        QTest::newRow("low at the left is low") << 20.0 << 1000.0 << "bottom";
        QTest::newRow("just past the lowest quarter") << 960.0 << 811.0 << "bottom";
        QTest::newRow("just above it") << 960.0 << 809.0 << "";
        QTest::newRow("just inside the left quarter") << 479.0 << 300.0 << "left";
        QTest::newRow("just outside it") << 481.0 << 300.0 << "";
        QTest::newRow("just outside the right quarter") << 1439.0 << 300.0 << "";
        QTest::newRow("just inside it") << 1441.0 << 300.0 << "right";
    }

    void theSeparatorDraggedWithShiftFindsAnEdge()
    {
        QFETCH(double, x);
        QFETCH(double, y);
        QFETCH(QString, side);
        QCOMPARE(ask("edgeAt", {"", x, y, 1920, 1080}), side);
    }

    void optionResizesInSteps()
    {
        QCOMPARE(ask("stepped", {"", 64}).toInt(), 64);
        QCOMPARE(ask("stepped", {"", 79.9}).toInt(), 64);
        QCOMPARE(ask("stepped", {"", 80}).toInt(), 80);
        QCOMPARE(ask("stepped", {"", 17}).toInt(), 16);
    }
};

QTEST_GUILESS_MAIN(TestDockKeys)
#include "test-dock-keys.moc"
