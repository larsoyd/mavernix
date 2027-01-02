// where the preview of an entry stands beside it, and how large

.pragma library

// aim is the entry, free what may be covered, pointer the tip's reach, scales whether it may shrink
// edge is the side its tip is on and tipY how far down that is
function place(aim, wanted, free, pointer, scales) {
    const roomRight = free.x + free.width - (aim.x + aim.width) - pointer
    const roomLeft = aim.x - free.x - pointer
    // on the right as long as all of it fits there, else where there is more room
    const onRight = wanted.width <= roomRight || roomRight >= roomLeft
    const room = Math.max(1, onRight ? roomRight : roomLeft)
    const share = Math.min(1, room / wanted.width, free.height / wanted.height)
    const width = Math.round(scales ? wanted.width * share : Math.min(wanted.width, room))
    const height = Math.round(scales ? wanted.height * share : Math.min(wanted.height, free.height))
    const middle = aim.y + aim.height / 2
    const y = Math.round(Math.max(free.y, Math.min(free.y + free.height - height, middle - height / 2)))
    return {
        x: Math.round(onRight ? aim.x + aim.width + pointer : aim.x - pointer - width),
        y: y, width: width, height: height,
        edge: onRight ? "left" : "right",
        tipY: Math.round(Math.max(0, Math.min(height, middle - y)))
    }
}
