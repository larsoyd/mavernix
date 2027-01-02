#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// which row of a program's tray menu ends the program
class TestDockQuit : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    // a label starting with "!" is greyed, "-" a line, and "a>b" has b under a
    static QVariantList menu(const QStringList& labels)
    {
        QVariantList items;
        for (const QString& label : labels)
        {
            const QString own = label.section('>', 0, 0), under = label.section('>', 1);
            items.append(QVariantMap{{"id", int(items.size()) + 1}, {"label", own == "-" ? QString() : own.mid(own.startsWith('!') ? 1 : 0)},
                {"enabled", !own.startsWith('!')}, {"separator", own == "-"},
                {"children", under.isEmpty() ? QVariantList() : QVariantList{QVariantMap{{"id", 90}, {"label", under}, {"enabled", true},
                                                                   {"separator", false}, {"children", QVariantList()}}}}});
        }
        return items;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockQuit.js\" as DockQuit\n"
                          "QtObject { function row(items) { return DockQuit.row(items) } }\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void theRowThatEndsTheProgram_data()
    {
        QTest::addColumn<QStringList>("labels");
        QTest::addColumn<int>("row");
        QTest::newRow("Quit") << QStringList{"Open", "-", "Quit"} << 3;
        QTest::newRow("with its name") << QStringList{"Open Discord", "Mute", "Quit Discord"} << 3;
        QTest::newRow("Exit") << QStringList{"Store", "Library", "Exit Steam"} << 3;
        QTest::newRow("not first") << QStringList{"Connect", "Disconnect && quit"} << 2;
        QTest::newRow("small letters") << QStringList{"open", "exit"} << 2;
        QTest::newRow("the last of two") << QStringList{"Quit after this song", "-", "Quit"} << 3;
        QTest::newRow("part of a word") << QStringList{"Exited calls", "Existing", "Quite loud"} << -1;
        QTest::newRow("greyed") << QStringList{"Open", "!Quit"} << -1;
        QTest::newRow("a menu of its own") << QStringList{"Quit>Now"} << -1;
        QTest::newRow("none") << QStringList{"Open", "Close to Tray"} << -1;
        QTest::newRow("empty") << QStringList{} << -1;
    }

    void theRowThatEndsTheProgram()
    {
        QFETCH(QStringList, labels);
        QFETCH(int, row);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "row", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, menu(labels)));
        QCOMPARE(result.toInt(), row);
    }
};

QTEST_GUILESS_MAIN(TestDockQuit)
#include "test-dock-quit.moc"
