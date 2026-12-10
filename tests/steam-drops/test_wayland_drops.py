"""Drops from a Wayland program onto Steam-like X11 windows under Xwayland, on two screens at scales 1 and 0.75.

test_wayland_drops.py LIBRARY SDL_PARENT XDND_VIEW
"""

import json
import os
import re
import resource
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from drops import Run, fingerprint, view_drops

LIBRARY, SDL_PARENT, VIEW = (str(Path(a).resolve()) for a in sys.argv[1:4])
HERE = Path(__file__).resolve().parent
UNICODE_NAME = "blåbær ünïcode 日本 #1.png"
CONFIG = """[core]
plugins = ipc ipc-rules stipc move place
xwayland = true

[workarounds]
force_xwayland_scaling = true

[output:HEADLESS-1]
mode = 1920x1080@60000
position = 0,0
scale = 1.0

[output:HEADLESS-2]
mode = 1920x1080@60000
position = 1920,0
scale = 0.75
"""


class Compositor:
    def __init__(self, path):
        self.ipc = socket.socket(socket.AF_UNIX)
        self.ipc.settimeout(5)
        self.ipc.connect(path)

    def call(self, method, **data):
        payload = json.dumps(dict(method=method, data=data)).encode()
        self.ipc.sendall(struct.pack("<I", len(payload)) + payload)
        size = struct.unpack("<I", self.read(4))[0]
        return json.loads(self.read(size))

    def read(self, size):
        data = b""
        while len(data) < size:
            part = self.ipc.recv(size - len(data))
            if not part:
                raise AssertionError("[steam-drops-test] compositor disconnected")
            data += part
        return data

    def window(self, title, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for found in self.call("window-rules/list-views"):
                if found.get("title") == title and found.get("mapped", True):
                    return found
            time.sleep(.1)
        raise AssertionError(f"[steam-drops-test] no window titled {title}")

    def place(self, title, output, x, y, width, height):
        """Puts a window on a named screen, in that screen's own units, and gives back its box in the whole layout."""
        found = self.window(title)
        origin = {o["name"]: o["geometry"] for o in self.call("window-rules/list-outputs")}[output]
        self.call("stipc/layout_views", views=[dict(id=found["id"], output=output, x=x, y=y, width=width, height=height)])
        end = time.monotonic() + 5
        while time.monotonic() < end:
            now = self.window(title)
            box = now["geometry"]
            if now["output-name"] == output and (box["x"], box["y"]) == (x, y):
                return dict(box, x=origin["x"] + x, y=origin["y"] + y)
            time.sleep(.1)
        raise AssertionError(f"[steam-drops-test] {title} stays at {box} on {now['output-name']} instead of {x},{y} on {output}")

    def pointer(self, x, y):
        self.call("stipc/move_cursor", x=x, y=y)

    def button(self, mode):
        self.call("stipc/feed_button", mode=mode, combo="BTN_LEFT")


def x_geometry(run, window):
    out = subprocess.run(["xdotool", "getwindowgeometry", "--shell", str(window)], env=run.env,
                         capture_output=True, text=True, timeout=10, check=True).stdout
    values = dict(line.split("=", 1) for line in out.split())
    return int(values["WIDTH"]), int(values["HEIGHT"]), int(values["X"]), int(values["Y"])


def root_size(run):
    out = subprocess.run(["xrandr"], env=run.env, capture_output=True, text=True, timeout=10).stdout
    return re.findall(r"current \d+ x \d+|\S+ connected \S+", out)


def scenario(run, wf, files, real_files):
    helper = run.folder / "helper" / "steamwebhelper"
    helper.parent.mkdir()
    helper.write_bytes(Path(SDL_PARENT).read_bytes())
    helper.chmod(0o755)
    tops = {}
    for name, preload in (("sdl-a", True), ("sdl-b", True), ("sdl-plain", False)):
        env = dict(SDL_VIDEO_DRIVER="x11")
        if preload:
            env.update(LD_PRELOAD=LIBRARY, MAVERNIX_STEAM_DROPS_LOG="1")
        run.start(name, [str(helper), "600", name], **env)
        if not run.wait_count(name, r"window=0x", 1, 20):
            raise AssertionError(f"[steam-drops-test] {name} never showed a window\n{run.text(name)}")
        tops[name] = int(re.search(r"window=(0x[0-9a-f]+)", run.text(name)).group(1), 16)
        view = "view-" + name[4:]
        run.start(view, [VIEW, hex(tops[name]), "20", "20", "600", "440", "move"])
        if not run.wait_count(view, r"\[view\] ready", 1, 10):
            raise AssertionError(f"[steam-drops-test] {view} never got ready\n{run.text(view)}")
    run.start("source", [sys.executable, str(HERE / "gtk_source.py"), "600", *files], GDK_BACKEND="wayland",
              DISPLAY="")

    # a on the 0.75 screen, b and the source on the 1.0 screen, the control beside a
    boxes = {"sdl-a": wf.place("sdl-a", "HEADLESS-2", 80, 100, 640, 480),
             "sdl-b": wf.place("sdl-b", "HEADLESS-1", 100, 100, 640, 480),
             "sdl-plain": wf.place("sdl-plain", "HEADLESS-2", 80, 700, 640, 480)}
    origin = wf.place("gtk-source", "HEADLESS-1", 1200, 700, 300, 200)
    start = (origin["x"] + 150, origin["y"] + 100)

    def inside(name, px=320, py=260):
        """A point inside the view, from x11 pixels to layout units, since a scaled screen shrinks xwayland windows."""
        box, (width, height, _, _) = boxes[name], x_geometry(run, tops[name])
        return round(box["x"] + px * box["width"] / width), round(box["y"] + py * box["height"] / height)

    on_screen = {o["name"]: o["geometry"] for o in wf.call("window-rules/list-outputs")}["HEADLESS-2"]
    run.check("a-on-the-0.75-screen", on_screen["x"] <= boxes["sdl-a"]["x"] < on_screen["x"] + on_screen["width"],
              f"a={boxes['sdl-a']} screen={on_screen} a_x11={x_geometry(run, tops['sdl-a'])} root={root_size(run)}")

    def drag(points):
        ends = run.count("source", r"drag end")
        wf.pointer(*start)
        time.sleep(.3)
        wf.button("press")
        time.sleep(.2)
        at = start
        for point in points:
            for i in range(1, 21):
                wf.pointer(at[0] + (point[0] - at[0]) * i // 20, at[1] + (point[1] - at[1]) * i // 20)
                time.sleep(.02)
            for i in range(4):
                wf.pointer(point[0] + i, point[1])
                time.sleep(.06)
            at = point
        wf.button("release")
        ended = run.wait_count("source", r"drag end", ends + 1, 15)
        run.settle()
        return ended

    names = "|".join(Path(f).name for f in files)
    before = {f: fingerprint(f) for f in real_files}
    for case, target in (("across-screens-to-0.75", "sdl-a"), ("same-screen-at-1", "sdl-b")):
        view = "view-" + target[4:]
        seen = len(view_drops(run, view))
        drag([inside(target)])
        got = view_drops(run, view)
        run.check(case, len(got) == seen + 1 and got[-1] == (str(len(files)), names),
                  f"got={got[-1] if got else None} at={inside(target)}")

    seen_a, seen_b, leaves_b = len(view_drops(run, "view-a")), len(view_drops(run, "view-b")), run.count("view-b", r"\[view\] leave")
    drag([inside("sdl-b"), inside("sdl-a")])
    run.check("between-screens", len(view_drops(run, "view-a")) == seen_a + 1 and len(view_drops(run, "view-b")) == seen_b
              and run.count("view-b", r"\[view\] leave") == leaves_b + 1,
              f"a={len(view_drops(run, 'view-a')) - seen_a} b={len(view_drops(run, 'view-b')) - seen_b}")

    sdl_files = run.count("sdl-plain", r"drop=file")
    drag([inside("sdl-plain")])
    run.check("control-plain", not view_drops(run, "view-plain") and run.count("sdl-plain", r"drop=file") > sdl_files,
              f"view_drops={len(view_drops(run, 'view-plain'))} sdl_files={run.count('sdl-plain', r'drop=file') - sdl_files}")

    seen, leaves, sdl_files = len(view_drops(run, "view-a")), run.count("view-a", r"\[view\] leave"), run.count("sdl-a", r"drop=file")
    drag([inside("sdl-a"), start])
    run.check("leave-back-to-source", len(view_drops(run, "view-a")) == seen and run.count("view-a", r"\[view\] leave") == leaves + 1
              and run.count("sdl-a", r"drop=file") == sdl_files,
              f"drops={len(view_drops(run, 'view-a')) - seen} leaves={run.count('view-a', r'.view. leave') - leaves}")

    seen = len(view_drops(run, "view-a"))
    for i in range(5):
        drag([(inside("sdl-a")[0] + 15 * i, inside("sdl-a")[1])])
    run.check("rapid", len(view_drops(run, "view-a")) == seen + 5, f"drops={len(view_drops(run, 'view-a')) - seen}")

    for name in ("sdl-a", "sdl-b"):
        begins, completes = run.count(name, r"drop=begin"), run.count(name, r"drop=complete")
        run.check(f"sdl-sessions-closed-{name[4:]}", begins == completes, f"begin={begins} complete={completes}")
    tree = subprocess.run(["xwininfo", "-root", "-children"], env=run.env, capture_output=True, text=True, timeout=10).stdout
    run.check("no-surrogate-left", '"mavernix-steam-drops"' not in tree)
    run.check("files-unchanged", all(fingerprint(f) == before[f] for f in real_files))


def session(folder):
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    config = runtime / "wayfire.ini"
    config.write_text(CONFIG)
    log = (runtime / "wayfire.log").open("w+")
    compositor = subprocess.Popen(["wayfire", "-c", str(config)], stdout=log, stderr=log, start_new_session=True)
    run = None
    try:
        end = time.monotonic() + 15
        while not (list(runtime.glob("wayland-[0-9]")) and Path(os.environ["_WAYFIRE_SOCKET"]).exists()):
            if compositor.poll() is not None or time.monotonic() > end:
                raise AssertionError(f"[steam-drops-test] compositor did not start, exit={compositor.poll()}")
            time.sleep(.05)
        os.environ["WAYLAND_DISPLAY"] = next(runtime.glob("wayland-[0-9]")).name
        wf = Compositor(os.environ["_WAYFIRE_SOCKET"])
        known = runtime / "xdisplay"
        wf.call("stipc/run", cmd=f"sh -c 'printf %s \"$DISPLAY\" > {known}'")
        end = time.monotonic() + 20
        while not (known.exists() and known.read_text()):
            if time.monotonic() > end:
                raise AssertionError("[steam-drops-test] xwayland never started")
            time.sleep(.1)
        env = dict(os.environ, DISPLAY=known.read_text())
        real = [Path(folder) / "plain.png", Path(folder) / UNICODE_NAME]
        for f in real:
            f.write_bytes(b"\x89PNG\r\n\x1a\n" + f.name.encode())
        # a 1920 pixel screen at 0.75 is 2560 units wide in the layout
        outputs = {o["name"]: (o["geometry"]["x"], o["geometry"]["width"]) for o in wf.call("window-rules/list-outputs")}
        run = Run(folder, env)
        run.check("two-screens", outputs == {"HEADLESS-1": (0, 1920), "HEADLESS-2": (1920, 2560)}, f"outputs={outputs}")
        scenario(run, wf, [str(f) for f in real], real)
    finally:
        if run:
            run.stop_all()
        if compositor.poll() is None:
            compositor.terminate()
            compositor.wait(5)
    return run.finish() if run else 1


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if "--session" in sys.argv:
        return session(os.environ["XDG_RUNTIME_DIR"])
    keep = os.environ.get("STEAM_DROPS_KEEP")
    with tempfile.TemporaryDirectory(prefix="mavernix-wl-drops-", dir=keep, delete=not keep) as folder:
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "LD_PRELOAD")
               and not k.endswith("_MODULES") and not k.startswith("QT_")}
        env.update(HOME=folder, XDG_RUNTIME_DIR=folder, XDG_CONFIG_HOME=f"{folder}/config", XDG_DATA_HOME=f"{folder}/data",
                   XDG_CACHE_HOME=f"{folder}/cache", XDG_STATE_HOME=f"{folder}/state", _WAYFIRE_SOCKET=f"{folder}/ipc",
                   WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_HEADLESS_OUTPUTS="2", WLR_LIBINPUT_NO_DEVICES="1",
                   PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1")
        bus = Path(folder) / "bus.conf"
        bus.write_text('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>'
                       '<policy context="default"><allow send_destination="*"/><allow receive_sender="*"/>'
                       '<allow own="*"/></policy></busconfig>')
        result = subprocess.run(["timeout", "--kill-after=5", "280", "dbus-run-session", f"--config-file={bus}", "--",
                                 sys.executable, __file__, *sys.argv[1:4], "--session"], env=env, timeout=300)
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
