"""Takes away what Wine put in the user's menus for a prefix that is gone.

    python keep_wine_entries.py [once]

Wine's winemenubuilder writes a desktop entry for every Start menu shortcut
and file handler of a prefix, with a menu file and menu folders for each
shortcut and a file type for extensions the system does not know. Deleting
the prefix leaves them all behind, and the app grid then lists programs that
cannot start. An entry whose prefix (WINEPREFIX, else ~/.wine) no longer
exists is moved to $XDG_STATE_HOME/mavernix/removed-wine-entries, with the
menu files and folders and the file types nothing else uses, and the desktop
and type databases are brought up to date. Entries of a living prefix, or of
one on a drive that is not there, are never touched.

Runs at login and while the session runs, when a prefix it saw is deleted or
moved, or a single time with once.
"""

import ctypes
import fcntl
import os
import re
import select
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

QUIET_S = 2.0
IDLE_CHECK_S = 5.0
TOOL_TIMEOUT_S = 60
FSTAB = Path("/etc/fstab")
# where removable drives are mounted, a prefix there may only be unplugged
MEDIA_ROOTS = (Path("/media"), Path("/run/media"), Path("/mnt"))

IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO = 0x8, 0x40, 0x80
IN_CREATE, IN_DELETE, IN_DELETE_SELF, IN_MOVE_SELF = 0x100, 0x200, 0x400, 0x800
IN_NONBLOCK, IN_CLOEXEC = 0x800, 0x80000
FOLDER_CHANGES = IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE
PREFIX_GOES = IN_DELETE_SELF | IN_MOVE_SELF


def say(text):
    print(f"[wine-entries] {text}", file=sys.stderr, flush=True)


def home_folder(variable, fallback):
    return Path(os.environ.get(variable) or Path.home() / fallback)


def applications():
    return home_folder("XDG_DATA_HOME", ".local/share") / "applications"


def merged_menus():
    return home_folder("XDG_CONFIG_HOME", ".config") / "menus" / "applications-merged"


def menu_folders():
    return home_folder("XDG_DATA_HOME", ".local/share") / "desktop-directories"


def mime_folder():
    return home_folder("XDG_DATA_HOME", ".local/share") / "mime"


def backup_root():
    return home_folder("XDG_STATE_HOME", ".local/state") / "mavernix" / "removed-wine-entries"


def unescape(value):
    """A desktop entry string value as it is meant."""
    return re.sub(r"\\(.)", lambda found: {"s": " ", "n": "\n", "t": "\t", "r": "\r"}.get(found[1], found[1]), value)


def entry_keys(path):
    """The keys of the [Desktop Entry] group, or None when the file cannot be read."""
    try:
        lines = path.read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    keys, inside = {}, False
    for line in lines:
        if line.startswith("["):
            inside = line.strip() == "[Desktop Entry]"
        elif inside and "=" in line:
            key, value = line.split("=", 1)
            keys.setdefault(key.strip(), value.strip())
    return keys


def wine_prefix(keys):
    """The prefix a Wine entry runs in, None for an entry that is not Wine's."""
    try:
        words = shlex.split(unescape(keys.get("Exec", "")))
    except ValueError:
        return None
    named = None
    if words[:1] == ["env"] and len(words) > 1 and words[1].startswith("WINEPREFIX="):
        named = words[1].removeprefix("WINEPREFIX=")
        words = words[2:]
    if not words or os.path.basename(words[0]) != "wine":
        return None
    return Path(named or os.environ.get("WINEPREFIX") or Path.home() / ".wine")


def mount_points():
    """Where fstab mounts file systems."""
    try:
        lines = FSTAB.read_text().splitlines()
    except OSError:
        return []
    points = []
    for line in lines:
        fields = line.split()
        if len(fields) >= 2 and not fields[0].startswith("#"):
            points.append(Path(re.sub(r"\\([0-7]{3})", lambda found: chr(int(found[1], 8)), fields[1])))
    return points


def gone(prefix):
    """True only when the prefix is missing from a file system that is there."""
    if prefix.exists():
        return False
    if any(prefix.is_relative_to(root) for root in MEDIA_ROOTS):
        return False
    return not any(prefix.is_relative_to(point) and point != Path("/") and not os.path.ismount(point)
                   for point in mount_points())


def entry_id(path):
    return str(path.relative_to(applications())).replace("/", "-")


def menu_parts(path):
    """The entries and folders a menu file names."""
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError):
        return None
    return set(re.findall(r"<Filename>([^<]*)</Filename>", text)), set(re.findall(r"<Directory>([^<]*)</Directory>", text))


def mime_types(path):
    try:
        return set(re.findall(r'<mime-type\s+type="([^"]*)"', path.read_text()))
    except (OSError, UnicodeDecodeError):
        return set()


class Cleaning:
    def __init__(self):
        self.backup = backup_root() / time.strftime("%Y-%m-%dT%H-%M-%S")
        self.counts = {"entries": 0, "menus": 0, "folders": 0, "types": 0}

    def take(self, path, kind, base):
        destination = self.backup / path.relative_to(base.parent)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, destination)
        self.counts[kind] += 1


def wine_entries():
    """Every desktop entry Wine made, with its prefix."""
    found = []
    for path in sorted(applications().rglob("*.desktop")):
        keys = entry_keys(path)
        prefix = wine_prefix(keys) if keys is not None else None
        if prefix is not None:
            found.append((path, keys, prefix))
    return found


def clean():
    """Takes away what gone prefixes left, and gives the prefixes still living."""
    cleaning = Cleaning()
    living = set()
    remaining_types = set()
    for path, keys, prefix in wine_entries():
        if gone(prefix):
            say(f"action=removed prefix={prefix} entry={path}")
            cleaning.take(path, "entries", applications())
        else:
            living.add(prefix)
            remaining_types.update(kind for kind in keys.get("MimeType", "").split(";") if kind)

    ids = {entry_id(path) for path in applications().rglob("*.desktop")}
    used_folders = set()
    for menu in sorted(merged_menus().glob("*.menu")):
        parts = menu_parts(menu)
        if parts is None:
            continue
        names, folders = parts
        if menu.name.startswith("wine-") and not names & ids:
            say(f"action=removed menu={menu}")
            cleaning.take(menu, "menus", merged_menus())
        else:
            used_folders |= folders
    for folder in sorted(menu_folders().glob("wine-*.directory")):
        if folder.name not in used_folders:
            cleaning.take(folder, "folders", menu_folders())
    packages = mime_folder() / "packages"
    for package in sorted(packages.glob("x-wine-extension-*.xml")):
        if not mime_types(package) & remaining_types:
            cleaning.take(package, "types", packages)

    # deepest first, so a folder emptied of folders goes too
    for folder in sorted((path for path, _, _ in os.walk(applications() / "wine")), reverse=True):
        if not os.listdir(folder):
            os.rmdir(folder)
    if cleaning.counts["entries"]:
        refresh(["update-desktop-database", "-q", str(applications())])
    if cleaning.counts["types"]:
        refresh(["update-mime-database", str(mime_folder())])
    say("action=cleaned " + " ".join(f"{kind}={count}" for kind, count in cleaning.counts.items()))
    return living


def refresh(command):
    if shutil.which(command[0]) is None:
        say(f"action=refresh_failed tool={command[0]} reason='not installed'")
        return
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=TOOL_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        say(f"action=refresh_failed tool={command[0]} reason='timeout {TOOL_TIMEOUT_S} s'")
        return
    if result.returncode != 0:
        say(f"action=refresh_failed tool={command[0]} exit={result.returncode} reason={result.stderr.strip()!r}")


class Watch:
    """inotify on the entry folders and on each living prefix, added before each look so no change is missed."""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")

    def add(self, paths, mask):
        """The paths that could not be watched, each with why."""
        missed = {}
        for path in paths:
            if self.libc.inotify_add_watch(self.fd, os.fsencode(path), mask) < 0:
                missed[path] = os.strerror(ctypes.get_errno())
        return missed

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


def watched_folders():
    """The entry folders with all below them, or where they will appear."""
    folders = [nearest(merged_menus())]
    if applications().is_dir():
        folders += [Path(path) for path, _, _ in os.walk(applications())]
    else:
        folders.append(nearest(applications()))
    return folders


def session_alive():
    runtime, display = os.environ.get("XDG_RUNTIME_DIR"), os.environ.get("WAYLAND_DISPLAY")
    return not runtime or not display or Path(runtime, display).exists()


def take_lock():
    """The open lock file, or None when another keeper holds it."""
    lock = open(Path(os.environ["XDG_RUNTIME_DIR"]) / "mavernix-wine-entries.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    return lock


def watch():
    watcher = Watch()
    while session_alive():
        watcher.add(watched_folders(), FOLDER_CHANGES)
        living = clean()
        missed = watcher.add(living, PREFIX_GOES)
        # a prefix that went since the look is looked at again at once
        if any(gone(prefix) for prefix in missed):
            continue
        for prefix, reason in missed.items():
            say(f"action=unwatched prefix={prefix} reason={reason!r}")
        say(f"action=watching prefixes={len(living)}")
        while session_alive() and not watcher.wait(IDLE_CHECK_S):
            pass
        while watcher.wait(QUIET_S):
            pass


def main():
    if sys.argv[1:] not in ([], ["once"]):
        sys.exit(__doc__)
    if sys.argv[1:] == ["once"]:
        clean()
        return
    lock = take_lock()
    if lock is None:
        say("action=already_kept")
        return
    watch()


if __name__ == "__main__":
    main()
