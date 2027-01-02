.pragma library

// where a closed row gives a tile what is held over it, its outer quarters make room instead
const takesFrom = 0.25
const takesTo = 0.75

// whether the gap is right of a tile, the pointer so far across it, wasRight while it was so before
// it changes sides late and never against the hand, so that it does not flicker where the hand shakes
function gapIsRight(across, x, lastX, wasRight) {
    return x < lastX ? wasRight && across >= 0.25 : wasRight || across >= (x > lastX ? 0.75 : 0.5)
}

// the tile that would take what is held at x, and where the row would part, -1 for neither
// tiles are { left, right, takes } as shown, gap the open one or -1, still keeps the row from parting
function aim(tiles, x, lastX, gap, still) {
    const at = tiles.findIndex(tile => x <= tile.right)
    const tile = at >= 0 && x >= tiles[at].left ? tiles[at] : null
    if (tile === null) {
        return { tile: -1, gap: still ? -1 : at >= 0 ? at : tiles.length }
    }

    const open = gap >= 0
    const across = (x - tile.left) / (tile.right - tile.left)
    const inMiddle = across >= takesFrom && across <= takesTo
    if (still || (tile.takes && !open && inMiddle)) {
        return { tile: tile.takes ? at : -1, gap: -1 }
    }
    return { tile: tile.takes && open ? at : -1, gap: gapIsRight(across, x, lastX, at < gap) ? at + 1 : at }
}

// what letting go over a folder does, auto moves on the same disk and copies from another
function folderAction(held) {
    if (held.super && held.alt) {
        return "link"
    }
    return held.alt ? "copy" : held.super ? "move" : "auto"
}

// a copy or a link leaves the source's file alone, only a move needs its leave
function allowedAction(wanted, mayMove) {
    return mayMove || wanted === "copy" || wanted === "link" ? wanted : "copy"
}
