# Configuration

Most things can be changed in the Settings window. This page is for everything else, and for when you want to know where your settings actually live.

## Desktops

A *desktop* is a config file. It names a theme and says how the desktop behaves.

Mavernix comes with one, `plain`: light and flat, with the keys you'd expect on Linux. It lives in `data/config/` and is installed into `/usr/share/mavernix/config/`. The Theme Installer adds the desktops for each look it builds to `~/.local/share/mavernix/config/`. For Sea Lion, those are `sea-lion` and `sea-lion-dark` (see [using the desktop](usage.md#the-sea-lion-look)).

If you haven't picked one, the desktop the Theme Installer added last starts. Before it has added any, that's `plain`.

To pick one, use the Theme pane in Settings. The change happens right away and is saved in `~/.config/mavernix/desktop`. In a terminal inside the session, `mavernix-switch NAME` does the same thing. After installing a new version, `mavernix-reload` brings the running session up to it without logging out: theme updates, the session's settings and a fresh panel and dock, while open programs stay open. Only a change to the compositor's own plugins still needs a new login.

Switching rewrites everything that depends on the desktop and restarts the panel and dock, and the compositor redraws every window frame. Programs that are already open keep their old look until you start them again. That's because a toolkit only reads its theme when a program starts.

### One desktop by day, another at night

Settings, Theme, **At night, use** switches to another desktop at night, for example from Sea Lion to Sea Lion Dark, and back in the morning. The times are yours (19:00 until 07:00 to begin with). The theme in use when you tick the box becomes the day's. The choice is kept in your choices file as a table:

```toml
[theme_schedule]
enabled = true
day = "sea-lion"
night = "sea-lion-dark"
night_from = "19:00"     # the night may run past midnight
day_from = "07:00"
warn_minutes = 5         # 0: no warning
```

A few minutes before a change, a banner says so ("Sea Lion Dark at 19:00"). A click on it changes right away. Otherwise the switch happens at the time, unless a window is full screen, such as a game or a video. Then it waits until there's none. A login starts the desktop for the time of day, so there's nothing to switch then.

The schedule acts only when the clock passes one of the two times. A theme you pick yourself in between stays until the next change. The shell (`src/shell/ThemeSchedule.qml`) and the login (`src/session/theme_schedule.py`) share the rule.

### A desktop of your own

Copy one of the config files into `~/.local/share/mavernix/config/` under a new name. You can also start one directly with `start-desktop /path/to/my.toml`. `plain.toml` explains each key whose meaning isn't obvious.

You don't have to copy everything. A config that says `based_on = "NAME"` is that desktop with your own keys laid on top. So a tiny file can change just one thing about a desktop you like.

## What you change while using it

Some things you change as you go: which programs are in the dock, its size, magnification, and anything you set in the Settings window. These aren't written into the config. They go into a file of your own, `~/.config/mavernix/NAME.json`, which is laid over the config every time the desktop starts.

Want a desktop's defaults back? Settings has **Restore Defaults…** at the bottom of each pane, for that pane's choices, and **Reset All Settings…** under the overview, for all of them. Both ask first. Reset All keeps a copy of the file as `NAME.json.backup`; renaming it back undoes the reset. Deleting the file by hand does the same as Reset All. The Dock's own menu (right-click a separator) has **Reset to Original Size** once you've resized it.

A desktop based on another one shares its file. So whatever you set under one stays when you switch to the other.

## Keys and gestures

In the config, keys are under `[shortcuts]` and `[commands]`, touchpad gestures under `[gestures]`, and the touchpad itself under `[input]`. The Keyboard pane in Settings changes keys without you having to edit any files.

Some games need the function keys that are also the desktop's shortcuts, like Sea Lion's F3, F4 and F11. Pressed alone, these keys go to the game instead when its window is full screen, or when its app ID (an X11 program's WM_CLASS) matches `[game_keys] games`. By default that list is Steam's games (`"steam_app_*"`) and Minecraft. `[game_keys] all_x11 = true` (Settings, Keyboard) sends them to every X11 program, which suits games run under Wine. Programs started by Steam or Lutris count as games too, `[games] programs` adds more app IDs, and `[games] not_games` lists windows that always leave those keys to the desktop, even full screen.

Closing and quitting work like this:
- `close_window` closes the front window.
- `quit_app` closes every window of the front program. It has no key unless you give it one.
- With `[window] quit_closes_app = true` (Settings, Windows), the `close_window` key and Quit in the menu bar close all of the program's windows, as on OS X.

The layouts offered to a window dragged toward the top of the screen are `[window] zone_layouts`: a list of layouts, each a list of zones with a `name` and a `box` of left, top, width and height in percent of the room windows may use.

```toml
[window]
zone_layouts = [
    [{ name = "Left Half", box = [0, 0, 50, 100] }, { name = "Right Half", box = [50, 0, 50, 100] }],
    [{ name = "Middle", box = [20, 0, 60, 100] }],
]
```

A name can't hold `,` `;` `|` `#` or `\`. Zones of one layout may overlap, and then the later one is picked where they do. `zone_picker = false` (Settings, Windows) turns the plate off, and `zone_picker_distance` is how many pixels below the menu bar the pointer wakes it. It needs `snap_to_edges`. How the plate looks is the theme's ([Overlays](themes/overlays.md)).

In the program switcher, Down on the marked program shows its windows, most recently used first, and letting go of the key goes to the marked one. `[window] switcher_windows = false` (Settings, Windows) turns that off.

Two keys belong to the compositor, so they work even when nothing else does: Super+Enter opens a terminal, and Ctrl+Alt+Backspace ends the session right away. [Using the desktop](usage.md) lists the keys for each desktop.

The keyboard layout is your system's (see `localectl status`) until you pick one in Settings, Keyboard, Input Sources.

## The emoji menu

`[shortcuts] emoji` opens it, and `[emoji]` sets its size (`columns`, `rows`), how many recently used emoji lead the list (`keep_recent`, 0 for none) and its wording.

`insert` says how a chosen emoji reaches the program:

- `"paste"`, the default, lends it to the clipboard and the selection, presses Shift+Insert, and puts back what was there as soon as the program has read it. It works in nearly every program, terminals included, and the emoji stays out of the clipboard history.
- `"type"` sends it as key presses and never touches the clipboard. Terminals and GTK and Qt programs read those, but Chrome and programs running under X11 don't.

## Screens

A high-density screen is drawn at twice its pixels, any other at its normal size. To change that, set `[display] scale`, or use Settings, Displays while the desktop runs.

Settings, Displays also picks each screen's resolution and refresh rate. It saves them as `[display.screens.NAME] mode = "1920x1080@60000"`, with the refresh rate in millihertz. When you try a new mode, it switches back after 15 seconds unless you choose to keep it.

A screen built into the computer (eDP, LVDS, DSI) often reports only its own size. For those, Settings also offers the usual smaller sizes of the same shape, at the screen's own refresh rates. The graphics card stretches them to fill the screen, so they look a bit less sharp, but programs and games have fewer pixels to draw. Wayfire sets such a size from timings the session writes next to it (`custom_mode`, the way `cvt -r` makes them).

With more than one screen, the panel goes on the screen named in `[display] main_screen`, or on the first one if that isn't set. With `[panel] every_screen = true` every screen gets a panel, all showing the same menus. Add `menus_per_screen = true` and each panel shows the window last used on its screen instead. A press on a screen or its panel makes it the active one, and the other panels fade to the theme's `panel.inactive_opacity`, 0.6 by default. With `bar_follows_pointer = true`, the default, the panel of the screen with the pointer is the bright one instead, while each panel keeps its menus.

There is one dock, on one screen at a time, as on OS X Mavericks. It starts on the main screen, or on the lowest screen below it if screens are stacked. To bring it to another screen, push the pointer down against that screen's bottom edge. Once the pushing adds up to about a sixth of a second the dock slides out of the screen it was on and rises on this one. Short pushes one after another count together, and so does a push that comes in at a slant.

A pointer that only brushes the edge, rests on it or slides along it does nothing. A held mouse button stops the push, and so do an open stack or dock menu and the application grid. A bottom edge with another screen under it does not count. Plugging in, unplugging or rearranging screens puts the dock back where it starts. `[dock] follows_dig = false` keeps it there for good.

The app grid opens on the dock's screen when its tile is clicked, and on the screen with the pointer when its key, a pinch or a menu asks for it.

`[dock] position` puts the dock at the `"bottom"`, `"left"` or `"right"` of the screen. Settings, the dock's separator menu (Position on Screen) and, in Sea Lion, Apple menu > Dock change it while the desktop runs.

A dock on the left or right stays on the main screen. With `[dock] side_screen = "outermost"` (Settings, Dock) it goes to the outermost screen past the main one on that side, as on Mavericks. Either way only a bottom dock follows a push to another screen. On an edge that another screen touches, the pointer runs on into that screen, so a push there cannot bring a hidden dock up. Over a full screen window, a push against its own edge brings it up. Desktop files, notification banners and the notification list keep clear of a dock on the right, the application grid lays itself out beside a side dock, and minimised windows pour into it sideways.

`[dock] side_icon_shadow` (Settings, Dock, Side icon shadow) sets how dark the icons' shadow on a side dock is, from 0 for none to 0.4, 0.22 at first. It shows where the theme gives a side dock a shadow, as Sea Lion does.

Over a full screen window the dock is out of sight. The same push at its screen's bottom edge brings it up over the window, and it goes again when the pointer has left it. While the dock's screen shows a full screen window, resting the pointer at the bottom edge of a screen that does not is enough to bring the dock there.

On a screen drawn at more than 100%, X11 programs look blurry by default: they draw at 100% and the compositor stretches the result. With `[display] sharp_x11 = true` (Settings, Displays), they're drawn at the pixels of the screen with the largest scale instead, and scaled down on the others, so a window keeps its size when it moves between screens. They're told that scale through `Xft.dpi` so they can size themselves. Qt, Chromium, Electron and GTK's text follow it, but only in programs started after the change. Some programs, games among them, ignore it and look small.

To turn a screen off, pick it in Settings, Displays and untick Use this screen. That's saved as `[display.screens.NAME] enabled = false`. Screens that are off are listed under the picture, each with a button to turn it back on. One screen always stays on.

X11 programs (Steam, games under Proton or Wine, most SDL games) treat that same screen as their main one: they open on it and offer its resolutions. Without this, Xwayland names no main screen and games pick whichever one comes first. To turn it off, set `[display] x11_primary = false`.

X11 games get the screen they ask for:

- A full-screen game (Wine and Proton games go full screen themselves) opens on the screen it asked for, normally the main one. Otherwise the compositor would put it on whichever screen had the focus, perhaps not the one whose resolution it chose.
- Some native games open a window without a frame that covers the whole screen, instead of asking to be full screen. Mavernix makes such a window full screen, as KWin and GNOME do; otherwise the compositor would fit it between the menu bar and the Dock, and the game would be cut short.

To turn both off, untick "Games fill the screen they ask for" in Settings, Windows, or set `[window] borderless_full_screen = false`.

A program that draws its own title bar, like Steam, asks the compositor to move its window when you drag that title bar. Steam sometimes asks at other moments too, for example when it shows itself again from its tray menu. The window would then stick to the pointer until the next click, perhaps pulled to the screen where you last clicked. So such a request is only followed while a mouse button or finger is down. To follow every request, set `[window] x11_moves_need_button = false`.

A screen that supports variable refresh rate (VRR, also sold as FreeSync or G-Sync Compatible) gets a choice in Settings, Displays. It's saved as `[display.screens.NAME] vrr`:

- `"off"`, the default
- `"games"`: on only while a full-screen window shows on that screen. That's how games run, and the desktop doesn't flicker on screens that do so when their refresh rate drops.
- `"always"`

## Middle-click paste

By default, selecting text and pressing the middle mouse button pastes it, as on other Linux desktops. To turn that off everywhere, untick it in Settings, Mouse, or set `[input] middle_click_paste = false`. It takes effect the next time you log in. X11 programs still paste among themselves.

## Scroll momentum

With `[input] scroll_momentum = true` a two-finger trackpad scroll coasts on and slows down after the fingers lift, in programs that do not do this themselves. It's off at first.

## Shake to find the pointer

As on El Capitan, shaking the pointer quickly back and forth can make it big for a moment, so it's easy to find. It's off at first: tick it in Settings, Mouse, or set `[input] shake_to_find = true`. It works with a mouse and a trackpad, but not while a button is held, or over a full-screen window or a game that has taken the pointer.

How hard you have to shake is up to you: Settings, Mouse, **Shake needed**, from Little to Lots, or `[input] shake_sensitivity` from 1 to 5. The default is 3: five quick turns, each after about 90 pixels. At 1 it reacts to four short turns of 40 pixels, which ordinary quick pointing can set off.

## Hiding the pointer

The pointer can get out of the way while you type, as KWin's Hide Cursor effect does on Plasma. It's off at first: tick **Hide the pointer while typing** in Settings, Mouse, or set `[input] hide_pointer_when_typing = true`. A key that types a character hides it, with or without Shift. Shortcuts with Ctrl, Alt or Super, the number pad, and keys such as Return, Backspace, Tab, Escape, the arrows and the function keys leave it alone, since they tend to go with the mouse. Moving the mouse, pressing a button, turning the wheel or using a pen brings it back, as the pointer the program under it asks for. Programs get every pointer event meanwhile.

It can also hide once the mouse has rested: Settings, Mouse, **Hide the pointer after**, or `[input] hide_pointer_after_seconds`, where 0 is never. Keys don't count as using the mouse, so typing never puts that off.

## Pointer size

The pointer's size is yours, not the theme's: Settings, Mouse, **Pointer size**, from Normal to Large, or `[pointer] size` in pixels. Left out, the theme's own size applies. A new import of a theme keeps yours. The slider stops at the sizes Sea Lion's pointers are drawn at, 24, 30, 36, 48, 60, 72 and 96, so none is scaled. The desktop and GTK programs follow at once, programs that were already open when they start again.

```toml
[pointer]
size = 48
```

## Wayfire's own settings

The session writes Wayfire's settings file anew at every login and on every change, so editing it by hand doesn't last. Put your own Wayfire settings in `~/.config/mavernix/wayfire.ini` instead. It's added after everything the session writes, and Wayfire takes the last value it reads, so yours win. For example:

```ini
[output:DP-1]
vrr = true
```

To load another of Wayfire's plugins, name it under `[core]` there. It's added to the desktop's own plugins rather than replacing them. For example, to move a window to the next screen:

```ini
[core]
plugins = oswitch

[oswitch]
next_output_with_win = <shift> <super> KEY_RIGHT
```

A mistake there can break the session, and these settings aren't supported the way the desktop's own are. If something goes wrong, move the file away first.

## Locking

These lock the screen:

- Ctrl+Super+L on Sea Lion, Super+L on the others
- going to sleep
- `loginctl lock-session`
- ten minutes without input. Change the time under `[idle]` in the config, or in Settings, Energy Saver.

`[idle] sleep_after_seconds` puts the computer to sleep after a while without input. It's 0, meaning never, unless you set it.

`[power] lid_closed` decides what closing the lid does:

- `"sleep"` follows your system's own rule (logind's `HandleLidSwitch`).
- `"lock"` locks the screen. Like logind, it leaves a docked laptop alone, meaning one connected to a dock or a second screen, as logind counts it.
- `"nothing"` does nothing.

With `[power] lid_turns_off_screen = true` (Settings, Energy Saver), closing the lid while another screen is connected turns the built-in screen off, the way a Mac works with its lid shut. Opening the lid turns it back on. Whether the computer sleeps when the lid closes still depends on `lid_closed`, and on logind, which by default leaves a laptop with a second screen awake.

`"lock"` and `"nothing"` need UPower. Settings, Energy only offers the choice on a computer that UPower reports a lid for.

Before you rely on locking, try it once with the desktop running in a window inside another desktop (see [building](building.md#try-it-in-a-window)). The keys that end the session don't work while the screen is locked.

## Programs started at login

The programs in the config's `[session] autostart` start together with the desktop. So do the entries in `~/.config/autostart` and in your system's autostart folders (`/etc/xdg/autostart`), started through `dex`, unless you set `[session] users_autostart = false`.

Settings, Startup lists them all. Unticking one writes a copy into `~/.config/autostart` that says `Hidden=true`. Add… copies an installed program's entry there.

Ticking Hide beside one makes it open minimized at login, as Hide does in OS X's Login Items: its first window goes straight to the Dock, without being drawn and without taking the keyboard from what you are doing. The entry then says `X-Mavernix-HideAtLogin=true`. This is for programs with no way of their own to start hidden, such as Lutris, and Thunderbird on Linux. Only the program's first window is hidden, and only if it opens within a minute of login, so opening the program later, from the Dock or anywhere else, shows its window as usual. Until the window has been shown once, its Dock tile shows the program's icon instead of a picture of the window.

## The panel's items

The icons at the right end of the panel show what your computer's own services report. If a service isn't running, its icon simply takes up no room.

| Item | Service | Arch package |
|---|---|---|
| sound | PipeWire | `pipewire`, `wireplumber` |
| network | NetworkManager | `networkmanager` |
| Bluetooth | BlueZ | `bluez` |
| battery | UPower | `upower` |

Which items show up, and in what order, is set by `right` under `[panel]`. [Panel items](panel-items.md) explains how to add your own.

## The dock

`[dock] groups` lists what the dock holds, group by group, with a separator between groups. A place is a program's desktop entry ID, such as `"foot"`, or a table:

```toml
[dock]
groups = [
    ["foot", { name = "App Grid", icon = "view-app-grid", shell = "app_grid" }],
    [
        { name = "Downloads", icon = "folder-download", folder = "~/Downloads", view = "fan", order = "added" },
        { name = "Programs", icon = "folder", programs = true, view = "grid" },
    ],
]
```

- `shell` runs one of the shell's actions (see [the desktop's menus](#the-desktops-menus)), `command` runs a command.
- `folder` shows what's in a folder, as a `"fan"`, a `"grid"`, a `"list"` or `"automatic"` (a fan while the folder is small, else a grid), sorted by `"name"`, `"added"`, `"modified"`, `"created"` or `"kind"`. `cell_size` is how wide an item's place in the grid is, from 80 to 512 pixels, which Super with plus and minus changes while the grid is open. Without it the grid shows as many as fit.
- `programs = true` is a folder of every installed program, shown like any folder, as a `"fan"`, a `"grid"` or a `"list"`. Its `order` is the same as a folder's: by `"added"` the newest programs come first, and by `"kind"` they're grouped by their main category. Its `subfolders`, each `{ name, icon, categories }`, gather the programs of those categories into a folder inside it, such as Sea Lion's Utilities for the `System` category; in a grid it opens in place with a back button, in a list as a submenu. A grid with more programs than fit on the screen scrolls. Its last entry opens the app grid. Both desktops have one. If you removed it, drag a folder of launchers, such as `/usr/share/applications`, onto the dock to get it back.

Once you've changed the dock by hand, your own groups in `NAME.json` replace the config's, so a new place in the config only shows up after you delete that file.

Right-clicking a program in the dock also lists the program's own entries from its launcher, such as New Window or New Private Window. `[dock] actions_when_closed = false` shows them only while the program runs.

A click on a program's icon brings it to the front, as on OS X. With `[dock] click_minimizes = true` (Settings, Dock, Icons), a click on the icon of the program already in front minimizes its front window instead.

These are in Settings, Dock, as well. A key left out keeps what the theme or the dock does by itself:

```toml
[dock]
pinning = "middle"         # along its edge: "start", "middle" or "end"
minimize_effect = "genie"  # or "scale" or "suck", instead of the theme's
launch_animation = true    # icons bounce while a program starts, or else its light pulses
indicators = true          # lights under open programs
autohide_delay_ms = 150    # how long a hidden dock waits before it comes up
autohide_time = 1.0        # how many times the theme's time its slide takes, 0 for none
menu_hold_ms = 500         # how long a press takes to open an icon's menu
single_program = false     # a click on a program hides all others
dim_hidden = false         # the icon of a hidden program is half see-through
attention_bounce = true    # the icon of a program that wants attention bounces
scroll_opens = false       # the wheel over an icon opens it
spring_every_icon = false  # files resting on any icon open it, not only on folders
slow_motion = false        # Shift held slows the desktop's motions down to five seconds
mark_pointed = false       # in an open folder the pointer marks items as the arrow keys do
lock_size = false          # the divider doesn't resize the dock
lock_contents = false      # nothing is added, moved or taken out
lock_position = false      # the dock stays on its side
```

Keys held while you click change what a click does. Super shows the program's launcher in the file manager, Alt hides the program you leave, and both together hide every other program. Alt on the program in front hides it. A hidden program's windows are gone from the screen and have no tiles, and a click on its icon brings them all back. Super on a folder shows it in the file manager, and Super with Alt opens it there. While a program's menu is open, Alt turns Hide into Hide Others and Quit into Force Quit.

Dragging the divider resizes the dock. With Alt the icons grow in steps of 16, and with Shift the drag carries the dock to the left, right or bottom edge. Ctrl and Shift held over the dock turn magnification the other way for as long as you hold them.

With `slow_motion`, holding Shift slows down minimizing, folders in the dock, the app grid, the window overview and the windows of one program. Their shortcuts then work with Shift held too, unless that is another shortcut already, so a game loses Shift with F3 and F4 to the desktop.

With several desktops, a click on the program in front goes to the next desktop where it has a window, unless `click_minimizes` is on, which minimizes first. Assign To in a program's menu opens its windows on one desktop or on all. That's kept as `[desktops] assigned`, by app id: `{ firefox = 2, foot = "all" }`.

Files dragged onto the dock open in the program you drop them on, if its launcher says it opens that kind of file. Holding Super makes any program take them that opens files at all. Dropped on a folder they move into it, or are copied if it's on another disk: Alt copies them, Super moves them, and both together make a link. `[dock] drop_into_command` does that. Between two icons the dock makes room and keeps them, up to ten at a time. A link from a browser is kept the same way, and a program's launcher becomes that program's icon.

A folder opens when you hold files over it for a moment, so you can drop them inside. The space bar opens it at once, and opens any other icon too: a program shows its windows. `[dock] space_springs = false` turns the space bar off, and `spring_every_icon = true` makes every icon open after a moment, not only folders.

With `[dock] scroll_opens = true`, turning the wheel away from you over an icon shows that program's windows, a folder's contents or the app grid, and turning it back puts them away.

Holding Super while you drag an icon out of the dock takes its file along and leaves the icon where it is. On the desktop you get a shortcut to it.

## Applications' icons and names

Settings, App Icons & Names, gives an application another icon or another name, for example Bandstand the name "iTunes". The desktop then shows them instead of the application's own: in the dock, the menu bar, the app grid, the program switcher, the window overview and the search. The search still finds it by its own name too. What the application shows itself, like its window title or its About box, stays its own.

Both are kept by desktop entry ID, so they belong to a desktop like everything else you change (a desktop based on another one shares them):

```toml
[app_icons]
"bandstand" = "/home/you/Pictures/itunes.png"   # a picture, or an icon theme's name

[app_names]
"bandstand" = "iTunes"
```

An empty value, or Use Original, brings back the application's own.

To put a program on the desktop, right-click it in the dock or the app grid and choose Create Desktop Shortcut. The shortcut is a copy of its desktop entry in the desktop's folder, under the name and with the icon you gave it in Settings, and the entry is offered only while the desktop shows its files.

To take an application out of the app grid, right-click it there and choose Hide from the App Grid, or untick Show in the app grid in Settings, App Icons & Names. That's also where you bring it back. The search and the dock's Programs folder still list it. It's saved as `[app_grid] hidden = ["htop", ...]`, by desktop entry ID.

The app grid can gather programs into a folder per category, the way Launchpad made a folder of each folder in Applications. Tick Show categories as folders in Settings, Dock, or right-click the grid's tile in the dock. Programs no folder takes come first, then the folders by name. A click opens a folder under its row, and Esc or a click outside closes it.

A program goes to the first of its categories a folder lists, a folder of one program leaves it loose, and a full folder goes on in one named like "Utilities (Other)". It's saved as `[app_grid] categories = true`. `folders = [{ title = "Games", categories = ["Game"] }, ...]` replaces the folders, and `more_title = "%1 (Other)"` names the overflow.

## The icon theme

Every theme brings an icon theme (its `[icons]` table, see [other applications](themes/other-applications.md#icons)). Settings, General, picks other ones from those installed, for example Papirus or Breeze: one for programs, and one for the dock, the menu bar and the rest of the desktop's own parts (the app grid, the program switcher, the search). So Dolphin can show Papirus while the dock keeps Sea Lion's icons. The lists mark the one you picked in Plasma (`~/.config/kdeglobals`) or GNOME (dconf), if it's installed, so you can find yours again. Each is saved by the icon theme's folder name:

```toml
[icons]
programs = "Papirus"            # GTK, Qt and KDE programs alike
dock_and_menu_bar = "SeaLion"   # the desktop's own parts
```

Icons you gave single applications in App Icons & Names still win in the dock. Choosing it rewrites the desktop's settings the way switching desktops does: the dock and menu bar start again, and programs that are open keep their icons until you start them again. If a picked icon theme is uninstalled later, the desktop uses one that's there (Adwaita, Breeze, Papirus or hicolor).

KDE programs such as Dolphin read their icon theme from `kdeglobals`. If you ever used Plasma, yours in `~/.config/kdeglobals` names Plasma's icon theme. So the session's own `kdeglobals` locks the choice (`Theme[$i]` in `[Icons]`), and KDE programs show the same icons as other programs. That lock only applies inside this session; Plasma keeps its own choice.


## LibreOffice's file dialog

LibreOffice asks KDE for its file dialog only when it runs as a Plasma program. Otherwise it is a GTK program that builds a file dialog of its own, which the desktop cannot replace. So the session starts it as a Plasma program: Open and Save show the file dialog other programs show, with LibreOffice's own choices below it, such as Save with password. LibreOffice is then drawn by Qt in the theme's look, and its menus still go to the menu bar.

```toml
[libreoffice]
kde_file_dialog = false
```

With `false` it is a GTK program again. Either way it takes effect when LibreOffice next starts after `mavernix-reload` or a login.

The session does this with small launchers for LibreOffice's commands (`libreoffice`, `soffice`, `lowriter` and the others) in its own folder of programs, ahead of the system's on the `PATH`. They set `OOO_FORCE_DESKTOP=plasma6` and `QT_QPA_PLATFORMTHEME=kde` for LibreOffice alone. Without LibreOffice's KDE plugin or KDE's platform theme for Qt (`plasma-integration`) no launcher is written. As a Plasma program LibreOffice would also change to Breeze's icons, so each profile keeps the icons it shows as a GTK program (`elementary`) unless you chose an icon style yourself.


## Steam's window buttons

Steam draws its own close, minimize and zoom buttons at the right of its windows. With `[steam] window_buttons = true`, they take the theme's look and move to the left, in the Mac's order, in the main window, the friends list, chats and Steam's other windows:

```toml
[steam]
window_buttons = true
```

It takes effect from the next login, once Steam starts again. Steam has no setting for its buttons, so the session puts a small stand-in for one of Steam's own stylesheets, the one `steamui/index.html` links from `steamui/css`, that loads Steam's sheet and then the theme's buttons. It keeps the file's size, which is all Steam checks when it starts.

A Steam update writes the file again or gives it a new name, and the session patches it once more, so the buttons are back from Steam's next start. A theme change also shows from Steam's next start. Setting it back to `false` gives Steam its own file again at the next login. Nothing is opened for other programs to reach Steam through. The session logs its work to `login.log` as `[steam-buttons]` lines.

## The desktop's menus

When no window is active, the panel shows the desktop's own name and menus, just like a program would. That's where things like New Folder, Go to Home or Downloads, and Empty Wastebasket live. They're set up under `[desktop_menus]`:

```toml
[desktop_menus]
name = "Desktop"

[[desktop_menus.menus]]           # the first menu opens from the name itself, so it has no title
entries = [
    { label = "About This Computer", command = ["mavernix-about"] },
    { label = "Settings…", command = ["mavernix-settings", "desktop"] },
    { separator = true },
    { label = "Empty Wastebasket…", action = "empty_trash" },
]

[[desktop_menus.menus]]
title = "Go"
entries = [
    { label = "Home", command = ["gio", "open", "~"] },
    { label = "Applications", action = "app_grid" },
]
```

An entry either runs a `command` or one of the shell's `action`s. In a command, a leading `~` means your home folder, and adding a `confirm` table makes it ask first, like the logo menu does. The actions are `app_grid`, `window_overview`, `program_windows`, `focus_dock`, `search`, `notification_list`, `lock`, `force_quit`, `empty_trash` and `view_options`, which shows or hides the desktop's View Options panel. For the dock there are `dock_position_left`, `dock_position_bottom`, `dock_position_right`, `dock_hiding` and `dock_magnification`, which turn the last two on and off.

In `[panel] logo_menu` an entry with its own `entries` list opens a submenu. An entry with `ticked = "dock_position_left"` (or another of the dock actions' names) shows a tick while that holds, and one with `state = "dock_hiding"` shows `label_on` instead of `label` while it holds, as Mavericks' Turn Hiding On and Off do. An entry with `special = "recent_items"` opens the recently used programs and documents.

An entry `{ view = true }` stands for the desktop's own view entries, the ones its right-click menu has: Clean Up, Clean Up By, Sort By and Show View Options. Plain puts them in a View menu.

Without a `[desktop_menus]` table, the panel stays empty while no window is active.

You can rename the desktop in Settings, Desktop ("Name in the menu bar"), for example to "Finder". The first menu stays under the name.

## About This Computer

`mavernix-about` opens a small window that tells you about your computer: its processor, memory, startup disk, graphics and model, plus the system's name and version. You'll find it in plain's Desktop menu, and in Sea Lion's logo menu as "About This PC".

What it shows, and every word in it, is set under `[about]`. How it looks is up to the theme's `[about]` (see `docs/themes/programs.md`).

```toml
[about]
name = "About This Computer"           # the window's title, and its name in the dock
heading = "{os_name}"                  # in large type, when the theme has no picture
# Shown below it, one at a time. Clicking shows the next one. A line that needs
# a fact the computer doesn't tell us is left out.
version_lines = ["Version {os_version}", "Kernel {kernel}", "{host_name}"]
rows = ["processor", "memory", "startup_disk"]
more_rows = ["graphics", "computer"]   # shown by the second button while it has no program
keep_idle_buttons = false              # true keeps a button with nothing to start, greyed out
# update_command = ["…"]               # what the first button starts
# more_command = ["…"]                 # what the second button starts
footer = ["Mavernix"]

[about.words]
processor = "Processor"
memory = "Memory"
startup_disk = "Startup Disk"
graphics = "Graphics"
computer = "Computer"
update = "Update…"
more = "More…"

# To set a fact yourself instead of asking the computer:
# [about.values]
# computer = "My own build"
```

These are the facts you can put in braces: `{os_name}`, `{os_version}`, `{kernel}`, `{host_name}`, `{computer}`, `{processor}`, `{memory}`, `{graphics}`, `{startup_disk}`. They're read from files any user can read (`/proc`, `/sys`, udev's notes, `/etc/os-release`, and the `hwdata` list of graphics cards). Run `mavernix-about --facts` to see what it finds.

## App Store

`mavernix-app-store` installs apps made for Mavernix, such as Bandstand. It finds them on GitHub: every repository of an organisation that carries a certain topic is an app, and its latest release brings what the store shows and installs. Apps are installed for you alone, in `~/.local/share/mavernix/apps/`, so no password is needed. How to publish an app is in [app-store.md](app-store.md). To make its window's title bar run on into its toolbar, list `mavernix-app-store` in `joined_tool_bar_apps`, as Sea Lion does.

Where it looks, and every word it shows, is set under `[app_store]`. How it looks is up to the theme's `[app_store]` (see `docs/themes/programs.md`).

```toml
[app_store]
name = "App Store"                     # the window's title, and its name in the app grid and the dock
organisation = "Mavernix"              # the GitHub organisation whose apps it offers
topic = "mavernix-app"                 # the topic that makes a repository an app
extensions_repository = "mavernix-extensions"   # the repository whose releases offer extensions; empty for none
apps_repository = "mavernix-apps"      # the repository whose releases offer more apps, many in one; empty for none

[app_store.words]
featured = "Featured"                  # the tabs
installed = "Installed"
updates = "Updates"
search = "Search"                      # in the empty search field
results = "Results for “{text}”"
no_results = "No apps match “{text}”."
featured_heading = "Apps for Mavernix"
get = "GET"                            # the button: GET, then INSTALL to confirm, then OPEN
install = "INSTALL"
open = "OPEN"
update = "UPDATE"
update_all = "UPDATE ALL"
remove = "Remove"
waiting = "WAITING"                    # while another app installs first
installing = "INSTALLING"
removing = "REMOVING"
whats_new = "What's New in Version {version}"
information = "Information"            # the column on an app's page, and its rows
category = "Category"
released = "Updated"
version = "Version"
size = "Size"
developer = "Developer"
license = "License"
website = "Website"
loading = "Loading…"
try_again = "Try Again"
nothing_offered = "There are no apps in the App Store yet."
nothing_installed = "Apps you get from the App Store show up here."
no_updates = "No Updates Available"
one_update = "1 Update Available"
updates_available = "{count} Updates Available"
```

## Living next to another desktop

Some settings are stored per user rather than per desktop. Without some care, another desktop's choices would show up here too: Plasma's dark colours, its icons and font in GTK programs, KDE's background modules and their notifications. So the session keeps its own copies, without touching the other desktop's:

- **GTK's settings store** (dconf): the session has its own database, `~/.config/dconf/mavernix`, next to the usual `user` one. The theme's light or dark mode, icon theme and font are written into it every time the desktop starts.
- **A settings folder for the session**, listed in `XDG_CONFIG_DIRS` after your own. It holds the desktop portal's choice of helpers, and a `kded6rc` that switches off Plasma's own modules in KDE's background service while you're here. Your own settings for a module still win.
- **KDE's icon theme**: the session's `kdeglobals` locks the one key that names it, so KDE programs follow the desktop. Your own `~/.config/kdeglobals` keeps its value for Plasma.
- **KDE's widget style**: while `[qt] use_theme` is on, the same file locks `widgetStyle`, so KDE programs that read their style there draw the theme's controls and not the ones Plasma left behind.
- **KDE's wallet**: when the login screen started the wallet, the session hands it your login, so it doesn't ask for your password.

Services that start on demand learn about all of this at login. When the session ends, a small service takes it all back out, so a Plasma session you start next doesn't inherit any of it.

## Background blur for the menu bar and Dock

The Desktop pane's **Menu bar line** slider runs from None to Mavericks' solid
black line under the menu bar (`panel.line_strength`, 0 to 1, 1 at first).

The Desktop pane has a **Translucent menu bar** checkbox, and the Dock & Menu
Bar pane has **Blur menu bar** and **Blur behind the Dock**, all off at first:
the menu bar is then opaque, as on Mavericks. Both blurs are extras
Mavericks didn't have (`blur.menu_bar`, `blur.dock_shelf`). The menu bar's
blur only shows while it is translucent, and the choice is kept for later.
The Dock's blur doesn't depend on the menu bar's translucency.
`blur.panel` and `blur.dock` only say that a surface can blur; on their own
they blur nothing, so older imports that set them stay unblurred.

It uses Wayfire's `blur` plugin with an explicit matcher for `desktop-panel`
and/or `mavernix-dock-shelf`, the Dock's glass without its icons; ordinary
windows are excluded.

```toml
[blur]
panel = true # the menu bar can blur
dock = true # the Dock's shelf can blur
menu_bar = false # Blur menu bar, in the Desktop pane
dock_shelf = false # Blur behind the Dock, in the Dock pane
panel_opacity = 0.65 # opacity of the menu bar's background, not its contents
# The 3D shelf already has translucent colours; keep its original finish.
dock_opacity = 1.0
method = "gaussian" # kawase, gaussian, box or bokeh
iterations = 2 # whole number, 0..10
degrade = 1 # whole number, 1..10
offset = 1.5 # 0..25
saturation = 1.0 # 0..3
alpha_threshold = 0.5 # 0.01..1
```

An opaque background needs reduced opacity for the blur to show through.
Only the shelf/background opacity changes; text, icons, highlights and the
shelf geometry remain sharp. The compositor uses surface alpha to blend the
blurred background, including the shaped shelf's edges. Blur requires Wayfire's
GLES renderer and its matching `blur` plugin. It adds GPU work; switching it off
for both surfaces unloads the plugin. Changing a blur preference briefly restarts
the desktop shell to remap the surfaces with the new matcher.
