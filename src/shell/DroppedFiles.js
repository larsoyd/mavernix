// The local files dropped from another program, for the dock, the desktop and
// the Theme Installer's well.
//
// text/uri-list is the usual place for them, but when the program offers a
// portal transfer (Dolphin always does), Qt fills it in through the document
// portal. Where that fails, Qt hands back the transfer's key instead of the
// files, in text/uri-list and text/plain alike. KDE programs also list the
// files in application/x-kde4-urilist, which Qt passes on as it is; programs
// without a uri-list put the paths in the plain text.

.pragma library

const formats = ["text/uri-list", "application/x-kde4-urilist", "text/plain"]

// marks the file of one of the dock's own tiles, which is linked to and never moved or copied
const dockTile = "application/x-mavernix-dock-tile"
function isDockTile(drop) {
    return (drop.formats ?? []).includes(dockTile)
}

// Fast, non-blocking check whether a drag advertises any file-carrying format.
// Never call getDataAsString() from onEntered/onPositionChanged on Wayland,
// because it triggers synchronous wl_data_offer_receive() pipe reads while the
// source application is mid-drag and can freeze it.
function canDrop(drag) {
    if (!drag || !drag.formats) {
        return false
    }
    for (const format of formats) {
        if (drag.formats.includes(format)) {
            return true
        }
    }
    return false
}

// the files and web addresses in one format's text, { files, links }, each link { url, title }
function read(format, text) {
    const files = []
    const links = []
    const lines = text.split(/\r?\n/).filter(line => line !== "" && !line.startsWith("#"))
    for (const line of lines) {
        if (line.startsWith("file://")) {
            files.push(decodeURIComponent(line.substring("file://".length)))
        } else if (line.startsWith("/")) {
            files.push(line)
        } else if (/^https?:\/\/[^\s/]+\S*$/.test(line)) {
            links.push({ url: line, title: line.replace(/^https?:\/\/(www\.)?/, "").split(/[/?#]/)[0] })
        }
    }
    // words that only mention an address are no link
    const whole = format !== "text/plain" || files.length + links.length === lines.length
    return whole ? { files: files, links: links } : { files: [], links: [] }
}

// what was dropped, from the first format that names any
function contents(drop) {
    for (const format of formats) {
        const found = read(format, drop.getDataAsString(format))
        if (found.links.length === 1) {
            // browsers give the page's title beside its address
            const title = drop.getDataAsString("text/x-moz-url").replace(/\0/g, "").split("\n")[1] ?? ""
            found.links[0].title = title.trim() !== "" ? title.trim() : found.links[0].title
        }
        if (found.files.length + found.links.length > 0) {
            return found
        }
    }
    return { files: [], links: [] }
}

// only the files, as paths
function paths(drop) {
    return contents(drop).files
}
