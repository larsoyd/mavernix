"""Gives the Craft apps the desktop theme, in the folder they share.

    python link_craft_style.py [THEME_FOLDER]

The theme joins the apps' library and shows wherever the user has picked no
other. Without THEME_FOLDER it goes again, and the user's own choices stay.
"""

import copy
import fcntl
import json
import os
import sys
import time
from pathlib import Path

THEME_ID = "mavernix"
OWN_THEMES = "craft."
OTHER = {"light": "dark", "dark": "light"}
NEWEST_FORMAT = 2
PARTS = {"revision": int, "library_revision": int, "suite": dict, "apps": dict, "shown": list, "favorites": list, "adopted": list}
LEFT_OUT_WHEN_EMPTY = ("apps", "favorites", "adopted")
LOCK_SECONDS = 2
# this one keeps its earlier look as a choice of its own unless it is marked as asked already
KEEPS_ITS_LOOK = "designcraft"
# this one writes its own defaults down for all the apps when it first starts, with nothing picked
WRITES_DEFAULTS = "filmcraft"
ITS_DEFAULTS = {"theme": {"dark": "craft.studio", "light": "craft.pro"}, "mode": "dark", "contrast": "standard"}


class Unusable(Exception):
    pass


def shared_folder():
    """The folder all the apps read, or None when they are told to share nothing."""
    told = os.environ.get("CRAFT_SUITE_DIR")
    if told is not None:
        return Path(told) if told else None
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ArtCraft/themes"


def write_whole(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    temporary.write_text(text)
    temporary.replace(path)


def lock(folder):
    """The apps' own lock on their choices, held until the file is closed."""
    file = open(folder / "selection.lock", "a")
    deadline = time.monotonic() + LOCK_SECONDS
    while True:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return file
        except BlockingIOError:
            if time.monotonic() > deadline:
                file.close()
                raise Unusable(f"{folder} is busy, an app is writing there") from None
            time.sleep(0.02)


def read_choices(path):
    """What the user picked, in the newest form and with every one of PARTS there."""
    try:
        choices = json.loads(path.read_text()) if path.exists() else {"schema_version": NEWEST_FORMAT}
    except ValueError as error:
        raise Unusable(f"{path}: {error}") from None
    version = choices.get("schema_version") if isinstance(choices, dict) else None
    if version not in range(1, NEWEST_FORMAT + 1):
        raise Unusable(f"{path} has a form this desktop does not know")
    lists_shown = choices.get("shown") is not None
    for part, kind in PARTS.items():
        if choices.get(part) is None:
            choices[part] = kind()
        if type(choices[part]) is not kind:
            raise Unusable(f'{path}: "{part}" is not a {kind.__name__}')
    for entry in (choices["suite"], *choices["apps"].values()):
        slots = (entry.get("theme") or {}) if isinstance(entry, dict) else None
        if version == 1 and isinstance(slots, str):
            # one name stood for both modes
            slots = dict.fromkeys(OTHER, slots)
        if not isinstance(slots, dict):
            raise Unusable(f"{path}: {entry!r} is not a choice of theme")
        entry["theme"] = slots
    if not lists_shown:
        in_use = {choices["suite"]["theme"].get(mode) for mode in OTHER} - {None}
        choices["shown"] = sorted(name for name in in_use if not name.startswith(OWN_THEMES))
    return choices | {"schema_version": NEWEST_FORMAT}


def show(choices, variant):
    """Puts the theme where the user has none, and takes it from the other mode after a switch."""
    suite, slots = choices["suite"], choices["suite"]["theme"]
    if str(choices.get("written_by")).startswith(WRITES_DEFAULTS) and ITS_DEFAULTS.items() <= suite.items():
        slots.clear()
        del suite["mode"]
    switched = slots.get(OTHER[variant]) == THEME_ID
    if switched:
        del slots[OTHER[variant]]
    slots[variant] = slots.get(variant) or THEME_ID
    if slots[variant] == THEME_ID and (not suite.get("mode") or (switched and suite["mode"] == OTHER[variant])):
        suite["mode"] = variant
    choices["shown"] = sorted({*choices["shown"], THEME_ID})
    if KEEPS_ITS_LOOK not in choices["apps"]:
        choices["adopted"] = sorted({*choices["adopted"], KEEPS_ITS_LOOK})


def hide(choices):
    if KEEPS_ITS_LOOK not in choices["apps"]:
        choices["adopted"] = [app for app in choices["adopted"] if app != KEEPS_ITS_LOOK]
    for entry in (choices["suite"], *choices["apps"].values()):
        ours = [mode for mode in OTHER if entry["theme"].get(mode) == THEME_ID]
        for mode in ours:
            del entry["theme"][mode]
        if entry.get("mode") in ours:
            del entry["mode"]
    for part in ("shown", "favorites"):
        choices[part] = [name for name in choices[part] if name != THEME_ID]


def as_the_apps_write_it(choices):
    """The file's text, without the parts and choices the apps leave out when empty."""
    def filled(entry):
        return {key: value for key, value in entry.items() if key != "theme" or value}

    apps = {app: filled(entry) for app, entry in choices["apps"].items() if filled(entry)}
    choices = choices | {"suite": filled(choices["suite"]), "apps": apps, "written_by": THEME_ID}
    return json.dumps({part: value for part, value in choices.items() if value or part not in LEFT_OUT_WHEN_EMPTY}, indent=2) + "\n"


def bring_up_to_date(folder, theme):
    """The apps' library and choices with `theme`, a theme file's text, or without it."""
    path, library = folder / "selection.json", folder / "library" / f"{THEME_ID}.json"
    before = read_choices(path)
    choices = copy.deepcopy(before)
    if theme:
        show(choices, json.loads(theme)["variants"])
    else:
        hide(choices)

    new_library = theme != (library.read_text(errors="replace") if library.exists() else None)
    if new_library and theme:
        write_whole(library, theme)
    elif new_library:
        library.unlink()
    if new_library or choices != before:
        # open apps look again only when these go up
        choices["revision"] += 1
        choices["library_revision"] += new_library
        write_whole(path, as_the_apps_write_it(choices))


def main():
    folder = shared_folder()
    theme = (Path(sys.argv[1]) / "craft/theme.json").read_text() if len(sys.argv) > 1 else None
    if folder is None or not (theme or folder.exists()):
        return
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with lock(folder):
            bring_up_to_date(folder, theme)
    except (Unusable, OSError) as error:
        sys.exit(f"link_craft_style: {error}")


if __name__ == "__main__":
    main()
