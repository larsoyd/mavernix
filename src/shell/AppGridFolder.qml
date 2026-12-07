// an open folder in the app grid, a band across the screen as Launchpad opens one

import QtQuick
import QtQuick.Shapes
import "ThemeValues.js" as ThemeValues

Item {
    id: band

    required property var appGrid
    required property var folder
    // AppGridLayout.folderBand's { top, height, shift } for the folder fully open
    required property var place
    // 0 shut to 1 open
    required property real opening
    // the middle of the folder's tile, where the arrow points
    required property real arrowX
    // the programs go before the band closes
    property bool contentShown: true

    readonly property var looks: appGrid.looks.folder ?? ({})
    readonly property real bandTop: Math.round(place.top + place.shift * (1 - opening))
    readonly property real bandHeight: Math.round(place.height * opening)
    readonly property color fill: ThemeValues.color(looks.fill ?? "#00000040")
    readonly property color line: ThemeValues.color(looks.line ?? "#ffffff59")
    readonly property real iconTopInRow: appGrid.fit.firstIconTop - appGrid.fit.gridTop

    visible: opening > 0

    function picture(key) {
        return visible && looks[key] !== undefined ? "file://" + appGrid.themeDirectory + "/" + looks[key] : ""
    }

    Rectangle {
        y: band.bandTop
        width: parent.width
        height: band.bandHeight
        color: band.fill
    }

    Item {
        y: band.bandTop
        width: parent.width
        height: band.bandHeight
        clip: true
        opacity: band.contentShown ? 1 : 0

        // a press in the band is not one outside it
        MouseArea {
            anchors.fill: parent
        }

        Text {
            id: shadow
            x: title.x + 1
            y: title.y + 2
            width: title.width
            elide: Text.ElideRight
            text: title.text
            font: title.font
            color: ThemeValues.color(band.appGrid.looks.label_shadow_color ?? "#00000000")
        }
        Text {
            id: title
            x: band.appGrid.fit.side + Math.round((band.appGrid.fit.columnPitch - band.appGrid.fit.iconSize) / 2)
            y: band.place.titleRoom - baselineOffset
            width: band.width - 2 * x
            elide: Text.ElideRight
            text: band.folder.title
            color: ThemeValues.color(band.appGrid.looks.label_color ?? "#ffffff")
            font.family: band.appGrid.theme.fonts.app_grid_label.family
            font.pixelSize: band.looks.title_size ?? 18
            font.bold: true
        }

        Repeater {
            model: band.folder.entries
            AppGridCell {
                required property var modelData
                required property int index
                appGrid: band.appGrid
                entry: modelData
                x: band.appGrid.fit.side + (index % band.appGrid.columns) * width
                y: band.place.titleRoom + band.iconTopInRow + Math.floor(index / band.appGrid.columns) * height
            }
        }
    }

    // --- The edges: a light line each, shading into the band ---------------------

    readonly property real topLineRow: looks.top_line_row ?? 0
    readonly property real arrowWidth: arrowPicture.status === Image.Ready ? arrowPicture.width : 2 * arrowHeight
    readonly property real arrowHeight: looks.arrow_height ?? 21
    readonly property real arrowLeft: Math.round(arrowX - arrowWidth / 2)

    Item {
        y: band.bandTop - band.topLineRow
        width: parent.width

        Image {
            id: topEdge
            width: band.arrowLeft
            fillMode: Image.TileHorizontally
            source: band.picture("top_edge")
        }
        Image {
            x: band.arrowLeft + band.arrowWidth
            width: band.width - x
            fillMode: Image.TileHorizontally
            source: topEdge.source
        }
        Image {
            id: arrowPicture
            x: band.arrowLeft
            source: band.picture("arrow")
        }
    }

    // the band's fill in the arrow, which the arrow's art shades but does not fill
    Shape {
        y: band.bandTop
        width: parent.width
        z: -1
        ShapePath {
            strokeColor: "transparent"
            fillColor: band.fill
            startX: band.arrowX - band.arrowHeight - 0.5
            startY: 0
            PathLine { x: band.arrowX; y: -band.arrowHeight }
            PathLine { x: band.arrowX + band.arrowHeight + 0.5; y: 0 }
        }
    }

    // drawn when the theme has no edge pictures or they are missing
    Shape {
        visible: arrowPicture.status !== Image.Ready || topEdge.status !== Image.Ready
        y: band.bandTop
        width: parent.width
        ShapePath {
            strokeColor: band.line
            strokeWidth: 1
            fillColor: "transparent"
            startX: 0
            startY: 0.5
            PathLine { x: band.arrowLeft; y: 0.5 }
            PathLine { x: band.arrowLeft + band.arrowWidth / 2; y: 0.5 - band.arrowHeight }
            PathLine { x: band.arrowLeft + band.arrowWidth; y: 0.5 }
            PathLine { x: band.width; y: 0.5 }
        }
    }

    readonly property real bottomLineRow: looks.bottom_line_row ?? 0

    Image {
        id: bottomEdge
        y: band.bandTop + band.bandHeight - band.bottomLineRow
        width: parent.width
        fillMode: Image.TileHorizontally
        source: band.picture("bottom_edge")
    }
    Rectangle {
        visible: bottomEdge.status !== Image.Ready
        y: band.bandTop + band.bandHeight
        width: parent.width
        height: 1
        color: band.line
    }
}
