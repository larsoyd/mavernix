#include <QtTest>

#include <QFile>
#include <QJSEngine>

// which entry a key goes to in an open folder of the dock, and the sizes its grid can be given
class TestFolderKeys : public QObject
{
    Q_OBJECT

    QJSEngine engine;

    void load(const char* name)
    {
        QFile file(QStringLiteral(SHELL_DIR "/") + QLatin1String(name));
        QVERIFY2(file.open(QIODevice::ReadOnly), name);
        const QString code = QString::fromUtf8(file.readAll()).remove(QStringLiteral(".pragma library"));
        const QJSValue result = engine.evaluate(code, QLatin1String(name));
        QVERIFY2(!result.isError(), qPrintable(result.toString()));
    }

    QJSValue ask(const QString& expression)
    {
        const QJSValue result = engine.evaluate(expression);
        if (result.isError())
        {
            qWarning().noquote() << expression << result.toString();
        }
        return result;
    }

  private slots:
    void initTestCase()
    {
        load("FolderKeys.js");
        load("FolderGridLayout.js");
        load("StackPreviewLayout.js");
    }

    void aGridGoes_data()
    {
        // ten entries in rows of four, of which the second and third row are in view
        QTest::addColumn<QString>("key");
        QTest::addColumn<int>("from");
        QTest::addColumn<int>("to");
        QTest::newRow("right") << "right" << 4 << 5;
        QTest::newRow("right to the next row") << "right" << 3 << 4;
        QTest::newRow("right at the end stays") << "right" << 9 << 9;
        QTest::newRow("left") << "left" << 5 << 4;
        QTest::newRow("left at the start stays") << "left" << 0 << 0;
        QTest::newRow("down") << "down" << 1 << 5;
        QTest::newRow("down past the last row stays") << "down" << 7 << 7;
        QTest::newRow("down into the last row") << "down" << 5 << 9;
        QTest::newRow("up") << "up" << 9 << 5;
        QTest::newRow("up past the first row stays") << "up" << 2 << 2;
        QTest::newRow("tab") << "tab" << 4 << 5;
        QTest::newRow("tab goes round") << "tab" << 9 << 0;
        QTest::newRow("shift tab") << "backtab" << 5 << 4;
        QTest::newRow("shift tab goes round") << "backtab" << 0 << 9;
        // with none chosen it begins with what is in view
        QTest::newRow("first right") << "right" << -1 << 4;
        QTest::newRow("first down") << "down" << -1 << 4;
        QTest::newRow("first tab") << "tab" << -1 << 4;
        QTest::newRow("first left") << "left" << -1 << 9;
        QTest::newRow("first up") << "up" << -1 << 9;
        QTest::newRow("first shift tab") << "backtab" << -1 << 9;
        QTest::newRow("another key") << "home" << 4 << 4;
    }
    void aGridGoes()
    {
        QFETCH(QString, key);
        QFETCH(int, from);
        QFETCH(int, to);
        QCOMPARE(ask(QStringLiteral("inGrid('%1', %2, { count: 10, columns: 4, first: 4, last: 11 })")
                         .arg(key).arg(from)).toInt(), to);
    }

    void aFanGoes_data()
    {
        // entry 0 stands nearest to the dock
        QTest::addColumn<QString>("key");
        QTest::addColumn<int>("from");
        QTest::addColumn<int>("to");
        QTest::newRow("up") << "up" << 1 << 2;
        QTest::newRow("up at the top stays") << "up" << 5 << 5;
        QTest::newRow("right is up") << "right" << 1 << 2;
        QTest::newRow("down") << "down" << 2 << 1;
        QTest::newRow("down at the foot stays") << "down" << 0 << 0;
        QTest::newRow("left is down") << "left" << 2 << 1;
        QTest::newRow("tab") << "tab" << 2 << 3;
        QTest::newRow("tab goes round") << "tab" << 5 << 0;
        QTest::newRow("shift tab goes round") << "backtab" << 0 << 5;
        QTest::newRow("first up") << "up" << -1 << 0;
        QTest::newRow("first tab") << "tab" << -1 << 0;
        QTest::newRow("first down") << "down" << -1 << 5;
        QTest::newRow("first shift tab") << "backtab" << -1 << 5;
        QTest::newRow("another key") << "end" << 3 << 3;
    }
    void aFanGoes()
    {
        QFETCH(QString, key);
        QFETCH(int, from);
        QFETCH(int, to);
        QCOMPARE(ask(QStringLiteral("inFan('%1', %2, 6)").arg(key).arg(from)).toInt(), to);
    }

    void nothingToGoTo()
    {
        QCOMPARE(ask("inGrid('right', -1, { count: 0, columns: 1, first: 0, last: 0 })").toInt(), -1);
        QCOMPARE(ask("inFan('down', -1, 0)").toInt(), -1);
        QCOMPARE(ask("inGrid('down', -1, { count: 1, columns: 1, first: 0, last: 3 })").toInt(), 0);
    }

    void sizesGoInSteps_data()
    {
        // undefined fits the screen and counts as 128
        QTest::addColumn<QString>("from");
        QTest::addColumn<int>("by");
        QTest::addColumn<int>("to");
        QTest::newRow("larger than fitting") << "undefined" << 1 << 144;
        QTest::newRow("smaller than fitting") << "undefined" << -1 << 112;
        QTest::newRow("larger") << "144" << 1 << 160;
        QTest::newRow("largest") << "512" << 1 << 512;
        QTest::newRow("up to the largest") << "496" << 1 << 512;
        QTest::newRow("smallest") << "80" << -1 << 80;
        QTest::newRow("down to the smallest") << "96" << -1 << 80;
        QTest::newRow("from between two") << "150" << 1 << 160;
        QTest::newRow("from between two, near the next") << "155" << 1 << 160;
        QTest::newRow("from between two, down") << "150" << -1 << 144;
        QTest::newRow("from a wrong one") << "9000" << -1 << 496;
        QTest::newRow("from no number") << "'big'" << 1 << 144;
    }
    void sizesGoInSteps()
    {
        QFETCH(QString, from);
        QFETCH(int, by);
        QFETCH(int, to);
        QCOMPARE(ask(QStringLiteral("resized(%1, %2)").arg(from).arg(by)).toInt(), to);
    }

    void aChosenSizeMovesWhatLiesInTheCell()
    {
        // the room around the icon and under it stays, only the icon grows
        const QString looks = "{ cell_width: 128, cell_height: 120, icon_size: 100, label_baseline: 111, label_width: 116, other: 5 }";
        const auto value = [&](const char* size, const char* key) {
            return ask(QStringLiteral("sized(%1, %2).%3").arg(looks, QLatin1String(size), QLatin1String(key))).toInt();
        };
        QCOMPARE(value("160", "cell_width"), 160);
        QCOMPARE(value("160", "cell_height"), 152);
        QCOMPARE(value("160", "icon_size"), 132);
        QCOMPARE(value("160", "label_baseline"), 143);
        QCOMPARE(value("160", "label_width"), 148);
        QCOMPARE(value("160", "other"), 5);
        QCOMPARE(value("80", "icon_size"), 52);
        QCOMPARE(value("undefined", "cell_width"), 128);
        QCOMPARE(value("undefined", "icon_size"), 100);
        // what the config has wrong fits the nearest right one
        QCOMPARE(value("20", "cell_width"), 80);
        QCOMPARE(value("9000", "cell_width"), 512);
        QCOMPARE(value("'big'", "cell_width"), 128);
        // a theme that says less keeps the grid's own numbers
        QCOMPARE(ask("sized({}, 112).cell_width").toInt(), 112);
        QCOMPARE(ask("sized({}, 128).icon_size").toInt(), 80);
    }

    void aPreviewStandsBesideItsEntry_data()
    {
        // a screen of 1000 by 600 with 40 kept free all around, an arrow of 10
        QTest::addColumn<QString>("aim");
        QTest::addColumn<QString>("wanted");
        QTest::addColumn<bool>("scales");
        QTest::addColumn<QString>("place");
        const QString middle = "{x:400,y:300,width:100,height:100}";
        QTest::newRow("right of it") << middle << "{width:200,height:100}" << true << "510 300 200 100 left 50";
        QTest::newRow("as wide as the room") << middle << "{width:450,height:100}" << true << "510 300 450 100 left 50";
        QTest::newRow("as wide as the lesser room") << "{x:700,y:300,width:100,height:100}" << "{width:150,height:100}"
                                                    << true << "810 300 150 100 left 50";
        // one more does not fit, and there is more room on the right
        QTest::newRow("shrunk to the room") << middle << "{width:900,height:400}" << true << "510 250 450 200 left 100";
        QTest::newRow("left where that is wider") << "{x:700,y:300,width:100,height:100}" << "{width:1300,height:650}"
                                                 << true << "40 188 650 325 right 162";
        QTest::newRow("kept above the foot") << "{x:400,y:500,width:100,height:100}" << "{width:200,height:300}"
                                             << true << "510 260 200 300 left 290";
        QTest::newRow("kept below the top") << "{x:400,y:0,width:100,height:60}" << "{width:200,height:300}"
                                            << true << "510 40 200 300 left 0";
        QTest::newRow("shrunk to the height") << middle << "{width:300,height:1040}" << true << "510 40 150 520 left 310";
        QTest::newRow("cut where it does not scale") << middle << "{width:900,height:800}" << false
                                                    << "510 40 450 520 left 310";
        QTest::newRow("never of no size") << "{x:0,y:0,width:1000,height:600}" << "{width:200,height:100}" << false
                                          << "1010 250 1 100 left 50";
    }
    void aPreviewStandsBesideItsEntry()
    {
        QFETCH(QString, aim);
        QFETCH(QString, wanted);
        QFETCH(bool, scales);
        QFETCH(QString, place);
        const QString free = "{x:40,y:40,width:920,height:520}";
        QCOMPARE(ask(QStringLiteral("(p => [p.x, p.y, p.width, p.height, p.edge, p.tipY].join(' '))(place(%1, %2, %3, 10, %4))")
                         .arg(aim, wanted, free, scales ? "true" : "false")).toString(), place);
    }

    void aFileIsNamedInAnAddress_data()
    {
        QTest::addColumn<QString>("path");
        QTest::addColumn<QString>("address");
        QTest::newRow("plain") << "/home/me/a.txt" << "file:///home/me/a.txt";
        QTest::newRow("a space") << "/a b/c d" << "file:///a%20b/c%20d";
        QTest::newRow("signs") << "/a#b?c%d" << "file:///a%23b%3Fc%25d";
        QTest::newRow("letters") << QStringLiteral("/bl\u00e5") << "file:///bl%C3%A5";
    }
    void aFileIsNamedInAnAddress()
    {
        QFETCH(QString, path);
        QFETCH(QString, address);
        QCOMPARE(ask(QStringLiteral("addressOf(%1)").arg(QString::fromUtf8(
                     QJsonDocument(QJsonArray{path}).toJson(QJsonDocument::Compact)).mid(1).chopped(1))).toString(), address);
    }
};

QTEST_GUILESS_MAIN(TestFolderKeys)
#include "test-folder-keys.moc"
