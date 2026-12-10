"""Real Steam with the user's own account in a private headless desktop, files dragged from real Dolphin.

test_real_steam.py LIBRARY|none STEAM_HOME XDND_VIEW
Run by hand with Steam closed and a chat window left open. Only this test opens Steam's devtools port, to read
the pages. Every Upload dialog it causes is cancelled, nothing is ever sent.
"""

import base64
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
import urllib.parse
import urllib.request
from pathlib import Path

from drops import Run, compositor, fingerprint, private_session, view_drops

LIBRARY, STEAM_HOME, VIEW = sys.argv[1], sys.argv[2], str(Path(sys.argv[3]).resolve())
LIBRARY_NAME = "libmavernix-steam-drops.so"
PORT = 9339
NAMES = ["plain.png", "blåbær ünïcode 日本 #1.png", "moving.gif"]
GAMES = {"221640": "native", "40800": "proton"}
# three screens like a mixed desk: a wide one at 1 and two at 0.75
CONFIG = """[core]
plugins = ipc ipc-rules stipc move place
xwayland = true

[workarounds]
force_xwayland_scaling = true

[output:HEADLESS-1]
mode = 3440x1440@60000
position = 0,0
scale = 1.0

[output:HEADLESS-2]
mode = 1920x1080@60000
position = 3440,0
scale = 0.75

[output:HEADLESS-3]
mode = 1920x1080@60000
position = 6000,0
scale = 0.75
"""
STEAM = ["bwrap", "--dev-bind", "/", "/", "--tmpfs", "/dev/snd"]


class Page:
    def __init__(self, url):
        parts = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((parts.hostname, parts.port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {parts.path} HTTP/1.1\r\nHost: {parts.hostname}:{parts.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        reply = b""
        while b"\r\n\r\n" not in reply:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed during handshake")
            reply += chunk
        head, _, self.rest = reply.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError(head.split(b"\r\n")[0].decode())
        self.next_id = 0

    def take(self, size):
        while len(self.rest) < size:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            self.rest += chunk
        data, self.rest = self.rest[:size], self.rest[size:]
        return data

    def send(self, text):
        data, mask = text.encode(), os.urandom(4)
        size = len(data)
        head = bytes([0x81]) + (bytes([0x80 | size]) if size < 126 else bytes([0x80 | 126]) + struct.pack(">H", size)
                                if size < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", size))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def receive(self):
        message = b""
        while True:
            first, second = self.take(2)
            size = second & 0x7F
            size = struct.unpack(">H", self.take(2))[0] if size == 126 else struct.unpack(">Q", self.take(8))[0] if size == 127 else size
            payload = self.take(size)
            if first & 0x0F == 8:
                raise ConnectionError("closed by peer")
            if first & 0x0F in (0, 1):
                message += payload
                if first & 0x80:
                    return message.decode()

    def evaluate(self, expression):
        self.next_id += 1
        self.send(json.dumps({"id": self.next_id, "method": "Runtime.evaluate",
                              "params": {"expression": expression, "returnByValue": True}}))
        while True:
            reply = json.loads(self.receive())
            if reply.get("id") == self.next_id:
                return reply.get("result", {}).get("result", {}).get("value")

    def close(self):
        self.sock.close()


def pages():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=3) as reply:
            return [p for p in json.load(reply) if p["type"] == "page"]
    except OSError:
        return []


def on_every_page(expression):
    found = {}
    for page in pages():
        try:
            client = Page(page["webSocketDebuggerUrl"])
            try:
                value = client.evaluate(expression)
            finally:
                client.close()
        except (OSError, ConnectionError, ValueError):
            continue
        if value:
            found[page["title"]] = value
    return found


# the prompt is the smallest visible block holding an Upload button, found by what a person sees on it
PROMPT = """
  const strip = t => (t || '').trim().replace(/^['"]|['"]$/g, '');
  const leaves = b => [...b.querySelectorAll('*')].filter(e => !e.children.length && e.offsetParent);
  const prompts = () => leaves(document).filter(e => e.textContent.trim() === 'Upload').map(e => {
    let box = e.parentElement;
    while (box && leaves(box).length < 3) box = box.parentElement;
    return box;
  }).filter(b => b);
"""
DIALOG = """(() => {%s
  const names = new Set(%s);
  const out = prompts().map(b => ({shown: leaves(b).map(e => strip(e.textContent)).filter(t => names.has(t)),
                                   text: b.innerText.replace(/\\s+/g, ' ').slice(0, 120)}));
  return out.length ? out : null;
})()"""
# the prompt's cancel control is its button with no words, an X
CANCEL = """(() => {%s
  for (const box of prompts()) {
    const x = [...box.querySelectorAll('button, [role=button]')].find(b => !b.textContent.trim() && b.offsetParent);
    if (x) { x.click(); return true; }
  }
  return false;
})()""" % PROMPT
URL = "(() => location.href)()"


def selected_cells(png):
    """Centres of the light blue selection fills in a screenshot of dolphin."""
    from PIL import Image
    image = Image.open(png).convert("RGB")
    columns = {}
    for x in range(0, image.width, 2):
        for y in range(0, image.height, 2):
            r, g, b = image.getpixel((x, y))
            if b > 225 and b - r > 25 and 180 < r < 225:
                columns.setdefault(x, []).append(y)
    cells, last = [], None
    for x in sorted(columns):
        if last is None or x - last > 6:
            cells.append([])
        cells[-1].append((x, columns[x]))
        last = x
    return [(sum(x for x, _ in c) // len(c), sum(sum(ys) // len(ys) for _, ys in c) // len(c)) for c in cells if len(c) > 10]


def steam_processes():
    """Processes whose program file lies in the steam install, so test copies and shells never count."""
    install = os.path.realpath(os.path.join(STEAM_HOME, ".local/share/Steam")) + "/"
    found = []
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit() and entry.stat().st_uid == os.getuid() and os.readlink(entry / "exe").startswith(install):
                found.append(int(entry.name))
        except OSError:
            continue
    return found


def mapped(pid):
    try:
        return LIBRARY_NAME in Path(f"/proc/{pid}/maps").read_text()
    except OSError:
        return None


def parent(pid):
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return 0


def descendants(root):
    children = {}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            children.setdefault(parent(int(entry.name)), []).append(int(entry.name))
    found, todo = [], [root]
    while todo:
        pid = todo.pop()
        found.append(pid)
        todo.extend(sorted(children.get(pid, [])))
    return found


def environ(pid):
    try:
        return dict(e.split("=", 1) for e in Path(f"/proc/{pid}/environ").read_text(errors="replace").split("\0") if "=" in e)
    except OSError:
        return {}


def session(folder):
    run = None
    with compositor(CONFIG) as (wf, display):
        try:
            run = Run(folder, dict(os.environ, DISPLAY=display))
            scenario(run, wf, Path(folder), display)
        finally:
            if run:
                steam_stop(run, display)
                run.stop_all()
    return run.finish() if run else 1


def steam_env(folder, display):
    env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_") and k not in ("WAYLAND_DISPLAY", "HOME")}
    env.update(HOME=STEAM_HOME, DISPLAY=display, XDG_RUNTIME_DIR=str(folder), PULSE_SERVER="unix:/nonexistent",
               SDL_AUDIODRIVER="dummy", MAVERNIX_STEAM_DROPS_LOG=str(folder / "drops-trace.log"))
    return env


def steam_stop(run, display):
    if "steam" not in run.procs:
        return
    env = steam_env(run.folder, display)
    subprocess.run([*STEAM, "steam", "-shutdown"], env=env, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 60
    while time.monotonic() < end and steam_processes():
        time.sleep(1)
    print(f"[steam-drops-test] steam stopped left={steam_processes()}", flush=True)


def find_chat(wf):
    return next((v for v in wf.windows() if v["title"] not in ("Steam", "Friends List", "Special Offers", "")
                 and "Friends" not in v["title"] and v.get("app-id") != "org.kde.dolphin"), None)


def first_friend():
    """A friend's 64 bit id from the account's local config, for opening a chat that is never written in."""
    config = next(Path(STEAM_HOME, ".local/share/Steam/userdata").glob("[1-9]*/config/localconfig.vdf"))
    block = config.read_text(errors="replace").split('"friends"', 1)[1]
    own = config.parent.parent.name
    account = next(a for a in re.findall(r'^\t\t"(\d+)"\s*$', block, re.M) if a != own)
    return 76561197960265728 + int(account)


def make_files(folder):
    from PIL import Image
    files = folder / "files"
    files.mkdir()
    for name, colour in zip(NAMES[:2], ((200, 40, 40), (40, 160, 60))):
        Image.new("RGB", (64, 48), colour).save(files / name)
    frames = [Image.new("RGB", (32, 32), c) for c in ((250, 200, 0), (0, 120, 250))]
    frames[0].save(files / NAMES[2], save_all=True, append_images=frames[1:], duration=200, loop=0)
    return [files / n for n in NAMES]


def scenario(run, wf, folder, display):
    if steam_processes():
        raise AssertionError(f"[steam-drops-test] refused: steam is running pids={steam_processes()}")
    files = make_files(folder)
    before = {f: fingerprint(f) for f in files}
    env = steam_env(folder, display)
    if subprocess.run([*STEAM, "sh", "-c", "ls /dev/snd | grep -c . >/dev/null"], timeout=10).returncode == 0:
        raise AssertionError("[steam-drops-test] refused: sound devices visible to the test steam")
    command = [*STEAM, *(["env", f"LD_PRELOAD={LIBRARY}"] if LIBRARY != "none" else []), "steam",
               "-cef-enable-debugging", "-devtools-port", str(PORT)]
    run.start("steam", command, **{k: v for k, v in env.items() if k not in os.environ or os.environ[k] != v})
    end = time.monotonic() + 240
    while time.monotonic() < end and not any(p["title"] not in ("", "Steam", "SharedJSContext") for p in pages()):
        run.alive_or_fail("steam")
        time.sleep(2)
    time.sleep(15)
    print(f"[steam-drops-test] pages={json.dumps([(p['title'], p['url'][:80]) for p in pages()], ensure_ascii=False)}", flush=True)

    helpers = [p for p in steam_processes() if Path(f"/proc/{p}/exe").exists() and "steamwebhelper" in os.readlink(f"/proc/{p}/exe")]
    browser = [p for p in helpers if "--type=" not in Path(f"/proc/{p}/cmdline").read_text(errors="replace")]
    trace = (folder / "drops-trace.log").read_text() if (folder / "drops-trace.log").exists() else ""
    want = LIBRARY != "none"
    tree = [(p, parent(p), Path(f"/proc/{p}/comm").read_text().strip(), environ(p).get("LD_PRELOAD", "-")[-40:], mapped(p))
            for p in steam_processes() if Path(f"/proc/{p}/comm").exists()]
    if want:
        client = min(p for p in steam_processes() if Path(f"/proc/{p}/comm").read_text().strip() == "steam")
        for p in descendants(client):
            try:
                args = Path(f"/proc/{p}/cmdline").read_text().replace("\0", " ")
            except OSError:
                continue
            if all(mapped(b) for b in browser) and "pv-adverb" not in args[:120]:
                continue
            print(f"[steam-drops-test] process pid={p} ppid={parent(p)} mapped={mapped(p)} "
                  f"preload={environ(p).get('LD_PRELOAD', '-')[-50:]!r} args={args if 'pv-adverb' in args[:120] else args[:220]}",
                  flush=True)
    run.check("browser-process-hooked" if want else "no-library-anywhere",
              (browser and all(mapped(p) for p in browser) and "role=target" in trace) if want
              else not any(mapped(p) for p in steam_processes()),
              f"browser={[(p, mapped(p)) for p in browser]} targets={trace.count('role=target')} tree={tree}")
    run.check("helper-children-without-library", not any(mapped(p) for p in helpers if p not in browser),
              f"children={[(p, mapped(p)) for p in helpers if p not in browser][:6]}")
    windows = {v["title"]: v for v in wf.windows()}
    print(f"[steam-drops-test] windows={list(windows)} trace_lines={len(trace.splitlines())}", flush=True)
    chat = find_chat(wf)
    if not chat:
        friend = first_friend()
        subprocess.run([*STEAM, "steam", "steam://open/friends"], env=env, timeout=60, capture_output=True)
        time.sleep(5)
        subprocess.run([*STEAM, "steam", f"steam://friends/message/{friend}"], env=env, timeout=60, capture_output=True)
        end = time.monotonic() + 30
        while time.monotonic() < end and not chat:
            time.sleep(1)
            chat = find_chat(wf)
        windows = {v["title"]: v for v in wf.windows()}
        print(f"[steam-drops-test] opened chat found={bool(chat)} windows={list(windows)}", flush=True)
    if not chat:
        raise AssertionError("[steam-drops-test] refused: steam showed no chat window")
    chat_box = wf.place(chat["title"], "HEADLESS-2", 100, 100, 900, 900, by_id=chat["id"])
    friends_box = wf.place("Friends List", "HEADLESS-3", 100, 100, 500, 900, by_id=windows["Friends List"]["id"]) \
        if "Friends List" in windows else None
    main_box = wf.place("Steam", "HEADLESS-1", 1200, 100, 1600, 1000, by_id=windows["Steam"]["id"]) if "Steam" in windows else None

    def dolphin():
        run.start("dolphin", ["dolphin", "--new-window", "--select", *map(str, files[:2])], QT_QPA_PLATFORM="wayland",
                  HOME=str(folder / "dolphin-home"), XDG_CONFIG_HOME=str(folder / "dolphin-home/config"),
                  XDG_DATA_HOME=str(folder / "dolphin-home/data"), XDG_STATE_HOME=str(folder / "dolphin-home/state"),
                  XDG_CACHE_HOME=str(folder / "dolphin-home/cache"))
        end = time.monotonic() + 30
        while time.monotonic() < end:
            found = next((v for v in wf.windows() if v.get("app-id") == "org.kde.dolphin"), None)
            if found:
                box = wf.place(found["title"], "HEADLESS-1", 100, 100, 900, 600, by_id=found["id"])
                time.sleep(2)
                shot = folder / "dolphin.png"
                subprocess.run(["grim", "-g", f"{int(box['x'])},{int(box['y'])} {int(box['width'])}x{int(box['height'])}", str(shot)],
                               timeout=10, check=True)
                # any selected cell drags the whole selection
                cells = selected_cells(shot)
                if not cells:
                    raise AssertionError("[steam-drops-test] dolphin shows no selected item")
                return int(box["x"]) + cells[0][0], int(box["y"]) + cells[0][1]
            time.sleep(.3)
        raise AssertionError("[steam-drops-test] dolphin never showed its window")

    start = dolphin()
    message_area = (int(chat_box["x"] + chat_box["width"] * .55), int(chat_box["y"] + chat_box["height"] * .6))

    def dialogs():
        return on_every_page(DIALOG % (PROMPT, json.dumps(NAMES)))

    def cancel_all():
        for _ in range(len(NAMES) + 1):
            if not on_every_page(CANCEL):
                return
            time.sleep(1.5)

    def expect_dialog(case, names):
        """Steam's chat takes one file from a drop, so exactly one prompt must come, naming one of the dropped files."""
        end = time.monotonic() + 10
        found = {}
        while time.monotonic() < end and not found:
            found = dialogs()
            time.sleep(.5)
        asked = []
        for _ in range(len(names) + 1):
            prompts = [d for ds in dialogs().values() for d in ds]
            if not prompts:
                break
            asked.append(prompts[0]["shown"])
            on_every_page(CANCEL)
            time.sleep(1.5)
        if want:
            run.check(case, len(asked) == 1 and len(asked[0]) == 1 and asked[0][0] in names,
                      f"asked={json.dumps(asked, ensure_ascii=False)} first={json.dumps(found, ensure_ascii=False)[:300]}")
            run.check(f"{case}-cancelled", asked and not dialogs(), f"prompts={len(asked)} left={bool(dialogs())}")
        else:
            run.check(case, not found, f"dialogs={json.dumps(found, ensure_ascii=False)[:300]}")

    def capture():
        subprocess.run(["grim", str(folder / "first-drag.png")], timeout=10)
    wf.drag(start, [message_area], before_release=capture)
    expect_dialog("two-files-unicode", NAMES[:2])

    if friends_box:
        wf.drag(start, [(int(friends_box["x"] + 250), int(friends_box["y"] + 400)), message_area])
        expect_dialog("over-friends-then-chat-across-screens", NAMES[:2])
    for i in range(3):
        wf.drag(start, [(message_area[0] + 30 * i, message_area[1])])
        expect_dialog(f"repeat-{i + 1}", NAMES[:2])

    def escape():
        wf.key("KEY_ESC")
        time.sleep(.5)
    # escape is judged against a plain x11 window, since the compositor decides whether it ends a drag
    root = re.search(r"Window id: (0x[0-9a-f]+)", subprocess.run(["xwininfo", "-root"], env=run.env, capture_output=True,
                                                                  text=True, timeout=10).stdout).group(1)
    run.start("plain", [VIEW, root, "200", "900", "500", "400", "copy"])
    if not run.wait_count("plain", r"\[view\] ready", 1, 10):
        raise AssertionError(f"[steam-drops-test] plain x11 window never got ready\n{run.text('plain')}")
    plain_drops = len(view_drops(run, "plain"))
    wf.drag(start, [(450, 1100)], before_release=escape)
    time.sleep(3)
    plain_dropped = len(view_drops(run, "plain")) > plain_drops
    run.kill("plain")
    wf.drag(start, [message_area], before_release=escape)
    time.sleep(3)
    shown = dialogs()
    run.check("escape-like-a-plain-x11-window", bool(shown) == plain_dropped,
              f"plain_dropped={plain_dropped} steam_prompt={json.dumps(shown, ensure_ascii=False)[:200]}")
    cancel_all()

    for name, box in (("friends-list", friends_box), ("main-window", main_box)):
        if not box:
            continue
        urls = on_every_page(URL)
        wf.drag(start, [(int(box["x"] + box["width"] // 2), int(box["y"] + box["height"] // 2))])
        time.sleep(3)
        subprocess.run(["grim", str(folder / f"after-drop-on-{name}.png")], timeout=10)
        now = on_every_page(URL)
        run.check(f"drop-on-{name}-harmless", not dialogs() and now == urls and run.procs["steam"].poll() is None,
                  f"changed={[(t, urls.get(t, '')[:160], u[:160]) for t, u in now.items() if urls.get(t) != u]} "
                  f"dialog={bool(dialogs())}")

    def kill_dolphin():
        run.kill("dolphin")
        time.sleep(1)
    wf.drag(start, [message_area], before_release=kill_dolphin)
    time.sleep(3)
    run.check("source-killed-mid-drag", run.procs["steam"].poll() is None, f"dialog={bool(dialogs())}")
    cancel_all()
    start = dolphin()

    games(run, wf, env)

    title = chat["title"]

    def close_chat():
        ids = subprocess.run(["xdotool", "search", "--name", f"^{re.escape(title)}$"], env=run.env, capture_output=True,
                             text=True, timeout=10).stdout.split()
        for window in ids:
            subprocess.run(["xdotool", "windowclose", window], env=run.env, timeout=10)
        time.sleep(1.5)
    wf.drag(start, [message_area], before_release=close_chat)
    time.sleep(3)
    run.check("chat-closed-mid-drag", run.procs["steam"].poll() is None and run.procs["dolphin"].poll() is None,
              f"chat_left={title in {v['title'] for v in wf.windows()}}")

    tree = subprocess.run(["xwininfo", "-root", "-children"], env=run.env, capture_output=True, text=True, timeout=10).stdout
    run.check("no-surrogate-left", '"mavernix-steam-drops"' not in tree)
    run.check("files-unchanged", all(fingerprint(f) == before[f] for f in files), f"files={len(files)}")


def comm(pid):
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return ""


def games(run, wf, env):
    """Starts a native and a proton game through this run's steam, and checks the game's own processes stay clean."""
    steam = run.procs["steam"].pid
    for app, kind in GAMES.items():
        before = {v["id"] for v in wf.windows()}
        subprocess.run([*STEAM, "steam", f"steam://rungameid/{app}"], env=env, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        reaper, end = None, time.monotonic() + 180
        while time.monotonic() < end and not reaper:
            reaper = next((p for p in descendants(steam) if comm(p) == "reaper" and environ(p).get("SteamAppId") == app), None)
            time.sleep(2)
        time.sleep(30)
        game = [p for p in descendants(reaper) if comm(p)] if reaper else []
        carrying = [p for p in game if mapped(p) or LIBRARY_NAME in environ(p).get("LD_PRELOAD", "")]
        tools = {comm(p) for p in descendants(steam) if p not in game and environ(p).get("SteamAppId") == app and mapped(p)}
        shown = [v["title"] for v in wf.windows() if v["id"] not in before]
        run.check(f"game-{kind}-{app}-runs-clean", len(game) > 1 and not carrying,
                  f"game={sorted({comm(p) for p in game})[:10]} carrying={carrying} tools_mapping={sorted(tools)} "
                  f"new_windows={shown}")
        if game:
            print(subprocess.run(["ps", "-o", "pid,pgid,args", "-p", ",".join(map(str, game))], capture_output=True,
                                 text=True, timeout=5).stdout[:1500], flush=True)
            subprocess.run(["kill", *map(str, reversed(game))], timeout=5)
        time.sleep(10)


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if "--session" in sys.argv:
        return session(Path(os.environ["XDG_RUNTIME_DIR"]))
    keep = os.environ.get("STEAM_DROPS_KEEP")
    with tempfile.TemporaryDirectory(prefix="mavernix-real-steam-", dir=keep, delete=not keep) as folder:
        return private_session(folder, __file__, sys.argv[1:4], 3, 1500)


if __name__ == "__main__":
    sys.exit(main())
