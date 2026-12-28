"""Real GTK 3 and GTK 4 draw the generated control pictures as the theme drew them.

Needs Xvfb and python-gobject with GTK 3 and 4. SESSION_SOURCE_DIR names src/session.
"""

import contextlib
import os
import resource
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

SESSION_SOURCE_DIR = Path(os.environ.get("SESSION_SOURCE_DIR", Path(__file__).resolve().parent.parent / "src/session"))
OUTLINE = (20, 20, 20, 255)
FILL = (0, 200, 0, 255)
KNOB = (220, 0, 0, 255)
BOX = (255, 140, 0, 255)
GROOVE = (120, 120, 120, 255)
THEME = """
[controls]
kvantum_base = "KvFlatLight"
window_color = "#ededed"
text_color = "#000000"

[controls.button]
slice = [5, 20, 5, 20]
normal = "images/controls/button.png"
pressed = "images/controls/button.png"
disabled = "images/controls/button.png"
default = "images/controls/button.png"
default_pressed = "images/controls/button.png"

[controls.progress_bar]
track = "images/controls/track.png"
track_slice = [1, 1, 2, 1]
fill = "images/controls/fill.png"

[controls.slider]
track = "images/controls/groove.png"
track_slice = [2, 3, 2, 3]
thumb = "images/controls/knob.png"

[controls.checkbox]
size = [18, 18]
off = { normal = "images/controls/box.png" }
on = { normal = "images/controls/box.png" }
"""


def button(density):
    # rows differ top to bottom and every row is one colour, like an aqua push button
    width, height = 48 * density, 22 * density
    image = Image.new("RGBA", (width, height), OUTLINE)
    for y in range(density, height - density):
        shade = 60 + 160 * y // height
        for x in range(density, width - density):
            image.putpixel((x, y), (shade // 3, shade // 2, shade, 255))
    return image


def knob(density):
    image = Image.new("RGBA", (21 * density, 21 * density), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((0, 0, 21 * density - 1, 21 * density - 1), fill=KNOB)
    return image


def write_theme(folder):
    pictures = folder / "images" / "controls"
    pictures.mkdir(parents=True)
    (folder / "theme.toml").write_text(THEME)
    for density, suffix in ((1, ""), (2, "@2x")):
        button(density).save(pictures / f"button{suffix}.png")
        track = Image.new("RGBA", (34 * density, 19 * density), (150, 150, 150, 255))
        ImageDraw.Draw(track).rectangle((0, 0, 34 * density - 1, 19 * density - 1), outline=OUTLINE, width=density)
        track.save(pictures / f"track{suffix}.png")
        Image.new("RGBA", (32 * density, 16 * density), FILL).save(pictures / f"fill{suffix}.png")
        Image.new("RGBA", (20 * density, 6 * density), GROOVE).save(pictures / f"groove{suffix}.png")
        knob(density).save(pictures / f"knob{suffix}.png")
        Image.new("RGBA", (18 * density, 18 * density), BOX).save(pictures / f"box{suffix}.png")


def render(version, scale, folder):
    import gi
    gi.require_version("Gtk", f"{version}.0")
    from gi.repository import GLib, Gtk

    def widgets():
        push = Gtk.Button(label=" ")
        push.set_size_request(300, -1)
        bar = Gtk.ProgressBar(fraction=1.0)
        bar.set_size_request(300, -1)
        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        slider.set_value(50)
        slider.set_draw_value(False)
        slider.set_size_request(300, -1)
        return {"button": push, "progress": bar, "slider": slider, "check": Gtk.CheckButton(label="Check")}

    def settle(seconds):
        end = GLib.get_monotonic_time() + seconds * 1e6
        while GLib.get_monotonic_time() < end:
            GLib.MainContext.default().iteration(False)

    def capture(width, height, path, pointer):
        # the program keeps drawing while the grab runs, so hover can land
        environment = {key: value for key, value in os.environ.items() if key != "GDK_SCALE"}
        grabber = subprocess.Popen([sys.executable, __file__, "--grab", str(width), str(height), str(path),
                                    *map(str, pointer)], env=environment)
        end = GLib.get_monotonic_time() + 20e6
        while grabber.poll() is None and GLib.get_monotonic_time() < end:
            GLib.MainContext.default().iteration(False)
        if grabber.poll() != 0:
            grabber.kill()
            sys.exit(f"grab failed path={path} exit={grabber.returncode}")

    # offscreen paths drew nothing in gtk 3 and seams in gtk 4 at scale 2, so read what x shows
    if version == "3":
        Gtk.init([])
    for name, widget in widgets().items():
        window = Gtk.Window()
        window.set_decorated(False)
        for side in ("top", "bottom", "start", "end"):
            widget.set_property(f"margin-{side}", 16)
        if version == "3":
            window.add(widget)
            window.show_all()
        else:
            window.set_child(widget)
            window.present()
        settle(0.8)
        width, height = window.get_allocated_width() * scale, window.get_allocated_height() * scale
        capture(width, height, folder / f"{name}.png", (4, 4))
        capture(width, height, folder / f"{name}-hover.png", (width // 2, height // 2))
        # a window without a window manager keeps its focus, so mark it inactive by hand
        window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        capture(width, height, folder / f"{name}-backdrop.png", (4, 4))
        window.destroy()
        settle(0.2)


def grab(width, height, path, x, y):
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib
    root = Gdk.get_default_root_window()
    display = Gdk.Display.get_default()
    display.get_default_seat().get_pointer().warp(root.get_screen(), x, y)
    # without the sync the warp leaves with the image request and the grab shows the old state
    display.sync()
    GLib.usleep(500000)
    Gdk.pixbuf_get_from_window(root, 0, 0, width, height).savev(path, "png", [], [])


def near(pixel, colour, slack=8):
    return all(abs(a - b) <= slack for a, b in zip(pixel, colour))


def colour_box(image, colour, slack=3):
    """The bounds of the pixels of one colour in a render."""
    width, height = image.size
    found = [(x, y) for y in range(height) for x in range(width) if near(image.getpixel((x, y)), colour, slack)]
    if not found:
        return None
    xs, ys = [x for x, _ in found], [y for _, y in found]
    return min(xs), min(ys), max(xs), max(ys)


def check_button(image, scale):
    box = colour_box(image, OUTLINE)
    if box is None:
        return [f"button picture not drawn size={image.size} centre={image.getpixel((image.width // 2, image.height // 2))}"]
    left, top, right, bottom = box
    worst = (0, None)
    for y in range(top + scale, bottom - scale + 1):
        row = [image.getpixel((x, y)) for x in range(left + scale, right - scale + 1)]
        spread = max(max(channel) - min(channel) for channel in zip(*row))
        if spread > worst[0]:
            low = min(range(len(row)), key=lambda i: sum(row[i]))
            worst = (spread, f"y={y} x={left + scale + low} low={row[low]} high={max(row, key=sum)}")
    return [] if worst[0] <= 2 else [f"button row not one colour spread={worst[0]} {worst[1]}"]


def check_progress(image, scale):
    column = image.width // 2
    rows = sum(near(image.getpixel((column, y)), FILL) for y in range(image.height))
    return [] if rows == 16 * scale else [f"progress fill rows={rows} want={16 * scale} x={column}"]


def count(image, colour):
    return sum(near(image.getpixel((x, y)), colour, 40) for y in range(image.height) for x in range(image.width))


def check_slider(image, scale):
    drawn, want = count(image, KNOB), count(knob(scale), KNOB)
    found = [] if abs(drawn - want) <= want // 10 else [f"slider knob pixels={drawn} want={want}"]
    # the knob is taller than the groove and must not make it thicker
    column = image.width // 4
    rows = sum(near(image.getpixel((column, y)), GROOVE, 2) for y in range(image.height))
    return found + ([] if rows == 6 * scale else [f"slider groove rows={rows} want={6 * scale} x={column}"])


def check_box(image, scale):
    drawn, want = count(image, BOX), (18 * scale) ** 2
    return [] if abs(drawn - want) <= want // 10 else [f"check box pixels={drawn} want={want}"]


def check_same(image, other, state, box=None):
    """A theme without hover or inactive pictures shows the control unchanged in that state."""
    left, top, right, bottom = box or (0, 0, image.width - 1, image.height - 1)
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            if not near(image.getpixel((x, y)), other.getpixel((x, y)), 2):
                return [f"{state} changed the look x={x} y={y} was={image.getpixel((x, y))} now={other.getpixel((x, y))}"]
    return []


FIELD = (250, 250, 250, 255)
WINDOW = (237, 237, 237, 255)
SELECTION, SELECTION_ASLEEP = (181, 213, 255, 255), (212, 212, 212, 255)
RING = (255, 0, 255, 255)
STOCK_BLUE = (53, 132, 228, 255)
DEFAULT, DEFAULT_PULSED, DEFAULT_ASLEEP = (0, 0, 255, 255), (0, 0, 180, 255), (255, 255, 0, 255)
CHECK_ASLEEP = (0, 255, 255, 255)
PICKED, PICKED_ASLEEP = (0, 0, 200, 255), (200, 100, 0, 255)
THUMB = (128, 0, 128, 255)
STEP_UP, STEP_DOWN = (0, 160, 0, 255), (160, 80, 0, 255)
CAP_LEFT, CAP_RIGHT = (0, 128, 128, 255), (128, 128, 0, 255)
TAB_HEIGHT = 24
GROUP = (90, 30, 160, 255)
TOOL, TOOL_ASLEEP = (30, 160, 160, 255), (160, 160, 30, 255)
TOOL_SEP = (255, 0, 180, 255)
LABEL, LABEL_LINE = (200, 0, 50, 255), (0, 220, 0, 255)
LABEL_ASLEEP, LABEL_LINE_ASLEEP = (100, 0, 200, 255), (220, 220, 0, 255)
STATES_THEME = (THEME.replace('on = { normal = "images/controls/box.png" }',
                             'on = { normal = "images/controls/box.png", inactive = "images/controls/box-asleep.png" }') + """
[controls.text_field]
slice = [3, 3, 3, 3]
normal = "images/controls/field.png"

[controls.search_field]
slice = [3, 11, 3, 11]
normal = "images/controls/search.png"

[controls.scroll_bar]
track = "images/controls/scroll-track.png"
thumb = "images/controls/scroll-thumb.png"
track_horizontal = "images/controls/scroll-track-across.png"
thumb_horizontal = "images/controls/scroll-thumb-across.png"
thumb_inset = [3, 2]

[controls.stepper]
normal = "images/controls/stepper.png"

[controls.segments]
slice = [4, 6, 4, 6]
normal = "images/controls/segment.png"
selected = "images/controls/segment.png"
separator = "images/controls/divider.png"

[controls.tabs]
slice = [4, 6, 4, 6]
normal = "images/controls/tab.png"
selected = "images/controls/tab.png"
separator = "images/controls/divider.png"
pane = "images/controls/pane.png"
pane_slice = [4, 4, 4, 4]

[controls.group_box]
slice = [6, 6, 6, 6]
picture = "images/controls/group.png"

[controls.tool_button]
slice = [3, 6, 4, 6]
normal = "images/controls/tool.png"
pressed = "images/controls/tool.png"
disabled = "images/controls/tool.png"
normal_inactive = "images/controls/tool-asleep.png"

[app_store]
back_forward_separator = { image = "images/controls/tool-sep.png" }

[controls.list_header]
slice = [1, 1, 1, 1]
normal = "images/controls/pane.png"
separator = "images/controls/divider.png"
down = "images/controls/down-arrow.png"

[controls.popup_button]
slice = [5, 16, 7, 6]
normal = "images/controls/popup.png"
includes_arrows = true
text_inset = 12

[controls.tool_button.label]
normal = ["#f00000", "#a00064"]
normal_inactive = ["#6400c8", "#6400c8"]
pressed = ["#f00000", "#a00064"]
pressed_inactive = ["#6400c8", "#6400c8"]
disabled = ["#f00000", "#a00064"]
disabled_inactive = ["#6400c8", "#6400c8"]
shadow = "#00dc00"
shadow_inactive = "#dcdc00"

[controls.spinner]
size = 32
spokes = 12
radii = [8, 16]
spoke_width = 2.6
head = "#191919"
tail = "#c8c8c8"
turn_ms = 500

[controls.selected_item]
fill = ["#0000c8", "#0000c8"]
text_color = "#ffffff"
unfocused = "#c86400"

[fonts]
interface = { family = "DejaVu Sans", size = 12 }
""").replace("[controls]\n", '[controls]\ntext_selection = { color = "#b5d5ff", text_color = "#000000", color_inactive = "#d4d4d4" }\n'
            'focus_ring = ["#ff00ff", "#ff00ff"]\n').replace(
    'default_pressed = "images/controls/button.png"\n',
    'default_pressed = "images/controls/button.png"\ndefault = "images/controls/default.png"\n'
    'default_inactive = "images/controls/default-asleep.png"\ndefault_pulsed = "images/controls/default-pulsed.png"\n'
    'pulse_ms = 1000\ngtk_slice = [3, 20, 3, 20]\n').replace(
    'default = "images/controls/button.png"\n', '', 1).replace(
    'fill = "images/controls/fill.png"\n', 'fill = "images/controls/stripes.png"\nfill_speed = 30\n')


def framed(size, colour, density):
    width, height = size[0] * density, size[1] * density
    image = Image.new("RGBA", (width, height), colour)
    ImageDraw.Draw(image).rectangle((0, 0, width - 1, height - 1), outline=OUTLINE, width=density)
    return image


def write_states_theme(folder):
    write_theme(folder)
    (folder / "theme.toml").write_text(STATES_THEME)
    pictures = folder / "images" / "controls"
    for density, suffix in ((1, ""), (2, "@2x")):
        for name, size, colour in (("field", (40, 22), FIELD), ("segment", (34, 24), FIELD),
                                   ("pane", (20, 20), FIELD), ("group", (34, 34), GROUP),
                                   ("scroll-track", (15, 30), FIELD), ("scroll-track-across", (30, 15), FIELD),
                                   ("scroll-thumb", (15, 30), THUMB), ("scroll-thumb-across", (30, 15), THUMB)):
            framed(size, colour, density).save(pictures / f"{name}{suffix}.png")
        # 6 px clear side margins and rounded corners on push buttons, matching Sea Lion's button-box.png
        for name, colour in (("button", FIELD), ("default", DEFAULT),
                             ("default-asleep", DEFAULT_ASLEEP), ("default-pulsed", DEFAULT_PULSED)):
            canvas = Image.new("RGBA", (48 * density, 22 * density), (0, 0, 0, 0))
            btn = Image.new("RGBA", (36 * density, 22 * density), (0, 0, 0, 0))
            ImageDraw.Draw(btn).rounded_rectangle(
                (0, 0, 36 * density - 1, 22 * density - 1), 3 * density,
                fill=colour, outline=OUTLINE, width=density)
            canvas.paste(btn, (6 * density, 0))
            canvas.save(pictures / f"{name}{suffix}.png")
        pill = Image.new("RGBA", (40 * density, 22 * density), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle((0, 0, 40 * density - 1, 22 * density - 1), 11 * density, fill=FIELD,
                                               outline=OUTLINE, width=density)
        pill.save(pictures / f"search{suffix}.png")
        Image.new("RGBA", (18 * density, 18 * density), CHECK_ASLEEP).save(pictures / f"box-asleep{suffix}.png")
        # no outline so push-button outlines show, top strip marks outer caps
        for name, colour in (("tool", TOOL), ("tool-asleep", TOOL_ASLEEP)):
            tb_img = Image.new("RGBA", (32 * density, 23 * density), colour)
            if name == "tool":
                tb_img.paste(CAP_LEFT, (0, 0, 6 * density, 3 * density))
                tb_img.paste(CAP_RIGHT, (26 * density, 0, 32 * density, 3 * density))
            tb_img.save(pictures / f"{name}{suffix}.png")
        Image.new("RGBA", (1 * density, 20 * density), TOOL_SEP).save(pictures / f"tool-sep{suffix}.png")
        down = Image.new("RGBA", (29 * density, 17 * density), (0, 0, 0, 0))
        down.paste((40, 40, 40, 220), (16 * density, 6 * density, 23 * density, 13 * density))
        down.save(pictures / f"down-arrow{suffix}.png")
        popup = Image.new("RGBA", (29 * density, 25 * density), (0, 0, 0, 0))
        popup.paste(framed((24, 22), FIELD, density), (2 * density, 1 * density))
        popup.save(pictures / f"popup{suffix}.png")
        divider = Image.new("RGBA", (24 * density, 24 * density), FIELD)
        ImageDraw.Draw(divider).rectangle((12 * density, 0, 13 * density - 1, 24 * density - 1), fill=OUTLINE)
        divider.save(pictures / f"divider{suffix}.png")
        stripes = Image.new("RGBA", (32 * density, 16 * density), FILL)
        ImageDraw.Draw(stripes).rectangle((0, 0, 8 * density - 1, 16 * density - 1), fill=KNOB)
        stripes.save(pictures / f"stripes{suffix}.png")
        tab = Image.new("RGBA", (34 * density, 24 * density), FIELD)
        tab.paste(CAP_LEFT, (0, 0, 6 * density, 24 * density))
        tab.paste(CAP_RIGHT, (28 * density, 0, 34 * density, 24 * density))
        tab.save(pictures / f"tab{suffix}.png")
        stepper = Image.new("RGBA", (19 * density, 27 * density), STEP_DOWN)
        stepper.paste(STEP_UP, (0, 0, 19 * density, 13 * density))
        stepper.save(pictures / f"stepper{suffix}.png")


def render_states(version, folder):
    """One window of every control with a look of its own per state, grabbed as the states change."""
    import json
    import gi
    gi.require_version("Gtk", f"{version}.0")
    from gi.repository import GdkPixbuf, GLib, Gtk

    def settle(seconds):
        end = GLib.get_monotonic_time() + seconds * 1e6
        while GLib.get_monotonic_time() < end:
            GLib.MainContext.default().iteration(False)

    if version == "3":
        Gtk.init([])
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    add = column.add if version == "3" else column.append
    entry = Gtk.Entry(text="MMMMMMMM")
    push = Gtk.Button(label="OK")
    check = Gtk.CheckButton(label="Check", active=True)
    switch = Gtk.Switch(active=True, halign=Gtk.Align.START)
    stack = Gtk.Stack()
    for name in ("one", "two", "three"):
        stack.add_titled(Gtk.Label(label=name), name, name.title())
    switcher = Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.START)
    store = Gtk.ListStore(str)
    for row in range(3):
        store.append([f"Row {row}"])
    tree = Gtk.TreeView(model=store, headers_visible=False)
    tree.append_column(Gtk.TreeViewColumn("Name", Gtk.CellRendererText(), text=0))
    tree.get_selection().select_path(Gtk.TreePath.new_from_string("1"))
    bar = Gtk.ProgressBar(fraction=1.0)
    spinner = Gtk.Spinner(halign=Gtk.Align.START)
    spinner.start()
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_size_request(200, 80)
    tall = Gtk.Label(label="\n".join("line" for _ in range(40)))
    spin = Gtk.SpinButton.new_with_range(0, 10, 1)
    spin.set_halign(Gtk.Align.START)
    # programs like wx make every tab row scrollable, which puts hidden arrows beside the tabs
    books = {}
    for name, count, scrollable in (("tabs", 3, False), ("tabs-scrolling", 3, True), ("tab-alone", 1, True),
                                    ("tab-alone-fixed", 1, False)):
        books[name] = Gtk.Notebook(scrollable=scrollable)
        for page in range(count):
            books[name].append_page(Gtk.Label(label="page"), Gtk.Label(label=f"Tab {page}"))
    # a search field joined to a button, as lutris puts its filter beside its search
    joined = Gtk.Box(halign=Gtk.Align.START)
    joined.get_style_context().add_class("linked")
    search = Gtk.SearchEntry(valign=Gtk.Align.CENTER)
    if version == "3":
        after = Gtk.ToggleButton()
        after.set_image(Gtk.Image.new_from_icon_name("edit-find", Gtk.IconSize.BUTTON))
        joined.add(search)
        joined.add(after)
    else:
        after = Gtk.ToggleButton(icon_name="edit-find")
        joined.append(search)
        joined.append(after)
    pages = {name: book.get_nth_page(0) for name, book in books.items()}
    # gimp's toolbox header is a frame with no shadow, which stock leaves undrawn
    boxes = {}
    for name, flat in (("frame-flat", True), ("frame-etched", False)):
        boxes[name] = Gtk.Frame()
        inside = Gtk.Box()
        inside.set_size_request(120, 20)
        if version == "3":
            boxes[name].set_shadow_type(Gtk.ShadowType.NONE if flat else Gtk.ShadowType.ETCHED_IN)
            boxes[name].add(inside)
        else:
            boxes[name].set_child(inside)
            if flat:
                boxes[name].add_css_class("flat")
    tools = None
    extra_buttons = {}
    if version == "3":
        # dialog buttonbox, plain icon button and flat button, as in Geany Preferences
        row = Gtk.Box(spacing=6, halign=Gtk.Align.START)
        bbox = Gtk.ButtonBox(orientation=Gtk.Orientation.HORIZONTAL, valign=Gtk.Align.CENTER)
        stock_apply = Gtk.Button()
        stock_box = Gtk.Box()
        stock_box.add(Gtk.Label(label="Apply"))
        stock_apply.add(stock_box)
        bbox.add(stock_apply)
        icon_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        icon_btn.add(Gtk.Image.new_from_icon_name("folder-open", Gtk.IconSize.BUTTON))
        flat_btn = Gtk.Button(label="Flat", valign=Gtk.Align.CENTER)
        flat_btn.set_relief(Gtk.ReliefStyle.NONE)
        for widget in (bbox, icon_btn, flat_btn):
            row.pack_start(widget, False, False, 0)
        # GTK 3 headerbar like Lutris: standalone button, search + filter, and linked view + dropdown arrow
        hbar3 = Gtk.HeaderBar()
        hb3_add = Gtk.Button(image=Gtk.Image.new_from_icon_name("list-add-symbolic", Gtk.IconSize.BUTTON))
        hbar3.pack_start(hb3_add)
        hb3_search_box = Gtk.Box()
        hb3_search_box.get_style_context().add_class("linked")
        hb3_search = Gtk.SearchEntry(width_chars=8)
        hb3_filter = Gtk.ToggleButton(image=Gtk.Image.new_from_icon_name("edit-find-symbolic", Gtk.IconSize.BUTTON))
        hb3_search_box.pack_start(hb3_search, True, True, 0)
        hb3_search_box.pack_start(hb3_filter, False, False, 0)
        hbar3.set_custom_title(hb3_search_box)
        hb3_linked = Gtk.Box()
        hb3_linked.get_style_context().add_class("linked")
        hb3_view = Gtk.Button(image=Gtk.Image.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.BUTTON))
        hb3_menu = Gtk.MenuButton()
        hb3_linked.pack_start(hb3_view, False, False, 0)
        hb3_linked.pack_start(hb3_menu, False, False, 0)
        hbar3.pack_end(hb3_linked)
        add(hbar3)
        extra_buttons = {"stock-apply": stock_apply, "icon-btn": icon_btn, "flat-btn": flat_btn,
                         "hb3-add": hb3_add, "hb3-filter": hb3_filter, "hb3-linked": hb3_linked,
                         "hb3-view": hb3_view, "hb3-menu": hb3_menu}
        add(row)
        # geany's tool bar: standalone items between separators plus joined adjacent pairs
        tools = Gtk.Toolbar(halign=Gtk.Align.START)
        tools.set_show_arrow(False)
        tools.set_icon_size(Gtk.IconSize.SMALL_TOOLBAR)
        tools.insert(Gtk.ToolButton(icon_name="document-new", label="New"), -1)
        tools.insert(Gtk.SeparatorToolItem(), -1)
        tools.insert(Gtk.MenuToolButton(icon_name="document-open", label="Open"), -1)
        tools.insert(Gtk.SeparatorToolItem(), -1)
        # an important item shows its label beside the icon
        tools.insert(Gtk.ToolButton(icon_name="document-save", label="Save MMMM", is_important=True), -1)
        tools.insert(Gtk.SeparatorToolItem(), -1)
        # a narrow 10 px glyph like Calendar's "+" gets the 28 px minimum width
        narrow_icon = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 10, 10))
        narrow_item = Gtk.ToolButton(icon_widget=narrow_icon, label="Add")
        narrow_item.set_homogeneous(False)
        tools.insert(narrow_item, -1)
        tools.insert(Gtk.SeparatorToolItem(), -1)
        # adjacent pair like Geany's Back and Forward joins into one Mavericks segmented control
        tools.insert(Gtk.ToolButton(icon_name="go-previous", label="Back"), -1)
        tools.insert(Gtk.ToolButton(icon_name="go-next", label="Forward"), -1)
        tools.insert(Gtk.SeparatorToolItem(), -1)
        # adjacent MenuToolButton + ToolButton: no divider before down arrow, divider between buttons
        tools.insert(Gtk.MenuToolButton(icon_name="document-new", label="Build"), -1)
        tools.insert(Gtk.ToolButton(icon_name="document-save", label="Run"), -1)
    else:
        # GTK 4 headerbar tool button, trimmed dropdown, and compact flat button beside a normal button
        hbar = Gtk.HeaderBar()
        hbar_btn = Gtk.Button(icon_name="document-new")
        hbar.pack_start(hbar_btn)
        row4 = Gtk.Box(spacing=6, halign=Gtk.Align.START)
        btn4 = Gtk.Button(label="Cancel")
        flat4 = Gtk.Button(label="Flat")
        flat4.add_css_class("flat")
        drop4 = Gtk.DropDown.new_from_strings(["Sea Lion", "Plain"])
        row4.append(btn4)
        row4.append(flat4)
        row4.append(drop4)
        add(hbar)
        add(row4)
        extra_buttons = {"hbar-btn": hbar_btn, "btn4": btn4, "drop4": drop4}
    for widget in (entry, push, check, switch, switcher, stack, tree, bar, spinner, scrolled, spin, *books.values(), joined,
                   *boxes.values(), *([tools] if tools else [])):
        add(widget)
    window = Gtk.Window()
    window.set_decorated(False)
    window.set_default_size(320, -1)
    for side in ("top", "bottom", "start", "end"):
        column.set_property(f"margin-{side}", 16)
    if version == "3":
        scrolled.add(tall)
        push.set_can_default(True)
        window.add(column)
        window.set_default(push)
        window.show_all()
    else:
        scrolled.set_child(tall)
        window.set_child(column)
        window.set_default_widget(push)
        window.present()
    settle(0.8)
    entry.grab_focus()
    entry.select_region(0, -1)
    settle(0.5)
    frames = {}
    for name, widget in (("entry", entry), ("push", push), ("check", check), ("switch", switch), ("switcher", switcher), ("tree", tree),
                         ("bar", bar), ("spinner", spinner), ("scrolled", scrolled), ("spin", spin),
                         *books.items(), ("search", search), ("after", after),
                         *((f"page-{name}", page) for name, page in pages.items()), *boxes.items(),
                         *((("tool-0", tools.get_children()[0].get_child()),
                            ("tool-1", tools.get_children()[2].get_child().get_children()[0]),
                            ("tool-menu-box", tools.get_children()[2].get_child()),
                            ("tool-menu-arrow", tools.get_children()[2].get_child().get_children()[1]),
                            ("labelled", tools.get_children()[4].get_child()),
                            ("tool-narrow", tools.get_children()[6].get_child()),
                            ("seg-back", tools.get_children()[8].get_child()),
                            ("seg-fwd", tools.get_children()[9].get_child()),
                            ("seg-menu-box", tools.get_children()[11].get_child()),
                            ("seg-run", tools.get_children()[12].get_child())) if tools else ()),
                         *extra_buttons.items()):
        if version == "3":
            x, y = widget.translate_coordinates(window, 0, 0)
            frames[name] = [x, y, widget.get_allocated_width(), widget.get_allocated_height()]
        else:
            bounds = widget.compute_bounds(window)[1]
            frames[name] = [round(bounds.get_x()), round(bounds.get_y()), round(bounds.get_width()),
                            round(bounds.get_height())]
    (folder / "frames.json").write_text(json.dumps(frames))
    width, height = window.get_allocated_width(), window.get_allocated_height()

    def capture(name):
        environment = {key: value for key, value in os.environ.items() if key != "GDK_SCALE"}
        grabber = subprocess.Popen([sys.executable, __file__, "--grab", str(width), str(height),
                                    str(folder / f"{name}.png"), "4", "4"], env=environment)
        end = GLib.get_monotonic_time() + 20e6
        while grabber.poll() is None and GLib.get_monotonic_time() < end:
            GLib.MainContext.default().iteration(False)
        if grabber.poll() != 0:
            grabber.kill()
            sys.exit(f"grab failed name={name} exit={grabber.returncode}")

    capture("active")
    capture("later")
    tree.grab_focus()
    settle(0.3)
    capture("list")
    search.grab_focus()
    settle(0.3)
    capture("search")
    window.set_focus_visible(False)
    push.grab_focus()
    settle(0.2)
    capture("btn-mouse")
    window.set_focus_visible(True)
    push.grab_focus()
    settle(0.2)
    capture("btn-key")
    window.set_focus_visible(True)
    check.grab_focus()
    settle(0.2)
    capture("check-key")
    switch.set_state_flags(Gtk.StateFlags.PRELIGHT, False)
    settle(0.2)
    capture("switch-hover")
    switch.unset_state_flags(Gtk.StateFlags.PRELIGHT)
    window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
    settle(0.5)
    capture("backdrop")
    if version == "3":
        dlg = Gtk.Dialog()
        dlg.show_all()
        settle(0.1)
        dlg.set_focus_visible(True)
        has_on = dlg.get_style_context().has_class("mavernix-focus-visible")
        dlg.set_focus_visible(False)
        has_off = dlg.get_style_context().has_class("mavernix-focus-visible")
        dlg.destroy()
        frames["dialog_focus_visible"] = [has_on, has_off]
        (folder / "frames.json").write_text(json.dumps(frames))


def check_states(folder):
    import json
    from PIL import ImageChops
    frames = json.loads((folder / "frames.json").read_text())
    shots = {name: Image.open(folder / f"{name}.png").convert("RGBA")
             for name in ("active", "later", "list", "search", "btn-mouse", "btn-key", "check-key", "switch-hover", "backdrop")}

    def part(shot, name, grow=0):
        x, y, width, height = frames[name]
        return shots[shot].crop((x - grow, y - grow, x + width + grow, y + height + grow))

    def shown(shot, name, colour, grow=0):
        return count_near(part(shot, name, grow), colour)

    failures = []

    def expect(ok, line):
        if not ok:
            failures.append(line)

    expect(frames["entry"][3] == 22, f"text field height={frames['entry'][3]} want=22")
    expect(frames["spin"][3] == 27, f"spin button height={frames['spin'][3]} want=27")
    # the stepper is one picture, its two halves meeting once with no row drawn twice
    stepper = part("later", "spin")
    column = stepper.width - 10
    rows = [stepper.getpixel((column, y)) for y in range(stepper.height)]
    ups = [y for y, pixel in enumerate(rows) if near(pixel, STEP_UP)]
    downs = [y for y, pixel in enumerate(rows) if near(pixel, STEP_DOWN)]
    expect(len(ups) == 13 and len(downs) == 14 and ups and downs and ups[-1] + 1 == downs[0],
           f"stepper rows up={len(ups)} down={len(downs)} want=13,14 x={column}"
           f" first_down={downs[:1]} last_up={ups[-1:]}")
    expect(frames["push"][3] == 22, f"button height={frames['push'][3]} want=22")
    push_drawn = colour_box(part("active", "push"), OUTLINE)
    push_w = (push_drawn[2] - push_drawn[0] + 1) if push_drawn else 0
    expect(push_w == frames["push"][2], f"push button trimmed drawn_w={push_w} alloc_w={frames['push'][2]}")
    if "stock-apply" in frames:
        expect(frames["stock-apply"][3] == 22, f"stock button height={frames['stock-apply'][3]} want=22")
        expect(shown("active", "stock-apply", OUTLINE) > 40, "stock button missing push button art")
        expect(frames["icon-btn"][3] == 22, f"icon button height={frames['icon-btn'][3]} want=22")
        expect(shown("active", "flat-btn", OUTLINE) == 0, "flat text button drew push button art")
    expect(shown("active", "entry", SELECTION) > 40, f"selection pixels={shown('active', 'entry', SELECTION)} want>40")
    asleep = shown("backdrop", "entry", SELECTION_ASLEEP)
    expect(asleep > 40, f"selection in an inactive window pixels={asleep} want>40")
    ring, ring_asleep = shown("active", "entry", RING, 3), shown("backdrop", "entry", RING, 3)
    expect(ring > 2 * frames["entry"][2], f"focus ring pixels={ring} want>{2 * frames['entry'][2]}")
    expect(ring_asleep == 0, f"focus ring in an inactive window pixels={ring_asleep} want=0")
    # keyboard focus draws the outer focus ring on buttons and the checkbox box only
    btn_mouse_ring = shown("btn-mouse", "push", RING, 3)
    btn_key_ring = shown("btn-key", "push", RING, 3)
    expect(btn_mouse_ring == 0, f"button mouse focus ring pixels={btn_mouse_ring} want=0")
    expect(btn_key_ring >= 40, f"button keyboard focus ring pixels={btn_key_ring} want>=40")
    cx, cy, cw, ch = frames["check"]
    check_box_ring = count_near(shots["check-key"].crop((cx - 3, cy - 3, cx + 24, cy + ch + 3)), RING)
    check_label_ring = count_near(shots["check-key"].crop((cx + cw - 12, cy - 3, cx + cw + 3, cy + ch + 3)), RING)
    expect(check_box_ring >= 25, f"checkbox keyboard focus ring pixels={check_box_ring} want>=25")
    expect(check_label_ring == 0, f"checkbox label focus ring pixels={check_label_ring} want=0")
    sw_diff = max(hi for _, hi in ImageChops.difference(
        part("active", "switch").convert("RGB"), part("switch-hover", "switch").convert("RGB")).getextrema())
    expect(sw_diff <= 2, f"switch hover max rgb diff={sw_diff} want<=2")
    if "dialog_focus_visible" in frames:
        expect(frames["dialog_focus_visible"] == [True, False],
               f"dialog focus-visible class={frames['dialog_focus_visible']} want=[True, False]")
    # a joined button stands clear of the search field's ring, which goes round the pill
    sx, sy, sw, sh = frames["search"]
    ax, ay = frames["after"][:2]
    bands = 2
    # gtk 3 counts a css margin inside the allocation, so the edges come from the pixels of the middle row
    middle = [shots["search"].getpixel((x, sy + sh // 2)) for x in range(sx, ax)]
    field_end = max((x for x, pixel in enumerate(middle) if near(pixel, OUTLINE, 6)), default=-1) + sx
    # the ring's outer column round the pill end is antialiased a little
    ring_end = max((x for x, pixel in enumerate(middle) if near(pixel, RING, 16)), default=-1) + sx
    expect(ring_end - field_end == bands, f"ring right of search field columns={ring_end - field_end} want={bands}"
                                          f" row_end={[pixel[:3] for pixel in middle[field_end - sx - 2:ring_end - sx + 3]]}")
    expect(ax - ring_end > 2, f"gap between ring and joined button={ax - ring_end - 1} want>=2")
    sw = field_end + 1 - sx
    corners = [shots["search"].getpixel((x, y)) for x, y in ((sx - 1, sy - 1), (sx, sy), (sx + sw, sy + sh - 1))]
    expect(not any(near(pixel, RING, 6) for pixel in corners), f"search ring corners={corners} want round, not ring")
    stock_blue = count_near(part("search", "after"), STOCK_BLUE)
    expect(stock_blue == 0, f"stock focus edge on joined button pixels={stock_blue} want=0")
    stock_blue = count_near(part("backdrop", "after"), STOCK_BLUE)
    expect(stock_blue == 0, f"stock focus edge on joined button in an inactive window pixels={stock_blue} want=0")
    corner = shots["search"].getpixel((ax, ay))
    expect(near(corner, WINDOW, 6), f"joined button top left={corner} want window {WINDOW}, a rounded corner")
    # the capture lands anywhere in the pulse, which fades between the two blues
    lit = sum(near(pixel[:2], DEFAULT[:2], 6) and DEFAULT_PULSED[2] - 6 <= pixel[2]
              for pixel in part("active", "push").getdata())
    expect(lit > 100, f"default button pixels={lit} want>100")
    dim = shown("backdrop", "push", DEFAULT_ASLEEP)
    expect(dim > 100, f"default button in an inactive window pixels={dim} want>100")
    box = shown("backdrop", "check", CHECK_ASLEEP)
    expect(abs(box - 18 * 18) <= 32, f"checked box in an inactive window pixels={box} want={18 * 18}")
    switcher = part("active", "switcher")
    across = max(sum(near(switcher.getpixel((x, y)), OUTLINE, 3) for x in range(switcher.width))
                 for y in range(switcher.height // 2))
    expect(across >= switcher.width - 4, f"segment top edge pixels={across} want>={switcher.width - 4}")
    inside = count_near(switcher, FIELD)
    expect(inside > switcher.width * 10, f"segment picture pixels={inside} want>{switcher.width * 10}")
    unfocused, focused = shown("active", "tree", PICKED_ASLEEP), shown("list", "tree", PICKED)
    expect(unfocused > 200, f"pick in a list without focus pixels={unfocused} want>200")
    expect(focused > 200, f"pick in a focused list pixels={focused} want>200")
    expect(part("active", "bar").tobytes() != part("later", "bar").tobytes(), "progress fill did not move")
    spinning = part("active", "spinner").tobytes() != part("later", "spinner").tobytes()
    dark = sum(sum(pixel[:3]) < 200 for pixel in part("active", "spinner").getdata())
    expect(spinning and dark > 20, f"spinner moving={spinning} dark_pixels={dark}")
    thumb = shown("active", "scrolled", THUMB)
    expect(thumb > 50, f"scroll bar knob pixels={thumb} want>50")
    # a row of tabs is one rounded control, caps only at its two outer ends
    for name in ("tabs", "tabs-scrolling", "tab-alone", "tab-alone-fixed"):
        row = part("active", name)
        row = row.crop((0, 0, row.width, 24))
        lefts, rights = (sorted({x for y in range(row.height) for x in range(row.width)
                                 if near(row.getpixel((x, y)), colour, 3)}) for colour in (CAP_LEFT, CAP_RIGHT))
        ends = len(lefts) == 6 and len(rights) == 6 and lefts[-1] < rights[0]
        expect(ends, f"tab row={name} left_cap_columns={lefts} right_cap_columns={rights} want 6 each, left first")
        # the pane is the only box, with no frame around the tabs as well
        beside = [x for x in range(rights[-1] + 1 if rights else 0, row.width)
                  if not near(row.getpixel((x, 0)), WINDOW, 3)]
        expect(not beside, f"tab row={name} frame_pixels_beside_tabs={len(beside)} first={beside[:3]} want=0")
        # the tabs lie across the pane's top edge, and the page starts below them
        page_top, tabs_bottom = frames[f"page-{name}"][1], frames[name][1] + TAB_HEIGHT
        expect(page_top >= tabs_bottom, f"tab row={name} page top={page_top} want>={tabs_bottom}, below the tabs")
    flat, etched = shown("active", "frame-flat", GROUP, 2), shown("active", "frame-etched", GROUP, 2)
    expect(flat == 0, f"frame without a shadow group box pixels={flat} want=0")
    expect(etched > 100, f"frame with a shadow group box pixels={etched} want>100")
    for name in [name for name in frames if name.startswith("tool-") and name not in ("tool-1", "tool-menu-box", "tool-menu-arrow")]:
        # gtk 3 counts a css margin inside the allocation, so the size comes from the drawn art
        drawn = colour_box(part("active", name), TOOL)
        width, height = (drawn[2] - drawn[0] + 1, drawn[3] - drawn[1] + 1) if drawn else (0, 0)
        tool, push = shown("active", name, TOOL), shown("active", name, OUTLINE)
        want_size = (28, 23) if name == "tool-narrow" else (32, 23)
        expect((width, height) == want_size, f"tool bar button={name} drawn={width}x{height} want={want_size[0]}x{want_size[1]}")
        expect(tool > 100 and push == 0, f"tool bar button={name} tool_pixels={tool} want>100"
                                         f" push_button_outline_pixels={push} want=0")
        asleep = shown("backdrop", name, TOOL_ASLEEP)
        expect(asleep > 100, f"tool bar button={name} in an inactive window pixels={asleep} want>100")
    if "tool-menu-box" in frames:
        # menu tool button: main half and arrow half form one seamless control with no inner divider
        m_main = frames["tool-1"]
        m_arrow = frames["tool-menu-arrow"]
        expect(m_main[0] + m_main[2] == m_arrow[0], f"menu tool button gap={m_arrow[0] - (m_main[0] + m_main[2])} want=0")
        expect(m_arrow[3] == 23 and m_arrow[2] <= 20, f"menu arrow button={m_arrow[2]}x{m_arrow[3]} want<=20x23")
        joined_img = part("active", "tool-menu-box")
        lefts, rights = (sorted({x for y in range(3) for x in range(joined_img.width)
                                 if near(joined_img.getpixel((x, y)), colour, 3)}) for colour in (CAP_LEFT, CAP_RIGHT))
        expect(len(lefts) == 6 and len(rights) == 6 and lefts[-1] < rights[0],
               f"menu tool button caps left={lefts} right={rights} want 6 each at outer ends only")
        sep_px = shown("active", "tool-menu-box", TOOL_SEP)
        expect(sep_px == 0, f"menu tool button inner divider pixels={sep_px} want=0")
    if "seg-back" in frames:
        # adjacent toolbar buttons between separators join into one segmented control with a divider
        b_rect, f_rect = frames["seg-back"], frames["seg-fwd"]
        expect(b_rect[0] + b_rect[2] == f_rect[0], f"back/forward gap={f_rect[0] - (b_rect[0] + b_rect[2])} want=0")
        pair = shots["active"].crop((b_rect[0], b_rect[1], f_rect[0] + f_rect[2], b_rect[1] + b_rect[3]))
        lefts, rights = (sorted({x for y in range(3) for x in range(pair.width)
                                 if near(pair.getpixel((x, y)), colour, 3)}) for colour in (CAP_LEFT, CAP_RIGHT))
        expect(len(lefts) == 6 and len(rights) == 6 and lefts[-1] < rights[0],
               f"back/forward caps left={lefts} right={rights} want 6 each at outer ends only")
        sep_px = count_near(pair, TOOL_SEP)
        expect(sep_px >= 15, f"back/forward divider pixels={sep_px} want>=15")
        # adjacent menu tool button + plain button: zero inner divider before arrow, divider between items
        sm_rect, sr_rect = frames["seg-menu-box"], frames["seg-run"]
        expect(sm_rect[0] + sm_rect[2] == sr_rect[0],
               f"menu+run gap={sr_rect[0] - (sm_rect[0] + sm_rect[2])} want=0")
        inner_sep = count_near(part("active", "seg-menu-box").crop((0, 0, sm_rect[2] - 2, sm_rect[3])), TOOL_SEP)
        expect(inner_sep == 0, f"joined menu tool button inner divider pixels={inner_sep} want=0")
        pair2 = shots["active"].crop((sm_rect[0], sm_rect[1], sr_rect[0] + sr_rect[2], sm_rect[1] + sm_rect[3]))
        expect(count_near(pair2, TOOL_SEP) >= 15, f"menu+run divider pixels={count_near(pair2, TOOL_SEP)} want>=15")
    if "labelled" in frames:
        # 8 px from the button's drawn right edge to the label's last column, same as icon buttons
        drawn = colour_box(part("active", "labelled"), TOOL)
        ink_box = colour_box(part("active", "labelled"), LABEL)
        right_pad = (drawn[2] - ink_box[2]) if drawn and ink_box else 0
        expect(right_pad >= 8, f"labelled tool button right_pad={right_pad} want>=8")
        # the label takes the middle of its top and bottom colours, over its light line, both per window state
        for shot, ink, line in (("active", LABEL, LABEL_LINE), ("backdrop", LABEL_ASLEEP, LABEL_LINE_ASLEEP)):
            inked, lined = shown(shot, "labelled", ink), shown(shot, "labelled", line)
            # the glyphs cover most of their own line
            expect(inked > 30 and lined > 8, f"tool bar label in {shot} window ink={inked} want>30 line={lined} want>8")
    if "hb3-add" in frames:
        for name in ("hb3-add", "hb3-filter"):
            drawn = colour_box(part("active", name), TOOL)
            w, h = (drawn[2] - drawn[0] + 1, drawn[3] - drawn[1] + 1) if drawn else (0, 0)
            expect((w, h) == (32, 23), f"gtk3 headerbar {name} drawn={w}x{h} want=32x23")
            img = part("active", name)
            expect(shown("active", name, CAP_LEFT) >= 6 and shown("active", name, CAP_RIGHT) >= 6,
                   f"gtk3 headerbar {name} missing standalone outer caps")
        hb_view = frames["hb3-view"]
        hb_menu = frames["hb3-menu"]
        expect(hb_view[0] + hb_view[2] == hb_menu[0],
               f"gtk3 headerbar linked gap={hb_menu[0] - (hb_view[0] + hb_view[2])} want=0")
        menu_drawn = colour_box(part("active", "hb3-menu"), TOOL)
        mw = (menu_drawn[2] - menu_drawn[0] + 1) if menu_drawn else 0
        mh = (menu_drawn[3] - menu_drawn[1] + 1) if menu_drawn else 0
        expect(mh == 23 and mw <= 20, f"gtk3 headerbar split arrow drawn={mw}x{mh} want<=20x23")
        linked_img = part("active", "hb3-linked")
        lefts, rights = (sorted({x for y in range(linked_img.height) for x in range(linked_img.width)
                                 if near(linked_img.getpixel((x, y)), colour, 3)}) for colour in (CAP_LEFT, CAP_RIGHT))
        expect(len(lefts) == 6 and len(rights) == 6 and lefts[-1] < rights[0],
               f"gtk3 headerbar linked caps left={lefts} right={rights} want 6 each at outer ends only")
        sep_px = shown("active", "hb3-linked", TOOL_SEP)
        expect(sep_px >= 15, f"gtk3 headerbar linked divider pixels={sep_px} want>=15")
    if "hbar-btn" in frames:
        expect(frames["btn4"][3] == 22, f"gtk4 button beside flat height={frames['btn4'][3]} want=22")
        expect(frames["drop4"][3] == 22, f"gtk4 dropdown height={frames['drop4'][3]} want=22")
        hb_drawn = colour_box(part("active", "hbar-btn"), TOOL)
        hb_w, hb_h = (hb_drawn[2] - hb_drawn[0] + 1, hb_drawn[3] - hb_drawn[1] + 1) if hb_drawn else (0, 0)
        expect((hb_w, hb_h) == (32, 23), f"gtk4 headerbar tool button drawn={hb_w}x{hb_h} want=32x23")
    return failures


def count_near(image, colour):
    return sum(near(image.getpixel((x, y)), colour, 6) for y in range(image.height) for x in range(image.width))


@contextlib.contextmanager
def private_display():
    reader, writer = os.pipe()
    server = subprocess.Popen(["Xvfb", "-displayfd", str(writer), "-screen", "0", "1280x1200x24", "-nolisten", "tcp"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(writer,),
                              start_new_session=True)
    os.close(writer)
    try:
        with os.fdopen(reader) as answer:
            number = answer.readline().strip()
        if not number.isdigit():
            raise RuntimeError("no private X display came up")
        yield f":{number}"
    finally:
        server.terminate()
        server.wait(timeout=5)


def private_environment(root, name, output):
    home = root / f"home-{name}"
    runtime = home / "runtime"
    runtime.mkdir(parents=True, mode=0o700)
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("WAYLAND", "GTK", "XDG_"))}
    environment.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"),
                       XDG_CACHE_HOME=str(home / "cache"), XDG_RUNTIME_DIR=str(runtime), PYTHONPATH=str(root),
                       GDK_BACKEND="x11", GSK_RENDERER="cairo", GTK_A11Y="none",
                       NO_AT_BRIDGE="1", PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1",
                       GTK_THEME="DesktopTheme", XDG_DATA_DIRS=f"{output / 'share'}:/usr/share")
    gtk_module = os.environ.get("GTK_MODULE")
    if gtk_module:
        environment["GTK3_MODULES"] = gtk_module
        environment["MAVERNIX_GLOBAL_MENU"] = "0"
    return environment


def make_app_theme(root, name, write):
    theme, output = root / f"{name}-theme", root / f"{name}-app-theme"
    write(theme)
    made = subprocess.run([sys.executable, str(SESSION_SOURCE_DIR / "make_app_theme.py"), str(theme), str(output)],
                          env=private_environment(root, f"{name}-maker", output), capture_output=True, text=True,
                          timeout=60)
    if made.returncode != 0:
        raise RuntimeError(f"{name} make_app_theme exit={made.returncode} {made.stderr.strip()[-400:]}")
    return output


def run_controls(root, output, version, scale):
    where = f"gtk={version} scale={scale}"
    folder = root / f"gtk{version}-{scale}x"
    folder.mkdir()
    environment = private_environment(root, folder.name, output)
    with private_display() as display:
        drawn = subprocess.run([sys.executable, __file__, "--render", version, str(scale), str(folder)],
                               env={**environment, "DISPLAY": display, "GDK_SCALE": str(scale)}, capture_output=True,
                               text=True, timeout=60)
    errors = drawn.stderr.count("Theme parsing error")
    # a negative margin the theme leaves on a node makes gtk 4 warn on every layout
    sizes = drawn.stderr.count("sizes must be >= 0")
    if drawn.returncode != 0 or errors or sizes:
        return [f"{where} render exit={drawn.returncode} parse_errors={errors} size_warnings={sizes}"
                f" {drawn.stderr[-400:]}"]
    failures = []
    for name, check in (("button", check_button), ("progress", check_progress), ("slider", check_slider),
                        ("check", check_box)):
        image = Image.open(folder / f"{name}.png").convert("RGBA")
        found = check(image, scale)
        # stock dims a label in an inactive window, which is text and not the picture
        box = colour_box(image, BOX) if name == "check" else None
        for state in ("hover", "backdrop"):
            if (name, state) != ("progress", "hover"):
                other = Image.open(folder / f"{name}-{state}.png").convert("RGBA")
                found += check_same(image, other, state, box)
        failures += [f"{where} control={name} {line}" for line in found]
        print(f"[gtk-controls] {where} control={name} result={'fail' if found else 'pass'}", flush=True)
    return failures


def run_states(root, output, version):
    """The states the theme draws on its own: selection, focus, inactive window, motion."""
    where = f"gtk={version} states"
    folder = root / f"states-gtk{version}"
    folder.mkdir()
    environment = private_environment(root, folder.name, output)
    with private_display() as display:
        drawn = subprocess.run([sys.executable, __file__, "--states", version, str(folder)],
                               env={**environment, "DISPLAY": display, "XDG_CONFIG_DIRS": str(output / "xdg")},
                               capture_output=True, text=True, timeout=90)
    errors = drawn.stderr.count("Theme parsing error")
    if drawn.returncode != 0 or errors:
        return [f"{where} render exit={drawn.returncode} parse_errors={errors} {drawn.stderr[-400:]}"]
    found = check_states(folder)
    print(f"[gtk-controls] {where} result={'fail' if found else 'pass'}", flush=True)
    return [f"{where} {line}" for line in found]


def run(root):
    paths = (SESSION_SOURCE_DIR / "paths.py.in").read_text().replace("@DATA_DIR@", str(root / "data"))
    (root / "paths.py").write_text(paths.replace("@LIBRARY_DIR@", "/nowhere").replace("@QT_PLUGIN_DIR@", "/nowhere"))
    # each draws on a display of its own, so one's pointer and focus never reach another
    with ThreadPoolExecutor() as pool:
        controls = pool.submit(make_app_theme, root, "controls", write_theme)
        states = pool.submit(make_app_theme, root, "states", write_states_theme)
        jobs = [pool.submit(run_states, root, states.result(), version) for version in ("3", "4")]
        jobs += [pool.submit(run_controls, root, controls.result(), version, scale)
                 for version in ("3", "4") for scale in (1, 2)]
        return [line for job in jobs for line in job.result()]


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="mavernix-gtk-controls-") as folder:
        try:
            failures = run(Path(folder))
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            failures = [f"{type(error).__name__} {error}"]
    for line in failures:
        print(f"[gtk-controls] FAIL {line}", flush=True)
    print(f"[gtk-controls] result={'fail' if failures else 'pass'} failures={len(failures)}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--states"]:
        render_states(sys.argv[2], Path(sys.argv[3]))
    elif sys.argv[1:2] == ["--render"]:
        render(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]))
    elif sys.argv[1:2] == ["--grab"]:
        grab(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
    else:
        main()
