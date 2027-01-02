#pragma once

#include <QHash>
#include <QObject>
#include <QStringList>

#include "compositor-socket.hpp"

// which programs have a window that has stopped answering, as the compositor tells it
class UnresponsivePrograms : public QObject
{
    Q_OBJECT
    // counts the changes, for bindings that call hangs()
    Q_PROPERTY(int revision READ revision NOTIFY changed)

  public:
    explicit UnresponsivePrograms(QObject* parent = nullptr);

    int revision() const { return changes; }

    Q_INVOKABLE bool hangs(const QStringList& appIds, int revision) const;
    // has the compositor find out, which takes it a few seconds
    Q_INVOKABLE void ask(const QStringList& appIds);

  signals:
    void changed();

  private:
    void noteChange();

    CompositorSocket compositor;
    // app ids by the compositor's number of the window
    QHash<qint64, QString> hanging;
    int changes = 0;
};
