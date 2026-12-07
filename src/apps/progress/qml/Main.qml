// looks from progress_window over theme_installer, words from the config's progress table

import QtQml
import QtQuick
import QtQuick.Window
import "../../../shell" as Shell
import "../../../shell/ThemeValues.js" as ThemeValues

Window {
    id: window

    readonly property var theme: settings.theme
    readonly property var looks: Object.assign({}, theme.theme_installer ?? {}, theme.progress_window ?? {})
    readonly property var fonts: theme.fonts
    readonly property string themeDirectory: settings.theme_directory
    readonly property var words: ((settings.config ?? {}).progress ?? {}).words ?? {}

    readonly property int margin: looks.content_margin ?? 22
    readonly property int iconSize: looks.news_icon_size ?? 64
    readonly property bool running: task.state === "running" || task.state === "idle"
    property bool showDetails: false
    property bool quitting: false

    readonly property int wantedWidth: looks.progress_window_width ?? 520
    readonly property int wantedHeight: Math.max(1, Math.ceil(content.implicitHeight))

    title: request.title
    width: wantedWidth
    minimumWidth: wantedWidth
    maximumWidth: wantedWidth
    height: wantedHeight
    minimumHeight: wantedHeight
    maximumHeight: wantedHeight
    visible: true
    color: ThemeValues.color(looks.background?.color ?? "#efefef")

    function outcome() {
        if (task.state === "done") {
            return words.finished ?? "Finished."
        }
        if (task.state === "stopped") {
            return words.stopped ?? "Stopped."
        }
        return (words.failed ?? "Failed with exit code %1.").arg(task.exitCode)
    }

    Connections {
        target: task
        function onFinished() {
            if (task.state === "failed") {
                window.showDetails = true
            }
            if (window.quitting || request.closeWhenDone) {
                Qt.quit()
            }
        }
    }

    onClosing: close => {
        if (window.running) {
            close.accepted = false
            window.quitting = true
            task.stop()
        }
    }

    Column {
        id: content
        width: parent.width
        topPadding: window.margin

        Item {
            width: parent.width
            height: Math.max(iconImage.height, summary.implicitHeight)

            Image {
                id: iconImage
                x: window.margin
                width: window.iconSize
                height: window.iconSize
                sourceSize: Qt.size(width * Screen.devicePixelRatio, height * Screen.devicePixelRatio)
                source: "image://theme-icon/" + request.icon
            }

            Column {
                id: summary
                anchors { left: iconImage.right; leftMargin: window.margin * 0.75; right: parent.right; rightMargin: window.margin }
                spacing: (window.looks.paragraph_gap ?? 12) / 2

                Text {
                    width: parent.width
                    text: request.title
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    font.family: window.fonts.theme_installer_heading.family
                    font.pixelSize: window.fonts.theme_installer_heading.size
                    font.bold: window.fonts.theme_installer_heading.bold ?? false
                    color: ThemeValues.color(window.looks.text_color)
                }
                BodyText {
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                    text: task.status || (window.running ? (window.words.working ?? "Working…") : "")
                    visible: text !== ""
                }
                Item {
                    width: parent.width
                    height: window.looks.progress_height

                    ProgressBar {
                        visible: !window.running || task.fraction >= 0
                        fraction: window.running ? task.fraction : 1
                    }
                    BusyBar {
                        visible: window.running && task.fraction < 0
                    }
                }
                BodyText {
                    secondary: true
                    wrapMode: Text.NoWrap
                    // a line's height before the end, so nothing moves
                    text: window.running ? " " : window.outcome()
                }
            }
        }

        Item {
            id: disclosure
            x: window.margin
            width: parent.width - 2 * window.margin
            height: 2 * window.margin

            Row {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: window.showDetails ? "▼" : "▶"
                    font.pixelSize: window.fonts.theme_installer_text.size * 0.75
                    color: ThemeValues.color(window.looks.secondary_text_color)
                }
                BodyText {
                    width: implicitWidth
                    wrapMode: Text.NoWrap
                    text: window.words.details ?? "Details"
                }
            }
            MouseArea {
                anchors.fill: parent
                onClicked: window.showDetails = !window.showDetails
            }
        }

        LogView {
            x: window.margin
            width: parent.width - 2 * window.margin
            height: window.showDetails ? (window.looks.progress_log_height ?? 240) : 0
            visible: window.showDetails
        }

        Item {
            width: parent.width
            height: window.looks.button_bar_height ?? 56

            Shell.PushButton {
                id: actionButton
                anchors { right: parent.right; rightMargin: window.margin; verticalCenter: parent.verticalCenter }
                looks: window.theme.dialog
                fonts: window.fonts
                themeDirectory: window.themeDirectory
                isDefault: !window.running
                width: wantedWidth
                text: window.running ? (window.words.stop ?? "Stop") : (window.words.close ?? "Close")
                onClicked: window.running ? task.stop() : window.close()
            }
        }
    }

    Shortcut {
        sequences: ["Return", "Enter"]
        enabled: !window.running
        onActivated: window.close()
    }
    Shortcut {
        sequence: "Escape"
        onActivated: actionButton.clicked()
    }
}
