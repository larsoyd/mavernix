// what a click on a tile does with Command (Super) and Option (Alt) held

.pragma library

// act is find, start, come or hide, hides is left (the program left behind), others or ""
// single is the switch that shows one program at a time, which Option turns around for one click
function onProgram(click) {
    const both = click.command && click.option
    if (click.command && !both) {
        return { act: "find", hides: "" }
    }
    // the one in front has hidden the others already
    const alone = click.single && !click.option && !(click.running && click.front)
    if (!click.running) {
        return { act: "start", hides: alone ? "others" : "" }
    }
    if (click.option && !both && !click.single) {
        return click.front ? { act: "hide", hides: "" } : { act: "come", hides: "left" }
    }
    return { act: "come", hides: both || alone ? "others" : "" }
}

// open, close or "" for the wheel turned away from the hand or back over a tile
// shown is that what this tile opens is on the screen already, other that another tile's is
function onScroll(turn) {
    if (turn.forward) {
        return turn.opens && !turn.shown ? "open" : ""
    }
    return turn.shown || turn.other ? "close" : ""
}

// stack, find or open
function onFolder(click) {
    return !click.command ? "stack" : click.option ? "open" : "find"
}
