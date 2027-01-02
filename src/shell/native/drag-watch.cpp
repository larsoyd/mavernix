#include "drag-watch.hpp"

#include <QDebug>
#include <QJsonArray>
#include <QJsonObject>

static QVariantMap modifiers_of(const QJsonObject& answer)
{
    QVariantMap held;
    for (const char* name : {"super", "alt", "ctrl", "shift"})
    {
        if (answer.contains(QLatin1String(name)))
        {
            held.insert(QLatin1String(name), answer.value(QLatin1String(name)).toBool());
        }
    }
    return held;
}

DragWatch::DragWatch(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, [this] {
        compositor.request("drag-watch/watch", {}, [](const QJsonObject& answer) {
            if (answer.contains("error"))
            {
                qWarning().noquote() << "Shell.Native: what a drag carries is only known once it is let go:"
                                     << answer.value("error").toString()
                                     << "(is the compositor's \"drag-watch\" plugin loaded?)";
            }
        });
        if (follows)
        {
            follow();
        }
    });
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        const QString name = event.value("event").toString();
        if (name == QLatin1String("held-modifiers") && follows)
        {
            take(modifiers_of(event));
        }
        else if (name == QLatin1String("drag-watch") && event.value("state").toString() == QLatin1String("read"))
        {
            emit read(event.value("kind").toString(), event.value("text").toString());
        }
        else if (name == QLatin1String("drag-watch") && event.value("state").toString() == QLatin1String("space"))
        {
            emit space();
        }
    });
    compositor.open();
}

void DragWatch::setFollowing(bool wanted)
{
    if (wanted == follows)
    {
        return;
    }
    follows = wanted;
    emit followingChanged();
    if (wanted)
    {
        follow();
        return;
    }
    take({});
    if (compositor.isConnected())
    {
        compositor.request("held-modifiers/unwatch", {}, [](const QJsonObject&) {});
    }
}

void DragWatch::follow()
{
    if (!compositor.isConnected())
    {
        return;
    }
    compositor.request("held-modifiers/watch", {}, [this](const QJsonObject& answer) {
        if (follows)
        {
            take(modifiers_of(answer));
        }
    });
}

void DragWatch::take(const QVariantMap& held)
{
    if (held != keys)
    {
        keys = held;
        emit heldChanged();
    }
}

void DragWatch::ask(const QStringList& kinds)
{
    if (!compositor.isConnected())
    {
        return;
    }
    // refused when the drag ended meanwhile or offers none of them, and then nothing is known
    compositor.request("drag-watch/read", {{"kinds", QJsonArray::fromStringList(kinds)}}, [](const QJsonObject&) {});
}
