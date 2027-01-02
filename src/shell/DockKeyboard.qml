// the keyboard in the dock: which tile it is on, and what each key does there
// once a window or a panel takes the keyboard the dock is out of it again

import QtQuick
import Quickshell.Wayland
import Shell.Native
import "DockKeys.js" as DockKeys

Item {
    id: keyboard

    required property var dock

    property bool on: false
    // the tile's key, which stays from one time to the next
    property string at: ""
    readonly property string tileKey: on ? at : ""
    // a menu or a stack opened from here has the keys meanwhile
    readonly property bool lent: dock.menuIndex >= 0 || dock.folderIndex >= 0
    property bool taken: false
    // asked for outright only until it is here, so that a click on a window takes it back
    readonly property int keyboardFocus: !on || lent ? WlrKeyboardFocus.None
        : taken ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.Exclusive

    onLentChanged: taken = false
    onActiveFocusChanged: {
        if (activeFocus) {
            taken = on && !lent
        } else if (taken) {
            leave()
        }
    }

    function toggle() {
        if (on) {
            leave()
            return
        }
        const row = tiles()
        if (!row.some(tile => tile.stops && tile.key === at)) {
            at = DockKeys.next(row, "", true)
        }
        taken = false
        on = at !== ""
    }
    function leave() {
        on = false
        taken = false
        typed = ""
    }

    // or the compositor would take Return for a terminal and Q for the window in front
    ShortcutPause {
        paused: keyboard.taken
    }
    // what is held back with them and has nothing to do with the dock
    readonly property var passedOn: ({
        [Qt.Key_VolumeUp]: "volume_up", [Qt.Key_VolumeDown]: "volume_down", [Qt.Key_VolumeMute]: "volume_mute",
        [Qt.Key_MonBrightnessUp]: "brightness_up", [Qt.Key_MonBrightnessDown]: "brightness_down",
        [Qt.Key_MediaPlay]: "media_play_pause", [Qt.Key_MediaTogglePlayPause]: "media_play_pause",
        [Qt.Key_MediaNext]: "media_next", [Qt.Key_MediaPrevious]: "media_previous"
    })
    readonly property var modifierKeys: [Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta,
                                         Qt.Key_Super_L, Qt.Key_Super_R, Qt.Key_CapsLock]

    function tiles() {
        return dock.places.map((place, index) => ({
            key: place.key, divides: place.isSeparator, stops: !place.isSeparator && !(place.leaving ?? false),
            label: dock.tileAt(index)?.labelText ?? ""
        }))
    }
    // one that has gone gives the keyboard to the first
    readonly property bool gone: on && !dock.places.some(place => place.key === at)
    onGoneChanged: {
        if (gone) {
            at = DockKeys.next(tiles(), "", true)
        }
    }

    property string typed: ""
    Timer {
        id: typing
        interval: 1000
        onTriggered: keyboard.typed = ""
    }
    function type(text) {
        typed = text
        typing.restart()
        const found = text === "" ? "" : DockKeys.labelled(tiles(), text)
        if (found !== "") {
            at = found
        }
    }

    readonly property var names: ({
        [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down",
        [Qt.Key_Tab]: "tab", [Qt.Key_Backtab]: "tab", [Qt.Key_Home]: "home", [Qt.Key_End]: "end",
        [Qt.Key_PageUp]: "pageup", [Qt.Key_PageDown]: "pagedown", [Qt.Key_Return]: "return", [Qt.Key_Enter]: "return",
        [Qt.Key_Escape]: "escape", [Qt.Key_Space]: "space", [Qt.Key_Backspace]: "backspace",
        [Qt.Key_Q]: "q", [Qt.Key_H]: "h", [Qt.Key_Period]: "."
    })
    Keys.onPressed: event => {
        if (!on || modifierKeys.includes(event.key)) {
            return
        }
        event.accepted = true
        if (passedOn[event.key] !== undefined) {
            dock.shell?.run(passedOn[event.key], dock.screen)
            return
        }
        const held = modifier => (event.modifiers & modifier) !== 0
        const does = DockKeys.does({
            name: names[event.key] ?? event.text, typing: typed !== "", command: held(Qt.MetaModifier),
            option: held(Qt.AltModifier), control: held(Qt.ControlModifier),
            shift: held(Qt.ShiftModifier) || event.key === Qt.Key_Backtab
        }, dock.side)
        // another program's shortcut leaves the dock, and works again at the next press
        const other = does.act === "" && (names[event.key] === undefined || held(Qt.MetaModifier))
        act(other ? "leave" : does.act, does.onward, event.text, { super: held(Qt.MetaModifier), alt: held(Qt.AltModifier) })
    }

    function act(what, onward, text, held) {
        const index = dock.places.findIndex(place => place.key === at)
        const tile = dock.tileAt(index)
        if (what === "next") {
            at = DockKeys.next(tiles(), at, onward)
        } else if (what === "section") {
            at = DockKeys.section(tiles(), at, onward)
        } else if (what === "first" || what === "last") {
            at = DockKeys.next(tiles(), "", what === "first")
        } else if (what === "move" || what === "moveend") {
            dock.moveKept(dock.places[index], onward, what === "moveend")
        } else if (what === "menu") {
            dock.openMenu(index)
        } else if (what === "open") {
            dock.clickTile(dock.places[index], tile, held)
            if (!lent) {
                leave()
            }
        } else if (what === "leave") {
            leave()
        } else if (what === "quit" && dock.canQuit(dock.places[index], tile)) {
            dock.quitProgram(tile)
        } else if (what === "hide" && tile.running && dock.places[index].window === null) {
            dock.hideOrShow(tile)
        } else if (what === "type") {
            type(typed + text)
        } else if (what === "erase") {
            type(typed.slice(0, -1))
        }
    }
}
