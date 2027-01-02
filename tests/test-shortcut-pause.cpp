#include <QtTest>

#include "shortcut-pause.hpp"
#include "stand-in-compositor.hpp"

// the compositor gives the shortcuts back after a while, so a longer pause is asked for anew
class TestShortcutPause : public QObject
{
    Q_OBJECT

  private:
    static QStringList asked(const Compositor& compositor)
    {
        QStringList all;
        for (const QJsonObject& question : compositor.asked)
        {
            all.append(question.value("method").toString().section('/', 1));
        }
        return all;
    }

  private slots:
    void itIsRenewedForAsLongAsItIsWanted()
    {
        Compositor compositor({});
        ShortcutPause pause;
        pause.setRenewal(50);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pause.setPaused(true);
        QTRY_VERIFY_WITH_TIMEOUT(asked(compositor).count("start") >= 3, 2000);
        QCOMPARE(asked(compositor).count("stop"), 0);
        pause.setPaused(false);
        QTRY_COMPARE_WITH_TIMEOUT(asked(compositor).last(), QString("stop"), 2000);
        const int starts = int(asked(compositor).count("start"));
        QTest::qWait(200);
        QCOMPARE(int(asked(compositor).count("start")), starts);
        QCOMPARE(asked(compositor).count("stop"), 1);
    }

    void aShortOneAsksOnce()
    {
        Compositor compositor({});
        ShortcutPause pause;
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pause.setPaused(true);
        QTest::qWait(200);
        pause.setPaused(false);
        QTRY_COMPARE_WITH_TIMEOUT(asked(compositor), QStringList({"start", "stop"}), 2000);
    }

    void nothingIsAskedWithoutIt()
    {
        Compositor compositor({});
        ShortcutPause pause;
        pause.setRenewal(50);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        QTest::qWait(200);
        QVERIFY(asked(compositor).isEmpty());
    }

    // another program records a shortcut, its time is not to be taken from it by asking on
    void refusedItIsLeftAlone()
    {
        Compositor compositor({{"shortcut-capture/start", {{"error", "another program is recording a shortcut"}}}});
        ShortcutPause pause;
        pause.setRenewal(50);
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        pause.setPaused(true);
        QTest::qWait(300);
        QCOMPARE(asked(compositor).count("start"), 1);
    }
};

QTEST_GUILESS_MAIN(TestShortcutPause)
#include "test-shortcut-pause.moc"
