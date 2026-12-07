// same fills as the theme installer's bar

import QtQuick
import "../../../shell" as Shell

Item {
    property real fraction: 0

    width: parent ? parent.width : 0
    height: window.looks.progress_height

    Shell.Fill {
        anchors.fill: parent
        fill: window.looks.progress_track
        themeDirectory: window.themeDirectory
    }
    Shell.Fill {
        width: Math.max(height, parent.width * parent.fraction)
        height: parent.height
        visible: parent.fraction > 0
        fill: window.looks.progress_fill
        themeDirectory: window.themeDirectory
    }
}
