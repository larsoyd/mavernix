"""Drags from x11 sources onto an sdl window holding a drop-aware child view, on a private Xvfb.

test_x11_drops.py LIBRARY SDL_PARENT XDND_VIEW QT_SOURCE [--browser CHROME]
"""

import os
import re
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from drops import Run, fingerprint, view_drops

LIBRARY, SDL_PARENT, VIEW, QT_SOURCE = (str(Path(a).resolve()) for a in sys.argv[1:5])
BROWSER = sys.argv[sys.argv.index("--browser") + 1] if "--browser" in sys.argv else None
HERE = Path(__file__).resolve().parent
UNICODE_NAME = "blåbær ünïcode 日本 #1.png"


def xdo(run, *args):
    return subprocess.run(["xdotool", *args], env=run.env, capture_output=True, text=True, timeout=10, check=True).stdout


def geometry(run, window):
    out = xdo(run, "getwindowgeometry", "--shell", str(window))
    values = dict(line.split("=", 1) for line in out.split())
    return int(values["X"]), int(values["Y"]), int(values["WIDTH"]), int(values["HEIGHT"])


def helper_named(folder):
    """The sdl window as a real file named like steam's web helper, since the library acts only in that process."""
    helper = Path(folder) / "helper" / "steamwebhelper"
    if not helper.exists():
        helper.parent.mkdir()
        helper.write_bytes(Path(SDL_PARENT).read_bytes())
        helper.chmod(0o755)
    return str(helper)


def sdl_window(run, name, x, y, preload=True, title=None, **extra):
    """Titled like a chat with one friend, which carries only the friend's name, unless a case gives another title."""
    env = dict(SDL_VIDEO_DRIVER="x11", **extra)
    if preload:
        env.update(LD_PRELOAD=LIBRARY, MAVERNIX_STEAM_DROPS_LOG="1")
    run.start(name, [helper_named(run.folder), "600", title or name], **env)
    if not run.wait_count(name, r"window=0x", 1, 20):
        raise AssertionError(f"[steam-drops-test] {name} never showed a window\n{run.text(name)}")
    window = int(re.search(r"window=(0x[0-9a-f]+)", run.text(name)).group(1), 16)
    xdo(run, "windowmove", str(window), str(x), str(y))
    time.sleep(.3)
    return window


def view(run, name, parent, effect="move", finish_delay=0, browser=True):
    """The browser stands in for steam's view when given, except where a case needs the fixture's delay or its log."""
    if BROWSER and browser and not finish_delay:
        return browser_view(run, name, parent, effect)
    run.start(name, [VIEW, hex(parent), "20", "20", "600", "440", effect, str(finish_delay)])
    if not run.wait_count(name, r"\[view\] ready", 1, 10):
        raise AssertionError(f"[steam-drops-test] {name} never got ready\n{run.text(name)}")


def browser_view(run, name, parent, effect):
    """Real chrome reparented under the sdl window, the way steam embeds its web views."""
    profile = run.folder / f"{name}-profile"
    page = HERE / "drop-page.html"
    shown = lambda: set(subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "drop-page"], env=run.env,
                                       capture_output=True, text=True, timeout=10).stdout.split())
    before = shown()
    run.start(name, [BROWSER, "--ozone-platform=x11", f"--user-data-dir={profile}", "--no-first-run",
                     "--no-default-browser-check", "--mute-audio", "--disable-gpu", "--enable-logging=stderr",
                     "--window-size=600,440", f"--app=file://{page}?effect={effect}"])
    if not run.wait_count(name, r"\[view\] ready", 1, 40):
        raise AssertionError(f"[steam-drops-test] {name} page never got ready\n{run.text(name)[-2000:]}")
    end = time.monotonic() + 10
    while time.monotonic() < end:
        new = shown() - before
        if new:
            break
        time.sleep(.2)
    if not new:
        raise AssertionError(f"[steam-drops-test] {name} window never showed")
    window = int(sorted(new)[0])
    subprocess.run([str(Path(VIEW).parent / "embed"), str(window), str(parent)], env=run.env, timeout=10, check=True)


def source(run, kind, files):
    if kind == "gtk":
        run.start("source", [sys.executable, str(HERE / "gtk_source.py"), "600", *files], GDK_BACKEND="x11")
    else:
        run.start("source", [QT_SOURCE, "600", *files], QT_QPA_PLATFORM="xcb")
    window = xdo(run, "search", "--sync", "--onlyvisible", "--name", f"{kind}-source").split()[0]
    xdo(run, "windowmove", window, "1500", "800")
    time.sleep(.5)
    x, y, w, h = geometry(run, window)
    return x + w // 2, y + h // 2


def drag(run, start, points, finish="release"):
    ends = run.count("source", r"drag end")
    xdo(run, "mousemove", *map(str, start))
    time.sleep(.2)
    xdo(run, "mousedown", "1")
    at = start
    for point in points:
        for i in range(1, 21):
            xdo(run, "mousemove", str(at[0] + (point[0] - at[0]) * i // 20), str(at[1] + (point[1] - at[1]) * i // 20))
            time.sleep(.015)
        for i in range(4):
            xdo(run, "mousemove", str(point[0] + i), str(point[1]))
            time.sleep(.05)
        at = point
    if finish == "escape":
        xdo(run, "key", "Escape")
        time.sleep(.3)
    elif callable(finish):
        finish()
    xdo(run, "mouseup", "1")
    if callable(finish) and getattr(finish, "after_release", None):
        finish.after_release()
    ended = run.wait_count("source", r"drag end", ends + 1, 15)
    run.settle()
    return ended


def surrogates(run):
    """Windows the library made to stand in for the drag source, found by their name on the server."""
    tree = subprocess.run(["xwininfo", "-root", "-children"], env=run.env, capture_output=True, text=True, timeout=10).stdout
    return [line.split()[0] for line in tree.splitlines() if '"mavernix-steam-drops"' in line]


def scenario(run, kind, files, real_files):
    view_name = "view-a"
    a = sdl_window(run, "sdl-a", 40, 40)
    b = sdl_window(run, "sdl-b", 720, 40, title="電話エグゼクティブ")
    plain = sdl_window(run, "sdl-plain", 40, 560, preload=False)
    switched_off = sdl_window(run, "sdl-off", 720, 560, MAVERNIX_STEAM_DROPS="0")
    main_window = sdl_window(run, "sdl-main", 1260, 40, title="Steam")
    for name, parent in ((view_name, a), ("view-b", b), ("view-plain", plain), ("view-off", switched_off),
                         ("view-main", main_window)):
        view(run, name, parent)
    start = source(run, kind, files)
    inside = lambda top: (geometry(run, top)[0] + 320, geometry(run, top)[1] + 260)
    names = "|".join(Path(f).name for f in files)
    drops = lambda name: len(view_drops(run, name))

    before = {f: fingerprint(f) for f in real_files}
    seen = drops(view_name)
    drag(run, start, [inside(a)])
    got = view_drops(run, view_name)
    run.check(f"{kind}-drop-names", drops(view_name) == seen + 1 and got[-1] == (str(len(files)), names),
              f"got={got[-1] if got else None} want={len(files)},{names}")
    open_files = lambda: len(os.listdir(f"/proc/{run.procs['sdl-a'].pid}/fd"))
    files_after_first = open_files()

    # the store window keeps the drop with sdl, which ignores it
    for top, name in ((plain, "view-plain"), (switched_off, "view-off"), (main_window, "view-main")):
        files_before = run.count(f"sdl-{name[5:]}", r"drop=file")
        drag(run, start, [inside(top)])
        run.check(f"{kind}-control-{name[5:]}", drops(name) == 0 and run.count(f"sdl-{name[5:]}", r"drop=file") > files_before,
                  f"view_drops={drops(name)} sdl_files={run.count(f'sdl-{name[5:]}', r'drop=file') - files_before}")

    seen, leaves = drops(view_name), run.count(view_name, r"\[view\] leave")
    drag(run, start, [inside(a)], finish="escape")
    run.check(f"{kind}-escape", drops(view_name) == seen and run.count(view_name, r"\[view\] leave") == leaves + 1,
              f"drops={drops(view_name) - seen} leaves={run.count(view_name, r'.view. leave') - leaves}")

    seen = drops(view_name)
    ends = run.count("source", r"drag end")
    for i in range(5):
        drag(run, start, [(inside(a)[0] + 20 * i, inside(a)[1])])
    run.check(f"{kind}-rapid", drops(view_name) == seen + 5 and run.count("source", r"drag end") == ends + 5,
              f"drops={drops(view_name) - seen}")

    seen, sdl_files = drops(view_name), run.count("sdl-a", r"drop=file")
    x, y, _, _ = geometry(run, a)
    drag(run, start, [(x + 630, y + 470)])
    run.check(f"{kind}-sdl-area", drops(view_name) == seen and run.count("sdl-a", r"drop=file") == sdl_files + len(files),
              f"view_drops={drops(view_name) - seen} sdl_files={run.count('sdl-a', r'drop=file') - sdl_files}")
    drag(run, start, [inside(a), (x + 630, y + 470)])
    run.check(f"{kind}-sdl-area-after-view-ends-session", not surrogates(run), f"left={surrogates(run)}")

    seen_a, seen_b, leaves = drops(view_name), drops("view-b"), run.count(view_name, r"\[view\] leave")
    drag(run, start, [inside(a), inside(b)])
    run.check(f"{kind}-two-windows", drops(view_name) == seen_a and drops("view-b") == seen_b + 1
              and run.count(view_name, r"\[view\] leave") == leaves + 1,
              f"a={drops(view_name) - seen_a} b={drops('view-b') - seen_b}")

    def kill_b():
        run.kill("view-b")
        time.sleep(.4)
    ended = drag(run, start, [inside(b)], finish=kill_b)
    run.check(f"{kind}-view-gone-before-drop", ended and run.procs["sdl-b"].poll() is None
              and "view destroyed" in run.text("sdl-b"), f"source_ended={ended}")

    view(run, "view-slow", b, finish_delay=3000)

    def kill_slow_later():
        pass
    kill_slow_later.after_release = lambda: (time.sleep(.8), run.kill("view-slow"))
    ended = drag(run, start, [inside(b)], finish=kill_slow_later)
    run.check(f"{kind}-view-gone-after-drop", ended and "drop refused reason=view_destroyed" in run.text("sdl-b"),
              f"source_ended={ended}")

    seen = drops(view_name)
    during = []
    drag(run, start, [inside(a)], finish=lambda: during.extend(surrogates(run)))
    seen_during_drag = len(during)
    run.check(f"{kind}-after-failures", drops(view_name) == seen + 1, f"drops={drops(view_name) - seen}")

    left = surrogates(run)
    run.check(f"{kind}-no-surrogate-left", seen_during_drag and not left,
              f"during_drag={seen_during_drag} left={left}")
    run.check(f"{kind}-no-files-left-open", open_files() == files_after_first,
              f"first={files_after_first} now={open_files()}")

    for name in ("sdl-a", "sdl-b"):
        begins, completes = run.count(name, r"drop=begin"), run.count(name, r"drop=complete")
        run.check(f"{kind}-sdl-sessions-closed-{name[4:]}", begins == completes, f"begin={begins} complete={completes}")
    run.check(f"{kind}-no-delete-request", "delete requested" not in run.text("source"))
    run.check(f"{kind}-files-unchanged", all(fingerprint(f) == before[f] for f in real_files), f"files={len(real_files)}")


def large_list(run):
    a = sdl_window(run, "sdl-big", 40, 40)
    view(run, "view-big", a, browser=False)
    names = [f"{run.folder}/{'long name ' * 8}{i:05d}.png" for i in range(3000)]
    start = source(run, "gtk", names)
    x, y, _, _ = geometry(run, a)
    drag(run, start, [(x + 340, y + 280)])
    got = view_drops(run, "view-big")
    run.check("gtk-incr-transfer", got and got[-1][0] == "3000" and "transfer=incr" in run.text("view-big"),
              f"got={got[-1][0] if got else None} incr={'transfer=incr' in run.text('view-big')}")


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    keep = os.environ.get("STEAM_DROPS_KEEP")
    with tempfile.TemporaryDirectory(prefix="mavernix-drops-", dir=keep, delete=not keep) as folder:
        real = [Path(folder) / "plain.png", Path(folder) / UNICODE_NAME]
        for f in real:
            f.write_bytes(b"\x89PNG\r\n\x1a\n" + f.name.encode())
        display_pipe = os.pipe()
        xvfb = subprocess.Popen(["Xvfb", "-displayfd", str(display_pipe[1]), "-screen", "0", "1920x1200x24", "-nolisten", "tcp"],
                                pass_fds=[display_pipe[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        os.close(display_pipe[1])
        number = os.read(display_pipe[0], 16).decode().strip()
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "LD_PRELOAD")
               and not k.endswith("_MODULES") and not k.startswith("QT_")}
        env.update(DISPLAY=f":{number}", HOME=folder, XDG_RUNTIME_DIR=folder, XDG_CONFIG_HOME=f"{folder}/config",
                   XDG_CACHE_HOME=f"{folder}/cache", PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1")
        status = 1
        try:
            for kind in ("gtk", "qt"):
                run = Run(folder, env)
                try:
                    scenario(run, kind, [str(f) for f in real], real)
                except subprocess.CalledProcessError as error:
                    dead = [name for name, proc in run.procs.items() if proc.poll() is not None]
                    run.check(f"{kind}-scenario-finished", False, f"error={' '.join(error.cmd)} exited={dead}")
                finally:
                    run.stop_all()
                status_kind = run.finish()
                status = status_kind if kind == "gtk" else status | status_kind
            run = Run(folder, env)
            try:
                large_list(run)
            finally:
                run.stop_all()
            status |= run.finish()
        finally:
            xvfb.terminate()
            xvfb.wait(5)
    return status


if __name__ == "__main__":
    sys.exit(main())
