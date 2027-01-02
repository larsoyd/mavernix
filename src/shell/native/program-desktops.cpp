#include "program-desktops.hpp"

#include <QDebug>
#include <QJsonArray>
#include <QJsonObject>

static const QString BRING_METHOD = QStringLiteral("program-desktops/bring");

ProgramDesktops::ProgramDesktops(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, [this] {
        compositor.request("window-rules/events/watch", {{"events", QJsonArray{"wset-workspace-changed"}}}, [](const QJsonObject&) {});
        compositor.request("window-rules/list-outputs", {}, [this](const QJsonObject& answer) {
            for (const QJsonValue& screen : answer.value("list").toArray())
            {
                takeScreen(screen.toObject());
            }
        });
        compositor.request("list-methods", {}, [this](const QJsonObject& answer) {
            answers = answer.value("methods").toArray().contains(BRING_METHOD);
            qInfo().noquote() << "[desktops] offered=" + QString(answers ? "true" : "false");
            emit changed();
        });
    });
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        if (event.value("event").toString() == QLatin1String("wset-workspace-changed"))
        {
            takeScreen(event.value("output-data").toObject());
        }
    });
    compositor.open();
}

void ProgramDesktops::takeScreen(const QJsonObject& screen)
{
    shown.insert(screen.value("name").toString(), screen.value("workspace").toObject().value("x").toInt() + 1);
}

int ProgramDesktops::shownOn(const QString& screen) const
{
    return shown.value(screen, 1);
}

void ProgramDesktops::bring(const QStringList& appIds, bool next)
{
    const QJsonObject wish{{"app_ids", QJsonArray::fromStringList(appIds)}, {"next", next}};
    compositor.request(BRING_METHOD, wish, [this, appIds](const QJsonObject& answer) {
        if (!answer.value("brought").toBool())
        {
            emit noneToBring(appIds);
        }
    });
}
