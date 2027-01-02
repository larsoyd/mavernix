// what the keys do while the dock has the keyboard
// a row is a list of { key, label, stops, divides }, stops is false for what holds nothing

.pragma library

// the arrows that go along a dock and the one that points out of it
const ways = {
    bottom: { back: "left", on: "right", out: "up" },
    left: { back: "up", on: "down", out: "right" },
    right: { back: "up", on: "down", out: "left" }
}

// { act, onward } for a key by its name or letter with the modifiers held
// typing is that letters are waiting
function does(key, side) {
    const way = ways[side]
    if (key.name === way.back || key.name === way.on) {
        return { act: key.option ? "move" : "next", onward: key.name === way.on }
    }
    if (key.name === way.out) {
        return { act: "menu" }
    }
    if (key.name === "tab") {
        return { act: key.control ? "section" : "next", onward: !key.shift }
    }
    if (key.name === "pageup" || key.name === "pagedown") {
        return { act: key.option ? "moveend" : "section", onward: key.name === "pagedown" }
    }
    const plain = { home: "first", end: "last", "return": "open", escape: "leave" }[key.name]
    if (plain !== undefined) {
        return { act: plain }
    }
    if (key.name === "space" && !key.typing) {
        return { act: "open" }
    }
    if (key.name === "backspace") {
        return { act: key.typing ? "erase" : "" }
    }
    if (key.command) {
        return { act: { ".": "leave", q: "quit", h: "hide" }[key.name] ?? "" }
    }
    const writes = key.name.length === 1 || key.name === "space"
    return { act: writes && !key.control && !key.option ? "type" : "" }
}

// the one after or before, round at the ends
function next(row, from, onward) {
    const stops = row.filter(tile => tile.stops)
    const at = stops.findIndex(tile => tile.key === from)
    const to = at < 0 ? (onward ? 0 : stops.length - 1) : (at + (onward ? 1 : -1) + stops.length) % stops.length
    return stops[to]?.key ?? ""
}

// the first tile, the first after each separator and the last, round at the ends
function section(row, from, onward) {
    const stops = row.filter(tile => tile.stops)
    const begins = stops.filter((tile, at) => at === 0 || at === stops.length - 1
        || row.slice(row.indexOf(stops[at - 1]), row.indexOf(tile)).some(between => between.divides))
    const at = stops.findIndex(tile => tile.key === from)
    if (at < 0) {
        return next(row, "", onward)
    }
    const beyond = begins.filter(tile => onward ? stops.indexOf(tile) > at : stops.indexOf(tile) < at)
    return (onward ? beyond[0] ?? begins[0] : beyond[beyond.length - 1] ?? begins[begins.length - 1]).key
}

// the first whose label begins with what was typed, or else has a word that does
function labelled(row, typed) {
    const wanted = typed.toLowerCase()
    const named = row.filter(tile => tile.stops)
    const found = named.find(tile => tile.label.toLowerCase().startsWith(wanted))
        ?? named.find(tile => tile.label.toLowerCase().split(/[\s.,:&()-]+/).some(word => word.startsWith(wanted)))
    return found?.key ?? ""
}

// the new place of the tile at a place among count that are kept together
function movedTo(at, count, onward, whole) {
    if (whole) {
        return onward ? count - 1 : 0
    }
    return Math.max(0, Math.min(count - 1, at + (onward ? 1 : -1)))
}

// the edge a dock dragged by its separator goes to, "" in the middle of the screen
function edgeAt(x, y, width, height) {
    return y > 0.75 * height ? "bottom" : x < 0.25 * width ? "left" : x > 0.75 * width ? "right" : ""
}

function stepped(iconSize) {
    return Math.floor(iconSize / 16) * 16
}
