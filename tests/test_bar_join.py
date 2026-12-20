# a title bar at a scale between whole steps keeps its lowest line, nothing shows through
# usage: test_bar_join.py FRAME_CLIENT DECORATION_PLUGIN_DIR
import io
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from test_frame_protocol import Client
from wayfire_session import rerun_private, wayfire

here = Path(__file__).resolve().parent
SCALE, SCREEN, CLIENT = 0.75, (960, 540), (128, 128, 128)
failures = []


def lined_theme(folder):
    """the plain theme with a bar that ends between pixels at this scale, over see-through lines"""
    theme = Path(folder) / "theme"
    shutil.copytree(here.parent / "data/themes/plain", theme)
    toml = theme / "theme.toml"
    text = toml.read_text()
    for old, new in (('[window.titlebar]\nheight = 28\n', '[window.titlebar]\nheight = 22\n'),
                     ('separator           = ["#b8b8b8"]\n', 'separator           = ["#00000066"]\n'),
                     ('separator_inactive  = ["#d4d4d4"]\n', 'separator_inactive  = ["#00000040"]\n')):
        if text.count(old) != 1:
            raise SystemExit(f"refused: plain theme has no line {old.strip()!r}")
        text = text.replace(old, new)
    toml.write_text(text)
    return theme


def screen():
    shot = subprocess.run(["grim", "-s", str(SCALE), "-t", "png", "-"], capture_output=True, timeout=10)
    if shot.returncode:
        raise AssertionError(f"grim failed {shot.stderr.decode().strip()}")
    from PIL import Image
    picture = Image.open(io.BytesIO(shot.stdout)).convert("RGB")
    if picture.size != SCREEN:
        raise AssertionError(f"shot is {picture.size}, not the screen's pixels {SCREEN}")
    return picture


def check(compositor, title, state):
    view = compositor.views([title])[title]
    for step in range(4):
        x, y = 100 + step, 100 + step
        g = view["geometry"]
        compositor.call("stipc/layout_views", views=[dict(id=view["id"], x=x, y=y, width=g["width"], height=g["height"])])
        time.sleep(.5)
        picture = screen()
        column, top = int((x + g["width"] * .8) * SCALE), int(y * SCALE)
        rows = [picture.getpixel((column, row)) for row in range(top, top + 40)]
        if CLIENT not in rows:
            raise AssertionError(f"no window under the bar at {x},{y} column={column} rows={rows[:24]}")
        bar = rows[:rows.index(CLIENT)]
        blue = max(b - r for r, _, b in bar)
        line = sum(bar[-2]) - sum(bar[-1])
        ok = len(bar) in (17, 18) and blue <= 6 and line >= 60
        print(f"[join] state={state} place={x},{y} rows={len(bar)} background_showing={blue} "
              f"line_darker_by={line} last={bar[-1]} {'ok' if ok else 'FAIL'}", flush=True)
        if not ok:
            failures.append(f"{state} bar at {x},{y}: rows={len(bar)} background_showing={blue} line_darker_by={line}")


def session():
    theme = lined_theme(os.environ["XDG_RUNTIME_DIR"])
    ini = ("[core]\nplugins = ipc ipc-rules stipc themed-decoration\nxwayland = false\n"
           "preferred_decoration_mode = server\nbackground_color = 0.0 0.0 1.0 1.0\n"
           f"[themed-decoration]\ntheme = {theme}\n"
           f"[output:HEADLESS-1]\nmode = {SCREEN[0]}x{SCREEN[1]}@60000\nscale = {SCALE}\n"
           "[workarounds]\nuse_native_buffer_size = true\n")
    clients = []
    try:
        with wayfire(ini, failures) as compositor:
            try:
                clients.append(Client("join-a"))
                if not compositor.wait_views(["join-a"]):
                    raise AssertionError("no mapped window join-a")
                check(compositor, "join-a", "active")
                clients.append(Client("join-b"))
                views = compositor.wait_views(["join-a", "join-b"])
                if not views or views["join-a"].get("activated"):
                    raise AssertionError(f"join-a kept the focus: {views and views['join-a'].get('activated')}")
                other = views["join-b"]
                compositor.call("stipc/layout_views", views=[dict(id=other["id"], x=700, y=400,
                                                                  width=other["geometry"]["width"],
                                                                  height=other["geometry"]["height"])])
                check(compositor, "join-a", "inactive")
            finally:
                for client in clients:
                    client.close()
            if compositor.process.poll() is not None:
                failures.append(f"compositor died exit={compositor.process.returncode}")
    except (AssertionError, OSError, RuntimeError) as error:
        failures.append(f"{type(error).__name__}: {error}")
    print(f"[join] result failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[join] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    rerun_private(__file__, sys.argv[1:3], 60,
                  dict(FRAME_CLIENT=str(Path(sys.argv[1]).resolve()), WAYFIRE_PLUGIN_PATH=str(Path(sys.argv[2]).resolve()),
                       WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata")))
