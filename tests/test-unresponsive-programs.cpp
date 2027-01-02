#include <QtTest>

#include <QJsonArray>

#include "stand-in-compositor.hpp"
#include "unresponsive-programs.hpp"

class TestUnresponsivePrograms : public QObject
{
    Q_OBJECT

  private:
    static QJsonObject news(int id, const QString& appId, bool hangs)
    {
        return {{"event", "unresponsive-program"}, {"id", id}, {"app-id", appId}, {"hangs", hangs}};
    }

  private slots:
    void aProgramHangsWhileOneOfItsWindowsDoes()
    {
        Compositor compositor;
        UnresponsivePrograms programs;
        const QString mail = QStringLiteral("mail"), chat = QStringLiteral("chat");
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 1, 2000);
        QCOMPARE(compositor.asked.first().value("method").toString(), QStringLiteral("unresponsive-programs/watch"));
        compositor.send(news(3, mail, true));
        QTRY_VERIFY_WITH_TIMEOUT(programs.hangs({mail}, 0), 2000);
        QVERIFY(programs.hangs({chat, mail}, 0));
        QVERIFY(!programs.hangs({chat}, 0));
        QVERIFY(!programs.hangs({}, 0));
        QCOMPARE(programs.revision(), 1);
        compositor.send(news(4, mail, true));
        compositor.send(news(3, mail, false));
        QTRY_COMPARE_WITH_TIMEOUT(programs.revision(), 3, 2000);
        QVERIFY(programs.hangs({mail}, 0));
        compositor.send(news(4, mail, false));
        QTRY_VERIFY_WITH_TIMEOUT(!programs.hangs({mail}, 0), 2000);
        // what others are told of is none of ours
        compositor.send({{"event", "window-attention"}, {"id", 9}, {"app-id", chat}, {"hangs", true}});
        compositor.send(news(5, mail, true));
        QTRY_VERIFY_WITH_TIMEOUT(programs.hangs({mail}, 0), 2000);
        QVERIFY(!programs.hangs({chat}, 0));
    }

    void theCompositorIsAskedAboutAProgramByItsNames()
    {
        Compositor compositor;
        UnresponsivePrograms programs;
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 1, 2000);
        programs.ask({QStringLiteral("mail"), QStringLiteral("mail-compose")});
        programs.ask({});
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 2, 2000);
        QCOMPARE(compositor.asked.last().value("method").toString(), QStringLiteral("unresponsive-programs/ask"));
        QCOMPARE(compositor.asked.last().value("data").toObject().value("app_ids").toArray(), (QJsonArray{"mail", "mail-compose"}));
        QTest::qWait(100);
        QCOMPARE(compositor.asked.size(), 2);
    }

    void withoutTheCompositorNothingIsKnownToHang()
    {
        Compositor compositor;
        UnresponsivePrograms programs;
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 1, 2000);
        compositor.send(news(3, QStringLiteral("mail"), true));
        QTRY_VERIFY_WITH_TIMEOUT(programs.hangs({QStringLiteral("mail")}, 0), 2000);
        compositor.socket->abort();
        QTRY_VERIFY_WITH_TIMEOUT(!programs.hangs({QStringLiteral("mail")}, 0), 2000);
        QCOMPARE(programs.revision(), 2);
    }
};

QTEST_GUILESS_MAIN(TestUnresponsivePrograms)
#include "test-unresponsive-programs.moc"
