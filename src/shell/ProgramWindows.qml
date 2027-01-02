// all windows of one program at once over the darkened desktop of every screen, its minimized
// windows and recent documents in a band over the dock, each screen drawn by ProgramWindowsScreen

import QtQuick
import Quickshell
import Quickshell.Wayland
import Shell.Native
import "ProgramWindowsLayout.js" as Layout
import "ThemeValues.js" as ThemeValues

Scope {
    id: view

    required property var settings
    required property var userChoices
    property var desktopFill: settings.theme.desktop.background
    // the screen that has the band and the keys
    property var home: null
    // from that screen's edges to what stands in front of the view, as { left, right, bottom }
    property var dockRoom: ({ left: 0, right: 0, bottom: 0 })
    // the programs Tab goes through
    property var programsInOrder: () => []

    signal documentChosen(var program, string path)

    readonly property var looks: settings.theme.window_overview ?? ({})
    readonly property var motion: (settings.theme.animation ?? ({})).window_overview ?? ({})

    // { id, appIds, icon, documents }, a document is { name, icon, path }
    property var program: null
    property bool open: false
    // 0 to 1 as the windows go to their places
    property real shown: 0
    readonly property bool showing: open || shown > 0
    readonly property string shownOf: open ? program?.id ?? "" : ""
    // the same for the windows alone, which come anew for another program while the desktop stays dark
    property real arrived: 0
    property bool changedProgram: false
    onShowingChanged: {
        if (!showing) {
            windows = []
            program = null
        }
    }
    onOpenChanged: {
        changedProgram = false
        if (open && shown === 0) {
            pagesDrawn = 0
            settling = true
            settleLimit.restart()
        } else {
            move()
        }
        selected = ""
        previewed = ""
        typed = ""
    }
    // making a surface or letting one go holds back every frame, so all stands still until
    // each page has drawn and the menu they were asked for in is gone
    property bool menuShows: false
    property bool slowly: false
    property bool settling: false
    property int pagesDrawn: 0
    function pageDrawn() {
        pagesDrawn += 1
        if (settling && pagesDrawn >= Quickshell.screens.length) {
            move()
        }
    }
    Timer {
        id: settleLimit
        interval: 500
        onTriggered: view.move()
    }
    function move() {
        settling = false
        settleLimit.stop()
        moving.to = open ? 1 : 0
        moving.restart()
        arriving.to = moving.to
        arriving.restart()
    }
    component Motion: NumberAnimation {
        target: view
        duration: view.slowly ? 5000 : view.motion.duration_ms ?? 250
        easing.type: ThemeValues.easing(view.motion.curve ?? "ease-in-out")
    }
    Motion {
        id: moving
        property: "shown"
    }
    Motion {
        id: arriving
        property: "arrived"
    }

    // every screen's windows, the last used last
    property var windows: []
    readonly property var ownWindows: windows.filter(window => program !== null && program.appIds.includes(window.appId))
    readonly property var bandItems: ownWindows.filter(window => window.minimized)
        .map(window => ({ key: "w" + window.id, title: window.title, picture: window.picture, icon: program.icon, window: window }))
        .concat((program?.documents ?? []).map((document, number) =>
            ({ key: "d" + number, title: document.name, icon: document.icon, path: document.path })))

    // null puts them away
    function show(wanted) {
        if (wanted === null) {
            close()
            return
        }
        asked = wanted
        pictures.takeWithMinimized(pictureSide, wanted.appIds)
    }
    function close() {
        asked = null
        open = false
    }
    // the next of the running programs, or the one before
    function step(by) {
        const programs = programsInOrder()
        const at = programs.findIndex(one => one.id === (asked ?? program)?.id)
        if (programs.length > 1) {
            show(programs[(at + by + programs.length) % programs.length])
        }
    }

    property var asked: null
    readonly property int pictureSide: Math.round(Math.min(1920, Math.max(...Quickshell.screens.map(
        screen => Math.max(screen.width, screen.height) * screen.devicePixelRatio))))
    WindowPictures {
        id: pictures
        folder: Quickshell.env("XDG_RUNTIME_DIR") + "/mavernix/window-pictures"
        onOverviewTaken: taken => {
            if (view.asked === null) {
                return
            }
            const another = view.open && view.program.id !== view.asked.id
            view.windows = taken
            view.program = view.asked
            view.asked = null
            if (another) {
                view.changedProgram = true
                view.arrived = 0
                arriving.restart()
            }
            if (another || view.windowOf(view.selected) === null) {
                view.selected = ""
                view.previewed = ""
            }
            view.open = true
        }
    }

    // one that opens or closes meanwhile comes and goes here too
    Connections {
        target: ToplevelManager.toplevels
        function onValuesChanged() {
            if (view.open) {
                changes.restart()
            }
        }
    }
    Timer {
        id: changes
        interval: 50
        onTriggered: {
            if (view.open) {
                view.show(view.programsInOrder().find(one => one.id === view.program.id) ?? null)
            }
        }
    }

    // --- Choosing -----------------------------------------------------------------

    // "w" and a window's number, or "d" and a document's, "" for none
    property string selected: ""
    property string previewed: ""
    // what can be chosen on the home screen, kept by its page, as { key, title, x, y, width, height }
    property var targets: []

    function windowOf(key) {
        return ownWindows.find(window => "w" + window.id === key) ?? null
    }
    function choose(key) {
        const window = windowOf(key)
        if (key.startsWith("d")) {
            documentChosen(program, program.documents[Number(key.substring(1))].path)
        } else if (window !== null) {
            pictures.goTo(window.id, ((settings.theme.animation ?? ({})).desktop_switch ?? ({})).duration_ms ?? 0)
        }
        close()
    }

    property string typed: ""
    Timer {
        id: typing
        interval: 1000
        onTriggered: view.typed = ""
    }
    function type(text) {
        typed = text
        typing.restart()
        const found = text === "" ? "" : Layout.titled(targets, text)
        if (found !== "") {
            selected = found
        }
    }

    // Space shows the chosen window at its full size, held down for as long as it is held
    property double spaceAt: 0
    readonly property int heldMs: 500
    function preview() {
        previewed = windowOf(selected) !== null ? selected : ""
    }
    function released(event) {
        if (event.key === Qt.Key_Space && !event.isAutoRepeat && Date.now() - spaceAt > heldMs) {
            previewed = ""
        }
    }

    // the key left of 1, whatever the layout writes with it
    readonly property int leftOfOne: 49
    function key(event) {
        const arrows = { [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down" }
        event.accepted = true
        if (event.key === Qt.Key_Escape) {
            close()
        } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
            step(event.key === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) ? -1 : 1)
        } else if (event.nativeScanCode === leftOfOne) {
            step(-1)
        } else if (arrows[event.key] !== undefined) {
            selected = Layout.next(targets, selected, arrows[event.key])
            if (previewed !== "") {
                preview()
            }
        } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (targets.some(target => target.key === selected)) {
                choose(selected)
            }
        } else if (event.key === Qt.Key_Space && typed === "") {
            if (!event.isAutoRepeat) {
                spaceAt = Date.now()
                if (previewed === "") {
                    preview()
                } else {
                    previewed = ""
                }
            }
        } else if (event.key === Qt.Key_Backspace) {
            type(typed.slice(0, -1))
        } else if (event.text.length > 0 && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            type(typed + event.text)
        } else {
            event.accepted = false
        }
    }

    // --- What is dragged over them --------------------------------------------------

    // the window something is held over, "" for none, which comes up after a rest on it or by Space
    property string heldOver: ""
    readonly property var dockLooks: settings.theme.dock ?? ({})
    property int blinks: 0
    function hold(key) {
        if (key !== heldOver) {
            heldOver = key
            selected = key
            blinks = 0
            blink.stop()
            rest.restart()
        }
    }
    function bringHeld() {
        if (windowOf(heldOver) !== null) {
            choose(heldOver)
        }
        heldOver = ""
    }
    Timer {
        id: rest
        interval: view.dockLooks.spring_ms ?? 668
        onTriggered: {
            if (view.windowOf(view.heldOver) !== null) {
                blink.start()
            }
        }
    }
    Timer {
        id: blink
        interval: view.dockLooks.spring_blink_ms ?? 84
        repeat: true
        onTriggered: {
            view.blinks += 1
            if (view.blinks === 4) {
                stop()
                view.blinks = 0
                view.bringHeld()
            }
        }
    }
    DragWatch {
        following: view.heldOver !== ""
        onSpace: {
            if (view.heldOver !== "" && (view.userChoices.value("dock", "space_springs") ?? true)) {
                view.bringHeld()
            }
        }
    }

    Variants {
        model: Quickshell.screens
        ProgramWindowsScreen {
            required property var modelData
            screen: modelData
            owner: view
        }
    }
}
