// OpenWindows reads the compositor's windows over WAYFIRE_SOCKET

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QThread>
#include <QtEndian>
#include <QtTest>

#include "open-windows.hpp"

namespace
{
struct FakeCompositor
{
    QTemporaryDir folder;
    QLocalServer server;
    QLocalSocket* client = nullptr;
    QByteArray unread;
    QStringList watched;
    int lists = 0;
    // keeps the answer to list-views back, as a busy compositor does
    bool holding = false;
    QJsonArray screens;
    QJsonArray windows;

    FakeCompositor()
    {
        QObject::connect(&server, &QLocalServer::newConnection, &server, [this] {
            client = server.nextPendingConnection();
            QObject::connect(client, &QLocalSocket::readyRead, client, [this] { read(); });
        });
        server.listen(folder.filePath(QStringLiteral("ipc")));
        qputenv("WAYFIRE_SOCKET", server.fullServerName().toUtf8());
    }

    void send(const QJsonDocument& message)
    {
        const QByteArray body = message.toJson(QJsonDocument::Compact);
        QByteArray length(4, '\0');
        qToLittleEndian<quint32>(static_cast<quint32>(body.size()), length.data());
        client->write(length + body);
        client->flush();
    }

    void sendWindows() { send(QJsonDocument(windows)); }

    void tell(const QString& event) { send(QJsonDocument(QJsonObject{{"event", event}})); }

    void read()
    {
        unread += client->readAll();
        while (unread.size() >= 4)
        {
            const auto length = qFromLittleEndian<quint32>(unread.constData());
            if (unread.size() < 4 + qsizetype(length))
            {
                return;
            }
            const QJsonObject message = QJsonDocument::fromJson(unread.mid(4, length)).object();
            unread.remove(0, 4 + qsizetype(length));
            const QString method = message.value("method").toString();
            if (method == QLatin1String("window-rules/list-outputs"))
            {
                send(QJsonDocument(screens));
            }
            else if (method == QLatin1String("window-rules/list-views"))
            {
                lists += 1;
                if (!holding)
                {
                    sendWindows();
                }
            }
            else
            {
                for (const QJsonValue& event : message.value("data").toObject().value("events").toArray())
                {
                    watched << event.toString();
                }
                send(QJsonDocument(QJsonObject{{"result", "ok"}}));
            }
        }
    }
};

QJsonObject box(double x, double y, double width, double height)
{
    return {{"x", x}, {"y", y}, {"width", width}, {"height", height}};
}

// the second screen stands right of the first, and a window's box counts from its own screen's corner
QJsonArray two_screens()
{
    return {QJsonObject{{"id", 1}, {"name", "LEFT"}, {"geometry", box(0, 0, 1000, 600)}},
        QJsonObject{{"id", 2}, {"name", "RIGHT"}, {"geometry", box(1000, 0, 800, 500)}}};
}

QJsonObject window(int screen, const QJsonObject& place)
{
    return {{"id", 7}, {"role", "toplevel"}, {"mapped", true}, {"minimized", false}, {"output-id", screen},
        {"geometry", place}};
}

QJsonObject with(QJsonObject window, const QString& key, const QJsonValue& value)
{
    window[key] = value;
    return window;
}
} // namespace

class TestOpenWindows : public QObject
{
    Q_OBJECT

  private slots:
    void whichScreensHaveAWindow_data()
    {
        QTest::addColumn<QJsonArray>("windows");
        QTest::addColumn<QStringList>("screens");
        const QJsonObject plain = window(1, box(100, 100, 400, 300));

        QTest::newRow("none") << QJsonArray{} << QStringList{};
        QTest::newRow("one") << QJsonArray{plain} << QStringList{"LEFT"};
        QTest::newRow("on the other screen") << QJsonArray{window(2, box(100, 100, 400, 300))} << QStringList{"RIGHT"};
        QTest::newRow("on both") << QJsonArray{plain, window(2, box(0, 0, 800, 500)), plain}
                                 << QStringList{"LEFT", "RIGHT"};
        QTest::newRow("minimized") << QJsonArray{with(plain, "minimized", true)} << QStringList{};
        QTest::newRow("minimized beside an open one") << QJsonArray{with(plain, "minimized", true), plain}
                                                      << QStringList{"LEFT"};
        QTest::newRow("not shown yet") << QJsonArray{with(plain, "mapped", false)} << QStringList{};
        QTest::newRow("a panel") << QJsonArray{with(plain, "role", "desktop-environment")} << QStringList{};
        QTest::newRow("a menu") << QJsonArray{with(plain, "role", "unmanaged")} << QStringList{};
        QTest::newRow("without a screen") << QJsonArray{window(-1, box(100, 100, 400, 300))} << QStringList{};
        QTest::newRow("without a size") << QJsonArray{window(1, box(100, 100, 0, 0))} << QStringList{};
        // the desktops of a screen stand side by side, the one shown at 0
        QTest::newRow("on the next desktop") << QJsonArray{window(1, box(1000, 100, 400, 300))} << QStringList{};
        QTest::newRow("on the desktop before") << QJsonArray{window(1, box(-400, 100, 400, 300))} << QStringList{};
        QTest::newRow("on the desktop below") << QJsonArray{window(1, box(100, 600, 400, 300))} << QStringList{};
        QTest::newRow("on the desktop above") << QJsonArray{window(1, box(100, -300, 400, 300))} << QStringList{};
        QTest::newRow("reaching in from the right") << QJsonArray{window(1, box(999, 100, 400, 300))}
                                                    << QStringList{"LEFT"};
        QTest::newRow("reaching in from the left") << QJsonArray{window(1, box(-399, 100, 400, 300))}
                                                   << QStringList{"LEFT"};
    }

    void whichScreensHaveAWindow()
    {
        QFETCH(QJsonArray, windows);
        QFETCH(QStringList, screens);
        FakeCompositor compositor;
        compositor.screens = two_screens();
        compositor.windows = windows;
        OpenWindows open;
        QVERIFY(!open.known());
        QTRY_VERIFY(open.known());
        QCOMPARE(open.screens(), screens);
    }

    void followsEveryEventThatMovesAWindow_data()
    {
        QTest::addColumn<QString>("event");
        for (const char* event : {"view-mapped", "view-unmapped", "view-minimized", "view-set-output",
                 "view-wset-changed", "view-workspace-changed", "wset-workspace-changed", "output-wset-changed",
                 "output-layout-changed"})
        {
            QTest::newRow(event) << QString::fromLatin1(event);
        }
    }

    void followsEveryEventThatMovesAWindow()
    {
        QFETCH(QString, event);
        FakeCompositor compositor;
        compositor.screens = two_screens();
        OpenWindows open;
        QTRY_VERIFY(open.known());
        QVERIFY2(compositor.watched.contains(event), qPrintable(compositor.watched.join(' ')));

        QSignalSpy changes(&open, &OpenWindows::changed);
        compositor.windows = {window(1, box(0, 0, 10, 10))};
        compositor.tell(event);
        QTRY_COMPARE(open.screens(), QStringList{"LEFT"});
        QCOMPARE(changes.size(), 1);
        compositor.windows = {};
        compositor.tell(event);
        QTRY_COMPARE(open.screens(), QStringList{});
        QCOMPARE(changes.size(), 2);
    }

    void aDragOfAWindowIsNotFollowed()
    {
        FakeCompositor compositor;
        compositor.screens = two_screens();
        OpenWindows open;
        QTRY_VERIFY(open.known());
        QVERIFY(!compositor.watched.contains(QStringLiteral("view-geometry-changed")));
    }

    void newsThatChangesNothingIsNotTold()
    {
        FakeCompositor compositor;
        compositor.screens = two_screens();
        compositor.windows = {window(1, box(0, 0, 10, 10))};
        OpenWindows open;
        QTRY_VERIFY(open.known());
        QSignalSpy changes(&open, &OpenWindows::changed);
        compositor.windows = {window(1, box(0, 0, 10, 10)), window(1, box(50, 50, 10, 10))};
        compositor.tell(QStringLiteral("view-mapped"));
        QTRY_COMPARE(compositor.lists, 2);
        QTest::qWait(50);
        QCOMPARE(changes.size(), 0);
    }

    // a burst asks once more after the answer on its way, which may be older than the last event
    void aBurstEndsOnTheLastState()
    {
        FakeCompositor compositor;
        compositor.screens = two_screens();
        OpenWindows open;
        QTRY_VERIFY(open.known());
        compositor.holding = true;
        compositor.tell(QStringLiteral("view-mapped"));
        QTRY_COMPARE(compositor.lists, 2);
        for (int number = 0; number < 5; ++number)
        {
            compositor.tell(QStringLiteral("view-mapped"));
        }
        QTest::qWait(50);
        QCOMPARE(compositor.lists, 2);

        compositor.holding = false;
        compositor.sendWindows();
        compositor.windows = {window(2, box(0, 0, 10, 10))};
        QTRY_COMPARE(open.screens(), QStringList{"RIGHT"});
        QCOMPARE(compositor.lists, 3);
    }

    // the icons are there with the desktop's first picture, or never show behind a window
    void theWindowsAreKnownFromTheStart()
    {
        QThread elsewhere;
        QObject there;
        there.moveToThread(&elsewhere);
        elsewhere.start();
        FakeCompositor* compositor = nullptr;
        QMetaObject::invokeMethod(&there, [&compositor] {
            compositor = new FakeCompositor;
            compositor->screens = two_screens();
            compositor->windows = {window(2, box(0, 0, 10, 10))};
        }, Qt::BlockingQueuedConnection);

        QElapsedTimer since;
        since.start();
        OpenWindows open;
        const bool known = open.known();
        const QStringList screens = open.screens();
        const qint64 took = since.elapsed();

        QMetaObject::invokeMethod(&there, [&compositor] { delete compositor; }, Qt::BlockingQueuedConnection);
        elsewhere.quit();
        QVERIFY(elsewhere.wait(2000));
        QVERIFY(known);
        QCOMPARE(screens, QStringList{"RIGHT"});
        QVERIFY2(took < 90, qPrintable(QString::number(took)));
    }

    void aSilentCompositorHoldsTheShellOnlyBriefly()
    {
        FakeCompositor compositor;
        QElapsedTimer since;
        since.start();
        OpenWindows open;
        const qint64 took = since.elapsed();
        QVERIFY(!open.known());
        QVERIFY2(took >= 80 && took < 400, qPrintable(QString::number(took)));
    }

    void aCompositorThatLeavesTakesItsWindows()
    {
        FakeCompositor compositor;
        compositor.screens = two_screens();
        compositor.windows = {window(1, box(0, 0, 10, 10))};
        OpenWindows open;
        QTRY_COMPARE(open.screens(), QStringList{"LEFT"});
        compositor.client->abort();
        QTRY_COMPARE(open.screens(), QStringList{});
        QVERIFY(open.known());
    }

    void withoutAnAnswerNoWindowIsOpen_data()
    {
        QTest::addColumn<QByteArray>("socket");
        QTest::newRow("no compositor") << QByteArray();
        QTest::newRow("a dead one") << QByteArray("/nonexistent/ipc");
    }

    void withoutAnAnswerNoWindowIsOpen()
    {
        QFETCH(QByteArray, socket);
        qputenv("WAYFIRE_SOCKET", socket);
        OpenWindows open;
        QVERIFY(!open.known());
        QTRY_VERIFY_WITH_TIMEOUT(open.known(), 3000);
        QCOMPARE(open.screens(), QStringList{});
    }
};

QTEST_GUILESS_MAIN(TestOpenWindows)
#include "test-open-windows.moc"
