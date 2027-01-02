#include "notifications-pane.hpp"

#include <QCheckBox>
#include <QSlider>

#include "choices.hpp"
#include "menu-bar-box.hpp"
#include "pane-parts.hpp"

NotificationsPane::NotificationsPane(Choices& choices, QWidget* parent) : QWidget(parent)
{
    const QVariantMap words = choices.configTable(QStringLiteral("settings")).value(QStringLiteral("words")).toMap();
    const auto word = [&words](const char* key, const char* fallback) {
        return words.value(QLatin1String(key), QString::fromUtf8(fallback)).toString();
    };
    const QString table = QStringLiteral("notifications");
    const QString key = QStringLiteral("banner_seconds");

    const QVariant chosen = choices.value(table, key);
    auto* banner_time = stops_slider({2, 3, 4, 5, 7, 10, 15, 20}, chosen.isValid() ? chosen.toDouble() : 5,
        [&choices, table, key](double value) { choices.set(table, key, qRound(value)); });
    banner_time->setObjectName(key);

    auto* form = new PaneForm(this);
    form->addRow(word("banner_time", "Notification banners stay:"),
        with_end_words(banner_time, word("banner_time_short", "Briefly"), word("banner_time_long", "Long")));
    if (QCheckBox* shown = menu_bar_box(
            choices, table, word("notifications_in_menu_bar", "Show notifications in menu bar")))
    {
        form->addCheck(shown);
    }
}
