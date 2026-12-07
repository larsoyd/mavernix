#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

class TestAppGridGroups : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    static QVariantMap app(const QString& id, const QStringList& categories)
    {
        return {{QStringLiteral("id"), id}, {QStringLiteral("categories"), categories}};
    }

    static QVariantList folders()
    {
        const auto folder = [](const QString& title, const QStringList& categories) {
            return QVariantMap{{QStringLiteral("title"), title}, {QStringLiteral("categories"), categories}};
        };
        return {folder(QStringLiteral("Utilities"), {QStringLiteral("Utility")}),
            folder(QStringLiteral("Games"), {QStringLiteral("Game")}),
            folder(QStringLiteral("Sound & Video"), {QStringLiteral("AudioVideo"), QStringLiteral("Audio")})};
    }

    QVariantList arranged(const QVariantList& apps, int perFolder = 28)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "arranged", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, QVariant(apps)), Q_ARG(QVariant, QVariant(folders())), Q_ARG(QVariant, perFolder));
        return called ? result.toList() : QVariantList{QStringLiteral("not called")};
    }

    QVariantMap band(int gridTop, int rowPitch, int rows, int folderRow, int bandRows)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "band", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, QVariant(QVariantList{gridTop, rowPitch, rows, folderRow, bandRows})));
        return called ? result.toMap() : QVariantMap{{QStringLiteral("error"), QStringLiteral("not called")}};
    }

    // each item as "id" or "title: id id" so a whole arrangement reads in one compare
    static QStringList spelled(const QVariantList& items)
    {
        QStringList out;
        for (const QVariant& item : items) {
            const QVariantMap map = item.toMap();
            if (!map.value(QStringLiteral("folder")).toBool()) {
                out << map.value(QStringLiteral("id")).toString();
                continue;
            }
            QStringList ids;
            for (const QVariant& entry : map.value(QStringLiteral("entries")).toList()) {
                ids << entry.toMap().value(QStringLiteral("id")).toString();
            }
            out << map.value(QStringLiteral("title")).toString() + QStringLiteral(": ") + ids.join(QLatin1Char(' '));
        }
        return out;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/AppGridGroups.js\" as AppGridGroups\n"
                          "import \"file://" SHELL_DIR "/AppGridLayout.js\" as AppGridLayout\n"
                          "QtObject {\n"
                          "  function arranged(apps, folders, perFolder) {\n"
                          "    return AppGridGroups.arranged(apps, folders, perFolder, \"%1 (Other)\") }\n"
                          "  function band(a) { return AppGridLayout.folderBand(a[0], a[1], a[2], a[3], a[4]) }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void anAppGoesToTheFolderOfTheFirstCategoryTheTableKnows()
    {
        const QStringList got = spelled(arranged({app(QStringLiteral("chess"), {"Qt", "KDE", "Game", "Utility"}),
            app(QStringLiteral("mines"), {"Game"}), app(QStringLiteral("calc"), {"Utility", "Game"}),
            app(QStringLiteral("notes"), {"Utility"})}));
        QCOMPARE(got, QStringList({"Games: chess mines", "Utilities: calc notes"}));
    }

    void appsNoFolderTakesComeFirstInTheirOwnOrder()
    {
        const QStringList got = spelled(arranged({app(QStringLiteral("zed"), {"Development"}),
            app(QStringLiteral("chess"), {"Game"}), app(QStringLiteral("bare"), {}),
            app(QStringLiteral("mines"), {"Game"}), app(QStringLiteral("alpha"), {"Office"})}));
        QCOMPARE(got, QStringList({"zed", "bare", "alpha", "Games: chess mines"}));
    }

    void foldersComeInTheOrderOfTheirTitles()
    {
        const QStringList got = spelled(arranged({app(QStringLiteral("a"), {"Utility"}),
            app(QStringLiteral("b"), {"Audio"}), app(QStringLiteral("c"), {"Game"}), app(QStringLiteral("d"), {"Utility"}),
            app(QStringLiteral("e"), {"AudioVideo"}), app(QStringLiteral("f"), {"Game"})}));
        QCOMPARE(got, QStringList({"Games: c f", "Sound & Video: b e", "Utilities: a d"}));
    }

    void aFolderOfOneLeavesItsAppAmongTheLooseOnesInItsPlace()
    {
        const QStringList got = spelled(arranged({app(QStringLiteral("a"), {}), app(QStringLiteral("b"), {"Game"}),
            app(QStringLiteral("c"), {}), app(QStringLiteral("d"), {"Utility"}), app(QStringLiteral("e"), {"Utility"})}));
        QCOMPARE(got, QStringList({"a", "b", "c", "Utilities: d e"}));
    }

    // Launchpad cuts a folder past maxPerGroup into more, each titled "%@ (Other)"
    void aFolderPastItsSizeGoesOnInFoldersOfItsOverflow()
    {
        QVariantList apps;
        for (int index = 0; index < 7; ++index) {
            apps << app(QStringLiteral("g%1").arg(index), {"Game"});
        }
        const QStringList got = spelled(arranged(apps, 3));
        QCOMPARE(got, QStringList({"Games: g0 g1 g2", "Games (Other): g3 g4 g5", "Games (Other): g6"}));
    }

    void nothingInstalledGivesNothing()
    {
        QCOMPARE(arranged({}), QVariantList());
    }

    // guest capture at 1920x1080: page top 65, row pitch 173, the Other folder of 28 on the third
    // row, band line at 209 after everything moved up 355, band 723 tall with its line
    void aBandPastThePageLiftsItAndTheRowsAboveAsOnTheGuest()
    {
        const QVariantMap got = band(65, 173, 5, 2, 4);
        QCOMPARE(got.value(QStringLiteral("height")).toInt(), 30 + 4 * 173);
        QVERIFY2(qAbs(got.value(QStringLiteral("top")).toInt() - 209) <= 2, qPrintable(got.value("top").toString()));
        QVERIFY2(qAbs(got.value(QStringLiteral("shift")).toInt() - 355) <= 2, qPrintable(got.value("shift").toString()));
    }

    void aBandThatFitsOpensUnderItsFolderRow()
    {
        const QVariantMap got = band(65, 173, 5, 0, 2);
        QCOMPARE(got.value(QStringLiteral("shift")).toInt(), 0);
        QCOMPARE(got.value(QStringLiteral("top")).toInt(), 65 + 173 - 20);
        QCOMPARE(got.value(QStringLiteral("height")).toInt(), 30 + 2 * 173);
        QCOMPARE(got.value(QStringLiteral("titleRoom")).toInt(), 30);
    }

    // the row under the folder's starts where the band ends
    void theRowsBelowGoDownToTheBandsEnd()
    {
        for (int folderRow = 0; folderRow < 4; ++folderRow) {
            const QVariantMap got = band(65, 173, 5, folderRow, 2);
            const int nextRowTop = 65 + (folderRow + 1) * 173 + got.value(QStringLiteral("lower")).toInt();
            QCOMPARE(nextRowTop, got.value(QStringLiteral("top")).toInt() + got.value(QStringLiteral("height")).toInt());
        }
    }

    void aBandEndsAtThePagesBottomWhereverItsFolderIs()
    {
        for (int folderRow = 0; folderRow < 5; ++folderRow) {
            for (int bandRows = 1; bandRows <= 4; ++bandRows) {
                const QVariantMap got = band(65, 173, 5, folderRow, bandRows);
                const int bottom = got.value(QStringLiteral("top")).toInt() + got.value(QStringLiteral("height")).toInt();
                QVERIFY2(bottom <= 65 + 5 * 173, qPrintable(QStringLiteral("row %1 rows %2 bottom %3")
                                                                 .arg(folderRow).arg(bandRows).arg(bottom)));
                QVERIFY2(got.value(QStringLiteral("shift")).toInt() >= 0, qPrintable(QString::number(folderRow)));
            }
        }
    }
};

QTEST_GUILESS_MAIN(TestAppGridGroups)
#include "test-app-grid-groups.moc"
