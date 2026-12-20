"""Takes the Steam drops library, which older versions put in front of Steam,
back out of Steam's launchers, and removes the copy of the system launcher
they made for it unless the user changed it.

undo_steam_drops.py
"""

import os
import re
import sys
import tempfile
from pathlib import Path

OURS = re.compile(r"env LD_PRELOAD=\S*/libmavernix-steam-drops\.so ")
MARK = "X-Mavernix-Steam-Drops=copy\n"


def write(path, text):
    mode = path.stat().st_mode & 0o7777
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        out.write(text)
    os.chmod(out.name, mode)
    os.replace(out.name, path)


def system_entry(env):
    for folder in env.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        entry = Path(folder) / "applications" / "steam.desktop"
        if folder and entry.is_file():
            return entry
    return None


def apply(env=os.environ):
    home = Path(env["HOME"])
    data = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    original = system_entry(env)
    report = []
    for path in (data / "applications" / "steam.desktop", config / "autostart" / "steam.desktop"):
        if not path.is_file():
            continue
        before = path.read_text()
        after = OURS.sub("", before)
        if MARK in after:
            after = after.replace(MARK, "", 1)
            if original and after == original.read_text():
                path.unlink()
                report.append(f"[steam-drops] file={path} result=removed_copy")
                continue
        if after != before:
            write(path, after)
            report.append(f"[steam-drops] file={path} result=taken_out")
    return report


if __name__ == "__main__":
    for line in apply():
        print(line, flush=True)
    sys.exit(0)
