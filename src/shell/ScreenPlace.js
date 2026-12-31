// which screen a point of the layout lies on
// screens are { name, x, y, width, height }

.pragma library

function holds(screen, x, y) {
    return x >= screen.x && x < screen.x + screen.width && y >= screen.y && y < screen.y + screen.height
}

function under(screens, x, y) {
    return screens.find(screen => holds(screen, x, y)) ?? null
}
