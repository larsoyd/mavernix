// The desktop shell: everything on the desktop that is not a window. Run by
// Quickshell; DESKTOP_SHELL_SETTINGS names the JSON settings file written
// by src/session/make_shell_config.py.

// qt would step animations at the first screen's refresh rate, this steps them per drawn frame
//@ pragma Env QSG_USE_SIMPLE_ANIMATION_DRIVER=1

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import Quickshell.Wayland
import Shell.Native
import "DesktopShortcut.js" as DesktopShortcut
import "DockScreen.js" as DockScreen
import "ScreenPlace.js" as ScreenPlace

ShellRoot {
    id: shell

    FileView {
        id: settingsFile
        path: Quickshell.env("DESKTOP_SHELL_SETTINGS")
        // Every component needs the settings from its first moment.
        blockLoading: true
    }

    readonly property var settings: JSON.parse(settingsFile.text())

    // a window started from a desktop launcher takes its name and icon
    Binding {
        target: WindowPrograms
        property: "shortcutFolder"
        value: DesktopShortcut.folder(Quickshell, shell.settings)
    }

    // declared first so its windows map ahead of the menu bar and the dock
    EntryCurtain {
        id: entryCurtain
        settings: shell.settings
        choices: userChoices
        desktopReady: backgrounds.instances.length > 0
            && backgrounds.instances.every(background => background.drawn)
            && panels.instances.every(panel => panel.backingWindowVisible)
            && dock.backingWindowVisible
        onRevealed: sounds.play("desktop-login")
    }

    // panel, dock and overlays go on [display] main_screen, else the leftmost screen
    // the screen list reorders when a monitor returns, the layout stays
    readonly property var mainScreen: {
        // The settings' Display pane may change it while the shell runs.
        const wanted = userChoices.value("display", "main_screen")
        const screens = Quickshell.screens
        const leftmost = Array.from(screens).sort((a, b) => a.x - b.x || a.y - b.y)[0]
        return screens.find(screen => screen.name === wanted) ?? leftmost ?? null
    }

    // the dock's screen is its own: the outermost one past the main screen below it,
    // or on its side when side_screen says so, until a dig brings a bottom dock elsewhere

    readonly property var screenBoxes: Array.from(Quickshell.screens).map(screen =>
        ({ name: screen.name, x: screen.x, y: screen.y, width: screen.width, height: screen.height }))
    readonly property string dockSideScreen: userChoices.value("dock", "side_screen") ?? "main"
    readonly property string dockHome: DockScreen.home(screenBoxes, mainScreen?.name ?? "", dock.side, dockSideScreen)
    readonly property string screenLayout: JSON.stringify(screenBoxes) + dockHome + dock.side
    // the screen dug at last, forgotten when the screens change
    property string dugScreen: ""
    onScreenLayoutChanged: dugScreen = ""
    readonly property var dockScreen: Quickshell.screens.find(screen => screen.name === dugScreen)
        ?? Quickshell.screens.find(screen => screen.name === dockHome) ?? mainScreen

    Variants {
        model: Quickshell.screens
        DockRoom {
            required property var modelData
            screen: modelData
            room: dock.roomOn(modelData)
        }
    }

    DockDig {
        id: dockDig
        output: dock.screen?.name ?? ""
        edge: dock.side
        onDug: (output, kind) => {
            const moves = (userChoices.value("dock", "follows_dig") ?? true) && !dock.sideways
            if (kind === "move" && moves && (dock.busy || appGrid.open)) {
                console.info("[dock] dig refused: " + (appGrid.open ? "app grid open" : "dock busy") + " output=" + output)
            } else if (kind === "move" && moves) {
                shell.dugScreen = output
            } else if (kind === "reveal" && output === dock.screen?.name) {
                dock.reveal()
            }
        }
    }

    // the plate of layouts under a dragged window, one per screen, each told by the compositor
    property var zonePlates: ({})
    ZonePicker {
        onTold: plate => {
            const plates = Object.assign({}, shell.zonePlates)
            plates[plate.output] = plate
            shell.zonePlates = plates
        }
    }
    Variants {
        model: Quickshell.screens
        ZonePlate {
            required property var modelData
            screen: modelData
            settings: shell.settings
            told: shell.zonePlates[modelData.name] ?? null
        }
    }

    // X11 programs, games above all, take the main screen for their own.
    MainScreen {
        name: shell.mainScreen ? shell.mainScreen.name : ""
    }

    Variants {
        id: backgrounds
        model: Quickshell.screens
        DesktopBackground {
            required property var modelData
            screen: modelData
            settings: shell.settings
            fill: shell.desktopFill
            backdropScale: entryCurtain.backdropScale
            iconsOpacity: entryCurtain.iconsOpacity
            onPictureFailed: shell.unreadablePicture = shell.chosenPicture
            showsFiles: modelData === shell.mainScreen
            dockOnRight: shell.dockOnRightOf(modelData)
            soundPlayer: sounds
            // (Not named `userChoices` there, which would shadow this id.)
            choices: userChoices
        }
    }

    // the main screen's desktop icons, which own the view options
    readonly property var desktopIcons: {
        for (let index = 0; index < backgrounds.instances.length; index++) {
            if (backgrounds.instances[index].icons) {
                return backgrounds.instances[index].icons
            }
        }
        return null
    }

    // [desktop] picture: a full path, or a path inside the theme; empty for the
    // theme's background.
    readonly property string chosenPicture: userChoices.value("desktop", "picture") ?? ""
    // The desktop's name in the panel while no window is active; Settings,
    // Desktop changes it while the session runs.
    readonly property string desktopName: userChoices.value("desktop_menus", "name") ?? ""
    // A chosen picture that failed to load; the theme's background is shown.
    property string unreadablePicture: ""
    readonly property var desktopFill: {
        if (chosenPicture === "" || chosenPicture === unreadablePicture) {
            return settings.theme.desktop.background
        }
        return { image: chosenPicture, fit: "cover" }
    }

    // Global menus. The registrar's name must be owned before applications
    // start, or they keep their menu bars in their windows.
    MenuRegistrar {}

    // handles Dolphin's "Set as Wallpaper" D-Bus call
    WallpaperBridge {
        onWallpaperRequested: path => {
            shell.unreadablePicture = ""
            userChoices.set("desktop", "picture", path)
        }
    }

    ActiveWindow {
        id: activeWindow
    }

    ApplicationMenu {
        id: applicationMenu
        address: activeWindow.menuAddress
    }

    ConfirmDialog {
        screen: shell.mainScreen
        id: confirmDialog
        settings: shell.settings
        onRequestChanged: {
            if (request !== null) {
                sounds.play("dialog-question")
            }
        }
    }

    ForceQuitDialog {
        screen: shell.mainScreen
        id: forceQuitDialog
        settings: shell.settings
        choices: userChoices
    }

    Banners {
        id: banners
        screen: shell.mainScreen
        settings: shell.settings
        choices: userChoices
        sounds: sounds
        onMinimizedWindowWanted: window => dock.bringBack(window)
        dockOnRight: shell.dockOnRightOf(shell.mainScreen)
    }

    readonly property bool searchOpen: searchBox.open

    // Shift held as one of the desktop's views comes or goes makes it take five seconds
    DragWatch {
        id: shiftWatch
        following: userChoices.value("dock", "slow_motion") ?? false
    }
    readonly property bool slowly: shiftWatch.held.shift ?? false

    WindowOverview {
        id: windowOverview
        slowly: shell.slowly
        onShowingChanged: {
            if (showing) {
                programWindows.close()
            }
        }
        screen: shell.mainScreen
        settings: shell.settings
        desktopFill: shell.desktopFill
        userChoices: userChoices
    }

    ProgramWindows {
        id: programWindows
        settings: shell.settings
        userChoices: userChoices
        desktopFill: shell.desktopFill
        home: dock.screen
        dockRoom: {
            const room = dock.hidesItself ? 0 : dock.restingHeight
            return { left: dock.side === "left" ? room : 0, right: dock.side === "right" ? room : 0, bottom: dock.side === "bottom" ? room : 0 }
        }
        menuShows: dock.menuShows
        slowly: shell.slowly
        programsInOrder: () => dock.programsWithWindows()
        onDocumentChosen: (program, path) => dock.openDocument(program, path)
    }

    ProgramSwitcher {
        id: programSwitcher
        screen: shell.mainScreen
        settings: shell.settings
        choices: userChoices
        onMinimizedChosen: window => dock.bringBack(window)
        showingWindows: programWindows.open
        onAllWindowsWanted: window => programWindows.show(dock.programFor(dock.programOfWindow(window)))
    }

    Search {
        id: searchBox
        screen: shell.mainScreen
        settings: shell.settings
        choices: userChoices
    }

    NotificationList {
        id: notificationList
        screen: shell.mainScreen
        settings: shell.settings
        banners: banners
        dockOnRight: shell.dockOnRightOf(shell.mainScreen)
    }

    // what a dock on a screen's right keeps of it, for what stands along that edge
    function dockOnRightOf(screen) {
        return dock.side === "right" && dock.screen === screen && !dock.hidesItself ? dock.restingHeight : 0
    }

    UserChoices {
        id: userChoices
        settings: shell.settings
    }

    // the one switch every icon lookup reads for dates on calendar pages
    IconSource {
        datePagesShown: userChoices.value("calendar", "icon_date") ?? true
    }

    Extensions {
        id: extensions
        settings: shell.settings
        userChoices: userChoices
        shell: shell
        screen: shell.mainScreen
    }

    Sounds {
        id: sounds
        settings: shell.settings
        choices: userChoices
    }

    OutputVolume {
        id: outputVolume
        sounds: sounds
        playsFeedback: userChoices.value("sounds", "volume_feedback") ?? true
        onChangedHere: volumeDisplay.show()
    }

    Backlight {
        id: backlight
        onChanged: level => volumeDisplay.showBrightness(level)
    }

    ProgramVolumes {
        id: programVolumes
        choices: userChoices
    }

    VolumeDisplay {
        id: volumeDisplay
        screen: shell.mainScreen
        settings: shell.settings
        outputVolume: outputVolume
    }

    // a panel about to open a menu, so the others close theirs
    signal menuOpening(var opener)

    // one history for the clipboard item on every screen and the dock
    readonly property var clipboardDefaults: (settings.config.status ?? ({})).clipboard ?? ({})
    function clipboardChoice(key, fallback) {
        return userChoices.value("clipboard", key) ?? clipboardDefaults[key] ?? fallback
    }
    readonly property alias clipboardHistory: clipboardHistory
    ClipboardHistory {
        id: clipboardHistory
        keepItems: Math.max(1, shell.clipboardChoice("keep_items", 100))
        remember: shell.clipboardChoice("remember", true)
        keepImages: shell.clipboardChoice("keep_images", true)
        imageLimitMb: Math.max(1, shell.clipboardChoice("image_limit_mb", 20))
    }
    readonly property bool clipboardInMenuBar: {
        const right = (settings.config.panel ?? ({})).right ?? []
        const hidden = userChoices.value("panel", "hidden") ?? (settings.config.panel ?? ({})).hidden ?? []
        return right.includes("clipboard") && !hidden.includes("clipboard")
    }
    // the main screen's clipboard item opens its menu, else the dock's stack
    signal clipboardWanted()
    function showClipboard() {
        if (clipboardInMenuBar || !dock.showClipboardStack()) {
            clipboardWanted()
        }
    }

    EmojiPicker {
        id: emojiPicker
        settings: shell.settings
        mainScreen: shell.mainScreen
        onOpening: shell.menuOpening(emojiPicker)
    }

    // [panel] every_screen: every panel shows the same menus
    readonly property var panelScreens: (userChoices.value("panel", "every_screen") ?? false)
        ? Quickshell.screens : [mainScreen].filter(screen => screen !== null)

    // in a delegate a panel's own properties of these names hide the ids
    readonly property var panelParts: ({ shell, applicationMenu, confirmDialog, outputVolume, programVolumes, extensions })

    Variants {
        id: panels
        model: shell.panelScreens
        Panel {
            required property var modelData
            screen: modelData
            settings: panelParts.shell.settings
            sharedMenu: panelParts.applicationMenu
            sharedWindow: activeWindow
            ownMenus: userChoices.value("panel", "menus_per_screen") ?? false
            confirmDialog: panelParts.confirmDialog
            outputVolume: panelParts.outputVolume
            programVolumes: panelParts.programVolumes
            shell: panelParts.shell
            extensions: panelParts.extensions
            choices: userChoices
            entryProgress: entryCurtain.panelProgress
            // out of sight while a full-screen overlay covers the screen
            concealed: (appGrid.open && modelData === appGrid.screen) || programWindows.showing
                || (windowOverview.showing && modelData === panelParts.shell.mainScreen)
        }
    }

    // the app grid comes up on the screen it is asked for on, the main one if that is gone
    property string gridScreen: ""
    AppGrid {
        screen: Quickshell.screens.find(screen => screen.name === shell.gridScreen) ?? shell.mainScreen
        id: appGrid
        slowly: shell.slowly
        settings: shell.settings
        choices: userChoices
        desktopFill: shell.desktopFill
        onDragMoved: (entry, iconSource, screenX, screenY) =>
            dock.dragFromOutside(entry.id, iconSource, appGrid.screen, screenX, screenY)
        onDragEnded: dock.endDrag()
        onDragGivenUp: dock.giveUpDrag()
        dock: dock
    }
    function showAppGrid(screen) {
        gridScreen = screen?.name ?? ""
        appGrid.show()
    }
    PointerPlace {
        id: gridPlace
        onFound: (x, y) => shell.showAppGrid(ScreenPlace.under(Quickshell.screens, x, y))
        onUnknown: shell.showAppGrid(null)
    }

    LockScreen {
        id: lockScreen
        settings: shell.settings
        choices: userChoices
        desktopFill: shell.desktopFill
    }

    Idle {
        choices: userChoices
        lockScreen: lockScreen
    }

    ThemeSchedule {
        settings: shell.settings
        choices: userChoices
        banners: banners
    }

    Authentication {
        settings: shell.settings
        dialog: confirmDialog
    }

    BluetoothPairing {
        settings: shell.settings
        dialog: confirmDialog
    }

    // For menus that offer to empty it.
    readonly property bool trashIsEmpty: dock.trashIsEmpty

    // [sounds] volume_step, a share of the full loudness.
    readonly property real volumeStep: (settings.config.sounds ?? ({})).volume_step ?? 0.05

    // The pointer is on its way to asking for `action`: what takes a moment
    // to build is built now.
    function prepare(action, screen) {
        if (action === "app_grid") {
            if (!appGrid.showing) {
                gridScreen = screen.name
            }
            appGrid.warmUp()
        }
    }

    // screen is where it was asked for, the pointer's when left out
    function run(action, screen) {
        if (action === "app_grid") {
            if (appGrid.open) {
                appGrid.close()
            } else if (screen) {
                showAppGrid(screen)
            } else {
                gridPlace.ask()
            }
        } else if (action === "volume_up") {
            outputVolume.changeBy(volumeStep)
        } else if (action === "volume_down") {
            outputVolume.changeBy(-volumeStep)
        } else if (action === "volume_mute") {
            outputVolume.toggleMute()
        } else if (action === "brightness_up") {
            backlight.changeBy(1 / 16)
        } else if (action === "brightness_down") {
            backlight.changeBy(-1 / 16)
        } else if (action === "media_play_pause" || action === "media_next" || action === "media_previous") {
            controlMedia(action)
        } else if (action === "lock") {
            lockScreen.lock()
        } else if (action === "log_out") {
            entryCurtain.beginExit(() => Quickshell.execDetached(["sh", "-c", "kill \"$DESKTOP_SESSION_PID\""]))
        } else if (action === "power_reboot") {
            entryCurtain.beginExit(() => Quickshell.execDetached(["systemctl", "reboot"]))
        } else if (action === "power_shutdown") {
            entryCurtain.beginExit(() => Quickshell.execDetached(["systemctl", "poweroff"]))
        } else if (action === "notification_list") {
            notificationList.toggle()
        } else if (action === "search") {
            searchBox.toggle()
        } else if (action === "window_overview") {
            windowOverview.toggle()
        } else if (action === "program_windows") {
            const front = ToplevelManager.activeToplevel
            windowOverview.open = false
            programWindows.show(programWindows.open || front === null ? null : dock.programFor(dock.programOfWindow(front)))
        } else if (action === "focus_dock") {
            dock.toggleKeyboard()
        } else if (action === "switch_program") {
            programSwitcher.step(1)
        } else if (action === "switch_program_back") {
            programSwitcher.step(-1)
        } else if (action === "empty_trash") {
            dock.emptyTrash()
        } else if (action === "quit_app") {
            quitActiveApp()
        } else if (action === "force_quit") {
            forceQuitDialog.showDialog()
        } else if (action === "clipboard_history") {
            shell.showClipboard()
        } else if (action === "emoji") {
            emojiPicker.toggle()
        } else if (action === "view_options") {
            desktopIcons?.toggleViewOptions()
        } else if (locked(action)) {
            console.info("[shell] refused: locked action=" + action)
        } else if (action.startsWith("dock_position_")) {
            userChoices.set("dock", "position", action.substring("dock_position_".length))
        } else if (action === "dock_hiding") {
            userChoices.set("dock", "autohide", !dock.hidesItself)
        } else if (action === "dock_magnification") {
            userChoices.set("dock", "magnification", !dock.magnificationWanted)
        } else {
            console.warn("shell: the config asks for an action the shell does not have:", action,
                         "- known: app_grid, volume_up, volume_down, volume_mute, brightness_up, brightness_down,",
                         "media_play_pause, media_next, media_previous, lock, notification_list, search,",
                         "window_overview, program_windows, focus_dock, switch_program, switch_program_back, empty_trash, quit_app, force_quit,",
                         "clipboard_history, emoji, view_options, dock_position_left, dock_position_bottom,",
                         "dock_position_right, dock_hiding, dock_magnification")
        }
    }

    function controlMedia(action) {
        const players = Mpris.players.values
        const player = players.find(p => p.isPlaying)
            ?? players.find(p => p.canControl)
            ?? players[0]
            ?? null
        if (player === null) {
            return
        }
        if (action === "media_play_pause" && player.canTogglePlaying) {
            player.togglePlaying()
        } else if (action === "media_next" && player.canGoNext) {
            player.next()
        } else if (action === "media_previous" && player.canGoPrevious) {
            player.previous()
        }
    }

    // what the user locked in Settings, which a menu greys
    function locked(action) {
        return action.startsWith("dock_position_") && dock.positionLocked
    }

    // a state a menu entry shows ticked or worded by
    function holds(state) {
        if (state.startsWith("dock_position_")) {
            return dock.side === state.substring("dock_position_".length)
        }
        return state === "dock_hiding" ? dock.hidesItself : state === "dock_magnification" ? dock.magnificationWanted : false
    }

    // Asks every window of the active window's program to close; the
    // program may still ask about unsaved work.
    function quitActiveApp() {
        const active = ToplevelManager.activeToplevel
        if (!active) {
            return
        }
        for (const window of ToplevelManager.toplevels.values) {
            if (window !== active && window.appId !== "" && window.appId === active.appId) {
                window.close()
            }
        }
        active.close()
    }

    // The compositor's key bindings run `qs ipc call shell run ACTION`.
    IpcHandler {
        target: "shell"
        function run(action: string): void {
            shell.run(action)
        }
    }

    // `mavernix-sound EVENT` runs `qs ipc call sounds play EVENT`.
    IpcHandler {
        target: "sounds"
        function play(event: string): void {
            sounds.play(event)
            // Screenshots may also flash the screen ([screenshot] flash).
            if (event === "screen-capture" && (userChoices.value("screenshot", "flash") ?? false)) {
                screenFlash.flash()
            }
        }
    }

    ScreenFlash {
        id: screenFlash
        screen: shell.mainScreen
        settings: shell.settings
    }

    Component.onCompleted: {
        // Off unless [session] reload_shell_on_change: an update changes these
        // files under a running desktop, which should keep going until next login.
        Quickshell.watchFiles = (settings.config.session ?? ({})).reload_shell_on_change ?? false
    }

    Dock {
        id: dock
        dig: dockDig
        wantedScreen: shell.dockScreen
        settings: shell.settings
        shell: shell
        choices: userChoices
        sounds: sounds
        confirmDialog: confirmDialog
        entrySunk: entryCurtain.dockSunk
        waitingNotices: banners.waiting
        // In front of overlays that reach down behind it.
        raised: (appGrid.open && appGrid.screen === dock.screen) || notificationList.showing || windowOverview.showing
                || programWindows.showing
        windowsShownOf: programWindows.shownOf
        appGridShown: appGrid.open
        onProgramWindowsWanted: program => programWindows.show(program)
    }
}
