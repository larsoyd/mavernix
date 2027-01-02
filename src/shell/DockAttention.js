// the bounce of an icon whose program wants attention

.pragma library

// each rebound has half the height of the one before it
const rebounds = [500, 326, 212]
const reboundsMs = rebounds.reduce((sum, ms) => sum + ms, 0)

const cycleMs = 2000
const minuteMs = 60000

// the start of the next bounce, now or later, in milliseconds since the program began to ask
// a minute of them, a minute of rest, and from there two at the start of each minute
function nextBounce(now) {
    const next = Math.ceil(now / cycleMs) * cycleMs
    const inMinute = next % minuteMs
    if (next <= minuteMs || next >= 2 * minuteMs && inMinute <= cycleMs) {
        return next
    }
    return next < 2 * minuteMs ? 2 * minuteMs : next + minuteMs - inMinute
}

// how far up the icon is, from 0 to 1
function rebound(ms) {
    let height = 1
    let start = 0
    for (const length of rebounds) {
        if (ms < start + length) {
            const fromTop = (ms - start) / (length / 2) - 1
            return height * (1 - fromTop * fromTop)
        }
        start += length
        height /= 2
    }
    return 0
}

// shape is a share of the icon's height and what is added, and a sunk dock's icon also comes back up
function lift(share, iconHeight, shape, sunk, sunkBy) {
    return share * (sunkBy + (shape[0] * iconHeight + shape[1]) * (1 - sunk))
}
