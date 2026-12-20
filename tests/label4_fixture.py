# a gtk4 window of button labels for the smooth label test
# usage: label4_fixture.py, then commands on stdin, one json line back for each
import json
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gsk", "4.0")
from gi.repository import GLib, Gsk, Gtk  # noqa: E402

GROUND = "#d0d0d0"
# the window's own padding puts it off the surface's corner, by half a pixel on a screen scaled by 1.5
PAD = (3, 5)


def marks(top, bottom):
    """the two faint text shadows a theme hands a label's top and bottom colours in"""
    return f"0 0 rgba({top}, 0.004), 0 0 rgba({bottom}, 0.004)"


# every label in a marked button asks for smooth text, its class picks the colours
CSS = f"""
* {{ font: 13px "DejaVu Sans"; text-shadow: none; box-shadow: none; transition: none;
    border: none; border-image: none; background-image: none; background-color: {GROUND};
    padding: 0; margin: 0; outline-style: none; min-width: 0; min-height: 0; }}
window {{ padding: {PAD[1]}px {PAD[0]}px; }}
button {{ padding: 6px 8px; }}
label {{ color: #000000; }}
.marked label, .loose {{ text-shadow: {marks("0,0,0", "0,0,0")}; }}
.marked.grad label {{ text-shadow: 0 1px #00ff00, {marks("255,0,0", "0,0,255")}; }}
.marked.shade label {{ color: rgba(0,0,0,0.004); text-shadow: 0 1px #000000, {marks("0,0,0", "0,0,0")}; }}
.marked.deep label {{ color: rgba(0,0,0,0.004); text-shadow: 0 3px #000000, {marks("0,0,0", "0,0,0")}; }}
.marked.back label {{ background-color: #c0c0ff; }}
.marked:disabled label {{ color: #808080; text-shadow: {marks("128,128,128", "128,128,128")}; }}
.marked.flat:backdrop label {{ color: #0000ff; text-shadow: {marks("0,0,255", "0,0,255")}; }}
.marked.fade {{ background-color: #404040; transition: background-color 400ms linear; }}
.marked.fade:checked {{ background-color: {GROUND}; }}
.marked.fade label, .marked.tall label {{ background-color: transparent; }}
.marked.tall {{ padding: 0 8px 10px 8px; border: 2px solid transparent; }}
.marked.split {{ background-image: linear-gradient(to bottom, #ffffff 8px, {GROUND} 8px); }}
.marked.white {{ background-color: #ffffff; }}
.marked.shifted label {{ text-shadow: 1px 0 rgba(255,0,0,0.004), 0 0 rgba(0,0,255,0.004); }}
.marked.strong label {{ text-shadow: 0 0 rgba(255,0,0,0.5), 0 0 rgba(0,0,255,0.004); }}
.marked.aside label {{ text-shadow: 1px 1px #00ff00, {marks("255,0,0", "0,0,255")}; }}
"""


def say(**fields):
    print(json.dumps(fields), flush=True)


def main():
    Gtk.init()
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    window = Gtk.Window(title="labels")
    Gtk.StyleContext.add_provider_for_display(window.get_display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    # the toolkit's own frame stays, as its shadow moves the window inside its surface
    window.set_default_size(1000, 160)
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.set_child(column)
    bar = Gtk.Box()
    column.append(bar)
    labels = {}

    def button(name, look, label, row=bar):
        made = Gtk.Button(child=label, halign=Gtk.Align.START, valign=Gtk.Align.START)
        for part in look.split():
            made.add_css_class(part)
        if row:
            row.append(made)
        labels[name] = label
        return made

    for name in ("flat", "shade", "grad", "back"):
        button(name, f"marked {name}", Gtk.Label(label="HOLE"))
    button("off", "marked flat", Gtk.Label(label="HOLE")).set_sensitive(False)
    # labels the smooth path must leave to the toolkit, in the look that would show if it did not
    coloured = Gtk.Label()
    coloured.set_markup('HO<span foreground="#c00000">LE</span>')
    button("colour", "marked grad", coloured)
    button("lines", "marked grad", Gtk.Label(label="HO\nLE"))
    button("select", "marked grad", Gtk.Label(label="HOLE", selectable=True))
    # one ground fades to the other's when checked, with letters that never change
    button("fade", "marked grad fade", Gtk.Label(label="HOLE"))
    button("twin", "marked grad fade", Gtk.Label(label="HOLE")).set_state_flags(Gtk.StateFlags.CHECKED, False)
    row = Gtk.Box(spacing=20, margin_top=20)
    column.append(row)
    # a ground that changes part way down the label, with one of each kind to compare its rows with
    for name in ("split", "white", "plain"):
        button(name, f"marked tall {name}", Gtk.Label(label="HOLE"), row)
    # shadows that are almost a mark
    for name in ("shifted", "strong", "aside"):
        button(name, f"marked {name}", Gtk.Label(label="HOLE"), row)
    button("low", "marked flat", Gtk.Label(label="gypq"), row)
    button("lowshade", "marked shade", Gtk.Label(label="gypq"), row)
    button("deep", "marked deep", Gtk.Label(label="gypq"), row)
    labels["outside"] = Gtk.Label(label="HOLE")
    row.append(labels["outside"])
    button("faded", "marked grad", Gtk.Label(label="HOLE"), row).set_opacity(.5)
    grown = Gtk.Fixed()
    row.append(grown)
    scaled = button("scaled", "marked grad", Gtk.Label(label="HOLE"), None)
    grown.put(scaled, 0, 0)
    grown.set_child_transform(scaled, Gsk.Transform().scale(1.5, 1.5))

    def state():
        found = {}
        for name, label in labels.items():
            _, box = label.compute_bounds(window)
            found[name] = dict(box=[round(box.get_x()) + PAD[0], round(box.get_y()) + PAD[1], round(box.get_width()),
                                    round(box.get_height())])
        return dict(labels=found, scale=window.get_scale_factor(), drawn_scale=window.get_surface().get_scale(),
                    renderer=type(window.get_renderer()).__name__)

    def command(line):
        words = line.split()
        if words[0] == "backdrop":
            if words[1] == "on":
                window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
            else:
                window.unset_state_flags(Gtk.StateFlags.BACKDROP)
        elif words[0] == "redraw":
            labels[words[1]].queue_draw()
        elif words[0] == "check":
            labels[words[1]].get_parent().set_state_flags(Gtk.StateFlags.CHECKED, False)
        elif words[0] == "class":
            labels[words[1]].get_parent().add_css_class(words[2])
        elif words[0] == "loose":
            Gtk.Label.do_snapshot(Gtk.Label(label="HOLE", css_classes=["loose"]), Gtk.Snapshot())
        elif words[0] == "text":
            labels[words[1]].set_text(words[2])
        elif words[0] == "close":
            loop.quit()
            return False
        say(**state())
        return False

    loop = GLib.MainLoop()
    threading.Thread(target=lambda: [GLib.idle_add(command, l.strip()) for l in sys.stdin if l.strip()],
                     daemon=True).start()
    window.connect("map", lambda *_: GLib.idle_add(lambda: say(**state()) and False))
    window.present()
    loop.run()


if __name__ == "__main__":
    main()
