// What the dock's menus list: a place's menu on a secondary press (a
// program, the trash, a minimised window, a folder, the dock itself) and a
// folder shown as a list. Wording is the config's (dock.words). Each item
// has an id; the dock (Dock.qml, menuChosen) does what the chosen id says.
//
// Items are plain objects in MenuBox's form.

import QtQuick
import "StackSize.js" as StackSize

QtObject {
    id: menus

    // The config's [dock] table and its words, and the dock's DockFolders (dockFolders).
    required property var config
    required property var words
    required property var dockFolders
    // what some entries say: whether magnification is on and the trash empty
    property bool magnificationWanted: false
    property bool hidesItself: false
    // where the dock is: left, bottom or right
    property string side: "bottom"
    readonly property var sides: ["left", "bottom", "right"]
    // how windows minimize now, empty where that cannot be picked
    property string minimizeEffect: ""
    readonly property var minimizeEffects: ["genie", "scale", "suck"]
    property bool trashIsEmpty: true
    // the desktop shows its files, so a program can get a launcher there
    property bool shortcutsOffered: false
    // The user has given the dock a size of their own.
    property bool resizedByUser: false
    // what the user locked is greyed
    property bool sizeLocked: false
    property bool contentsLocked: false
    property bool positionLocked: false
    // the app grid gathers programs into folders by category
    property bool appGridCategories: false
    // Folders the dock's own menu offers to add ([{ label, kept }], see
    // Dock.qml, addableFolders); one already kept is greyed.
    property var addableFolders: []

    // --- Ids ------------------------------------------------------------------------

    readonly property int keepId: 1
    readonly property int removeId: 2
    readonly property int openId: 4
    readonly property int quitId: 5
    readonly property int emptyTrashId: 6
    readonly property int magnificationId: 7
    readonly property int openFolderId: 8
    readonly property int settingsId: 9
    readonly property int originalSizeId: 10
    readonly property int clipboardPauseId: 11
    readonly property int clipboardClearId: 12
    readonly property int clipboardSettingsId: 13
    readonly property int shortcutId: 14
    readonly property int hidingId: 15
    readonly property int appGridCategoriesId: 16
    readonly property int hideId: 17
    readonly property int hideOthersId: 18
    readonly property int showId: 19
    readonly property int forceQuitId: 20
    readonly property int showInFinderId: 21
    readonly property int openAtLoginId: 22
    readonly property int allDesktopsId: 23
    readonly property int thisDesktopId: 24
    readonly property int noDesktopId: 25
    readonly property int showAllWindowsId: 26
    readonly property int positionBaseId: 700
    // Ranges of ids, kept in ascending order: the dock tests them from the
    // highest down. A program's windows, a folder's orders and views, a
    // program's own entries (its desktop entry's actions), a listed folder's
    // files.
    readonly property int windowBaseId: 100
    readonly property int orderBaseId: 200
    readonly property int viewBaseId: 300
    readonly property int actionBaseId: 400
    readonly property int addFolderBaseId: 500
    readonly property int sizeBaseId: 600
    readonly property int minimizeBaseId: 750
    readonly property int displayBaseId: 800
    readonly property int recentBaseId: 900
    readonly property int fileBaseId: 10000

    function entry(id, label, enabled, children) {
        return { id: id, label: label, enabled: enabled ?? true, separator: false,
                 checkable: false, checked: false, shortcut: [], children: children ?? [] }
    }

    function separator() {
        return { id: -1, label: "", enabled: false, separator: true,
                 checkable: false, checked: false, shortcut: [], children: [] }
    }

    function ticked(id, label, isChosen) {
        const item = entry(id, label)
        item.checkable = true
        item.checked = isChosen
        return item
    }

    // the row becomes the other one while Option is held
    function withAlternate(item, id, label) {
        item.alternate = { id: id, label: label }
        return item
    }

    function removal() {
        return entry(removeId, words.remove ?? "Remove from dock", !contentsLocked)
    }

    // --- A place's menu -----------------------------------------------------------

    // The menu of a place in the dock (Dock.qml's places), whose tile is `tile`.

    // facts is what the dock knows of a program (programFacts), and what it does not say has no row
    function forPlace(place, tile, facts) {
        if (place.isSeparator) {
            return forDock()
        }
        if (place.isTrash) {
            return [
                entry(openId, words.open ?? "Open"),
                separator(),
                // Nothing to empty, or no command for it: greyed.
                entry(emptyTrashId, words.empty_trash ?? "Empty trash",
                      !trashIsEmpty && config.trash_empty !== undefined)
            ]
        }
        if (place.window !== null) {
            return windowsAndActions(tile).concat([entry(openId, (words.open_named ?? "Open “%1”").arg(place.window.title))])
        }
        if (dockFolders.isClipboard(place.custom)) {
            return forClipboard(place.custom)
        }
        if (place.custom?.folder !== undefined || dockFolders.isProgramFolder(place.custom)) {
            return forFolder(place.custom)
        }
        const items = forProgram(place, tile, facts ?? ({}))
        if (place.custom?.shell === "app_grid") {
            items.push(separator(), ticked(appGridCategoriesId, words.app_grid_categories ?? "Show categories as folders",
                                           appGridCategories))
        }
        return items
    }

    // The dock's own menu, from a separator.
    function forDock() {
        const sideWords = [words.position_left ?? "Left", words.position_bottom ?? "Bottom", words.position_right ?? "Right"]
        const items = [
            entry(hidingId, hidesItself ? (words.hiding_off ?? "Turn hiding off") : (words.hiding_on ?? "Turn hiding on")),
            entry(magnificationId, magnificationWanted
                ? (words.magnification_off ?? "Turn magnification off")
                : (words.magnification_on ?? "Turn magnification on")),
            entry(-1, words.position ?? "Position on screen", !positionLocked,
                  sides.map((name, number) => ticked(positionBaseId + number, sideWords[number], name === side)))]
        if (minimizeEffect !== "") {
            const effectWords = [words.minimize_genie ?? "Genie Effect", words.minimize_scale ?? "Scale Effect",
                                 words.minimize_suck ?? "Suck Effect"]
            items.push(entry(-1, words.minimize_using ?? "Minimize Using", true,
                             minimizeEffects.map((name, number) => ticked(minimizeBaseId + number, effectWords[number], name === minimizeEffect))))
        }
        if (resizedByUser) {
            items.push(entry(originalSizeId, words.original_size ?? "Reset to Original Size", !sizeLocked))
        }
        if (addableFolders.length > 0) {
            items.push(separator())
            items.push(entry(-1, words.add_to_dock ?? "Add to Dock", false))
            addableFolders.forEach((folder, number) =>
                items.push(entry(addFolderBaseId + number, folder.label, !folder.kept && !contentsLocked)))
        }
        if (config.settings_command !== undefined) {
            items.push(separator())
            items.push(entry(settingsId, words.settings ?? "Dock settings…"))
        }
        return items
    }

    function windowsAndActions(tile) {
        const items = []
        const windows = tile.windows
        for (let number = 0; number < windows.length; number++) {
            items.push(ticked(windowBaseId + number, windows[number].title, windows[number].activated))
        }
        if (windows.length > 0) {
            items.push(separator())
        }

        // The program's own entries, such as "New Window", from its desktop
        // entry, after its windows as on the original. The original offers
        // them only while the program runs; [dock] actions_when_closed
        // offers them always, to start a program straight into one.
        const actions = tile.entry?.actions ?? []
        if (actions.length > 0 && (tile.running || (config.actions_when_closed ?? true))) {
            for (let number = 0; number < actions.length; number++) {
                items.push(entry(actionBaseId + number, actions[number].name))
            }
            items.push(separator())
        }
        return items
    }

    // the desktop a program was given, another than the one shown has a row only then
    function desktopsOf(desktop) {
        const given = desktop.given
        const items = [ticked(allDesktopsId, words.all_desktops ?? "All Desktops", given === "all"),
                       ticked(thisDesktopId, words.this_desktop ?? "This Desktop", given === desktop.shown)]
        if (typeof given === "number" && given !== desktop.shown) {
            items.push(ticked(-1, (words.desktop_number ?? "Desktop %1").arg(given), true))
        }
        return items.concat([ticked(noDesktopId, words.no_desktop ?? "None", given === undefined)])
    }

    function forProgram(place, tile, facts) {
        const alive = tile.running || (facts.alive ?? false)
        const hangs = facts.hangs ?? false
        const items = hangs ? [entry(-1, words.not_responding ?? "Application Not Responding", false), separator()] : []
        items.push(...windowsAndActions(tile))
        if ((facts.recents ?? []).length > 0) {
            items.push(entry(-1, words.open_recent ?? "Open Recent", true, facts.recents.map((document, number) => {
                const item = entry(recentBaseId + number, document.name)
                item.icon = document.icon ?? ""
                return item
            })), separator())
        }

        // A running program can be kept or let go; a kept idle one only removed.
        // One without a desktop entry (no listedAs) cannot be kept. In the
        // menu itself rather than the original's Options submenu, to be found.
        if (place.listedAs !== undefined) {
            if (alive) {
                const keep = ticked(keepId, words.keep ?? "Keep in dock", place.kept)
                keep.enabled = !contentsLocked
                items.push(keep)
            } else {
                items.push(removal())
            }
            if (facts.atLogin !== undefined) {
                items.push(ticked(openAtLoginId, words.open_at_login ?? "Open at Login", facts.atLogin))
            }
            if ((facts.launcher ?? "") !== "") {
                items.push(entry(showInFinderId, words.show_in_finder ?? "Show in Finder"))
            }
            if (facts.desktop !== undefined) {
                items.push(entry(-1, words.assign_to ?? "Assign To", true, desktopsOf(facts.desktop)))
            }
            if (shortcutsOffered && tile.entry) {
                items.push(entry(shortcutId, words.shortcut ?? "Create Desktop Shortcut"))
            }
            items.push(separator())
        }
        if (tile.running && (facts.showsAll ?? false)) {
            items.push(entry(showAllWindowsId, words.show_all_windows ?? "Show All Windows"))
        }
        if (!tile.running) {
            items.push(entry(openId, words.open ?? "Open"))
        } else if (facts.hidden ?? false) {
            items.push(entry(showId, words.show ?? "Show"))
        } else if (facts.hides ?? false) {
            const hide = entry(hideId, words.hide ?? "Hide")
            items.push((facts.others ?? false) ? withAlternate(hide, hideOthersId, words.hide_others ?? "Hide Others") : hide)
        }
        const force = words.force_quit ?? "Force Quit"
        if (hangs) {
            items.push(entry(forceQuitId, force))
        } else if (alive) {
            const quit = entry(quitId, words.quit ?? "Quit")
            items.push((facts.stops ?? false) ? withAlternate(quit, forceQuitId, force) : quit)
        }
        return items
    }

    // the clipboard's menu: its view and size, pausing and clearing its history, removing it
    function forClipboard(place) {
        const history = dockFolders.clipboard
        const viewWords = { grid: words.view_grid ?? "Grid", list: words.view_list ?? "List" }
        const views = ["grid", "list"].map(view => ticked(viewBaseId + dockFolders.views.indexOf(view), viewWords[view],
                                                          dockFolders.viewOf(place) === view))
        const sizeWords = { small: words.size_small ?? "Small", medium: words.size_medium ?? "Medium",
                            large: words.size_large ?? "Large" }
        const sizes = StackSize.names.map((size, number) => ticked(sizeBaseId + number, sizeWords[size],
                                                                   StackSize.named(place.size) === size))
        return [entry(-1, words.view_as ?? "Show contents as", false)].concat(views, [
            separator(),
            entry(-1, words.size ?? "Size", false)], sizes, [
            separator(),
            ticked(clipboardPauseId, words.clipboard_pause ?? "Pause Clipboard History", history?.paused ?? false),
            entry(clipboardClearId, words.clipboard_clear ?? "Clear History",
                  (history?.total ?? 0) > (history?.pinnedCount ?? 0)),
            separator(),
            removal(),
            separator(),
            entry(clipboardSettingsId, words.clipboard_settings ?? "Clipboard Settings…")
        ])
    }

    // the clipboard history as a list menu, newest first: { items, files } as folderList
    function clipboardList(entries, icons, size) {
        const longest = StackSize.bounds(size).longest
        const files = entries.slice()
        const items = files.map((file, number) => {
            const name = file.name.length > longest ? file.name.substring(0, longest - 1) + "…" : file.name
            const item = entry(fileBaseId + number, name)
            item.icon = file.picture !== "" ? file.picture
                : icons.forFolderEntry({ icon: file.icon ?? (file.kind === "link" ? "text-html" : "text-plain"),
                                         genericIcon: file.genericIcon ?? "text-x-generic" })
            return item
        })
        if (items.length === 0) {
            items.push(entry(-1, words.clipboard_empty ?? "No Copied Items", false))
        }
        const history = dockFolders.clipboard
        items.push(separator())
        items.push(entry(clipboardClearId, words.clipboard_clear ?? "Clear History",
                         (history?.total ?? 0) > (history?.pinnedCount ?? 0)))
        return { items: items, files: files }
    }

    // A folder's menu: its order and view, removing it, opening it.
    function forFolder(folder) {
        const heading = label => entry(-1, label, false)
        const orderWords = [words.sort_name ?? "Name", words.sort_added ?? "Date added",
                            words.sort_modified ?? "Date modified",
                            words.sort_created ?? "Date created", words.sort_kind ?? "Kind"]
        const displayWords = { stack: words.display_stack ?? "Stack",
                               folder: words.display_folder ?? "Folder" }
        const viewWords = { fan: words.view_fan ?? "Fan", grid: words.view_grid ?? "Grid",
                            list: words.view_list ?? "List", automatic: words.view_automatic ?? "Automatic" }

        const items = [heading(words.sort_by ?? "Sort by")]
        dockFolders.orders.forEach((order, number) => items.push(
            ticked(orderBaseId + number, orderWords[number], (folder.order ?? "name") === order)))
        items.push(separator())
        items.push(heading(words.display_as ?? "Display as"))
        dockFolders.displays.forEach((display, number) => items.push(
            ticked(displayBaseId + number, displayWords[display], dockFolders.displayOf(folder) === display)))
        items.push(separator())
        items.push(heading(words.view_as ?? "Show contents as"))
        dockFolders.views.forEach((view, number) => items.push(
            ticked(viewBaseId + number, viewWords[view], dockFolders.viewOf(folder) === view)))
        items.push(separator())
        items.push(removal())
        if (folder.folder !== undefined) {
            items.push(entry(showInFinderId, words.show_in_finder ?? "Show in Finder"))
        }
        items.push(separator())
        items.push(entry(openFolderId, (words.open_named ?? "Open “%1”").arg(folder.name ?? "")))
        return items
    }

    // --- A folder as a list --------------------------------------------------------

    // The list of a folder's entries, then the entry that opens the folder:
    // { items, files }, where the files are the ones the items offer, a
    // file's id being fileBaseId plus its place among them. `icons` is an
    // IconSource.
    function folderList(folder, entries, icons) {
        const files = []
        const items = listItems(entries, files, icons)
        if (items.length > 0) {
            items.push(separator())
        }
        items.push(entry(openFolderId, dockFolders.openWholeLabel(folder)))
        return { items: items, files: files }
    }

    // Items for entries, with their icons; a folder inside is a submenu of its
    // own entries. Each file is added to `files`.
    function listItems(entries, files, icons) {
        return entries.map(file => {
            let item
            if (file.entries !== undefined) {
                item = entry(-1, file.name, true, listItems(file.entries, files, icons))
            } else {
                item = entry(fileBaseId + files.length, file.name)
                files.push(file)
            }
            item.icon = icons.forFolderEntry(file)
            return item
        })
    }
}
