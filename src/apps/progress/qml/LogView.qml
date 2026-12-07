// keeps the newest line in sight unless the reader scrolled up

import QtQuick
import "../../../shell" as Shell
import "../../../shell/ThemeValues.js" as ThemeValues

Shell.Fill {
    fill: window.looks.pane
    themeDirectory: window.themeDirectory

    readonly property int inset: Math.round((window.looks.pane_padding ?? 18) / 2)

    ListView {
        id: lines
        anchors { fill: parent; margins: parent.inset }
        clip: true
        model: task.log
        boundsBehavior: Flickable.StopAtBounds
        property bool following: true
        onMovementEnded: following = atYEnd
        function follow() {
            if (following && visible && height > 0) {
                Qt.callLater(positionViewAtEnd)
            }
        }
        onCountChanged: follow()
        onContentHeightChanged: follow()
        onVisibleChanged: follow()
        onHeightChanged: follow()

        delegate: Text {
            required property string line
            width: ListView.view.width
            text: line
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            font.family: request.logFamily
            font.pixelSize: Math.round(window.fonts.theme_installer_text.size * 0.85)
            color: ThemeValues.color(window.looks.text_color)
        }
    }

    BodyText {
        anchors.centerIn: parent
        width: implicitWidth
        visible: lines.count === 0
        secondary: true
        text: window.words.no_output ?? "No output yet."
    }
}
