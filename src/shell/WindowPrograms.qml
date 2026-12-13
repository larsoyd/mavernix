pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Wayland
import Shell.Native

Singleton {
    id: programs

    // these windows carry no hint of their own
    readonly property var knownWindows: [
        { appId: /^(com\.mojang\.minecraft|Minecraft\*? .+)$/, name: "Minecraft", icon: "minecraft-launcher" }
    ]

    // entry ids by the steam id in their command and by their name
    property var steamEntries: ({})
    property var namedEntries: ({})

    // the folder the desktop shows, set by the shell from its settings
    property string shortcutFolder: ""

    WindowGames {
        id: games
        shortcutFolder: programs.shortcutFolder
    }

    IconSource {
        id: icons
    }

    function index() {
        const steam = {}
        const named = {}
        for (const entry of DesktopEntries.applications.values) {
            named[entry.name] = entry.id
            for (const word of entry.command) {
                const found = /^steam:\/\/rungameid\/(\d+)$/.exec(word)
                if (found !== null) {
                    steam[found[1]] = entry.id
                }
            }
        }
        steamEntries = steam
        namedEntries = named
    }

    Component.onCompleted: index()

    Connections {
        target: DesktopEntries
        function onApplicationsChanged() {
            programs.index()
        }
    }

    function known(appId) {
        return knownWindows.find(window => window.appId.test(appId)) ?? null
    }

    function steamId(appId) {
        return games.steamId(appId, games.revision)
    }

    function gameName(appId) {
        return games.gameName(appId, games.revision)
    }

    function isPip(appId, title) {
        const pip = /^picture[- ]in[- ]picture$/i
        return pip.test((title ?? "").trim()) || pip.test((appId ?? "").trim())
    }

    // the title tells apart windows that have no app ID, picture-in-picture
    // keeps its own dock tile instead of folding into its browser
    function entry(appId, title) {
        if (isPip(appId, title)) {
            return null
        }
        if (appId === "") {
            return launcher(appId, title)
        }
        const own = DesktopEntries.heuristicLookup(appId)
        if (own !== null) {
            return own
        }
        const steam = steamId(appId)
        const game = gameName(appId)
        if (steam !== "" || game !== "" || known(appId) !== null) {
            const id = steamEntries[steam] ?? namedEntries[game]
            return id !== undefined ? DesktopEntries.byId(id) : null
        }
        return launcher(appId, title)
    }

    // the entry that started the window's process, unless that is a terminal running something else
    function launcher(appId, title) {
        for (const id of games.windowLauncherEntries(appId, title ?? "", games.revision)) {
            const found = DesktopEntries.byId(id) ?? DesktopEntries.heuristicLookup(id)
            if (found !== null) {
                return found.categories.includes("TerminalEmulator") ? null : found
            }
        }
        return null
    }

    function name(appId, title) {
        if (isPip(appId, title)) {
            return (title ?? "") !== "" ? title : appId
        }
        const id = steamId(appId)
        const shown = title || (ToplevelManager.toplevels.values.find(window => window.appId === appId)?.title ?? "")
        return (id !== "" ? games.steamName(id) : "") || gameName(appId) || (known(appId)?.name ?? "")
            || games.shortcutName(appId, games.revision) || shown || appId
    }

    function icon(appId, title) {
        if (isPip(appId, title)) {
            return "mavernix-pip"
        }
        const id = steamId(appId)
        const wishes = id !== "" ? ["steam_icon_" + id, games.steamIcon(id)] : []
        const candidates = wishes.concat(games.lutrisIcon(gameName(appId)), known(appId)?.icon ?? "",
                                         games.shortcutIcon(appId, games.revision),
                                         games.programIcon(appId, games.revision))
        return candidates.find(candidate => icons.find(candidate) !== "")
            ?? (isPip(appId, title) ? "mavernix-pip" : appId)
    }
}
