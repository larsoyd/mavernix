# which windows get the compositor's frame, per toolkit, in a private headless compositor
# usage: test_decorations.py GTK_MODULE DECORATION_PLUGIN_DIR
import json
import os
import re
import select
import subprocess
import sys
import time
from pathlib import Path

from wayfire_session import rerun_private, wayfire

here = Path(__file__).resolve().parent
fixture = here / "decor_fixture.py"

# case, toolkit, windows, framed, last kde request_mode, kde mode event
EXPECTED = [
    ("plain", "gtk3", ["plain"], True, "2", "2"),
    ("bar", "gtk3", ["bar"], False, "1", "1"),
    ("builder", "gtk3", ["builder"], False, "1", "1"),
    ("dialog", "gtk3", ["dialog"], False, "1", "1"),
    ("message", "gtk3", ["message"], False, "1", "1"),
    ("custom", "gtk3", ["custom"], False, "1", "1"),
    ("two", "gtk3", ["two-a", "two-b"], False, "1", "1"),
    ("fixed", "gtk3", ["fixed"], False, "1", "1"),
    ("undecorated", "gtk3", ["undecorated"], True, "2", "2"),
    ("hideshow", "gtk3", ["hideshow"], False, "1", "1"),
    ("replace", "gtk3", ["replace"], False, "1", "1"),
    ("gtk4-plain", "gtk4", ["gtk4-plain"], True, "2", "2"),
    ("gtk4-bar", "gtk4", ["gtk4-bar"], False, None, None),
    ("adw", "gtk4", ["adw"], False, None, None),
    ("qt-widgets", "qt", ["qt-widgets"], True, None, None),
    ("sdl3", "sdl3", ["sdl3"], True, None, None),
]


class Fixture:
    def __init__(self, toolkit, case, folder):
        self.log = Path(folder) / f"{case}.log"
        env = dict(os.environ, WAYLAND_DEBUG="client", GDK_BACKEND="wayland", QT_QPA_PLATFORM="wayland",
                   SDL_VIDEO_DRIVER="wayland", NO_AT_BRIDGE="1")
        self.process = subprocess.Popen([sys.executable, str(fixture), toolkit, case], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self.log.open("w"), text=True, start_new_session=True)
        self.answer(10)

    def answer(self, seconds=5):
        if not select.select([self.process.stdout], [], [], seconds)[0]:
            raise AssertionError(f"fixture silent exit={self.process.poll()} log={self.log.read_text()[-600:]}")
        line = self.process.stdout.readline()
        if not line:
            raise AssertionError(f"fixture closed exit={self.process.poll()} log={self.log.read_text()[-600:]}")
        return json.loads(line)

    def ask(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        return self.answer()

    def modes(self):
        text = self.log.read_text()
        requests = re.findall(r"org_kde_kwin_server_decoration#\d+\.request_mode\((\d)\)", text)
        answers = re.findall(r"org_kde_kwin_server_decoration#\d+\.mode\((\d)\)", text)
        return (requests[-1] if requests else None), (answers[-1] if answers else None)

    def close(self):
        try:
            self.ask("quit")
            self.process.wait(timeout=3)
        except (AssertionError, BrokenPipeError, subprocess.TimeoutExpired):
            os.killpg(self.process.pid, 9)
            self.process.wait(timeout=3)


def framed(view):
    # our frame grows the window past the client, a client's own shadow makes the client the larger one
    return view["geometry"]["height"] > view["base-geometry"]["height"]


def run_case(compositor, folder, case, toolkit, titles, want_framed, want_request, want_mode):
    failures = []
    fixture = Fixture(toolkit, case, folder)

    def check(stage):
        views = compositor.wait_views(titles)
        if not views:
            seen = [(v.get("title"), v.get("role"), v.get("mapped")) for v in compositor.call("window-rules/list-views")]
            failures.append(f"case={case} stage={stage} mapped=no views={seen}")
            return
        request, mode = fixture.modes()
        for title, view in views.items():
            ok = framed(view) == want_framed and (want_request is None or (request, mode) == (want_request, want_mode))
            print(f"[decor] case={case} stage={stage} window={title} framed={framed(view)} request_mode={request} "
                  f"mode={mode} geometry={view['geometry']} base={view['base-geometry']} {'ok' if ok else 'FAIL'}",
                  flush=True)
            if not ok:
                failures.append(f"case={case} stage={stage} window={title} framed={framed(view)} "
                                f"request_mode={request} mode={mode} want={want_framed},{want_request},{want_mode}")

    try:
        check("map")
        if case == "hideshow":
            fixture.ask("hide")
            time.sleep(.6)
            fixture.ask("show")
            check("shown-again")
        if case == "replace":
            fixture.ask("replace")
            time.sleep(.8)
            check("replaced")
    finally:
        fixture.close()
        if fixture.process.returncode != 0:
            failures.append(f"case={case} fixture exit={fixture.process.returncode}")
        time.sleep(.3)
    return failures


def session():
    ini = ("[core]\nplugins = ipc ipc-rules stipc themed-decoration\nxwayland = false\n"
           "preferred_decoration_mode = server\n"
           f"[themed-decoration]\ntheme = {here.parent / 'data/themes/plain'}\n")
    only = os.environ.get("DECOR_CASES", "").split()
    rows = [row for row in EXPECTED if not only or row[0] in only]
    failures = []
    try:
        with wayfire(ini, failures) as compositor:
            for row in rows:
                if compositor.process.poll() is not None:
                    raise AssertionError(f"compositor died before case={row[0]}")
                failures += run_case(compositor, os.environ["XDG_RUNTIME_DIR"], *row)
    except (AssertionError, OSError, RuntimeError) as error:
        failures.append(f"{type(error).__name__}: {error}")
    print(f"[decor] result cases={len(rows)} failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[decor] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    module, plugin_dir = str(Path(sys.argv[1]).resolve()), str(Path(sys.argv[2]).resolve())
    rerun_private(__file__, sys.argv[1:3], 110,
                  dict(GTK3_MODULES=module, WAYFIRE_PLUGIN_PATH=plugin_dir,
                       WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata")))
