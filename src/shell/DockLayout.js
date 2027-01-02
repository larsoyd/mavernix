// layout sums for a dock as at the bottom of the screen, which DockAxis.js turns onto a side
// along the dock from its start, across it up from the screen's edge

.pragma library

// A theme size written as [factor, offset]: factor * tileSize + offset.
function sized(rule, tileSize) {
    return Math.trunc(rule[0] * tileSize + rule[1])
}

function iconSize(looks, config, screenHeight) {
    if (config.icon_size !== undefined) {
        return config.icon_size
    }
    if (looks.compact_icon_size !== undefined && screenHeight <= looks.compact_up_to_height) {
        return looks.compact_icon_size
    }
    return looks.icon_size
}

// Deliberately not rounded, so a shrunk row fills the width exactly.
function fittingTileSize(looks, wantedTileSize, units, screenWidth) {
    const spareTiles = looks.fit_spare_tiles
    const overhang = looks.fit_overhang
    if (wantedTileSize * (units + spareTiles) > screenWidth + overhang) {
        return (screenWidth + overhang) / (units + spareTiles)
    }
    return wantedTileSize
}

// Magnification: how far a point is pushed sideways, following a quarter
// sine wave around the pointer. Pushing points apart is what enlarges tiles.
function push(position, pointer, reach, amount) {
    if (amount === 0) {
        return 0
    }
    const distance = position - pointer
    if (distance <= -reach) {
        return -amount
    }
    if (distance >= reach) {
        return amount
    }
    return amount * Math.sin(Math.PI * distance / (2 * reach))
}

// The push amount that grows the tile under the pointer by `growth` pixels:
// each edge, half a tile away, moves by amount * sin(pi * tile / 4 reach).
function pushAmount(tileSize, reach, growth) {
    if (growth <= 0) {
        return 0
    }
    return growth / (2 * Math.sin(Math.PI * tileSize / (4 * reach)))
}

// The resting row (nothing magnified). `widths` are in tile units (1 for an
// icon, less for a separator). Returns { tiles: [{ left, width }], start, end }.

// pinning is "start" or "end" for a row at that end of the screen, else it stands in the middle
function row(looks, widths, tileSize, screenWidth, pinning) {
    let units = 0
    for (const width of widths) {
        units += width
    }
    const length = units * tileSize
    const endRoom = endPadding(looks, tileSize) + 6 - looks.row_shift
    const start = pinning === "start" ? endRoom
        : pinning === "end" ? screenWidth - endRoom - length
        : screenWidth / 2 - length / 2 + looks.row_shift

    const tiles = []
    let position = start
    for (const width of widths) {
        tiles.push({ left: position, width: width * tileSize })
        position += width * tileSize
    }

    return { tiles: tiles, start: start, end: start + length }
}

// The current magnification, in the form pushedPosition() takes.
function pushNow(looks, tileSize, rowStart, rowEnd, pointer, growth) {
    const reach = looks.magnification_reach * tileSize
    return {
        pointer: Math.max(rowStart, Math.min(rowEnd, pointer)),
        reach: reach,
        amount: pushAmount(tileSize, reach, growth)
    }
}

function pushedPosition(position, now) {
    return position + push(position, now.pointer, now.reach, now.amount)
}

// Rounded so that neighbouring tiles still touch.
function tileEdges(restLeft, restWidth, now) {
    const left = pushedPosition(restLeft, now)
    const right = pushedPosition(restLeft + restWidth, now)
    const roundedLeft = Math.floor(left + 0.5)
    return { left: roundedLeft, right: roundedLeft + Math.floor(right - left + 0.5) }
}

// how far the shelf goes on past the row at each end
function endPadding(looks, tileSize) {
    return Math.min(sized(looks.end_padding, tileSize), looks.end_padding_most ?? Infinity)
}

function shelfEdges(looks, tileSize, rowStart, rowEnd, now) {
    const padding = endPadding(looks, tileSize)
    const left = Math.floor(pushedPosition(rowStart, now) - padding + 0.5)
    const right = left + Math.floor(pushedPosition(rowEnd, now) + padding - looks.end_trim - left + 0.5)
    return { left: left, right: right }
}

// how bright the light of a program on its way is, where no bounce tells of it
function pulse(ms) {
    const wave = Math.cos(Math.PI * ms / 1000)
    return 0.25 + 0.75 * wave * wave
}

// a progress bar's place, from the tile's lower left corner down, inset is the rim around its fill
function progressBar(tileSide, beside, roomBelow) {
    const inFromSide = tileSide / 10
    const bar = { x: Math.round(inFromSide), width: Math.round(tileSide - 2 * inFromSide) }
    if (beside) {
        const height = Math.round(tileSide * 0.12)
        return Object.assign(bar, { y: -Math.round(tileSide * 0.15) - height, height: height, inset: 1 })
    }
    const leastFromEdge = 6
    const raised = Math.min(inFromSide, Math.max(0, leastFromEdge + inFromSide - roomBelow))
    return Object.assign(bar, { y: -Math.round(raised), height: inFromSide, inset: 0 })
}

// never narrower than it is high, or its round ends would not fit
function progressWidth(share, width, height, inset) {
    return share <= 0 ? 0 : Math.max(height - 2 * inset, Math.round(share * width) - 2 * inset)
}

// a fan has an entry for each 64 points of the screen's height at most, past that it is a grid
function automaticView(entries, screenHeight, sideways) {
    const mostInFan = 15
    return sideways || entries > Math.min(screenHeight / 64, mostInFan) ? "grid" : "fan"
}

// the dock's menu looks over the ordinary ones, whose drawn marks take the dock's text colour
function menuLooks(menu, own) {
    const looks = Object.assign({}, menu, own)
    for (const shape of ["check_mark_shape", "submenu_arrow_shape"]) {
        if (own.text_color !== undefined && own[shape] === undefined && looks[shape] !== undefined) {
            looks[shape] = Object.assign({}, looks[shape], { color: own.text_color })
        }
    }
    return looks
}

function windowMatchesPlace(window, place) {
    return window.appId === place.runsAs
        && ((place.windowTitle ?? "") === "" || window.title === place.windowTitle)
}

// the key of a place that is no window, separator or trash
function placeKey(place) {
    if ((place.custom ?? null) !== null) {
        return "custom " + JSON.stringify(place.custom)
    }
    if ((place.windowTitle ?? "") !== "") {
        return "pip " + place.windowTitle
    }
    if ((place.appId ?? "") !== "") {
        return "program " + place.appId
    }
    return "entry " + place.entry.id
}

// the places of open windows that no kept place stands for, entries are added to listed
// a program without a desktop entry goes by its app ID, a nameless picture-in-picture by its title
function runningPlaces(windows, listed, entryOf, isPip) {
    const places = []
    const keys = []
    for (const window of windows) {
        const entry = entryOf(window.appId, window.title)
        if (entry !== null) {
            if (!listed.includes(entry)) {
                places.push({ isSeparator: false, entry: entry, window: null, isTrash: false,
                              kept: false, listedAs: entry.id, runsAs: window.appId })
                listed.push(entry)
            }
            continue
        }
        const pip = isPip(window.appId, window.title)
        if (window.appId === "" && !pip) {
            continue
        }
        const place = { isSeparator: false, entry: null, window: null, isTrash: false, kept: false,
                        appId: window.appId, windowTitle: pip ? window.title : "", runsAs: window.appId }
        if (!keys.includes(placeKey(place))) {
            keys.push(placeKey(place))
            places.push(place)
        }
    }
    return places
}

// launching holds { since, until } in ms per id, endsText a line "SECONDS<tab>ID" per end
function stillLaunching(launching, runningIds, endsText, now) {
    const lastEnd = {}
    for (const line of endsText.split("\n")) {
        const tab = line.indexOf("\t")
        const started = Number(line.slice(0, tab)) * 1000
        if (Number.isFinite(started)) {
            const id = line.slice(tab + 1)
            lastEnd[id] = Math.max(lastEnd[id] ?? 0, started)
        }
    }
    const left = {}
    for (const id of Object.keys(launching)) {
        const launch = launching[id]
        // a start is told in whole seconds and comes a moment after the dock marked it
        const ended = (lastEnd[id] ?? -Infinity) >= launch.since - 1000
        if (!runningIds[id] && launch.until > now && !ended) {
            left[id] = launch
        }
    }
    return left
}

function minimizedPlace(window, entry) {
    return { isSeparator: false, entry: entry, window: window, isWindow: true, isTrash: false,
             appId: window.appId, windowTitle: window.title }
}

// the row to show: live plus the places that left it and still shrink away
// an unkept program with no window left, or a closed minimised window
function withLeaving(shown, live, leaves, openWindows) {
    const goes = place => place.isWindow ? !openWindows.includes(place.window)
        : place.kept === false && !openWindows.some(window => windowMatchesPlace(window, place))
    const result = live.slice()
    let after = -1
    for (const place of shown) {
        const index = result.findIndex(other => other.key === place.key)
        if (index >= 0) {
            after = index
        } else if (place.leaving || (leaves && goes(place))) {
            after += 1
            result.splice(after, 0, place.leaving ? place
                : Object.assign({}, place, { leaving: true, listedAs: undefined }))
        }
    }
    return result
}
