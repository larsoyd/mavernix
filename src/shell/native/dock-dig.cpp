#include "dock-dig.hpp"

#include <QDebug>
#include <QJsonArray>
#include <QJsonObject>

DockDig::DockDig(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, [this] {
        compositor.request("dock-dig/watch", {}, [](const QJsonObject& answer) {
            if (answer.contains("error"))
            {
                qWarning().noquote() << "Shell.Native: the dock stays on its screen:"
                                     << answer.value("error").toString()
                                     << "(is the compositor's \"dock-dig\" plugin loaded?)";
            }
        });
        // a session keeps the plugin it began with, however new the shell is
        compositor.request("list-methods", {}, [this](const QJsonObject& answer) {
            canCarry = answer.value("methods").toArray().contains(QStringLiteral("dock-dig/carry"));
            emit carriesChanged();
        });
        send();
    });
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        if (event.value("event").toString() == "dock-dig")
        {
            emit dug(event.value("output").toString(), event.value("kind").toString());
        }
    });
    compositor.open();
}

void DockDig::setOutput(const QString& name)
{
    if (name == outputName)
    {
        return;
    }
    outputName = name;
    emit outputChanged();
    send();
}

void DockDig::setEdge(const QString& name)
{
    if (name == edgeName)
    {
        return;
    }
    edgeName = name;
    emit edgeChanged();
    send();
}

void DockDig::carry(const QString& output)
{
    compositor.request("dock-dig/carry", {{"output", output}}, [this](const QJsonObject& answer) {
        if (answer.contains("error"))
        {
            qWarning().noquote() << "Shell.Native: the dock was not carried:" << answer.value("error").toString();
            emit carryRefused();
        }
    });
}

void DockDig::unveil()
{
    if (canCarry)
    {
        compositor.request("dock-dig/unveil", {}, [](const QJsonObject&) {});
    }
}

void DockDig::send()
{
    if (outputName.isEmpty() || !compositor.isConnected())
    {
        return;
    }
    compositor.request("dock-dig/configure", {{"output", outputName}, {"edge", edgeName}}, [](const QJsonObject&) {});
}
