#include <QtTest>

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QtEndian>

#include <memory>

#include "hidden-programs.hpp"

// stands in for the compositor: says what it was asked and answers as told
class Compositor : public QObject
{
  public:
    QTemporaryDir directory;
    QLocalServer server;
    QLocalSocket* socket = nullptr;
    QList<QJsonObject> asked;
    QJsonObject answer{{"result", "ok"}, {"programs", QJsonArray{}}};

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
            send(answer);
        }
    }
};

static QJsonObject hidden_mail()
{
    return {{"program", "mail"},
        {"windows", QJsonArray{QJsonObject{{"id", 3}, {"app_id", "mail"}, {"title", "Inbox"}}}}};
}

class TestHiddenPrograms : public QObject
{
    Q_OBJECT

  private slots:
    void whatIsHiddenAtTheStartIsKnown()
    {
        Compositor compositor;
        compositor.answer["programs"] = QJsonArray{hidden_mail()};
        HiddenPrograms programs;
        QVERIFY(!programs.offered());
        QTRY_VERIFY_WITH_TIMEOUT(programs.offered(), 2000);
        QCOMPARE(compositor.asked.first().value("method").toString(), QStringLiteral("hidden-programs/watch"));
        const QVariantList windows = programs.programs().value(QStringLiteral("mail")).toList();
        QCOMPARE(windows.size(), 1);
        QCOMPARE(windows.first().toMap().value(QStringLiteral("appId")).toString(), QStringLiteral("mail"));
        QCOMPARE(windows.first().toMap().value(QStringLiteral("title")).toString(), QStringLiteral("Inbox"));
    }

    void aCompositorWithoutThePluginOffersNothing()
    {
        Compositor compositor;
        compositor.answer = {{"error", "No such method found!"}};
        HiddenPrograms programs;
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 1, 2000);
        QTest::qWait(50);
        QVERIFY(!programs.offered());
    }

    void eachChangeIsTakenOver()
    {
        Compositor compositor;
        HiddenPrograms programs;
        QTRY_VERIFY_WITH_TIMEOUT(programs.offered(), 2000);
        QVERIFY(programs.programs().isEmpty());
        QSignalSpy changes(&programs, &HiddenPrograms::changed);
        compositor.send({{"event", "another"}, {"programs", QJsonArray{hidden_mail()}}});
        compositor.send({{"event", "hidden-programs"}, {"programs", QJsonArray{hidden_mail()}}});
        QTRY_COMPARE_WITH_TIMEOUT(changes.size(), 1, 2000);
        QVERIFY(programs.programs().contains(QStringLiteral("mail")));
        compositor.send({{"event", "hidden-programs"}, {"programs", QJsonArray{}}});
        QTRY_VERIFY_WITH_TIMEOUT(programs.programs().isEmpty(), 2000);
    }

    void hidingAndShowingNameTheProgram()
    {
        Compositor compositor;
        HiddenPrograms programs;
        QTRY_VERIFY_WITH_TIMEOUT(programs.offered(), 2000);
        programs.hide({QVariantMap{{QStringLiteral("program"), QStringLiteral("mail")},
            {QStringLiteral("appIds"), QStringList{QStringLiteral("mail"), QStringLiteral("mail-beta")}}}});
        programs.show(QStringLiteral("mail"));
        QTRY_COMPARE_WITH_TIMEOUT(compositor.asked.size(), 3, 2000);
        const QJsonObject hide = compositor.asked[1];
        QCOMPARE(hide.value("method").toString(), QStringLiteral("hidden-programs/hide"));
        const QJsonObject asked = hide.value("data").toObject().value("programs").toArray().first().toObject();
        QCOMPARE(asked.value("program").toString(), QStringLiteral("mail"));
        QCOMPARE(asked.value("app_ids").toArray(), (QJsonArray{"mail", "mail-beta"}));
        QCOMPARE(compositor.asked[2].value("method").toString(), QStringLiteral("hidden-programs/show"));
        QCOMPARE(compositor.asked[2].value("data").toObject().value("program").toString(), QStringLiteral("mail"));
    }
};

QTEST_GUILESS_MAIN(TestHiddenPrograms)
#include "test-hidden-programs.moc"
