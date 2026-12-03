# a private headless wayfire for tests: own dirs, bus, no core dumps, and its control socket
import contextlib
import json
import os
import resource
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path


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

    def wait_views(self, titles, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.views(titles):
                time.sleep(.4)
                return self.views(titles)
            time.sleep(.05)
        return None


def rerun_private(script, args, seconds, environment):
    """run script again with --session inside private dirs and a private bus, then exit with its code"""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="mavernix-wf-") as folder:
        env = {k: v for k, v in os.environ.items()
               if k not in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "GTK_MODULES", "GTK3_MODULES",
                            "QT_QPA_PLATFORMTHEME", "GTK_THEME", "DESKTOP_SHELL_SETTINGS", "MAVERNIX_SSD")}
        env.update(HOME=folder, XDG_RUNTIME_DIR=folder, XDG_CONFIG_HOME=folder + "/config",
                   XDG_DATA_HOME=folder + "/data", XDG_CACHE_HOME=folder + "/cache", XDG_STATE_HOME=folder + "/state",
                   _WAYFIRE_SOCKET=folder + "/ipc", WLR_BACKENDS="headless", WLR_RENDERER="pixman",
                   WLR_HEADLESS_OUTPUTS="1", WLR_LIBINPUT_NO_DEVICES="1", PULSE_SERVER="unix:/nonexistent",
                   KDE_DEBUG="1", **environment)
        bus_config = Path(folder) / "bus.conf"
        bus_config.write_text('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>'
                              '<policy context="default"><allow send_destination="*"/>'
                              '<allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
        result = subprocess.run(["timeout", "--kill-after=3", str(seconds), "dbus-run-session",
                                 "--config-file=" + str(bus_config), "--", sys.executable, script, *args, "--session"],
                                env=env, timeout=seconds + 10)
        sys.exit(result.returncode)


@contextlib.contextmanager
def wayfire(ini, failures):
    """start wayfire on ini text, yield its control socket, record a crash or bad exit in failures"""
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    config = runtime / "wayfire.ini"
    config.write_text(ini)
    with (runtime / "wayfire.log").open("w+") as log:
        process = subprocess.Popen(["wayfire", "-c", str(config)], stdout=log, stderr=log, start_new_session=True)
        try:
            end = time.monotonic() + 10
            while not (sockets := list(runtime.glob("wayland-[0-9]"))) or not Path(os.environ["_WAYFIRE_SOCKET"]).exists():
                if process.poll() is not None or time.monotonic() > end:
                    raise AssertionError(f"compositor did not start exit={process.poll()}")
                time.sleep(.05)
            os.environ["WAYLAND_DISPLAY"] = sockets[0].name
            compositor = Compositor(os.environ["_WAYFIRE_SOCKET"])
            compositor.process, compositor.log = process, log
            yield compositor
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            log.seek(0)
            text = log.read()
            if process.returncode not in (0, -15):
                print(text[-3000:], file=sys.stderr)
                failures.append(f"compositor exited {process.returncode}")
