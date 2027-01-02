// the desktop a program is given, kept in [desktops] assigned under every name its windows go by

.pragma library

function names(entry, windows) {
    const all = [entry?.id, entry?.startupClass].concat(windows.map(window => window.appId))
    return Array.from(new Set(all.filter(name => (name ?? "") !== "")))
}

// a number from 1, "all", or undefined
function given(assigned, names) {
    return (assigned ?? ({}))[names.find(name => (assigned ?? ({}))[name] !== undefined)]
}

function assign(assigned, names, desktop) {
    const changed = Object.assign({}, assigned)
    for (const name of names) {
        delete changed[name]
        if ((desktop ?? null) !== null) {
            changed[name] = desktop
        }
    }
    return changed
}
