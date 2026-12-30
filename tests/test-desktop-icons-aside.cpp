#include <QElapsedTimer>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QQuickItem>
#include <QtTest>

#include <memory>

// the icons fade over 400 ms here, long enough to sample on the way
class TestDesktopIconsAside : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> aside;

    bool make(const QVariantMap& start)
    {
        QQmlComponent component(&engine, QUrl::fromLocalFile(QStringLiteral(SHELL_DIR "/DesktopIconsAside.qml")));
        QVariantMap properties{{"wanted", true}, {"known", true}, {"windowOpen", false}, {"inUse", false},
            {"duration", 400}};
        properties.insert(start);
        aside.reset(component.createWithInitialProperties(properties));
        if (aside == nullptr)
        {
            QTest::qFail(qPrintable(component.errorString()), __FILE__, __LINE__);
            return false;
        }
        return true;
    }

    double strength() { return aside->property("strength").toDouble(); }
    bool away() { return aside->property("away").toBool(); }

  private slots:
    void cleanup() { aside.reset(); }

    void theyAreAwayOnlyBehindAWindow_data()
    {
        QTest::addColumn<bool>("wanted");
        QTest::addColumn<bool>("known");
        QTest::addColumn<bool>("windowOpen");
        QTest::addColumn<bool>("inUse");
        QTest::addColumn<bool>("away");
        QTest::newRow("no window") << true << true << false << false << false;
        QTest::newRow("a window") << true << true << true << false << true;
        QTest::newRow("a window while an icon is in use") << true << true << true << true << false;
        QTest::newRow("a window with the choice off") << false << true << true << false << false;
        QTest::newRow("nothing known yet") << true << false << false << false << true;
        QTest::newRow("nothing known yet with the choice off") << false << false << false << false << false;
    }

    // what holds at the start is there at once, so a restarted shell flashes no icons behind a window
    void theyAreAwayOnlyBehindAWindow()
    {
        QFETCH(bool, wanted);
        QFETCH(bool, known);
        QFETCH(bool, windowOpen);
        QFETCH(bool, inUse);
        QFETCH(bool, away);
        QVERIFY(make({{"wanted", wanted}, {"known", known}, {"windowOpen", windowOpen}, {"inUse", inUse}}));
        QCOMPARE(this->away(), away);
        QCOMPARE(strength(), away ? 0.0 : 1.0);
    }

    void theyFadeEachWay_data()
    {
        QTest::addColumn<bool>("opens");
        QTest::newRow("out as a window opens") << true;
        QTest::newRow("in as the last one closes") << false;
    }

    void theyFadeEachWay()
    {
        QFETCH(bool, opens);
        QVERIFY(make({{"windowOpen", !opens}}));
        QElapsedTimer since;
        since.start();
        aside->setProperty("windowOpen", opens);
        // input follows at once, the picture takes its time
        QCOMPARE(away(), opens);
        double last = opens ? 1.0 : 0.0;
        int between = 0;
        while (since.elapsed() < 330)
        {
            QTest::qWait(20);
            const double now = strength();
            QVERIFY2(opens ? now <= last : now >= last, qPrintable(QStringLiteral("%1 after %2").arg(now).arg(last)));
            QVERIFY2(qAbs(now - last) < 0.35, qPrintable(QStringLiteral("%1 after %2").arg(now).arg(last)));
            between += now > 0.02 && now < 0.98 ? 1 : 0;
            last = now;
        }
        QVERIFY2(between >= 5, qPrintable(QString::number(between)));
        QTRY_COMPARE_WITH_TIMEOUT(strength(), opens ? 0.0 : 1.0, 1000);
        QVERIFY2(since.elapsed() >= 380, qPrintable(QString::number(since.elapsed())));
    }

    // eased at both ends, so the middle of the time takes most of the way
    void theFadeIsEased()
    {
        QVERIFY(make({}));
        QElapsedTimer since;
        since.start();
        aside->setProperty("windowOpen", true);
        double quarter = 1;
        double last_quarter = 1;
        while (since.elapsed() < 390)
        {
            QTest::qWait(5);
            if (since.elapsed() <= 100)
            {
                quarter = strength();
            }
            else if (since.elapsed() <= 300)
            {
                last_quarter = strength();
            }
        }
        QVERIFY2(quarter > 0.82 && quarter < 1, qPrintable(QString::number(quarter)));
        QVERIFY2(last_quarter < 0.2 && last_quarter > 0, qPrintable(QString::number(last_quarter)));
    }

    void aWindowThatClosesMidwayTurnsTheFadeAround()
    {
        QVERIFY(make({}));
        aside->setProperty("windowOpen", true);
        QTRY_VERIFY(strength() < 0.7);
        const double turned = strength();
        aside->setProperty("windowOpen", false);
        QVERIFY2(qAbs(strength() - turned) < 0.1, qPrintable(QString::number(strength())));
        QTRY_COMPARE_WITH_TIMEOUT(strength(), 1.0, 1000);
    }

    void withNoTimeTheyGoAtOnce()
    {
        QVERIFY(make({{"duration", 0}}));
        aside->setProperty("windowOpen", true);
        QTRY_COMPARE_WITH_TIMEOUT(strength(), 0.0, 50);
    }
};

QTEST_MAIN(TestDesktopIconsAside)
#include "test-desktop-icons-aside.moc"
