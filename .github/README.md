<h1 align="center">mavernix-larsoyd</h1>

<p align="center">
  <b>A personal branch of Mavernix, with the changes listed below.</b><br>
  <a href="https://github.com/larsoyd/mavernix/blob/main/README.md">Project README</a> · <a href="https://github.com/Mavernix/mavernix">Upstream</a> · <a href="https://github.com/larsoyd/mavernix/tree/main">main branch</a>
</p>

This is the `larsoyd` branch of a fork of [Mavernix](https://github.com/Mavernix/mavernix) with my own opinionated tweaks and additions. The `main` branch mirrors upstream exactly. This branch sits on top of the latest upstream release and is rebased onto each new one.

For what Mavernix is, how to install it and how to use it, read the [project README on main](https://github.com/larsoyd/mavernix/blob/main/README.md). This page only covers how this branch differs.

The release changes live in [CHANGELOG.md](../CHANGELOG.md).

## Building this branch

On Arch Linux, the branch has a package that fetches its newest commit and takes the place of `mavernix`:

```sh
git clone https://github.com/larsoyd/mavernix.git
cd mavernix/packaging/arch-larsoyd
makepkg -si
```

It builds and runs on Arch's own packages. The changes below that name a patched build need a package from [mavernix-packages](https://github.com/larsoyd/mavernix-packages), which says what each one adds. Take its `wlroots0.20` and `wayfire` on a display scaled below 1, where Arch's Wayfire can crash, and install them before you build this package. After every Wayfire update, build it again.

To build by hand or run the tests, follow [docs/building.md](../docs/building.md).

## Changes on this branch

### Windows and tiling

- Focus follows mouse, shipped as an extension that loads a compositor plugin, even into a session that is already running.
- When a window is dragged toward the top, a plate of layouts appears with halves, thirds and quarters. Its look comes from the theme, its layouts from the config, and it has an on/off switch in Settings.
- Tiled windows share their edges. Holding the resize binding moves a shared edge, and a new tile takes the room its neighbours leave. A split you dragged stays where you put it when the dock comes or goes and after full screen. Seams and resize margins show the split pointer.
- An extension hides title bars on maximized windows, including plain GTK ones.
- Tiled windows can have margins, as on macOS 15: switched on in Settings > Windows, halves, quarters, layouts and maximized windows keep a gap from each other and from the screen's edges, with their rounded corners and shadow, and a slider sets its width. Games from Steam, umu or Lutris, programs in the Games category (stores and launchers aside) and programs chosen there still fill their part of the screen. The title bar extension keeps the bars of such maximized windows unless told otherwise.
- Windows that draw their own frame get the theme's rounded corners and shadow while they float.
- GTK 3 programs with a header bar, such as Lutris, get the desktop's own title bar with its buttons and title. The header bar stays under it as a tool bar in the theme's tool bar colours, and when nothing is left in it the tool bar goes away. Programs that keep their own frame, GTK 4 ones too, get a header bar in the theme's title bar colours. MAVERNIX_SSD=0, or X-Mavernix-ClientDecorations=keep in the program's desktop entry, keeps the program's own frame.
- Tabs right under a title bar can run on into it, as in Terminal on OS X: a program asks for it with `X-Mavernix-JoinedToolBar=tabs` in its desktop entry. The patched Kwi terminal does.
- A window's shadow fades as the window gains or loses focus, and window pictures keep their shadow.
- Title bars and their buttons fade along with the shadow, also the bars Chrome, GTK and other programs draw themselves. Untick it in Settings > Windows to have them switch at once.
- Tiled and maximized windows without margins have square corners by default while floating and gapped windows stay rounded; tick **Round title bars when tiled** in Settings > Windows to keep them rounded.
- A window that reaches onto another screen is drawn there too, where it can be clicked and is stacked by focus.
- On a display scaled between whole steps, a window drawn for that scale is shown pixel for pixel instead of being stretched by a fraction of a pixel, so its text and lines stay sharp wherever it sits.
- The pointer hides while you type or after it rests.
- Trackpad scroll momentum in the compositor is off unless `[input] scroll_momentum = true` is set.
- F3 and other game keys reach native Wayland games, set by a games list in the config.
- A window's name and icon come from the desktop entry that started it when its class names none.
- Login items marked Hide open minimized. Settings has a Hide column for them.
- Displays has a brightness slider for each supported screen, including external monitors through ddcutil. Monitors without brightness control show an explanation and keep their own controls.

### Dock and app grid

- The dock can sit on the left, bottom or right of the screen, chosen in Settings, from its separator's menu or from Apple menu > Dock. A side dock stays on the main display, or goes to the outermost display on its side if you tick that in Settings. On a side it has Mavericks' flat glass with a soft shadow under each icon (its strength set in Settings), lights at the screen's edge, names beside the glass, and menus and stacks that open beside it. Windows minimise into it sideways, and desktop files and notifications keep clear of it.
- The dock separator's menu and Apple menu > Dock have Mavericks' entries: hiding, magnification, the position and Dock Preferences. Minimizing into the program's icon is set in Settings, Dock.
- Settings, Dock is as short as Mavericks' own pane, with tabs for the icons and the look and a sheet behind each Options button. It can change how windows minimize (Genie, Scale or Suck), stop opening icons from bouncing, turn the lights under open programs off, stand the dock at the start or end of its edge, and set how long a hidden dock waits and how fast it slides.
- The dock's size, contents and position can each be locked, and you choose how long to hold an icon for its menu.
- Programs can be hidden as on a Mac: all their windows go at once without tiles and come back together. Alt and a click hides the program you leave, Super and Alt together hide all others, and Super shows the program in Finder. Settings, Dock can keep one program at a time on the screen and dim the icons of hidden ones.
- With several desktops, a program's menu in the dock has Assign To, which opens its windows on this desktop or on all of them. A click on the program in front goes to its next desktop, or minimizes it first if you set that.
- A program's menu in the dock has Open Recent, Open at Login, Show in Finder and Hide. Holding Alt turns Hide into Hide Others and Quit into Force Quit in the open menu. Folders can pick fan or grid by their size and be shown in Finder, and the separator's menu picks the minimize effect.
- Digging at the bottom edge of any screen brings the dock to that screen, sliding down on the old one while it rises on the new as on OS X 10.9. Windows stay put until it stands, then make room in one smooth move. This also works over full screen windows.
- An unkept program's tile grows in, bounces once, and shrinks away when the program quits. A closed minimised window's tile shrinks away too.
- The icon of a program that wants attention jumps as high as itself with two rebounds, as on OS X 10.9. It does so for a minute, then a little each minute until you turn to it, and it comes up from a hidden dock too. Settings, Dock turns it off.
- A program in the dock that runs without a window, such as Discord or Steam in the menu bar, keeps its light. Its menu can quit it, the way its own menu bar item would. Quit in the dock now ends such a program when it has windows too, instead of only closing them.
- When a program has stopped answering for two seconds its dock menu says “Application Not Responding” and offers Force Quit.
- Programs that say how far they have come with something, such as a download, show it in a bar under their dock icon.
- Dock icons carry Mavericks' red badge with the number of unread messages, for programs that send one, such as Discord and Thunderbird. Steam's icon counts the chats with unread messages. Browsers, mail and chat programs that send none, Chrome among them, show the count in a page's title or their notifications since you last turned to them. The badge stays on an icon you drag and also shows in the app grid, where a folder adds up its programs.
- A program that ends before it shows a window stops bouncing at once, instead of bouncing until the theme's time limit.
- Dock icons are scaled down with Lanczos, and a program's own icon is fitted to the theme's proportions.
- Steam games, Lutris games and Minecraft show their own names and icons.
- A program started from a desktop shortcut, such as a Windows program under Wine, shows the shortcut's name and icon in the dock, the app switcher and the menu bar, even when no installed app matches it.
- A Windows program opened straight from its .exe under Wine shows that file's own icon in the dock, the same one the Finder shows for it.
- Files dropped on a program in the dock open in it, and files dropped on a folder there move into it. Alt copies them, Super moves them from another disk too, and both keys together make a link, as Option and Command do on the Mac. Icons darken when they'd take what you hold.
- Show All Windows in a program's dock menu darkens the desktop and lays out that program's windows, from every desktop, with its minimized windows and recent documents in a row below. Ctrl+Down, four fingers down, and Up or 1 in the program switcher do the same. The arrow keys, a few typed letters, Space for a full size look and Tab for the next program work as on OS X 10.9.
- Ctrl+F3 puts the keyboard into the dock, as on OS X 10.9: arrows and letters pick an icon, Enter opens it, the arrow away from the edge opens its menu, Alt with an arrow moves it, and Super+Q and Super+H quit and hide.
- Dragging the dock's divider with Alt resizes it in steps of 16, and with Shift carries the dock to another edge. Holding Ctrl and Shift over the dock turns magnification the other way.
- Holding Shift can slow the desktop's motions down: minimizing, folders, the app grid, the window overview and a program's windows. Settings, Dock turns it on.
- Scrolling on a dock icon can show its windows or its folder. Settings, Dock turns it on.
- Folders in the dock spring open when you hold files over them, or at once with the space bar. Over a program the space bar shows its windows, and resting on one brings it up to drop the files in. Settings, Dock can let every icon open by itself.
- In a folder opened from the dock the space bar shows an item large beside it: a picture, the start of a text, the first page of a PDF or its icon with size and date. Items can be dragged out, Super and a click shows one in the file manager, and Alt opens one and keeps the folder open.
- The fan takes the arrow keys and letters as the grid does, and Super with plus or minus sizes the items in a grid. A folder inside a grid opens in the same box, with a button to go back. Settings, Dock can let the pointer mark items too.
- Links from a browser can be kept in the dock, and a program's launcher dropped there becomes its icon. Holding Super while dragging an icon out takes its file along instead of removing it.
- Files dropped on the dock's trash play the trash sound once they are in the trash, as the Mac dock does.
- The app grid sizes its icons and spacing to the screen, as Launchpad does.
- The app grid opens on the screen you ask for it on: the dock's when you click its tile, the pointer's when you use its key or a pinch. A program can be dragged from it to a dock on another screen.
- The app grid can gather programs into a folder per category, opening as Launchpad's folders do. Turn it on in Settings, App Icons & Names, or from the grid's tile in the dock.
- The app grid, the dock and Dolphin can make a desktop shortcut for any program or file.
- A calendar page icon shows today's month and day, written as Mavericks' Calendar writes them on its dock tile, and turns over at midnight, in the dock, the app grid and everywhere else the icon shows.
- Clicking the menu bar clock opens a small calendar with the month, the picked day's events from Almanac, and a way to open Almanac on that day. Settings can make the click open Almanac or the date line instead.
- System Settings has a Calendar pane with Calendar's own options (days per week, first weekday, working hours, hours shown, holidays, events in the year view, default calendar) and what the clock opens and whether Almanac's icon shows today's date.

### Desktop

- Desktop icons fade away while a window is open on their display and fade back in once the last one is closed or minimized. Files dragged over the desktop bring them back to be dropped on. A tick box in the Desktop pane turns this off.
- Desktop icons glide to their places after a drop onto the grid, Clean Up or a new sort order, as Finder's do.
- Holding Super alone while dropping desktop icons turns Snap to Grid the other way for that drop, as Command does in Finder.
- Moving desktop files to the trash plays the theme's trash sound once they are there.
- A folder or file opened from the desktop grows its window out of the icon and shrinks back into it when closed. A program opened from its icon leaves a fading ghost of the icon.
- On the desktop the arrow keys move the pick (Shift adds to it), typing a name picks it, Ctrl+A picks everything, Ctrl+O opens, Ctrl+D duplicates and Ctrl+Backspace moves to the trash. Space hands the pick to a previewer when one is set.
- Long desktop names go on to a second line at a word, with that line cut in the middle, each line on its own plate as in Finder. A folder's name lights up while files are dragged over it, and the rename field wraps instead of running off the screen.
- Dragging picked desktop icons carries all of them with their names, with a red badge counting them, and the picture sits under the pointer where it was taken. A drop nothing takes slides back to the icons, as in Finder.
- Holding a drag over a desktop folder makes it blink and spring open, so files can be dropped inside, as Finder's spring-loaded folders do.
- Desktop icons that are links wear Finder's alias arrow, taken from the installer by the Sea Lion import.
- A second slow click on the name of the one picked desktop icon starts renaming it, as in Finder. Renaming a program launcher changes the name it shows and keeps it working where it was.
- The desktop's menu opens the desktop folder in the file manager and has Get Info, the file manager's Properties window for the desktop. Desktop icons have Get Info too, and a program launcher has Show Original, which shows the program it starts in its folder, including Steam and Lutris games and Windows programs.
- Opening something from the desktop that a program already has open brings that window back, out of the dock when it was minimized, as in Finder.
- The desktop has Finder's View Options panel (from its right-click menu, the View menu or Super+J): icon size, grid spacing, text size, names below or beside the icons, item info (a folder's count, a picture's size, a sound's length), icon previews of pictures, films and documents, and Sort By. Names beside the icons line up with the icon's top (the default), middle or bottom. Icons are laid out in Finder's own cells, and icons placed by hand move with a new size as in Finder.
- The desktop's menu and View menu have Clean Up By and Sort By with Finder's orders: name, kind, dates, size and tags. Sorting keeps the icons sorted, and a sorted icon that is dragged slides back.
- A folder on the desktop or in a dock folder that is, or links to, the home folder or one of its usual folders (Downloads, Music and the rest) shows that folder's own icon. A folder given its own icon in Dolphin shows that one.
- Dolphin's right-click Set as Desktop Wallpaper action changes the desktop picture live and saves it in your settings.

### Menu bar

- Global menus for GTK, GMenu and X11 programs, as well as Firefox, Thunderbird, GIMP, REAPER (on X11 and native Wayland) and Windows programs under Wine and Proton.
- With a Wine that loads AppInit_DLLs, a Windows program's window opens with its menu already in the menu bar and no menu bar of its own, from its very first frame.
- A menu bar on every display. Each display can show its own window's menus while the others fade. By default the bar of the display with the pointer is the bright one, and the bars fade in and out smoothly. Their menus stay as they were.
- A clipboard history with pins, search and private storage. It opens with Super+V or as a dock stack, and has its own settings pane.
- An emoji menu on Super+. that types the chosen emoji into the focused window.
- The volume menu has a slider for each program playing sound.
- The Apple menu shows only shortcuts that are bound: Lock Screen with Ctrl+Super+L, Log Out with none.
- The clock can sit on the left or in the middle and show the date in several styles that follow the region.
- Turning off Translucent menu bar gives an opaque menu bar, Sea Lion's strip laid on black.
- A Menu bar line slider in the Desktop pane softens the black line under the menu bar, from none to Mavericks' solid line.
- The menu bar's logo is the Mavernix cube, drawn in the same glossy black as the Sea Lion menu bar and lit white when its menu opens. Older Sea Lion themes get it with a new import.

### Look and theme

- Qt and KDE programs use the theme's fonts, icons, tooltips, scroll bars, tool bar buttons and file dialogs. Their Open and Save dialogs are drawn with the same controls as Dolphin, dialogs stand on the window's own colour, and push buttons carry words alone. KDE programs built on Qt Quick take the theme's colours and controls too, even when Plasma left another style behind. Their menus, menu bars and tooltips follow with the patched qqc2-desktop-style build.
- Menus and tool bars in KDE programs show glyphs in the style of Mavericks' tool bar icons instead of Breeze's: Mavericks' own trash, info, share, tag, archive, selection, zoom and rotate glyphs, Finder's Applications glyph for Open With, and drawn ones in the same style for cut, duplicate, open, save, new window, quit, help and swap.
- Firefox, Thunderbird, GIMP and Steam draw the theme's window buttons. For Steam this is opt in.
- The Craft apps take the desktop theme's colours. In Sea Lion, FilmCraft and EffectCraft look like iMovie, WordCraft and DesignCraft like Pages, GridCraft like Numbers, and PhotoCraft and VectorCraft like Preview. EffectCraft, GridCraft, VectorCraft and WordCraft only do so in patched builds of my own, which are not in mavernix-packages.
- GTK alerts and tabs are drawn as in Mavericks.
- Controls in GTK and Qt programs follow Mavericks in every state. The default button pulses, progress bars move, and selections, buttons and boxes turn grey in a window behind. Fields being typed in get the blue focus ring, round on round search fields, and a field joined to a button stands a little apart from it so the ring shows whole. Filter buttons get a funnel drawn in the style of Mavericks' tool bar icons. Steppers, combo boxes, scroll bars, column titles, tree triangles, segmented buttons, tick marks, group boxes and the busy spinner use Mavericks' pictures. On Qt this needs the patched Kvantum build.
- Qt, GTK 3, GTK 4 and libadwaita push buttons, dialog buttons, pop-up buttons and switches follow Mavericks: 22 px buttons and pop-ups with regular weight text, no text drop shadows, focus dashes or extra width on default buttons, and bevelled round Aqua switches. GTK 3, GTK 4 and libadwaita header bars draw 23 px tool bar buttons inside a 36 px bar, joining linked button groups with a divider. Libadwaita keeps its own card and preferences layout under the desktop theme; this needs the patched libadwaita build.
- Tool bar buttons in Qt, GTK 3 and Mavernix's own programs share one sizing rule (23 px tall with 16 px icons, 8 px side padding, 28 px minimum width), keep icons centred with smooth hover transitions, show Mavericks' blue outer focus ring on keyboard-focused buttons, checkboxes, radio buttons, switches and pop-ups, and have Mavericks' raised labels, crisp dropdown triangles, dividers between grouped buttons (including adjacent GTK 3 buttons like back and forward) and window-focus fading. GTK 3 menu tool buttons join their icon and dropdown arrow with no inner divider. Qt needs the patched Kvantum build. Settings has a joined back and forward pair and a round search field with a focus ring.
- Labels in Qt programs (buttons, pop-ups, tabs, check boxes, menus, tool bars, plain one-line labels, group titles and tooltips) are drawn with Mavericks' text smoothing: slightly heavier stems, colour filtered edges, and the light line under raised ones at full strength. A switched-off label is a solid mid grey, and the selected tab's white name keeps thin stems over a soft shadow. Qt 5 programs get it too. This needs the patched Kvantum build.
- GTK 3 tool bar and header bar button labels, and GTK 4 header bar button labels, are drawn the same way, top to bottom in the theme's two colours over their light line. On a display scaled between whole steps the letters are grey, as coloured edges would smear there. A label with markup colours, several lines or a turned one stays GTK's own, and `MAVERNIX_SMOOTH_LABELS=0` leaves all of them to GTK.
- Sea Lion title bars have subpixel letters, and the menu bar's last row is softened. On a display scaled between whole steps a title bar is drawn in the screen's own pixels, so its letters stay sharp and keep their coloured edges.
- See-through colours in Qt programs come out as the theme sets them, in Kvantum's own colour order.
- Extra icons: LibreOffice, Kdenlive (a film reel), Bandstand (shown with the iTunes icon), text and markdown files, torrents, Nintendo 64 ROMs (shown as cartridges with the game's logo), and some games.
- In Dolphin, Word, OpenDocument and RTF files show their first page as a thumbnail, even when the file has no saved preview.
- The password prompt shows Mavericks' padlock, taken from the installer by the Sea Lion import.
- The About window shows Mavernix's own picture in place of the Mac OS X one.
- The pointer size you pick is kept across theme imports.
- Theme import accepts a restored installer volume.

### Programs

- REAPER opens and saves through the desktop's file dialog, with its own options kept underneath.
- LibreOffice starts as a KDE program, so it uses KDE's file dialog. There is a config switch for this.
- Links and files from xdg-open open as their own service, so the program that asked never waits on the one it opened. This needs the patched xdg-utils build.
- Dolphin and other KDE programs open the desktop's own terminal.
- Open With in KDE programs lists every installed program, as one list like Finder's Applications folder, with games and utilities in their own folders.
- A screenshot program can take the pointer out of its grab for a few seconds.
- `mavernix-progress -- COMMAND` runs a script in a window like the Installer's: a progress bar, a status line and the script's output under Details, with Stop and Close. The script fills the bar with `@fraction 0.4` lines and sets the status with `@status TEXT` lines.
- X11 programs and games treat the display with the menu bar as the primary one from the moment the desktop starts, so Steam's notifications and new game windows land there even when Steam opens at login.
- Pictures and files dragged onto a Steam chat open its upload prompt, as they do on Windows. Opt in under Settings > Windows, from Steam's next start. Steam's launchers load a small library that passes the drop to the chat, and games and other programs Steam starts never load it.

### Session and reliability

- The desktop fades in after login. The mavernix-greeter login screen takes the desktop's look, layout and keyboard.
- `mavernix-reload` brings a running desktop up to date with an installed update without logging out.
- The shell restarts after a crash and keeps its bus names. Panel and dock come back with their monitor.
- The shell's animations step once per drawn frame, so a faster screen is no longer held back by a 60 Hz one.
- Fixes for compositor stops: unplugging or turning off a display, and tiny frameless windows.
- Login programs wait for the tray so Electron apps keep their icon.
- On NVIDIA the compositor and Xwayland no longer grow by gigabytes over days: they skip GPU job timings the driver collects and never reads back. Browsers, terminals and other programs drawing through EGL grow the same way, more slowly. `stop_job_timing` under `[nvidia]` picks who skips them: `"compositor"` (the default), `"global"` for every program, or `"off"` for the driver's own behaviour.
- System Settings opens at once: each pane loads when it is first shown.
- The search in System Settings lists every setting that fits as you type. Choosing one opens its pane, tab or sheet and lights the setting for a moment. Notifications have a pane of their own.
- Settings > Default Apps chooses the terminal too: the one Super+Return opens, and KDE programs' Open Terminal. Each program is listed once, also when it installs a second, hidden entry as Chrome and Thunderbird do, and with the icon you picked for it.
- The icon caches of your own icons and of the Sea Lion icons are kept up to date, so programs find icons quickly. Icons a program installs under a name with spaces or accents are renamed, and the program's shortcuts follow the new name.
- When a Wine prefix is deleted, its programs, menu folders, file handlers and file types leave the app grid and Open With, at login or within seconds while the desktop runs. Programs in a prefix that still exists, or on a drive that is not plugged in, are left alone. What was taken is kept under `~/.local/state/mavernix/removed-wine-entries`.

## Keeping this page current

Every change on this branch that a user would notice adds or updates a line above in the same commit, under the section it belongs to. A fix that makes a listed feature work as described changes nothing here. When upstream takes over a change in a release, its line goes.
