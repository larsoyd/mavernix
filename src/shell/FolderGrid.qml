// a folder's contents as a grid of icons in a box pointing at its dock tile
// it scrolls by whole rows, and a folder inside opens in the same box

import QtQuick
import QtQuick.Effects
import Shell.Native
import "FolderGridLayout.js" as FolderGridLayout
import "FolderKeys.js" as FolderKeys
import "ThemeValues.js" as ThemeValues

Item {
    id: grid

    IconSource {
        id: themeIcons
    }

    required property var settings
    // Menu-like box looks, for a theme without pictures for this box.
    required property var plainBoxLooks

    property string title: ""
    // { name, path, icon, genericIcon } each; `entries` too for a folder inside.
    property var entries: []
    property string openLabel: ""
    // the pointer tip's distance from the box's left edge, or from its top on a side edge
    property real pointerX: -1
    property string pointerEdge: "bottom"
    // The free part of the screen: its width, and its height between the
    // panel and the dock.
    required property real freeWidth
    required property real freeHeight

    // stays is that the folder is to stay open
    signal fileChosen(string path, bool stays)
    signal fileRevealed(string path)
    // path is that of a folder opened inside, "" for the grid's own
    signal folderChosen(string path)
    // a size larger or smaller, or 0 to fit the screen again
    signal resizeWanted(int by)

    // how wide a cell was asked to be, undefined to fit the screen
    property var cellSize: undefined
    readonly property var looks: FolderGridLayout.sized(settings.theme.dock.folder?.grid ?? ({}), cellSize)
    readonly property var font: settings.theme.fonts.dock_folder ?? settings.theme.fonts.interface
    readonly property var previewFrame: settings.theme.desktop?.icons?.preview_frame ?? null
    readonly property string themeDirectory: settings.theme_directory

    readonly property real cellWidth: looks.cell_width ?? 112
    readonly property real cellHeight: looks.cell_height ?? 112
    readonly property real sidePadding: looks.side_padding ?? 12
    readonly property real firstRowTop: looks.first_row_top ?? 36
    readonly property real iconSize: looks.icon_size ?? 64
    readonly property real bottomPadding: looks.bottom_padding ?? 8

    // --- Folders inside -----------------------------------------------------------

    // The folders inside that were opened, the innermost last, each with
    // where the view stood when it was opened, for going back:
    // [{ folder, contentY, selected }].
    property var trail: []
    // one on the disk is read once it opens, in the same order
    property string order: "name"
    readonly property string insidePath: {
        const folder = trail.length > 0 ? trail[trail.length - 1].folder : null
        return folder !== null && folder.entries === undefined ? folder.path : ""
    }
    FolderContents {
        id: inside
        path: grid.insidePath
        order: grid.order
    }
    readonly property var shownEntries:
        trail.length > 0 ? trail[trail.length - 1].folder.entries ?? inside.entries : entries
    readonly property string shownTitle: trail.length > 0 ? trail[trail.length - 1].folder.name : title

    // --- Preview ---------------------------------------------------------------------

    // the entry shown whole beside the box after a rest on it, the pointer's first, else the keys'
    property bool previews: false
    property int previewRestMs: 500
    property int pointedIndex: -1
    readonly property int restingOn: pointedIndex >= 0 ? pointedIndex : selectedIndex
    property int previewedIndex: -1
    function restAgain() {
        previewedIndex = -1
        previewRest.restart()
    }
    onRestingOnChanged: restAgain()
    Timer {
        id: previewRest
        interval: grid.previewRestMs
        onTriggered: grid.previewedIndex = grid.restingOn
    }
    readonly property var previewedFile: previews && previewedIndex >= 0 && previewedIndex < shownEntries.length
        ? shownEntries[previewedIndex] : null
    // its row's top in the box
    readonly property real previewedTop: previewedIndex >= 0
        ? cells.y + Math.floor(previewedIndex / columns) * shownCellHeight - cells.contentY : 0

    // the folder inside that would take what is held over it, -1 for none
    property int litIndex: -1
    function folderAt(x, y) {
        const place = mapToItem(cells.contentItem, x, y)
        const column = Math.floor((place.x - sidePadding) / shownCellWidth)
        const index = Math.floor(place.y / shownCellHeight) * columns + column
        const inside = column >= 0 && column < columns && y >= cells.y && y <= cells.y + cells.height
        return inside && (shownEntries[index]?.isFolder ?? false) ? index : -1
    }

    // Back to the start, as when the folder opens.
    function reset() {
        trail = []
        cells.contentY = 0
        wheelAngle = 0
        pointedIndex = -1
        previewedIndex = -1
        selectedIndex = -1
        ahead.clear()
    }

    function openInside(folder) {
        trail = trail.concat([{ folder: folder, contentY: cells.contentY, selected: selectedIndex }])
        snap.stop()
        cells.contentY = 0
        selectedIndex = -1
        ahead.clear()
    }

    // Back to the folder before, where it stood.
    function goBack() {
        if (trail.length === 0) {
            return
        }
        const left = trail[trail.length - 1]
        trail = trail.slice(0, -1)
        snap.stop()
        cells.contentY = left.contentY
        selectedIndex = left.selected
    }

    // with Super it is shown in the file manager, with Alt the folder stays open
    function open(index, held) {
        const file = fileAt(index)
        if (file === null) {
            folderChosen(insidePath)
        } else if (held.command && file.path !== "") {
            fileRevealed(file.path)
        } else if (file.entries !== undefined || (file.isFolder ?? false)) {
            openInside(file)
        } else {
            fileChosen(file.path, held.option)
        }
    }

    // --- Size ---------------------------------------------------------------------

    // a last entry that opens the folder, unless there is no label for it
    readonly property bool hasOpenEntry: openLabel !== ""
    readonly property int entryCount: shownEntries.length + (hasOpenEntry ? 1 : 0)
    property string emptyLabel: ""
    // how far a clipboard stack may grow, null for a folder that fills its stage
    property var bound: null
    readonly property var layout: FolderGridLayout.layout(looks, Math.max(1, entryCount), freeWidth, freeHeight, bound)
    readonly property int columns: layout.columns
    readonly property int shownRows: layout.shownRows
    readonly property int rows: layout.rows
    readonly property real cellScale: layout.cellScale
    readonly property real shownCellWidth: cellWidth * cellScale
    readonly property real shownCellHeight: cellHeight * cellScale
    readonly property real shownIconSize: iconSize * cellScale

    width: 2 * sidePadding + columns * shownCellWidth
    height: firstRowTop + shownRows * shownCellHeight + bottomPadding

    // --- The entry the keys chose ---------------------------------------------

    // -1 while there is none.
    property int selectedIndex: -1
    readonly property bool typing: ahead.typed !== ""
    TypeAhead {
        id: ahead
    }
    // the pointer chooses too, as the keys do
    property bool marksPointed: false
    onPointedIndexChanged: {
        if (marksPointed && pointedIndex >= 0 && !snap.running && !cells.moving) {
            selectedIndex = pointedIndex
        }
    }
    // the keys held, { command, option }
    property var held: ({ command: false, option: false })
    // entry is dragged out by its icon, taken at that point of it
    signal carried(var entry, Item icon, point at)

    function fileAt(index) {
        return index >= 0 && index < shownEntries.length ? shownEntries[index] : null
    }
    // the entry's box, as the grid stands open
    function boxOf(index) {
        return {
            x: x + cells.x + sidePadding + index % columns * shownCellWidth,
            y: y + cells.y + Math.floor(index / columns) * shownCellHeight - cells.contentY,
            width: shownCellWidth, height: shownCellHeight
        }
    }

    function select(index) {
        selectedIndex = Math.max(0, Math.min(entryCount - 1, index))
        showRowOf(selectedIndex)
    }

    // the first press chooses the first entry in view, or the last one going back
    function moveSelection(key) {
        const firstRow = Math.round(cells.contentY / shownCellHeight)
        const to = FolderKeys.inGrid(key, selectedIndex, {
            count: entryCount, columns: columns, first: firstRow * columns, last: (firstRow + shownRows) * columns - 1
        })
        if (to >= 0) {
            select(to)
        }
    }

    function typeToSelect(letter) {
        const found = ahead.add(letter, shownEntries.map(file => file.name))
        if (found >= 0) {
            select(found)
        }
    }

    // whether the grid uses what was pressed, { name, text, command, option }
    function handleKey(key) {
        const opens = key.name === "return" || key.command && (key.name === "down" || key.text === "o")
        if (opens) {
            if (selectedIndex >= 0) {
                open(selectedIndex, { command: key.command && key.name === "return", option: key.option })
            }
        } else if (key.command) {
            if (key.name === "up" && trail.length > 0) {
                do {
                    goBack()
                } while (key.option && trail.length > 0)
            } else if (key.text === "+" || key.text === "=") {
                resizeWanted(1)
            } else if (key.text === "-") {
                resizeWanted(-1)
            } else if (key.text === "0") {
                resizeWanted(0)
            } else {
                return false
            }
        } else if (["left", "right", "up", "down", "tab", "backtab"].includes(key.name)) {
            moveSelection(key.name)
        } else if (key.name === "home" || key.name === "end") {
            scrollTo(key.name === "home" ? 0 : lowestY)
        } else if (key.name === "pageup" || key.name === "pagedown") {
            const page = shownRows * shownCellHeight * (key.name === "pageup" ? -1 : 1)
            scrollTo(Math.max(0, Math.min(lowestY, (snap.running ? snap.to : cells.contentY) + page)))
        } else if (key.name === "backspace" && trail.length > 0) {
            goBack()
        } else if (key.text.length === 1 && (key.text.trim() !== "" || typing)) {
            typeToSelect(key.text)
        } else {
            return false
        }
        return true
    }

    // --- Scrolling ----------------------------------------------------------------

    // Moves the view to `goal`, as a scroll comes to rest.
    function scrollTo(goal) {
        snap.stop()
        snap.to = goal
        snap.start()
    }

    // Scrolls the least that brings the entry's row into view.
    function showRowOf(index) {
        const top = Math.floor(index / columns) * shownCellHeight
        if (top < cells.contentY) {
            scrollTo(top)
        } else if (top + shownCellHeight > cells.contentY + cells.height) {
            scrollTo(top + shownCellHeight - cells.height)
        }
    }

    readonly property real lowestY: Math.max(0, cells.contentHeight - cells.height)

    // rests on the next whole row the way the view last went
    function snapToRow(travel) {
        const goal = FolderGridLayout.restingY(cells.contentY, shownCellHeight, lowestY, travel)
        if (Math.abs(goal - cells.contentY) >= 0.5) {
            scrollTo(goal)
        }
    }

    // a notch moves a row at once, a touchpad follows the fingers and rests once they stop
    property real wheelAngle: 0
    property real wheelTravel: 0
    function wheelScroll(wheel) {
        if (!cells.interactive) {
            return
        }
        // a notch on wayland carries pixels too, only a touchpad stroke has a phase
        if (wheel.phase !== Qt.NoScrollPhase) {
            snap.stop()
            if (wheel.pixelDelta.y !== 0) {
                wheelTravel = -Math.sign(wheel.pixelDelta.y)
            }
            cells.contentY = Math.max(0, Math.min(lowestY, cells.contentY - wheel.pixelDelta.y))
            fingersStopped.restart()
            return
        }
        wheelAngle += wheel.angleDelta.y
        const notches = -Math.trunc(wheelAngle / 120)
        if (notches !== 0) {
            wheelAngle += notches * 120
            scrollTo(FolderGridLayout.wheelGoal(snap.running ? snap.to : cells.contentY, notches, shownCellHeight, lowestY))
        }
    }
    Timer {
        id: fingersStopped
        interval: 120
        onTriggered: grid.snapToRow(grid.wheelTravel)
    }

    NumberAnimation {
        id: snap
        target: cells
        property: "contentY"
        duration: grid.looks.scroll_snap_ms ?? 0
        easing.type: ThemeValues.easing(grid.looks.scroll_snap_curve ?? "ease-out")
    }

    // How far a grid that scrolls fades out at its top and bottom.
    readonly property real fadeLength: cells.interactive ? (looks.scroll_fade ?? 0) : 0

    // --- What is drawn --------------------------------------------------------------

    // Presses on the box that hit no entry stay with it.
    MouseArea {
        anchors.fill: parent
    }

    Loader {
        anchors.fill: parent
        sourceComponent: grid.looks.box !== undefined ? picturedBox : plainBox
    }
    Component {
        id: picturedBox
        PiecedBox {
            looks: grid.looks.box
            themeDirectory: grid.themeDirectory
            pointerX: grid.pointerX
            pointerEdge: grid.pointerEdge
        }
    }
    Component {
        id: plainBox
        BoxFrame {
            looks: grid.plainBoxLooks
            pointerX: grid.pointerX
            pointerEdge: grid.pointerEdge
        }
    }

    FolderGridText {
        folderGrid: grid
        text: grid.shownTitle
        color: ThemeValues.color(grid.looks.title_color ?? grid.looks.label_color ?? "#ffffff")
        anchors.horizontalCenter: parent.horizontalCenter
        // Placed by its baseline.
        y: (grid.looks.title_baseline ?? 18) - baselineOffset
    }

    FolderBackButton {
        folderGrid: grid
        visible: grid.trail.length > 0
        onClicked: grid.goBack()
    }

    Flickable {
        id: cells
        y: grid.firstRowTop
        width: grid.width
        height: grid.shownRows * grid.shownCellHeight
        contentHeight: grid.rows * grid.shownCellHeight
        interactive: grid.rows > grid.shownRows
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        property real movedFrom: 0
        onMovementStarted: movedFrom = contentY
        onMovementEnded: grid.snapToRow(contentY - movedFrom)
        onContentYChanged: grid.restAgain()

        TrackpadScroll {
            id: trackpadScroll
            onScrollStarted: snap.stop()
            onScrollSettled: grid.snapToRow()
        }

        // The fade at the top and bottom: the cells drawn through fadeMask.
        layer.enabled: grid.fadeLength > 0
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: fadeMask
            // A soft mask: its alpha, not just above or below a threshold.
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }

        Repeater {
            model: grid.entryCount

            FolderGridCell {
                folderGrid: grid
                icons: themeIcons
                file: index < grid.shownEntries.length ? grid.shownEntries[index] : null
                x: grid.sidePadding + (index % grid.columns) * grid.shownCellWidth
                y: Math.floor(index / grid.columns) * grid.shownCellHeight
                width: grid.shownCellWidth
                height: grid.shownCellHeight
            }
        }
    }

    // the wheel, before the cells' own flick that drifts and turns back
    MouseArea {
        x: cells.x
        y: cells.y
        width: cells.width
        height: cells.height
        acceptedButtons: Qt.NoButton
        onWheel: wheel => grid.wheelScroll(wheel)
    }

    FolderGridText {
        visible: grid.entryCount === 0
        folderGrid: grid
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(grid.firstRowTop + grid.shownCellHeight / 2 - height / 2)
        text: grid.emptyLabel
        color: ThemeValues.color(grid.looks.title_color ?? grid.looks.label_color ?? "#ffffff")
    }

    EdgeFadeMask {
        id: fadeMask
        width: cells.width
        height: cells.height
        fadeLength: grid.fadeLength
    }

    FolderScrollBar {
        folderGrid: grid
        view: cells
        settling: snap.running || trackpadScroll.scrolling
    }
}
