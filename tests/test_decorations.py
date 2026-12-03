# which windows get the compositor's frame, per toolkit, in a private headless compositor
# usage: test_decorations.py GTK_MODULE DECORATION_PLUGIN_DIR
import json
import os
import re
import select
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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


class Compositor:
    def __init__(self, path):
        self.ipc = socket.socket(socket.AF_UNIX)
        self.ipc.settimeout(3)
        self.ipc.connect(path)

    def call(self, method, **data):
        payload = json.dumps(dict(method=method, data=data)).encode()
        self.ipc.sendall(struct.pack("<I", len(payload)) + payload)
        return json.loads(self.read(struct.unpack("<I", self.read(4))[0]))

    def read(self, size):
        result = b""
        while len(result) < size:
            part = self.ipc.recv(size - len(result))
            if not part:
                raise RuntimeError("compositor disconnected")
            result += part
        return result

    def views(self, titles):
        found = {v["title"]: v for v in self.call("window-rules/list-views")
                 if v.get("mapped") and v.get("title") in titles and v.get("role") == "toplevel"}
        return found if len(found) == len(titles) else None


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


def wait_views(compositor, titles, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := compositor.views(titles):
            time.sleep(.4)
            return compositor.views(titles)
        time.sleep(.05)
    return None


def run_case(compositor, folder, case, toolkit, titles, want_framed, want_request, want_mode):
    failures = []
    fixture = Fixture(toolkit, case, folder)

    def check(stage):
        views = wait_views(compositor, titles)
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


def session(module, plugin_dir):
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    config = runtime / "wayfire.ini"
    config.write_text("[core]\nplugins = ipc ipc-rules stipc themed-decoration\nxwayland = false\n"
                      "preferred_decoration_mode = server\n"
                      f"[themed-decoration]\ntheme = {here.parent / 'data/themes/plain'}\n")
    failures, rows = [], []
    with (runtime / "wayfire.log").open("w+") as log:
        compositor = subprocess.Popen(["wayfire", "-c", str(config)], stdout=log, stderr=log, start_new_session=True)
        try:
            end = time.monotonic() + 10
            while not (sockets := list(runtime.glob("wayland-[0-9]"))) or not Path(os.environ["_WAYFIRE_SOCKET"]).exists():
                if compositor.poll() is not None or time.monotonic() > end:
                    raise AssertionError(f"compositor did not start exit={compositor.poll()}")
                time.sleep(.05)
            os.environ["WAYLAND_DISPLAY"] = sockets[0].name
            client = Compositor(os.environ["_WAYFIRE_SOCKET"])
            only = os.environ.get("DECOR_CASES", "").split()
            rows = [row for row in EXPECTED if not only or row[0] in only]
            for row in rows:
                if compositor.poll() is not None:
                    raise AssertionError(f"compositor died before case={row[0]}")
                failures += run_case(client, runtime, *row)
        finally:
            if compositor.poll() is None:
                compositor.terminate()
                compositor.wait(timeout=5)
            log.seek(0)
            text = log.read()
            if compositor.returncode not in (0, -15):
                print(text[-3000:], file=sys.stderr)
                failures.append(f"compositor exited {compositor.returncode}")
    print(f"[decor] result cases={len(rows)} failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[decor] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    module, plugin_dir = str(Path(sys.argv[1]).resolve()), str(Path(sys.argv[2]).resolve())
    if "--session" in sys.argv:
        session(module, plugin_dir)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="mavernix-decor-") as folder:
        environment = {k: v for k, v in os.environ.items()
                       if k not in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "GTK_MODULES", "GTK3_MODULES",
                                    "QT_QPA_PLATFORMTHEME", "GTK_THEME", "DESKTOP_SHELL_SETTINGS")}
        environment.update(HOME=folder, XDG_RUNTIME_DIR=folder, XDG_CONFIG_HOME=folder + "/config",
                           XDG_DATA_HOME=folder + "/data", XDG_CACHE_HOME=folder + "/cache",
                           XDG_STATE_HOME=folder + "/state", _WAYFIRE_SOCKET=folder + "/ipc",
                           WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_HEADLESS_OUTPUTS="1",
                           WLR_LIBINPUT_NO_DEVICES="1", PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1",
                           GTK3_MODULES=module, WAYFIRE_PLUGIN_PATH=plugin_dir,
                           WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata"))
        bus_config = Path(folder) / "bus.conf"
        bus_config.write_text('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>'
                              '<policy context="default"><allow send_destination="*"/>'
                              '<allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
        result = subprocess.run(["timeout", "--kill-after=3", "110", "dbus-run-session", "--config-file=" + str(bus_config),
                                 "--", sys.executable, __file__, module, plugin_dir, "--session"],
                                env=environment, timeout=120)
        sys.exit(result.returncode)
