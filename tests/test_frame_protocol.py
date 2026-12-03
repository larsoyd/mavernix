# a client joins and leaves its title bar through mavernix_frame_v1, read from the frame's pixels
# usage: test_frame_protocol.py FRAME_CLIENT DECORATION_PLUGIN_DIR
import os
import select
import subprocess
import sys
import time
from pathlib import Path

from wayfire_session import JOINED, NORMAL, joined_theme, pixel, rerun_private, wayfire

here = Path(__file__).resolve().parent
failures = []


class Client:
    def __init__(self, title, *flags):
        self.title = title
        self.process = subprocess.Popen([os.environ["FRAME_CLIENT"], title, *flags], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, start_new_session=True)
        self.answer("ready")

    def answer(self, want):
        if not select.select([self.process.stdout], [], [], 5)[0]:
            raise AssertionError(f"client {self.title} silent exit={self.process.poll()}")
        line = self.process.stdout.readline().strip()
        if line != want:
            raise AssertionError(f"client {self.title} said {line!r} exit={self.process.poll()}")

    def send(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        self.answer("ok")
        time.sleep(.3)

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.write("quit\n")
            self.process.stdin.flush()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, 9)
            self.process.wait(timeout=3)


def bar_colour(compositor, title):
    view = compositor.wait_views([title])
    if not view:
        raise AssertionError(f"no mapped window {title}")
    g = view[title]["geometry"]
    x, y = int(g["x"] + g["width"] * .8), int(g["y"] + 12)
    return pixel(x, y), (x, y)


def expect(compositor, title, step, want):
    colour, place = bar_colour(compositor, title)
    ok = colour == want
    print(f"[frame] window={title} step={step} at={place} bar={'#%02x%02x%02x' % colour} "
          f"want={'joined' if want == JOINED else 'normal'} {'ok' if ok else 'FAIL'}", flush=True)
    if not ok:
        failures.append(f"window={title} step={step} bar={colour} want={want}")


def scenarios(compositor):
    a = Client("frame-a")
    try:
        expect(compositor, "frame-a", "mapped", NORMAL)
        a.send("join 1")
        expect(compositor, "frame-a", "joined-after-map", JOINED)
        # narrow, so the first window's bar stays in sight beside it
        b = Client("frame-b", "--narrow")
        try:
            expect(compositor, "frame-b", "other-window", NORMAL)
            expect(compositor, "frame-a", "beside-other-window", JOINED)
        finally:
            b.close()
        a.send("join 0")
        expect(compositor, "frame-a", "unjoined", NORMAL)
        a.send("join 1")
        a.send("unmap")
        a.send("map")
        expect(compositor, "frame-a", "shown-again-object-kept", JOINED)
        a.send("drop")
        expect(compositor, "frame-a", "object-dropped", NORMAL)
        a.send("unmap")
        a.send("map")
        expect(compositor, "frame-a", "shown-again-after-drop", NORMAL)
    finally:
        a.close()
    c = Client("frame-c", "--join-before-map")
    try:
        expect(compositor, "frame-c", "joined-before-map", JOINED)
    finally:
        c.close()
    f = Client("frame-f")
    try:
        f.send("join 1")
        f.send("renew")
        expect(compositor, "frame-f", "second-object-takes-over", NORMAL)
        f.send("old-join 1")
        expect(compositor, "frame-f", "first-object-has-no-say", NORMAL)
        f.send("join 1")
        expect(compositor, "frame-f", "second-object-joins", JOINED)
        f.send("lose-surface")
        f.send("join 0")
        f.send("join 1")
    finally:
        f.close()
    d = Client("frame-d")
    d.send("join 1")
    os.killpg(d.process.pid, 9)
    d.process.wait(timeout=3)
    time.sleep(.3)
    e = Client("frame-e")
    try:
        expect(compositor, "frame-e", "after-client-killed", NORMAL)
    finally:
        e.close()


def session():
    theme = joined_theme(os.environ["XDG_RUNTIME_DIR"])
    ini = ("[core]\nplugins = ipc ipc-rules stipc themed-decoration\nxwayland = false\n"
           f"preferred_decoration_mode = server\n[themed-decoration]\ntheme = {theme}\n")
    try:
        with wayfire(ini, failures) as compositor:
            scenarios(compositor)
            if compositor.process.poll() is not None:
                failures.append(f"compositor died exit={compositor.process.returncode}")
            compositor.log.seek(0)
            for line in compositor.log.read().splitlines():
                if "[decor]" in line:
                    print(f"[frame] compositor {line[line.index('[decor]'):]}", flush=True)
    except (AssertionError, OSError, RuntimeError) as error:
        failures.append(f"{type(error).__name__}: {error}")
    print(f"[frame] result failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[frame] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    client, plugin_dir = str(Path(sys.argv[1]).resolve()), str(Path(sys.argv[2]).resolve())
    rerun_private(__file__, sys.argv[1:3], 60,
                  dict(FRAME_CLIENT=client, WAYFIRE_PLUGIN_PATH=plugin_dir,
                       WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata")))
