// how far a program has come, in a bar under its dock icon or over the foot of one on a side dock

import QtQuick
import "DockLayout.js" as DockLayout
import "ThemeValues.js" as ThemeValues

Item {
    id: progress

    // from 0 to 1, or -1 for no bar
    property real share: -1
    property bool beside: false
    property int margin: 0
    // from the icon's foot down to the screen's edge
    property real roomBelow: 0
    // the theme's [dock.progress]
    property var looks: ({})

    readonly property var place: DockLayout.progressBar(width + 2 * margin, beside, roomBelow)
    readonly property var colors: looks[beside ? "side" : "bottom"] ?? (beside
        ? { track: ["#ffffff80", "#ebebebcc"], fill: ["#3884db", "#2863b0", "#2256a2", "#234c8b"] }
        : { track: ["#ffffff00", "#ffffffcc"], fill: ["#58b8ff", "#0064ff"], outline: "#0000004d", edge_light: "#ffffff59" })

    visible: share >= 0

    Item {
        id: bar
        x: progress.place.x - progress.margin
        // an icon has its margin beside it on a side dock, and above it on the others
        y: progress.height + (progress.beside ? progress.margin : 0) + progress.place.y
        width: progress.place.width
        height: progress.place.height

        // one pixel lower than the outline and seen under its lower half only
        Item {
            visible: progress.colors.edge_light !== undefined
            y: Math.ceil(bar.height / 2) + 1
            width: parent.width
            height: bar.height + 1 - y
            clip: true
            Rectangle {
                y: 1 - parent.y
                width: bar.width
                height: bar.height
                radius: height / 2
                color: "transparent"
                border.color: ThemeValues.color(progress.colors.edge_light ?? "#00000000")
            }
        }
        Fill {
            anchors.fill: parent
            fill: ({ gradient: progress.colors.track, radius: bar.height / 2 })
        }
        Fill {
            x: progress.place.inset
            y: progress.place.inset
            height: bar.height - 2 * progress.place.inset
            width: DockLayout.progressWidth(progress.share, bar.width, bar.height, progress.place.inset)
            visible: progress.share > 0
            fill: ({ gradient: progress.colors.fill, radius: height / 2 })
        }
        Rectangle {
            anchors.fill: parent
            visible: progress.colors.outline !== undefined
            radius: height / 2
            color: "transparent"
            border.color: ThemeValues.color(progress.colors.outline ?? "#00000000")
        }
    }
}
