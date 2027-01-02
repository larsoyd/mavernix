#include <QtTest>

#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QtEndian>

#include "window-attention.hpp"

// stands in for the compositor, which tells of each window that starts or stops asking
class Compositor : public QObject
{
  public:
    QTemporaryDir directory;
    QLocalServer server;
    QLocalSocket* socket = nullptr;

    Compositor()
    {
        server.listen(directory.filePath("ipc"));
        qputenv("WAYFIRE_SOCKET", server.fullServerName().toUtf8());
        connect(&server, &QLocalServer::newConnection, this, [this] { socket = server.nextPendingConnection(); });
    }

    void tell(int id, const QString& appId, bool wants)
    {
        const QJsonObject event{{"event", "window-attention"}, {"id", id}, {"app-id", appId}, {"wants", wants}};
        const QByteArray body = QJsonDocument(event).toJson(QJsonDocument::Compact);
        QByteArray frame(4, '\0');
        qToLittleEndian<quint32>(body.size(), frame.data());
        socket->write(frame + body);
        socket->flush();
    }
};

class TestWindowAttention : public QObject
{
    Q_OBJECT

  private slots:
    void eachWindowThatBeginsToAskIsNews()
    {
        Compositor compositor;
        WindowAttention attention;
        QTRY_VERIFY_WITH_TIMEOUT(compositor.socket != nullptr, 2000);
        QSignalSpy asked(&attention, &WindowAttention::asked);
        const QString mail = QStringLiteral("mail"), chat = QStringLiteral("chat");
        compositor.tell(3, mail, true);
        QTRY_COMPARE_WITH_TIMEOUT(asked.size(), 1, 2000);
        QCOMPARE(asked.first().first().toString(), mail);
        QVERIFY(attention.asks(mail, 0));
        QVERIFY(!attention.asks(chat, 0));
        compositor.tell(4, chat, true);
        QTRY_COMPARE_WITH_TIMEOUT(asked.size(), 2, 2000);
        // one that stops asks no more, and is no reason for the others to begin again
        compositor.tell(3, mail, false);
        QTRY_VERIFY_WITH_TIMEOUT(!attention.asks(mail, 0), 2000);
        QVERIFY(attention.asks(chat, 0));
        attention.answered(chat);
        QVERIFY(!attention.asks(chat, 0));
        QCOMPARE(asked.size(), 2);
    }
};

QTEST_GUILESS_MAIN(TestWindowAttention)
#include "test-window-attention.moc"
