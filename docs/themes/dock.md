# Dock

The dock is a row of application icons standing on a shelf at the bottom of the screen, or down its left or right edge. Which applications are in it, where it goes and whether icons grow under the pointer is behaviour, so that's set in the config.

Some sizes follow the tile size. You write those as a pair `[factor, offset]`, which means *factor × tile size + offset*.

```toml
[dock]
icon_size = 64            # width and height of an icon (the config may override)
compact_icon_size = 52    # optional: the size on low screens...
compact_up_to_height = 800  # ...up to this screen height

tile_margin = 1           # a tile is the icon plus this on each side; tiles touch
base = [0.2, 3]           # from the screen's edge up to the line the tiles stand on
headroom = 6              # kept free above the tiles
end_padding = [0.475, 0]  # how far the shelf reaches beyond the row, each side
row_shift = 0             # moves the row sideways from the centred position
end_trim = 0              # shortens the shelf's right end

# Tiles shrink when the row is too long for the screen, that is when
# tile × (tiles + fit_spare_tiles) is more than screen width + fit_overhang.
fit_spare_tiles = 2
fit_overhang = 12

# Magnification (if the config turns it on).
largest_icon_size = 128         # the icon under the pointer; also the largest size the dock can be dragged to
smallest_icon_size = 16         # optional: the smallest size it can be dragged to (dragging a separator up or down resizes the dock)
magnification_reach = 3         # how many tiles to each side are affected
magnification_ramp_ms = [1, 42] # switching on and off takes a + b × ln(1 + change / 2)

pressed_darken = 0.4      # a pressed icon's colours are multiplied by this
tile_slide_ms = 270       # tiles and the shelf's ends slide for this long when the row changes
tile_appear_ms = 350      # a new tile grows in and fades in for this long...
tile_appear_scale = 0.1   # ...starting from this share of its size
tile_leave_ms = 500       # a program not kept in the dock shrinks out of it for this long, and a kept one's light fades out
spring_ms = 700           # optional: files held over a folder for this long make it blink...
spring_blink_ms = 90      # ...this far apart, and then open

[dock.shelf]
shape = "box"             # or "slab", see below
height_above_base = [1.0, -4]  # the shelf's height is the base plus this
```

**A box shelf** is one fill:

```toml
[dock.shelf]
shape = "box"
height_above_base = [1.0, -4]
flat_bottom = false       # optional: true keeps bottom corners square and flush with the screen's edge
background = { color = "#2b3138e6", radius = 10 }
```

**On the shelf.** These tables are all optional, except `indicator`, `separator` and `launch_bounce`.

```toml
[dock.indicator]          # the light under a running application
fill = { color = "#ffffff", radius = 1 }   # any fill; a picture is not stretched if width and height are its size
width = 16
height = 3
center_height = 4         # its middle, above the screen's edge
# Optional smaller light for small tiles:
small_fill = { image = "images/dock-indicator-small.png" }
small_width = 28
small_below_tile_size = 28

[dock.separator]          # stands between two groups of icons
width = 0.5               # its place in the row, in tiles
bottom = 8                # its box: from this far above the screen's edge...
top_gap = 5               # ...to this far below the shelf's top
image = "images/dock-separator.png"   # a picture fitted into the box, or:
color = "#ffffff40"       # an upright line
line_width = 1

[dock.reflection]         # each icon mirrored in the shelf
opacity = 0.315
overlap = 5               # the reflection starts this far above the icon's lower edge
clip_bottom = 3           # nothing is mirrored into the lowest rows
blur = 0.047              # radius, as a share of the icon's size
contrast = 1.45           # 1 = unchanged
brightness = 0.2          # added; 0 = unchanged

[dock.floor_shadow]       # the icon's shape, flattened, on the shelf
color = "#00000040"
height = 0.5              # as a share of the icon's height
blur = 0.047

[dock.icon_shadow]        # the icon's shape behind the icon
color = "#00000047"
blur = 7                  # radius in pixels
raise = 1                 # moved up by this

[dock.trash]              # optional: pictures for the trash tile (the config decides whether there is one)
empty_image = "images/trash-empty.svg"
full_image = "images/trash-full.svg"
# Without pictures, the icons named here are taken from the system's icon
# theme (defaults: "user-trash" and "user-trash-full").
empty_icon = "user-trash"
full_icon = "user-trash-full"

[dock.label]              # optional: the name above the tile under the pointer; font: [fonts].dock_label
background = "#1e1e1e99"  # a bubble with fully round ends
text_color = "#ffffff"
height = 20
corner_radius = 5         # optional; height / 2 (round ends) if left out
padding = 11              # space beside the text
pointer_width = 12        # a triangle under the bubble's middle; 0 for none
pointer_height = 6
gap = 28                  # from the tile's top up to the pointer's tip
fade_out_ms = 167         # it appears instantly and fades away
most_width = 320          # optional: a longer name is cut short at its end

[dock.launch_bounce]      # while an application starts its icon bounces up and falls back
half_period_ms = 350      # time up, and time down
height = [0.2, 4.4]       # of the tile's size
longest_ms = 120000       # give up after this

[dock.attention_bounce]   # optional: while one of its windows asks for attention
height = [1.0, 1.0]       # as high as the icon; each of the two rebounds is half as high as the one before

[dock.progress]           # optional: the bar of a program that says how far it has come
bottom = { track = ["#ffffff00", "#ffffffcc"], fill = ["#58b8ff", "#0064ff"], outline = "#0000004d", edge_light = "#ffffff59" }
side = { track = ["#ffffff80", "#ebebebcc"], fill = ["#3884db", "#234c8b"] }

[dock.badge]              # optional: the number at an icon's top right, such as unread messages
height = 36               # sizes are for an icon 128 wide and shrink with it
min_width = 38            # a single digit's badge
padding = 9               # beside the digits
right = 5                 # from the icon's right side
top = 3                   # from its top
ring = { color = "#ffffff", width = 2 }
fill = { gradient = ["#e02020", "#b01010"] }   # or { color = "#c02020" }
outline = "#b0101080"     # a line where the fill meets the ring
shine = { radius = 60, from = 0.7, gradient = ["#ffffff80", "#ffffff20"] }   # a circle ending at the badge's middle; {} for none
shadows = [ { color = "#00000080", blur = 3, drop = 3 } ]                    # [] for none
font = "Helvetica Neue"
font_size = 24
bold = false
text_color = "#ffffff"
text_widening = 0.5       # makes thin white digits hold their weight; 0 for none
text_shadow = { color = "#b0101080", blur = 1 }
```

A badge is drawn even where a theme has no `[dock.badge]`, and a key left out keeps the usual look. The same badge stands on the icon while it is dragged and on the program in the application grid, where a folder shows the sum of its programs' numbers.

The number comes from the program itself, through the Unity launcher's signal `com.canonical.Unity.LauncherEntry.Update` on the session bus. Browsers, mail and chat programs that never send one get the count in a window's title, such as `(3) Inbox`, or else the number of their notifications since you last turned to them.

## The menus on the dock's tiles

A secondary press on a tile or a separator opens a menu above it. It looks like any other menu unless the theme says otherwise. Put whatever should differ from `[menu]` into `[dock.menu]`, key for key. It also has three keys of its own. A menu too tall for the room above the dock, such as a big folder's list, opens at its end and scrolls.

```toml
[dock.menu]                    # any key of [menu], and:
background = "#202020f0"
text_color = "#ffffff"
pointer = { width = 24, height = 12 }   # optional: a triangle from the menu's bottom edge pointing at the tile, drawn in the menu's background and rim
tile_gap = 4                   # between the menu (or its pointer's tip) and the tile's icon
top_margin = 5                 # optional: how far below the panel a menu that scrolls ends
side_tile_gap = 3              # optional: on a side dock, from the glass to the pointer's tip
side_below_tip = 33            # optional: on a side dock, how far the menu reaches below its pointer's tip
```

## Minimised windows

A minimised window gets its own tile in the dock's last group. The theme picks what that tile shows:

```toml
[dock.minimized]
shows = "picture"   # "picture": a small picture of the window; "icon" (the default): its application's icon
badge_share = 0.4   # with a picture: the application's icon in the tile's lower far corner, this share of the tile; 0 for none
```

The picture fills the tile along the window's longer side and is centred along the other. It's taken once the minimise effect (`[animation.minimize]`) is over, and the tile stays empty until then.

## Removing a tile

When you drag a tile out of the dock and let go, it's removed. A theme can add pictures that play where it was dropped. Without the table, the tile just disappears.

```toml
[dock.remove_effect]
image = "images/remove.png"   # the pictures, one below the other (or side by side) in one file
frames = 5                    # how many pictures there are
size = 64                     # the size each one is drawn at
frame_ms = 50                 # how long each one shows
```

## Folders in the dock

A place in the dock can be a folder (the config decides that). Pressing it shows what's inside in one of three ways:

- as a list, which is a menu like the ones above
- as a grid of icons in a box that points at the tile
- as a fan: the files stacked one above the other, rising from the tile, each with its name beside it

The names use `[fonts].dock_folder`.

How big a grid gets: the free part of the screen (its width, and its height between the panel and the dock) times `stage_share` is the grid's stage. As many cells fit at once as the stage holds when each counts `fit_spacing` more room than its `cell_width` and `cell_height`. Those cells make a near square: as many columns as the square root of their number, plus one more when the last row would hold no more cells than one fewer than there are rows. So 3 entries make 3 × 1, 7 make 4 × 2 and 10 make 5 × 2. If the stage is too small for that square at full size, the cells shrink to fit, and the rest of a bigger folder scrolls.

`[animation.dock_folder]` sets how the grid comes and goes. Its `kind` is "from_tile" (the whole box grows from nothing about its middle while that middle travels out of the tile's middle, at full strength, and goes back the same way fading to `close_opacity`), "grow" (the grid grows out of its tile as it fades in), "fade" or "none". It takes `duration_ms` and, optionally, `close_duration_ms`, and `bezier`, the four control points of a cubic timing curve, otherwise the motion is even. For the fan it's `[animation.dock_folder_fan]`, with `kind` "rise" (the entries climb out of the tile along the fan's line) or "none".

```toml
[dock.folder]
open_image = "images/folder-open-tile.png"   # optional: the tile's picture while its folder is open

[dock.folder.fan]
icon_size = 40
pitch = 46                # from one entry to the next
turn_per_entry = 0        # degrees each entry turns past the one below it, which bends the fan's line into an arc; 0 is a straight column
most_entries = 16         # the most entries the fan shows, counting the last one, which opens the folder and says how many files aren't shown (also bounded by screen height)
label_gap = 6             # between a name's bubble and its icon
label_lift = 0            # optional: how far the bubble's middle stands above the icon's
label_width = 220         # longer names get cut in the middle
label = { background = "#202020f0", text_color = "#ffffff", height = 22, padding = 8 }   # optional: how the bubbles look, if different from [dock.label]
selection_color = "#3e76d0"   # optional: behind the icon and the name that the keys chose
open_image = "images/open-folder.png"   # optional, as in the grid below
open_image_size = 56                   # optional, likewise

[dock.folder.grid]
side_padding = 8          # between the box's sides and the first and last column
cell_width = 96           # from one entry to the next
cell_height = 92
first_row_top = 30        # from the box's top edge to the first row's icons
bottom_padding = 6        # below the last row
icon_size = 48
label_baseline = 66       # how far below an icon's top its name's baseline sits
label_width = 88          # longer names get cut in the middle
label_color = "#202020"
label_shadow_color = "#000000a0"   # optional
title_baseline = 19       # the folder's name, centred at the top
title_color = "#20202070"
screen_margin = 8         # the box keeps this far from the screen's sides
stage_share = 0.8         # optional: the share of the free width and height the grid is sized for (else all of it)
fit_spacing = 0           # optional: room added to each cell when counting how many fit on that stage
selection = { color = "#3a6ea533", radius = 6 }   # optional: the fill behind the entry the arrow keys chose, the whole cell
scroll_fade = 8           # optional: a grid that scrolls fades out over this much at its top and bottom
scroll_snap_ms = 150      # optional: how long a grid takes to come to rest on a whole row after scrolling, or to bring the chosen entry's row into view (else at once)
scroll_snap_curve = "ease-out"   # optional: its curve, "linear", "ease-in", "ease-out" or "ease-in-out"
scroll_bar_image = "images/folder-scroll-thumb.png"   # optional: the bar as a picture that stretches along its middle,
scroll_bar_slice = 3      # keeping this much at its top and bottom
scroll_bar_inset = 6      # optional: the bar runs along the box, this far from its top and bottom (else along the cells)
label_expanded = { fill = { color = "#ffffff", radius = 8 }, text_color = "#202020", height = 18, padding = 8 }   # optional: a name cut short shows whole on this while the pointer is on it
back_button = { image = "images/folder-back.png", pressed_image = "images/folder-back-pressed.png", left = 8, top = 4 }   # optional: in a folder opened inside the grid, goes back (else a plain arrow there)
scroll_bar_width = 4      # optional: a folder with more than fits scrolls; with a width, a bar shows where while it moves
scroll_bar_color = "#20202060"   # optional: else the names' colour at half strength
scroll_bar_fade_ms = 300  # optional: how long the bar takes to go once the grid rests
open_image = "images/open-folder.png"   # optional: the picture of the last entry, which opens the folder itself (else the icon theme's "folder-open")
open_image_size = 56                   # optional: its size, if not that of an icon
```

By default the grid's box is drawn like the dock's menus. To use pictures for it instead, add:

```toml
[dock.folder.grid.box]
pieces = "images/folder-box"   # the files are folder-box-tl.png, -tm, -tr, -l, -c, -r, -bl, -bm, -br (corners, edges that stretch, middle) and -bt, a stretch of the bottom edge with the pointer on it
piece_size = 40                # width and height of a corner
margins = [27, 22, 27, 31]     # how far the pictures reach beyond the box (rim, shadow): left, top, right, bottom
pointer_width = 45             # width of the -bt picture
pointer_height = 13            # how far its pointer reaches below the box
```

## The slab shelf

**A slab shelf** is a flat board you see from above and in front. It has a top surface the icons stand on, a front face below it, and a bright line where the two meet. Its ends lean outwards towards you, so the front edge is wider than the back edge. The row of icons is as wide as the back edge.

```toml
[dock.shelf]
shape = "slab"
height_above_base = [0.5, 3]

slant = 0.6               # how far each end moves outwards per pixel downwards
face_height = 3           # height of the front face
line_height = 1           # height of the bright line on the surface's front edge
back_corner_radius = 3    # rounding where an end meets the back edge

# The front corners are rounded too, and they grow with the shelf. Give their
# size at two shelf heights. In between and beyond, it changes evenly.
front_corner_heights = [32, 128]
front_corner_sizes = [4, 12]

clear_above = 1           # rows left empty above the back edge
clear_beside = 1          # columns left empty beside the front corners

# Colours, each list running from the front of the shelf to the back, over
# the shelf's full height. The face only shows the first few rows of its list.
surface = ["#ffffffba", "#d7d7d7a6", "#aaaaaa8f"]
face = ["#9c9c9ccc", "#d2d2d2db"]
line = "#ffffffa6"

# Optional thin dark rim just outside the slab.
outline = "#0000001f"
outline_width = 1
```

Translucent colours let the desktop show through the shelf.

## A dock on the left or right

Laid out down the screen's edge, a dock reads `[dock]` as it does at the bottom, with "above the screen's edge" meaning "away from it". `[dock.side]` replaces any of `[dock]`'s keys and tables for it, table for table: a side dock with its own `shelf`, `indicator`, `separator` or `label` table takes that one whole. Reflections and floor shadows are left out on a side, and folders open as grids beside it rather than as fans. Icons cast a shadow on the side glass only when `[dock.side]` has its own `icon_shadow` table, as the bottom's is too wide for icons this close.

```toml
[dock.side]
base = [0.0, 8]
headroom = 8
end_padding = [0.4, 0]
end_padding_most = 8      # optional, any dock: the most end_padding gives
row_shift = 0
end_trim = 0

[dock.side.shelf]
shape = "side_glass"      # any shape, or the flat side glass:
height_above_base = [1.0, 8]
corner_radius = [0.0520833, 1.28125]   # the corners away from the edge, of the glass's depth
fill = "#dbdbdbb3"
outline = "#00000026"     # a rim, open along the screen's edge
inner_line = "#ffffff20"  # a line just inside the rim
highlight = "#ffffff66"   # along the top, down its corner
highlight_width = 1.25

[dock.side.indicator]     # as the screen shows it, standing beside the icon
fill = { image = "images/dock-indicator-side.png" }
width = 6
height = 16
small_fill = { image = "images/dock-indicator-side-small.png" }
small_height = 12         # optional, any light: the small light's height
small_below_tile_size = 28
center_height = 3
along_offset = 1.5        # optional, any light: moved along the dock from the tile's middle

[dock.side.separator]
image = "images/dock-separator-side.png"
unscaled = true           # optional, any separator: the picture keeps its size, cut to its box
width = 0.5
bottom = 4
top_gap = 4

[dock.side.label]         # beside the glass; no pointer
background = "#1e1e1e99"
text_color = "#ffffff"
height = 20
padding = 11
pointer_width = 0
pointer_height = 0
gap = 7
fade_out_ms = 167

[dock.side.icon_shadow]   # optional: the icon's shape on the glass, its opacity [dock] side_icon_shadow
color = "#000000"
blur = 3                  # radius in pixels, small so neighbours' shadows never meet
drop = 1                  # moved down the screen by this

[dock.folder]
open_image_left = "images/dock-folder-tile-open-left.png"    # optional: the open folder's tile on a left dock
open_image_right = "images/dock-folder-tile-open-right.png"  # and on a right one
```

A folder's grid box beside a side dock takes its pointer from `PIECES-lt.png` on a left dock and `PIECES-rt.png` on a right one, each `pointer_width` high.

*Not supported yet:* labels under the icons.
