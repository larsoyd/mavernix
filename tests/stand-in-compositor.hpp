#pragma once

#include <QHash>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QtEndian>

// stands in for the compositor: keeps what it was asked and answers each method as told
class Compositor : public QObject
{
  public:
    QTemporaryDir directory;
    QLocalServer server;
    QLocalSocket* socket = nullptr;
    QList<QJsonObject> asked;
    QHash<QString, QJsonObject> answers;

    explicit Compositor(const QHash<QString, QJsonObject>& answered = {}) : answers(answered)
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
