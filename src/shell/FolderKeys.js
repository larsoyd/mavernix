// which entry a key goes to in an open folder of the dock, and how large its grid is asked to be

.pragma library

// seen is { count, columns, first, last }, the last two being what is in view
// with none chosen, at is -1 and the first or last in view is next
function inGrid(key, at, seen) {
    const last = seen.count - 1
    const goesBack = ["left", "up", "backtab"].includes(key)
    if (!goesBack && !["right", "down", "tab"].includes(key)) {
        return at
    }
    if (at < 0) {
        return Math.min(goesBack ? seen.last : seen.first, last)
    }
    if (key === "tab" || key === "backtab") {
        return (at + (goesBack ? last : 1)) % seen.count
    }
    const to = at + (goesBack ? -1 : 1) * (key === "up" || key === "down" ? seen.columns : 1)
    return to < 0 || to > last ? at : to
}

// entry 0 stands nearest to the dock, so up is on
function inFan(key, at, count) {
    const on = key === "up" || key === "right" ? "right" : key === "down" || key === "left" ? "left" : key
    return inGrid(on, at, { count: count, columns: 1, first: 0, last: count - 1 })
}

const smallest = 80
const largest = 512
const step = 16
const usual = 128

// the next size up or down, where none is set yet the grid fits the screen
function resized(size, by) {
    const now = typeof size === "number" ? Math.max(smallest, Math.min(largest, size)) : usual
    const next = by > 0 ? Math.floor(now / step) + 1 : Math.ceil(now / step) - 1
    return Math.max(smallest, Math.min(largest, next * step))
}

function addressOf(path) {
    return "file://" + path.split("/").map(encodeURIComponent).join("/")
}
