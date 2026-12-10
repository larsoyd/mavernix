"""Shared pieces of the steam drops tests: processes with logs, and checks that print one line each."""

import contextlib
import hashlib
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

BUS = ('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">'
       '<allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>')


class Run:
    def __init__(self, folder, env):
        self.folder, self.env = Path(folder), env
        self.procs, self.results = {}, []

    def start(self, name, argv, **extra):
        log = (self.folder / f"{name}.log").open("w")
        env = dict(self.env, **extra)
        self.procs[name] = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        return self.procs[name]

    def text(self, name):
        path = self.folder / f"{name}.log"
        return path.read_text(errors="replace") if path.exists() else ""

    def count(self, name, pattern):
        return len(re.findall(pattern, self.text(name)))

    def wait_count(self, name, pattern, n, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.count(name, pattern) >= n:
                return True
            self.alive_or_fail(name)
            time.sleep(.05)
        return False

    def alive_or_fail(self, name):
        p = self.procs.get(name)
        if p and p.poll() is not None and p.returncode not in (0, -9, -15):
            raise AssertionError(f"[steam-drops-test] {name} exited {p.returncode}\n{self.text(name)[-2000:]}")

    def settle(self, seconds=6):
        """Waits until every log has stopped growing, so a late line is not counted against the next step."""
        end, last, quiet = time.monotonic() + seconds, None, 0
        while time.monotonic() < end:
            now = tuple((self.folder / f"{n}.log").stat().st_size for n in self.procs)
            quiet = quiet + 1 if now == last else 0
            if quiet >= 8:
                return
            last = now
            time.sleep(.1)

    def kill(self, name):
        p = self.procs[name]
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait(5)

    def stop_all(self):
        for name, p in reversed(list(self.procs.items())):
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        for p in self.procs.values():
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait(5)

    def check(self, case, ok, detail=""):
        self.results.append((case, bool(ok)))
        print(f"[steam-drops-test] case={case} result={'PASS' if ok else 'FAIL'} {detail}", flush=True)

    def finish(self):
        failed = [case for case, ok in self.results if not ok]
        print(f"[steam-drops-test] summary passed={len(self.results) - len(failed)} failed={len(failed)}", flush=True)
        return 1 if failed or not self.results else 0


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

    def windows(self):
        return [v for v in self.call("window-rules/list-views") if v.get("role") == "toplevel" and v.get("mapped")]

    def window(self, title, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for found in self.call("window-rules/list-views"):
                if found.get("title") == title and found.get("mapped", True):
                    return found
            time.sleep(.1)
        raise AssertionError(f"[steam-drops-test] no window titled {title}")

    def place(self, title, output, x, y, width, height, by_id=None):
        """Puts a window on a named screen, in that screen's own units, and gives back its box in the whole layout."""
        found = {"id": by_id} if by_id else self.window(title)
        origin = {o["name"]: o["geometry"] for o in self.call("window-rules/list-outputs")}[output]
        self.call("stipc/layout_views", views=[dict(id=found["id"], output=output, x=x, y=y, width=width, height=height)])
        end = time.monotonic() + 5
        while time.monotonic() < end:
            now = next(v for v in self.call("window-rules/list-views") if v["id"] == found["id"])
            box = now["geometry"]
            if now["output-name"] == output and (box["x"], box["y"]) == (x, y):
                return dict(box, x=origin["x"] + x, y=origin["y"] + y)
            time.sleep(.1)
        raise AssertionError(f"[steam-drops-test] {title} stays at {box} on {now['output-name']} instead of {x},{y} on {output}")

    def pointer(self, x, y):
        self.call("stipc/move_cursor", x=x, y=y)

    def button(self, mode):
        self.call("stipc/feed_button", mode=mode, combo="BTN_LEFT")

    def key(self, name):
        self.call("stipc/feed_key", key=name, state=True)
        self.call("stipc/feed_key", key=name, state=False)

    def drag(self, start, points, before_release=None):
        """Presses at start, glides through each point with a short hover there, and lets go."""
        self.pointer(*start)
        time.sleep(.3)
        self.button("press")
        time.sleep(.2)
        at = start
        for point in points:
            for i in range(1, 21):
                self.pointer(at[0] + (point[0] - at[0]) * i // 20, at[1] + (point[1] - at[1]) * i // 20)
                time.sleep(.02)
            for i in range(4):
                self.pointer(point[0] + i, point[1])
                time.sleep(.06)
            at = point
        if before_release:
            before_release()
        self.button("release")


@contextlib.contextmanager
def compositor(config):
    """A headless wayfire with xwayland in this process's private runtime folder, and the x display it made."""
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    (runtime / "wayfire.ini").write_text(config)
    log = (runtime / "wayfire.log").open("w+")
    process = subprocess.Popen(["wayfire", "-c", str(runtime / "wayfire.ini")], stdout=log, stderr=log,
                               start_new_session=True)
    try:
        end = time.monotonic() + 15
        while not (list(runtime.glob("wayland-[0-9]")) and Path(os.environ["_WAYFIRE_SOCKET"]).exists()):
            if process.poll() is not None or time.monotonic() > end:
                raise AssertionError(f"[steam-drops-test] compositor did not start, exit={process.poll()}")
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
        yield wf, known.read_text()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(5)


def private_session(folder, script, args, outputs, seconds, **extra):
    """Runs script --session in a private home, runtime folder and bus, with headless outputs and no sound."""
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "LD_PRELOAD")
           and not k.endswith("_MODULES") and not k.startswith("QT_")}
    env.update(HOME=folder, XDG_RUNTIME_DIR=folder, XDG_CONFIG_HOME=f"{folder}/config", XDG_DATA_HOME=f"{folder}/data",
               XDG_CACHE_HOME=f"{folder}/cache", XDG_STATE_HOME=f"{folder}/state", _WAYFIRE_SOCKET=f"{folder}/ipc",
               WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_HEADLESS_OUTPUTS=str(outputs),
               WLR_LIBINPUT_NO_DEVICES="1", PULSE_SERVER="unix:/nonexistent", KDE_DEBUG="1", **extra)
    bus = Path(folder) / "bus.conf"
    bus.write_text(BUS)
    command = ["timeout", "--kill-after=5", str(seconds), "dbus-run-session", f"--config-file={bus}", "--",
               sys.executable, script, *args, "--session"]
    return subprocess.run(command, env=env, timeout=seconds + 20).returncode


def fingerprint(path):
    data = Path(path).read_bytes()
    stat = os.stat(path)
    return hashlib.sha256(data).hexdigest(), stat.st_mtime_ns, stat.st_size


def view_drops(run, name):
    # the page ends its lines with a section sign, as chrome puts its source after them
    return re.findall(r"\[view\] drop files=(\d+) names=([^\n§]*)", run.text(name))
