#include "unresponsive-programs.hpp"

#include <QDebug>
#include <QJsonArray>
#include <QJsonObject>

#include <algorithm>

UnresponsivePrograms::UnresponsivePrograms(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, [this] {
        compositor.request("unresponsive-programs/watch", {}, [](const QJsonObject& answer) {
            if (answer.contains("error"))
            {
                // a compositor from before the last login
                qInfo().noquote() << "[unresponsive] watched=false reason=" + answer.value("error").toString();
            }
        });
    });
    connect(&compositor, &CompositorSocket::disconnected, this, [this] {
        if (!hanging.isEmpty())
        {
            hanging.clear();
            noteChange();
        }
    });
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        if (event.value("event").toString() != QLatin1String("unresponsive-program"))
        {
            return;
        }
        const qint64 window = event.value("id").toInteger();
        if (event.value("hangs").toBool())
        {
            hanging.insert(window, event.value("app-id").toString());
        }
        else
        {
            hanging.remove(window);
        }
        noteChange();
    });
    compositor.open();
}

void UnresponsivePrograms::noteChange()
{
    changes += 1;
    emit changed();
}

bool UnresponsivePrograms::hangs(const QStringList& appIds, int) const
{
    return std::any_of(hanging.cbegin(), hanging.cend(), [&appIds](const QString& appId) { return appIds.contains(appId); });
}

void UnresponsivePrograms::ask(const QStringList& appIds)
{
    if (!appIds.isEmpty())
    {
        compositor.request("unresponsive-programs/ask", {{"app_ids", QJsonArray::fromStringList(appIds)}}, [](const QJsonObject&) {});
    }
}
