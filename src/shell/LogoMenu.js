// the logo menu's items from panel.logo_menu, where an entry with entries is a submenu
// ticked names a shell state that ticks it, state with label_on swaps the label while that state holds

.pragma library

// a submenu's entry n is 1000 + 100 * its parent's index + n
const nested = 1000

// an entry whose action is locked is greyed
function items(entries, holds, locked) {
    return entries.map((entry, index) => item(entry, index, holds, locked,
        (entry.entries ?? []).map((child, number) => item(child, nested + 100 * index + number, holds, locked, []))))
}

function item(entry, id, holds, locked, children) {
    const ticked = entry.ticked !== undefined
    const on = entry.state !== undefined && holds(entry.state)
    return { id: id, label: (on ? entry.label_on ?? entry.label : entry.label) ?? "",
             enabled: !(locked?.(entry.action ?? "") ?? false),
             separator: entry.separator ?? false, checkable: ticked, checked: ticked && holds(entry.ticked),
             shortcut: entry.shortcut ?? [], children: children }
}

function entryFor(entries, id) {
    if (id < nested) {
        return entries[id]
    }
    const parent = entries[Math.floor((id - nested) / 100)]
    return parent?.entries?.[(id - nested) % 100]
}
