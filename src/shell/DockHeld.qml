// what is dragged over the dock from elsewhere, the tile that would take it
// and the gap it would be kept in

import QtQuick
import Shell.Native
import "DockDrop.js" as DockDrop
import "DockLayout.js" as DockLayout
import "DroppedFiles.js" as DroppedFiles

// no keys: with them a drag from another program is never let in
DropArea {
    id: held

    required property var dock
    // the dock's row, whose coordinates the tiles are in
    required property Item strip

    // { files, links }, null until the compositor or the drop tells
    property var items: null
    // the key of the tile that would take them, "" for none
    property string onto: ""
    // the one they are over, whether it would take them or not
    property string over: ""
    // over the trash, which takes only what its source lets go of
    property bool overTrash: false
    property bool mayMove: false
    // how many of the file side's tiles are left of the open gap, -1 while the row is closed
    property int gap: -1
    // the modifiers held down, empty when the compositor does not say
    readonly property var keys: watch.held

    property real lastX: 0
    property real lastY: 0
    // more than this is never kept as tiles
    readonly property int mostKept: 10
    readonly property int count: (items?.files.length ?? 0) + (items?.links.length ?? 0)

    DragWatch {
        id: watch
        following: held.containsDrag || held.dock.pointerInside || held.dock.springing || held.dock.menuIndex >= 0
                   || held.dock.folderIndex >= 0 || held.dock.keyboardOn
        onRead: (kind, text) => {
            const found = DroppedFiles.read(kind, text)
            if (held.containsDrag && found.files.length + found.links.length > 0) {
                held.items = found
                held.follow(held.lastX, held.lastY)
            }
        }
        onSpace: held.openAtOnce()
    }

    // --- Which tile, or which gap --------------------------------------------------

    property ProgramFiles programs: ProgramFiles {}

    // the program a single launcher stands for, "" for anything else
    readonly property string launcher: items !== null && count === 1 && items.files.length === 1
        ? programs.idOfLauncher(items.files[0]) : ""

    // asked once for each tile, as it reads the program's entry
    property var known: ({})
    onItemsChanged: known = {}
    onKeysChanged: {
        known = {}
        if (containsDrag) {
            follow(lastX, lastY)
        }
    }
    function takes(place) {
        if (place.key in known) {
            return known[place.key]
        }
        let answer = false
        if (place.custom?.folder !== undefined) {
            answer = items === null || items.files.length > 0
        } else if (place.entry && (place.window ?? null) === null && launcher === "") {
            // not yet told what it is, a program that opens files at all may take it
            answer = items === null || keys.super ? programs.opensFiles(place.entry.id)
                : programs.takes(place.entry.id, items.files.concat(items.links.map(link => link.url)))
        }
        known[place.key] = answer
        return answer
    }

    function isGap(place) {
        return dock.entryText(place.listedAs) === dock.entryText(dock.parting)
    }

    // the tiles that hold something, with the places they have while the row is whole and as it is shown
    function tiles() {
        const whole = dock.places.map((place, index) => index).filter(index => !isGap(dock.places[index]))
        const row = DockLayout.row(dock.looks, whole.map(index => dock.placeWidths[index]), dock.tileSize,
                                   dock.alongLength, dock.pinning)
        const files = dock.fileSide().map(listed => dock.entryText(listed))
        return whole.map((index, number) => {
            const place = dock.places[index]
            const resting = row.tiles[number]
            const shown = dock.row.tiles[index]
            return { place: place, holds: !place.isSeparator && !place.isTrash,
                     file: place.kept === true && files.includes(dock.entryText(place.listedAs)),
                     whole: { left: resting.left, right: resting.left + resting.width },
                     shown: DockLayout.tileEdges(shown.left, shown.width, dock.pushNow) }
        }).filter(tile => tile.holds)
    }

    function follow(windowX, windowY) {
        const x = strip.mapFromItem(null, windowX, windowY).x
        const before = strip.mapFromItem(null, lastX, lastY).x
        lastX = windowX
        lastY = windowY

        const atTrash = dock.overTrash(windowX, windowY)
        overTrash = atTrash && mayMove
        if (atTrash || launcher !== "") {
            over = ""
        }
        if (atTrash) {
            settle("", -1)
            return
        }
        // a program goes where programs go, as one dragged from the app grid
        if (launcher !== "" && !keys.super) {
            if (dock.contentsLocked) {
                settle("", -1)
                return
            }
            onto = ""
            dock.holdProgram(launcher, windowX, windowY)
            return
        }

        const all = tiles()
        const files = all.filter(tile => tile.file)
        const open = dock.parted && gap >= 0
        const still = (keys.super ?? false) || count > mostKept
        // among the files the gap follows the pointer, anywhere before them it is their first place
        const first = files.length > 0 ? files[0].shown.left - (open ? dock.tileSize : 0) : Infinity
        const amongFiles = x >= first
        const side = amongFiles ? files : all.filter(tile => !tile.file && tile.whole.left < first)
        const edges = side.map(tile => Object.assign({ takes: false }, amongFiles ? tile.shown : tile.whole))
        const under = edges.findIndex(edge => x >= edge.left && x <= edge.right)
        if (under >= 0) {
            edges[under].takes = takes(side[under].place)
        }
        over = under >= 0 ? side[under].place.key : ""
        const aimed = DockDrop.aim(edges, x, amongFiles ? before : x, amongFiles && open ? gap : -1, still)
        settle(aimed.tile >= 0 ? side[aimed.tile].place.key : "",
               aimed.gap < 0 || dock.contentsLocked ? -1 : amongFiles ? aimed.gap : 0)
    }

    function settle(key, newGap) {
        onto = key
        gap = newGap
        if (newGap < 0) {
            dock.closeGap()
        } else {
            dock.part(newGap)
        }
    }

    onEntered: drag => {
        if (!DroppedFiles.canDrop(drag)) {
            drag.accepted = false
            return
        }
        items = null
        mayMove = (drag.supportedActions & Qt.MoveAction) !== 0
        watch.ask(DroppedFiles.formats)
        lastX = drag.x
        lastY = drag.y
        follow(drag.x, drag.y)
    }
    // reading the drag's data here would wait on its source, which can freeze it
    onPositionChanged: drag => {
        if (Math.hypot(drag.x - springX, drag.y - springY) > springSlack) {
            waitAgain()
        }
        follow(drag.x, drag.y)
    }
    onExited: letGo()
    function letGo() {
        settle("", -1)
        over = ""
        overTrash = false
        items = null
    }

    // --- Letting go ------------------------------------------------------------------

    onDropped: drop => {
        const told = items !== null
        items = DroppedFiles.contents(drop)
        // without the compositor's word this is the first time it is known what came
        if (!told && count > 0) {
            follow(drop.x, drop.y)
        }
        const action = take(drop)
        console.log("[dock] drop onto=" + (onto !== "" ? onto.substring(0, 60) : overTrash ? "trash" : "row")
                    + " files=" + (items?.files.length ?? 0) + " links=" + (items?.links.length ?? 0) + " action=" + action)
        if (action === Qt.IgnoreAction) {
            drop.accepted = false
        } else {
            drop.accept(action)
        }
        letGo()
    }

    // does it and returns what the source is told
    function take(drop) {
        if (count === 0) {
            return Qt.IgnoreAction
        }
        if (overTrash) {
            dock.trashDropped(items.files)
            return items.files.length > 0 ? Qt.MoveAction : Qt.IgnoreAction
        }
        const place = onto !== "" ? dock.placeOf(onto) : null
        if (place?.custom?.folder !== undefined) {
            return dock.dropInto(dock.folderPath(place.custom), items.files, drop, keys)
        }
        if (place !== null) {
            dock.openWith(place.entry, programs.commands(place.entry.id, items.files.concat(items.links.map(link => link.url))))
            return Qt.CopyAction
        }
        if (launcher !== "" && dock.dragged !== null) {
            dock.endDrag()
            return Qt.LinkAction
        }
        return dock.parted && dock.keepHeld(items) ? Qt.LinkAction : Qt.IgnoreAction
    }

    // --- Springing open ------------------------------------------------------------------

    readonly property int springMs: dock.looks.spring_ms ?? 668
    readonly property int springBlinkMs: dock.looks.spring_blink_ms ?? 84
    readonly property real springSlack: 5
    property real springX: 0
    property real springY: 0
    property int blinks: 0
    // the tile goes light for every other blink, one that would not take them only as it opens
    readonly property string blinking: onto !== "" ? onto : blinks > 0 ? over : ""
    readonly property bool lit: (blinking !== "" || overTrash) && blinks % 2 === 0

    readonly property bool everyIconSprings: dock.choices.value("dock", "spring_every_icon") ?? false
    // the key of what opens: a folder that would take them, by Space any other icon too
    function springs(atOnce) {
        if (onto !== "" && dock.placeOf(onto).custom?.folder !== undefined) {
            return onto
        }
        return atOnce || everyIconSprings ? over : ""
    }
    // the trash opens in a window of its own, once until it is left
    property bool trashOpened: false
    onOntoChanged: waitAgain()
    onOverChanged: waitAgain()
    onOverTrashChanged: {
        trashOpened = false
        waitAgain()
    }
    function waitAgain() {
        springBlink.stop()
        blinks = 0
        springX = lastX
        springY = lastY
        if (overTrash ? !trashOpened : springs(false) !== "") {
            springWait.restart()
        } else {
            springWait.stop()
        }
    }
    Timer {
        id: springWait
        interval: held.springMs
        onTriggered: springBlink.start()
    }
    Timer {
        id: springBlink
        interval: held.springBlinkMs
        repeat: true
        onTriggered: {
            held.blinks += 1
            if (held.blinks === 4) {
                stop()
                held.openUnder(false)
            }
        }
    }

    function openUnder(atOnce) {
        const key = springs(atOnce)
        springWait.stop()
        springBlink.stop()
        blinks = 0
        if (overTrash) {
            trashOpened = true
            dock.openTrash()
        } else if (key !== "") {
            // the open stack takes them from here, a program's windows leave them over the dock
            if (dock.opensStack(key)) {
                letGo()
            }
            dock.springOpen(key, atOnce)
        }
    }
    function openAtOnce() {
        if (containsDrag && (dock.choices.value("dock", "space_springs") ?? true)) {
            openUnder(true)
        }
    }
}
