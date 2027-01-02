#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// Command finds a program, Option hides the one left behind, both hide all others
class TestDockClicks : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockClicks.js\" as DockClicks\n"
                          "QtObject {\n"
                          "  function program(words) {\n"
                          "    const click = DockClicks.onProgram({ running: words.includes('running'), front: words.includes('front'),\n"
                          "        command: words.includes('command'), option: words.includes('option'), single: words.includes('single') })\n"
                          "    return click.act + (click.hides === '' ? '' : ', hides ' + click.hides)\n"
                          "  }\n"
                          "  function folder(words) {\n"
                          "    return DockClicks.onFolder({ command: words.includes('command'), option: words.includes('option') })\n"
                          "  }\n"
                          "  function scroll(words) {\n"
                          "    return DockClicks.onScroll({ forward: words.includes('forward'), opens: words.includes('opens'),\n"
                          "        shown: words.includes('shown'), other: words.includes('other') })\n"
                          "  }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void aProgram_data()
    {
        QTest::addColumn<QString>("state");
        QTest::addColumn<QString>("does");
        QTest::newRow("starts") << "" << "start";
        QTest::newRow("starts, whatever Option says") << "option" << "start";
        QTest::newRow("comes") << "running" << "come";
        QTest::newRow("in front") << "running front" << "come";
        QTest::newRow("Command finds it") << "running command" << "find";
        QTest::newRow("Command finds the one in front") << "running front command" << "find";
        QTest::newRow("Command finds an idle one") << "command" << "find";
        QTest::newRow("Option hides the one left") << "running option" << "come, hides left";
        QTest::newRow("Option hides the one in front itself") << "running front option" << "hide";
        QTest::newRow("both hide the others") << "running command option" << "come, hides others";
        QTest::newRow("both, already in front") << "running front command option" << "come, hides others";
        QTest::newRow("both start an idle one") << "command option" << "start";
        QTest::newRow("one program at a time") << "running single" << "come, hides others";
        QTest::newRow("one at a time, Option keeps the others") << "running single option" << "come";
        QTest::newRow("one at a time, Option on the one in front") << "running front single option" << "come";
        QTest::newRow("one at a time, both") << "running single command option" << "come, hides others";
        QTest::newRow("one at a time, the one in front") << "running front single" << "come";
        QTest::newRow("one at a time, started") << "single" << "start, hides others";
        QTest::newRow("one at a time, started with Option") << "single option" << "start";
    }

    void aProgram()
    {
        QFETCH(QString, state);
        QFETCH(QString, does);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "program", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, state.split(' ')));
        QCOMPARE(result.toString(), does);
    }

    void scrolling_data()
    {
        QTest::addColumn<QString>("state");
        QTest::addColumn<QString>("does");
        QTest::newRow("forward opens") << "forward opens" << "open";
        QTest::newRow("forward again leaves it open") << "forward opens shown" << "";
        QTest::newRow("forward on another goes to that one") << "forward opens other" << "open";
        QTest::newRow("forward on what has nothing to show") << "forward" << "";
        QTest::newRow("back closes") << "opens shown" << "close";
        QTest::newRow("back closes another's too") << "opens other" << "close";
        QTest::newRow("back with nothing open") << "opens" << "";
    }

    void scrolling()
    {
        QFETCH(QString, state);
        QFETCH(QString, does);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "scroll", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, state.split(' ')));
        QCOMPARE(result.toString(), does);
    }

    void aFolder_data()
    {
        QTest::addColumn<QString>("keys");
        QTest::addColumn<QString>("does");
        QTest::newRow("opens its stack") << "" << "stack";
        QTest::newRow("Option alone changes nothing") << "option" << "stack";
        QTest::newRow("Command finds it") << "command" << "find";
        QTest::newRow("both open it in the Finder") << "command option" << "open";
    }

    void aFolder()
    {
        QFETCH(QString, keys);
        QFETCH(QString, does);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "folder", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, keys.split(' ')));
        QCOMPARE(result.toString(), does);
    }
};

QTEST_GUILESS_MAIN(TestDockClicks)
#include "test-dock-clicks.moc"
