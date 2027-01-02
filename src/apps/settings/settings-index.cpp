#include "settings-index.hpp"

#include <algorithm>

#include "choices.hpp"

const QList<Setting>& all_settings()
{
    static const QList<Setting> settings = {
        {"general", "theme_choice", "Theme:", "look appearance style"},
        {"general", "theme_schedule", "Schedule:", "night day dark light automatic", "Theme at night"},
        {"general", "theme_night", "At night, use", "dark", "Theme at night"},
        {"general", "toolkits_gtk", "GTK programs:", "gnome look"},
        {"general", "toolkits_qt", "Qt programs:", "kde look"},
        {"general", "toolkits_icons", "Icons in programs:", "icon theme"},
        {"general", "toolkits_icons_desktop", "Icons in the Dock\nand menu bar:", "icon theme"},
        {"general", "menu_bar_show", "Show in the menu bar:", "tray status icons running programs search load session"},

        {"desktop", "desktop_picture", "Picture:", "wallpaper background image", "Desktop picture"},
        {"desktop", "translucent_menu_bar", "Translucent menu bar", "transparent see-through"},
        {"desktop", "menu_bar_blur", "Blur menu bar", "", "", "blur.panel"},
        {"desktop", "menu_bar_transparency", "Transparency:", "opacity clear opaque", "Menu bar transparency"},
        {"desktop", "menu_bar_line", "Menu bar line:", "border edge"},
        {"desktop", "desktop_show_files", "Show the files of the Desktop folder", "icons"},
        {"desktop", "desktop_hide_with_windows", "Hide icons while a window is open"},
        {"desktop", "desktop_snap_to_grid", "Snap icons to grid", "arrange align"},
        {"desktop", "desktop_deselect_after_opening", "Deselect icons after opening"},
        {"desktop", "desktop_name", "Name in the menu bar:", "", "", "desktop_menus.name"},

        {"dock", "dock_size", "Size:", "icon bigger larger smaller", "Dock size"},
        {"dock", "dock_magnification", "Magnification:", "enlarge zoom grow pointer"},
        {"dock", "dock_position", "Position on screen:", "left bottom right side edge"},
        {"dock", "dock_pinning", "Along the edge:", "pin pinning start middle end corner", "Dock along the edge"},
        {"dock", "dock_side_outermost", "Put a side dock on the outermost display", "screen monitor"},
        {"dock", "dock_side_shadow", "Side icon shadow:"},
        {"dock", "dock_minimize_effect", "Minimize windows using:", "genie scale suck effect animation"},
        {"dock", "dock_minimize_into_app_icon", "Minimize windows into application icon"},
        {"dock", "dock_launch_animation", "Animate opening applications", "bounce launch start"},
        {"dock", "dock_indicators", "Show indicator lights for open applications", "dots running"},
        {"dock", "dock_autohide", "Automatically hide and show the Dock", "autohide"},
        {"dock", "dock_hide_wait", "Wait before showing:", "autohide delay", "Wait before the Dock shows"},
        {"dock", "dock_hide_slide", "Slide:", "autohide speed fast slow animation", "Speed of hiding the Dock"},
        {"dock", "dock_click_minimizes", "Click the front program's icon to minimize its window"},
        {"dock", "dock_single_program", "Hide all other programs when one is clicked", "single application mode"},
        {"dock", "dock_hold", "Hold for the menu:", "press long delay", "Hold an icon for its menu"},
        {"dock", "dock_dim_hidden", "Show their icons dimmed", "transparent faded", "Dim the icons of hidden programs"},
        {"dock", "dock_attention_bounce", "Bounce the icon of a program that wants it", "jump alert notify urgent",
            "Bounce icons that want attention"},
        {"dock", "dock_scroll_opens", "Scroll on an icon to open it", "wheel windows expose stack"},
        {"dock", "dock_space_springs", "Space opens the icon under the pointer", "drag spring-loaded folders"},
        {"dock", "dock_spring_every_icon", "Open every icon they rest on, not only folders", "drag spring-loaded programs",
            "Open every icon that dragged files rest on"},
        {"dock", "dock_lock_size", "Size", "fixed divider separator resize", "Lock the Dock’s size"},
        {"dock", "dock_lock_contents", "Contents", "fixed keep remove rearrange", "Lock the Dock’s contents"},
        {"dock", "dock_lock_position", "Position", "fixed side", "Lock the Dock’s position"},
        {"dock", "dock_mark_pointed", "Mark the item under the pointer", "stack highlight hover grid fan",
            "Mark the item under the pointer in open folders"},
        {"dock", "dock_slow_motion", "Hold Shift for slow motion", "animation speed minimize genie"},
        {"dock", "dock_window_reflections", "Reflect windows in the Dock's glass"},
        {"dock", "dock_reflection_strength", "Reflections:", "opacity strength", "Strength of the Dock’s reflections"},
        {"dock", "dock_blur", "Blur behind the Dock", "", "", "blur.dock"},
        {"dock", "dock_blur_amount", "Blur, menu bar too:", "strength", "Strength of the blur", "blur.panel blur.dock"},

        {"clipboard", "clipboard_keep", "Remember up to:", "history items", "Clipboard items to remember"},
        {"clipboard", "clipboard_remember", "Keep the history after logging out", "clipboard"},
        {"clipboard", "clipboard_pictures", "Keep copied pictures", "images"},
        {"clipboard", "clipboard_largest", "Largest item:", "size limit", "Largest clipboard item"},
        {"clipboard", "clipboard_in_menu_bar", "Show clipboard history in menu bar", "", "", "bar clipboard"},
        {"clipboard", "clipboard_in_dock", "Show clipboard history in the Dock"},

        {"desktops", "desktops_count", "Desktops:", "workspaces spaces number", "Number of desktops"},
        {"desktops", "desktops_swipe", "Swipe between desktops:", "fingers gesture workspaces"},
        {"desktops", "desktops_drag_to_edge", "A window held at the screen's side goes to the next desktop"},
        {"desktops", "desktops_show_group_icons", "Show application icons under windows", "overview mission control"},
        {"desktops", "menu_bar_every_screen", "Show the menu bar on every display", "screen monitor"},
        {"desktops", "menu_bar_own_menus", "Give each display the menus of its own window", "screen monitor"},
        {"desktops", "menu_bar_follows_pointer", "Brighten the menu bar of the display with the pointer"},

        {"windows", "windows_drag_key", "Move and resize a window by holding:", "drag key super alt"},
        {"windows", "windows_double_click", "A double click on a title bar:"},
        {"windows", "windows_buttons", "Window buttons:", "close minimize maximize left right"},
        {"windows", "windows_fade_title_bars", "Fade title bars with their window"},
        {"windows", "windows_round_tiled_title_bars", "Round title bars when tiled", "corners"},
        {"windows", "windows_snap", "Windows snap to the screen's sides", "tile edges"},
        {"windows", "windows_snap_distance", "Snap when this close:", "distance tile"},
        {"windows", "windows_zone_picker", "Show layouts when a window is dragged to the top", "zones tile"},
        {"windows", "windows_resize_reach", "Edge to resize by:", "border width"},
        {"windows", "windows_gaps", "Tiled windows have margins", "gaps"},
        {"windows", "windows_gap_size", "Margin:", "gap size", "Margin of tiled windows"},
        {"windows", "windows_games_fill", "Games have no margins", "gaps"},
        {"windows", "windows_full_size_apps", "Programs without margins:", "gaps"},
        {"windows", "windows_quit_closes_app", "Quit closes all of a program's windows"},
        {"windows", "windows_switcher_windows", "Choose a window in the program switcher", "alt tab"},
        {"windows", "windows_borderless", "Games fill the screen they ask for", "full screen borderless"},

        {"display", "display_size", "Size of text and pictures:", "scale resolution scaling dpi"},
        {"display", "display_resolution", "Resolution:", "mode pixels"},
        {"display", "display_refresh", "Refresh rate:", "hertz hz"},
        {"display", "display_vrr", "Variable refresh rate:", "vrr freesync g-sync"},
        {"display", "display_brightness", "Brightness:", "dim bright", "Display brightness"},
        {"display", "display_main_here", "Show the menu bar and dock on this screen", "main primary", "", "screens"},
        {"display", "display_use_here", "Use this screen", "turn off disable", "", "screens"},
        {"display", "display_sharp_x11", "Draw X11 programs sharply on scaled screens", "xwayland blurry"},

        {"energy", "energy_screen_off", "Switch the screen off after:", "display sleep"},
        {"energy", "energy_sleep", "Put the computer to sleep after:", "suspend"},
        {"energy", "energy_lock", "Lock the screen when it switches off and before sleep", "password"},
        {"energy", "energy_lid", "When the lid is closed:", "laptop"},
        {"energy", "energy_lid_screen_off",
            "Turn off the built-in screen while the lid is closed and another screen is connected"},
        {"energy", "energy_in_menu_bar", "Show battery status in menu bar", "", "", "bar battery"},

        {"keyboard", "keyboard_tab_shortcuts", "Shortcuts", "keys hotkeys", "Keyboard shortcuts"},
        {"keyboard", "keyboard_tab_input_sources", "Input Sources", "layout language typing"},
        {"keyboard", "keyboard_switch_label", "Switch to the next source with:", "layout language"},
        {"keyboard", "keyboard_game_keys_all_x11", "Function keys go to every X11 program, as to games"},

        {"mouse", "mouse_natural_scroll", "Natural scrolling", "direction wheel", "Mouse scroll direction"},
        {"mouse", "mouse_speed", "Tracking speed:", "pointer cursor", "Mouse speed"},
        {"mouse", "mouse_scroll_speed", "Scrolling speed:", "wheel", "Mouse scrolling speed"},
        {"mouse", "mouse_acceleration", "Acceleration", "pointer", "Mouse acceleration"},
        {"mouse", "mouse_primary", "Primary mouse button:", "left-handed right"},
        {"mouse", "mouse_middle_click_paste", "Paste the selected text with the middle button"},
        {"mouse", "mouse_shake_to_find", "Shake the pointer to find it", "cursor locate"},
        {"mouse", "mouse_shake_needed", "Shake needed:", "cursor", "Shake needed to find the pointer"},
        {"mouse", "mouse_hide_pointer_typing", "Hide the pointer while typing", "cursor"},
        {"mouse", "mouse_hide_pointer_after", "Hide the pointer after:", "cursor idle"},
        {"mouse", "mouse_pointer_size", "Pointer size:", "cursor bigger"},

        {"trackpad", "trackpad_tap", "Tap to click", "touchpad"},
        {"trackpad", "trackpad_natural_scroll", "Natural scrolling", "direction", "Trackpad scroll direction"},
        {"trackpad", "trackpad_speed", "Tracking speed:", "touchpad pointer", "Trackpad speed"},
        {"trackpad", "trackpad_acceleration", "Acceleration", "touchpad pointer", "Trackpad acceleration"},
        {"trackpad", "trackpad_secondary", "Secondary click:", "right click two fingers corner"},

        {"sound", "sound_alert", "Alert sound:", "beep"},
        {"sound", "sound_pack", "Sound pack:", "sound theme effects"},
        {"sound", "sound_enabled", "Play the desktop's sounds", "effects mute"},
        {"sound", "sound_volume_feedback", "Play a sound when the volume is changed"},
        {"sound", "sound_output", "Output:", "speakers headphones device", "Sound output"},
        {"sound", "sound_output_volume", "Output volume:", "loud quiet"},
        {"sound", "sound_input", "Input:", "microphone device", "Sound input"},
        {"sound", "sound_input_volume", "Input volume:", "microphone"},
        {"sound", "sound_in_menu_bar", "Show volume in menu bar", "", "", "bar volume"},

        {"network", "network_join_hidden", "Hidden Network…", "wi-fi ssid"},
        {"network", "network_in_menu_bar", "Show Wi-Fi status in menu bar", "", "", "bar network"},

        {"bluetooth", "bluetooth_on", "Bluetooth on", "turn off"},
        {"bluetooth", "bluetooth_in_menu_bar", "Show Bluetooth in menu bar", "", "", "bar bluetooth"},

        {"notifications", "banner_time", "Notification banners stay:", "seconds time long"},
        {"notifications", "notifications_in_menu_bar", "Show notifications in menu bar", "", "", "bar notifications"},

        {"datetime", "datetime_in_menu_bar", "Show date and time in menu bar", "clock", "", "bar clock"},
        {"datetime", "datetime_position", "Position in menu bar:", "left center right", "Position of the clock"},
        {"datetime", "datetime_show_time", "Show the time", "clock"},
        {"datetime", "menu_bar_seconds", "Display the time with seconds", "clock"},
        {"datetime", "menu_bar_24_hours", "Use a 24-hour clock", "am pm"},
        {"datetime", "datetime_region_time", "Use the region's time format", "locale"},
        {"datetime", "datetime_weekday", "Show the day of the week", "clock"},
        {"datetime", "datetime_show_date", "Show date", "clock"},
        {"datetime", "datetime_region_date", "Use the region's date format", "locale"},
        {"datetime", "datetime_date_style", "Date style:", "long medium short"},

        {"calendar", "calendar_days_per_week", "Days per week:"},
        {"calendar", "calendar_first_weekday", "Start week on:", "monday sunday first"},
        {"calendar", "calendar_day_starts", "Day starts at:"},
        {"calendar", "calendar_day_ends", "Day ends at:"},
        {"calendar", "calendar_show", "Show:", "day week", "Hours shown at a time"},
        {"calendar", "calendar_holidays", "Show Holidays calendar"},
        {"calendar", "calendar_year_events", "Show events in year view"},
        {"calendar", "calendar_default", "Default calendar:"},
        {"calendar", "calendar_clock_click", "Clicking the clock shows:", "popover"},
        {"calendar", "calendar_icon_date", "Show today’s date on the Almanac icon", "dock"},

        {"login", "login_background", "Background:", "wallpaper", "Login screen background"},
        {"login", "login_custom_picture", "Picture:", "wallpaper", "Login screen picture"},
        {"login", "login_blur", "Blur strength:", "", "Login screen blur"},
        {"login", "login_follow_schedule", "Follow day/night theme schedule", "dark"},
        {"login", "login_show_clock", "Show clock matching menu bar format"},
        {"login", "login_show_status", "Show keyboard layout and battery in top right"},
        {"login", "login_handoff", "Login transition:", "animation fade"},
        {"login", "login_lock_style", "Lock screen style:"},
        {"login", "login_dpms", "Display sleep at login:", "screen off"},
        {"login", "login_sync_enable", "Sync my look to the login screen"},
        {"login", "login_display_as", "Display login as:", "users list name"},
        {"login", "login_default_session", "Default session:"},
        {"login", "login_show_power", "Show Sleep, Restart and Shut Down buttons"},

        {"startup", "startup_add", "Add…", "autostart open at login", "Programs that open at login"},

        {"defaults", "defaults_web", "Web browser:", "internet links"},
        {"defaults", "defaults_mail", "Email:", "mail"},
        {"defaults", "defaults_folders", "Folders:", "file manager", "Program for folders"},
        {"defaults", "defaults_text", "Text files:", "editor", "Program for text files"},
        {"defaults", "defaults_images", "Pictures:", "photos viewer", "Program for pictures"},
        {"defaults", "defaults_documents", "PDF documents:", "", "Program for PDF documents"},
        {"defaults", "defaults_video", "Video:", "player films movies", "Program for video"},
        {"defaults", "defaults_music", "Music:", "player audio", "Program for music"},
        {"defaults", "defaults_terminal", "Terminal:", "console shell"},

        {"icons", "icons_choose", "Choose Icon…", "picture change", "Icon of an application"},
        {"icons", "icons_name_label", "Name:", "rename title", "Name of an application"},
        {"icons", "icons_in_app_grid", "Show in the app grid", "hide launchpad"},
        {"icons", "app_grid_categories", "Show categories as folders in the app grid", "launchpad"},

        {"extensions", "extensions_open_folder", "Open Extensions Folder…", "plugins add-ons"},
    };
    return settings;
}

static QString on_one_line(QString text)
{
    return text.replace(QLatin1Char('\n'), QLatin1Char(' '));
}

// 0 for text that begins with it, 1 where a word of it does, 2 where it is inside, 3 for nowhere
static int how_near(const QString& text, const QString& wanted)
{
    qsizetype at = text.indexOf(wanted, 0, Qt::CaseInsensitive);
    if (at <= 0)
    {
        return at == 0 ? 0 : 3;
    }
    for (; at > 0; at = text.indexOf(wanted, at + 1, Qt::CaseInsensitive))
    {
        if (!text[at - 1].isLetterOrNumber())
        {
            return 1;
        }
    }
    return 2;
}

bool has_what_it_needs(const Choices& choices, const QString& needs, int screens)
{
    if (needs.isEmpty())
    {
        return true;
    }
    if (needs == QLatin1String("screens"))
    {
        return screens > 1;
    }
    if (needs.startsWith(QLatin1String("bar ")))
    {
        return choices.value(QStringLiteral("panel"), QStringLiteral("right")).toStringList().contains(needs.mid(4));
    }
    // any one of several will do
    const QStringList places = needs.split(QLatin1Char(' '));
    return std::any_of(places.cbegin(), places.cend(), [&choices](const QString& place) {
        const QVariant value = choices.value(place.section(QLatin1Char('.'), 0, 0), place.section(QLatin1Char('.'), 1));
        return value.isValid() && (value.typeId() != QMetaType::Bool || value.toBool());
    });
}

QList<FoundSetting> find_settings(const QVariantMap& words, const QStringList& panes, const QString& text,
    const std::function<bool(const QString&)>& has)
{
    const QString wanted = text.simplified();
    if (wanted.isEmpty())
    {
        return {};
    }
    QList<QPair<int, FoundSetting>> ranked;
    for (const Setting& setting : all_settings())
    {
        const QString pane = QLatin1String(setting.pane);
        if (!panes.contains(pane) || (has && !has(QLatin1String(setting.needs))))
        {
            continue;
        }
        const QString word = QLatin1String(setting.word);
        const QString row = on_one_line(words.value(word, QString::fromUtf8(setting.fallback)).toString());
        QString title = words.value(word + QStringLiteral("_found"), QString::fromUtf8(setting.title)).toString();
        if (title.isEmpty())
        {
            title = row.endsWith(QLatin1Char(':')) ? row.chopped(1) : row;
        }
        int near = std::min(how_near(title, wanted), how_near(row, wanted));
        // another name counts from the beginning of a word
        if (near == 3 && how_near(QString::fromUtf8(setting.also), wanted) > 1)
        {
            continue;
        }
        ranked.append({near, {pane, title, row}});
    }
    std::stable_sort(
        ranked.begin(), ranked.end(), [](const auto& one, const auto& other) { return one.first < other.first; });
    QList<FoundSetting> found;
    for (const auto& [near, setting] : ranked)
    {
        // two rows of one thing are one find
        const bool again = std::any_of(found.cbegin(), found.cend(), [&setting = setting](const FoundSetting& one) {
            return one.pane == setting.pane && one.title == setting.title;
        });
        if (!again)
        {
            found.append(setting);
        }
    }
    return found;
}
