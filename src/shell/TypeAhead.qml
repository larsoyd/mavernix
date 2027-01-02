// letters typed in a row find a name that begins with them, after a pause they begin anew

import QtQuick

Item {
    id: ahead

    property string typed: ""
    property int pauseMs: 1000

    function clear() {
        typed = ""
    }
    // the place of the first such name, -1 for none
    function add(letter, names) {
        typed += letter.toLowerCase()
        pause.restart()
        return names.findIndex(name => name.toLowerCase().startsWith(typed))
    }

    Timer {
        id: pause
        interval: ahead.pauseMs
        onTriggered: ahead.clear()
    }
}
