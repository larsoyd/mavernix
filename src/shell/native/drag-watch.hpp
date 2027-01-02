#pragma once

#include <QObject>
#include <QStringList>
#include <QVariantMap>

#include "compositor-socket.hpp"

// what the compositor knows of a drag and of the keys held during it
class DragWatch : public QObject
{
    Q_OBJECT
    // on while a drag is over the one who asks
    Q_PROPERTY(bool following READ following WRITE setFollowing NOTIFY followingChanged)
    // super, alt, ctrl and shift, each true while held, empty when the compositor does not say
    Q_PROPERTY(QVariantMap held READ held NOTIFY heldChanged)

  public:
    explicit DragWatch(QObject* parent = nullptr);

    bool following() const { return follows; }
    void setFollowing(bool wanted);
    QVariantMap held() const { return keys; }

    // asks for what the drag carries in the first of these kinds it offers, answered by read
    Q_INVOKABLE void ask(const QStringList& kinds);

  signals:
    void followingChanged();
    void heldChanged();
    // the text is empty when the source did not give it in time
    void read(const QString& kind, const QString& text);
    void space();

  private:
    void follow();
    void take(const QVariantMap& held);

    CompositorSocket compositor;
    bool follows = false;
    QVariantMap keys;
};
