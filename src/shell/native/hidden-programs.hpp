#pragma once

#include <QObject>
#include <QVariantMap>

#include "compositor-socket.hpp"

// the programs hidden as a Mac hides them, kept by the compositor's "hidden-programs" plugin
class HiddenPrograms : public QObject
{
    Q_OBJECT
    // false until the compositor has answered, and for good when it has no such plugin
    Q_PROPERTY(bool offered READ offered NOTIFY changed)
    // by program, its hidden windows as { appId, title }
    Q_PROPERTY(QVariantMap programs READ programs NOTIFY changed)

  public:
    explicit HiddenPrograms(QObject* parent = nullptr);

    bool offered() const { return answers; }
    QVariantMap programs() const { return hidden; }

    // programs as { program, appIds }
    Q_INVOKABLE void hide(const QVariantList& programs);
    Q_INVOKABLE void show(const QString& program);

  signals:
    void changed();

  private:
    void take(const QJsonObject& told);

    CompositorSocket compositor;
    bool answers = false;
    QVariantMap hidden;
};
