.pragma library

// the id of the row of a tray menu that ends its program, -1 without one, these menus have it last
function row(items) {
    const ends = items.filter(item => item.enabled && !item.separator && item.children.length === 0
                                      && /\b(quit|exit)\b/i.test(item.label))
    return ends.length > 0 ? ends[ends.length - 1].id : -1
}
