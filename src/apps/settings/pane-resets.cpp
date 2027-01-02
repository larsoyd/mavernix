#include "pane-resets.hpp"

#include <QMap>

QList<Choices::Key> pane_choices(const QString& pane)
{
    // { table, { keys } }; no keys is the whole table.
    using Tables = QList<QPair<QString, QStringList>>;
    static const QMap<QString, Tables> panes = {
        {QStringLiteral("dock"),
            {{QStringLiteral("dock"),
                 {QStringLiteral("icon_size"), QStringLiteral("largest_icon_size"), QStringLiteral("magnification"),
                     QStringLiteral("autohide"), QStringLiteral("position"), QStringLiteral("side_screen"),
                     QStringLiteral("side_icon_shadow"), QStringLiteral("click_minimizes"),
                     QStringLiteral("minimize_into_app_icon"), QStringLiteral("minimize_effect"),
                     QStringLiteral("launch_animation"), QStringLiteral("indicators"), QStringLiteral("pinning"),
                     QStringLiteral("autohide_delay_ms"), QStringLiteral("autohide_time"),
                     QStringLiteral("single_program"), QStringLiteral("dim_hidden"),
                     QStringLiteral("attention_bounce"),
                     QStringLiteral("scroll_opens"), QStringLiteral("spring_every_icon"), QStringLiteral("slow_motion"),
                     QStringLiteral("mark_pointed"),
                     QStringLiteral("menu_hold_ms"), QStringLiteral("space_springs"), QStringLiteral("lock_size"),
                     QStringLiteral("lock_contents"), QStringLiteral("lock_position"),
                     QStringLiteral("window_reflections"), QStringLiteral("window_reflection_opacity")}},
                {QStringLiteral("blur"), {QStringLiteral("dock_shelf"), QStringLiteral("offset")}}}},
        {QStringLiteral("notifications"), {{QStringLiteral("notifications"), {QStringLiteral("banner_seconds")}}}},
        {QStringLiteral("datetime"),
            {{QStringLiteral("panel"),
                {QStringLiteral("clock_format"), QStringLiteral("clock_position"), QStringLiteral("clock_shows_time"),
                    QStringLiteral("clock_shows_date"), QStringLiteral("clock_region_time"),
                    QStringLiteral("clock_region_date"), QStringLiteral("clock_date_style")}}}},
        {QStringLiteral("desktop"), {{QStringLiteral("panel"), {QStringLiteral("translucent_menu_bar"),
                                                                    QStringLiteral("line_strength")}},
                                        {QStringLiteral("blur"),
                                            {QStringLiteral("menu_bar"), QStringLiteral("panel_opacity")}},
                                        {QStringLiteral("desktop_files"),
                                            {QStringLiteral("show"), QStringLiteral("hide_with_windows"),
                                                QStringLiteral("snap_to_grid"),
                                                QStringLiteral("deselect_after_opening"), QStringLiteral("arrange_by"),
                                                QStringLiteral("order"), QStringLiteral("icon_size"),
                                                QStringLiteral("grid_spacing"), QStringLiteral("text_size"),
                                                QStringLiteral("label_position"), QStringLiteral("label_align"),
                                                QStringLiteral("show_item_info"),
                                                QStringLiteral("show_icon_preview"),
                                                QStringLiteral("view_options_place")}},
                                        {QStringLiteral("desktop_menus"), {QStringLiteral("name")}},
                                        {QStringLiteral("desktop"), {QStringLiteral("picture")}}}},
        {QStringLiteral("icons"), {{QStringLiteral("app_icons"), {}}, {QStringLiteral("app_names"), {}},
                                      {QStringLiteral("app_grid"),
                                          {QStringLiteral("hidden"), QStringLiteral("categories")}}}},
        {QStringLiteral("sound"),
            {{QStringLiteral("sounds"), {QStringLiteral("alert"), QStringLiteral("enabled"), QStringLiteral("pack"),
                                            QStringLiteral("volume_feedback")}}}},
        {QStringLiteral("trackpad"),
            {{QStringLiteral("input"),
                {QStringLiteral("tap_to_click"), QStringLiteral("natural_scroll"), QStringLiteral("touchpad_speed"),
                    QStringLiteral("touchpad_acceleration"), QStringLiteral("secondary_click")}}}},
        {QStringLiteral("mouse"),
            {{QStringLiteral("input"), {QStringLiteral("mouse_speed"), QStringLiteral("mouse_acceleration"),
                                           QStringLiteral("mouse_natural_scroll"), QStringLiteral("mouse_scroll_speed"),
                                           QStringLiteral("left_handed"), QStringLiteral("middle_click_paste"),
                                           QStringLiteral("shake_to_find"), QStringLiteral("shake_sensitivity"),
                                           QStringLiteral("hide_pointer_when_typing"),
                                           QStringLiteral("hide_pointer_after_seconds")}},
                {QStringLiteral("pointer"), {QStringLiteral("size")}}}},
        {QStringLiteral("energy"),
            {{QStringLiteral("idle"), {QStringLiteral("lock_before_sleep"), QStringLiteral("screen_off_after_seconds"),
                                          QStringLiteral("sleep_after_seconds")}},
                {QStringLiteral("power"), {QStringLiteral("lid_closed"), QStringLiteral("lid_turns_off_screen")}}}},
        {QStringLiteral("display"),
            {{QStringLiteral("display"), {QStringLiteral("scale"), QStringLiteral("screens"),
                                             QStringLiteral("main_screen"), QStringLiteral("sharp_x11")}}}},
        {QStringLiteral("desktops"),
            {{QStringLiteral("desktops"),
                 {QStringLiteral("count"), QStringLiteral("drag_to_edge_ms"), QStringLiteral("swipe_fingers")}},
                {QStringLiteral("window_overview"), {QStringLiteral("show_group_icons")}}}},
        {QStringLiteral("windows"),
            {{QStringLiteral("window"),
                 {QStringLiteral("snap_to_edges"), QStringLiteral("quit_closes_app"),
                     QStringLiteral("switcher_windows"), QStringLiteral("borderless_full_screen"),
                     QStringLiteral("snap_distance"), QStringLiteral("zone_picker"), QStringLiteral("resize_reach"),
                     QStringLiteral("drag_key"),
                     QStringLiteral("title_double_click"), QStringLiteral("button_side"), QStringLiteral("fade_title_bars"),
                     QStringLiteral("round_tiled_title_bars"),
                     QStringLiteral("button_order"), QStringLiteral("gaps"), QStringLiteral("gap_size"),
                     QStringLiteral("games_fill_screen"), QStringLiteral("full_size_apps")}},
                {QStringLiteral("gtk"), {QStringLiteral("button_side"), QStringLiteral("button_order")}},
                {QStringLiteral("steam"), {QStringLiteral("drops")}}}},
        {QStringLiteral("general"),
            {{QStringLiteral("theme_schedule"), {QStringLiteral("enabled"), QStringLiteral("day"),
                                                    QStringLiteral("night"), QStringLiteral("night_from"),
                                                    QStringLiteral("day_from")}},
                {QStringLiteral("panel"), {QStringLiteral("hidden")}},
                {QStringLiteral("gtk"), {QStringLiteral("use_theme")}},
                {QStringLiteral("qt"), {QStringLiteral("use_theme")}},
                {QStringLiteral("icons"), {QStringLiteral("programs"), QStringLiteral("dock_and_menu_bar")}}}},
        {QStringLiteral("keyboard"),
            {{QStringLiteral("shortcuts"), {}}, {QStringLiteral("commands"), {}},
                {QStringLiteral("game_keys"), {QStringLiteral("all_x11")}},
                {QStringLiteral("input"), {QStringLiteral("keyboard_layout"), QStringLiteral("keyboard_variant"),
                                              QStringLiteral("keyboard_switch_key")}}}},
        {QStringLiteral("startup"), {{QStringLiteral("session"), {QStringLiteral("users_autostart")}}}},
        {QStringLiteral("login"),
            {{QStringLiteral("greeter"),
                 {QStringLiteral("background_mode"), QStringLiteral("background_picture"),
                     QStringLiteral("background_blur"), QStringLiteral("background_veil"),
                     QStringLiteral("follow_schedule"), QStringLiteral("show_clock"),
                     QStringLiteral("match_clock_format"), QStringLiteral("show_keyboard"),
                     QStringLiteral("show_battery"), QStringLiteral("handoff_style"),
                     QStringLiteral("screen_off_after_seconds"), QStringLiteral("follow_idle_screen_off")}},
                {QStringLiteral("lock"), {QStringLiteral("style")}}}},
    };

    QList<Choices::Key> keys;
    for (const auto& [table, names] : panes.value(pane))
    {
        if (names.isEmpty())
        {
            keys.append({table, QString()});
        }
        for (const QString& name : names)
        {
            keys.append({table, name});
        }
    }
    return keys;
}
