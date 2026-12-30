// whether the desktop's icons are away because a window is open on their screen,
// and how much of them shows while they fade out and back in

import QtQuick

Item {
    id: aside

    required property bool wanted
    // false until the open windows are known, when icons that show would flash behind them
    required property bool known
    required property bool windowOpen
    // a drag, a rename or a menu keeps the icons it is about
    required property bool inUse
    required property int duration

    readonly property bool away: wanted && (windowOpen || !known) && !inUse

    property real strength: away ? 0 : 1
    Behavior on strength {
        NumberAnimation {
            duration: aside.duration
            easing.type: Easing.Bezier
            easing.bezierCurve: [0.42, 0, 0.58, 1, 1, 1]
        }
    }
}
