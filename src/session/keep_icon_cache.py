"""Keeps the icon caches of the user's icon folders valid.

    python keep_icon_cache.py [once]

Qt and GTK ignore a cache older than any folder below it and look for each
icon file by file. Kept are $XDG_DATA_HOME/icons/hicolor, where icons named
with a space or a letter outside ASCII (which the cache tool refuses) are
renamed and the user's desktop entries follow, and the icon themes the Theme
Installer made. Runs at login and after changes, or a single time with once.
"""

import ctypes
import fcntl
import os
import select
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ICON_SUFFIXES = (".png", ".svg", ".svgz", ".xpm")
QUIET_S = 2.0
IDLE_CHECK_S = 5.0
TOOL_TIMEOUT_S = 60

IN_ATTRIB, IN_CLOSE_WRITE = 0x4, 0x8
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
IN_NONBLOCK, IN_CLOEXEC = 0x800, 0x80000
WATCHED = IN_CLOSE_WRITE | IN_ATTRIB | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE


def say(text):
    print(f"[icon-cache] {text}", file=sys.stderr, flush=True)


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def user_icons():
    return data_home() / "icons" / "hicolor"


def themes_home():
    return data_home() / "mavernix" / "themes"


def theme_icons():
    return sorted(folder for folder in themes_home().glob("*/share/icons/*") if (folder / "index.theme").is_file())


def cacheable(name):
    return all(33 <= ord(letter) < 127 for letter in name)


def cacheable_name(name):
    """Accents dropped from their letters, anything else the cache refuses becomes a dash."""
    letters = [letter for letter in unicodedata.normalize("NFKD", name) if not unicodedata.combining(letter)]
    return "".join(letter if cacheable(letter) else "-" for letter in letters)


def folders_in(folder):
    """The folder and all below it, through links as the toolkits go."""
    return [Path(path) for path, _, _ in os.walk(folder, followlinks=True)]


def icon_files(folder):
    for path, _, names in os.walk(folder, followlinks=True):
        for name in names:
            if name.endswith(ICON_SUFFIXES):
                yield Path(path, name)


def rename_uncacheable(folder):
    """Old icon name to new, for every icon renamed."""
    renamed = {}
    for path in list(icon_files(folder)):
        if cacheable(path.stem):
            continue
        new_stem = cacheable_name(path.stem)
        os.replace(path, path.with_name(new_stem + path.suffix))
        renamed[path.stem] = new_stem
    return renamed


def desktop_folder():
    """XDG_DESKTOP_DIR from user-dirs.dirs, read as xdg-user-dirs writes it."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        lines = (config / "user-dirs.dirs").read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() == "XDG_DESKTOP_DIR":
            value = value.strip().strip('"').replace("$HOME", str(Path.home()))
            return Path.home() / value
    return Path.home() / "Desktop"


def entries():
    """The user's desktop entries, Wine's included, and the launchers on the desktop."""
    yield from (data_home() / "applications").rglob("*.desktop")
    yield from desktop_folder().glob("*.desktop")


def point_entries(renamed):
    """Desktop entries whose Icon= named a renamed icon, now naming the new one."""
    changed = []
    for entry in entries():
        try:
            with open(entry, newline="") as file:
                lines = file.read().splitlines(keepends=True)
        except (OSError, UnicodeDecodeError):
            continue
        new_lines = []
        for line in lines:
            key, separator, value = line.partition("=")
            old = value.rstrip("\r\n")
            if separator and key.strip() == "Icon" and old in renamed:
                line = f"{key}={renamed[old]}{value[len(old):]}"
            new_lines.append(line)
        if new_lines != lines:
            unfinished = entry.with_name(f".{entry.name}.{os.getpid()}.new")
            with open(unfinished, "w", newline="") as file:
                file.write("".join(new_lines))
            os.chmod(unfinished, entry.stat().st_mode & 0o7777)
            os.replace(unfinished, entry)
            changed.append(entry)
    return changed


def stale(folder):
    cache = folder / "icon-theme.cache"
    if not cache.exists():
        return any(True for _ in icon_files(folder))
    cache_time = cache.stat().st_mtime_ns
    return any(path.stat().st_mtime_ns > cache_time for path in folders_in(folder))


def rebuild(folder):
    """None when the cache was written, else what went wrong."""
    try:
        result = subprocess.run(["gtk-update-icon-cache", "--force", "--ignore-theme-index", "--quiet", str(folder)],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TOOL_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as error:
        problem = str(error)
    else:
        problem = None if result.returncode == 0 else (result.stderr.strip() or f"exit {result.returncode}")
    if problem is not None:
        # a refused cache is left half written beside the old one
        (folder / ".icon-theme.cache").unlink(missing_ok=True)
    return problem


def keep(folder, renames):
    """Rebuilds the cache when it is out of date, first renaming what it cannot hold when renames.
    False when it could not."""
    if not stale(folder):
        return True
    started = time.monotonic()
    renamed = rename_uncacheable(folder) if renames else {}
    pointed = point_entries(renamed) if renamed else []
    problem = rebuild(folder)
    took_ms = round((time.monotonic() - started) * 1000)
    for old, new in sorted(renamed.items()):
        say(f"renamed old={old!r} new={new!r}")
    if problem is not None:
        say(f"action=failed folder={folder} renamed={len(renamed)} entries={len(pointed)} ms={took_ms} "
            f"reason={problem!r}")
        return False
    say(f"action=rebuilt folder={folder} renamed={len(renamed)} entries={len(pointed)} ms={took_ms}")
    return True


def keep_all():
    kept = [keep(user_icons(), renames=True)]
    # a made theme's names are the generator's to fix, never renamed under it
    kept += [keep(folder, renames=False) for folder in theme_icons()]
    return all(kept)


class Watch:
    """inotify on folders, each added again after a change so new ones are seen."""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")

    def add(self, folders):
        for folder in folders:
            self.libc.inotify_add_watch(self.fd, os.fsencode(folder), WATCHED)

    def wait(self, seconds):
        """True when something changed within seconds."""
        readable, _, _ = select.select([self.fd], [], [], seconds)
        if not readable:
            return False
        try:
            os.read(self.fd, 65536)
        except BlockingIOError:
            return False
        return True


def nearest(folder):
    """The folder or, while it is missing, the closest one above it that exists."""
    while not folder.is_dir() and folder != folder.parent:
        folder = folder.parent
    return folder


def watched():
    """Every kept folder with all below it, and the folders new ones appear in."""
    folders = [nearest(user_icons().parent), nearest(themes_home())]
    for folder in [user_icons(), *theme_icons()]:
        folders += folders_in(folder)
    return folders


def session_alive():
    runtime, display = os.environ.get("XDG_RUNTIME_DIR"), os.environ.get("WAYLAND_DISPLAY")
    return not runtime or not display or Path(runtime, display).exists()


def take_lock():
    """The open lock file, or None when another keeper holds it."""
    lock = open(Path(os.environ["XDG_RUNTIME_DIR"]) / "mavernix-icon-cache.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    return lock


def watch():
    watcher = Watch()
    watcher.add(watched())
    keep_all()
    while session_alive():
        if not watcher.wait(IDLE_CHECK_S):
            continue
        while watcher.wait(QUIET_S):
            pass
        watcher.add(watched())
        keep_all()


def main():
    if sys.argv[1:] not in ([], ["once"]):
        sys.exit(__doc__)
    if sys.argv[1:] == ["once"]:
        sys.exit(0 if keep_all() else 1)
    lock = take_lock()
    if lock is None:
        say("action=already_kept")
        return
    watch()


if __name__ == "__main__":
    main()
