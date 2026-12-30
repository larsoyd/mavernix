#include "open-windows.hpp"

#include <QHash>
#include <QJsonArray>
#include <QRectF>
#include <QTimer>

namespace
{
// how long the compositor may take before the desktop counts as empty
const int ANSWER_WAIT_MS = 1000;
// how much of it the shell stands still for, as a starting shell reads later answers late
const int FIRST_ANSWER_WAIT_MS = 100;

QRectF rect_of(const QJsonObject& box)
{
    return {box.value("x").toDouble(), box.value("y").toDouble(), box.value("width").toDouble(),
        box.value("height").toDouble()};
}
} // namespace

OpenWindows::OpenWindows(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, &OpenWindows::startWatching);
    connect(&compositor, &CompositorSocket::eventReceived, this, &OpenWindows::ask);
    connect(&compositor, &CompositorSocket::disconnected, this, [this] {
        asking = false;
        take({});
    });
    QTimer::singleShot(ANSWER_WAIT_MS, this, [this] {
        if (!answered)
        {
            take({});
        }
    });
    compositor.open();
    compositor.waitForAnswers(FIRST_ANSWER_WAIT_MS);
}

QStringList OpenWindows::screens() const
{
    return names;
}

bool OpenWindows::known() const
{
    return answered;
}

void OpenWindows::startWatching()
{
    // every step of a drag changes a window's geometry, so that event is left out
    const QJsonObject wanted{{"events",
        QJsonArray{"view-mapped", "view-unmapped", "view-minimized", "view-set-output", "view-wset-changed",
            "view-workspace-changed", "wset-workspace-changed", "output-wset-changed", "output-layout-changed"}}};
    compositor.request("window-rules/events/watch", wanted, [](const QJsonObject&) {});
    ask();
}

void OpenWindows::ask()
{
    if (asking)
    {
        moved = true;
        return;
    }
    asking = true;
    moved = false;

    compositor.request("window-rules/list-outputs", {}, [this](const QJsonObject& outputs) {
        compositor.request("window-rules/list-views", {}, [this, outputs](const QJsonObject& views) {
            asking = false;
            if (moved)
            {
                ask();
                return;
            }

            // a window's box counts from the corner of the desktop its screen shows
            QHash<int, QJsonObject> screens;
            for (const QJsonValue& value : outputs.value("list").toArray())
            {
                const QJsonObject screen = value.toObject();
                screens.insert(screen.value("id").toInt(), screen);
            }
            QStringList covered;
            for (const QJsonValue& value : views.value("list").toArray())
            {
                const QJsonObject window = value.toObject();
                if (window.value("role").toString() != "toplevel" || !window.value("mapped").toBool() ||
                    window.value("minimized").toBool())
                {
                    continue;
                }
                const QJsonObject screen = screens.value(window.value("output-id").toInt(-1));
                const QRectF shown(QPointF(0, 0), rect_of(screen.value("geometry").toObject()).size());
                if (shown.intersects(rect_of(window.value("geometry").toObject())))
                {
                    covered << screen.value("name").toString();
                }
            }
            covered.sort();
            covered.removeDuplicates();
            take(covered);
        });
    });
}

void OpenWindows::take(const QStringList& now)
{
    if (answered && now == names)
    {
        return;
    }
    answered = true;
    names = now;
    emit changed();
}
