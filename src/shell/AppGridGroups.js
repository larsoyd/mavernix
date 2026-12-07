// the app grid's categories as Launchpad folders, made the way Launchpad
// made a folder of each subfolder of Applications

.pragma library

// the folders when the config names none, by freedesktop main category
const standardFolders = [
    { title: "Development", categories: ["Development"] },
    { title: "Education", categories: ["Education", "Science"] },
    { title: "Games", categories: ["Game"] },
    { title: "Graphics", categories: ["Graphics"] },
    { title: "Internet", categories: ["Network"] },
    { title: "Office", categories: ["Office"] },
    { title: "Sound & Video", categories: ["AudioVideo", "Audio", "Video"] },
    { title: "System", categories: ["System", "Settings"] },
    { title: "Utilities", categories: ["Utility"] }
]

function folderOf(entry, folders) {
    for (const category of entry.categories ?? []) {
        const found = folders.findIndex(folder => (folder.categories ?? []).includes(category))
        if (found >= 0) {
            return found
        }
    }
    return -1
}

// the loose apps in their given order, then a folder per title in title order,
// each at most perFolder long and going on in folders named by moreTitle
function arranged(entries, folders, perFolder, moreTitle) {
    const homes = entries.map(entry => folderOf(entry, folders))
    const counts = folders.map((folder, index) => homes.filter(home => home === index).length)
    const loose = entries.filter((entry, index) => homes[index] < 0 || counts[homes[index]] < 2)

    const order = folders.map((folder, index) => index).filter(index => counts[index] >= 2)
    order.sort((first, second) => folders[first].title.localeCompare(folders[second].title))

    const size = Math.max(1, perFolder)
    const made = []
    for (const index of order) {
        const inside = entries.filter((entry, at) => homes[at] === index)
        for (let start = 0; start < inside.length; start += size) {
            const title = folders[index].title
            made.push({
                folder: true,
                key: title + "/" + start,
                title: start === 0 ? title : moreTitle.replace("%1", title),
                entries: inside.slice(start, start + size)
            })
        }
    }
    return loose.concat(made)
}
