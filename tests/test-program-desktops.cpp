#include <QtTest>

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QtEndian>

#include "program-desktops.hpp"

static QJsonObject screen(const QString& name, int desktop)
{
    return {{"name", name}, {"workspace", QJsonObject{{"x", desktop}, {"y", 0}, {"grid_width", 4}}}};
}

// stands in for the compositor: keeps what it was asked and answers each method as told
class Compositor : public QObject
{
  public:
    QTemporaryDir directory;
    QLocalServer server;
    QLocalSocket* socket = nullptr;
    QList<QJsonObject> asked;
    QHash<QString, QJsonObject> answers{
        {QStringLiteral("list-methods"), {{"methods", QJsonArray{"stipc/ping", "program-desktops/bring"}}}},
        {QStringLiteral("window-rules/list-outputs"), {{"list", QJsonArray{screen("DP-1", 2), screen("DP-2", 0)}}}},
    };

    Compositor()
    {
        server.listen(directory.filePath("ipc"));
        qputenv("WAYFIRE_SOCKET", server.fullServerName().toUtf8());
        connect(&server, &QLocalServer::newConnection, this, [this] {
            socket = server.nextPendingConnection();
            connect(socket, &QLocalSocket::readyRead, this, [this] { read(); });
        });
    }

    void send(const QJsonObject& message)
    {
        const QByteArray body = QJsonDocument(message).toJson(QJsonDocument::Compact);
        QByteArray frame(4, '\0');
        qToLittleEndian<quint32>(body.size(), frame.data());
        socket->write(frame + body);
        socket->flush();
    }

  private:
    QByteArray unread;

    void read()
    {
        unread += socket->readAll();
        while (unread.size() >= 4)
        {
            const quint32 length = qFromLittleEndian<quint32>(unread.constData());
            if (unread.size() < 4 + int(length))
            {
                return;
            }
            asked.append(QJsonDocument::fromJson(unread.mid(4, length)).object());
            unread.remove(0, 4 + length);
            send(answers.value(asked.last().value("method").toString(), {{"result", "ok"}}));
        }
    }
};

class TestProgramDesktops : public QObject
{
    Q_OBJECT

  private slots:
    void theDesktopOfEachScreenIsKnownAndFollowed()
    {
        Compositor compositor;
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
        Compositor compositor;
        compositor.answers[QStringLiteral("list-methods")] = {{"methods", QJsonArray{"stipc/ping"}}};
        ProgramDesktops desktops;
        QSignalSpy changes(&desktops, &ProgramDesktops::changed);
        QTRY_COMPARE_WITH_TIMEOUT(changes.size(), 1, 2000);
        QVERIFY(!desktops.offered());
    }

    void aProgramIsBroughtByItsNames()
    {
        Compositor compositor;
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
        Compositor compositor;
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
