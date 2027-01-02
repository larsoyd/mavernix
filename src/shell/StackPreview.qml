// an entry of an open folder shown large beside it, or its icon with what there is to say about it
// a picture and a rendered page shrink to the room, text wraps and is cut at the foot

import QtQuick
import Shell.Native
import "FolderKeys.js" as FolderKeys
import "StackPreviewLayout.js" as StackPreviewLayout
import "ThemeValues.js" as ThemeValues

Item {
    id: preview

    required property var settings
    // the looks of a menu's box
    required property var boxLooks
    required property var icons
    property var words: ({})
    // { name, icon, genericIcon } and its file on the disk, null for none
    property var entry: null
    property string path: ""
    // the entry's box and what the preview may cover, { x, y, width, height }
    property var aim: ({ x: 0, y: 0, width: 0, height: 0 })
    property var free: ({ x: 0, y: 0, width: 1, height: 1 })

    readonly property var looks: Object.assign({}, boxLooks, { pointer: { width: 22, height: 11 } })
    readonly property var face: settings.theme.fonts.interface
    readonly property var ink: ThemeValues.color(boxLooks.text_color ?? "#000000")
    readonly property real frame: 3

    FileLook {
        id: look
        path: preview.entry !== null ? preview.path : ""
    }
    readonly property var facts: look.facts
    readonly property string shows: facts.shows ?? ""
    // a page that cannot be drawn leaves the icon
    readonly property bool drawn: shows === "picture" && picture.status !== Image.Error
        || shows === "rendered" && picture.status === Image.Ready
    readonly property bool written: shows === "text" && facts.excerpt !== ""
    // a slow picture or page shows the icon meanwhile
    readonly property bool ready: shows !== "" && (waited || picture.status !== Image.Loading
                                                   && (shows !== "rendered" || facts.whole))
    property bool waited: false
    Timer {
        id: patience
        interval: 400
        onTriggered: preview.waited = true
    }
    onEntryChanged: {
        waited = false
        patience.restart()
    }

    readonly property var wanted: {
        if (drawn) {
            const size = shows === "picture" ? Qt.size(facts.width, facts.height) : picture.implicitSize
            return { width: size.width / Screen.devicePixelRatio + 2 * frame, height: size.height / Screen.devicePixelRatio + 2 * frame }
        }
        return written ? { width: page.implicitWidth + 2 * page.inset, height: page.implicitHeight + 2 * page.inset }
                       : { width: card.width, height: card.height }
    }
    readonly property var place: StackPreviewLayout.place(aim, wanted, free, looks.pointer.height, drawn)
    x: place.x
    y: place.y
    width: place.width
    height: place.height

    visible: opacity > 0
    opacity: entry !== null && ready ? 1 : 0
    Behavior on opacity {
        NumberAnimation { duration: 120 }
    }

    BoxFrame {
        looks: preview.looks
        pointerX: preview.place.tipY
        pointerEdge: preview.place.edge
    }

    Image {
        id: picture
        readonly property size implicitSize: Qt.size(implicitWidth, implicitHeight)
        anchors.fill: parent
        anchors.margins: preview.frame
        visible: preview.drawn
        asynchronous: true
        autoTransform: true
        fillMode: Image.PreserveAspectFit
        source: preview.shows === "picture" ? FolderKeys.addressOf(preview.path)
            : preview.facts.page ?? false ? "image://thumbnail/" + encodeURIComponent(preview.path) + "?large" : ""
        // never read larger than the screen can show it
        sourceSize: preview.shows === "picture" && preview.facts.width > mostSide ? Qt.size(mostSide, 0) : undefined
        readonly property int mostSide: Math.ceil(preview.free.width * Screen.devicePixelRatio)
    }

    Text {
        id: page
        readonly property real inset: 10
        visible: preview.written
        x: inset
        y: inset
        width: Math.min(implicitWidth, 620)
        height: parent.height - 2 * inset
        text: preview.written ? preview.facts.excerpt : ""
        textFormat: Text.PlainText
        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
        elide: Text.ElideRight
        color: preview.ink
        font.family: preview.settings.theme.fonts.monospace?.family ?? "monospace"
        font.pixelSize: preview.settings.theme.fonts.monospace?.size ?? 12
    }

    Item {
        id: card
        visible: !preview.drawn && !preview.written
        readonly property real textLeft: 147
        width: Math.ceil(textLeft + Math.max(name.width, type.width, size.width, modified.width) + 11)
        height: 146

        Image {
            x: 9
            y: 9
            width: 128
            height: 128
            source: preview.entry !== null ? preview.icons.forFolderEntry(preview.entry) : ""
            sourceSize: Qt.size(128 * Screen.devicePixelRatio, 128 * Screen.devicePixelRatio)
            asynchronous: !source.toString().startsWith("image://icon/")
        }
        component Line: Text {
            x: card.textLeft
            width: Math.min(implicitWidth, 300)
            elide: Text.ElideMiddle
            textFormat: Text.PlainText
            color: preview.ink
            font.family: preview.face.family
            font.pixelSize: preview.face.size
        }
        // placed by their baselines
        Line {
            id: name
            y: 24 - baselineOffset
            text: preview.entry?.name ?? ""
            font.pixelSize: preview.face.size + 4
            font.bold: true
        }
        Line {
            id: type
            y: 47 - baselineOffset
            text: preview.facts.type ?? ""
        }
        Line {
            id: size
            y: 69 - baselineOffset
            text: {
                const bytes = preview.facts.whole ?? false ? look.sizeText(preview.facts.bytes) : ""
                if (preview.shows !== "folder") {
                    return bytes
                }
                const items = preview.facts.items === 1 ? (preview.words.preview_item ?? "1 item")
                    : (preview.words.preview_items ?? "%1 items").arg(preview.facts.items)
                return bytes !== "" ? bytes + ", " + items : items
            }
        }
        Line {
            id: modified
            y: 91 - baselineOffset
            text: preview.facts.modified === undefined ? ""
                : (preview.words.preview_modified ?? "Last modified %1").arg(
                    preview.facts.modified.toLocaleString(Qt.locale(), Locale.ShortFormat))
        }
    }
}
