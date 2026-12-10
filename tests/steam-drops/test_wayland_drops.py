"""Drops from a Wayland program onto Steam-like X11 windows under Xwayland, on two screens at scales 1 and 0.75.

test_wayland_drops.py LIBRARY SDL_PARENT XDND_VIEW
"""

import os
import re
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

from drops import Run, compositor, fingerprint, private_session, view_drops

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


def x_geometry(run, window):
    out = subprocess.run(["xdotool", "getwindowgeometry", "--shell", str(window)], env=run.env,
                         capture_output=True, text=True, timeout=10, check=True).stdout
    values = dict(line.split("=", 1) for line in out.split())
    return int(values["WIDTH"]), int(values["HEIGHT"]), int(values["X"]), int(values["Y"])


def root_size(run):
    out = subprocess.run(["xrandr"], env=run.env, capture_output=True, text=True, timeout=10).stdout
    return re.findall(r"current \d+ x \d+|\S+ connected \S+", out)


def chat(name):
    return f"{name} + 1 Chat"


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
        run.start(name, [str(helper), "600", chat(name)], **env)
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
    boxes = {"sdl-a": wf.place(chat("sdl-a"), "HEADLESS-2", 80, 100, 640, 480),
             "sdl-b": wf.place(chat("sdl-b"), "HEADLESS-1", 100, 100, 640, 480),
             "sdl-plain": wf.place(chat("sdl-plain"), "HEADLESS-2", 80, 700, 640, 480)}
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
        wf.drag(start, points)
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
    run = None
    with compositor(CONFIG) as (wf, display):
        try:
            real = [Path(folder) / "plain.png", Path(folder) / UNICODE_NAME]
            for f in real:
                f.write_bytes(b"\x89PNG\r\n\x1a\n" + f.name.encode())
            # a 1920 pixel screen at 0.75 is 2560 units wide in the layout
            outputs = {o["name"]: (o["geometry"]["x"], o["geometry"]["width"]) for o in wf.call("window-rules/list-outputs")}
            run = Run(folder, dict(os.environ, DISPLAY=display))
            run.check("two-screens", outputs == {"HEADLESS-1": (0, 1920), "HEADLESS-2": (1920, 2560)}, f"outputs={outputs}")
            scenario(run, wf, [str(f) for f in real], real)
        finally:
            if run:
                run.stop_all()
    return run.finish() if run else 1


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if "--session" in sys.argv:
        return session(os.environ["XDG_RUNTIME_DIR"])
    keep = os.environ.get("STEAM_DROPS_KEEP")
    with tempfile.TemporaryDirectory(prefix="mavernix-wl-drops-", dir=keep, delete=not keep) as folder:
        return private_session(folder, __file__, sys.argv[1:4], 2, 280)


if __name__ == "__main__":
    sys.exit(main())
