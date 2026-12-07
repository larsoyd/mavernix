#!/usr/bin/env python3
"""Draw an office document's first page for Dolphin's previews.

usage: office_preview.py DOCUMENT OUTPUT SIZE
       office_preview.py enable-in-dolphin DOLPHINRC MARKER
"""

import io
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

PLUGIN = "mavernix-office"
BUILTIN = "opendocumentthumbnail"
SAVED = ("Thumbnails/thumbnail.png", "docProps/thumbnail.jpeg", "docProps/thumbnail.png")


def first_page(document, side):
    with tempfile.TemporaryDirectory() as scratch:
        page = Path(scratch) / "page.png"
        try:
            drawn = subprocess.run(["wordcraft-cli", "render", str(document), str(page), "--page", "1",
                                    "--scale", f"{side / 600:.3f}"], capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as error:
            return None, str(error)
        if drawn.returncode != 0 or not page.exists():
            return None, drawn.stderr.decode(errors="replace").strip()[-200:]
        with Image.open(page) as picture:
            return picture.convert("RGBA"), None


def saved_picture(document):
    try:
        with zipfile.ZipFile(document) as archive:
            for name in SAVED:
                if name in archive.namelist():
                    return Image.open(io.BytesIO(archive.read(name))).convert("RGBA")
    except (OSError, zipfile.BadZipFile):
        return None
    return None


def make_thumbnail(document, output, side):
    picture, why = first_page(document, side)
    source = "wordcraft"
    if picture is None:
        picture, source = saved_picture(document), "saved"
    if picture is None:
        print(f"[office-preview] result=failed file={document} reason={why!r}", file=sys.stderr)
        return 1
    picture.thumbnail((side, side))
    picture.save(output, "PNG")
    print(f"[office-preview] file={document} source={source} size={picture.size}", file=sys.stderr)
    return 0


def enable_in_dolphin(rc_path, marker):
    rc, marker = Path(rc_path), Path(marker)
    if marker.exists() or not rc.exists():
        return 0
    text = rc.read_text()
    section = re.search(r"^\[PreviewSettings\]\n((?:(?!\[).*\n?)*)", text, re.M)
    plugins = section and re.search(r"^Plugins=(.*)$", section[1], re.M)
    if not plugins:
        return 0
    # kio always prefers its own office plugin so ours only runs in its place
    names = [PLUGIN if name == BUILTIN else name for name in plugins[1].split(",")]
    if PLUGIN not in names:
        names.append(PLUGIN)
    start, end = section.start(1) + plugins.start(1), section.start(1) + plugins.end(1)
    rc.write_text(text[:start] + ",".join(names) + text[end:])
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    print(f"[office-preview] dolphin previews plugin={PLUGIN} added", file=sys.stderr)
    return 0


def main(arguments):
    if len(arguments) == 3 and arguments[0] == "enable-in-dolphin":
        return enable_in_dolphin(arguments[1], arguments[2])
    if len(arguments) == 3:
        return make_thumbnail(arguments[0], arguments[1], int(arguments[2]))
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
