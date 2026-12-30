// one program in the app grid, on a page or in an open folder

import QtQuick
import Quickshell
import "ApplicationName.js" as ApplicationName
import "StartProgram.js" as StartProgram

Item {
    id: cell

    required property var appGrid
    required property var entry
    // counted in appGrid.iconsWaiting while on the page shown
    property bool counted: false

    readonly property real iconSize: appGrid.fit.iconSize
    // from the icon's top to its name's baseline
    readonly property real labelBaseline: iconSize + appGrid.labelGap
    readonly property string badge: appGrid.badges[entry?.id] ?? ""

    width: appGrid.fit.columnPitch
    height: appGrid.fit.rowPitch

    // the icon and its badge, which fade as one
    Item {
        anchors.horizontalCenter: parent.horizontalCenter
        width: cell.iconSize
        height: cell.iconSize
        opacity: press.dragging ? 0.3 : (press.pressed ? 0.6 : 1)
        layer.enabled: opacity < 1 && cell.badge !== ""

        Image {
            id: icon
            anchors.fill: parent
            sourceSize: Qt.size(width, height)
            // off the main thread as there is one per program, but not quickshell's stand-ins
            asynchronous: !source.toString().startsWith("image://icon/")
            source: cell.entry !== null ? cell.appGrid.iconFor(cell.entry) : ""

            readonly property bool waiting: cell.counted && status === Image.Loading
            onWaitingChanged: cell.appGrid.iconsWaiting += waiting ? 1 : -1
            Component.onCompleted: {
                if (waiting) {
                    cell.appGrid.iconsWaiting += 1
                }
            }
            Component.onDestruction: {
                if (waiting) {
                    cell.appGrid.iconsWaiting -= 1
                }
            }
        }

        AppGridBadge {
            anchors.fill: parent
            appGrid: cell.appGrid
            label: cell.badge
        }
    }

    AppGridLabel {
        appGrid: cell.appGrid
        baselineY: cell.labelBaseline
        text: cell.entry !== null ? ApplicationName.of(cell.entry, cell.appGrid.choices) : ""
    }

    MouseArea {
        id: press
        // only the icon and its name, a press between icons closes the grid
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        anchors.horizontalCenter: parent.horizontalCenter
        width: cell.iconSize + 24
        height: cell.labelBaseline + 6

        readonly property real dragStartDistance: 8
        property real pressedX: 0
        property real pressedY: 0
        readonly property bool dragging: cell.entry !== null && cell.appGrid.draggedEntry === cell.entry
        // the press that ended a drag is no click
        property bool wasDragged: false

        onPressed: mouse => {
            pressedX = mouse.x
            pressedY = mouse.y
            wasDragged = false
            if (mouse.button === Qt.RightButton) {
                const point = mapToItem(null, mouse.x, mouse.y)
                cell.appGrid.openMenu(cell.entry, point.x, point.y)
            }
        }
        onPositionChanged: mouse => {
            if (!pressed) {
                return
            }
            if (!dragging && Math.hypot(mouse.x - pressedX, mouse.y - pressedY) < dragStartDistance) {
                return
            }
            cell.appGrid.draggedEntry = cell.entry
            wasDragged = true
            // the grid's window covers the screen so its places are screen places
            const point = mapToItem(null, mouse.x, mouse.y)
            cell.appGrid.dragMoved(cell.entry, icon.source, point.x, point.y)
        }
        onReleased: {
            if (dragging) {
                cell.appGrid.draggedEntry = null
                cell.appGrid.dragEnded()
            }
        }
        onCanceled: {
            if (dragging) {
                cell.appGrid.draggedEntry = null
                cell.appGrid.dragGivenUp()
            }
        }
        onClicked: mouse => {
            if (wasDragged || mouse.button === Qt.RightButton) {
                return
            }
            StartProgram.start(Quickshell, cell.entry, null)
            cell.appGrid.close()
        }
    }
}
