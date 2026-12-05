"""Real GTK 3 and GTK 4 draw the generated control pictures as the theme drew them.

Needs Xvfb and python-gobject with GTK 3 and 4. SESSION_SOURCE_DIR names src/session.
"""

import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

SESSION_SOURCE_DIR = Path(os.environ.get("SESSION_SOURCE_DIR", Path(__file__).resolve().parent.parent / "src/session"))
OUTLINE = (20, 20, 20, 255)
FILL = (0, 200, 0, 255)
KNOB = (220, 0, 0, 255)
BOX = (255, 140, 0, 255)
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
        Image.new("RGBA", (20 * density, 6 * density), (120, 120, 120, 255)).save(pictures / f"groove{suffix}.png")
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
    return [] if abs(drawn - want) <= want // 10 else [f"slider knob pixels={drawn} want={want}"]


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


def run(root, display):
    theme, output = root / "theme", root / "app-theme"
    write_theme(theme)
    paths = (SESSION_SOURCE_DIR / "paths.py.in").read_text().replace("@DATA_DIR@", str(root / "data"))
    (root / "paths.py").write_text(paths.replace("@LIBRARY_DIR@", "/nowhere").replace("@QT_PLUGIN_DIR@", "/nowhere"))
    home = root / "home"
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("WAYLAND", "GTK", "XDG_"))}
    environment.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"),
                       XDG_CACHE_HOME=str(home / "cache"), XDG_RUNTIME_DIR=str(root), PYTHONPATH=str(root),
                       DISPLAY=display, GDK_BACKEND="x11", GSK_RENDERER="cairo", GTK_A11Y="none",
                       NO_AT_BRIDGE="1", PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1",
                       GTK_THEME="DesktopTheme", XDG_DATA_DIRS=f"{output / 'share'}:/usr/share")
    made = subprocess.run([sys.executable, str(SESSION_SOURCE_DIR / "make_app_theme.py"), str(theme), str(output)],
                          env=environment, capture_output=True, text=True, timeout=60)
    if made.returncode != 0:
        return [f"make_app_theme exit={made.returncode} {made.stderr.strip()[-400:]}"]
    failures = []
    for version in ("3", "4"):
        for scale in (1, 2):
            folder = root / f"gtk{version}-{scale}x"
            folder.mkdir()
            drawn = subprocess.run([sys.executable, __file__, "--render", version, str(scale), str(folder)],
                                   env={**environment, "GDK_SCALE": str(scale)}, capture_output=True, text=True,
                                   timeout=60)
            errors = drawn.stderr.count("Theme parsing error")
            # a negative margin the theme leaves on a node makes gtk 4 warn on every layout
            sizes = drawn.stderr.count("sizes must be >= 0")
            where = f"gtk={version} scale={scale}"
            if drawn.returncode != 0 or errors or sizes:
                failures.append(f"{where} render exit={drawn.returncode} parse_errors={errors} size_warnings={sizes}"
                                f" {drawn.stderr[-400:]}")
                continue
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


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    reader, writer = os.pipe()
    server = subprocess.Popen(["Xvfb", "-displayfd", str(writer), "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(writer,),
                              start_new_session=True)
    os.close(writer)
    try:
        with os.fdopen(reader) as answer:
            number = answer.readline().strip()
        if not number.isdigit():
            sys.exit("[gtk-controls] refused: no private X display came up")
        with tempfile.TemporaryDirectory(prefix="mavernix-gtk-controls-") as folder:
            failures = run(Path(folder), f":{number}")
    finally:
        server.terminate()
        server.wait(timeout=5)
    for line in failures:
        print(f"[gtk-controls] FAIL {line}", flush=True)
    print(f"[gtk-controls] result={'fail' if failures else 'pass'} failures={len(failures)}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--render"]:
        render(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]))
    elif sys.argv[1:2] == ["--grab"]:
        grab(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
    else:
        main()
