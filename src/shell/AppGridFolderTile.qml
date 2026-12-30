// a folder in the app grid: Launchpad's dark tile with its first nine
// programs in a little three by three grid, and the folder's name

import QtQuick
import "DockCounts.js" as DockCounts
import "ThemeValues.js" as ThemeValues

Item {
    id: tile

    required property var appGrid
    required property var folder
    // the name goes while the folder is open, its band carries it instead
    property real labelOpacity: 1

    readonly property real iconSize: appGrid.fit.iconSize
    readonly property var looks: appGrid.looks.folder ?? ({})
    // Launchpad insets the tile by a tenth and fits three rows of three, two apart, 32 at most
    readonly property int inset: Math.floor(iconSize * 0.1)
    readonly property int spacing: 2
    readonly property int miniSize: Math.max(1, Math.min(32, Math.floor((iconSize - 2 * inset - 2 * spacing) / 3)))

    signal clicked()

    width: appGrid.fit.columnPitch
    height: appGrid.fit.rowPitch

    Item {
        id: art
        anchors.horizontalCenter: parent.horizontalCenter
        width: tile.iconSize
        height: tile.iconSize
        opacity: press.pressed ? 0.6 : 1

        Image {
            id: picture
            anchors.fill: parent
            sourceSize: Qt.size(width, height)
            source: tile.looks.tile !== undefined ? "file://" + tile.appGrid.themeDirectory + "/" + tile.looks.tile : ""
        }
        // drawn when the theme names no picture or its file is missing
        Rectangle {
            visible: picture.status !== Image.Ready
            anchors.fill: parent
            anchors.margins: Math.round(tile.iconSize / 32)
            radius: Math.round(tile.iconSize / 5)
            color: ThemeValues.color(tile.looks.tile_fill ?? "#00000050")
            border.width: Math.max(1, Math.round(tile.iconSize / 40))
            border.color: ThemeValues.color(tile.looks.tile_rim ?? "#ffffffb0")
        }

        // placed as a full three by three, so a folder of fewer fills from the top left
        Grid {
            readonly property int block: 3 * tile.miniSize + 4 * tile.spacing
            x: Math.round((tile.iconSize - block) / 2)
            y: x
            columns: 3
            spacing: 2 * tile.spacing
            Repeater {
                model: tile.folder.entries.slice(0, 9)
                Image {
                    required property var modelData
                    width: tile.miniSize
                    height: tile.miniSize
                    sourceSize: Qt.size(width, height)
                    asynchronous: !source.toString().startsWith("image://icon/")
                    source: tile.appGrid.iconFor(modelData)
                }
            }
        }
    }

    // stands out over the tile's corner, further than a program's
    AppGridBadge {
        x: art.x + Math.round(tile.iconSize * 0.123)
        y: -Math.round(tile.iconSize * 0.1)
        width: tile.iconSize
        height: tile.iconSize
        opacity: art.opacity
        appGrid: tile.appGrid
        label: DockCounts.sum(tile.folder.entries.map(entry => tile.appGrid.badges[entry.id] ?? ""))
    }

    AppGridLabel {
        appGrid: tile.appGrid
        baselineY: tile.iconSize + tile.appGrid.labelGap
        text: tile.folder.title
        opacity: tile.labelOpacity
    }

    MouseArea {
        id: press
        anchors.horizontalCenter: parent.horizontalCenter
        width: tile.iconSize + 24
        height: tile.iconSize + tile.appGrid.labelGap + 6
        onClicked: tile.clicked()
    }
}
