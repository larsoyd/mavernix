// the badge with a number at the top right of a dock icon, laid over an item as large as the icon

import QtQuick

Item {
    id: badge

    property string label: ""
    // the theme's [dock.badge]
    property var looks: ({})
    // drawn once at this size and shrunk from there, as the icon is
    required property real drawnSide

    visible: label !== ""

    Image {
        id: fullSize
        visible: false
        sourceSize.width: badge.drawnSide * Screen.devicePixelRatio
        sourceSize.height: badge.drawnSide * Screen.devicePixelRatio
        source: badge.label === "" ? "" : "image://dock-badge/"
                + encodeURIComponent(JSON.stringify({ label: badge.label, looks: badge.looks }))
    }

    ShaderEffect {
        anchors.fill: parent
        fragmentShader: "lanczos.frag.qsb"
        property var source: fullSize
    }
}
