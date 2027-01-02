#pragma once

#include <QHash>
#include <QObject>

#include "compositor-socket.hpp"

// which desktop each screen shows, and programs brought forward by the compositor
class ProgramDesktops : public QObject
{
    Q_OBJECT
    // false until the compositor has answered, and for good when it has no such plugin
    Q_PROPERTY(bool offered READ offered NOTIFY changed)

  public:
    explicit ProgramDesktops(QObject* parent = nullptr);

    bool offered() const { return answers; }

    // counted from 1
    Q_INVOKABLE int shownOn(const QString& screen) const;
    // its window used last on this desktop, or with next always on the next desktop that has any
    Q_INVOKABLE void bring(const QStringList& appIds, bool next);

  signals:
    void changed();
    // it has no open window there
    void noneToBring(const QStringList& appIds);

  private:
    void takeScreen(const QJsonObject& screen);

    CompositorSocket compositor;
    bool answers = false;
    QHash<QString, int> shown;
};
