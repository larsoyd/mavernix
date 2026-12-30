// the badge on an icon in the app grid, made only for one that has something to say

import QtQuick

Loader {
    id: maker

    required property var appGrid
    required property string label

    active: label !== ""
    sourceComponent: DockBadge {
        label: maker.label
        looks: maker.appGrid.badgeLooks
        drawnSide: maker.width
    }
}
