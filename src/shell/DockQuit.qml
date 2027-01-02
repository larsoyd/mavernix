// ends a program the way its own tray menu does, where it has one

import QtQuick
import Shell.Native
import "DockQuit.js" as DockQuit

Item {
    id: quitting

    // what ends the program without such a menu
    property var fallback: null

    // processes as ProgramLife finds them
    function quit(processes, otherwise) {
        const own = processes.find(process => process.menu.service !== undefined)
        if (own === undefined) {
            otherwise()
            return
        }
        fallback = otherwise
        menu.address = Object.assign({ protocol: "dbusmenu" }, own.menu)
        unanswered.restart()
    }

    function done(way) {
        console.info("[dock] quit way=" + way + " service=" + menu.address.service)
        unanswered.stop()
        menu.address = ({})
    }

    ApplicationMenu {
        id: menu
        onItemsChanged: {
            const row = DockQuit.row(items)
            if (unanswered.running && row >= 0) {
                activate(row)
                quitting.done("menu")
            }
        }
    }
    Timer {
        id: unanswered
        interval: 1500
        onTriggered: {
            quitting.done("fallback")
            quitting.fallback()
        }
    }
}
