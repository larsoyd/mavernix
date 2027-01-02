#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>
#include <vector>

// what a file held over the dock would go to: into a tile, or between two
class TestDockDrop : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    QVariant call(const char* function, const QVariantList& arguments)
    {
        QVariant result;
        if (!QMetaObject::invokeMethod(probe.get(), "call", Q_RETURN_ARG(QVariant, result),
                Q_ARG(QVariant, QString(function)), Q_ARG(QVariant, QVariant(arguments))))
        {
            qFatal("no probe");
        }
        return result;
    }

    // tiles of 66 from a place on, one letter each: p and f take the file, x does not
    static QVariantList tiles(const QString& kinds, double from)
    {
        QVariantList made;
        for (const QChar kind : kinds)
        {
            made.append(QVariantMap{{"left", from}, {"right", from + 66}, {"takes", kind != 'x'}});
            from += 66;
        }
        return made;
    }

    // "tile/gap", a dash for neither, given the gap that is open now
    static const int CLOSED = -1;
    QString aim(const QVariantList& row, double x, double last, int gap, bool still = false)
    {
        const QVariantMap found = call("aim", {QVariant(row), x, last, gap, still}).toMap();
        const auto word = [&found](const char* key) {
            const int at = found.value(key, -2).toInt();
            return at == -1 ? QStringLiteral("-") : QString::number(at);
        };
        return word("tile") + "/" + word("gap");
    }

    // the lines of a kind that the proved rules answered, as what was asked and the answer
    struct case_t
    {
        QByteArray line;
        std::vector<int> asked;
        std::vector<int> answer;
    };
    static std::vector<case_t> cases(const QByteArray& kind)
    {
        QFile file(qEnvironmentVariable("LAYOUT_CASES", QStringLiteral(LAYOUT_CASES)));
        std::vector<case_t> found;
        if (!file.open(QIODevice::ReadOnly))
        {
            return found;
        }
        while (!file.atEnd())
        {
            const QByteArray line = file.readLine().trimmed();
            const QByteArrayList words = line.split(' ');
            if (words.first() != kind)
            {
                continue;
            }
            case_t one{line, {}, {}};
            const qsizetype equals = words.indexOf("=");
            for (qsizetype i = 1; i < words.size(); ++i)
            {
                if (i != equals)
                {
                    (i < equals ? one.asked : one.answer).push_back(words[i].toInt());
                }
            }
            found.push_back(one);
        }
        return found;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockDrop.js\" as DockDrop\n"
                          "import \"file://" SHELL_DIR "/DroppedFiles.js\" as DroppedFiles\n"
                          "QtObject {\n"
                          "  function call(name, a) { return (DockDrop[name] ?? DroppedFiles[name])(...a) }\n"
                          "  function dropped(offers) {\n"
                          "    return DroppedFiles.contents({ getDataAsString: format => offers[format] ?? \"\" })\n"
                          "  }\n"
                          "}\n",
            QUrl("file://" SHELL_DIR "/probe.qml"));
        probe.reset(component.create());
        QVERIFY2(probe, qPrintable(component.errorString()));
    }

    // one folder of 66 at 1473, come down on from above
    void aClosedRowGivesATileItsMiddleHalf_data()
    {
        QTest::addColumn<double>("x");
        QTest::addColumn<QString>("goes");
        QTest::newRow("left of it") << 1470.0 << "-/0";
        QTest::newRow("its left quarter") << 1488.0 << "-/0";
        QTest::newRow("where its middle begins") << 1490.0 << "0/-";
        QTest::newRow("its middle") << 1506.0 << "0/-";
        QTest::newRow("where its middle ends") << 1522.0 << "0/-";
        QTest::newRow("its right quarter") << 1524.0 << "-/1";
        QTest::newRow("right of it") << 1542.0 << "-/1";
    }
    void aClosedRowGivesATileItsMiddleHalf()
    {
        QFETCH(double, x);
        QFETCH(QString, goes);
        QCOMPARE(aim(tiles("f", 1473), x, x, CLOSED), goes);
    }

    // the same folder pushed aside to 1506 by an open gap
    void anOpenGapLeavesTheWholeTile_data()
    {
        QTest::addColumn<double>("x");
        QTest::addColumn<double>("last");
        QTest::addColumn<int>("gap");
        QTest::addColumn<QString>("goes");
        QTest::newRow("in the gap") << 1480.0 << 1480.0 << 0 << "-/0";
        QTest::newRow("its left edge, going right") << 1508.0 << 1500.0 << 0 << "0/0";
        QTest::newRow("past its middle, going right") << 1541.0 << 1537.0 << 0 << "0/0";
        QTest::newRow("just past its middle, at rest") << 1542.0 << 1542.0 << 0 << "0/1";
        QTest::newRow("its last quarter, going right") << 1556.0 << 1541.0 << 0 << "0/1";
        QTest::newRow("its middle, turning back before it was passed") << 1541.0 << 1545.0 << 0 << "0/0";
        QTest::newRow("before its last quarter, going left") << 1530.0 << 1550.0 << 1 << "0/1";
        QTest::newRow("its middle, turning back after it was passed") << 1530.0 << 1529.0 << 1 << "0/1";
        QTest::newRow("its first quarter, going left") << 1521.0 << 1530.0 << 1 << "0/0";
    }
    void anOpenGapLeavesTheWholeTile()
    {
        QFETCH(double, x);
        QFETCH(double, last);
        QFETCH(int, gap);
        QFETCH(QString, goes);
        QCOMPARE(aim(tiles("f", 1506), x, last, gap), goes);
    }

    // a hand that shakes over the middle of a tile, which would flicker from side to side
    void aShakingHandLeavesTheGapAlone()
    {
        for (const int gap : {1, 2})
        {
            double last = 100;
            for (const double x : {101.0, 99.0, 100.0, 98.0, 103.0, 97.0})
            {
                QCOMPARE(aim(tiles("xx", 0), x, last, gap), QStringLiteral("-/%1").arg(gap));
                last = x;
            }
        }
    }

    void aTileThatTakesNothingMakesRoom()
    {
        QCOMPARE(aim(tiles("x", 100), 130, 130, CLOSED), QStringLiteral("-/0"));
        QCOMPARE(aim(tiles("x", 100), 134, 134, CLOSED), QStringLiteral("-/1"));
        QCOMPARE(aim(tiles("x", 100), 134, 134, 0), QStringLiteral("-/1"));
    }

    void aHeldStillRowNeverParts()
    {
        for (const double x : {90.0, 103.0, 133.0, 163.0, 240.0})
        {
            for (const int gap : {CLOSED, 0, 1})
            {
                QVERIFY2(aim(tiles("fx", 100), x, x, gap, true).endsWith("/-"), qPrintable(QString::number(x)));
            }
        }
        // and the whole tile takes what is dropped on it
        QCOMPARE(aim(tiles("fx", 100), 103, 103, CLOSED, true), QStringLiteral("0/-"));
        QCOMPARE(aim(tiles("fx", 100), 170, 170, CLOSED, true), QStringLiteral("-/-"));
    }

    void theGapIsCountedAlongTheRow()
    {
        QCOMPARE(aim(tiles("fff", 0), 70, 70, CLOSED), QStringLiteral("-/1"));
        QCOMPARE(aim(tiles("fff", 0), 99, 99, CLOSED), QStringLiteral("1/-"));
        QCOMPARE(aim(tiles("fff", 0), 190, 190, CLOSED), QStringLiteral("-/3"));
        QCOMPARE(aim({}, 50, 50, CLOSED), QStringLiteral("-/0"));
    }

    void theKeysChooseWhatAFolderDoes_data()
    {
        QTest::addColumn<bool>("command");
        QTest::addColumn<bool>("option");
        QTest::addColumn<QString>("does");
        QTest::newRow("none") << false << false << "auto";
        QTest::newRow("option") << false << true << "copy";
        QTest::newRow("command") << true << false << "move";
        QTest::newRow("both") << true << true << "link";
    }
    void theKeysChooseWhatAFolderDoes()
    {
        QFETCH(bool, command);
        QFETCH(bool, option);
        QTEST(call("folderAction", {QVariantMap{{"super", command}, {"alt", option}}}).toString(), "does");
        QCOMPARE(call("folderAction", {QVariantMap{}}).toString(), QStringLiteral("auto"));
    }

    void onlyAMoveNeedsTheSourcesLeave_data()
    {
        QTest::addColumn<QString>("wanted");
        QTest::addColumn<QString>("without");
        QTest::newRow("left alone") << "auto" << "copy";
        QTest::newRow("a move") << "move" << "copy";
        QTest::newRow("a copy") << "copy" << "copy";
        QTest::newRow("a link") << "link" << "link";
    }
    void onlyAMoveNeedsTheSourcesLeave()
    {
        QFETCH(QString, wanted);
        QTEST(call("allowedAction", {wanted, false}).toString(), "without");
        QCOMPARE(call("allowedAction", {wanted, true}).toString(), wanted);
    }

    // a recorded place counts from 1, with 0 for none
    void theProvedRuleAimsTheSame()
    {
        const auto recorded = cases("hold");
        QVERIFY2(recorded.size() >= 200, "no recorded cases");
        for (const case_t& c : recorded)
        {
            QVariantList row;
            for (size_t i = 4; i + 2 < c.asked.size(); i += 3)
            {
                row.append(QVariantMap{
                    {"left", c.asked[i]}, {"right", c.asked[i + 1]}, {"takes", c.asked[i + 2] != 0}});
            }
            const QVariantMap found =
                call("aim", {QVariant(row), c.asked[0], c.asked[1], c.asked[2] - 1, c.asked[3] != 0}).toMap();
            const std::vector<int> got{found["tile"].toInt() + 1, found["gap"].toInt() + 1};
            QVERIFY2(got == c.answer,
                qPrintable(QStringLiteral("%1, got %2 %3").arg(QString(c.line)).arg(got[0]).arg(got[1])));
        }
    }

    void theProvedRuleActsTheSame()
    {
        const auto recorded = cases("drop");
        QCOMPARE(recorded.size(), size_t(8));
        const QStringList names{"auto", "move", "copy", "link"};
        for (const case_t& c : recorded)
        {
            const QVariantMap held{{"super", c.asked[0] != 0}, {"alt", c.asked[1] != 0}};
            const QString got =
                call("allowedAction", {call("folderAction", {held}), c.asked[2] != 0}).toString();
            QVERIFY2(got == names[c.answer[0]], qPrintable(QString(c.line) + ", got " + got));
        }
    }

    void filesAndAddressesAreToldApart()
    {
        const QVariantMap found = call("read", {"text/uri-list", "# a note\r\nfile:///home/a%20b.txt\r\nhttps://example.org/p?q=1\r\n"}).toMap();
        QCOMPARE(found.value("files").toStringList(), QStringList{"/home/a b.txt"});
        QCOMPARE(found.value("links").toList().size(), 1);
        QCOMPARE(found.value("links").toList().first().toMap().value("url").toString(), QStringLiteral("https://example.org/p?q=1"));
        QCOMPARE(found.value("links").toList().first().toMap().value("title").toString(), QStringLiteral("example.org"));
    }

    void plainWordsAreNothingToKeep()
    {
        const QVariantMap found = call("read", {"text/plain", "see https://example.org\nand / or"}).toMap();
        QCOMPARE(found.value("files").toList().size() + found.value("links").toList().size(), 0);
        QCOMPARE(call("read", {"text/plain", "/home/a b"}).toMap().value("files").toStringList(), QStringList{"/home/a b"});
        QCOMPARE(call("read", {"text/plain", "https://example.org/"}).toMap().value("links").toList().size(), 1);
        QCOMPARE(call("read", {"text/plain", "javascript:alert(1)"}).toMap().value("links").toList().size(), 0);
    }

    void aDropTakesItsTitleFromTheBrowser()
    {
        QVariant result;
        const QVariantMap offers{{"text/uri-list", "https://example.org/p\r\n"}, {"text/x-moz-url", "https://example.org/p\nA Page"}};
        QVERIFY(QMetaObject::invokeMethod(probe.get(), "dropped", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, QVariant(offers))));
        QCOMPARE(result.toMap().value("links").toList().first().toMap().value("title").toString(), QStringLiteral("A Page"));
        // a key in place of the files, as a failed transfer leaves it, falls through to the next kind
        const QVariantMap broken{{"text/uri-list", "x9f3"}, {"application/x-kde4-urilist", "file:///a"}};
        QVERIFY(QMetaObject::invokeMethod(probe.get(), "dropped", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, QVariant(broken))));
        QCOMPARE(result.toMap().value("files").toStringList(), QStringList{"/a"});
    }
};

QTEST_GUILESS_MAIN(TestDockDrop)
#include "test-dock-drop.moc"
