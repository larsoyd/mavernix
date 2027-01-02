// A clear full-screen window above everything that shows an open folder's
// grid or fan. A press outside it, or Escape, closes it; a grid takes the
// other keys (FolderGrid.handleKey).

import QtQuick
import Quickshell
import Quickshell.Wayland
import "ThemeValues.js" as ThemeValues

PanelWindow {
    id: overlay

    required property var settings
    required property var plainBoxLooks

    property bool open: false
    // "grid" or "fan".
    property string view: "grid"
    property string title: ""
    property var entries: []
    property string openLabel: ""
    property string emptyLabel: ""
    property string moreLabel: "%1"
    property var bound: null
    // a clipboard stack previews the copy rested on, in these words
    property bool previews: false
    property var previewWords: ({})

    // the middle of the folder tile's inner edge on the screen
    property real anchorX: 0
    property real anchorY: 0
    // the dock's edge: bottom, left or right
    property string side: "bottom"
    readonly property bool sideways: side === "left" || side === "right"
    // where a grid that comes from its tile starts and ends, the tile's middle
    property real tileMiddleY: anchorY
    property real tileMiddleX: anchorX
    // How much of the screen's height the dock takes while resting.
    property real dockThickness: 0
    // the wheel turned back over the tile shuts the folder
    property bool wheelCloses: false
    // one that opens or closes now does so in slow motion
    property bool slowly: false

    // sprung open by a drag, which can be let go in it
    property bool takesDrops: false
    // how far from its tile a drag may rest before the folder shuts again
    property real tileReach: 0

    signal fileChosen(string path)
    signal folderChosen()
    signal dismissed()
    // the folder inside it was let go over, "" for the open one
    signal dropped(var drop, string folder)

    // how a grid and a fan come and go, the theme's dock_folder motions
    readonly property var motions: settings.theme.animation ?? ({})
    readonly property var motion:
        (view === "fan" ? motions.dock_folder_fan : motions.dock_folder) ?? ({ kind: "none" })
    readonly property int rawOpenDuration: motion.kind === "none" ? 0 : (motion.duration_ms ?? 210)
    readonly property int rawCloseDuration: motion.kind === "none" ? 0
                                            : (motion.close_duration_ms ?? rawOpenDuration)
    // a theme that names its curve keeps its own durations
    readonly property bool ownCurve: motion.curve !== undefined || motion.bezier !== undefined
    readonly property int openDuration: {
        if (motion.kind === "none" || ownCurve) {
            return rawOpenDuration
        }
        return view === "fan" ? Math.min(rawOpenDuration, 210) : Math.max(rawOpenDuration, 220)
    }
    readonly property int closeDuration: {
        if (motion.kind === "none" || ownCurve) {
            return rawCloseDuration
        }
        return view === "fan" ? Math.min(rawCloseDuration, 150) : Math.max(rawCloseDuration, 150)
    }
    property real shown: open ? 1 : 0
    onOpenChanged: {
        if (open) {
            grid.reset()
        } else {
            warmUp()
        }
    }
    // by where it goes, as open reaches the animation only after it has started
    Behavior on shown {
        id: unfolding
        readonly property bool opens: targetValue > 0
        NumberAnimation {
            duration: overlay.slowly ? 5000 : unfolding.opens ? overlay.openDuration : overlay.closeDuration
            easing.type: overlay.motion.bezier !== undefined ? Easing.Bezier : ThemeValues.easing(
                unfolding.opens
                    ? (overlay.motion.curve ?? (overlay.view === "fan" ? "ease-out-quart" : "ease-out-cubic"))
                    : (overlay.motion.close_curve ?? "ease-in-cubic"))
            easing.bezierCurve: (overlay.motion.bezier ?? [0, 0, 1, 1]).concat([1, 1])
        }
    }

    // The window stays until the going-away motion is over, and then for a
    // minute, empty and letting the pointer through: made anew, it took
    // most of the time a folder needed to open (on an NVIDIA card, a grid's
    // first frame came 110 to 180 ms after the click, against 50 to 90 ms
    // with the window already made). warmUp() makes it ahead of time, when
    // the pointer comes to rest on a folder.
    readonly property bool showing: open || shown > 0
    visible: (showing || keptMade) && keepShown.canShow
    KeepShown {
        id: keepShown
        target: overlay
    }
    // Not the timer's `running`: restarting a running timer stops it first,
    // which took the window down and made it anew at every pass of the
    // pointer.
    property bool keptMade: false
    function warmUp() {
        keptMade = true
        staysMade.restart()
    }
    Timer {
        id: staysMade
        interval: 60000
        onTriggered: overlay.keptMade = false
    }
    mask: Region {
        item: overlay.showing ? pressesOutside : null
    }

    anchors {
        left: true
        right: true
        top: true
        bottom: true
    }
    // Cover panels and docks too, so that positions in this window are
    // positions on the screen.
    exclusionMode: ExclusionMode.Ignore
    // Waiting empty, on the top layer, which the compositor leaves out under
    // a fullscreen window (a film, a game) instead of drawing it over every
    // frame.
    WlrLayershell.layer: showing ? WlrLayer.Overlay : WlrLayer.Top
    // The keys, while open, as a menu takes them.
    WlrLayershell.keyboardFocus: open && !takesDrops ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    color: "transparent"

    MouseArea {
        id: pressesOutside
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onPressed: overlay.dismissed()

        property real turned: 0
        onWheel: wheel => {
            const near = Math.max(Math.abs(wheel.x - overlay.tileMiddleX), Math.abs(wheel.y - overlay.tileMiddleY))
            const back = (wheel.inverted ? 1 : -1) * wheel.angleDelta.y
            turned = back > 0 ? turned + back : 0
            if (overlay.wheelCloses && near <= overlay.dockThickness / 2 && turned >= 120) {
                overlay.dismissed()
            }
        }
    }

    Item {
        focus: overlay.open
        Keys.onPressed: event => {
            if (event.key === Qt.Key_Escape) {
                overlay.dismissed()
            } else if (overlay.view !== "grid" || !grid.handleKey(event)) {
                return
            }
            event.accepted = true
        }
    }

    FolderFan {
        visible: overlay.view === "fan"
        settings: overlay.settings
        entries: overlay.entries
        openLabel: overlay.openLabel
        moreLabel: overlay.moreLabel
        freeHeight: Math.max(200, overlay.anchorY - (overlay.settings.theme.panel?.height ?? 0) - 24)
        freeWidth: overlay.width
        anchorScreenX: overlay.anchorX
        x: overlay.anchorX
        y: overlay.anchorY
        shown: overlay.shown

        onFileChosen: path => overlay.fileChosen(path)
        onFolderChosen: overlay.folderChosen()
    }

    FolderGrid {
        id: grid
        visible: overlay.view === "grid"
        settings: overlay.settings
        plainBoxLooks: overlay.plainBoxLooks
        title: overlay.title
        entries: overlay.entries
        openLabel: overlay.openLabel
        emptyLabel: overlay.emptyLabel
        bound: overlay.bound
        previews: overlay.previews
        previewRestMs: preview.restMs

        readonly property var boxLooks: looks.box ?? overlay.plainBoxLooks
        readonly property real pointerLength: boxLooks.pointer_height ?? boxLooks.pointer?.height ?? 0
        // Centred on the tip but kept off the screen's sides.
        readonly property real sideRoom: looks.screen_margin ?? 16
        readonly property real tileGap: boxLooks.tile_gap ?? overlay.plainBoxLooks.tile_gap ?? 4
        readonly property real tipY: overlay.anchorY - tileGap
        readonly property real panelHeight: overlay.settings.theme.panel?.height ?? 0
        // beside a side dock it is centred on the tip and kept below the panel
        x: Math.round(overlay.side === "left" ? overlay.anchorX + tileGap + pointerLength
            : overlay.side === "right" ? overlay.anchorX - tileGap - pointerLength - width
            : Math.max(sideRoom, Math.min(overlay.width - sideRoom - width, overlay.anchorX - width / 2)))
        y: Math.round(overlay.sideways
            ? Math.max(panelHeight + sideRoom, Math.min(overlay.height - sideRoom - height, overlay.anchorY - height / 2))
            : tipY - pointerLength - height)
        freeWidth: overlay.width - (overlay.sideways ? overlay.dockThickness : 0)
        freeHeight: overlay.height - (overlay.sideways ? 0 : overlay.dockThickness) - panelHeight
        pointerEdge: overlay.sideways ? overlay.side : "bottom"
        pointerX: overlay.sideways ? overlay.anchorY - y : overlay.anchorX - x

        // from_tile grows the box about its middle while that middle travels
        // out of the tile, and it shrinks back fading only part way
        readonly property bool fromTile: overlay.motion.kind === "from_tile"
        opacity: fromTile ? (overlay.open ? 1 : (overlay.motion.close_opacity ?? 0)
                                                + (1 - (overlay.motion.close_opacity ?? 0)) * overlay.shown)
                          : overlay.shown
        transform: [
            Scale {
                origin.x: grid.fromTile ? grid.width / 2
                    : overlay.side === "left" ? -grid.pointerLength
                    : overlay.side === "right" ? grid.width + grid.pointerLength : grid.pointerX
                origin.y: grid.fromTile ? grid.height / 2
                    : overlay.sideways ? grid.pointerX : grid.height + grid.pointerLength
                xScale: overlay.motion.kind === "grow" || grid.fromTile ? Math.max(0.00001, overlay.shown) : 1
                yScale: xScale
            },
            Translate {
                x: grid.fromTile ? (overlay.tileMiddleX - grid.x - grid.width / 2) * (1 - overlay.shown) : 0
                y: grid.fromTile ? (overlay.tileMiddleY - grid.y - grid.height / 2) * (1 - overlay.shown) : 0
            }
        ]

        onFileChosen: path => overlay.fileChosen(path)
        onFolderChosen: overlay.folderChosen()
    }

    DropArea {
        anchors.fill: parent
        enabled: overlay.open && overlay.takesDrops

        function follow(x, y) {
            const inside = mapToItem(grid, x, y)
            const inBox = inside.x >= 0 && inside.x <= grid.width && inside.y >= 0 && inside.y <= grid.height
            grid.litIndex = inBox ? grid.folderAt(inside.x, inside.y) : -1
            const byTile = Math.hypot(x - overlay.tileMiddleX, y - overlay.tileMiddleY) <= overlay.tileReach
            if (inBox || byTile) {
                leftAlone.stop()
            } else if (!leftAlone.running) {
                leftAlone.start()
            }
            return inBox || byTile
        }
        onEntered: drag => follow(drag.x, drag.y)
        onPositionChanged: drag => follow(drag.x, drag.y)
        onExited: leftAlone.restart()
        onDropped: drop => {
            leftAlone.stop()
            const taken = follow(drop.x, drop.y)
            const folder = grid.litIndex >= 0 ? grid.shownEntries[grid.litIndex].path : ""
            grid.litIndex = -1
            if (taken) {
                overlay.dropped(drop, folder)
            } else {
                drop.accepted = false
                overlay.dismissed()
            }
        }
    }
    Timer {
        id: leftAlone
        interval: 500
        onTriggered: {
            grid.litIndex = -1
            if (overlay.takesDrops) {
                overlay.dismissed()
            }
        }
    }

    // beside the box on the side with room, or over it when neither side has any
    ClipboardPreview {
        id: preview
        looks: overlay.plainBoxLooks
        face: overlay.settings.theme.fonts.menu
        words: overlay.previewWords
        file: overlay.open && overlay.view === "grid" ? grid.previewedFile : null
        readonly property real gap: 8
        readonly property real leftRoom: grid.x - 2 * gap
        readonly property real rightRoom: overlay.width - grid.x - grid.width - 2 * gap
        readonly property bool beside: Math.max(leftRoom, rightRoom) >= 150
        mostWidth: Math.min(380, beside ? Math.max(leftRoom, rightRoom) : overlay.width - 2 * gap)
        mostHeight: lowest - highest
        readonly property real highest: (overlay.settings.theme.panel?.height ?? 0) + gap
        readonly property real lowest: Math.min(grid.y + grid.height,
                                                overlay.height - (overlay.sideways ? 0 : overlay.dockThickness) - gap)
        x: Math.round(!beside ? Math.max(gap, Math.min(overlay.width - gap - width, grid.x + (grid.width - width) / 2))
                              : rightRoom >= leftRoom ? grid.x + grid.width + gap : grid.x - gap - width)
        y: Math.round(Math.max(highest, Math.min(lowest - height, grid.y + grid.previewedTop)))
    }
}
