// tells once when a press of the mouse on an entry has pulled it more than 10 pixels away
// a finger scrolls instead

import QtQuick

Connections {
    id: carry

    // the entry's MouseArea
    required property var press
    signal pulled(point at)

    property point from: Qt.point(0, 0)
    property bool waits: false

    target: press
    function onPressed(mouse) {
        press.preventStealing = mouse.source === Qt.MouseEventNotSynthesized
        waits = press.preventStealing && mouse.button === Qt.LeftButton
        from = Qt.point(mouse.x, mouse.y)
    }
    function onPositionChanged(mouse) {
        if (waits && press.pressed && Math.hypot(mouse.x - from.x, mouse.y - from.y) > 10) {
            waits = false
            pulled(from)
        }
    }
    function onReleased() {
        waits = false
    }
}
