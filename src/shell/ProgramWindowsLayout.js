.pragma library

// around a window and its title in their cell
const inset = 8

// how large a window is in the room it has, never larger than it is
function fitted(window, roomWidth, roomHeight) {
    const width = Math.max(1, window.width)
    const height = Math.max(1, window.height)
    const scale = Math.min(1, Math.max(1, roomWidth) / width, Math.max(1, roomHeight) / height)
    return { width: width * scale, height: height * scale }
}

// the rows that show the most of all windows together, the fewest of those
function rowsFor(windows, area, titleHeight) {
    let best = { rows: 1, shown: -1 }
    for (let rows = 1; rows <= windows.length; rows++) {
        const columns = Math.ceil(windows.length / rows)
        const roomWidth = area.width / columns - 2 * inset
        const roomHeight = area.height / rows - 2 * inset - titleHeight
        const shown = windows.reduce((sum, window) => {
            const size = fitted(window, roomWidth, roomHeight)
            return sum + size.width * size.height
        }, 0)
        if (shown > best.shown * 1.000001) {
            best = { rows: rows, shown: shown }
        }
    }
    return best.rows
}

// things in one row stand on one line, whatever their heights, but for rounding
function foot(target) {
    return target.y + target.height
}
function sameRow(one, other) {
    return Math.abs(foot(one) - foot(other)) < 2
}

// the next of { key, x, y, width, height } from one of them in the direction of an arrow key
// sideways goes on into the next row, and with nowhere to go it stays
function next(targets, from, direction) {
    const order = targets.slice().sort((one, other) => sameRow(one, other) ? one.x - other.x : foot(one) - foot(other))
    const onward = direction === "right" || direction === "down"
    const at = order.findIndex(target => target.key === from)
    if (at < 0) {
        return order[onward ? 0 : order.length - 1]?.key ?? ""
    }
    if (direction === "left" || direction === "right") {
        return (order[at + (onward ? 1 : -1)] ?? order[at]).key
    }
    const here = order[at]
    const beyond = order.filter(target => !sameRow(target, here) && foot(target) > foot(here) === onward)
    const far = target => Math.abs(foot(target) - foot(here)) * 1000
        + Math.abs(target.x + target.width / 2 - here.x - here.width / 2)
    return beyond.reduce((best, target) => far(target) < far(best) ? target : best, beyond[0] ?? here).key
}

// the first whose title has a word that begins with what was typed
function titled(targets, typed) {
    const wanted = typed.toLowerCase()
    const found = targets.find(target => target.title.toLowerCase().startsWith(wanted))
        ?? targets.find(target => target.title.toLowerCase().split(/[\s.,:;!?_()[\]{}"'“”‘’\/\\|–—-]+/).some(word => word.startsWith(wanted)))
    return found?.key ?? ""
}

// { id, x, y, width, height } of each window into places by id, its title goes under it
function place(windows, area, titleHeight) {
    const places = {}
    if (windows.length === 0) {
        return places
    }
    const rows = rowsFor(windows, area, titleHeight)
    const columns = Math.ceil(windows.length / rows)
    const cellWidth = area.width / columns
    const roomWidth = cellWidth - 2 * inset
    const roomHeight = area.height / rows - 2 * inset - titleHeight

    const down = windows.slice().sort((one, other) => one.y - other.y || one.height - other.height || one.id - other.id)
    // one row is only as high as it needs, in the middle of the screen
    const tallest = Math.max(...windows.map(window => fitted(window, roomWidth, roomHeight).height))
    const cellHeight = rows === 1 ? tallest + 2 * inset + titleHeight : area.height / rows
    const top = area.y + (area.height - rows * cellHeight) / 2

    for (let row = 0; row < rows; row++) {
        const across = down.slice(row * columns, (row + 1) * columns)
            .sort((one, other) => one.x - other.x || one.width - other.width || one.id - other.id)
        const left = area.x + (area.width - across.length * cellWidth) / 2
        across.forEach((window, column) => {
            const size = fitted(window, roomWidth, roomHeight)
            places[window.id] = {
                // on whole pixels, or one drawn as large as it is blurs
                x: Math.round(left + (column + 0.5) * cellWidth - size.width / 2),
                y: Math.round(top + (row + 1) * cellHeight - inset - titleHeight - size.height),
                width: size.width, height: size.height,
                // for the title, which may be wider than a narrow window
                titleRoom: roomWidth
            }
        })
    }
    return places
}
