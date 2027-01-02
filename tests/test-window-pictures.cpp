#include <QtTest>

#include <QJsonArray>

#include "stand-in-compositor.hpp"
#include "window-pictures.hpp"

// the windows with their pictures, as the overview, the switcher and a program's windows get them
class TestWindowPictures : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;

    static QJsonObject screen(int id, const QString& name, int desktop)
    {
        return {{"id", id}, {"name", name}, {"geometry", QJsonObject{{"width", 1000}, {"height", 800}}},
            {"workspace", QJsonObject{{"x", desktop}, {"y", 0}, {"grid_width", 3}}}};
    }

    static QJsonObject window(int id, const QString& appId, int screen, int x, bool minimized = false, const QString& role = "toplevel")
    {
        return {{"id", id}, {"app-id", appId}, {"title", QString("%1 %2").arg(appId).arg(id)}, {"role", role}, {"mapped", true},
            {"minimized", minimized}, {"output-id", screen}, {"last-focus-timestamp", 100 - id},
            {"geometry", QJsonObject{{"x", x}, {"y", 10}, {"width", 200}, {"height", 100}}}};
    }

    static QHash<QString, QJsonObject> answers()
    {
        return {{"window-rules/list-outputs", {{"list", QJsonArray{screen(1, "DP-1", 0), screen(2, "DP-2", 1)}}}},
            {"window-rules/list-views", {{"list", QJsonArray{window(4, "mail", 1, 50), window(5, "mail", 2, 1200), window(6, "chat", 1, 300),
                                             window(7, "mail", 1, 60, true), window(8, "chat", 1, 70, true), window(9, "panel", 1, 0, false, "desktop")}}}},
            {"window-rules/view-info", {{"info", window(5, "mail", 2, 1200)}}},
            {"window-rules/output-info", screen(2, "DP-2", 1)}};
    }

    static QStringList titles(const QVariantList& windows)
    {
        QStringList all;
        for (const QVariant& window : windows)
        {
            all.append(window.toMap().value("title").toString());
        }
        return all;
    }

    static QStringList methods(const Compositor& compositor)
    {
        QStringList all;
        for (const QJsonObject& question : compositor.asked)
        {
            all.append(question.value("method").toString());
        }
        return all;
    }

  private slots:
    // the last used is the last, which is drawn on top
    void theOverviewHasEveryWindowInView()
    {
        Compositor compositor(answers());
        WindowPictures pictures;
        pictures.setProperty("folder", folder.path());
        QSignalSpy taken(&pictures, &WindowPictures::overviewTaken);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pictures.takeOverview(500);
        QVERIFY(taken.wait(3000));
        QCOMPARE(titles(taken.first().first().toList()), QStringList({"chat 6", "mail 5", "mail 4"}));
        QCOMPARE(taken.first().at(1).toMap().value("current").toInt(), 0);
        pictures.takeOverview(500, "chat");
        QVERIFY(taken.wait(3000));
        QCOMPARE(titles(taken.last().first().toList()), QStringList{"chat 6"});
    }

    void aProgramsWindowsComeWithItsMinimizedOnes()
    {
        Compositor compositor(answers());
        WindowPictures pictures;
        pictures.setProperty("folder", folder.path());
        QSignalSpy taken(&pictures, &WindowPictures::overviewTaken);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pictures.takeWithMinimized(500, {"mail", "mail-compose"});
        QVERIFY(taken.wait(3000));
        const QVariantList windows = taken.first().first().toList();
        QCOMPARE(titles(windows), QStringList({"mail 7", "chat 6", "mail 5", "mail 4"}));
        const QVariantMap minimized = windows[0].toMap(), other = windows[2].toMap();
        QCOMPARE(minimized.value("minimized").toBool(), true);
        QCOMPARE(other.value("minimized").toBool(), false);
        QCOMPARE(other.value("screen").toString(), QString("DP-2"));
        // one desktop to the right of the one shown there
        QCOMPARE(other.value("desktop").toInt(), 2);
        QCOMPARE(minimized.value("screen").toString(), QString("DP-1"));
    }

    // one that was never drawn has no picture, and is still there to be chosen
    void aMinimizedOneWithNoPictureIsKept()
    {
        QHash<QString, QJsonObject> all = answers();
        all.insert("window-pictures/write", {{"error", "no picture"}});
        Compositor compositor(all);
        WindowPictures pictures;
        pictures.setProperty("folder", folder.path());
        QSignalSpy taken(&pictures, &WindowPictures::overviewTaken);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pictures.takeWithMinimized(500, {"mail"});
        QVERIFY(taken.wait(3000));
        const QVariantList windows = taken.first().first().toList();
        QCOMPARE(titles(windows), QStringList{"mail 7"});
        QCOMPARE(windows[0].toMap().value("picture").toString(), QString());
    }

    void withNoWindowsItSaysSoToo()
    {
        QHash<QString, QJsonObject> all = answers();
        all.insert("window-rules/list-views", {{"list", QJsonArray{}}});
        Compositor compositor(all);
        WindowPictures pictures;
        pictures.setProperty("folder", folder.path());
        QSignalSpy taken(&pictures, &WindowPictures::overviewTaken);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pictures.takeWithMinimized(500, {"mail"});
        QVERIFY(taken.wait(3000));
        QVERIFY(taken.first().first().toList().isEmpty());
    }

    // one on another desktop is out of sight until that desktop is shown
    void aWindowIsReachedOnItsDesktop()
    {
        Compositor compositor(answers());
        WindowPictures pictures;
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pictures.goTo(5, 100);
        QTRY_VERIFY_WITH_TIMEOUT(methods(compositor).contains("vswitch/set-workspace"), 2000);
        const int switched = int(methods(compositor).indexOf("vswitch/set-workspace"));
        QCOMPARE(compositor.asked[switched].value("data").toObject().value("x").toInt(), 2);
        QVERIFY(!methods(compositor).contains("window-rules/focus-view"));
        QTRY_VERIFY_WITH_TIMEOUT(methods(compositor).contains("window-rules/focus-view"), 2000);
        QCOMPARE(compositor.asked[methods(compositor).indexOf("window-rules/focus-view")].value("data").toObject().value("id").toInt(), 5);
    }
};

QTEST_GUILESS_MAIN(TestWindowPictures)
#include "test-window-pictures.moc"
