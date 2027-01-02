// A folder's contents as a fan rising from its dock tile, each file an icon
// with its name beside it, then one entry that opens the folder (and says
// how many files are not shown). Looks: the theme's [dock.folder.fan]
// (docs/themes/, "Folders in the dock"). (0, 0) is the middle of the first
// icon's bottom edge.

import QtQuick
import QtQuick.Effects
import Quickshell
import "FolderKeys.js" as FolderKeys
import "ThemeValues.js" as ThemeValues

Item {
    id: fan

    IconSource {
        id: themeIcons
    }

    required property var settings

    // { name, path, icon, genericIcon } each, from FolderContents.
    property var entries: []
    // The last entry's name when all files show, and when some do not.
    property string openLabel: ""
    property string moreLabel: "%1"
    // How far the fan has risen out of its tile, from 0 to 1.
    property real shown: 1
    property real freeHeight: 800
    property real freeWidth: 1280
    property real anchorScreenX: 640
    // the keys held, { command, option }
    property var held: ({ command: false, option: false })

    // stays is that the folder is to stay open
    signal fileChosen(string path, bool stays)
    signal fileRevealed(string path)
    signal folderChosen()
    // entry is dragged out by its icon, taken at that point of it
    signal carried(var entry, Item icon, point at)

    // --- The entry the keys chose, 0 nearest to the dock ------------------------

    property int selectedIndex: -1
    property int pointedIndex: -1
    property bool marksPointed: false
    onPointedIndexChanged: {
        if (marksPointed && pointedIndex >= 0) {
            selectedIndex = pointedIndex
        }
    }
    readonly property bool typing: ahead.typed !== ""
    TypeAhead {
        id: ahead
    }
    function reset() {
        selectedIndex = -1
        pointedIndex = -1
        ahead.clear()
    }
    function fileAt(index) {
        return index >= 0 && index < shownFiles ? entries[index] : null
    }
    // the icon's box, as the fan stands open
    function boxOf(index) {
        const middle = placeAt(index)
        return { x: x + middle.x - iconSize / 2, y: y + middle.y - iconSize / 2, width: iconSize, height: iconSize }
    }

    // with Super it is shown in the file manager, with Alt the folder stays open
    function open(index, held) {
        const file = fileAt(index)
        if (file === null) {
            folderChosen()
        } else if (held.command) {
            fileRevealed(file.path)
        } else if (file.entries !== undefined) {
            // a fan cannot open a folder inside, the folder's own place can
            folderChosen()
        } else {
            fileChosen(file.path, held.option)
        }
    }
    // whether the fan uses what was pressed, { name, text, command, option }
    function handleKey(key) {
        const opens = key.name === "return" || key.command && (key.name === "down" || key.text === "o")
        if (opens) {
            if (selectedIndex >= 0) {
                open(selectedIndex, { command: key.command && key.name === "return", option: key.option })
            }
        } else if (key.command) {
            return false
        } else if (["left", "right", "up", "down", "tab", "backtab"].includes(key.name)) {
            selectedIndex = FolderKeys.inFan(key.name, selectedIndex, shownFiles + 1)
        } else if (key.text.length === 1 && (key.text.trim() !== "" || typing)) {
            const found = ahead.add(key.text, entries.slice(0, shownFiles).map(file => file.name))
            if (found >= 0) {
                selectedIndex = found
            }
        } else {
            return false
        }
        return true
    }

    readonly property var looks: settings.theme.dock.folder?.fan ?? ({})
    readonly property color selectionColor: ThemeValues.color(looks.selection_color ?? "#3e76d0")
    readonly property var labelLooks: looks.label ?? settings.theme.dock.label
    readonly property var font: settings.theme.fonts.dock_folder ?? settings.theme.fonts.interface
    readonly property var previewFrame: settings.theme.desktop?.icons?.preview_frame ?? null
    readonly property string themeDirectory: settings.theme_directory

    readonly property real baseIconSize: looks.icon_size ?? 64
    readonly property real basePitch: looks.pitch ?? (baseIconSize + 4)
    readonly property real minFitScale: 0.72
    // Allow at least 16 entries (or higher if theme requests) fitted within freeHeight.
    readonly property int hardCap: Math.max(looks.most_entries ?? 16, 16)
    readonly property int wantedEntries: Math.min(entries.length + 1, hardCap)
    readonly property int maxFitting: freeHeight > 0
        ? Math.max(2, Math.floor((freeHeight - 16) / (basePitch * minFitScale)))
        : hardCap
    readonly property int totalShownEntries: Math.max(1, Math.min(wantedEntries, maxFitting))
    readonly property int shownFiles: Math.max(0, Math.min(entries.length, totalShownEntries - 1))
    readonly property int hiddenFiles: entries.length - shownFiles

    readonly property real fanScale: freeHeight > 0 && totalShownEntries > 0
        ? Math.max(minFitScale, Math.min(1.0, (freeHeight - 16) / (totalShownEntries * basePitch)))
        : 1.0
    readonly property real iconSize: baseIconSize * fanScale
    readonly property real pitch: basePitch * fanScale

    // In degrees; 0 gives a straight column. Bend left if too close to right screen edge.
    readonly property real rawTurnPerEntry: looks.turn_per_entry ?? 0
    readonly property real turnPerEntry: {
        if (rawTurnPerEntry === 0) {
            return 0
        }
        const totalAngle = (totalShownEntries - 1) * Math.abs(rawTurnPerEntry) * Math.PI / 180
        const radius = pitch / Math.sin(Math.abs(rawTurnPerEntry) * Math.PI / 180)
        const reachX = radius * (1 - Math.cos(totalAngle))
        if (anchorScreenX + reachX + iconSize / 2 > freeWidth - 16) {
            return -rawTurnPerEntry
        }
        return rawTurnPerEntry
    }
    readonly property real maxLabelWidth: looks.label_width ?? 240
    readonly property real labelGap: looks.label_gap ?? 5
    readonly property bool labelsOnRight: anchorScreenX - iconSize / 2 - labelGap - maxLabelWidth < 16

    // The middle and turn of the entry at a place along the fan (fractional
    // while it rises). The entries lie on an arc, like spokes of a circle.
    function placeAt(position) {
        const turn = position * turnPerEntry
        if (turnPerEntry === 0) {
            return { x: 0, y: -(position + 0.5) * pitch, turn: 0 }
        }
        const step = turnPerEntry * Math.PI / 180
        const radius = pitch / Math.sin(step)
        return {
            x: radius * (1 - Math.cos(position * step)),
            y: -pitch / 2 - radius * Math.sin(position * step),
            turn: turn
        }
    }

    Repeater {
        model: fan.shownFiles + 1

        Item {
            id: entry
            required property int index
            readonly property var file: index < fan.shownFiles ? fan.entries[index] : null
            readonly property var place: fan.placeAt(index * fan.shown)
            readonly property bool chosen: index === fan.selectedIndex

            // A point at the entry's middle; icon and name turn around it.
            x: place.x
            y: place.y
            rotation: place.turn
            antialiasing: true
            scale: 0.75 + 0.25 * fan.shown
            // Become solid promptly after leaving the dock to prevent translucent smearing.
            opacity: Math.min(1, fan.shown * 3.5)

            readonly property bool hasOwnPicture: file === null && fan.looks.open_image !== undefined
            readonly property real pictureSize:
                (hasOwnPicture ? (fan.looks.open_image_size ?? fan.baseIconSize) * fan.fanScale : fan.iconSize)

            // soft at its edges, as its name's bubble takes the colour whole
            RectangularShadow {
                visible: entry.chosen
                x: -fan.iconSize / 2
                y: -fan.iconSize / 2
                width: fan.iconSize
                height: fan.iconSize
                radius: 4
                blur: 4
                color: fan.selectionColor
            }

            FolderEntryVisual {
                id: visual
                x: -width / 2
                y: -height / 2
                width: entry.pictureSize
                height: entry.pictureSize
                file: entry.file
                icons: themeIcons
                ownPicture: entry.hasOwnPicture ? ("file://" + fan.themeDirectory + "/" + fan.looks.open_image) : ""
                previewFrame: fan.previewFrame
                showPhotoPreview: true
                drawnSize: entry.pictureSize
                opacity: press.pressed ? 0.6 : 1
            }

            Rectangle {
                id: bubble
                width: name.width + 2 * (fan.labelLooks.padding ?? 8)
                height: fan.labelLooks.height ?? 20
                radius: height / 2
                color: entry.chosen ? fan.selectionColor : ThemeValues.color(fan.labelLooks.background)
                x: fan.labelsOnRight
                    ? (fan.iconSize / 2 + fan.labelGap)
                    : (-fan.iconSize / 2 - fan.labelGap - width)
                y: -height / 2 - (fan.looks.label_lift ?? 0)
                opacity: Math.max(0, Math.min(1, (fan.shown - 0.2) / 0.55))

                Text {
                    id: name
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, fan.maxLabelWidth)
                    elide: Text.ElideMiddle
                    text: {
                        if (entry.file !== null) {
                            return entry.file.name
                        }
                        return fan.hiddenFiles > 0 ? fan.moreLabel.arg(fan.hiddenFiles) : fan.openLabel
                    }
                    color: ThemeValues.color(fan.labelLooks.text_color)
                    font.family: fan.font.family
                    font.pixelSize: fan.font.size
                    font.bold: fan.font.bold ?? false
                }
            }

            MouseArea {
                id: press
                x: Math.min(-fan.iconSize / 2, bubble.x)
                y: -fan.iconSize / 2
                width: Math.max(fan.iconSize / 2, bubble.x + bubble.width) - x
                height: fan.iconSize
                hoverEnabled: true
                onContainsMouseChanged: {
                    if (containsMouse) {
                        fan.pointedIndex = entry.index
                    } else if (fan.pointedIndex === entry.index) {
                        fan.pointedIndex = -1
                    }
                }
                onClicked: fan.open(entry.index, fan.held)
                StackCarry {
                    press: press
                    onPulled: at => {
                        if (entry.file !== null) {
                            fan.carried(entry.file, visual, press.mapToItem(visual, at.x, at.y))
                        }
                    }
                }
            }
        }
    }
}
