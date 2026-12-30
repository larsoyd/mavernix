// which screens have a window open on the desktop they show
// a minimized window or one on another desktop does not count

#pragma once

#include <QObject>
#include <QStringList>

#include "compositor-socket.hpp"

class OpenWindows : public QObject
{
    Q_OBJECT
    // the names of those screens, sorted
    Q_PROPERTY(QStringList screens READ screens NOTIFY changed)
    // whether the compositor has answered, or has had its time to
    Q_PROPERTY(bool known READ known NOTIFY changed)

  public:
    explicit OpenWindows(QObject* parent = nullptr);

    QStringList screens() const;
    bool known() const;

  signals:
    void changed();

  private:
    void startWatching();
    void ask();
    void take(const QStringList& names);

    CompositorSocket compositor;
    QStringList names;
    bool answered = false;
    // one question at a time, and one more when something moved since it was asked
    bool asking = false;
    bool moved = false;
};
