"""Puts the drops library in front of Steam in its launchers, or takes it out.

steam_drops.py on|off
"""

import os
import re
import sys
import tempfile
from pathlib import Path

import paths

LIBRARY = paths.LIBRARY_DIR / "steam-drops" / "libmavernix-steam-drops.so"
OURS = re.compile(r"env LD_PRELOAD=\S*/libmavernix-steam-drops\.so ")
MARK = "X-Mavernix-Steam-Drops=copy\n"


def words(command):
    """Start offsets and words of a desktop entry command, quotes taken off."""
    for found in re.finditer(r'"((?:[^"\\]|\\.)*)"|(\S+)', command):
        yield found.start(), found.group(1) if found.group(1) is not None else found.group(2)


def insert(command):
    for start, word in words(command):
        if word.rsplit("/", 1)[-1] == "steam":
            return command[:start] + f"env LD_PRELOAD={LIBRARY} " + command[start:]
    return None


def rewrite(text, on):
    """The entry with ours taken out of every command, and put back in front of Steam when on, or a refusal."""
    lines = []
    for line in OURS.sub("", text).splitlines(keepends=True):
        if on and line.startswith("Exec="):
            if "LD_PRELOAD=" in line:
                return None, "launcher_sets_preload"
            command = insert(line[5:])
            if command is None:
                return None, "no_steam_command"
            line = "Exec=" + command
        lines.append(line)
    return "".join(lines), None


def write(path, text):
    mode = path.stat().st_mode & 0o7777 if path.exists() else 0o644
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


def apply(on, env=os.environ):
    home = Path(env["HOME"])
    data = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    launchers = [data / "applications" / "steam.desktop", config / "autostart" / "steam.desktop"]
    report = []
    reason = None
    if on and env.get("LD_PRELOAD"):
        reason = "session_sets_preload"
    elif on and not LIBRARY.is_file():
        reason = "library_missing"
    if reason:
        on = False
        report.append(f"[steam-drops] refused: {reason} launchers=restored")
    original = system_entry(env)
    if on and not launchers[0].exists() and original:
        launchers[0].parent.mkdir(parents=True, exist_ok=True)
        write(launchers[0], original.read_text().replace("[Desktop Entry]\n", "[Desktop Entry]\n" + MARK, 1))
    for path in launchers:
        if not path.is_file():
            continue
        before = path.read_text()
        after, refused = rewrite(before, on)
        if refused:
            report.append(f"[steam-drops] refused: {refused} file={path}")
            continue
        if not on and MARK in after:
            after = after.replace(MARK, "", 1)
            if original and after == original.read_text():
                path.unlink()
                report.append(f"[steam-drops] file={path} result=removed_copy")
                continue
        if after != before:
            write(path, after)
            report.append(f"[steam-drops] file={path} result={'on' if on else 'off'}")
    return report


def main(argv):
    if len(argv) != 2 or argv[1] not in ("on", "off"):
        print("usage: steam_drops.py on|off", file=sys.stderr)
        return 2
    for line in apply(argv[1] == "on"):
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
