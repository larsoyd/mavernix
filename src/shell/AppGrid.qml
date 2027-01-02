// The application grid: every installed application as an icon with its
// name, in pages that cover the whole screen. Typing narrows the icons; a
// touchpad, a drag, the wheel, the arrow keys or the page dots turn pages.
// Looks are the theme's [app_grid], [animation.app_grid] and
// [animation.app_grid_page] (docs/themes/, "Application grid").

import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Wayland
import "AppGridGroups.js" as AppGridGroups
import "AppGridLayout.js" as AppGridLayout
import "ApplicationMatch.js" as ApplicationMatch
import "ApplicationName.js" as ApplicationName
import "DesktopShortcut.js" as DesktopShortcut
import "StartProgram.js" as StartProgram
import "ThemeValues.js" as ThemeValues

PanelWindow {
    id: grid

    IconSource {
        id: themeIcons
        choices: grid.choices
    }

    // The shell's UserChoices, for the icon the user chose for an
    // application; null if there is none to ask.
    property var choices: null

    function iconFor(entry) {
        return themeIcons.forEntry(entry, "application-x-executable")
    }

    // The settings object written by src/session/make_shell_config.py.
    required property var settings
    property var desktopFill: settings.theme.desktop.background

    readonly property var theme: settings.theme
    readonly property var looks: theme.app_grid ?? ({})
    readonly property var searchLooks: looks.search ?? ({})
    readonly property var dotLooks: looks.page_dots ?? ({})
    readonly property string themeDirectory: settings.theme_directory

    // { kind: "none" | "fade" | "zoom", duration_ms, close_duration_ms }.
    readonly property var motion: (theme.animation ?? ({})).app_grid ?? ({ kind: "none" })
    // With "zoom", the icons come from this size and go back to it: a little
    // larger than at rest. They settle in decelerating and leave
    // accelerating, while the fade beside them keeps an even pace.
    readonly property real awayScale: 1.1
    property bool slowly: false
    readonly property int openDuration: motion.kind === "none" ? 0 : slowly ? 5000 : (motion.duration_ms ?? 150)
    readonly property int closeDuration: motion.kind === "none" ? 0
                                         : slowly ? 5000 : (motion.close_duration_ms ?? openDuration)

    // { kind: "none" | "slide", duration_ms, curve }.
    readonly property var pageMotion: (theme.animation ?? ({})).app_grid_page ?? ({ kind: "none" })

    property bool open: false

    // The shell's dock, for "Keep in Dock" in a program's menu; may be null.
    property var dock: null
    // its icons' badges stand on the grid's too
    readonly property var badges: dock?.badges ?? ({})
    readonly property var badgeLooks: dock?.looks.badge ?? ({})

    // An application's icon is being dragged (the dock listens, to take it
    // in). `dragGivenUp` means the grid was closed under the drag.
    signal dragMoved(var entry, string iconSource, real screenX, real screenY)
    signal dragEnded()
    signal dragGivenUp()
    property var draggedEntry: null
    readonly property int draggedPage:
        draggedEntry !== null ? Math.floor(items.indexOf(draggedEntry) / perPage) : -1

    function show() {
        searchField.text = ""
        jumpToPage(0)
        shutFolder()
        open = true
    }

    function close() {
        if (draggedEntry !== null) {
            draggedEntry = null
            dragGivenUp()
        }
        programMenu.open = false
        open = false
    }

    // The window stays until the going-away motion is over, and while the
    // grid is awake, empty and letting the pointer through: made anew, it
    // held the grid's first frame back by 40 to 60 ms (on an Intel laptop).
    readonly property bool showing: open || content.opacity > 0
    visible: awake && keepShown.canShow
    KeepShown {
        id: keepShown
        target: grid
    }
    mask: Region {
        item: grid.showing ? content : null
    }

    // --- Kept light -------------------------------------------------------------
    //
    // A grid of every program holds a picture of each, which adds up to
    // tens of megabytes. So it only builds what it shows (the pages near the
    // one shown, and its blurred backdrop) while it is awake: open, going
    // away, and for a minute after, so that opening it again soon is at
    // once. warmUp() wakes it ahead of time, when the pointer comes to rest
    // on what opens it. Asleep, it holds none of it.
    readonly property bool awake: showing || keptAwake
    // Not the timer's `running`: restarting a running timer stops it first,
    // which put the grid to sleep and woke it again, its window and all, at
    // every pass of the pointer.
    property bool keptAwake: false
    function warmUp() {
        keptAwake = true
        staysAwake.restart()
    }
    Timer {
        id: staysAwake
        interval: 60000
        onTriggered: grid.keptAwake = false
    }

    // Opened asleep (by a key, say), the grid holds its fade-in until its
    // backdrop and the shown page's icons are read, for at most
    // holdLongestMs, rather than fading in empty and filling in after.
    readonly property int holdLongestMs: 150
    property int iconsWaiting: 0
    readonly property bool contentReady: (backdrop.item?.ready ?? false) && iconsWaiting <= 0
    property bool holdingBack: false
    Timer {
        id: holdLimit
        interval: grid.holdLongestMs
        onTriggered: grid.holdingBack = false
    }

    anchors {
        left: true
        right: true
        top: true
        bottom: true
    }
    exclusionMode: ExclusionMode.Ignore
    // Among surfaces of one layer the compositor promises no order, so while
    // the grid is open the dock asks to be above it and the panel hides.
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    color: "transparent"

    // --- What is shown --------------------------------------------------------

    // read once per finished scan and only while awake: a rescan swaps entries
    // out one at a time, and sorting them all at each swap held the shell up
    property var installed: []
    function readInstalled() {
        if (awake) {
            installed = DesktopEntries.applications.values
        }
    }
    onAwakeChanged: readInstalled()
    Connections {
        target: DesktopEntries
        function onApplicationsChanged() {
            grid.readInstalled()
        }
    }

    readonly property var applications: {
        const wanted = searchField.text.trim().toLowerCase()
        const list = []
        // [app_grid] hidden: programs the user took out of the grid.
        const hidden = grid.choices?.value("app_grid", "hidden") ?? []
        for (const entry of installed) {
            if (entry.noDisplay || hidden.includes(entry.id)) {
                continue
            }
            let strength = 0
            if (wanted !== "") {
                strength = ApplicationMatch.strength(entry, wanted, grid.choices)
                if (strength === 0) {
                    continue
                }
            }
            list.push({ entry: entry, strength: strength })
        }
        // Found by name first, then by what they are or their keywords.
        list.sort((first, second) => second.strength - first.strength
                                     || ApplicationName.of(first.entry, grid.choices)
                                            .localeCompare(ApplicationName.of(second.entry, grid.choices)))
        return list.map(found => found.entry)
    }

    // what the pages hold: the programs, or with [app_grid] categories on and
    // nothing searched for, the loose ones then a folder per category
    readonly property bool inFolders: grid.choices?.value("app_grid", "categories") === true
                                      && searchField.text.trim() === ""
    readonly property var items: inFolders
        ? AppGridGroups.arranged(applications, words.folders ?? AppGridGroups.standardFolders, Math.max(1, rows - 1) * columns,
                                 words.more_title ?? "%1 (Other)")
        : applications

    // icons and the spaces between them follow the screen's size
    // and keep clear of the dock when it stands on this screen
    FontMetrics {
        id: labelMetrics
        font.family: grid.theme.fonts.app_grid_label.family
        font.pixelSize: grid.theme.fonts.app_grid_label.size
        font.bold: grid.theme.fonts.app_grid_label.bold ?? false
    }
    readonly property real dockRoom: dock !== null && dock.screen === grid.screen ? dock.restingHeight : 0
    readonly property var fit: AppGridLayout.fitted(screen?.width ?? 0, screen?.height ?? 0, dockRoom,
                                                    Math.ceil(labelMetrics.height), columns, looks.rows ?? 4,
                                                    looks.largest_icon_size ?? 128, dock?.side ?? "bottom")
    readonly property real labelGap: looks.label_gap ?? 18

    readonly property int columns: looks.columns ?? 6
    readonly property int rows: fit.rows
    readonly property int perPage: columns * rows
    readonly property int pageCount: Math.max(1, Math.ceil(items.length / perPage))
    onPageCountChanged: jumpToPage(Math.min(page, pageCount - 1))

    // --- Which page is shown --------------------------------------------------

    // Where the strip of pages stands, counted in pages: 0.5 shows half of
    // the first and half of the second.
    property real stripPosition: 0
    readonly property int page: Math.max(0, Math.min(pageCount - 1, Math.round(stripPosition)))

    NumberAnimation {
        id: slide
        target: grid
        property: "stripPosition"
        duration: grid.pageMotion.duration_ms ?? 250
        easing.type: ThemeValues.easing(grid.pageMotion.curve)
    }

    function jumpToPage(number) {
        slide.stop()
        stripPosition = number
    }

    function slideToPage(number) {
        const target = Math.max(0, Math.min(pageCount - 1, number))
        if (pageMotion.kind === "none") {
            jumpToPage(target)
            return
        }
        slide.stop()
        slide.from = stripPosition
        slide.to = target
        slide.start()
    }

    // Counted from where a slide under way is going, so that two quick turns
    // go two pages.
    function turnPage(by) {
        slideToPage((slide.running ? slide.to : page) + by)
    }

    // --- An open folder ----------------------------------------------------------

    // kept by key since a rescan makes new entries and so new folders

    property string openKey: ""
    readonly property int openIndex: openKey === "" ? -1 : items.findIndex(item => item.folder && item.key === openKey)
    readonly property var openFolder: openIndex >= 0 ? items[openIndex] : null
    readonly property int folderPage: Math.floor(openIndex / perPage)
    readonly property int folderRow: Math.floor((openIndex % perPage) / columns)
    readonly property int folderColumn: openIndex % columns
    readonly property var folderPlace: openFolder === null ? null
        : AppGridLayout.folderBand(fit.gridTop, fit.rowPitch, rows, folderRow,
                                   Math.ceil(openFolder.entries.length / columns))
    // 0 shut to 1 open, and while closing the band is emptied first
    property real folderOpening: 0
    property bool folderClosing: false
    readonly property real fadedOpacity: looks.folder?.faded_opacity ?? 0.2

    // { kind: "none" | "slide", duration_ms }, 0.25 s as Launchpad's when the theme says nothing
    readonly property var folderMotion: (theme.animation ?? ({})).app_grid_folder ?? ({ kind: "slide" })
    NumberAnimation {
        id: folderSlide
        target: grid
        property: "folderOpening"
        duration: grid.folderMotion.kind === "none" ? 0 : (grid.folderMotion.duration_ms ?? 250)
        easing.type: Easing.InOutQuad
        onFinished: {
            if (grid.folderClosing) {
                grid.shutFolder()
            }
        }
    }

    function openFolderAt(key) {
        folderSlide.stop()
        folderClosing = false
        openKey = key
        folderSlide.to = 1
        folderSlide.start()
    }

    function closeFolder() {
        if (openKey === "" || folderClosing) {
            return
        }
        folderSlide.stop()
        folderClosing = true
        folderSlide.to = 0
        folderSlide.start()
    }

    function shutFolder() {
        folderSlide.stop()
        folderClosing = false
        folderOpening = 0
        openKey = ""
    }
    // gone with the setting, a search or the last of its programs, and shut
    // after the change, as shutting it inside would feed openIndex back to itself
    onOpenFolderChanged: {
        if (openFolder === null && openKey !== "") {
            Qt.callLater(() => {
                if (grid.openFolder === null) {
                    grid.shutFolder()
                }
            })
        }
    }

    // how far a row of a page moves while a folder is open on it
    function rowMove(pageIndex, row) {
        if (folderPlace === null || pageIndex !== folderPage) {
            return 0
        }
        return Math.round((row <= folderRow ? -folderPlace.shift : folderPlace.lower) * folderOpening)
    }

    // --- Pulling the strip by hand ---------------------------------------------
    //
    // A pull moves the strip at most one page from its home page. On release
    // it slides on if pulled far enough, and home otherwise.

    property bool pulling: false
    // The page the strip rested on or was sliding to when the pull began. A
    // touchpad's movement often comes in several pulls, and taking the
    // nearest page instead would slide back to a page just left.
    property int pullHomePage: 0
    property real pullStartPosition: 0

    // As a share of the screen's width. The compositor does not report
    // finger speed, so only distance counts.
    readonly property real pullShareThatTurns: 0.12

    function pullBy(pixels) {
        if (!pulling) {
            pullHomePage = slide.running ? slide.to : page
            slide.stop()
            pulling = true
            pullStartPosition = stripPosition
        }
        const wanted = stripPosition - pixels / content.width
        const least = Math.max(0, pullHomePage - 1)
        const most = Math.min(pageCount - 1, pullHomePage + 1)
        stripPosition = Math.max(least, Math.min(most, wanted))
    }

    function endPull() {
        if (!pulling) {
            return
        }
        pulling = false
        const pulled = stripPosition - pullStartPosition
        if (Math.abs(pulled) < pullShareThatTurns) {
            slideToPage(pullHomePage)
            return
        }
        slideToPage(pulled > 0 ? Math.ceil(stripPosition) : Math.floor(stripPosition))
    }

    // A touchpad does not always say when the fingers have left it; a pull
    // without news for this long is taken as over.
    Timer {
        id: pullQuiet
        interval: 150
        onTriggered: grid.endPull()
    }

    function scrolled(wheel) {
        // One notch of a mouse's wheel is 120 units of angle and comes
        // without a beginning or an end.
        const notchUnits = 120
        const angle = Math.abs(wheel.angleDelta.x) > Math.abs(wheel.angleDelta.y)
            ? wheel.angleDelta.x : wheel.angleDelta.y
        const fromWheel = wheel.phase === Qt.NoScrollPhase && Math.abs(angle) >= notchUnits
        const hasDistance = wheel.pixelDelta.x !== 0 || wheel.pixelDelta.y !== 0
        if (fromWheel || !hasDistance) {
            if (angle !== 0) {
                turnPage(angle < 0 ? 1 : -1)
            }
            return
        }

        // A touchpad: the strip follows the fingers along their main direction.
        const distance = Math.abs(wheel.pixelDelta.x) > Math.abs(wheel.pixelDelta.y)
            ? wheel.pixelDelta.x : wheel.pixelDelta.y
        pullBy(distance)
        if (wheel.phase === Qt.ScrollEnd) {
            pullQuiet.stop()
            endPull()
        } else {
            pullQuiet.restart()
        }
    }

    Item {
        id: content
        anchors.fill: parent
        opacity: grid.open && (grid.contentReady || !grid.holdingBack) ? 1 : 0
        // by where it goes, as open reaches the animation only after it has started
        Behavior on opacity {
            id: fading
            NumberAnimation { duration: fading.targetValue > 0 ? grid.openDuration : grid.closeDuration }
        }

        Loader {
            id: backdrop
            anchors.fill: parent
            active: grid.awake
            sourceComponent: Fill {
                fill: grid.desktopFill
                themeDirectory: grid.themeDirectory
                layer.enabled: true
                layer.effect: MultiEffect {
                    blurEnabled: (grid.looks.background_blur ?? 0) > 0
                    blur: 1
                    // The theme gives the blur as a Gaussian's sigma in pixels;
                    // Qt's blurMax is a radius, about three sigmas.
                    blurMax: 3 * (grid.looks.background_blur ?? 0)
                }
            }
        }
        Rectangle {
            anchors.fill: parent
            color: ThemeValues.color(grid.looks.background_veil ?? "#00000000")
        }

        // A press on empty space closes; a drag pulls the pages; the wheel
        // and the touchpad turn them.
        MouseArea {
            anchors.fill: parent

            property real lastX: 0
            property real pressedX: 0
            property bool dragging: false
            readonly property real dragStartDistance: 8

            onPressed: mouse => {
                pressedX = mouse.x
                lastX = mouse.x
                dragging = false
            }
            onPositionChanged: mouse => {
                if (!pressed) {
                    return
                }
                if (!dragging && Math.abs(mouse.x - pressedX) < dragStartDistance) {
                    return
                }
                dragging = true
                grid.pullBy(mouse.x - lastX)
                lastX = mouse.x
            }
            onReleased: {
                if (dragging) {
                    grid.endPull()
                } else {
                    grid.close()
                }
            }
            onCanceled: grid.endPull()
            onWheel: wheel => grid.scrolled(wheel)
        }

        // Everything but the backdrop: with "zoom", it settles into place
        // from a little larger as it fades in, as Launchpad's icons do, and
        // grows again as it fades out.
        Item {
            id: foreground
            anchors.fill: parent
            scale: grid.open || grid.motion.kind !== "zoom" ? 1 : grid.awayScale
            Behavior on scale {
                id: zooming
                readonly property bool arrives: targetValue === 1
                NumberAnimation {
                    duration: zooming.arrives ? grid.openDuration : grid.closeDuration
                    easing.type: zooming.arrives ? Easing.OutQuad : Easing.InQuad
                }
            }

            // --- The icons ----------------------------------------------------

            // Every application has its place on the strip, which is moved so
            // that the shown page is on the screen.
            Item {
                id: strip
                x: -Math.round(grid.stripPosition * content.width)
                width: content.width
                height: content.height

                // A page of icons each, built only while the grid is awake
                // and the page is on screen or next to it, ready for a swipe.
                Repeater {
                    model: grid.pageCount

                    Loader {
                        id: page

                        required property int index
                        readonly property real distance: Math.abs(index - grid.stripPosition)

                        x: index * content.width
                        width: content.width
                        height: content.height
                        // Also the page of an icon being dragged out, whose press
                        // must last until it is let go.
                        active: grid.awake && (distance < 2 || index === grid.draggedPage)
                        // The page shown at once; its neighbours a little at a
                        // time, so they do not hold up the first frame.
                        asynchronous: distance >= 0.5
                        visible: distance < 1

                        // cut at the page's foot, which rows pushed down by a folder go past
                        sourceComponent: Item {
                            height: grid.fit.gridTop + grid.rows * grid.fit.rowPitch
                            width: parent?.width ?? 0
                            clip: grid.openFolder !== null

                            Repeater {
                                model: grid.items.slice(page.index * grid.perPage, (page.index + 1) * grid.perPage)

                                Item {
                                    id: slot

                                    required property var modelData
                                    required property int index

                                    readonly property int column: index % grid.columns
                                    readonly property int row: Math.floor(index / grid.columns)
                                    readonly property bool isFolder: modelData.folder === true
                                    readonly property bool isOpen: isFolder && modelData.key === grid.openKey

                                    width: grid.fit.columnPitch
                                    height: grid.fit.rowPitch
                                    x: grid.fit.side + column * width
                                    y: grid.fit.firstIconTop + row * height + grid.rowMove(page.index, row)
                                    // Launchpad fades the rest to grey as well as down
                                    readonly property bool faded: grid.openFolder !== null && !isOpen

                                    Item {
                                        // the layer reaches up over a folder's badge
                                        readonly property int above: Math.ceil(grid.fit.iconSize / 8)
                                        y: -above
                                        width: slot.width
                                        height: slot.height + above
                                        opacity: slot.faded ? 1 - (1 - grid.fadedOpacity) * grid.folderOpening : 1
                                        layer.enabled: slot.faded
                                        layer.effect: MultiEffect {
                                            saturation: -grid.folderOpening
                                        }

                                        Loader {
                                            y: parent.above
                                            sourceComponent: slot.isFolder ? folderTile : programCell
                                        }
                                    }
                                    Component {
                                        id: programCell
                                        AppGridCell {
                                            appGrid: grid
                                            entry: slot.modelData
                                            counted: page.distance < 0.5
                                        }
                                    }
                                    Component {
                                        id: folderTile
                                        AppGridFolderTile {
                                            appGrid: grid
                                            folder: slot.modelData
                                            labelOpacity: slot.isOpen ? 0 : 1
                                            onClicked: grid.openFolderAt(slot.modelData.key)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // with a folder open a press or a turn outside its band only closes the folder
            MouseArea {
                anchors.fill: parent
                visible: grid.openFolder !== null
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onPressed: grid.closeFolder()
                onWheel: wheel => wheel.accepted = true
            }

            AppGridFolder {
                anchors.fill: parent
                appGrid: grid
                folder: grid.openFolder ?? ({ title: "", entries: [] })
                place: grid.folderPlace ?? ({ top: 0, height: 0, shift: 0, lower: 0, titleRoom: 0 })
                opening: grid.openFolder !== null ? grid.folderOpening : 0
                arrowX: grid.fit.side + (grid.folderColumn + 0.5) * grid.fit.columnPitch
                contentShown: !grid.folderClosing
            }

            // --- The search field ---------------------------------------------

            Item {
                id: searchBox
                width: grid.searchLooks.width ?? 240
                height: grid.searchLooks.height ?? 28
                x: Math.round((content.width - width) / 2)
                y: grid.searchLooks.top ?? 24

                Fill {
                    anchors.fill: parent
                    fill: grid.searchLooks.background ?? ({ color: "#00000040", radius: 6 })
                    themeDirectory: grid.themeDirectory
                }
                Image {
                    readonly property var inset: grid.searchLooks.icon_inset ?? [8, 6]
                    visible: grid.searchLooks.icon !== undefined
                    x: inset[0]
                    y: inset[1]
                    source: grid.searchLooks.icon !== undefined
                        ? "file://" + grid.themeDirectory + "/" + grid.searchLooks.icon : ""
                }
                TextInput {
                    id: searchField
                    x: grid.searchLooks.text_left ?? 10
                    width: parent.width - x - 10
                    anchors.verticalCenter: parent.verticalCenter
                    clip: true
                    focus: true
                    color: ThemeValues.color(grid.searchLooks.text_color ?? "#ffffff")
                    font.family: grid.theme.fonts.interface.family
                    font.pixelSize: grid.theme.fonts.interface.size
                    onTextChanged: grid.jumpToPage(0)

                    // The field has the keyboard for as long as the grid is
                    // up, so the grid's own keys are handled here.
                    Keys.onEscapePressed: {
                        if (grid.openFolder !== null) {
                            grid.closeFolder()
                        } else if (text !== "") {
                            text = ""
                        } else {
                            grid.close()
                        }
                    }
                    // Return starts the only application left.
                    onAccepted: {
                        if (grid.applications.length === 1) {
                            StartProgram.start(Quickshell, grid.applications[0], null)
                            grid.close()
                        }
                    }
                    Keys.onPressed: event => {
                        // typed text takes the arrow keys and an open folder holds the page
                        if (text !== "" || grid.openFolder !== null) {
                            return
                        }
                        if (event.key === Qt.Key_Left) {
                            grid.turnPage(-1)
                            event.accepted = true
                        } else if (event.key === Qt.Key_Right) {
                            grid.turnPage(1)
                            event.accepted = true
                        }
                    }
                }
                // Keeps a press in the field from closing the grid.
                MouseArea {
                    anchors.fill: parent
                    onClicked: searchField.forceActiveFocus()
                }
            }

            // --- The page dots --------------------------------------------------

            Row {
                visible: grid.pageCount > 1 && grid.openFolder === null
                readonly property real dotSize: grid.dotLooks.size ?? 8
                spacing: (grid.dotLooks.pitch ?? 16) - dotSize
                x: Math.round((content.width - width) / 2)
                y: content.height - grid.fit.dotsAboveBottom - dotSize / 2

                Repeater {
                    model: grid.pageCount

                    Rectangle {
                        required property int index
                        width: parent.dotSize
                        height: parent.dotSize
                        radius: width / 2
                        color: ThemeValues.color(index === grid.page
                            ? (grid.dotLooks.color ?? "#ffffff")
                            : (grid.dotLooks.other_color ?? "#ffffff50"))

                        MouseArea {
                            anchors.fill: parent
                            anchors.margins: -4
                            onClicked: grid.slideToPage(parent.index)
                        }
                    }
                }
            }
        }
    }

    onOpenChanged: {
        if (open) {
            searchField.forceActiveFocus()
            holdingBack = true
            holdLimit.restart()
        } else {
            warmUp()
        }
    }

    // --- A program's menu (secondary click) ---------------------------------

    readonly property var words: (settings.config.app_grid ?? ({}))
    property var menuEntry: null
    readonly property int openId: 1
    readonly property int keepId: 2
    readonly property int hideId: 3
    readonly property int shortcutId: 4

    function openMenu(entry, screenX, screenY) {
        menuEntry = entry
        programMenu.menuX = screenX
        programMenu.menuY = screenY
        const items = [
            { id: openId, label: words.open_label ?? "Open", enabled: true, separator: false,
              checkable: false, checked: false, shortcut: [], children: [] }
        ]
        const shortcutOffered = DesktopShortcut.offered(settings, choices)
        if (dock !== null || shortcutOffered) {
            items.push({ id: 0, label: "", enabled: false, separator: true,
                         checkable: false, checked: false, shortcut: [], children: [] })
        }
        if (dock !== null) {
            items.push({ id: keepId, label: words.keep_in_dock_label ?? "Keep in Dock", enabled: !dock.contentsLocked,
                         separator: false, checkable: true, checked: dock.keeps(entry.id), shortcut: [], children: [] })
        }
        if (shortcutOffered) {
            items.push({ id: shortcutId, label: words.shortcut_label ?? "Create Desktop Shortcut", enabled: true,
                         separator: false, checkable: false, checked: false, shortcut: [], children: [] })
        }
        items.push({ id: 0, label: "", enabled: false, separator: true,
                     checkable: false, checked: false, shortcut: [], children: [] })
        items.push({ id: hideId, label: words.hide_label ?? "Hide from the App Grid", enabled: true,
                     separator: false, checkable: false, checked: false, shortcut: [], children: [] })
        programMenu.items = items
        programMenu.open = true
    }

    MenuOverlay {
        id: programMenu
        screen: grid.screen
        settings: grid.settings
        onDismissed: open = false
        onChosen: id => {
            open = false
            const entry = grid.menuEntry
            if (entry === null) {
                return
            }
            if (id === grid.openId) {
                StartProgram.start(Quickshell, entry, null)
                grid.close()
            } else if (id === grid.keepId) {
                grid.dock.setKept(entry.id, !grid.dock.keeps(entry.id))
            } else if (id === grid.shortcutId) {
                DesktopShortcut.create(Quickshell, grid.settings, grid.choices, entry, themeIcons)
            } else if (id === grid.hideId) {
                // Settings, App Icons shows it again.
                const hidden = grid.choices.value("app_grid", "hidden") ?? []
                grid.choices.set("app_grid", "hidden", hidden.concat([entry.id]))
            }
        }
    }
}
