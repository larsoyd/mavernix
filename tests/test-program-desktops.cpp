#include <QtTest>

#include <QJsonArray>

#include "program-desktops.hpp"
#include "stand-in-compositor.hpp"

static QJsonObject screen(const QString& name, int desktop)
{
    return {{"name", name}, {"workspace", QJsonObject{{"x", desktop}, {"y", 0}, {"grid_width", 4}}}};
}

static const QHash<QString, QJsonObject> ANSWERS{
    {QStringLiteral("list-methods"), {{"methods", QJsonArray{"stipc/ping", "program-desktops/bring"}}}},
    {QStringLiteral("window-rules/list-outputs"), {{"list", QJsonArray{screen("DP-1", 2), screen("DP-2", 0)}}}},
};

class TestProgramDesktops : public QObject
{
    Q_OBJECT

  private slots:
    void theDesktopOfEachScreenIsKnownAndFollowed()
    {
        Compositor compositor(ANSWERS);
        ProgramDesktops desktops;
        QCOMPARE(desktops.shownOn(QStringLiteral("DP-1")), 1);
        QTRY_COMPARE_WITH_TIMEOUT(desktops.shownOn(QStringLiteral("DP-1")), 3, 2000);
        QCOMPARE(desktops.shownOn(QStringLiteral("DP-2")), 1);
        compositor.send({{"event", "another"}, {"output-data", screen("DP-2", 3)}});
        compositor.send({{"event", "wset-workspace-changed"}, {"output-data", screen("DP-2", 1)}});
        QTRY_COMPARE_WITH_TIMEOUT(desktops.shownOn(QStringLiteral("DP-2")), 2, 2000);
        QCOMPARE(desktops.shownOn(QStringLiteral("DP-1")), 3);
    }

    void aCompositorWithoutThePluginOffersNothing()
    {
        Compositor compositor(ANSWERS);
        compositor.answers[QStringLiteral("list-methods")] = {{"methods", QJsonArray{"stipc/ping"}}};
        ProgramDesktops desktops;
        QSignalSpy changes(&desktops, &ProgramDesktops::changed);
        QTRY_COMPARE_WITH_TIMEOUT(changes.size(), 1, 2000);
        QVERIFY(!desktops.offered());
    }

    void aProgramIsBroughtByItsNames()
    {
        Compositor compositor(ANSWERS);
        compositor.answers[QStringLiteral("program-desktops/bring")] = {{"result", "ok"}, {"brought", true}};
        ProgramDesktops desktops;
        QTRY_VERIFY_WITH_TIMEOUT(desktops.offered(), 2000);
        QSignalSpy none(&desktops, &ProgramDesktops::noneToBring);
        const int before = compositor.asked.size();
        desktops.bring({QStringLiteral("mail"), QStringLiteral("mail-beta")}, true);
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), before + 1, 2000);
        QCOMPARE(compositor.asked.last().value("method").toString(), QStringLiteral("program-desktops/bring"));
        QCOMPARE(compositor.asked.last().value("data").toObject(),
            (QJsonObject{{"app_ids", QJsonArray{"mail", "mail-beta"}}, {"next", true}}));
        QTest::qWait(50);
        QCOMPARE(none.size(), 0);
    }

    void withNoWindowThereTheDockIsTold()
    {
        Compositor compositor(ANSWERS);
        compositor.answers[QStringLiteral("program-desktops/bring")] = {{"result", "ok"}, {"brought", false}};
        ProgramDesktops desktops;
        QTRY_VERIFY_WITH_TIMEOUT(desktops.offered(), 2000);
        QSignalSpy none(&desktops, &ProgramDesktops::noneToBring);
        desktops.bring({QStringLiteral("mail")}, false);
        QTRY_COMPARE_WITH_TIMEOUT(none.size(), 1, 2000);
        QCOMPARE(none.first().first().toStringList(), QStringList{QStringLiteral("mail")});
    }
};

QTEST_GUILESS_MAIN(TestProgramDesktops)
#include "test-program-desktops.moc"
