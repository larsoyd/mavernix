#include "hidden-programs.hpp"

#include <QDebug>
#include <QJsonArray>
#include <QJsonObject>

HiddenPrograms::HiddenPrograms(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, [this] {
        compositor.request("hidden-programs/watch", {}, [this](const QJsonObject& answer) {
            if (answer.contains("error"))
            {
                // a compositor from before the last login
                qInfo().noquote() << "[hidden] offered=false reason=" + answer.value("error").toString();
                return;
            }
            answers = true;
            take(answer);
        });
    });
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        if (event.value("event").toString() == QLatin1String("hidden-programs"))
        {
            take(event);
        }
    });
    compositor.open();
}

void HiddenPrograms::take(const QJsonObject& told)
{
    hidden.clear();
    for (const QJsonValue& value : told.value("programs").toArray())
    {
        const QJsonObject program = value.toObject();
        QVariantList windows;
        for (const QJsonValue& window : program.value("windows").toArray())
        {
            windows.append(QVariantMap{{QStringLiteral("appId"), window.toObject().value("app_id").toString()},
                {QStringLiteral("title"), window.toObject().value("title").toString()}});
        }
        hidden.insert(program.value("program").toString(), windows);
    }
    emit changed();
}

void HiddenPrograms::hide(const QVariantList& programs)
{
    QJsonArray asked;
    for (const QVariant& value : programs)
    {
        const QVariantMap program = value.toMap();
        asked.append(QJsonObject{{"program", program.value(QStringLiteral("program")).toString()},
            {"app_ids", QJsonArray::fromStringList(program.value(QStringLiteral("appIds")).toStringList())}});
    }
    compositor.request("hidden-programs/hide", {{"programs", asked}}, [](const QJsonObject& answer) {
        if (answer.contains("error"))
        {
            qWarning().noquote() << "[hidden] hide" << answer.value("error").toString();
        }
    });
}

void HiddenPrograms::show(const QString& program)
{
    compositor.request("hidden-programs/show", {{"program", program}}, [](const QJsonObject&) {});
}
