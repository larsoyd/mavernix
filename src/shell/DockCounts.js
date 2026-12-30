// what the badge on a program's dock icon says, and the notifications of a program not yet looked at

.pragma library

const messengers = ["WebBrowser", "InstantMessaging", "Chat", "Email"]
// browsers give the entries of installed web apps no category
const webApp = /^([a-z]+-[a-p]{32}-|FFPWA-)/

// a notification of one of these waits to be read, one of a music player does not
function getsMessages(id, categories, hints) {
    return webApp.test(id) || (categories ?? []).some(category => messengers.includes(category))
        || /^(im|email)\b/.test(hints?.category ?? "")
}

// the count web pages write in their title: "(3) Inbox" or "Inbox (3) - me@example.org"
// four digits are more likely a year
function inTitle(title) {
    const text = title ?? ""
    const found = /^\((\d{1,3})(\+?)\) /.exec(text) ?? /^[^()]{1,60} \((\d{1,3})(\+?)\) - \S+@\S/.exec(text)
    return found === null || Number(found[1]) === 0 ? "" : Number(found[1]) + found[2]
}

// told is what the program itself sends, one that tells is believed when it sends nothing
function label(told, tells, titles, waiting) {
    if (told !== "" || tells) {
        return told
    }
    let largest = ""
    for (const title of titles) {
        const count = inTitle(title)
        if (count !== "" && (largest === "" || parseInt(count) > parseInt(largest))) {
            largest = count
        }
    }
    return largest !== "" ? largest : waiting > 0 ? String(waiting) : ""
}

// label() of every program that has one, all by the program's entry id
function labels(told, titles, waiting) {
    const found = {}
    for (const id of new Set(Object.keys(told).concat(Object.keys(titles), Object.keys(waiting)))) {
        const text = label(told[id]?.label ?? "", told[id]?.tells ?? false, titles[id] ?? [], waiting[id]?.length ?? 0)
        if (text !== "") {
            found[id] = text
        }
    }
    return found
}

// what a folder says of its programs, words like "new" do not add up
function sum(labels) {
    const counts = labels.filter(label => /^\d+\+?$/.test(label))
    const total = counts.reduce((sum, count) => sum + parseInt(count), 0)
    return total === 0 ? "" : total + (counts.some(count => count.endsWith("+")) ? "+" : "")
}

// the notifications waiting, as lists of their ids by the program's entry id
// each of these gives a new object, or the same one where nothing changes

function arrived(waiting, program, id) {
    const before = waiting[program] ?? []
    return before.includes(id) ? waiting : Object.assign({}, waiting, { [program]: before.concat([id]) })
}

function closed(waiting, id) {
    for (const program of Object.keys(waiting)) {
        if (waiting[program].includes(id)) {
            const left = waiting[program].filter(other => other !== id)
            return left.length === 0 ? seen(waiting, program) : Object.assign({}, waiting, { [program]: left })
        }
    }
    return waiting
}

function seen(waiting, program) {
    if (waiting[program] === undefined) {
        return waiting
    }
    const left = Object.assign({}, waiting)
    delete left[program]
    return left
}
