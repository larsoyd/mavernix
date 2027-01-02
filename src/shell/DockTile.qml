// One place in the dock: an application, a minimised window, a folder, a
// shell action, or a separator (drawn by the dock). Clicking an application
// raises its window or starts it, bouncing the icon while it starts.

import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Wayland
import Shell.Native
import "ApplicationName.js" as ApplicationName
import "DockAttention.js" as DockAttention
import "DockAxis.js" as DockAxis
import "StartProgram.js" as StartProgram

Item {
    id: tile
    enabled: !leaving && (entry !== null || appId !== "" || windowTitle !== ""
                         || minimizedWindow !== null || command.length > 0
                         || shellAction !== "" || opensFolder)
    Accessible.role: Accessible.Button
    Accessible.name: badge === "" ? labelText : labelText + ", " + badge
    Accessible.description: entry?.id ?? effectiveAppId
    Accessible.focusable: press.enabled
    Accessible.onPressAction: if (press.enabled) activate()
    activeFocusOnTab: press.enabled
    Keys.onSpacePressed: if (press.enabled) activate()
    Keys.onReturnPressed: if (press.enabled) activate()

    IconSource {
        id: themeIcons
        choices: tile.choices
    }

    // The shell's UserChoices, or null.
    property var choices: null
    required property var entry
    // For a running program that has no desktop entry: its windows' app ID.
    property string appId: ""
    // stands for a window that has no app ID
    property string windowTitle: ""
    property var minimizedWindow: null
    readonly property string effectiveAppId: appId !== "" ? appId : (minimizedWindow?.appId ?? "")
    readonly property string effectiveTitle: minimizedWindow !== null ? (minimizedWindow.title ?? "") : windowTitle
    // For a tile that is neither an application nor a window.
    property string picture: ""
    property bool pictureComing: false
    property string name: ""
    property var command: []
    // Something for the shell to do on a press, e.g. "app_grid".
    property string shellAction: ""
    signal shellActionWanted(string action)
    property bool opensFolder: false
    property bool folderOpen: false
    property var custom: null
    property var dockFolders: null
    property var previewFrame: null
    signal folderWanted()

    readonly property bool isProgramFolder: opensFolder && dockFolders !== null && dockFolders.isProgramFolder(custom)
    readonly property bool showsStack: opensFolder && dockFolders !== null && dockFolders.displayOf(custom) === "stack"
    FolderContents {
        id: stackContents
        path: (tile.opensFolder && !tile.isProgramFolder && tile.showsStack && (tile.custom?.folder ?? "") !== "")
            ? tile.dockFolders.expandedPath(tile.custom.folder) : ""
        order: tile.custom?.order ?? "name"
    }
    readonly property var stackEntries: {
        if (!showsStack || custom === null || dockFolders === null) {
            return []
        }
        const list = isProgramFolder ? dockFolders.programEntries(custom) : stackContents.entries
        return list.slice(0, 4)
    }
    readonly property bool hasStackPreview: !folderOpen && showsStack && stackEntries.length > 0
    readonly property var shownStackEntries: hasStackPreview ? stackEntries : []
    required property int margin
    // the dock's edge, the icon is turned back upright on a side dock
    property string side: "bottom"
    required property var bounce
    // A pressed icon's colours are multiplied by this.
    required property real pressedDarken
    // dark as if pressed while it would take what is held over it
    property bool takesHeld: false
    // whether the wheel does something here, and which way it was turned
    property bool scrolls: false
    signal scrolled(bool forward)
    readonly property bool dark: press.pressed || takesHeld
    property real smallestAppearScale: 0.1
    // In milliseconds; 0 to appear at once.
    property int appearDuration: 0

    // 0 to 1; the dock fades this tile's shadow and reflection with it.
    property real appeared: 1
    NumberAnimation {
        id: appearAnimation
        target: tile
        property: "appeared"
        to: 1
        duration: tile.appearDuration
        easing.type: Easing.InOutSine
        onFinished: console.debug("[dock] tile_grew label=" + tile.labelText)
    }
    Component.onCompleted: {
        iconSource = liveIconSource
        if (appearDuration > 0) {
            appeared = 0
            appearAnimation.start()
            // opensSlot is bound only after the tile is made
            Qt.callLater(bounceIn)
        }
        if (launching && !running) {
            bounceAnimation.start()
        }
    }
    // a program that is not kept bounces once as it grows in
    property bool bouncesIn: true
    function bounceIn() {
        if (opensSlot && bouncesIn) {
            bounceAnimation.start()
        }
    }

    // set by the dock once the program is gone: the tile shrinks and fades
    // from where it stands, then says it has left the dock
    property bool leaving: false
    // in milliseconds
    property int leaveDuration: 0
    signal leftDock()
    // 0 to 1 while leaving
    property real gone: 0
    NumberAnimation {
        id: leaveAnimation
        target: tile
        property: "gone"
        easing.type: Easing.InOutSine
        property string label: ""
        onFinished: {
            if (tile.leaving) {
                console.debug("[dock] tile_left label=" + label)
                tile.leftDock()
            }
        }
    }
    // a program that comes back while its tile leaves grows again from there
    onLeavingChanged: {
        appearAnimation.stop()
        leaveAnimation.stop()
        leaveAnimation.to = leaving ? 1 : 0
        leaveAnimation.duration = leaving ? leaveDuration : appearDuration
        leaveAnimation.start()
        if (leaving) {
            leaveAnimation.label = labelText
            return
        }
        iconSource = liveIconSource
        if (appeared < 1) {
            appearAnimation.start()
        }
    }
    // set by the dock for a program that is not kept: its slot opens and
    // closes with its icon, any other tile stands in a whole slot
    property bool opensSlot: false
    readonly property real slotShare: opensSlot ? iconScale : 1
    // read by the dock's layers too, which shrink with the icon
    readonly property real iconScale:
        (smallestAppearScale + (1 - smallestAppearScale) * appeared) * (1 - gone)

    // Read by the dock's layers that draw this icon's shadow and reflection.
    // a leaving tile keeps the one it had, its entry may go before it does
    property string iconSource: ""
    onLiveIconSourceChanged: {
        if (!leaving) {
            iconSource = liveIconSource
        }
    }
    readonly property string liveIconSource: {
        if (pictureComing) {
            return ""
        }
        if (hasStackPreview) {
            return themeIcons.forFolderEntry(stackEntries[0])
        }
        if (picture !== "") {
            return picture
        }
        // a separator's tile stands for no program
        if (entry === null && effectiveAppId === "" && effectiveTitle === "") {
            return ""
        }
        const name = entry !== null ? themeIcons.nameFor(entry)
            : WindowPrograms.icon(effectiveAppId, effectiveTitle)
        if (entry === null && name === "") {
            return ""
        }
        return themeIcons.fitted(name, "application-x-executable")
    }
    readonly property real iconSize: width - 2 * margin
    readonly property real iconX: x + margin

    readonly property var windows: {
        if (entry !== null) {
            return ToplevelManager.toplevels.values.filter(
                window => WindowPrograms.entry(window.appId, window.title) === tile.entry)
        }
        if (appId !== "" || windowTitle !== "") {
            return ToplevelManager.toplevels.values.filter(window => window.appId === tile.appId
                && (tile.windowTitle === "" ? !WindowPrograms.isPip(window.appId, window.title)
                    : window.title === tile.windowTitle))
        }
        return []
    }
    readonly property bool running: minimizedWindow === null && windows.length > 0
    // its program's processes as ProgramLife finds them, which may have no window
    property var processes: []
    readonly property bool alive: running || processes.length > 0
    // The program's window in front as the pointer came onto the icon; a
    // press on the dock takes the focus from it before the press is handled.
    property var frontWindow: null
    // the one in front then of whatever program, which an Option click leaves behind
    property var windowInFront: null
    // a left click, whose keys the dock knows
    signal clicked()

    // In pixels; the dock moves the tile up by this and the reflection down.
    // a bounce is as high as the icon is big just then, so it rises with a growing one
    readonly property real lift: bounced * (bounce.height[0] * height * iconScale + bounce.height[1])
                                + DockAttention.lift(DockAttention.rebound(rebounding), height * iconScale, attentionHeight, sunk, sunkBy)
    // 0 to 1, how far up its bounce the icon is
    property real bounced: 0

    // set by the dock, which owns when a launch ends
    property bool launching: false
    onLaunchingChanged: {
        if (launching && !running) {
            bounceAnimation.start()
        }
    }
    // its program wants attention, the last one to do so since attentionSince
    property bool wantsAttention: false
    property real attentionSince: 0
    property var attentionHeight: [1, 1]
    // how far the dock is out of sight, from 0 to 1 and in pixels
    property real sunk: 0
    property real sunkBy: 0
    onWantsAttentionChanged: bounceForAttention()
    onAttentionSinceChanged: bounceForAttention()
    // a bounce under way always ends, and nothing runs between two or the screen never rests
    function bounceForAttention() {
        if (rebounds.running) {
            return
        }
        attentionRest.stop()
        if (wantsAttention) {
            const now = Math.max(0, Date.now() - attentionSince)
            attentionRest.interval = Math.round(DockAttention.nextBounce(now) - now)
            attentionRest.start()
        }
    }
    Timer {
        id: attentionRest
        onTriggered: rebounds.start()
    }
    // milliseconds into the bounce
    property real rebounding: 0
    NumberAnimation {
        id: rebounds
        target: tile
        property: "rebounding"
        from: 0
        to: DockAttention.reboundsMs
        duration: DockAttention.reboundsMs
        onFinished: tile.bounceForAttention()
    }
    // a launch is one parabola after the other until it is over, the last one always finished
    SequentialAnimation {
        id: bounceAnimation

        NumberAnimation {
            target: tile
            property: "bounced"
            to: 1
            duration: tile.bounce.half_period_ms
            easing.type: Easing.OutQuad
        }
        NumberAnimation {
            target: tile
            property: "bounced"
            to: 0
            duration: tile.bounce.half_period_ms
            easing.type: Easing.InQuad
        }
        onFinished: {
            if (tile.launching) {
                bounceAnimation.start()
            }
        }
    }

    Image {
        id: fullSize
        visible: false
        source: tile.iconSource
        // read once and shrunk from there, reloading at every size stalls the dock
        readonly property real drawnSide: Math.max(tile.drawnIconSize, tile.iconSize)
        sourceSize.width: drawnSide * Screen.devicePixelRatio
        sourceSize.height: drawnSide * Screen.devicePixelRatio
    }

    // the icon and its badge, which grow, fade and darken as one
    Item {
        id: face
        visible: !tile.hasStackPreview && tile.iconSource !== ""
        x: tile.margin
        y: tile.height - height
        width: tile.iconSize
        height: tile.iconSize
        scale: tile.iconScale
        opacity: tile.shownShare
        transform: Matrix4x4 {
            matrix: Qt.matrix4x4(DockAxis.matrix4(DockAxis.uprightMatrix(tile.side, face.width, face.height)))
        }

        // Mixing with black by (1 - pressedDarken) multiplies by pressedDarken.
        layer.enabled: tile.dark
        layer.effect: MultiEffect {
            colorization: 1 - tile.pressedDarken
            colorizationColor: "black"
        }

        ShaderEffect {
            anchors.fill: parent
            fragmentShader: "lanczos.frag.qsb"
            property var source: fullSize
        }

        DockBadge {
            anchors.fill: parent
            label: tile.badge
            looks: tile.badgeLooks
            drawnSide: fullSize.drawnSide
        }
    }

    // not in the icon's item, whose layer would cut it off
    DockProgress {
        share: tile.leaving ? -1 : tile.progress
        beside: tile.side !== "bottom"
        margin: tile.margin
        roomBelow: tile.base + tile.lift
        looks: tile.progressLooks
        x: face.x
        y: face.y
        width: face.width
        height: face.height
        scale: face.scale
        opacity: face.opacity
        transform: Matrix4x4 {
            matrix: Qt.matrix4x4(DockAxis.matrix4(DockAxis.uprightMatrix(tile.side, face.width, face.height)))
        }
    }

    FolderStackIcon {
        id: stackIcon
        visible: tile.hasStackPreview
        x: tile.margin
        y: tile.height - height
        width: tile.iconSize
        height: tile.iconSize
        entries: tile.stackEntries
        icons: themeIcons
        previewFrame: tile.previewFrame
        drawnWidth: fullSize.drawnSide
        scale: tile.smallestAppearScale + (1 - tile.smallestAppearScale) * tile.appeared
        opacity: tile.shownShare
        pressed: tile.dark
        pressedDarken: tile.pressedDarken
    }

    readonly property string labelText: {
        if (name !== "") {
            return name
        }
        if (minimizedWindow !== null) {
            return minimizedWindow.title
        }
        return ApplicationName.of(entry, choices) ?? WindowPrograms.name(effectiveAppId, effectiveTitle)
    }
    // Set by the dock, which tracks the pointer across all tiles for
    // magnification; a hover handler here would hide it from the dock.
    property bool pointerOver: false
    readonly property bool hovered: pointerOver && press.enabled
    onHoveredChanged: {
        if (hovered) {
            noteFrontWindow()
        }
    }
    function noteFrontWindow() {
        const active = ToplevelManager.activeToplevel
        frontWindow = active !== null && windows.includes(active) ? active : null
        windowInFront = active
    }
    // Another window may come forward (Alt-Tab) while the pointer rests here.
    // A press takes the focus from the window before the click is seen, so a
    // window losing it to none is not noted.
    Connections {
        target: ToplevelManager
        function onActiveToplevelChanged() {
            if (tile.hovered && ToplevelManager.activeToplevel !== null) {
                tile.noteFrontWindow()
            }
        }
    }

    signal menuWanted()
    // A press held this long opens the menu too, as on a Mac (on 10.9, about
    // half a second).
    readonly property int holdForMenuMs: choices?.value("dock", "menu_hold_ms") ?? 500
    // A press held until the menu opened may drag on to an item and let go
    // to choose it. These report where, in window coordinates.
    signal menuDragged(real windowX, real windowY)
    signal menuReleased(real windowX, real windowY)
    // The press that opened the menu went on to move the icon instead.
    signal menuGivenUp()

    // While lifted, the dock draws the icon under the pointer instead. Moves
    // are reported through dragMoved; the dock detects the drag's end itself.
    property bool draggable: false
    property bool lifted: false
    // side the picture is read at
    property real drawnIconSize: 0
    // the number on the icon, "" for none, and the theme's looks for it
    property string badge: ""
    property var badgeLooks: ({})
    // how far its program has come with something, from 0 to 1, or -1 for no bar
    property real progress: -1
    property var progressLooks: ({})
    // how high the tile stands over the screen's edge
    property real base: 0
    signal minimizedWindowWanted(var window)
    signal dragMoved(real windowX, real windowY)
    // its program is hidden, which the user wants to see
    property bool dimmed: false
    readonly property real shownShare: lifted ? 0 : appeared * (1 - gone) * (dimmed ? 0.5 : 1)

    function activate() {
        if (opensFolder) {
            folderWanted()
            return
        }
        if (shellAction !== "") {
            shellActionWanted(shellAction)
            return
        }
        if (command.length > 0) {
            Quickshell.execDetached(command)
            return
        }
        if (minimizedWindow !== null) {
            // Through the dock: it may be on another desktop.
            minimizedWindowWanted(minimizedWindow)
            return
        }
        if (running) {
            // [dock] click_minimizes: a click on the icon of the program in
            // front minimizes its front window.
            if (frontWindow !== null && !frontWindow.minimized && windows.includes(frontWindow)
                    && (choices?.value("dock", "click_minimizes") ?? false)) {
                frontWindow.minimized = true
                return
            }
            comeForward()
            return
        }
        if (entry === null) {
            return
        }
        // the dock hears of the start and bounces the tile
        StartProgram.start(Quickshell, entry, null)
    }

    function comeForward() {
        const inView = windows.find(window => !window.minimized)
        if (inView !== undefined) {
            inView.activate()
        } else {
            minimizedWindowWanted(windows[0])
        }
        // In front now, for a second click without leaving the icon.
        frontWindow = inView ?? windows[0]
    }

    // Runs one of the program's own entries (a desktop entry action, such as
    // "New Window"). One that starts the program bounces like a launch.
    function runAction(action) {
        StartProgram.start(Quickshell, entry, action)
    }

    MouseArea {
        id: press
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        enabled: tile.enabled

        // In pixels.
        readonly property real dragStartDistance: 8
        property real pressedX: 0
        property real pressedY: 0
        property bool dragging: false
        // The press was held until the menu opened.
        property bool heldForMenu: false

        // one notch of a wheel, or as much of a touchpad's stroke, acts
        property real turned: 0
        Timer {
            id: turnRest
            interval: 300
            onTriggered: press.turned = 0
        }
        onWheel: wheel => {
            wheel.accepted = tile.scrolls
            if (!tile.scrolls || wheel.angleDelta.y === 0) {
                return
            }
            turnRest.restart()
            turned += (wheel.inverted ? -1 : 1) * wheel.angleDelta.y
            if (Math.abs(turned) >= 120) {
                const forward = turned > 0
                turned = 0
                tile.scrolled(forward)
            }
        }

        pressAndHoldInterval: tile.holdForMenuMs
        onPressed: mouse => {
            pressedX = mouse.x
            pressedY = mouse.y
            dragging = false
            heldForMenu = false
        }
        onPressAndHold: mouse => {
            if (dragging || mouse.button !== Qt.LeftButton) {
                // Not taken, so the release still clicks.
                mouse.accepted = false
                return
            }
            heldForMenu = true
            tile.menuWanted()
        }
        onReleased: mouse => {
            if (heldForMenu) {
                const point = mapToItem(null, mouse.x, mouse.y)
                tile.menuReleased(point.x, point.y)
            }
        }
        onPositionChanged: mouse => {
            // Held until the menu opened, then moved along the dock rather
            // than up to the menu: the icon is being moved after all.
            const alongDock = mouse.y >= 0 && Math.abs(mouse.x - pressedX) >= 2 * dragStartDistance
            if (heldForMenu && tile.draggable && alongDock) {
                heldForMenu = false
                tile.menuGivenUp()
            }
            if (heldForMenu) {
                const point = mapToItem(null, mouse.x, mouse.y)
                tile.menuDragged(point.x, point.y)
                return
            }
            if (!tile.draggable || !(pressedButtons & Qt.LeftButton)) {
                return
            }
            if (!dragging && Math.hypot(mouse.x - pressedX, mouse.y - pressedY) < dragStartDistance) {
                return
            }
            dragging = true
            const point = mapToItem(null, mouse.x, mouse.y)
            tile.dragMoved(point.x, point.y)
        }
        onCanceled: dragging = false
        onClicked: mouse => {
            if (dragging) {
                dragging = false
                return
            }
            if (mouse.button === Qt.RightButton) {
                tile.menuWanted()
            } else {
                tile.clicked()
            }
        }
    }
}
