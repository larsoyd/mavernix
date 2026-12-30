// the shadows cast behind the dock's icons, or the part of them that lies in this item

import QtQuick

Item {
    id: shadows

    required property var owner
    // the dock's places, null for no shadows
    required property var places
    required property var icons
    // the screen's edge, down this item
    required property real edge
    property real strength: 1

    readonly property var looks: owner.looks.icon_shadow

    Repeater {
        model: shadows.places
        DockIconEffect {
            drawnWidth: shadows.owner.drawnIconSize
            required property int index
            required property string modelData
            readonly property var place: shadows.owner.placeOf(modelData)
            readonly property var tile: shadows.owner.tileOf(modelData)
            // the icon's lower edge, down this item
            readonly property real foot: shadows.edge - shadows.owner.base - (tile?.lift ?? 0)

            visible: !place.isSeparator && shadows.looks !== undefined
            side: shadows.owner.side
            iconSource: tile?.iconSource ?? ""
            stackEntries: tile?.shownStackEntries ?? []
            icons: shadows.icons
            previewFrame: shadows.owner.previewFrame
            tint: shadows.looks?.color ?? "#00000000"
            opacity: (tile?.shownShare ?? 1) * shadows.strength
            blurRadius: shadows.looks?.blur ?? 0

            // strip x runs down the screen on either side
            x: (tile?.iconX ?? 0) + (shadows.owner.sideways ? (shadows.looks?.drop ?? 0) : 0)
            iconScale: tile?.iconScale ?? 1
            iconMiddle: foot - (tile?.iconSize ?? 0) / 2
            width: tile?.iconSize ?? 0
            y: foot - (shadows.looks?.raise ?? 0) - height
        }
    }
}
