// hides programs from the dock, and knows which windows went with them

import QtQuick
import Quickshell.Wayland
import Shell.Native

Item {
    id: hiding

    readonly property bool offered: kept.offered
    // the windows gone with their program, minimized to all others but without a tile here
    property var windows: []

    function isHidden(program) {
        return kept.programs[program] !== undefined
    }

    // programs as { program, windows }, marked before they go or each would stand in the dock for a moment
    property var going: []
    function hide(programs) {
        going = [].concat(...programs.map(one => one.windows.filter(window => !window.minimized)))
        windows = windows.concat(going.filter(window => !windows.includes(window)))
        kept.hide(programs.map(one => ({ program: one.program, appIds: Array.from(new Set(one.windows.map(window => window.appId))) })))
    }

    function show(program) {
        kept.show(program)
    }

    HiddenPrograms {
        id: kept
        onChanged: hiding.match()
    }

    // the compositor names windows by program and title, as they are at this moment
    property var matched: []
    function match() {
        const open = ToplevelManager.toplevels.values
        const found = []
        for (const program of Object.keys(kept.programs)) {
            for (const told of kept.programs[program]) {
                const same = open.filter(window => window.appId === told.appId && window.title === told.title && !found.includes(window))
                const window = same.find(one => windows.includes(one)) ?? same.find(one => one.minimized) ?? same[0]
                if (window !== undefined) {
                    found.push(window)
                }
            }
        }
        matched = found
        going = []
        windows = found.concat(windows.filter(window => !found.includes(window)))
        forgetReturned()
    }

    // one that was just shown stays marked until the window list says so too
    readonly property var minimized: ToplevelManager.toplevels.values.filter(window => window.minimized)
    onMinimizedChanged: Qt.callLater(forgetReturned)
    function forgetReturned() {
        const left = windows.filter(window => matched.includes(window) || going.includes(window) || minimized.includes(window))
        if (left.length !== windows.length) {
            windows = left
        }
    }
}
