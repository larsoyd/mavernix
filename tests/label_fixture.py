# a gtk3 window of tool bar labels for the smooth label test
# usage: label_fixture.py, then commands on stdin, one json line back for each
import json
import os
import sys
import threading

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

GROUND = "#d0d0d0"
# every label in a tool button asks for smooth text, its class picks the colours
CSS = f"""
* {{ font: 13px "DejaVu Sans"; text-shadow: none; box-shadow: none; transition: none;
    border: none; border-image: none; background-image: none; background-color: {GROUND};
    padding: 0; margin: 0; outline-style: none; }}
toolbar toolbutton > button {{ padding: 6px 8px; }}
label {{ color: #000000; }}
toolbar toolbutton > button label {{ -GtkLabel-mavernix-smooth: 1;
    border-top-color: #000000; border-bottom-color: #000000; outline-color: transparent; }}
toolbar toolbutton.thin > button label {{ -GtkLabel-mavernix-smooth: 2; }}
toolbar toolbutton.grad > button label {{ border-top-color: #ff0000; border-bottom-color: #0000ff;
    outline-color: #00ff00; }}
toolbar toolbutton.shade > button label {{ border-top-color: transparent; border-bottom-color: transparent;
    outline-color: #000000; }}
button.marked label {{ -GtkLabel-mavernix-smooth: 1; border-top-color: #ff0000; border-bottom-color: #0000ff;
    outline-color: #00ff00; }}
toolbar toolbutton.back > button label {{ background-color: #c0c0ff; }}
toolbar toolbutton > button:disabled label {{ border-top-color: #808080; border-bottom-color: #808080; }}
toolbar toolbutton.flat > button:backdrop label {{ border-top-color: #0000ff; border-bottom-color: #0000ff; }}
"""


def say(**fields):
    print(json.dumps(fields), flush=True)


def main():
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-xft-antialias", 1)
    settings.set_property("gtk-xft-rgba", "none")
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_USER)

    window = Gtk.Window(title="labels")
    window.set_decorated(False)
    window.set_default_size(1000, 160)
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.add(column)
    bar = Gtk.Toolbar()
    bar.set_style(Gtk.ToolbarStyle.TEXT)
    bar.set_show_arrow(False)
    column.pack_start(bar, False, False, 0)
    labels = {}

    def tool(name, look, label):
        item = Gtk.ToolButton()
        item.get_style_context().add_class(look)
        item.set_label_widget(label)
        bar.insert(item, -1)
        labels[name] = label
        return item

    for name in ("flat", "thin", "shade", "grad", "back"):
        tool(name, name, Gtk.Label(label="HOLE"))
    tool("off", "flat", Gtk.Label(label="HOLE")).set_sensitive(False)
    # labels the smooth path must leave to the toolkit, in the look that would show if it did not
    coloured = Gtk.Label()
    coloured.set_markup('HO<span foreground="#c00000">LE</span>')
    tool("colour", "grad", coloured)
    tool("lines", "grad", Gtk.Label(label="HO\nLE"))
    select = Gtk.Label(label="HOLE")
    select.set_selectable(True)
    tool("select", "grad", select)
    tool("empty", "grad", Gtk.Label())
    row = Gtk.Box(spacing=20)
    column.pack_start(row, False, False, 20)
    labels["outside"] = Gtk.Label(label="HOLE")
    row.pack_start(labels["outside"], False, False, 0)
    # a tool button turns its label upright again, so the turned one sits in a plain marked button
    labels["turned"] = Gtk.Label(label="HOLE")
    labels["turned"].set_angle(90)
    labels["faded"] = Gtk.Label(label="HOLE")
    labels["accel"] = Gtk.AccelLabel(label="HOLE")
    for name, opacity in (("turned", 1), ("faded", .5), ("accel", 1)):
        marked = Gtk.Button()
        marked.get_style_context().add_class("marked")
        marked.set_opacity(opacity)
        marked.add(labels[name])
        row.pack_start(marked, False, False, 0)
    window.show_all()

    def asks(label):
        try:
            return label.style_get_property("mavernix-smooth")
        except (TypeError, ValueError):
            return None

    def state():
        found = {}
        for name, label in labels.items():
            x, y = label.translate_coordinates(window, 0, 0)
            found[name] = dict(box=[x, y, label.get_allocated_width(), label.get_allocated_height()],
                               smooth=asks(label))
        return dict(labels=found, scale=window.get_scale_factor(),
                    size=[window.get_allocated_width(), window.get_allocated_height()])

    def paint(label, how):
        """the label drawn into a picture of the fixture's own at twice its size, as a program's snapshot is"""
        width, height = label.get_allocated_width(), label.get_allocated_height()
        picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2 * width, 2 * height)
        target = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None) if how == "recorded" else picture
        if how == "offset":
            picture.set_device_offset(5, 3)
        cr = cairo.Context(target)
        cr.set_source_rgb(*(int(GROUND[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        cr.paint()
        if how == "clipped":
            cr.rectangle(0, 0, width // 2, height)
            cr.clip()
        if how == "scaled":
            cr.scale(1.5, 1.5)
        label.draw(cr)
        if how == "recorded":
            replay = cairo.Context(picture)
            replay.set_source_surface(target, 0, 0)
            replay.paint()
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"], f"painted-{how}.png")
        picture.write_to_png(path)
        return path

    def command(line):
        words = line.split()
        if words[0] == "paint":
            say(picture=paint(labels[words[1]], words[2]))
            return False
        if words[0] == "backdrop":
            if words[1] == "on":
                window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
            else:
                window.unset_state_flags(Gtk.StateFlags.BACKDROP)
        elif words[0] == "redraw":
            labels[words[1]].queue_draw()
        elif words[0] == "half":
            place = labels[words[1]].get_allocation()
            labels[words[1]].queue_draw_area(place.x, place.y, place.width // 2, place.height)
        elif words[0] == "text":
            labels[words[1]].set_text(words[2])
        elif words[0] in ("hide", "show"):
            getattr(window, words[0])()
        elif words[0] == "close":
            Gtk.main_quit()
            return False
        say(**state())
        return False

    threading.Thread(target=lambda: [GLib.idle_add(command, l.strip()) for l in sys.stdin if l.strip()],
                     daemon=True).start()
    window.connect("map-event", lambda *_: say(**state()) and False)
    Gtk.main()


main()
