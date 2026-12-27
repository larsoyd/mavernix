# Other applications

## Icons

```toml
[icons]
theme = "Adwaita"         # the name of an icon theme
```

Applications and the desktop's own parts (the dock) take their icons by name from this icon theme. It can be one that's installed on the system, or one your desktop theme brings along. A theme's `share/` folder is added to the folders where programs look these things up, so `share/icons/NAME/` gets found. If your theme leaves this table out, you get the system's icons. Users can pick other icon themes in Settings, App Style, for programs and for the desktop's own parts, which then take this one's place (see [configuration](../configuration.md#the-icon-theme)).

The choice is locked for KDE programs while the desktop runs, so a theme chosen in Plasma's settings doesn't show here. It stays Plasma's own.

## Mouse pointers

```toml
[cursors]
theme = "Adwaita"         # the name of a cursor theme
size = 24                 # its size at a screen scale of 1, in pixels
```

This sets the mouse pointer everywhere:

- over the desktop and its parts (the compositor's pointer)
- in GTK programs (dconf's `cursor-theme`)
- in programs that draw their own (`XCURSOR_THEME`, `XCURSOR_SIZE`)

Just like the icon theme, it can be installed on the system or come with your desktop theme as `share/icons/NAME/cursors/`. The session puts the theme's `share/icons` first in `XCURSOR_PATH`. A cursor theme and an icon theme can share one folder and one name. If your theme leaves this table out, you get the system's pointers.

## Controls inside applications

This is how buttons, checkboxes and the like look in ordinary applications. No program of the desktop draws these itself. Instead, `src/session/make_app_theme.py` turns this table into themes for the applications' toolkits (Kvantum for Qt, CSS for GTK). If your theme leaves the table out, applications are left alone. Anything the table doesn't describe keeps a stock look.

```toml
[controls]
kvantum_base = "KvFlatLight"   # the stock Kvantum theme that covers everything not described here
dark = false                   # optional: true for a dark theme, so GTK starts from its dark variant
                               #   and programs that ask "is the desktop dark?" are told yes
window_color = "#efefef"       # the body of windows and dialogs
text_color = "#202020"
base_color = "#ffffff"         # optional: the background of lists and text areas
highlight_color = "#3a6ea5"    # optional: what marks a selected item...
highlight_text_color = "#ffffff"   # ...and the text on it
text_selection = { color = "#b5d5ff", text_color = "#000000", color_inactive = "#d4d4d4" }
                               # optional: selected text in fields, apart from selected items;
                               #   color_inactive is for a window in the background
focus_ring = ["#79abdc", "#a0c1e2", "#c6d7e7"]
                               # optional: one-pixel rings round the field being typed in, from its edge
                               #   outwards; none in a window in the background
dims_inactive_text = false     # optional: false keeps labels their colour in a window in the background
label_smoothing = "plain"      # optional: "subpixel" builds the labels of buttons, tabs, menus and the like, plain
                               #   one-line labels and group titles as title_smoothing builds a window's title:
                               #   stems grown a little, spread over the screen's subpixels and mixed in
                               #   gamma 2 with what lies under them (Qt, where lists and text fields stay as they
                               #   are, the labels of GTK 3 tool bar and header bar buttons, and those of
                               #   GTK 4 header bar buttons)
disabled_text_color = "#808080"    # optional: the label of a control that is switched off, in place of a
                                   #   faded text_color

[controls.tool_bar]            # optional: the bar of buttons under a window's title, drawn from colours
fill = ["#e8e8e8", "#d8d8d8"]  # one colour, or two running from top to bottom
top_line = "#f4f4f4"           # optional: one-pixel lines along its top...
bottom_line = "#a0a0a0"        # ...and bottom
fill_inactive = ["#f4f4f4", "#ececec"]   # optional: the same in a window in the background...
bottom_line_inactive = "#c8c8c8"         # ...and its bottom line; each as above if left out

[controls.selected_item]       # optional: the selected item of a list, drawn from colours
fill = ["#4a80b8", "#3a6ea5"]  # one colour, or two running from top to bottom
top_line = "#5a8cc0"           # optional: one-pixel lines along its top...
bottom_line = "#2f5c8c"        # ...and bottom
text_color = "#ffffff"
hover_fill = ["#00000014"]     # optional: the item under the pointer; no mark without it
unfocused = "#d4d4d4"          # optional: the selection of a list the keyboard is not in, or in a window behind
unfocused_text_color = "#000000"   # optional: the text on it
# Optional: lists that stay marked as selected while their window is in
# front, even when the keyboard is elsewhere, as a side bar does. They are
# named by their Qt class, and a Qt that does not know the setting ignores it.
source_lists = ["KFilePlacesView", "KateFileTree"]

[controls.button]              # optional: push buttons, as pictures
# Toolkits treat a picture's edge as the control's edge. They add the strips
# to the label's height and centre the label between them. So cut off any
# empty room around the visible button, or the button comes out too tall
# with its label off-centre. Then pick the strips so the label's middle
# lands where the original puts it.
slice = [5, 20, 5, 20]         # top, right, bottom, left strips that keep their size
normal = "images/controls/button.png"
pressed = "images/controls/button-pressed.png"
disabled = "images/controls/button-disabled.png"
default = "images/controls/button-default.png"            # the window's default button
default_pressed = "images/controls/button-default-pressed.png"
default_inactive = "images/controls/button-default-inactive.png"   # optional: in a window in the background
default_pulsed = "images/controls/button-default-pulsed.png"       # optional: the default button fades to this and back...
pulse_ms = 1000                # ...once in this many milliseconds
gtk_slice = [5, 20, 5, 20]     # optional: other strips for GTK, whose labels sit differently

[controls.text_field]          # optional: fields you type in, as pictures
slice = [3, 2, 1, 2]
normal = "images/controls/text-field.png"
disabled = "images/controls/text-field-disabled.png"       # optional

[controls.tabs]                # optional: tabs and the pane they switch, as pictures (GTK only for top tabs with a separator)
slice = [5, 6, 6, 6]
normal = "images/controls/tab.png"
pressed = "images/controls/tab-pressed.png"                # optional, like the next three
selected = "images/controls/tab-selected.png"
selected_pressed = "images/controls/tab-selected-pressed.png"
disabled = "images/controls/tab-disabled.png"
selected_text_color = "#ffffff"                            # optional
selected_text_shadow = "#0000004d"                         # optional: a copy of the selected tab's name one pixel lower
selected_text_grown = true     # optional: false leaves the selected tab's name its own stems under
                               #   label_smoothing, as light letters on a dark tab look heavy when grown
joined = false                 # optional: tabs make one control, a thin line between them
separator = "images/controls/tab-separator.png"            # optional: a picture of a tab with the line in its middle column
selected_separator = "images/controls/tab-selected-separator.png"  # optional: the same beside the selected tab
label_padding = 9              # optional: room between a tab's name and its ends
centered = false               # optional: the row is centred over the pane
on_pane_edge = false           # optional: the pane's top edge runs through the middle of the row
pane = "images/controls/tab-pane.png"                      # optional
pane_slice = [4, 4, 4, 4]

[controls.popup_button]        # optional: a button that opens a list of choices
slice = [5, 16, 7, 6]
normal = "images/controls/popup.png"
pressed = "images/controls/popup-pressed.png"              # optional
disabled = "images/controls/popup-disabled.png"            # optional
includes_arrows = true         # optional: the picture's right strip shows the mark, so the toolkit's own arrow is left out
text_inset = 12                # optional: where the text starts, from the picture's left edge

[controls.progress_bar]        # optional
track = "images/controls/progress-track.png"               # the empty bar; its height is the bar's
track_slice = [1, 1, 2, 1]
fill = "images/controls/progress-fill.png"                 # shown inside the track's edge strips, over the filled length
shows_percentage = true                                    # optional: whether the bar may show its number
fill_inactive = "images/controls/progress-fill-inactive.png" # optional: the fill in a window in the background
busy = "images/controls/progress-busy.png"                 # optional: a bar that only says "working", repeated along it...
busy_inactive = "images/controls/progress-busy-inactive.png" # ...and the same in a window in the background
fill_speed = 30                                            # optional: pixels a second the fill's pattern moves along
busy_speed = 30                                            # optional: the same for the busy pattern (fill_speed without it)

[controls.tool_button]         # optional: the buttons of a window's tool bar, as pictures (Qt only so far)
# Same as [controls.button]: a picture's edge is the control's edge, so cut
# off empty room and pick strips that add up to the height the button should have.
slice = [4, 6, 4, 6]
normal = "images/controls/tool-button.png"
pressed = "images/controls/tool-button-pressed.png"        # optional, like the next one
disabled = "images/controls/tool-button-disabled.png"
# Without the pictures, tool bar buttons are drawn plain: no frame, just the icon or text.

[controls.tooltip]             # optional: the box a pointer's help text shows in (Qt only so far)
color = "#ffffc7f2"            # the fill of the square box
text_color = "#000000"
padding = 2                    # optional: room around the text (default 2)
edge = "#00000040"             # optional: a one pixel line round the box, outside the padding

[controls.slider]              # optional
track = "images/controls/slider-track.png"                 # the groove; its height is the groove's
track_slice = [2, 3, 2, 3]
thumb = "images/controls/slider-thumb.png"                 # the knob, at its own size, centred on the groove
thumb_pressed = "images/controls/slider-thumb-pressed.png" # optional
thumb_disabled = "images/controls/slider-thumb-disabled.png"   # optional
thumb_below = "images/controls/slider-thumb-below.png"     # optional: the pointed knob of a slider with tick marks...
thumb_below_pressed = "images/controls/slider-thumb-below-pressed.png"   # ...pressed...
thumb_below_disabled = "images/controls/slider-thumb-below-disabled.png" # ...and disabled
ticks = "images/controls/slider-ticks.png"                 # optional: one tick mark

[controls.checkbox]            # optional
size = [18, 18]
off = { normal = "…", pressed = "…", disabled = "…" }
on = { normal = "…", pressed = "…", disabled = "…" }
mixed = { normal = "…" }
# Each set may add inactive = "…", its look in a window in the background.

[controls.radio]               # optional: the same, with off and on
size = [18, 18]
off = { normal = "…", pressed = "…", disabled = "…" }
on = { normal = "…", pressed = "…", disabled = "…" }

[controls.search_field]        # optional: the round field of a search, as pictures
slice = [3, 11, 3, 11]
normal = "images/controls/search-field.png"
disabled = "images/controls/search-field-disabled.png"     # optional

[controls.scroll_bar]          # optional: bars that stay, a track with a knob in it
track = "images/controls/scroll-track.png"                 # upright
thumb = "images/controls/scroll-thumb.png"
track_horizontal = "images/controls/scroll-track-horizontal.png"   # level
thumb_horizontal = "images/controls/scroll-thumb-horizontal.png"
corner = "images/controls/scroll-corner.png"               # optional: where two bars meet
thumb_inset = [3, 2]           # clear pixels between the knob and the track's inner and outer side

[controls.list_header]         # optional: the titles over the columns of a list
slice = [1, 1, 1, 1]
normal = "images/controls/list-header.png"
pressed = "images/controls/list-header-pressed.png"        # optional
separator = "images/controls/list-header-separator.png"    # the line between two titles
up = "images/controls/list-header-up.png"                  # optional: the sort arrows
down = "images/controls/list-header-down.png"
label_size = 11                # optional: the titles' text size in pixels

[controls.disclosure]          # optional: the triangle that opens a row of a tree
closed = "images/controls/disclosure-closed.png"
closed_pressed = "images/controls/disclosure-closed-pressed.png"   # optional
open = "images/controls/disclosure-open.png"
open_pressed = "images/controls/disclosure-open-pressed.png"       # optional

[controls.stepper]             # optional: the up and down arrows beside a number field, one picture
normal = "images/controls/stepper.png"                     # its upper half goes up, its lower half down
up_pressed = "images/controls/stepper-up-pressed.png"      # optional, like the next two
down_pressed = "images/controls/stepper-down-pressed.png"
disabled = "images/controls/stepper-disabled.png"

[controls.segments]            # optional: buttons joined into one control
slice = [4, 6, 4, 6]
normal = "images/controls/segment.png"
pressed = "images/controls/segment-pressed.png"            # optional
selected = "images/controls/segment-selected.png"
selected_inactive = "images/controls/segment-selected-inactive.png"   # optional
separator = "images/controls/segment-separator.png"        # a picture of a segment with the line in its middle column

[controls.combo_box]           # optional: the button beside the field of a box you can type a choice into
slice = [3, 6, 4, 3]
button = "images/controls/combo-button.png"
button_pressed = "images/controls/combo-button-pressed.png"   # optional

[controls.group_box]           # optional: the box round a group of controls, its title above it
slice = [6, 6, 6, 6]
picture = "images/controls/group-box.png"

[controls.spinner]             # optional: the turning wheel of a program at work, drawn from colours
size = 32
spokes = 12
radii = [8, 16]                # where each spoke starts and ends
spoke_width = 2.6
head = "#191919"               # the leading spoke...
tail = "#c8c8c8"               # ...fading to this one
turn_ms = 500                  # one turn, a spoke a step

[controls.level_bar]           # optional: a bar showing how full something is (GTK only), one colour per row
fill = ["#67a231", "#9cd16e"]
track = ["#b0b0b0", "#d6d6d6"]
```

As everywhere else, pictures can come with an "@2x" version.

On Qt, the default button's pulse, moving progress bars, a bar without its number, text selection colours, the focus ring,
and the separate stepper and combo button need a Kvantum built with Mavernix's patch. A stock Kvantum
ignores those settings and keeps its own look for them.

These colours also reach KDE's programs. Those take their colours from their own settings rather than from the Qt style, so the translator writes them a colour scheme with the window, list, selection and text colours.

## Creative apps

The Craft apps (PhotoCraft, VectorCraft, DesignCraft, WordCraft, GridCraft, EffectCraft and FilmCraft) share one theme file. The desktop writes it from `[controls]`. This table is optional. It sets what the controls do not say, or replaces a colour for these apps only. Every key may be left out.

```toml
[creative_apps]
window_color = "#efefef"       # panels and dialogs
text_color = "#202020"
base_color = "#ffffff"         # fields and lists
disabled_text_color = "#808080"
bar_color = "#d8d8d8"          # tool bars and headers
bar_line_color = "#a0a0a0"     # the line under them
tab_bar_color = "#d2d2d2"      # the strip behind a panel's tabs, an open tab has window_color
canvas_color = "#8c8c8c"       # what lies round the page or picture
line_color = "#cccccc"         # lines between parts
control_color = "#f4f4f4"      # buttons
stripe_color = "#f4f7fa"       # every other row of a list
selected_color = "#3a6ea5"     # a selected row...
selected_text_color = "#ffffff"   # ...and the text on it
accent_color = "#3a6ea5"
text_selection_color = "#b5d5ff"
focus_color = "#79abdc"
object_color = "#3a6ea5"       # the outline and handles of a selected object
guide_color = "#3a6ea5"        # guides that show while an object is moved
match_color = "#f7e800"        # found text
tooltip_color = "#ffffe0"
tooltip_text_color = "#000000"
red_color = "#d03030"          # the red, green and blue curves and channels
green_color = "#30a030"
blue_color = "#3050d0"

[creative_apps.apps]           # any names: a table for one app, by its short name, with any key above
wordcraft = { canvas_color = "#b8bec6" }
```

DesignCraft works out two colours itself and ignores `canvas_color` and `selected_color`: the ground round the page is a shade of `window_color`, and a selected row is `window_color` with some of the shared `accent_color` in it.

An app takes the theme for as long as the desktop's look is on for GTK programs. Its own brightness setting has no effect meanwhile. To use that setting again, pick one of the app's built-in themes, or turn the desktop's look off for GTK programs and log in again.
