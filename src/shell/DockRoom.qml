// what a bottom dock keeps free of windows on one screen, apart from the dock's own window
// so that windows stay where they are while the dock is on its way

import QtQuick
import Quickshell
import Quickshell.Wayland

PanelWindow {
    id: keeper

    required property real room

    anchors.bottom: true
    implicitWidth: 1
    implicitHeight: 1
    exclusiveZone: room
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "mavernix-dock-room"
    color: "transparent"
    mask: Region {}

    visible: keepShown.canShow
    KeepShown {
        id: keepShown
        target: keeper
    }
}
