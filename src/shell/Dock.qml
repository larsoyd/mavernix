// the dock, laid out in its strip as at the bottom of the screen and turned onto its side
// looks come from the theme's dock tables, contents and behaviour from the config's

import QtQuick
import QtCore
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import Shell.Native
import "DockAxis.js" as DockAxis
import "DockClicks.js" as DockClicks
import "DockCounts.js" as DockCounts
import "DockDesktops.js" as DockDesktops
import "DockDrop.js" as DockDrop
import "DockKeys.js" as DockKeys
import "DockLayout.js" as DockLayout
import "DesktopShortcut.js" as DesktopShortcut
import "FolderKeys.js" as FolderKeys
import "DockScreen.js" as DockScreen
import "DroppedFiles.js" as DroppedFiles
import "ScreenPlace.js" as ScreenPlace
import "StackSize.js" as StackSize
import "StartProgram.js" as StartProgram
import "ThemeValues.js" as ThemeValues

PanelWindow {
    id: dock

    IconSource {
        id: themeIcons
        choices: dock.choices
    }

    required property var settings

    // The shell's root, which a tile can ask to `run(action)`.
    property var shell: null
    // While raised the dock is above everything, the application grid included.
    property bool raised: false
    // Glass that blurs or reflects is a surface of its own in the
    // overlay layer, and the icons must stay above it there.
    //
    // In the top layer the compositor puts a fullscreen window above the
    // dock; the overlay layer is above it. So for a fullscreen window the
    // dock goes back to the top layer (and the glass away), rather than
    // hiding: a hidden dock gives its space back, and Wayfire's grid
    // (0.11) then fits maximized windows to the larger space and, doing
    // so, takes them out of full screen. A browser's video left full
    // screen as soon as it got there.
    readonly property bool inOverlay: raised || revealed || (glassApart && !fullscreenApplication)
    WlrLayershell.layer: inOverlay ? WlrLayer.Overlay : WlrLayer.Top
    // Lets the compositor tell this surface from the shell's others.
    WlrLayershell.namespace: "mavernix-dock"

    function fullscreenOn(there) {
        return ToplevelManager.toplevels.values.some(window =>
            window.fullscreen && window.activated && window.screens.some(screen => screen.name === there?.name))
    }
    readonly property bool fullscreenApplication: fullscreenOn(dock.screen)
    visible: keepShown.canShow
    KeepShown {
        id: keepShown
        target: dock
    }

    // one dock on one screen: to change it a picture slides out of the old
    // screen while the dock rises on the new one, as on OS X 10.9

    property var wantedScreen: null
    // a binding only until the dock is made, then set by hand
    property var shownScreen: wantedScreen
    screen: shownScreen
    onWantedScreenChanged: changeScreen()

    readonly property var switchMotion: (settings.theme.animation ?? ({})).dock_switch ?? ({})
    readonly property int switchMs: switchMotion.duration_ms ?? DockScreen.slideMs(restingHeight)
    readonly property int switchCurve: ThemeValues.easing(switchMotion.curve ?? "ease-in-out-sine")
    // picture, carry, window, rise: a picture covers the dock, the compositor hands the dock to the
    // new screen unseen, it draws itself there below the edge, then both move on one clock
    property string switchStep: ""
    // a compositor that cannot hand it over has its windows made anew, which holds back every frame
    property var dig: null
    readonly property bool changingScreen: switchStep !== ""
    // 1 while the dock waits below its new screen's edge, 0 once it is up
    property real switchSunk: 0
    property double switchBegan: 0
    property int pictureMs: 0
    property int windowMs: 0

    // nothing of the dock's may be open or held when it leaves
    readonly property bool busy: menuIndex >= 0 || folderIndex >= 0 || dragged !== null
        || draggedIconSize > 0 || changingScreen

    function changeScreen() {
        const from = shownScreen
        const to = wantedScreen
        if ((from?.name ?? "") === (to?.name ?? "")) {
            // back where it still stands
            if (switchStep === "picture" || switchStep === "carry") {
                arriveAtOnce()
            }
            return
        }
        closeMenu()
        closeFolder()
        const fromIsThere = from !== null && Quickshell.screens.some(screen => screen.name === from.name)
        // a dock out of sight has nothing to slide away
        const outOfSight = !visible || sunk >= 1 || (fullscreenApplication && !inOverlay)
        if (changingScreen || !fromIsThere || to === null || outOfSight || switchMs <= 0 || sideways) {
            arriveAtOnce()
            return
        }
        switchStep = "picture"
        switchBegan = Date.now()
        const glass = glassComes ? glassWindow.contentItem : null
        leaving.implicitHeight = dock.height
        if (!leaving.take(glass, dock.contentItem, from.devicePixelRatio)) {
            arriveAtOnce()
            return
        }
        leavingFrom = from
        leavingDeadline.restart()
    }

    property var leavingFrom: null
    function showLeaving() {
        // given up meanwhile, or the old screen went away
        if (switchStep !== "picture" || leaving.visible
            || !Quickshell.screens.some(screen => screen.name === leavingFrom?.name)) {
            return
        }
        leaving.screen = leavingFrom
        leaving.show()
    }

    // the picture stands over the dock now, so the dock can go
    function crossOver() {
        if (switchStep !== "picture") {
            return
        }
        leavingDeadline.stop()
        pictureMs = Date.now() - switchBegan
        switchSunk = 1
        arrivalDeadline.restart()
        if (dig?.carries ?? false) {
            // under a full screen window it would be out of sight there and never hear of its new screen
            revealed = fullscreenOn(wantedScreen)
            switchStep = "carry"
            dig.carry(wantedScreen.name)
        } else {
            arrive()
        }
    }

    function arrive() {
        framesNeeded = allThere ? 1 : 2
        switchStep = "window"
        dockFrames = 0
        glassFrames = 0
        shownScreen = wantedScreen
        arriveShown()
    }

    // frames the dock's windows have handed over on the new screen
    property int dockFrames: 0
    property int glassFrames: 0
    readonly property bool glassComes: glassApart && glassWindow.visible
    Connections {
        target: dock.switchStep === "window" ? dock.contentItem.Window.window : null
        function onFrameSwapped() {
            dock.dockFrames += 1
            dock.comeUpWhenDrawn(dock.contentItem)
        }
    }
    Connections {
        target: dock.switchStep === "window" && dock.glassComes ? glassWindow.contentItem.Window.window : null
        function onFrameSwapped() {
            dock.glassFrames += 1
            dock.comeUpWhenDrawn(glassWindow.contentItem)
        }
    }
    // a window made anew needs a second frame, its first can come while the other is still being made
    property int framesNeeded: 2
    function comeUpWhenDrawn(drawn) {
        if (dockFrames >= framesNeeded && (!glassComes || glassFrames >= framesNeeded)) {
            comeUp()
        } else {
            drawn.Window.window?.update()
        }
    }

    // the toolkit tells on each window that the compositor has moved it
    readonly property bool allThere: screen?.name === wantedScreen?.name
        && (!glassComes || glassWindow.screen?.name === wantedScreen?.name)
    onAllThereChanged: {
        if (allThere && switchStep === "carry") {
            arrive()
        }
    }
    Connections {
        target: dock.dig
        function onCarryRefused() {
            if (dock.switchStep === "carry") {
                dock.arrive()
            }
        }
    }

    function comeUp() {
        if (switchStep !== "window") {
            return
        }
        arrivalDeadline.stop()
        windowMs = Date.now() - switchBegan
        dig?.unveil()
        switchStep = "rise"
        rise.restart()
    }

    function arriveAtOnce() {
        leavingDeadline.stop()
        arrivalDeadline.stop()
        // called off on the way, and the toolkit may not have heard yet where it was carried
        if (switchStep === "carry" && wantedScreen !== null) {
            dig.carry(wantedScreen.name)
        }
        dig?.unveil()
        rise.stop()
        settle()
        shownScreen = wantedScreen
        arriveShown()
    }

    // a dock that comes to a screen comes into view, over a full screen window too
    function arriveShown() {
        revealMove.stop()
        revealSunk = 0
        revealed = fullscreenApplication
    }

    // over a full screen window the dock comes up for a dig at its edge
    // and goes again once the pointer has left it
    property bool revealed: false
    property real revealSunk: 0
    readonly property bool revealHeld: pointerInside || atScreenEdge.hovered || menuIndex >= 0 || folderIndex >= 0
        || dragged !== null || draggedIconSize > 0 || keyboard.on

    function reveal() {
        if (revealed || !fullscreenApplication || changingScreen) {
            return
        }
        // one that hides itself comes up by its own rule once it is in reach
        if (!hidesItself) {
            revealSunk = 1
            revealMove.from = 1
            revealMove.to = 0
            revealMove.restart()
        }
        revealed = true
    }

    function conceal() {
        revealMove.stop()
        revealed = false
        revealSunk = 0
    }

    onFullscreenApplicationChanged: {
        if (!fullscreenApplication) {
            conceal()
        }
    }
    onHidSunkChanged: {
        if (revealed && hidesItself && hidSunk >= 1 && !keptInView) {
            conceal()
        }
    }

    NumberAnimation {
        id: revealMove
        target: dock
        property: "revealSunk"
        duration: dock.hideMotion.duration_ms ?? 0
        easing.type: ThemeValues.easing(dock.hideMotion.curve ?? "ease-in-out")
        onFinished: {
            if (dock.revealSunk >= 1) {
                dock.conceal()
            }
        }
    }

    Timer {
        id: revealGoing
        interval: Math.max(dock.hideMotion.hide_delay_ms ?? 0, 1)
        running: dock.revealed && !dock.revealHeld && !revealMove.running && !dock.changingScreen
        onTriggered: {
            if (!dock.hidesItself) {
                revealMove.from = 0
                revealMove.to = 1
                revealMove.restart()
            } else if (dock.hidSunk >= 1) {
                dock.conceal()
            }
        }
    }

    function settle() {
        leaving.visible = false
        leaving.clear()
        leavingFrom = null
        switchSunk = 0
        switchStep = ""
    }

    // a picture that never comes must not hold the dock back
    Timer {
        id: leavingDeadline
        interval: 300
        onTriggered: {
            console.warn("[dock] screen_switch picture=late ms=" + interval)
            dock.arriveAtOnce()
        }
    }

    // nor a window that draws nothing, as under a full screen window
    Timer {
        id: arrivalDeadline
        interval: 600
        onTriggered: {
            console.warn("[dock] screen_switch " + dock.switchStep + "=late ms=" + interval
                         + " dock_frames=" + dock.dockFrames + " glass_frames=" + dock.glassFrames)
            if (dock.switchStep === "window") {
                dock.comeUp()
            } else {
                dock.arriveAtOnce()
            }
        }
    }

    DockLeaving {
        id: leaving
        travel: dock.restingHeight
        slid: dock.switchStep === "rise" ? 1 - dock.switchSunk : 0
        WlrLayershell.layer: dock.inOverlay ? WlrLayer.Overlay : WlrLayer.Top
        onTaken: dock.showLeaving()
        onShown: dock.crossOver()
    }

    NumberAnimation {
        id: rise
        target: dock
        property: "switchSunk"
        from: 1
        to: 0
        duration: dock.switchMs
        easing.type: dock.switchCurve
        onFinished: {
            console.info("[dock] screen_switch to=" + (dock.screen?.name ?? "") + " picture_ms=" + dock.pictureMs
                         + " window_ms=" + dock.windowMs + " done_ms=" + (Date.now() - dock.switchBegan))
            dock.settle()
        }
    }

    // windows make room on the new screen, and take it on the old, once the dock has moved
    property string roomScreen: ""
    readonly property real room: sideways || hidesItself || !visible ? 0
        : (draggedIconSize > 0 ? heldRestingHeight : restingHeight)
    function roomOn(there) {
        return there.name === roomScreen ? room : 0
    }
    function moveRoom() {
        if (!changingScreen) {
            roomScreen = screen?.name ?? ""
        }
    }
    onChangingScreenChanged: moveRoom()
    onScreenChanged: {
        moveRoom()
        Qt.callLater(dock.tellWindowPlaces)
    }

    // the minimise effect aims at this surface, which is new on a new screen
    onBackingWindowVisibleChanged: {
        if (backingWindowVisible) {
            Qt.callLater(dock.tellWindowPlaces)
        }
    }

    required property var choices
    property var confirmDialog: null
    property var sounds: null

    // bottom, left or right, as the user chose
    readonly property string side: DockAxis.sideOf(choices.value("dock", "position"))
    readonly property bool sideways: DockAxis.sideways(side)
    // where along its edge it stands: start, middle or end
    readonly property string pinning: choices.value("dock", "pinning") ?? "middle"
    readonly property bool sizeLocked: choices.value("dock", "lock_size") ?? false
    readonly property bool contentsLocked: choices.value("dock", "lock_contents") ?? false
    readonly property bool positionLocked: choices.value("dock", "lock_position") ?? false
    readonly property bool showsLights: choices.value("dock", "indicators") ?? true
    readonly property bool animatesLaunches: choices.value("dock", "launch_animation") ?? true
    // a side dock takes the theme's [dock.side] over its [dock]
    readonly property var looks: sideways
        ? Object.assign({}, settings.theme.dock, settings.theme.dock.side ?? ({})) : settings.theme.dock
    readonly property real sideIconShadowStrength: choices.value("dock", "side_icon_shadow") ?? 0.22
    // only a shadow the theme made for the side, the bottom's is too wide for the tight column
    readonly property bool sideIconShadow: settings.theme.dock.side?.icon_shadow !== undefined
    readonly property var config: settings.config.dock
    readonly property string themeDirectory: settings.theme_directory
    readonly property var previewFrame: settings.theme.desktop?.icons?.preview_frame ?? null


    // Publish shelf geometry as its size, screen or visibility changes.
    readonly property bool windowReflections: !sideways && (choices.value("dock", "window_reflections") ?? false)
    readonly property bool blurredGlass: (choices.value("blur", "dock_shelf") ?? false)
        && (choices.value("blur", "dock") ?? settings.theme.blur?.dock ?? false)
    // what the compositor does to the glass reaches all on its surface, so only the glass is on it
    // the session's settings blur that surface by the same rule
    readonly property bool glassApart: windowReflections || blurredGlass
    readonly property string reflectedShelf: JSON.stringify({
        output: dock.screen?.name ?? "",
        x: Math.round(dock.shelfEdges.left),
        y: Math.round((dock.screen?.height ?? 0) - dock.barBelow - dock.shelfHeight + dock.sunk * dock.restingHeight),
        width: dock.visible && dock.shelfIsSlab ? Math.round(dock.shelfEdges.right - dock.shelfEdges.left) : 0,
        height: dock.visible && dock.sunk < 1 ? Math.round(dock.shelfHeight) : 0,
        opacity: dock.choices.value("dock", "window_reflection_opacity") ?? 0.35,
        compression: dock.choices.value("dock", "window_reflection_compression") ?? 0.32,
        slant: dock.looks.shelf.slant ?? 0.6,
        // A whole number: the compositor reads it as one.
        face: Math.round((dock.looks.shelf.face_height ?? 3) + (dock.looks.shelf.line_height ?? 1))
    })
    // Settle related bindings once per event-loop turn, including during continuous resizing.
    function sendReflectedShelf() {
        if (reflectionBridge.running) reflectionBridge.write(dock.reflectedShelf + "\n")
    }
    onReflectedShelfChanged: Qt.callLater(dock.sendReflectedShelf)
    Process {
        id: reflectionBridge
        command: ["mavernix-dock-geometry"]
        running: dock.windowReflections
        stdinEnabled: true
        onStarted: Qt.callLater(dock.sendReflectedShelf)
    }

    // --- What is in the dock ------------------------------------------------

    // The config's groups of desktop entry IDs, or the user's own once a program
    // has been kept or removed by hand. Running programs in no group join the first.
    readonly property var keptGroups: choices.value("dock", "groups") ?? []

    // --- Dragging a tile ---------------------------------------------------------
    // Tiles can be dragged along the dock or out of it.

    // what is being dragged: { listedAs, iconSource, program, fromOutside }, or null
    property var dragged: null
    // Where it would land, counted among all kept tiles along the dock.
    property int dragLanding: 0
    property bool draggedOut: false
    property real dragScreenX: 0
    property real dragScreenY: 0

    // How far above the resting dock a tile must be pulled to leave it, in tile sizes.
    readonly property real outDistanceInTiles: 1

    function entryText(entry) {
        return JSON.stringify(entry)
    }

    readonly property var shownGroups: {
        if (dragged === null) {
            return keptGroups
        }
        const wanted = entryText(dragged.listedAs)
        const groups = keptGroups.map(group => group.filter(entry => entryText(entry) !== wanted))
        if (draggedOut) {
            return groups
        }
        if (groups.length === 0) {
            groups.push([])
        }
        // A file goes among the files and folders, as on the original: into
        // the last group, which a dock of one group gets as a new one.
        if (parted) {
            if (groups.length < 2) {
                groups.push([])
            }
            const last = groups[groups.length - 1]
            last.splice(Math.min(dragLanding, last.length), 0, dragged.listedAs)
            return groups
        }
        // At the seam between two groups the tile joins the earlier one.
        let left = dragLanding
        for (let number = 0; number < groups.length; number++) {
            const isLast = number === groups.length - 1
            if (left <= groups[number].length || isLast) {
                groups[number].splice(Math.min(left, groups[number].length), 0, dragged.listedAs)
                break
            }
            left -= groups[number].length
        }
        return groups
    }

    function dragTo(index, windowX, windowY) {
        if (dragged === null && (heldOver.keys.super ?? false)) {
            carrier.take(places[index], tiles.itemAt(index))
        }
        if (carrier.path !== "") {
            return
        }
        if (dragged === null) {
            dragged = { listedAs: places[index].listedAs, iconSource: tiles.itemAt(index).iconSource,
                        program: places[index].entry?.id, fromOutside: false }
        }
        followDrag(windowX, windowY)
    }

    // The application grid's own entry (mavernix-app-grid, written by the
    // session's configure-desktop) is kept as the dock's app grid tile, which
    // opens the grid in place: the desktop's own tile if its config has one,
    // the way to put it back once it was taken out.
    readonly property string appGridEntry: "mavernix-app-grid"
    function asShellTile(listedAs) {
        if (listedAs !== appGridEntry) {
            return listedAs
        }
        for (const group of config.groups ?? []) {
            for (const place of group) {
                if (typeof place === "object" && place.shell === "app_grid") {
                    return place
                }
            }
        }
        return { name: "App Grid", icon: "view-app-grid", shell: "app_grid" }
    }

    // Something dragged in from elsewhere, such as a program from the application grid.
    // screenX and screenY are places on the screen it was picked up on
    function dragFromOutside(listedAs, iconSource, from, screenX, screenY) {
        if (dragged === null) {
            dragged = { listedAs: asShellTile(listedAs), iconSource: iconSource, program: listedAs, fromOutside: true,
                        from: from }
        }
        const origin = windowOrigin()
        followDrag(from.x - screen.x + screenX - origin.x, from.y - screen.y + screenY - origin.y)
    }

    // the room a menu bar at the bottom takes, which the dock's window ends above
    readonly property real barBelow: (settings.config.panel?.position ?? "top") === "bottom"
        && (shell?.panelScreens ?? []).some(barScreen => barScreen.name === dock.screen?.name)
        ? (settings.theme.panel?.height ?? 0) : 0
    // the window's corner on its screen, it hangs along the dock's edge
    function windowOrigin() {
        return DockAxis.windowOrigin(side, screen?.width ?? 0, (screen?.height ?? 0) - barBelow, width, height)
    }
    function toScreen(windowX, windowY) {
        const origin = windowOrigin()
        return { x: origin.x + windowX, y: origin.y + windowY }
    }
    // a point of the strip on the screen
    function stripToScreen(alongX, acrossY) {
        const point = strip.mapToItem(null, alongX, acrossY)
        return toScreen(point.x, point.y)
    }
    // a rectangle of the strip in the window, as it rests
    function stripRectInWindow(rect) {
        const m = DockAxis.stripMatrix(side, thickness)
        const xs = [m[0] * rect.x + m[1] * rect.y + m[2], m[0] * (rect.x + rect.width) + m[1] * (rect.y + rect.height) + m[2]]
        const ys = [m[3] * rect.x + m[4] * rect.y + m[5], m[3] * (rect.x + rect.width) + m[4] * (rect.y + rect.height) + m[5]]
        return Qt.rect(Math.min(xs[0], xs[1]), Math.min(ys[0], ys[1]), Math.abs(xs[1] - xs[0]), Math.abs(ys[1] - ys[0]))
    }

    function followDrag(windowX, windowY) {
        const onScreen = toScreen(windowX, windowY)
        dragScreenX = onScreen.x
        dragScreenY = onScreen.y
        const point = strip.mapFromItem(null, windowX, windowY)
        const alongX = point.x

        const dockTop = thickness - restingHeight
        // the foot of another screen is not the dock
        draggedOut = contentsLocked || point.y < dockTop - outDistanceInTiles * tileSize
            || (dragged.fromOutside && !ScreenPlace.holds(screen, screen.x + onScreen.x, screen.y + onScreen.y))

        // Count the other kept tiles whose middle is left of the pointer, as
        // they are shown: pushed apart by magnification. (Their resting
        // places put the gap, and the drop, tiles away from the pointer.)
        const wanted = entryText(dragged.listedAs)
        let before = 0
        for (let number = 0; number < places.length; number++) {
            const other = places[number]
            if (other.isSeparator || !other.kept || entryText(other.listedAs) === wanted) {
                continue
            }
            const resting = row.tiles[number]
            const shown = DockLayout.tileEdges(resting.left, resting.width, pushNow)
            if ((shown.left + shown.right) / 2 < alongX) {
                before += 1
            }
        }
        dragLanding = keptIndexAfterShown(before, wanted)
    }

    // Kept entries whose program is not installed have no tile, but stay in
    // keptGroups; the place after the `shownCount`-th shown tile, counted
    // there (without the dragged entry). Counting tiles alone put the drop a
    // tile to the left for every such entry before it.
    function keptIndexAfterShown(shownCount, wanted) {
        const shown = new Set(places.filter(place => place.kept && !place.isSeparator)
                                    .map(place => entryText(place.listedAs)))
        const kept = [].concat(...keptGroups).filter(entry => entryText(entry) !== wanted)
        if (shownCount === 0) {
            return 0
        }
        let seen = 0
        for (let index = 0; index < kept.length; index++) {
            if (shown.has(entryText(kept[index]))) {
                seen += 1
                if (seen === shownCount) {
                    return index + 1
                }
            }
        }
        return kept.length
    }

    function giveUpDrag() {
        dragged = null
        draggedOut = false
    }

    // a kept tile one place on among those shown in its group, or to that end of it
    function moveKept(place, onward, whole) {
        if (contentsLocked || !place.kept || place.listedAs === undefined) {
            return
        }
        const wanted = entryText(place.listedAs)
        const shown = new Set(places.filter(other => other.kept && !other.isSeparator).map(other => entryText(other.listedAs)))
        choices.set("dock", "groups", keptGroups.map(group => {
            const seen = group.filter(entry => shown.has(entryText(entry)))
            const at = seen.findIndex(entry => entryText(entry) === wanted)
            const to = at < 0 ? -1 : DockKeys.movedTo(at, seen.length, onward, whole)
            if (to === at) {
                return group
            }
            const rest = group.filter(entry => entryText(entry) !== wanted)
            rest.splice(rest.findIndex(entry => entryText(entry) === entryText(seen[to])) + (to > at ? 1 : 0), 0, place.listedAs)
            return rest
        }))
    }

    // what a tile stands for on the disk, "" for nothing
    function fileOfPlace(place) {
        if (place.custom?.folder !== undefined) {
            return folderPath(place.custom)
        }
        const last = (place.custom?.command ?? []).slice(-1)[0] ?? ""
        return last.startsWith("/") ? last
            : place.entry && place.window === null ? heldOver.programs.fileOf(place.entry.id) : ""
    }

    // dragged with super held a tile stays and its real file goes along instead
    Item {
        id: carrier
        property string path: ""
        property string picture: ""
        function take(place, tile) {
            picture = tile.iconSource
            path = dock.fileOfPlace(place)
        }
        Drag.active: path !== ""
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction | Qt.LinkAction
        Drag.mimeData: ({
            "text/uri-list": "file://" + path.split("/").map(encodeURIComponent).join("/") + "\r\n",
            [DroppedFiles.dockTile]: path
        })
        Drag.imageSource: picture
        readonly property real side: dock.tileSize - 2 * dock.tileMargin
        Drag.imageSourceSize: Qt.size(side * Screen.devicePixelRatio, side * Screen.devicePixelRatio)
        Drag.hotSpot: Qt.point(side / 2, side / 2)
        Drag.onDragFinished: path = ""
    }

    // --- Files held over the dock (DockHeld) -----------------------------------------

    // the empty tile that holds the gap open where files would be kept
    readonly property var parting: ({ parting: true })
    readonly property bool parted: dragged?.listedAs === parting

    // the kept entries files go among, those with no tile too
    function fileSide() {
        return keptGroups.length > 1 ? keptGroups[keptGroups.length - 1] : []
    }

    // opens the gap after this many of the file side's tiles
    function part(tilesBefore) {
        const shown = new Set(places.filter(place => place.kept).map(place => entryText(place.listedAs)))
        const side = fileSide()
        let landing = 0
        let seen = 0
        while (seen < tilesBefore && landing < side.length) {
            seen += shown.has(entryText(side[landing])) ? 1 : 0
            landing += 1
        }
        dragLanding = landing
        if (!parted) {
            dragged = { listedAs: parting, iconSource: "", fromOutside: true, held: true }
        }
    }

    function closeGap() {
        if (dragged?.held ?? false) {
            giveUpDrag()
        }
    }

    // a launcher held over the dock is its program, and the row parts where that goes
    function holdProgram(id, windowX, windowY) {
        if (dragged?.program !== id) {
            dragged = { listedAs: asShellTile(id), iconSource: "", program: id, fromOutside: true, held: true }
        }
        followDrag(windowX, windowY)
    }

    // keeps files and addresses where the gap is, false when all of them are kept already
    function keepHeld(items) {
        const fresh = items.files.map(path => droppedEntry(path)).concat(items.links.map(link => linkEntry(link)))
            .filter(entry => !keeps(entry))
        const gap = entryText(parting)
        const groups = shownGroups.map(
            group => [].concat(...group.map(entry => entryText(entry) === gap ? fresh : [entry])))
        giveUpDrag()
        if (fresh.length > 0) {
            choices.set("dock", "groups", groups)
        }
        return fresh.length > 0
    }

    function folderPath(folder) {
        return folders.expandedPath(folder.folder)
    }

    // moves, copies or links files into a folder by the keys held, and says which for the source
    function dropInto(folder, files, drop, held) {
        const action = DroppedFiles.isDockTile(drop) ? "link"
            : DockDrop.allowedAction(DockDrop.folderAction(held), (drop.supportedActions & Qt.MoveAction) !== 0)
        Quickshell.execDetached((config.drop_into_command ?? ["mavernix-file-action", "drop-into"])
            .concat([folder, action], files))
        return action === "link" ? Qt.LinkAction : action === "copy" ? Qt.CopyAction : Qt.MoveAction
    }

    function openWith(entry, commands) {
        StartProgram.run(Quickshell, entry, commands)
    }

    function openTrash() {
        Quickshell.execDetached(config.trash_command ?? ["gio", "open", "trash:///"])
    }

    // a folder opened by what is held over it, as a grid so that it can be let go inside
    property bool springing: false
    function opensStack(key) {
        return tiles.itemAt(places.findIndex(place => place.key === key))?.opensFolder ?? false
    }
    // a program shows its windows, or puts them away again by Space, and anything else acts as if clicked
    function springOpen(key, atOnce) {
        const index = places.findIndex(place => place.key === key)
        const tile = index >= 0 ? tiles.itemAt(index) : null
        if (tile === null) {
            return
        }
        const program = tile.running && places[index].window === null ? programOfTile(tile) : ""
        if (tile.opensFolder) {
            springing = true
            showFolder(index)
        } else if (program === "") {
            tile.activate()
        } else if (program !== windowsShownOf) {
            programWindowsWanted(programFor(program))
        } else if (atOnce) {
            programWindowsWanted(null)
        }
    }

    function endDrag() {
        if (dragged === null || dragged.listedAs === null || dragged.listedAs === undefined || parted) {
            giveUpDrag()
            return
        }
        const result = shownGroups
        const wasKept = keptGroups.some(group => group.some(
            entry => entryText(entry) === entryText(dragged.listedAs)))
        const out = draggedOut
        // Something from elsewhere let go away from the dock: nothing changes.
        if (out && dragged.fromOutside) {
            giveUpDrag()
            return
        }
        // Start the removal effect before the dragged icon goes, so that the
        // overlay's window is not taken away in between.
        if (out && wasKept) {
            dragOverlay.showRemoval(dragScreenX, dragScreenY)
            if (sounds !== null) {
                sounds.play("dock-item-remove")
            }
        }
        dragged = null
        draggedOut = false
        // A tile that was there only because its program runs changes nothing.
        if (out && !wasKept) {
            return
        }
        choices.set("dock", "groups", result)
    }

    DockDrag {
        id: dragOverlay
        screen: dock.screen
        looks: dock.looks
        themeDirectory: dock.themeDirectory
        iconSource: dock.dragged?.iconSource ?? ""
        badge: dock.badges[dock.dragged?.program] ?? ""
        iconSize: dock.tileSize - 2 * dock.tileMargin
        pointX: dock.dragScreenX
        pointY: dock.dragScreenY
    }

    // an icon picked up on another screen is seen on its way to the dock
    readonly property bool dragCrosses: dragged?.from !== undefined && dragged.from !== screen
    Variants {
        model: dock.dragCrosses ? Quickshell.screens.filter(one => one !== dock.screen) : []
        DockDrag {
            required property var modelData
            screen: modelData
            looks: dock.looks
            themeDirectory: dock.themeDirectory
            iconSource: dock.dragged?.iconSource ?? ""
            badge: dock.badges[dock.dragged?.program] ?? ""
            iconSize: dragOverlay.iconSize
            pointX: dock.screen.x + dock.dragScreenX - modelData.x
            pointY: dock.screen.y + dock.dragScreenY - modelData.y
        }
    }

    // a rescan swaps an overridden entry's object out row by row, following
    // the rows would drop its tile and grow a new one
    property var installed: []
    function readInstalled() {
        installed = DesktopEntries.applications.values
    }
    Connections {
        target: DesktopEntries
        function onApplicationsChanged() {
            dock.readInstalled()
            dock.readCounts()
        }
    }

    readonly property var livePlaces: {
        // `kept` tells a place kept in the dock from one there only while its
        // program runs; `listedAs` is how the groups name it.
        const groups = []
        const listed = []
        for (const ids of shownGroups) {
            const group = []
            for (const id of ids) {
                if (id === null || id === undefined) {
                    continue
                }
                // A table instead of an ID is a custom tile of the config's making.
                if (typeof id !== "string") {
                    group.push({ isSeparator: false, entry: null, window: null, isTrash: false,
                                 custom: id, kept: true, listedAs: id })
                    continue
                }
                const entry = installed.find(candidate => candidate.id === id)
                if (entry !== undefined) {
                    group.push({ isSeparator: false, entry: entry, window: null, isTrash: false,
                                 kept: true, listedAs: id })
                    listed.push(entry)
                }
            }
            groups.push(group)
        }
        if (groups.length === 0) {
            groups.push([])
        }

        // A running program without a desktop entry still gets a tile, by its
        // windows' app ID; it cannot be kept, having nothing to start again.
        groups[0].push(...DockLayout.runningPlaces(ToplevelManager.toplevels.values, listed,
                                                   WindowPrograms.entry, WindowPrograms.isPip))
        for (const id of Object.keys(launchingEntries)) {
            const entry = installed.find(candidate => candidate.id === id)
            if (entry !== undefined && !listed.includes(entry)) {
                groups[0].push({ isSeparator: false, entry: entry, window: null, isTrash: false,
                                 kept: false, listedAs: entry.id })
                listed.push(entry)
            }
        }

        // last_group_at_end: the config's last group stands with the minimised
        // windows and the trash.
        const endGroup = (config.last_group_at_end ?? false) && groups.length > 1 ? groups.pop() : []

        const result = []
        for (const group of groups) {
            if (group.length === 0) {
                continue
            }
            if (result.length > 0) {
                result.push({ isSeparator: true, entry: null, window: null, isTrash: false })
            }
            for (const place of group) {
                result.push(place)
            }
        }

        const lastGroup = endGroup
        // a minimised window gets a tile by the trash unless it folds into its program's icon
        if (!minimizeIntoAppIcon) {
            for (const window of minimizedWindows) {
                lastGroup.push(DockLayout.minimizedPlace(window,
                                                         WindowPrograms.entry(window.appId, window.title)))
            }
        }
        if (showsTrash) {
            lastGroup.push({ isSeparator: false, entry: null, window: null, isTrash: true })
        }
        if (lastGroup.length > 0 && result.length > 0) {
            result.push({ isSeparator: true, entry: null, window: null, isTrash: false })
        }
        // Each place gets a stable key, so that the model keeps a place's tile
        // when the row changes and only a really new place gets a new tile.
        const all = result.concat(lastGroup)
        let separatorCount = 0
        for (const place of all) {
            if (place.isSeparator) {
                place.key = "separator " + separatorCount
                separatorCount += 1
            } else if (place.isTrash) {
                place.key = "trash"
            } else if (place.window !== null) {
                place.key = "window " + windowNumber(place.window)
            } else {
                place.key = DockLayout.placeKey(place)
            }
        }
        return all
    }

    // the row as shown: the live places plus the place of an unkept program
    // or a closed minimised window while its tile shrinks away
    property var places: []
    readonly property int leaveMs: looks.tile_leave_ms ?? 0
    function showPlaces(next) {
        // an open menu stays with its place as the row changes under it
        const menuKey = places[menuIndex]?.key
        places = next
        menuIndex = next.findIndex(place => place.key === menuKey && !place.leaving)
        if (next.some(place => place.leaving)) {
            slotsRest = false
        }
    }
    onLivePlacesChanged: showPlaces(DockLayout.withLeaving(
        places, livePlaces, leaveMs > 0, ToplevelManager.toplevels.values))
    function dropLeft(key) {
        showPlaces(places.filter(place => place.key !== key))
    }

    readonly property int endGroupSize:
        (config.last_group_at_end ?? false) && keptGroups.length > 1
            ? keptGroups[keptGroups.length - 1].length : 0

    // Minimised windows in the order they were minimised, so that a new one
    // comes last, before the trash, where the minimise effect takes it. Those
    // already minimised when the shell starts keep the window list's order.
    readonly property var minimizedWindows: {
        const now = ToplevelManager.toplevels.values.filter(window => window.minimized && !hiding.windows.includes(window))
        return minimizeOrder.filter(window => now.includes(window))
            .concat(now.filter(window => !minimizeOrder.includes(window)))
    }
    // The order so far. Changed in place, so that it does not compute the row
    // again: the windows' own changes already do.
    readonly property var minimizeOrder: []
    function keepMinimizeOrder() {
        minimizeOrder.splice(0, minimizeOrder.length, ...minimizedWindows)
        forgetClosedWindows()
    }
    onMinimizedWindowsChanged: keepMinimizeOrder()
    Component.onCompleted: {
        shownScreen = wantedScreen
        readInstalled()
        keepMinimizeOrder()
        StartProgram.onStarted(launchListener)
        showPlaces(livePlaces)
    }

    // --- Minimised windows' pictures ---------------------------------------------
    // With dock.minimized.shows = "picture", a minimised window's tile shows a
    // small picture of the window, with its icon in the corner.

    readonly property var minimizedLooks: looks.minimized ?? ({})
    readonly property bool showsWindowPictures: (minimizedLooks.shows ?? "icon") === "picture"

    WindowPictures {
        id: windowPictures
        folder: Quickshell.env("XDG_RUNTIME_DIR") + "/mavernix/window-pictures"
        // Large enough for the largest icon in device pixels.
        side: Math.round(dock.drawnIconSize * (dock.screen?.devicePixelRatio ?? 1))
        badgeShare: dock.minimizedLooks.badge_share ?? 0
        // Taken once the minimise effect is over.
        delayMs: dock.settings.theme.animation?.minimize?.duration_ms ?? 0
    }

    // titles change while a window waits here, a tile named after one would grow in anew
    // a plain map pruned by hand since qt 6.12 can lose a weak one from its sweep and keep freed keys
    readonly property var windowNumbers: new Map()
    readonly property var nextWindowNumber: ({ value: 0 })
    function windowNumber(window) {
        if (!windowNumbers.has(window)) {
            nextWindowNumber.value += 1
            windowNumbers.set(window, nextWindowNumber.value)
        }
        return windowNumbers.get(window)
    }
    function forgetClosedWindows() {
        const open = ToplevelManager.toplevels.values
        for (const [window, number] of Array.from(windowNumbers)) {
            if (!open.includes(window)) {
                windowNumbers.delete(window)
                delete lastPictures[number]
            }
        }
    }

    // Tells apart windows with the same application and title.
    function sameNamedBefore(window) {
        const sameNamed = ToplevelManager.toplevels.values.filter(
            other => other.appId === window.appId && other.title === window.title)
        return Math.max(0, sameNamed.indexOf(window))
    }

    // a new title gets here before the native module knows it, the last picture stands in
    // by number since qt can free strings kept in a weak map while it marks
    readonly property var lastPictures: ({})
    function windowPicture(window, entry) {
        // Read so that bindings follow the pictures.
        windowPictures.revision
        const picture = windowPictures.tileFor(window.appId, window.title, sameNamedBefore(window),
                                               entry !== null ? themeIcons.nameFor(entry) : WindowPrograms.icon(window.appId, window.title))
        const number = windowNumber(window)
        if (picture !== "") {
            lastPictures[number] = picture
        }
        return lastPictures[number] ?? ""
    }
    // Brings a minimised window back. The native module switches to its
    // desktop first if needed and restores it when the slide is over.
    function bringBack(window) {
        const slideMs = ((settings.theme.animation ?? ({})).desktop_switch ?? ({})).duration_ms ?? 0
        // false: the compositor does not know the window.
        const taken = windowPictures.bringBack(window.appId, window.title, sameNamedBefore(window), slideMs)
        if (!taken) {
            window.minimized = false
            window.activate()
        }
    }

    function windowPictureComing(window) {
        windowPictures.revision
        return windowPictures.isComing(window.appId, window.title, sameNamedBefore(window))
    }

    // The theme's own picture for an icon name (dock.icons), else the icon
    // theme's, else the icon named `fallback` if one is given.
    function iconPicture(name, fallback) {
        const own = (looks.icons ?? ({}))[name]
        if (own !== undefined) {
            return "file://" + themeDirectory + "/" + own
        }
        return themeIcons.path(name, fallback)
    }

    // --- Things dropped onto the dock ----------------------------------------------
    // Dropped folders and files are kept in the dock's last group, beside the trash.

    FileKind {
        id: fileKinds
    }

    // The folders the dock's own menu (on the divider) offers to add: the
    // folder of all programs, then the home folder and its usual folders,
    // where the user's folder settings (user-dirs) put them and named as
    // they are there. Each with whether the dock already keeps it.
    readonly property var addableFolders: {
        const kept = [].concat(...keptGroups)
        const choices = [{ label: words.programs_folder ?? "Programs",
                           place: { name: words.programs_folder ?? "Programs", icon: "folder-applications",
                                    programs: true, view: "grid" } }]
        const home = Quickshell.env("HOME")
        const usual = [
            [StandardPaths.HomeLocation, "user-home"],
            [StandardPaths.DesktopLocation, "user-desktop"],
            [StandardPaths.DocumentsLocation, "folder-documents"],
            [StandardPaths.DownloadLocation, "folder-download"],
            [StandardPaths.PicturesLocation, "folder-pictures"],
            [StandardPaths.MusicLocation, "folder-music"],
        ]
        for (const [location, icon] of usual) {
            const path = decodeURIComponent(StandardPaths.writableLocation(location).toString().replace("file://", ""))
            // Left out: a folder that is not there, and one the user-dirs
            // leave at the home folder (not one of its own).
            if (path === "" || !fileKinds.isFolder(path)
                || (location !== StandardPaths.HomeLocation && path === home)) {
                continue
            }
            const place = droppedEntry(path)
            place.icon = icon
            if (location === StandardPaths.HomeLocation) {
                place.name = words.home_folder ?? "Home"
                place.folder = "~"
            }
            choices.push({ label: place.name, place: place })
        }
        if (shell?.clipboardHistory) {
            choices.push({ label: words.clipboard ?? "Clipboard", place: clipboardPlace })
        }
        for (const choice of choices) {
            choice.kept = kept.some(entry => typeof entry === "object"
                && (choice.place.clipboard ? folders.isClipboard(entry)
                    : choice.place.programs ? folders.isProgramFolder(entry)
                    : entry.folder !== undefined && entry.folder === choice.place.folder))
        }
        return choices
    }

    readonly property var clipboardPlace: ({ name: words.clipboard ?? "Clipboard", icon: "mavernix-clipboard", clipboard: true })

    // Puts a folder among the folders, beside the trash: into the last group,
    // which a dock of one group gets as a new one.
    function addFolder(place) {
        const groups = keptGroups.map(group => group.slice())
        // the clipboard goes right of the first tile, the file manager's place
        if (folders.isClipboard(place)) {
            if (groups.length === 0) {
                groups.push([])
            }
            groups[0].splice(Math.min(1, groups[0].length), 0, place)
            choices.set("dock", "groups", groups)
            return
        }
        if (groups.length < 2) {
            groups.push([])
        }
        groups[groups.length - 1].push(place)
        choices.set("dock", "groups", groups)
    }

    function droppedEntry(path) {
        const trimmed = path.endsWith("/") ? path.slice(0, -1) : path
        const name = trimmed.substring(trimmed.lastIndexOf("/") + 1)
        // Home paths are written with "~", as the config writes them.
        const home = Quickshell.env("HOME")
        const written = trimmed.startsWith(home + "/") ? "~" + trimmed.substring(home.length) : trimmed

        // A directory of desktop entries becomes the folder of all programs,
        // as the original's Applications folder does when dragged in.
        if (folders.isProgramDirectory(trimmed)) {
            return { name: words.programs_folder ?? "Programs", icon: "folder-applications",
                     programs: true, view: "grid" }
        }
        if (fileKinds.isFolder(trimmed)) {
            return { name: name, icon: "folder", folder: written,
                     view: config.new_folder_view ?? "grid", order: "name" }
        }
        const icons = fileKinds.iconsFor(trimmed)
        const icon = themeIcons.find(icons.icon) !== "" ? icons.icon : icons.genericIcon
        return { name: name, icon: icon,
                 command: (config.open_command ?? ["gio", "open"]).concat([trimmed]) }
    }

    function linkEntry(link) {
        return { name: link.title, icon: "text-html",
                 command: (config.open_command ?? ["gio", "open"]).concat([link.url]) }
    }

    // Empties the trash with [dock] trash_empty, asking first unless the user
    // turned that off (dock.confirm_empty_trash).
    function emptyTrash() {
        if (config.trash_empty === undefined || trashIsEmpty) {
            return
        }
        const asksFirst = choices.value("dock", "confirm_empty_trash") ?? true
        if (confirmDialog !== null && asksFirst) {
            confirmDialog.run(config.trash_empty)
        } else {
            Quickshell.execDetached(config.trash_empty.command)
        }
    }

    DockKeyboard {
        id: keyboard
        anchors.fill: parent
        focus: true
        dock: dock
    }
    // or the compositor would take Return for a terminal and Q for the window in front
    ShortcutPause {
        paused: keyboard.taken || folderOverlay.hasKeys
    }
    WlrLayershell.keyboardFocus: keyboard.keyboardFocus
    readonly property alias keyboardOn: keyboard.on
    function toggleKeyboard() {
        if (!keyboard.on) {
            reveal()
        }
        keyboard.toggle()
    }
    function leaveKeyboard() {
        keyboard.leave()
    }

    DockHeld {
        id: heldOver
        anchors.fill: parent
        dock: dock
        strip: strip
    }

    function overTrash(windowX, windowY) {
        const index = places.findIndex(place => place.isTrash)
        const tile = index >= 0 ? tileAt(index) : null
        if (tile === null) {
            return false
        }
        const along = strip.mapFromItem(null, windowX, windowY).x
        return along >= tile.x && along <= tile.x + tile.width
    }

    // Moves dropped files to the trash with [dock] trash_drop_command, which
    // gets the paths appended; does nothing without it.
    function trashDropped(paths) {
        const command = config.trash_drop_command ?? []
        if (command.length > 0 && paths.length > 0) {
            trashing.createObject(dock, { command: command.concat(paths) })
        }
    }
    // the dock sounds once the files are in the trash, as the mac dock does
    Component {
        id: trashing
        Process {
            running: true
            onExited: code => {
                if (code === 0 && dock.sounds !== null) {
                    dock.sounds.play("file-trash")
                }
                destroy()
            }
        }
    }

    // --- The trash ----------------------------------------------------------------
    readonly property bool showsTrash: config.trash ?? false
    // [dock] minimize_into_app_icon: minimised windows disappear into their
    // application's icon instead of becoming their own tile next to the trash.
    // Off by default, as on macOS ("Minimize windows into application icon").
    readonly property bool minimizeIntoAppIcon:
        choices?.value("dock", "minimize_into_app_icon") ?? (config.minimize_into_app_icon ?? false)

    readonly property string trashFolder:
        (Quickshell.env("XDG_DATA_HOME") || (Quickshell.env("HOME") + "/.local/share")) + "/Trash/files"
    FolderWatch {
        id: trashContents
        path: dock.trashFolder
    }
    readonly property bool trashIsEmpty: trashContents.empty
    onTrashIsEmptyChanged: {
        if (trashIsEmpty && settled && sounds !== null) {
            sounds.play("trash-empty")
        }
    }

    readonly property string trashPicture: {
        const looks = dock.looks.trash ?? {}
        const image = trashIsEmpty ? looks.empty_image : looks.full_image
        if (image !== undefined) {
            return "file://" + themeDirectory + "/" + image
        }
        return themeIcons.path(trashIsEmpty ? (looks.empty_icon ?? "user-trash")
                                                : (looks.full_icon ?? "user-trash-full"))
    }

    // an unkept program's slot opens and closes with its tile
    readonly property var placeWidths: places.map(
        place => place.isSeparator ? looks.separator.width : tileOf(place.key)?.slotShare ?? 1)
    readonly property real rowUnits: placeWidths.reduce((sum, width) => sum + width, 0)

    // --- Telling the compositor where windows minimise to ----------------------
    // The minimise effect needs each window's target rectangle on the dock: its
    // tile's icon, or for a window not minimised, where its new tile would appear.

    // The row with one more minimised window: its widths and the new tile's
    // index. A separator comes with it if the last group does not exist yet.
    readonly property var rowWithOneMore: {
        const widths = placeWidths.slice()
        const lastGroupExists = minimizedWindows.length > 0 && !minimizeIntoAppIcon || showsTrash || endGroupSize > 0
        const insertAt = showsTrash ? widths.length - 1 : widths.length
        if (!lastGroupExists && widths.length > 0) {
            widths.push(looks.separator.width)
            widths.push(1)
            return { widths: widths, newTile: widths.length - 1 }
        }
        widths.splice(insertAt, 0, 1)
        return { widths: widths, newTile: insertAt }
    }

    function iconRectangle(restingTile) {
        const left = Math.floor(restingTile.left + 0.5)
        const size = Math.floor(restingTile.width + 0.5) - 2 * tileMargin
        return stripRectInWindow(Qt.rect(left + tileMargin, fromBottom(base, size), size, size))
    }

    function tellWindowPlaces() {
        const units = rowWithOneMore.widths.reduce((sum, width) => sum + width, 0)
        const futureTileSize = DockLayout.fittingTileSize(looks, wantedTileSize, units, alongLength)
        const futureRow = DockLayout.row(looks, rowWithOneMore.widths, futureTileSize, alongLength, pinning)
        const futureTile = futureRow.tiles[rowWithOneMore.newTile]

        const told = new Map()
        for (const window of ToplevelManager.toplevels.values) {
            let tile = undefined
            if (minimizeIntoAppIcon) {
                // The compositor reads the minimize hint the moment the Genie
                // animation fires — before QML reacts to window.minimized
                // changing. So the hint must be pre-set to the app's icon for
                // every window, not only after it is already minimised.
                const appEntry = WindowPrograms.entry(window.appId, window.title)
                const appIndex = places.findIndex(place =>
                    !place.isSeparator && !place.isTrash && place.window === null &&
                    ((appEntry !== null && place.entry === appEntry) ||
                     (appEntry === null && (window.appId !== "" && !WindowPrograms.isPip(window.appId, window.title)
                                            ? (place.appId ?? "") === window.appId
                                            : window.title !== "" && (place.windowTitle ?? "") === window.title))))
                if (appIndex >= 0) {
                    tile = row.tiles[appIndex]
                }
            }
            if (tile === undefined) {
                const index = places.findIndex(place => place.window === window)
                tile = index >= 0 ? row.tiles[index] : futureTile
            }
            if (tile === undefined) {
                continue
            }
            // Before the dock has its width a tile can be narrower than its margins.
            // A negative rectangle is a protocol error and the compositor disconnects
            // the shell, so it is skipped; the row changes again once the width is known.
            const rectangle = iconRectangle(tile)
            if (rectangle.width <= 0 || rectangle.height <= 0) {
                continue
            }
            const place = { x: rectangle.x, y: rectangle.y, width: rectangle.width, height: rectangle.height,
                            screen: screen?.name ?? "" }
            const last = toldPlaces.get(window)
            if (last === undefined || last.x !== place.x || last.y !== place.y || last.screen !== place.screen
                    || last.width !== place.width || last.height !== place.height) {
                window.setRectangle(dock, rectangle)
            }
            told.set(window, place)
        }
        toldPlaces = told
    }

    // the place each window was last told, so a row change that moves no tile sends nothing
    property var toldPlaces: new Map()

    readonly property int windowCount: ToplevelManager.toplevels.values.length
    // Later, not at once, for two reasons:
    // - At once, rowWithOneMore can still be the old row's: QML may tell `row`
    //   of a change before it tells rowWithOneMore. A window minimised or
    //   brought back then gave the others a place half a tile off, and the
    //   minimise effect missed the new tile.
    // - When a window closes, Quickshell (0.3.2) lets go of its handle first,
    //   then says so and clears the active window, and only then takes it off
    //   its list. A row changed meanwhile would hand the closing window a
    //   rectangle, and that crashes the shell.
    // Later, everything has settled. callLater also folds many changes into one call.
    onRowChanged: Qt.callLater(dock.tellWindowPlaces)
    onWindowCountChanged: Qt.callLater(dock.tellWindowPlaces)
    onMinimizeIntoAppIconChanged: Qt.callLater(dock.tellWindowPlaces)

    // --- Sizes ------------------------------------------------------------------

    readonly property int tileMargin: looks.tile_margin

    // The icon size: the user's (from dragging a separator), else the config's
    // or theme's. draggedIconSize is the size during such a drag, 0 otherwise.
    property real draggedIconSize: 0
    readonly property var sizeWishes: {
        const chosen = draggedIconSize > 0 ? draggedIconSize : choices.value("dock", "icon_size")
        return chosen !== undefined ? { icon_size: chosen } : {}
    }
    readonly property real smallestIconSize: looks.smallest_icon_size ?? 16
    readonly property real largestIconSize: looks.largest_icon_size

    function resizeTo(iconSize) {
        if (draggedIconSize === 0) {
            heldRestingHeight = restingHeight
        }
        draggedIconSize = Math.max(smallestIconSize, Math.min(largestIconSize, Math.round(iconSize)))
    }
    function endResize() {
        if (draggedIconSize > 0) {
            choices.set("dock", "icon_size", draggedIconSize)
            draggedIconSize = 0
        }
    }

    readonly property real wantedTileSize:
        DockLayout.iconSize(looks, sizeWishes, screen?.height ?? 0) + 2 * tileMargin
    readonly property real tileSize:
        DockLayout.fittingTileSize(looks, wantedTileSize, rowUnits, sideways ? alongLength : screen?.width ?? width)

    // Space between the screen's edge and the line the tiles stand on.
    readonly property int base: DockLayout.sized(looks.base, tileSize)
    readonly property int shelfHeight:
        Math.trunc(base + looks.shelf.height_above_base[0] * tileSize + looks.shelf.height_above_base[1])
    readonly property bool shelfIsSlab: looks.shelf.shape === "slab"

    // --- Magnification ----------------------------------------------------------

    readonly property bool magnificationWanted: choices.value("dock", "magnification") ?? false
    // Control and Shift held over the dock turn it the other way
    readonly property bool magnificationTurned: pointerInside && (heldOver.keys.ctrl ?? false) && (heldOver.keys.shift ?? false)
        && !(heldOver.keys.super ?? false) && !(heldOver.keys.alt ?? false)
    readonly property bool magnifies: magnificationWanted !== magnificationTurned && largestTileSize > tileSize
    readonly property real largestTileSize:
        (choices.value("dock", "largest_icon_size") ?? looks.largest_icon_size) + 2 * tileMargin
    // magnification may reach past the theme's largest size and pictures are read once
    readonly property real drawnIconSize: Math.max(largestIconSize, largestTileSize - 2 * tileMargin)

    // 0 to 1. Ramps over a + b * ln(1 + change / 2) ms, with [a, b] the theme's
    // magnification_ramp_ms and change the pointed tile's size change in px.
    property real magnificationRamp: 0
    readonly property real magnificationTarget:
        (magnifies && draggedIconSize === 0 && (pointerInside || menuHoldsPointer || keyboard.on)) ? 1 : 0
    onMagnificationTargetChanged: {
        const sizeNow = tileSize + (largestTileSize - tileSize) * magnificationRamp
        const sizeThen = tileSize + (largestTileSize - tileSize) * magnificationTarget
        const timing = looks.magnification_ramp_ms
        rampAnimation.duration = Math.floor(timing[0] + timing[1] * Math.log(1 + 0.5 * Math.abs(sizeThen - sizeNow)))
        rampAnimation.to = magnificationTarget
        rampAnimation.restart()
    }
    NumberAnimation {
        id: rampAnimation
        target: dock
        property: "magnificationRamp"
        easing.type: Easing.InOutSine
    }

    // --- The row ------------------------------------------------------------------
    // `row` is where tiles rest; what is shown slides there when the row
    // changes, and magnification pushes tiles apart around the pointer.

    readonly property var row: DockLayout.row(looks, placeWidths, tileSize, alongLength, pinning)

    readonly property var pushNow: DockLayout.pushNow(
        looks, tileSize, row.start, row.end,
        pointerAlongDock, (largestTileSize - tileSize) * magnificationRamp)

    // Nothing slides while the dock is first being put together.
    property bool settled: false
    Timer {
        interval: 1000
        running: true
        onTriggered: dock.settled = true
    }

    // ...nor while resized by hand: sizes and places change together at every
    // step, and sliding places would lag behind the sizes.
    readonly property bool slides: settled && draggedIconSize === 0 && slotsRest && !changingScreen // or the row drifts in

    // ...nor while a slot narrows or widens: its neighbours keep to its edge
    // rest comes back a moment later, once the row is whole again
    property bool slotsRest: true
    readonly property bool slotsMove: placeWidths.some(
        (width, index) => width < 1 && !(places[index]?.isSeparator ?? true))
    onSlotsMoveChanged: {
        if (slotsMove) {
            slotsRest = false
        } else {
            Qt.callLater(() => slotsRest = !slotsMove)
        }
    }

    component Slide: NumberAnimation {
        duration: dock.looks.tile_slide_ms
        easing.type: Easing.InOutSine
    }

    property real shownRowStart: row.start
    property real shownRowEnd: row.end
    Behavior on shownRowStart {
        enabled: dock.slides
        Slide {}
    }
    Behavior on shownRowEnd {
        enabled: dock.slides
        Slide {}
    }

    readonly property var shelfEdges:
        DockLayout.shelfEdges(looks, tileSize, shownRowStart, shownRowEnd, pushNow)

    // The model holds the places' keys, not the places: it matches entries by
    // identity, and every row change makes all places anew, which would hand
    // tiles the wrong contents. A tile looks its place up by key (placeOf).
    ScriptModel {
        id: placeModel
        values: dock.places.map(place => place.key)
    }
    readonly property var placesByKey: {
        const byKey = {}
        for (const place of places) {
            byKey[place.key] = place
        }
        return byKey
    }
    readonly property var noPlace: ({ isSeparator: true, entry: null, window: null, isTrash: false })
    function placeOf(key) {
        return placesByKey[key] ?? noPlace
    }

    // The tile at a place, for the other layers. Through tilesRevision they ask
    // again whenever a tile comes or goes: a layer's item may be made first.
    property int tilesRevision: 0
    function tileAt(index) {
        tilesRevision
        return tiles.itemAt(index)
    }
    // The same by key, which a layer's item keeps when the row is reordered.
    // By index it would ask while the tiles are still in their old order, as
    // the layers hear of the move first, and would keep the wrong tile.
    function tileOf(key) {
        tilesRevision
        for (let number = 0; number < tiles.count; number++) {
            const tile = tiles.itemAt(number)
            if (tile !== null && tile.modelData === key) {
                return tile
            }
        }
        return null
    }

    // --- The window ---------------------------------------------------------------

    readonly property var edges: DockAxis.anchors(side)
    anchors {
        left: dock.edges.left
        right: dock.edges.right
        top: dock.edges.top
        bottom: dock.edges.bottom
    }
    // how far the dock runs along its edge, and how deep the strip is across it
    readonly property real alongLength: sideways ? height : width
    readonly property real thickness: roomBase + tallestTile + bounceRoom + labelRoom + looks.headroom

    // Always as high as the tallest tile at the top of its bounce, so resizing
    // by hand never resizes the window: that made the drag uneven, as shell and
    // compositor briefly disagree about the window's top. The window is clear
    // and only the mask takes the pointer, so the spare height costs nothing.
    readonly property real tallestTile: largestIconSize + 2 * tileMargin
    readonly property real bounceRoom: Math.max(DockLayout.sized(looks.launch_bounce.height, tallestTile),
                                                DockLayout.sized(attentionHeight, tallestTile)) + 1
    // a side dock's name shows beside the tile, as wide as the longest name may be
    readonly property real labelRoom: looks.label === undefined ? 0
        : sideways ? looks.label.gap + labelMostWidth
        : looks.label.gap + looks.label.pointer_height + looks.label.height
    readonly property real labelMostWidth: looks.label?.most_width ?? 320
    // The base line rises a little with tile size; the largest tile's is taken.
    readonly property real roomBase: DockLayout.sized(looks.base, tallestTile)
    implicitHeight: sideways ? 0 : thickness
    implicitWidth: sideways ? thickness : 0

    // Windows keep clear of the resting dock only, and during a resize by
    // hand they keep the height from its start.
    readonly property real restingHeight: base + tileSize + looks.headroom
    property real heldRestingHeight: 0
    // a side dock never slides to another screen and keeps its own room
    // a bottom dock's is in DockRoom, which it must not stand above, only above a menu bar there
    exclusiveZone: !sideways ? -1 : hidesItself ? 0 : (draggedIconSize > 0 ? heldRestingHeight : restingHeight)
    margins.bottom: sideways ? 0 : barBelow

    // --- Hiding ----------------------------------------------------------------------
    // With [dock] autohide the dock sinks below the screen's edge until the pointer
    // reaches it; waits and motion are the theme's [animation.dock_hide].

    readonly property bool hidesItself: choices.value("dock", "autohide") ?? false
    // the user's wait goes before the theme's, and their pace stretches its slide
    readonly property var hideMotion: {
        const motion = (settings.theme.animation ?? ({})).dock_hide ?? ({})
        return Object.assign({}, motion, {
            show_delay_ms: choices.value("dock", "autohide_delay_ms") ?? motion.show_delay_ms ?? 0,
            duration_ms: Math.round((motion.duration_ms ?? 0) * (choices.value("dock", "autohide_time") ?? 1))
        })
    }
    // What keeps the dock in view: the pointer, a menu or folder, a drag, a
    // resize, or the shell raising it.
    readonly property bool keptInView: !hidesItself || pointerInside || atScreenEdge.hovered
        || menuIndex >= 0 || folderIndex >= 0 || dragged !== null || draggedIconSize > 0 || raised || keyboard.on
    property bool inView: true
    onKeptInViewChanged: {
        comingOrGoing.interval = keptInView ? (hideMotion.show_delay_ms ?? 0) : (hideMotion.hide_delay_ms ?? 0)
        comingOrGoing.restart()
    }
    Timer {
        id: comingOrGoing
        onTriggered: dock.inView = dock.keptInView
    }
    // 0 in view, 1 out of sight.
    property real hidSunk: inView ? 0 : 1
    // 1 while waiting below the edge during login choreography, 0 once up
    property real entrySunk: 0
    readonly property real sunk: Math.max(hidSunk, switchSunk, revealSunk, entrySunk)
    Behavior on hidSunk {
        NumberAnimation {
            duration: dock.hideMotion.duration_ms ?? 0
            easing.type: ThemeValues.easing(dock.hideMotion.curve ?? "ease-in-out")
        }
    }
    // The contents move past the edge, not the window: moving the window by a negative
    // margin goes through the compositor at every step and comes out jerky.
    readonly property real sunkBy: sunk * restingHeight
    Binding {
        target: dock.contentItem
        property: "y"
        value: dock.side === "bottom" ? dock.sunkBy : 0
    }
    Binding {
        target: dock.contentItem
        property: "x"
        value: dock.side === "left" ? -dock.sunkBy : dock.side === "right" ? dock.sunkBy : 0
    }

    Item {
        id: screenEdge
        readonly property real rows: 2
        readonly property rect place: dock.stripRectInWindow(Qt.rect(0, dock.thickness - rows, dock.alongLength, rows))
        x: place.x - dock.contentItem.x
        y: place.y - dock.contentItem.y
        width: place.width
        height: place.height

        HoverHandler {
            id: atScreenEdge
        }
    }

    // The window spans the screen's width but is clear; only the shelf and icons
    // take the pointer, so whatever is behind the room above stays in reach.
    color: "transparent"
    // A sunk dock takes the pointer only on the screen's last rows.
    mask: Region {
        item: dock.sunk > 0 ? screenEdge : pointerInWindow
    }
    // the pointer's area as the window sees it, the strip being turned on a side dock
    Item {
        id: pointerInWindow
        readonly property rect place: dock.stripRectInWindow(
            Qt.rect(pointerArea.x, pointerArea.y, pointerArea.width, pointerArea.height))
        x: place.x
        y: place.y
        width: place.width
        height: place.height
    }

    // The pointer along the dock in strip coordinates, not the watching item's: that item
    // moves with the shelf's end as icons grow.
    readonly property real pointerX:
        DockAxis.toStrip(side, thickness, pointer.point.scenePosition.x - contentItem.x,
                         pointer.point.scenePosition.y - contentItem.y).x
    // it swells as it rises, one motion as on OS X 10.9, but not before or it comes up swollen
    readonly property bool pointerInside: pointer.hovered && (!changingScreen || switchStep === "rise")

    // What a tile opens is got ready only once the pointer rests on it, not
    // as the pointer passes over it: getting the application grid or a
    // folder's window ready holds up the dock's frames, which showed as
    // magnification stuttering past Launchpad and folders.
    Timer {
        id: pointerRests
        interval: 100
        onTriggered: {
            if (dock.labelledTile?.hovered ?? false) {
                dock.labelledTile.getReady()
            }
        }
    }
    onPointerXChanged: pointerRests.restart()

    // While a menu is open the pointer's place is held (heldPointer, -1 for none),
    // so an enlarged icon does not shrink away from under its menu.
    property real heldPointer: -1
    readonly property bool menuHoldsPointer: (menuIndex >= 0 || folderIndex >= 0) && heldPointer >= 0
    readonly property real pointerAlongDock: menuHoldsPointer ? heldPointer : keyboard.on ? keyboardAlongDock : pointerX
    // the middle of the keyboard's tile at rest, to which the swelling glides
    property real keyboardAlongDock: {
        const resting = row.tiles[places.findIndex(place => place.key === keyboard.at)]
        return resting === undefined ? 0 : resting.left + resting.width / 2
    }
    Behavior on keyboardAlongDock {
        enabled: keyboard.on && dock.magnificationRamp > 0
        NumberAnimation { duration: 120; easing.type: Easing.InOutSine }
    }

    function fromBottom(bottom, itemHeight) {
        return thickness - bottom - itemHeight
    }

    // how far down the window the middle of a tile's icon is
    function iconMiddle(tile) {
        return fromBottom(base + (tile?.lift ?? 0) + (tile?.iconSize ?? 0) / 2, 0)
    }

    // the glass on its own surface, with blur and native reflections there
    // and the icon, shadow and icon reflection layers above it
    PanelWindow {
        id: glassWindow
        // not the dock's own screen, which changes first when both are handed over
        screen: dock.shownScreen
        anchors {
            left: dock.edges.left
            right: dock.edges.right
            top: dock.edges.top
            bottom: dock.edges.bottom
        }
        implicitHeight: dock.implicitHeight
        implicitWidth: dock.implicitWidth
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "mavernix-dock-shelf"
        WlrLayershell.layer: WlrLayer.Overlay
        color: "transparent"
        mask: Region {}
        // with the dock, under a fullscreen window unless the dock is raised above it
        visible: dock.visible && dock.glassApart && dock.inOverlay && glassKeepShown.canShow
        KeepShown { id: glassKeepShown; target: glassWindow }
        Binding {
            target: glassWindow.contentItem
            property: "y"
            value: dock.contentItem.y
        }
        Binding {
            target: glassWindow.contentItem
            property: "x"
            value: dock.contentItem.x
        }

        // turned onto the dock's side as the dock's own strip is
        Item {
            width: dock.alongLength
            height: dock.thickness
            // this window goes behind the menu bar, the dock's own ends at it
            // on the bottom by its own height: the dock's is not there yet while both are being made
            y: glassWindow.height - dock.barBelow - (dock.sideways ? dock.height : height)
            transform: Matrix4x4 {
                matrix: Qt.matrix4x4(DockAxis.matrix4(DockAxis.stripMatrix(dock.side, dock.thickness)))
            }

            // only the part behind the glass, as the blur under this surface
            // would smear the desktop around a shadow above the shelf
            DockIconShadows {
                owner: dock
                places: dock.sideways ? null : placeModel
                icons: themeIcons
                clip: true
                width: parent.width
                height: dock.shelfHeight
                y: parent.height - height
                edge: height
            }

            Loader {
                x: dock.shelfEdges.left
                width: dock.shelfEdges.right - dock.shelfEdges.left
                height: dock.shelfHeight
                y: parent.height - height
                opacity: shelf.opacity
                active: dock.glassApart
                sourceComponent: shelf.sourceComponent
            }
        }
    }

    // every layer as on a bottom dock, turned onto the dock's side
    Item {
        id: strip
        width: dock.alongLength
        height: dock.thickness
        transform: Matrix4x4 {
            matrix: Qt.matrix4x4(DockAxis.matrix4(DockAxis.stripMatrix(dock.side, dock.thickness)))
        }

        Item {
            id: pointerArea
            x: dock.shelfEdges.left
            width: dock.shelfEdges.right - dock.shelfEdges.left
            height: dock.restingHeight + (dock.largestTileSize - dock.tileSize) * dock.magnificationRamp
            y: parent.height - height
            // Above the tiles so it always hears the pointer; presses still reach them.
            z: 1

            HoverHandler {
                id: pointer
            }

            // Follows and ends a tile's drag. The tile cannot: a non-running program's
            // tile pulled out of the dock loses its place and is destroyed while the
            // button is still held. This only watches; the press still goes to the tile.
            PointHandler {
                id: dragEnd
                acceptedButtons: Qt.LeftButton
                onPointChanged: {
                    if (active && dock.dragged !== null && !dock.dragged.fromOutside) {
                        dock.followDrag(point.scenePosition.x, point.scenePosition.y)
                    }
                }
                onActiveChanged: {
                    if (!active) {
                        dock.endDrag()
                    }
                }
            }
        }

        // --- Layers, from the lowest to the highest -----------------------------------

        DockIconShadows {
            owner: dock
            // a side dock casts only its own shadow, at the strength the user picks
            places: dock.sideways && !dock.sideIconShadow ? null : placeModel
            icons: themeIcons
            strength: dock.sideways ? dock.sideIconShadowStrength : 1
            // a bottom dock's glass with a surface of its own has the part behind it there
            readonly property bool split: dock.glassApart && !dock.sideways
            clip: split
            width: parent.width
            height: parent.height - (split ? dock.shelfHeight : 0)
            edge: parent.height
        }

        Loader {
            id: shelf
            visible: !dock.glassApart
            // a side dock's icon shadows lie on its glass, a bottom dock's show through it
            z: dock.sideways ? -1 : 0
            // The shelf's finish is independent of the menu bar's translucency.
            opacity: dock.blurredGlass ? Math.max(0, Math.min(1, dock.choices.value("blur", "dock_opacity")
                        ?? dock.settings.theme.blur?.dock_opacity ?? 1)) : 1
            x: dock.shelfEdges.left
            width: dock.shelfEdges.right - dock.shelfEdges.left
            height: dock.shelfHeight
            y: dock.fromBottom(0, height)
            sourceComponent: dock.sideways && dock.looks.shelf.shape === "side_glass" ? sideShelf
                : dock.shelfIsSlab ? slabShelf : boxShelf
        }

        Component {
            id: sideShelf
            DockUpright {
                side: dock.side
                SideShelf {
                    width: parent.width
                    height: parent.height
                    looks: dock.looks.shelf
                    mirrored: dock.side === "right"
                }
            }
        }

        Component {
            id: slabShelf
            SlabShelf {
                looks: Object.assign({}, dock.looks.shelf, {
                    back_outline: dock.choices.value("dock", "rear_outline") ?? dock.looks.shelf.back_outline ?? true
                })
            }
        }

        Component {
            id: boxShelf
            Item {
                readonly property bool flatBottom: dock.looks.shelf.flat_bottom ?? false
                clip: flatBottom
                Fill {
                    anchors.fill: parent
                    anchors.bottomMargin: flatBottom ? -(dock.looks.shelf.background?.radius ?? 0) : 0
                    fill: dock.looks.shelf.background
                    themeDirectory: dock.themeDirectory
                }
            }
        }

        Repeater {
            model: placeModel
            Item {
                id: separator
                required property int index
                required property string modelData
                readonly property var place: dock.placeOf(modelData)
                readonly property var tile: dock.tileOf(modelData)
                readonly property var looks: dock.looks.separator

                visible: place.isSeparator
                // A separator is the dock's handle: dragging it resizes the icons; a
                // secondary press opens the dock's menu.
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    // the pointer shows it drags away from the edge and back
                    // as over the divider on a Mac
                    hoverEnabled: true
                    cursorShape: dock.sizeLocked ? Qt.ArrowCursor : dock.sideways ? Qt.SizeHorCursor : Qt.SizeVerCursor

                    property real heightAtPress: 0
                    property real iconSizeAtPress: 0
                    function heightAboveBottom(mouse) {
                        return dock.thickness - mapToItem(strip, mouse.x, mouse.y).y
                    }

                    // pressed with Shift it carries the dock to another edge, Option resizes in steps
                    property bool carries: false
                    function carryTo(mouse) {
                        const inWindow = mapToItem(null, mouse.x, mouse.y)
                        const at = dock.toScreen(inWindow.x, inWindow.y)
                        const edge = DockKeys.edgeAt(at.x, at.y, dock.screen.width, dock.screen.height)
                        if (edge !== "" && edge !== dock.side && !dock.positionLocked) {
                            dock.choices.set("dock", "position", edge)
                        }
                    }

                    onPressed: mouse => {
                        if (mouse.button === Qt.LeftButton) {
                            carries = heldOver.keys.shift ?? false
                            heightAtPress = heightAboveBottom(mouse)
                            iconSizeAtPress = dock.tileSize - 2 * dock.tileMargin
                        }
                    }
                    onPositionChanged: mouse => {
                        if (!(pressedButtons & Qt.LeftButton)) {
                            return
                        }
                        if (carries) {
                            carryTo(mouse)
                        } else if (!dock.sizeLocked) {
                            const size = iconSizeAtPress + heightAboveBottom(mouse) - heightAtPress
                            dock.resizeTo((heldOver.keys.alt ?? false) ? DockKeys.stepped(size) : size)
                        }
                    }
                    onReleased: dock.endResize()
                    onCanceled: dock.endResize()
                    onClicked: mouse => {
                        if (mouse.button === Qt.RightButton) {
                            dock.openMenu(separator.index)
                        }
                    }
                }
                height: dock.shelfHeight - looks.bottom - looks.top_gap
                width: tile?.width ?? 0
                x: tile ? Math.floor(tile.x + tile.width / 2 + 0.5) - width / 2 : 0
                y: dock.fromBottom(looks.bottom, height)

                DockUpright {
                    anchors.fill: parent
                    side: dock.side
                    // a side dock's line keeps its size, cut to the glass
                    clip: separator.looks.unscaled ?? false
                    Image {
                        id: separatorPicture
                        width: parent.width
                        height: parent.height
                        visible: separator.looks.image !== undefined
                        source: visible ? "file://" + dock.themeDirectory + "/" + separator.looks.image : ""
                        fillMode: (separator.looks.unscaled ?? false) ? Image.Pad : Image.PreserveAspectFit
                    }
                    Rectangle {
                        visible: separatorPicture.status === Image.Error && dock.sideways
                        anchors.centerIn: parent
                        width: parent.width
                        height: 1
                        color: "#24000000"
                    }
                }

                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: separator.looks.color !== undefined
                    width: separator.looks.line_width ?? 1
                    height: parent.height
                    color: ThemeValues.color(separator.looks.color)
                }
            }
        }

        // Reflections in the shelf, cut off before its front face.
        Item {
            id: reflections
            readonly property var looks: dock.looks.reflection
            visible: looks !== undefined && !dock.sideways
            clip: true
            x: 0
            width: parent.width
            height: dock.shelfHeight - (looks?.clip_bottom ?? 0)
            y: dock.fromBottom(looks?.clip_bottom ?? 0, height)

            Repeater {
                model: reflections.visible ? placeModel : null
                DockIconEffect {
                    drawnWidth: dock.drawnIconSize
                    required property int index
                    required property string modelData
                    readonly property var place: dock.placeOf(modelData)
                    readonly property var tile: dock.tileOf(modelData)

                    visible: !place.isSeparator
                    iconSource: tile?.iconSource ?? ""
                    stackEntries: tile?.shownStackEntries ?? []
                    icons: themeIcons
                    previewFrame: dock.previewFrame
                    upsideDown: true
                    blurRadius: reflections.looks.blur * width
                    contrast: reflections.looks.contrast
                    brightness: reflections.looks.brightness
                    opacity: reflections.looks.opacity * (tile?.shownShare ?? 1)

                    x: tile?.iconX ?? 0
                    iconScale: tile?.iconScale ?? 1
                    iconMiddle: dock.iconMiddle(tile) - reflections.y
                    width: tile?.iconSize ?? 0
                    // Its top edge starts a little above the icon's lower edge,
                    // hidden behind the icon, and it moves down as the icon rises.
                    readonly property real topAboveScreenEdge:
                        dock.base + reflections.looks.overlap - (tile?.lift ?? 0)
                    y: reflections.height + reflections.looks.clip_bottom - topAboveScreenEdge
                }
            }
        }

        Repeater {
            model: dock.looks.floor_shadow !== undefined && !dock.sideways ? placeModel : null
            DockIconEffect {
                drawnWidth: dock.drawnIconSize
                required property int index
                required property string modelData
                readonly property var place: dock.placeOf(modelData)
                readonly property var tile: dock.tileOf(modelData)
                readonly property real iconSize: tile?.iconSize ?? 0

                visible: !place.isSeparator
                iconSource: tile?.iconSource ?? ""
                stackEntries: tile?.shownStackEntries ?? []
                icons: themeIcons
                previewFrame: dock.previewFrame
                tint: dock.looks.floor_shadow.color
                opacity: tile?.shownShare ?? 1
                blurRadius: dock.looks.floor_shadow.blur * iconSize

                x: tile?.iconX ?? 0
                iconScale: tile?.iconScale ?? 1
                iconMiddle: dock.iconMiddle(tile)
                width: iconSize
                // The documented value where a theme leaves it out.
                heightShare: dock.looks.floor_shadow.height ?? 0.5
                // centred a quarter of the icon's height above its lower edge, in a bounce too
                y: dock.fromBottom(dock.base + (tile?.lift ?? 0) + iconSize / 4 - height / 2, height)
            }
        }

        // Lights under running programs; a theme may give a smaller one for small tiles.
        Repeater {
            model: placeModel
            DockUpright {
                id: lamp
                side: dock.side
                required property int index
                required property string modelData
                readonly property var place: dock.placeOf(modelData)
                readonly property var tile: dock.tileOf(modelData)
                readonly property var looks: dock.looks.indicator
                readonly property bool small: looks.small_fill !== undefined
                                              && dock.tileSize < looks.small_below_tile_size

                // on at once with the first window, a kept program's light fades as the program goes
                // and one on a leaving tile is gone at once
                readonly property bool lit: dock.showsLights && !place.isSeparator
                                            && ((tile?.running ?? false) || (tile?.alive ?? false) && !dock.starts(place))
                readonly property bool leaving: place.leaving ?? false
                // tells of a start where no bounce does
                readonly property bool pulses: dock.showsLights && !dock.animatesLaunches && !lit && !leaving
                                               && dock.starts(place)
                FrameAnimation {
                    running: lamp.pulses
                    onTriggered: lamp.opacity = DockLayout.pulse(Date.now() % 1000)
                }
                opacity: 0
                visible: opacity > 0
                NumberAnimation on opacity {
                    id: lightFade
                    running: false
                    to: 0
                    duration: dock.leaveMs
                    easing.type: Easing.InOutSine
                }
                function light() {
                    lightFade.stop()
                    if (leaving || !dock.showsLights) {
                        opacity = 0
                    } else if (lit) {
                        opacity = 1
                    } else if (!pulses) {
                        lightFade.start()
                    }
                }
                onLitChanged: light()
                onLeavingChanged: light()
                onPulsesChanged: light()
                Component.onCompleted: light()
                Fill {
                    id: lightFill
                    width: parent.width
                    height: parent.height
                    fill: (lamp.small ? lamp.looks.small_fill : lamp.looks.fill) ?? ({})
                    themeDirectory: dock.themeDirectory
                }
                // a theme imported before the side lights came names pictures it lacks
                Rectangle {
                    visible: lightFill.missing
                    anchors.centerIn: parent
                    width: Math.min(parent.width, 2)
                    height: Math.min(parent.height, 12)
                    color: "#ffffff"
                }
                // as it shows on the screen, turned into the strip below
                readonly property real lightWidth: small ? looks.small_width ?? looks.width : looks.width
                readonly property real lightHeight: small ? looks.small_height ?? looks.height : looks.height
                width: sideways ? lightHeight : lightWidth
                height: sideways ? lightWidth : lightHeight

                x: tile ? Math.trunc(tile.x + tile.width / 2 - width / 2 + (looks.along_offset ?? 0)) : 0
                y: dock.fromBottom(Math.trunc(looks.center_height - height / 2), height)
            }
        }

        Repeater {
            id: tiles
            model: placeModel
            onItemAdded: dock.tilesRevision += 1
            onItemRemoved: dock.tilesRevision += 1

            DockTile {
                required property int index
                required property string modelData
                readonly property var place: dock.placeOf(modelData)
                readonly property var resting: dock.row.tiles[index]
                property real restLeft: resting?.left ?? 0
                // Slides only once placed, so a new tile does not slide in from the edge.
                property bool placed: false
                Component.onCompleted: Qt.callLater(() => placed = true)
                Behavior on restLeft {
                    enabled: dock.slides && placed
                    Slide {}
                }
                // whole and centred on its slot, however narrow the slot
                readonly property real wholeWidth:
                    place.isSeparator ? resting?.width ?? 0 : dock.tileSize
                readonly property var edges: DockLayout.tileEdges(
                    restLeft + ((resting?.width ?? 0) - wholeWidth) / 2, wholeWidth, dock.pushNow)

                opensSlot: place.kept === false || (place.leaving ?? false)
                leaving: place.leaving ?? false
                leaveDuration: dock.leaveMs
                onLeftDock: dock.dropLeft(modelData)
                entry: place.entry
                appId: place.appId ?? ""
                windowTitle: place.windowTitle ?? ""
                choices: dock.choices
                minimizedWindow: place.window
                custom: place.custom ?? null
                dockFolders: folders
                previewFrame: dock.previewFrame
                readonly property bool showsOpenFolder: index === dock.folderIndex
                    && dock.openFolderImage !== undefined && !folders.isClipboard(custom)
                folderOpen: showsOpenFolder
                // A minimised window's tile is empty while its picture is being made.
                pictureComing: place.window !== null && dock.showsWindowPictures
                    && dock.windowPictureComing(place.window)
                picture: {
                    if (place.window !== null && dock.showsWindowPictures) {
                        return dock.windowPicture(place.window, place.entry)
                    }
                    if (place.isTrash) {
                        return dock.trashPicture
                    }
                    if (showsOpenFolder) {
                        return "file://" + dock.themeDirectory + "/" + dock.openFolderImage
                    }
                    if (custom === null) {
                        return ""
                    }
                    // Not every icon theme has "folder-applications".
                    return dock.iconPicture(custom.icon ?? "", folders.isProgramFolder(custom) ? "folder"
                                                               : folders.isClipboard(custom) ? "edit-paste" : undefined)
                }
                opensFolder: custom?.folder !== undefined || folders.isProgramFolder(custom) || folders.isClipboard(custom)
                onFolderWanted: dock.showFolder(index)
                onMinimizedWindowWanted: window => dock.bringBack(window)
                onClicked: {
                    keyboard.leave()
                    dock.clickTile(place, this, heldOver.keys)
                }
                dimmed: dock.dimsHidden && place.window === null && hiding.isHidden(dock.programOfTile(this))
                // read anew at each size they kept the shell busy decoding through a resize
                drawnIconSize: dock.drawnIconSize
                name: place.isTrash ? (dock.config.trash_label ?? "") : (custom?.name ?? "")
                command: place.isTrash ? (dock.config.trash_command ?? []) : (custom?.command ?? [])
                shellAction: custom?.shell ?? ""
                onShellActionWanted: action => dock.shell?.run(action, dock.screen)
                onMenuWanted: dock.openMenu(index)
                // not the tile of a minimized window, which shows that window and not the program
                wantsAttention: dock.bouncesForAttention && minimizedWindow === null && windows.some(window => attention.asks(window.appId, attention.revision))
                attentionSince: dock.attentionSince
                attentionHeight: dock.attentionHeight
                sunk: dock.sunk
                sunkBy: dock.sunkBy
                launching: dock.animatesLaunches && dock.starts(place)
                bouncesIn: dock.animatesLaunches
                onMenuDragged: (windowX, windowY) => {
                    const point = dock.toScreen(windowX, windowY)
                    placeMenu.markAt(point.x, point.y)
                }
                onMenuReleased: (windowX, windowY) => {
                    const point = dock.toScreen(windowX, windowY)
                    placeMenu.chooseAt(point.x, point.y)
                }
                onMenuGivenUp: dock.closeMenu()
                draggable: place.listedAs !== undefined && !dock.contentsLocked
                lifted: dock.dragged !== null && place.listedAs !== undefined
                        && dock.entryText(place.listedAs) === dock.entryText(dock.dragged.listedAs)
                onDragMoved: (windowX, windowY) => dock.dragTo(index, windowX, windowY)
                margin: dock.tileMargin
                side: dock.side
                bounce: dock.looks.launch_bounce
                pressedDarken: dock.looks.pressed_darken
                processes: place.window !== null ? [] : dock.processesOf(place.entry ?? null)
                badge: place.entry === null || place.window !== null ? "" : (dock.badges[place.entry.id] ?? "")
                badgeLooks: dock.looks.badge ?? ({})
                progress: place.entry === null || place.window !== null ? -1 : (dock.progresses[place.entry.id] ?? -1)
                progressLooks: dock.looks.progress ?? ({})
                base: dock.base
                // A tile that joins a dock already on screen grows into place.
                appearDuration: dock.settled ? dock.looks.tile_appear_ms : 0
                smallestAppearScale: dock.looks.tile_appear_scale ?? 1

                // Not while a menu is open: its place needs no label.
                takesHeld: heldOver.lit && (heldOver.overTrash ? place.isTrash : modelData === heldOver.blinking)
                           || modelData === keyboard.tileKey
                scrolls: dock.scrollOpens && place.window === null && !place.isTrash && !place.isSeparator
                onScrolled: forward => dock.scrollTile(index, this, forward)
                pointerOver: (heldOver.overTrash && place.isTrash) || modelData === heldOver.onto
                             || (keyboard.on && !keyboard.lent && modelData === keyboard.tileKey)
                             || (!keyboard.on && dock.menuIndex < 0 && dock.folderIndex < 0 && dock.dragged === null
                                 && dock.pointerInside
                                 && dock.pointerX >= x && dock.pointerX < x + width)

                // The last tile pointed at keeps the label while it fades out.
                onHoveredChanged: {
                    if (hovered) {
                        dock.labelledTile = this
                    }
                }

                // Once the pointer rests on it (pointerRests), a tile that runs a
                // shell action lets the shell get ready for it, and a folder
                // shown as a grid or fan gets its window made.
                function getReady() {
                    if (shellAction !== "") {
                        dock.shell?.prepare(shellAction, dock.screen)
                    }
                    if (opensFolder && folders.viewOf(custom) !== "list") {
                        folderOverlay.warmUp()
                    }
                }

                x: edges.left
                width: edges.right - edges.left
                height: width
                y: dock.fromBottom(dock.base + lift, height)
            }
        }
    }

    // a start bounces until a window opens, the start ends or bounce.longest_ms passes
    property var launchingEntries: ({})
    function starts(place) {
        return (place.entry ?? null) !== null && launchingEntries[place.entry.id] !== undefined
    }
    function markLaunching(entry) {
        if (!entry || !entry.id) {
            return
        }
        for (const window of ToplevelManager.toplevels.values) {
            if (WindowPrograms.entry(window.appId, window.title) === entry) {
                return
            }
        }
        // one that runs without a window only shows one, and its light is on already
        if (keeps(entry.id) && processesOf(entry).length > 0) {
            return
        }
        const next = Object.assign({}, launchingEntries)
        const now = Date.now()
        next[entry.id] = { since: now, until: now + (looks.launch_bounce?.longest_ms ?? 10000) }
        launchingEntries = next
    }
    function pruneLaunching() {
        const ids = Object.keys(launchingEntries)
        if (ids.length === 0) {
            return
        }
        const runningIds = {}
        for (const window of ToplevelManager.toplevels.values) {
            const entry = WindowPrograms.entry(window.appId, window.title)
            if (entry !== null) {
                runningIds[entry.id] = true
            }
        }
        const next = DockLayout.stillLaunching(launchingEntries, runningIds, programEnds.text(), Date.now())
        if (Object.keys(next).length !== ids.length) {
            launchingEntries = next
        }
    }
    // mavernix-start-program adds a line here whenever a program it started ends
    FileView {
        id: programEnds
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/mavernix-program-ends"
        blockLoading: true
        printErrors: false
        watchChanges: true
        onFileChanged: reload()
    }
    Timer {
        interval: 500
        repeat: true
        running: Object.keys(dock.launchingEntries).length > 0
        onTriggered: dock.pruneLaunching()
    }
    readonly property var launchListener: function (entry) { dock.markLaunching(entry) }
    Component.onDestruction: StartProgram.offStarted(launchListener)

    // Programs whose windows ask for the user's attention bounce (DockTile),
    // until the user turns to them.
    readonly property bool bouncesForAttention: choices.value("dock", "attention_bounce") ?? true
    readonly property var attentionHeight: looks.attention_bounce?.height ?? [1, 1]
    // all that ask bounce again for a minute when another one begins to
    property real attentionSince: 0
    WindowAttention {
        id: attention
        // the program in front has the user's already
        onAsked: appId => {
            if (ToplevelManager.activeToplevel?.appId === appId) {
                answered(appId)
            } else {
                dock.attentionSince = Date.now()
            }
        }
    }
    Connections {
        target: ToplevelManager
        function onActiveToplevelChanged() {
            const appId = ToplevelManager.activeToplevel?.appId ?? ""
            if (appId !== "") {
                attention.answered(appId)
            }
        }
    }
    Connections {
        target: ToplevelManager.toplevels
        function onValuesChanged() {
            dock.pruneLaunching()
        }
    }

    // --- The numbers on the icons -------------------------------------------------

    // the notifications not yet looked at, lists of ids by entry id
    property var waitingNotices: ({})
    // what the programs send of themselves, { label, tells } by entry id
    property var toldCounts: ({})
    LauncherCounts {
        id: counts
        keptIn: Quickshell.env("XDG_RUNTIME_DIR") + "/mavernix-launcher-counts"
        onChanged: dock.readCounts()
    }
    // from 0 to 1 by entry id, of those that show one
    property var progresses: ({})
    function readCounts() {
        const told = {}
        const moving = {}
        for (const program of counts.programs(counts.revision)) {
            const entry = WindowPrograms.entry(program, "")
            if (entry !== null) {
                told[entry.id] = { label: counts.label(program, counts.revision), tells: counts.tellsCounts(program, counts.revision) }
                moving[entry.id] = counts.progress(program, counts.revision)
            }
        }
        progresses = moving
        // all badges are worked out anew from these, a bar steps far more often
        if (JSON.stringify(told) !== JSON.stringify(toldCounts)) {
            toldCounts = told
        }
    }
    // what programs' badges say, in the dock and the app grid, by entry id
    readonly property var badges: {
        const titles = {}
        for (const window of ToplevelManager.toplevels.values) {
            const entry = WindowPrograms.entry(window.appId, window.title)
            if (entry !== null && DockCounts.getsMessages(entry.id, entry.categories)) {
                titles[entry.id] = (titles[entry.id] ?? []).concat([window.title])
            }
        }
        return DockCounts.labels(toldCounts, titles, waitingNotices)
    }

    // --- Clicks with keys held, and hiding programs ----------------------------------

    DockHiding {
        id: hiding
    }

    // what a program goes by here: its entry, or its windows' class without one
    function programOfWindow(window) {
        return WindowPrograms.entry(window.appId, window.title)?.id ?? window.appId
    }
    function programOfTile(tile) {
        return tile.entry?.id ?? tile.windows[0]?.appId ?? ""
    }
    // all but this one that have a window to be seen, as DockHiding takes them
    function otherPrograms(program) {
        const others = {}
        for (const window of ToplevelManager.toplevels.values) {
            const name = programOfWindow(window)
            if (name !== program && name !== "" && !window.minimized) {
                others[name] = (others[name] ?? []).concat([window])
            }
        }
        return Object.keys(others).map(name => ({ program: name, windows: others[name] }))
    }
    function hideProgram(program) {
        hiding.hide([{ program: program, windows: ToplevelManager.toplevels.values.filter(window => programOfWindow(window) === program) }])
    }

    readonly property var assignedDesktops: choices.value("desktops", "assigned") ?? ({})
    readonly property bool severalDesktops: desktops.offered && (choices.value("desktops", "count") ?? 1) > 1
    // the tile whose program is to come forward
    property var coming: null
    ProgramDesktops {
        id: desktops
        onNoneToBring: dock.coming?.comeForward()
    }
    // to a window of it here or on the next desktop, with next always to the latter
    function comeForward(tile, next) {
        if (severalDesktops) {
            coming = tile
            desktops.bring(DockDesktops.names(tile.entry, tile.windows), next)
        } else {
            tile.comeForward()
        }
    }

    readonly property bool dimsHidden: choices.value("dock", "dim_hidden") ?? false
    readonly property bool singleProgram: choices.value("dock", "single_program") ?? false
    // held is the modifiers, { super, alt }
    function clickTile(place, tile, held) {
        const keys = { command: held.super ?? false, option: held.alt ?? false }
        // over a program's windows a click on its own icon only puts them away
        const shown = windowsShownOf
        if (shown !== "") {
            programWindowsWanted(null)
            if (place.window === null && tile.running && programOfTile(tile) === shown) {
                return
            }
        }
        if (tile.opensFolder && !folders.isClipboard(place.custom)) {
            const does = DockClicks.onFolder(keys)
            if (does === "open") {
                folders.openWhole(place.custom)
                return
            }
            if (does === "find" && !folders.isProgramFolder(place.custom)) {
                showInFinder(place)
                return
            }
        }
        if (place.window !== null || place.isTrash || tile.opensFolder || tile.entry === null && !tile.running) {
            tile.activate()
            return
        }

        const program = programOfTile(tile)
        const hidden = hiding.isHidden(program)
        const click = DockClicks.onProgram(Object.assign(keys, {
            running: tile.running, front: tile.frontWindow !== null && !hidden, single: singleProgram && hiding.offered
        }))
        const left = tile.windowInFront
        const front = tile.frontWindow !== null && !tile.frontWindow.minimized
        if (click.act === "find") {
            showInFinder(place)
        } else if (click.act === "hide" && hiding.offered) {
            hideProgram(program)
        } else if (hidden) {
            hiding.show(program)
        } else if (click.act === "come" && click.hides !== "") {
            comeForward(tile, false)
        } else if (click.act === "come" && !(front && (choices.value("dock", "click_minimizes") ?? false))) {
            comeForward(tile, front)
        } else {
            tile.activate()
        }
        if (click.hides === "others") {
            hiding.hide(otherPrograms(program))
        } else if (click.hides === "left" && left !== null && programOfWindow(left) !== program) {
            hideProgram(programOfWindow(left))
        }
    }

    function showInFinder(place) {
        revealFile(fileOfPlace(place))
    }
    function revealFile(path) {
        if (path !== "") {
            Quickshell.execDetached((config.show_in_finder_command ?? ["mavernix-reveal", "show"]).concat([path]))
        }
    }

    // --- The menu of a place ------------------------------------------------------
    // A secondary press opens a menu above the place. Wording is the config's
    // (dock.words), looks the theme's (dock.menu over the ordinary menu).

    property int menuIndex: -1
    property var menuItems: []

    readonly property var words: config.words ?? ({})
    readonly property var menuLooks: DockLayout.menuLooks(settings.theme.menu, looks.menu ?? ({}))

    DockMenus {
        id: menus
        config: dock.config
        words: dock.words
        dockFolders: folders
        magnificationWanted: dock.magnificationWanted
        hidesItself: dock.hidesItself
        sizeLocked: dock.sizeLocked
        contentsLocked: dock.contentsLocked
        positionLocked: dock.positionLocked
        minimizeEffect: dock.choices.value("dock", "minimize_effect") ?? dock.settings.theme.animation?.minimize?.kind ?? "genie"
        side: dock.side
        trashIsEmpty: dock.trashIsEmpty
        shortcutsOffered: DesktopShortcut.offered(dock.settings, dock.choices)
        addableFolders: dock.addableFolders
        resizedByUser: (dock.choices.changed.dock ?? ({})).icon_size !== undefined
        appGridCategories: dock.choices.value("app_grid", "categories") === true
    }

    LoginItems {
        id: loginItems
    }
    RecentItems {
        id: recentItems
    }
    RunningApps {
        id: processes
    }
    // the programs that run, with a window or without
    ProgramLife {
        id: life
    }
    DockQuit {
        id: quitting
    }
    UnresponsivePrograms {
        id: unresponsive
        // the open menu says so as soon as it is known
        onChanged: {
            const tile = dock.menuIndex >= 0 ? tiles.itemAt(dock.menuIndex) : null
            if (tile !== null && tile.running && dock.hangs(tile) !== dock.menuSaysItHangs) {
                dock.openMenu(dock.menuIndex)
            }
        }
    }
    property bool menuSaysItHangs: false
    function hangs(tile) {
        return unresponsive.hangs(tile.windows.map(window => window.appId), unresponsive.revision)
    }
    function processesOf(entry) {
        return entry === null ? [] : life.find(entry.id, entry.startupClass ?? "", life.revision)
    }
    function canQuit(place, tile) {
        return place.window === null && !place.isTrash && (tile.running || tile.alive)
    }
    function hideOrShow(tile) {
        const program = programOfTile(tile)
        if (hiding.isHidden(program)) {
            hiding.show(program)
        } else if (hiding.offered) {
            hideProgram(program)
        }
    }
    function quitProgram(tile) {
        const windows = tile.windows
        const running = tile.processes
        quitting.quit(running, () => {
            // a window may still ask about unsaved work
            ToplevelManager.toplevels.values.filter(window => windows.includes(window)).forEach(window => window.close())
            if (windows.length === 0) {
                running.forEach(process => life.end(process.pid))
            }
        })
    }
    // --- All windows of a program, which the shell shows -----------------------------

    // null puts them away
    signal programWindowsWanted(var program)
    // the program whose windows are shown now, "" for none
    property string windowsShownOf: ""
    readonly property alias menuShows: placeMenu.visible
    property bool appGridShown: false

    readonly property bool scrollOpens: choices.value("dock", "scroll_opens") ?? false
    function scrollTile(index, tile, forward) {
        const grid = tile.shellAction === "app_grid"
        const stack = tile.opensFolder
        const program = tile.running && !grid && !stack ? programOfTile(tile) : ""
        const does = DockClicks.onScroll({
            forward: forward, opens: grid || stack || program !== "",
            shown: grid ? appGridShown : stack ? folderIndex === index : program !== "" && program === windowsShownOf,
            other: !grid && !stack && windowsShownOf !== ""
        })
        if (does === "") {
            return
        }
        if (grid) {
            tile.activate()
        } else if (stack) {
            if (does === "open") {
                showFolder(index)
            } else {
                closeFolder()
            }
        } else {
            programWindowsWanted(does === "open" ? programFor(program) : null)
        }
    }
    function documentsOf(entry) {
        return entry === null ? [] : recentItems.documentsOf([entry.id, entry.name, entry.command?.[0]?.split("/").pop() ?? ""])
    }
    // as ProgramWindows takes it, null for one with no window
    function programFor(program) {
        const windows = ToplevelManager.toplevels.values.filter(window => programOfWindow(window) === program)
        const entry = windows.length > 0 ? WindowPrograms.entry(windows[0].appId, windows[0].title) : null
        return windows.length === 0 ? null : {
            id: program,
            entry: entry,
            icon: themeIcons.path(entry !== null ? themeIcons.nameFor(entry) : WindowPrograms.icon(windows[0].appId), "application-x-executable"),
            appIds: windows.map(window => window.appId).filter((name, index, all) => all.indexOf(name) === index),
            documents: documentsOf(entry).map(document =>
                ({ name: document.name, path: document.path, icon: themeIcons.path(document.icon, document.genericIcon) }))
        }
    }
    // those with a window, in the dock's order
    function programsWithWindows() {
        const row = Array.from({ length: tiles.count }, (none, index) => tiles.itemAt(index))
        return row.filter(tile => tile !== null && tile.running).map(tile => programFor(programOfTile(tile))).filter(program => program !== null)
    }
    function openDocument(program, path) {
        openWith(program.entry, heldOver.programs.commands(program.id, [path]))
    }

    // the documents the open menu lists
    property var listedDocuments: []
    function programFacts(place, tile) {
        const program = programOfTile(tile)
        const entry = tile.entry
        listedDocuments = documentsOf(entry)
        return {
            hides: hiding.offered,
            hidden: hiding.isHidden(program),
            others: otherPrograms(program).length > 0,
            alive: tile.alive,
            hangs: menuSaysItHangs,
            showsAll: true,
            stops: tile.alive,
            launcher: fileOfPlace(place),
            atLogin: entry === null ? undefined : loginItems.has(entry.id),
            desktop: !severalDesktops ? undefined
                : { shown: desktops.shownOn(screen?.name ?? ""), given: DockDesktops.given(assignedDesktops, DockDesktops.names(entry, tile.windows)) },
            recents: listedDocuments.map(document => ({ name: document.name, icon: themeIcons.path(document.icon, document.genericIcon) }))
        }
    }

    function openMenu(index) {
        menuStartsAtTop = false
        menuSize = ""
        const place = places[index]
        const tile = tiles.itemAt(index)
        processes.refresh()
        unresponsive.ask(tile.windows.map(window => window.appId))
        menuSaysItHangs = hangs(tile)
        showMenu(index, menus.forPlace(place, tile, place.isSeparator || place.custom ? ({}) : programFacts(place, tile)))
    }

    // a list newest first opens at its top, a folder's next to the dock
    property bool menuStartsAtTop: false
    readonly property var clipboardWords: (settings.config.status ?? ({})).clipboard ?? ({})
    // the clipboard list's size, empty for a menu as long as the screen allows
    property string menuSize: ""

    function showMenu(index, items) {
        menuItems = items
        heldPointer = keyboard.on ? keyboardAlongDock : pointerInside ? pointerX : -1
        menuIndex = index
    }

    function closeMenu() {
        menuIndex = -1
    }

    function groupsWith(id) {
        const groups = keptGroups.map(group => group.slice())
        if (groups.length === 0) {
            groups.push([])
        }
        groups[0].push(id)
        return groups
    }
    // For the application grid's menu: whether a program is kept in the dock,
    // and keeping or letting it go.
    function keeps(id) {
        if (id === appGridEntry) {
            return keptGroups.some(group => group.some(kept => kept?.shell === "app_grid"))
        }
        return keptGroups.some(group => group.some(kept => entryText(kept) === entryText(id)))
    }
    function setKept(id, kept) {
        if (id === appGridEntry && !kept) {
            choices.set("dock", "groups", keptGroups.map(group => group.filter(place => place?.shell !== "app_grid")))
            return
        }
        choices.set("dock", "groups", kept ? groupsWith(asShellTile(id)) : groupsWithout(id))
    }

    function groupsWithout(listedAs) {
        const wanted = JSON.stringify(listedAs)
        return keptGroups.map(group => group.filter(id => JSON.stringify(id) !== wanted))
    }

    function groupsReplacing(listedAs, replacement) {
        const wanted = JSON.stringify(listedAs)
        return keptGroups.map(group => group.map(id => JSON.stringify(id) === wanted ? replacement : id))
    }

    function menuChosen(id) {
        const place = places[menuIndex]
        const tile = tiles.itemAt(menuIndex)
        keyboard.leave()
        closeMenu()

        if (id >= menus.fileBaseId && folders.isClipboard(place.custom)) {
            shell.clipboardHistory.choose(listedFiles[id - menus.fileBaseId].path)
        } else if (id >= menus.fileBaseId) {
            folders.openEntry(place.custom, listedFiles[id - menus.fileBaseId].path)
        } else if (id === menus.openFolderId) {
            folders.openWhole(place.custom)
        } else if (id >= menus.recentBaseId) {
            const path = listedDocuments[id - menus.recentBaseId].path
            openWith(place.entry, heldOver.programs.commands(place.entry.id, [path]))
        } else if (id === menus.hideId) {
            hideProgram(programOfTile(tile))
        } else if (id === menus.hideOthersId) {
            hiding.hide(otherPrograms(programOfTile(tile)))
        } else if (id === menus.showId) {
            hiding.show(programOfTile(tile))
        } else if (id === menus.showAllWindowsId) {
            const program = programOfTile(tile)
            programWindowsWanted(program === windowsShownOf ? null : programFor(program))
        } else if (id === menus.forceQuitId) {
            forceQuit(tile)
        } else if (id === menus.showInFinderId) {
            showInFinder(place)
        } else if (id === menus.openAtLoginId) {
            loginItems.set(tile.entry.id, !loginItems.has(tile.entry.id))
        } else if (id >= menus.allDesktopsId && id <= menus.noDesktopId) {
            const desktop = { [menus.allDesktopsId]: "all", [menus.thisDesktopId]: desktops.shownOn(screen?.name ?? "") }[id]
            choices.set("desktops", "assigned", DockDesktops.assign(assignedDesktops, DockDesktops.names(tile.entry, tile.windows), desktop))
        } else if (id >= menus.displayBaseId) {
            const changed = Object.assign({}, place.custom, { display: folders.displays[id - menus.displayBaseId] })
            choices.set("dock", "groups", groupsReplacing(place.listedAs, changed))
        } else if (id >= menus.minimizeBaseId) {
            choices.set("dock", "minimize_effect", menus.minimizeEffects[id - menus.minimizeBaseId])
        } else if (id >= menus.positionBaseId && id < menus.positionBaseId + menus.sides.length) {
            choices.set("dock", "position", menus.sides[id - menus.positionBaseId])
        } else if (id >= menus.sizeBaseId) {
            const changed = Object.assign({}, place.custom, { size: StackSize.names[id - menus.sizeBaseId] })
            choices.set("dock", "groups", groupsReplacing(place.listedAs, changed))
        } else if (id >= menus.addFolderBaseId) {
            addFolder(addableFolders[id - menus.addFolderBaseId].place)
        } else if (id >= menus.actionBaseId) {
            tile.runAction(tile.entry.actions[id - menus.actionBaseId])
        } else if (id >= menus.viewBaseId) {
            const changed = Object.assign({}, place.custom, { view: folders.views[id - menus.viewBaseId] })
            choices.set("dock", "groups", groupsReplacing(place.listedAs, changed))
        } else if (id >= menus.orderBaseId) {
            const changed = Object.assign({}, place.custom, { order: folders.orders[id - menus.orderBaseId] })
            choices.set("dock", "groups", groupsReplacing(place.listedAs, changed))
        } else if (id === menus.keepId) {
            choices.set("dock", "groups",
                        place.kept ? groupsWithout(place.listedAs) : groupsWith(place.listedAs))
        } else if (id === menus.removeId) {
            choices.set("dock", "groups", groupsWithout(place.listedAs))
            if (sounds !== null) {
                sounds.play("dock-item-remove")
            }
        } else if (id === menus.shortcutId) {
            DesktopShortcut.create(Quickshell, settings, choices, tile.entry, themeIcons)
        } else if (id === menus.clipboardPauseId) {
            shell.clipboardHistory.paused = !shell.clipboardHistory.paused
        } else if (id === menus.clipboardClearId) {
            shell.clipboardHistory.clearHistory()
        } else if (id === menus.clipboardSettingsId) {
            Quickshell.execDetached(config.clipboard_settings_command ?? ["mavernix-settings", "clipboard"])
        } else if (id === menus.openId) {
            tile.activate()
        } else if (id === menus.quitId) {
            quitProgram(tile)
        } else if (id === menus.emptyTrashId) {
            emptyTrash()
        } else if (id === menus.magnificationId) {
            choices.set("dock", "magnification", !magnificationWanted)
        } else if (id === menus.hidingId) {
            choices.set("dock", "autohide", !hidesItself)
        } else if (id === menus.appGridCategoriesId) {
            choices.set("app_grid", "categories", !menus.appGridCategories)
        } else if (id === menus.originalSizeId) {
            // Left out of the user's file, the size is the desktop's again.
            choices.set("dock", "icon_size", undefined)
        } else if (id === menus.settingsId) {
            Quickshell.execDetached(config.settings_command)
        } else if (id >= menus.windowBaseId) {
            const window = tile.windows[id - menus.windowBaseId]
            if (window !== undefined) {
                if (hiding.isHidden(programOfTile(tile))) {
                    hiding.show(programOfTile(tile))
                    window.activate()
                } else if (window.minimized) {
                    dock.bringBack(window)
                } else {
                    window.activate()
                }
            }
        }
    }

    function forceQuit(tile) {
        const names = tile.windows.map(window => window.appId)
        const pids = tile.processes.map(process => process.pid)
                         .concat(...processes.apps.filter(app => names.includes(app.appId)).map(app => app.pids))
        const stopped = pids.length > 0 && processes.forceQuit(pids)
        console.info("[dock] force_quit app_ids=" + names.join(",") + " pids=" + pids.join(",") + " result=" + (stopped ? "ok" : "refused"))
    }

    MenuOverlay {
        id: placeMenu
        screen: dock.screen
        settings: dock.settings
        looks: dock.menuLooks
        open: dock.menuIndex >= 0
        items: dock.menuItems
        optionHeld: heldOver.keys.alt ?? false

        // above its tile and centred, or beside a side dock's glass rising from its pointer
        // the tile is measured while the menu is open and the menu stays put as it fades
        readonly property var openTile: dock.menuIndex >= 0 ? tiles.itemAt(dock.menuIndex) : null
        // where the pointer's tip is on the screen
        property point tip: Qt.point(0, 0)
        function measurePlace() {
            if (openTile === null) {
                return
            }
            const placeHeight = (dock.places[dock.menuIndex]?.isSeparator ?? false) ? dock.tileSize : openTile.width
            const fromEdge = dock.sideways
                ? Math.max(dock.restingHeight, dock.base + placeHeight) + (dock.menuLooks.side_tile_gap ?? 3)
                : dock.base + placeHeight - dock.tileMargin + (dock.menuLooks.tile_gap ?? 4)
            const point = dock.stripToScreen(openTile.x + openTile.width / 2, dock.fromBottom(fromEdge, 0))
            tip = Qt.point(Math.round(point.x), Math.round(point.y))
        }
        onOpenTileChanged: measurePlace()
        Connections {
            target: placeMenu.openTile
            function onXChanged() { placeMenu.measurePlace() }
            function onWidthChanged() { placeMenu.measurePlace() }
        }
        readonly property real pointerLength: dock.menuLooks.pointer?.height ?? 0
        readonly property real highest: (dock.settings.theme.panel?.height ?? 0) + (dock.menuLooks.top_margin ?? 0)

        pointerEdge: dock.sideways ? dock.side : "bottom"
        pointerScreenX: tip.x
        pointerScreenY: tip.y
        menuX: dock.side === "left" ? tip.x + pointerLength
            : dock.side === "right" ? tip.x - pointerLength - menuWidth
            : Math.round(tip.x - menuWidth / 2)
        // the lowest the box reaches
        readonly property real bottomEdge: dock.sideways
            ? tip.y + (dock.menuLooks.side_below_tip ?? Math.round((dock.menuLooks.pointer?.width ?? 0) + 8))
            : tip.y - pointerLength
        menuY: Math.max(dock.sideways ? highest : -Infinity, bottomEdge - menuHeight)
        // a long menu scrolls below the panel and opens at its end by the dock
        // and the clipboard's list keeps to its size
        readonly property real room: bottomEdge - highest
        mostMenuHeight: dock.menuSize === "" ? room
            : StackSize.listHeight(dock.menuSize, dock.menuLooks.icon_item_height ?? dock.menuLooks.item_height,
                                   dock.menuLooks.padding ?? 0, room)
        startsAtEnd: !dock.menuStartsAtTop

        onChosen: id => dock.menuChosen(id)
        onDismissed: dock.closeMenu()

        // a copy in the clipboard's list shows whole beside it after a rest
        beside: dock.menuSize !== "" ? clipboardBeside : null
        besideRestMs: dock.clipboardWords.preview_delay_ms ?? 500
        Component {
            id: clipboardBeside
            ClipboardPreview {
                looks: dock.menuLooks
                face: dock.settings.theme.fonts.menu
                words: dock.clipboardWords
                mostWidth: Math.min(380, placeMenu.besideRoom)
                mostHeight: placeMenu.besideTallRoom
                readonly property int fileAt: placeMenu.restingId - menus.fileBaseId
                file: placeMenu.open && fileAt >= 0 && fileAt < dock.listedFiles.length ? dock.listedFiles[fileAt] : null
            }
        }
    }

    // --- Folders in the dock ------------------------------------------------------
    // A folder place shows its entries on a press (DockFolders.qml says what
    // they are), as a fan or grid in FolderOverlay or as a list menu; its own
    // menu changes view and order.

    DockFolders {
        id: folders
        config: dock.config
        words: dock.words
        icons: themeIcons
        shell: dock.shell
    }

    // a fan rises from a bottom dock only, beside one it opens as a grid
    function folderView(folder) {
        if (springing) {
            return "grid"
        }
        const view = folders.viewOf(folder)
        if (view === "automatic") {
            return DockLayout.automaticView(folders.listedEntries.length, screen?.height ?? 0, sideways)
        }
        return sideways && view === "fan" ? "grid" : view
    }
    // an open folder's tile points the way its grid opens, while the theme has that picture
    readonly property string sideOpenImage: looks.folder?.["open_image_" + side] ?? ""
    Image {
        id: sideOpenProbe
        visible: false
        source: dock.sideOpenImage !== "" ? "file://" + dock.themeDirectory + "/" + dock.sideOpenImage : ""
    }
    readonly property var openFolderImage: sideOpenProbe.status === Image.Ready ? sideOpenImage : looks.folder?.open_image

    // The place whose fan or grid is open, -1 for none.
    property int folderIndex: -1

    // The files a folder's list menu offers, by their place (DockMenus.folderList).
    property var listedFiles: []

    function showFolder(index) {
        const folder = places[index].custom
        folders.listedFolder = folder
        const view = folderView(folder)
        if (view === "grid" || view === "fan") {
            heldPointer = keyboard.on ? keyboardAlongDock : pointerInside ? pointerX : -1
            folderIndex = index
            return
        }

        const clipboard = folders.isClipboard(folder)
        if (clipboard) {
            folders.readClipboard()
        }
        const list = clipboard ? menus.clipboardList(folders.listedEntries, themeIcons, folder.size)
                               : menus.folderList(folder, folders.listedEntries, themeIcons)
        listedFiles = list.files
        menuStartsAtTop = clipboard
        menuSize = clipboard ? StackSize.named(folder.size) : ""
        showMenu(index, list.items)
    }

    // the open folder's grid a size up or down, or for 0 as large as fits again
    function resizeOpenFolder(by) {
        const place = places[folderIndex]
        const now = place.custom
        const size = StackSize.names.indexOf(StackSize.named(now.size))
        const changed = Object.assign({}, now, folders.isClipboard(now)
            ? { size: by === 0 ? "medium" : StackSize.names[Math.max(0, Math.min(StackSize.names.length - 1, size + by))] }
            : { cell_size: by === 0 ? undefined : FolderKeys.resized(now.cell_size, by) })
        choices.set("dock", "groups", groupsReplacing(place.listedAs, changed))
        folders.listedFolder = changed
    }

    function closeFolder() {
        folderIndex = -1
        springing = false
    }

    // the clipboard's stack for its shortcut, false when the dock has no clipboard
    function showClipboardStack() {
        const index = places.findIndex(place => folders.isClipboard(place.custom))
        if (index < 0) {
            return false
        }
        if (folderIndex === index) {
            closeFolder()
        } else if (menuIndex === index) {
            closeMenu()
        } else {
            closeMenu()
            showFolder(index)
        }
        return true
    }

    FolderOverlay {
        id: folderOverlay
        screen: dock.screen
        settings: dock.settings
        plainBoxLooks: dock.menuLooks
        open: dock.folderIndex >= 0
        view: dock.folderView(folders.listedFolder)
        title: folders.listedFolder?.name ?? ""
        entries: folders.listedEntries
        readonly property bool clipboard: folders.isClipboard(folders.listedFolder)
        openLabel: clipboard ? "" : folders.openWholeLabel(folders.listedFolder)
        emptyLabel: dock.words.clipboard_empty ?? "No Copied Items"
        bound: clipboard ? StackSize.bounds(folders.listedFolder.size) : null
        takesDrops: dock.springing
        tileReach: dock.tileSize
        onDropped: (drop, folder) => {
            const files = DroppedFiles.contents(drop).files
            const into = folder !== "" ? folder : dock.folderPath(folders.listedFolder)
            if (files.length > 0) {
                drop.accept(dock.dropInto(into, files, drop, heldOver.keys))
            } else {
                drop.accepted = false
            }
            dock.closeFolder()
        }
        previews: clipboard
        previewWords: dock.clipboardWords
        moreLabel: dock.words.more_in_file_manager ?? "%1 more"

        readonly property var tile: dock.folderIndex >= 0 ? tiles.itemAt(dock.folderIndex) : null
        // (The last place is kept while they go away.)
        property point lastAnchor: Qt.point(0, 0)
        property point lastMiddle: Qt.point(0, 0)
        onTileChanged: {
            if (tile !== null) {
                const along = tile.x + tile.width / 2
                const anchor = dock.stripToScreen(along, dock.fromBottom(dock.base + tile.width - dock.tileMargin, 0))
                const middle = dock.stripToScreen(along, dock.fromBottom(dock.base + tile.width / 2, 0))
                lastAnchor = Qt.point(Math.round(anchor.x), Math.round(anchor.y))
                lastMiddle = Qt.point(Math.round(middle.x), Math.round(middle.y))
            }
        }
        side: dock.side
        anchorX: lastAnchor.x
        anchorY: lastAnchor.y
        tileMiddleX: lastMiddle.x
        tileMiddleY: lastMiddle.y
        dockThickness: dock.restingHeight
        wheelCloses: dock.scrollOpens
        slowly: dock.shell?.slowly ?? false
        words: dock.words
        heldKeys: heldOver.keys
        marksPointed: dock.choices.value("dock", "mark_pointed") ?? false
        cellSize: folders.listedFolder?.cell_size
        order: folders.listedFolder?.order ?? "name"
        fileOf: entry => clipboard ? "" : folders.isProgramFolder(folders.listedFolder)
            ? heldOver.programs.fileOf(entry.path) : entry.path
        onResizeWanted: by => dock.resizeOpenFolder(by)
        onShortcutPassedOn: action => dock.shell?.run(action, dock.screen)

        // Once its window is let go, the folder's entries are too, so that a
        // folder that changes often (Downloads) is not read again and laid
        // out unseen at every change. Not while a folder's list menu shows.
        onVisibleChanged: {
            if (!visible && dock.menuIndex < 0) {
                folders.listedFolder = null
            }
        }

        onFileRevealed: path => {
            if (clipboard) {
                return
            }
            keyboard.leave()
            dock.closeFolder()
            dock.revealFile(fileOf({ path: path }))
        }
        onFileChosen: (path, stays) => {
            if (!stays || clipboard) {
                keyboard.leave()
                dock.closeFolder()
            }
            if (clipboard) {
                dock.shell.clipboardHistory.choose(path)
            } else {
                folders.openEntry(folders.listedFolder, path)
            }
        }
        onFolderChosen: path => {
            keyboard.leave()
            dock.closeFolder()
            if (path !== "") {
                folders.openFile(path)
            } else {
                folders.openWhole(folders.listedFolder)
            }
        }
        onDismissed: dock.closeFolder()
    }

    // The name of the tile under the pointer.
    property var labelledTile: null

    // above the tile, or beside the glass on a side dock
    DockUpright {
        parent: strip
        side: dock.side
        visible: dock.looks.label !== undefined && label.opacity > 0
        readonly property var tile: dock.labelledTile
        readonly property real gap: dock.looks.label?.gap ?? 0
        // how far from the screen's edge the label's near side is
        readonly property real fromEdge: tile === null ? 0
            : dock.sideways ? Math.max(dock.restingHeight, dock.thickness - tile.y) + gap
            : dock.thickness - tile.y + gap
        width: dock.sideways ? label.height : label.width
        height: dock.sideways ? label.width : label.height
        x: tile ? Math.round(tile.x + tile.width / 2 - width / 2) : 0
        y: dock.fromBottom(fromEdge, height)

        DockLabel {
            id: label
            looks: dock.looks.label ?? ({})
            font: dock.settings.theme.fonts.dock_label ?? ({})
            mostWidth: dock.labelMostWidth
            text: dock.labelledTile?.labelText ?? ""
            // Not during a resize, when tiles pass under the pointer unpointed.
            wanted: (dock.labelledTile?.hovered ?? false) && dock.draggedIconSize === 0
        }
    }
}
