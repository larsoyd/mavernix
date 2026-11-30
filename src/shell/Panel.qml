// The panel: a bar along one edge of the screen. Its looks come from the
// theme's [panel] table and [fonts].panel, its contents and position from
// the config's [panel] table.

import QtQuick
import Quickshell
import Quickshell.Wayland
import Shell.Native
import "MenuBarClock.js" as MenuBarClock
import "ThemeValues.js" as ThemeValues

PanelWindow {
    id: panel

    // Lets the compositor tell this surface apart (to keep it still while
    // desktops slide, say).
    WlrLayershell.namespace: "desktop-panel"

    required property var settings
    property var confirmDialog: null
    property var outputVolume: null
    property var programVolumes: null
    // The shell's root, which items can ask to `run(action)`.
    property var shell: null
    property var extensions: null
    // The shell's UserChoices, for what the user changes from the panel; may be null.
    property var choices: null
    // A panel end's items: the config's, with extensions' items added on the
    // inner side; an item the config lists itself stays where it is.
    // Items the person hid in the settings (Dock & Menu Bar) are left out.
    readonly property var hiddenItems: choices?.value("panel", "hidden") ?? layout.hidden ?? []
    function itemsAt(end) {
        const listed = (layout[end] ?? []).filter(name => !hiddenItems.includes(name))
        const added = (extensions?.panelItems(end) ?? []).filter(name => !listed.includes(name))
        return end === "right" ? added.concat(listed) : listed.concat(added)
    }
    // The native ApplicationMenu for the "menus" item; null for no menus.
    property var sharedMenu: null
    // the native ActiveWindow those menus belong to
    property var sharedWindow: null
    // a screen's own window and menus instead of the shared ones
    property bool ownMenus: false
    Loader {
        id: own
        active: panel.ownMenus
        sourceComponent: Item {
            readonly property alias window: ownWindow
            readonly property alias menu: ownMenu
            ActiveWindow {
                id: ownWindow
                output: panel.screen?.name ?? ""
            }
            ApplicationMenu {
                id: ownMenu
                address: ownWindow.menuAddress
            }
        }
    }
    readonly property var applicationMenu: own.item?.menu ?? sharedMenu
    readonly property var menuWindow: own.item?.window ?? sharedWindow

    readonly property var looks: settings.theme.panel
    readonly property var font: settings.theme.fonts.panel
    readonly property var layout: settings.config.panel
    readonly property string themeDirectory: settings.theme_directory

    // One-pixel lines along the panel's inner edge (panel.separator).
    readonly property var separatorColors: looks.separator ?? []

    // One-pixel lines along the outer edge, over the fill (panel.highlight).
    readonly property var highlightColors: looks.highlight ?? []

    readonly property bool atBottom: layout.position === "bottom"

    anchors {
        top: !panel.atBottom
        bottom: panel.atBottom
        left: true
        right: true
    }
    implicitHeight: looks.height

    color: "transparent"

    visible: keepShown.canShow
    KeepShown {
        id: keepShown
        target: panel
    }

    // Hides the panel's contents and input but keeps its reserved strip, so
    // windows do not move (for full-screen overlays such as the app grid).
    property bool concealed: false
    // login glide from EntryCurtain (0 = off-edge, 1 = at rest)
    property real entryProgress: 1.0
    // a bar fades on a screen that is not the active one, or not the one with the pointer
    readonly property bool pointerLeads: choices?.value("panel", "bar_follows_pointer") ?? layout.bar_follows_pointer ?? true
    readonly property string pointerOutput: menuWindow?.pointerOutput ?? ""
    readonly property bool inFront: pointerLeads && pointerOutput !== "" ? pointerOutput === (screen?.name ?? "")
                                                                       : (menuWindow?.activeOutput ?? true)
    readonly property bool faded: ownMenus && (menuWindow?.held ?? false) && !inFront
    readonly property var fadeMotion: (settings.theme.animation ?? ({})).menu_bar_fade ?? ({})
    property real brightness: faded ? (looks.inactive_opacity ?? 0.6) : 1
    Behavior on brightness {
        NumberAnimation {
            duration: panel.fadeMotion.duration_ms ?? 240
            easing.type: ThemeValues.easing(panel.fadeMotion.curve ?? "ease-in-out")
        }
    }
    contentItem.opacity: (concealed ? 0 : brightness) * entryProgress
    contentItem.transform: Translate {
        y: (panel.atBottom ? panel.height : -panel.height) * (1 - panel.entryProgress)
    }
    Region {
        id: nothing
    }
    mask: concealed ? nothing : null

    readonly property bool translucentMenuBar:
        choices?.value("panel", "translucent_menu_bar") ?? layout.translucent_menu_bar ?? false

    Fill {
        id: background
        // the stock strip lets the desktop through, so an opaque bar has art of its own
        fill: panel.translucentMenuBar ? panel.looks.background
                                       : panel.looks.opaque_background ?? panel.looks.background
        opacity: panel.translucentMenuBar
                 ? Math.max(0, Math.min(1, panel.choices?.value("blur", "panel_opacity")
                    ?? panel.settings.theme.blur?.panel_opacity ?? 1)) : 1
        themeDirectory: panel.themeDirectory
        anchors {
            left: parent.left
            right: parent.right
            top: panel.atBottom ? separator.bottom : parent.top
            bottom: panel.atBottom ? parent.bottom : separator.top
        }
    }

    // an opaque bar puts its own edge row under the lines so no desktop shows through
    Item {
        visible: !panel.translucentMenuBar
        clip: true
        anchors.fill: separator
        Fill {
            fill: background.fill
            themeDirectory: panel.themeDirectory
            width: parent.width
            height: background.height
            y: panel.atBottom ? 0 : parent.height - height
        }
    }

    Column {
        id: separator
        anchors {
            left: parent.left
            right: parent.right
            top: panel.atBottom ? parent.top : undefined
            bottom: panel.atBottom ? undefined : parent.bottom
        }

        Repeater {
            // Listed from the line next to the desktop; reversed for a top panel,
            // since a column fills downwards.
            model: panel.atBottom ? panel.separatorColors
                                  : panel.separatorColors.slice().reverse()
            Rectangle {
                required property string modelData
                width: separator.width
                height: 1
                color: ThemeValues.color(modelData)
            }
        }
    }

    Column {
        id: highlight
        anchors {
            left: parent.left
            right: parent.right
            top: panel.atBottom ? undefined : parent.top
            bottom: panel.atBottom ? parent.bottom : undefined
        }

        Repeater {
            // Listed from the screen's edge; reversed for a bottom panel.
            model: panel.atBottom ? panel.highlightColors.slice().reverse()
                                  : panel.highlightColors
            Rectangle {
                required property string modelData
                width: highlight.width
                height: 1
                color: ThemeValues.color(modelData)
            }
        }
    }

    readonly property string clockPosition: choices?.value("panel", "clock_position") ?? layout.clock_position ?? "right"
    readonly property var ends: MenuBarClock.placed(itemsAt("left"), itemsAt("right"), clockPosition)

    PanelItems {
        anchors {
            left: parent.left
            leftMargin: panel.looks.edge_padding
            top: background.top
            bottom: background.bottom
        }
        names: panel.ends.left
        panel: panel
        holdsStatus: false
        room: (middleItems.visible ? middleItems.x : rightItems.x) - x - panel.looks.item_spacing
    }

    PanelItems {
        id: middleItems
        anchors {
            horizontalCenter: parent.horizontalCenter
            top: background.top
            bottom: background.bottom
        }
        visible: names.length > 0
        names: panel.ends.middle
        panel: panel
    }

    PanelItems {
        id: rightItems
        anchors {
            right: parent.right
            rightMargin: panel.looks.edge_padding
            top: background.top
            bottom: background.bottom
        }
        names: panel.ends.right
        panel: panel
    }

    Loader {
        active: panel.looks.shadow !== undefined && !panel.concealed
        sourceComponent: PanelShadow {
            screen: panel.screen
            forPanel: panel
        }
    }

    // --- Menus opened from titles ----------------------------------------------

    // The PanelTitle whose menu is open, or null.
    property var openTitle: null

    // The title whose menu is showing: the open one, or the last one while
    // its menu fades out. It stays lit until then, as the menu bar's titles
    // do on a Mac.
    property var shownTitle: null
    onOpenTitleChanged: {
        if (openTitle !== null) {
            shownTitle = openTitle
        }
    }
    readonly property bool menuShowing: titleMenu.visible

    // A menu belongs to the window active when it opened; close it when that changes.
    Connections {
        target: ToplevelManager
        function onActiveToplevelChanged() {
            // opening a held window's menu gives it the keyboard
            if (!(panel.menuWindow?.held ?? false)) {
                panel.closeMenu()
            }
        }
    }
    readonly property int menuWindowId: menuWindow?.windowId ?? -1
    onMenuWindowIdChanged: closeMenu()

    // one menu at a time, whichever screen's panel opened it
    Connections {
        target: panel.shell
        function onMenuOpening(opener) {
            if (opener !== panel && panel.openTitle !== null) {
                panel.closeMenu()
            }
        }
    }

    // runs a config menu entry action or command, asking first when it has a confirm table
    function runEntry(entry) {
        if (entry.action !== undefined) {
            if (entry.confirm !== undefined && confirmDialog !== null) {
                confirmDialog.run(entry, () => panel.shell?.run(entry.action))
            } else {
                panel.shell?.run(entry.action)
            }
        } else if (confirmDialog !== null) {
            confirmDialog.run(entry)
        } else {
            Quickshell.execDetached(entry.command)
        }
    }

    function openMenu(title) {
        panel.shell?.menuOpening(panel)
        applicationMenu?.menusClosed()
        title.opening()
        openTitle = title
    }

    function closeMenu() {
        openTitle = null
        applicationMenu?.menusClosed()
    }

    // Registered by each PanelTitle, for moving between menus by key.
    property var titles: []
    function registerTitle(title) {
        titles = titles.concat([title])
    }
    function forgetTitle(title) {
        titles = titles.filter(other => other !== title)
    }

    // Opens the next (1) or previous (-1) title's menu, wrapping at the ends.
    function openNeighbour(direction) {
        if (openTitle === null) {
            return
        }
        // Only among titles at the same end, so the keys never wander from the
        // menus onto the status items.
        const withMenus = titles
            .filter(title => title.itemRow === openTitle.itemRow)
            .filter(title => title.visible && title.width > 0 && title.opensMenu)
            .sort((first, second) => first.mapToItem(null, 0, 0).x - second.mapToItem(null, 0, 0).x)
        const now = withMenus.indexOf(openTitle)
        if (now < 0 || withMenus.length < 2) {
            return
        }
        openMenu(withMenus[(now + direction + withMenus.length) % withMenus.length])
    }

    // A press on a title keeps the pointer until it is released, and may
    // drag on, as on a Mac: across the titles it opens theirs, and in the
    // open menu it marks the item under it, which the release chooses. A
    // press that closed a menu drags nothing. Points are in the panel
    // window's coordinates.
    function dragTo(point) {
        if (openTitle === null) {
            return
        }
        const over = titleAt(point)
        if (over !== undefined) {
            if (over !== openTitle) {
                openMenu(over)
            }
            return
        }
        const onScreen = screenPoint(point)
        titleMenu.markAt(onScreen.x, onScreen.y)
    }

    function releaseAt(point) {
        if (openTitle !== null) {
            const onScreen = screenPoint(point)
            // Outside the bar: below it, or above it for a bar at the bottom.
            if (!titleMenu.chooseAt(onScreen.x, onScreen.y) && (point.y > panel.height || point.y < 0)) {
                closeMenu(titleMenu)
            }
        }
    }

    // The title with a menu or panel whose box (as wide as its press area) holds the point.
    function titleAt(point) {
        if (point.y < 0 || point.y >= panel.height) {
            return undefined
        }
        return titles.find(title => {
            if (!title.visible || !title.opensMenu) {
                return false
            }
            const local = title.mapFromItem(null, point.x, point.y)
            return local.x >= -title.boxOverhang && local.x < title.width + title.boxOverhang
        })
    }

    // From the panel window to the screen, which the menu's window covers.
    function screenPoint(point) {
        return Qt.point(point.x, panel.atBottom ? point.y + screen.height - panel.height : point.y)
    }

    function toggleMenu(title) {
        if (openTitle === title) {
            closeMenu()
        } else {
            openMenu(title)
        }
    }

    MenuOverlay {
        id: titleMenu
        screen: panel.screen
        settings: panel.settings
        open: panel.openTitle !== null
        items: panel.openTitle?.menuItems ?? []
        // The shown title's, so that it stays while it fades.
        popover: panel.shownTitle?.popover ?? null

        // hangs from the title's box, or centred under a title that asks for it
        centred: panel.shownTitle?.popoverCentred ?? false
        menuX: !panel.shownTitle ? 0 : centred ? panel.shownTitle.mapToItem(null, panel.shownTitle.width / 2, 0).x
                                              : panel.shownTitle.mapToItem(null, 0, 0).x - panel.shownTitle.boxOverhang
        menuY: panel.atBottom ? screen.height - panel.height - menuHeight : panel.height
        squareTop: !panel.atBottom
        // a menu longer than the room beside the panel scrolls
        mostMenuHeight: screen.height - panel.height

        // The panel stays reachable, so hovering another title switches menus.
        passX: 0
        passY: panel.atBottom ? screen.height - panel.height : 0
        passWidth: panel.width
        passHeight: panel.height

        onChosen: id => {
            const title = panel.openTitle
            panel.closeMenu()
            title.chosen(id)
        }
        onSubmenuWanted: id => panel.applicationMenu?.aboutToShow(id)
        onDismissed: panel.closeMenu()
        onSlid: (id, value) => panel.openTitle?.slid(id, value)
        onNeighbourWanted: direction => panel.openNeighbour(direction)
    }
}
