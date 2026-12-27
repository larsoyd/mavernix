# a title bar over a strip of tabs keeps its own fill down to its last row and draws no line
# usage: test_tab_bar.py FRAME_CLIENT DECORATION_PLUGIN_DIR
import os
import sys
from pathlib import Path

from test_frame_protocol import Client
from wayfire_session import JOINED, NORMAL, joined_theme, region, rerun_private, wayfire

here = Path(__file__).resolve().parent
LINE, CLIENT = (0xb8, 0xb8, 0xb8), (128, 128, 128)
# window, what its desktop entry says, the rows of its title bar
WINDOWS = [
    ("bar-tabs", "X-Mavernix-JoinedToolBar=tabs", [NORMAL] * 28),
    ("bar-joined", "X-Mavernix-JoinedToolBar=true", [JOINED] * 28 + [LINE]),
    ("bar-apart", "", [NORMAL] * 28 + [LINE]),
]


def session():
    entries = Path(os.environ["HOME"]) / ".local/share/applications"
    entries.mkdir(parents=True)
    for name, line, _ in WINDOWS:
        (entries / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=true\n{line}\n")
    ini = ("[core]\nplugins = ipc ipc-rules stipc themed-decoration\nxwayland = false\n"
           "preferred_decoration_mode = server\n"
           f"[themed-decoration]\ntheme = {joined_theme(os.environ['XDG_RUNTIME_DIR'])}\n")
    failures, clients = [], []
    try:
        with wayfire(ini, failures) as compositor:
            try:
                for name, _, want in WINDOWS:
                    clients.append(Client(name))
                    views = compositor.wait_views([name])
                    if not views:
                        raise AssertionError(f"no mapped window {name}")
                    box = views[name]["geometry"]
                    strip = region(box["x"] + box["width"] * .8, box["y"], 1, 40)
                    rows = [strip.getpixel((0, y)) for y in range(40)]
                    # the theme lights the top row
                    bar = rows[1:rows.index(CLIENT)] if CLIENT in rows else rows
                    ok = bar == want[1:]
                    print(f"[tab-bar] window={name} rows={len(bar) + 1} last={bar[-1]} {'ok' if ok else 'FAIL'}", flush=True)
                    if not ok:
                        failures.append(f"{name}: rows={rows}")
            finally:
                for client in clients:
                    client.close()
            if compositor.process.poll() is not None:
                failures.append(f"compositor died exit={compositor.process.returncode}")
    except (AssertionError, OSError, RuntimeError) as error:
        failures.append(f"{type(error).__name__}: {error}")
    print(f"[tab-bar] result windows={len(WINDOWS)} failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[tab-bar] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    rerun_private(__file__, sys.argv[1:3], 30,
                  dict(FRAME_CLIENT=str(Path(sys.argv[1]).resolve()), WAYFIRE_PLUGIN_PATH=str(Path(sys.argv[2]).resolve()),
                       XDG_DATA_DIRS="/usr/share",
                       WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata")))
