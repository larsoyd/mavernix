// one screen of ProgramWindows: its windows move from where they stand to a grid, all others fade

import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Wayland
import Shell.Native
import "ProgramWindowsLayout.js" as Layout
import "ThemeValues.js" as ThemeValues

PanelWindow {
    id: page

    // the ProgramWindows it belongs to
    required property var owner

    readonly property bool isHome: owner.home !== null && screen !== null && owner.home.name === screen.name
    readonly property var looks: owner.looks
    readonly property var programLooks: looks.program ?? ({})
    readonly property string themeDirectory: owner.settings.theme_directory
    readonly property var here: owner.windows.filter(window => window.screen === screen?.name && !window.minimized)
    readonly property var own: here.filter(window => owner.ownWindows.includes(window))
    readonly property var others: here.filter(window => !owner.ownWindows.includes(window))

    readonly property real titleHeight: programLooks.title_height ?? 23
    readonly property real bandHeight: isHome && owner.bandItems.length > 0 ? (programLooks.band_height ?? 128) : 0
    readonly property real bandGap: bandHeight > 0 ? 25 : 0
    readonly property rect area: {
        const room = isHome ? owner.dockRoom : ({ left: 0, right: 0, bottom: 0 })
        const wide = screen?.width ?? 0, high = screen?.height ?? 0
        return Qt.rect(room.left, 0, wide - room.left - room.right, high - room.bottom - bandHeight - bandGap)
    }
    readonly property var places: Layout.place(own, area, titleHeight)

    readonly property var windowTargets: own.map(window => Object.assign({ key: "w" + window.id, title: window.title },
        places[window.id] ?? ({ x: window.x, y: window.y, width: window.width, height: window.height })))
    readonly property var allTargets: windowTargets.concat(owner.bandItems.map((item, number) =>
        ({ key: item.key, title: item.title, x: band.x + number * band.pitch - band.contentX, y: band.y, width: band.pitch, height: band.height })))
    Binding {
        target: page.owner
        property: "targets"
        value: page.allTargets
        when: page.isHome
    }

    visible: owner.showing && keepShown.canShow
    KeepShown {
        id: keepShown
        target: page
    }
    anchors {
        left: true
        right: true
        top: true
        bottom: true
    }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "mavernix-program-windows"
    // under what the shell raises, which the dock is meanwhile
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: owner.open && isHome ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    color: "transparent"

    // its first frame can come while another surface is still being made
    readonly property int framesNeeded: 2
    property int frames: 0
    Connections {
        target: page.owner
        function onSettlingChanged() {
            page.frames = 0
        }
        function onMenuShowsChanged() {
            page.frames = 0
        }
    }
    Connections {
        target: page.owner.settling ? page.contentItem.Window.window : null
        function onFrameSwapped() {
            page.frames += 1
            if (page.frames === page.framesNeeded && !page.owner.menuShows) {
                page.owner.pageDrawn()
            } else {
                page.contentItem.Window.window?.update()
            }
        }
    }

    Item {
        anchors.fill: parent
        focus: true
        Keys.onPressed: event => page.owner.key(event)
        Keys.onReleased: event => page.owner.released(event)
    }

    Fill {
        anchors.fill: parent
        fill: page.owner.desktopFill
        themeDirectory: page.themeDirectory
    }
    Repeater {
        model: page.others
        Image {
            required property var modelData
            x: modelData.x
            y: modelData.y
            width: modelData.width
            height: modelData.height
            source: modelData.picture
            opacity: 1 - page.owner.shown
        }
    }
    Rectangle {
        anchors.fill: parent
        color: ThemeValues.color(page.programLooks.veil ?? "#00000099")
        opacity: page.owner.shown
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onClicked: page.owner.close()
    }

    component Title: Text {
        property real room: 0
        readonly property var face: page.owner.settings.theme.fonts.window_overview_label ?? page.owner.settings.theme.fonts.interface
        width: Math.min(implicitWidth, room)
        elide: Text.ElideMiddle
        color: ThemeValues.color(page.looks.label_color ?? "#ffffff")
        style: page.looks.label_shadow_color !== undefined ? Text.Raised : Text.Normal
        styleColor: ThemeValues.color(page.looks.label_shadow_color ?? "#00000000")
        font.family: face.family
        font.pixelSize: page.programLooks.title_size ?? 12
        font.bold: true
    }
    // what is chosen has a rim around its picture
    component Chosen: Fill {
        property string key: ""
        readonly property real reach: page.looks.selection_reach ?? 4
        visible: key !== "" && page.owner.selected === key && page.owner.open && page.owner.blinks % 2 === 0
        anchors.fill: parent
        anchors.margins: -reach
        fill: page.looks.selection ?? ({ color: "#00000000", radius: 4, border: { color: "#ffffff", width: 3 } })
        themeDirectory: page.themeDirectory
        opacity: page.programLooks.selection_opacity ?? 0.8
    }
    component Shadow: RectangularShadow {
        readonly property var cast: page.programLooks.shadow ?? ({ color: "#00000080", blur: 24, drop: 8 })
        anchors.fill: parent
        color: ThemeValues.color(cast.color)
        blur: cast.blur
        offset: Qt.vector2d(0, cast.drop)
    }
    component Choosing: MouseArea {
        required property string key
        enabled: page.owner.open
        hoverEnabled: true
        onEntered: page.owner.selected = key
        onClicked: page.owner.choose(key)
    }

    Repeater {
        model: page.own
        Item {
            id: windowItem
            required property var modelData
            readonly property string key: "w" + modelData.id
            readonly property var place: page.places[modelData.id]
                ?? ({ x: modelData.x, y: modelData.y, width: modelData.width, height: modelData.height })
            readonly property real share: page.owner.arrived
            opacity: page.owner.changedProgram ? share : 1
            x: modelData.x + (place.x - modelData.x) * share
            y: modelData.y + (place.y - modelData.y) * share
            width: modelData.width + (place.width - modelData.width) * share
            height: modelData.height + (place.height - modelData.height) * share

            Shadow {}
            Chosen { key: windowItem.key }
            Image {
                anchors.fill: parent
                source: windowItem.modelData.picture
                mipmap: true
            }
            Title {
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height + 4
                room: windowItem.place.titleRoom ?? parent.width
                text: windowItem.modelData.title
                opacity: page.owner.shown
            }
            Choosing {
                anchors.fill: parent
                key: windowItem.key
            }
        }
    }

    // black and white hairlines that fade to both ends
    Item {
        visible: page.bandHeight > 0
        x: page.area.x
        y: page.area.y + page.area.height + 8
        width: page.area.width
        height: 2
        opacity: page.owner.shown
        Repeater {
            model: ["#33000000", "#33ffffff"]
            Rectangle {
                id: hairline
                required property string modelData
                required property int index
                y: index
                width: parent.width
                height: 1
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Qt.alpha(hairline.modelData, 0) }
                    GradientStop { position: 0.5; color: hairline.modelData }
                    GradientStop { position: 1; color: Qt.alpha(hairline.modelData, 0) }
                }
            }
        }
    }
    ListView {
        id: band
        readonly property real pitch: page.programLooks.band_pitch ?? 168
        visible: page.bandHeight > 0
        opacity: page.owner.shown
        orientation: ListView.Horizontal
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentWidth > width
        clip: interactive
        width: Math.min(count * pitch, page.area.width)
        height: page.bandHeight
        x: page.area.x + (page.area.width - width) / 2
        y: page.area.y + page.area.height + page.bandGap
        model: page.isHome ? page.owner.bandItems : []
        currentIndex: page.owner.bandItems.findIndex(item => item.key === page.owner.selected)
        highlightMoveDuration: 200

        delegate: Item {
            id: bandItem
            required property var modelData
            width: band.pitch
            height: band.height
            readonly property real roomHigh: height - page.titleHeight - 2 * Layout.inset

            Item {
                id: shownPicture
                readonly property bool drawn: (bandItem.modelData.picture ?? "") !== ""
                readonly property size full: drawn
                    ? Qt.size(bandItem.modelData.window.width, bandItem.modelData.window.height) : Qt.size(64, 64)
                readonly property real fit: Math.min(1, (bandItem.width - 2 * Layout.inset) / Math.max(1, full.width),
                                                     bandItem.roomHigh / Math.max(1, full.height))
                width: full.width * fit
                height: full.height * fit
                anchors.horizontalCenter: parent.horizontalCenter
                y: Layout.inset + bandItem.roomHigh - height

                Chosen { key: bandItem.modelData.key }
                Image {
                    anchors.fill: parent
                    fillMode: Image.PreserveAspectFit
                    mipmap: true
                    sourceSize: shownPicture.drawn ? undefined : Qt.size(64 * Screen.devicePixelRatio, 64 * Screen.devicePixelRatio)
                    source: shownPicture.drawn ? bandItem.modelData.picture : (bandItem.modelData.icon ?? "")
                }
            }
            Title {
                anchors.horizontalCenter: parent.horizontalCenter
                y: Layout.inset + bandItem.roomHigh + 4
                room: bandItem.width - 2 * Layout.inset
                text: bandItem.modelData.title
            }
            Choosing {
                anchors.fill: parent
                key: bandItem.modelData.key
            }
        }
    }

    // made anew each time, as one whose window goes away under a drag takes no other drag in
    Loader {
        anchors.fill: parent
        active: page.owner.open
        sourceComponent: DropArea {
            function follow(drag) {
                const under = (page.isHome ? page.allTargets : page.windowTargets).find(target =>
                    drag.x >= target.x && drag.x <= target.x + target.width && drag.y >= target.y && drag.y <= target.y + target.height)
                page.owner.hold(under?.key ?? "")
            }
            onEntered: drag => follow(drag)
            onPositionChanged: drag => follow(drag)
            onExited: page.owner.hold("")
            // they are let go on the window itself, once it is up
            onDropped: drop => {
                drop.accepted = false
                page.owner.hold("")
            }
        }
    }

    // Space shows the chosen window as large as it is, over its place
    Image {
        id: preview
        readonly property var window: page.owner.previewed === "" ? null
            : page.own.find(window => "w" + window.id === page.owner.previewed)
              ?? (page.isHome ? page.owner.ownWindows.find(window => window.minimized && "w" + window.id === page.owner.previewed) ?? null : null)
        readonly property var from: page.allTargets.find(target => target.key === page.owner.previewed) ?? ({ x: 0, y: 0, width: 0, height: 0 })
        readonly property var large: Layout.fitted(window ?? ({ width: 1, height: 1 }), page.width, page.height)
        property real grown: window !== null ? 1 : 0
        Behavior on grown { NumberAnimation { duration: 150; easing.type: Easing.InOutQuad } }
        visible: window !== null
        source: window?.picture ?? ""
        mipmap: true
        width: from.width + (large.width - from.width) * grown
        height: from.height + (large.height - from.height) * grown
        x: Math.max(0, Math.min(page.width - width, from.x + from.width / 2 - width / 2))
        y: Math.max(0, Math.min(page.height - height, from.y + from.height / 2 - height / 2))
    }
    // a click on it goes there and one beside it only puts it back, on any screen
    MouseArea {
        anchors.fill: parent
        enabled: page.owner.previewed !== ""
        hoverEnabled: enabled
        onClicked: mouse => {
            if (preview.visible && preview.contains(mapToItem(preview, mouse.x, mouse.y))) {
                page.owner.choose(page.owner.previewed)
            } else {
                page.owner.previewed = ""
            }
        }
    }
}
