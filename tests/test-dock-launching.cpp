#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// a launch bounces until a window shows, bounce.longest_ms passes or its start ends
class TestDockLaunching : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    static constexpr double now = 1797283900000.0;

    static QVariantMap launch(double since, double until)
    {
        return {{"since", since}, {"until", until}};
    }

    QStringList left(const QVariantMap& launching, const QStringList& running, const QString& ends, double at = now)
    {
        QVariantMap runningIds;
        for (const QString& id : running) {
            runningIds.insert(id, true);
        }
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "left", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, QVariant(QVariantList{launching, runningIds, ends, at})));
        QStringList ids = result.toMap().keys();
        ids.sort();
        return ids;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockLayout.js\" as DockLayout\n"
                          "QtObject {\n"
                          "  function left(a) { return DockLayout.stillLaunching(a[0], a[1], a[2], a[3]) }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void aStartThatEndedStopsAtOnce()
    {
        // started from the app grid at 1797283899.4, the unit failed at once and wrote its whole second
        const QVariantMap launching{{"wine-Programs-Atari-RollerCoaster Tycoon 3", launch(now - 600, now + 119400)},
            {"firefox", launch(now - 600, now + 119400)}};
        QCOMPARE(left(launching, {}, "1797283899\twine-Programs-Atari-RollerCoaster Tycoon 3\n"), QStringList{"firefox"});
    }

    void anEndOfAnEarlierStartLeavesANewOneBouncing()
    {
        const QVariantMap launching{{"firefox", launch(now - 500, now + 119500)}};
        QCOMPARE(left(launching, {}, "1797283880\tfirefox\n"), QStringList{"firefox"});
        QCOMPARE(left(launching, {}, "1797283880\tfirefox\n1797283899\tfirefox\n"), QStringList{});
        // the new start failed at once while the earlier one ran on and ended after it
        QCOMPARE(left(launching, {}, "1797283899\tfirefox\n1797283880\tfirefox\n"), QStringList{});
    }

    void anEndOfAnotherProgramChangesNothing()
    {
        const QVariantMap launching{{"firefox", launch(now - 500, now + 119500)}};
        QCOMPARE(left(launching, {}, "1797283899\tfirefox-developer-edition\n1797283899\tfire\n"),
            QStringList{"firefox"});
    }

    void aWindowOrTheLongestTimeStopsIt()
    {
        const QVariantMap launching{{"dolphin", launch(now - 500, now + 119500)}, {"gimp", launch(now - 120000, now)},
            {"krita", launch(now - 119999, now + 1)}};
        QCOMPARE(left(launching, {"dolphin"}, ""), QStringList{"krita"});
    }

    void oddLinesAreSkipped()
    {
        const QVariantMap launching{{"firefox", launch(now - 500, now + 119500)}};
        QCOMPARE(left(launching, {}, "\n\tfirefox\nfirefox\nnot a time\tfirefox\n1797283899"), QStringList{"firefox"});
        QCOMPARE(left(launching, {}, "not a time\tfirefox\n1797283899\tfirefox\n"), QStringList{});
    }
};

QTEST_MAIN(TestDockLaunching)
#include "test-dock-launching.moc"
