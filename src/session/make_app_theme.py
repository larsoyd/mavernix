"""Writes themes for application toolkits from a desktop theme.

    python make_app_theme.py THEME_DIRECTORY OUTPUT_DIRECTORY [--icon-theme NAME]

--icon-theme is the icon theme the user picked, in place of the theme's.

Translates the theme's [controls] table into a Kvantum theme for Qt and a
gtk.css for GTK 3 and 4, plus KDE and GTK settings, written to:

    OUTPUT/share/themes/DesktopTheme/Kvantum/DesktopTheme.svg, .kvconfig
    OUTPUT/share/themes/DesktopTheme/gtk-3.0/gtk.css
    OUTPUT/share/themes/DesktopTheme/gtk-4.0/gtk.css
    OUTPUT/share/themes/DesktopTheme/mozilla/titlebar.css
    OUTPUT/share/themes/DesktopTheme/mozilla/global-menu.css
    OUTPUT/share/themes/DesktopTheme/steam/window-buttons.css
    OUTPUT/share/themes/DesktopTheme/craft/theme.json
    OUTPUT/xdg/Kvantum/kvantum.kvconfig      (names the Kvantum theme)
    OUTPUT/xdg/gtk-3.0/settings.ini          (names the icon theme, if any)
    OUTPUT/xdg/kdeglobals                    (the same, and the colours, for KDE's programs)
    OUTPUT/share/color-schemes/DesktopTheme.colors   (the colours as a KDE colour scheme)
    OUTPUT/share/color-schemes/BreezeLight.colors, BreezeDark.colors   (the same, for KDE's "Default")

Each starts from a stock theme (Kvantum's `kvantum_base`, GTK's Adwaita) and
replaces only what the desktop theme describes.
"""

import argparse
import base64
import configparser
import copy
import io
import json
import math
import re
import shutil
import sys
import tomllib
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from craft_theme import craft_theme
from themes import usable_icon_theme, with_pointer_size
from write_interface_settings import wanted_interface_values

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("make_app_theme: Python's Pillow is needed to cut and embed the theme's pictures. "
             "On Arch: sudo pacman -S --needed python-pillow")

# Fixed, so the session's environment never has to change.
APP_THEME_NAME = "DesktopTheme"
POINTS_PER_PIXEL = 72 / 96
# The schemes a KDE program set to "Default" takes outside Plasma, light or
# dark as Qt reports the desktop (KColorSchemeManager). Qt cannot tell here,
# so it is always the light one; both are covered.
KDE_DEFAULT_SCHEMES = {"BreezeLight": "Breeze Light", "BreezeDark": "Breeze Dark"}

KVANTUM_STOCK_DIRECTORY = Path("/usr/share/Kvantum")

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"

# A stretching Kvantum element is nine pictures: (name ending, column, row).
KVANTUM_FRAME_PARTS = [
    ("-topleft", 0, 0), ("-top", 1, 0), ("-topright", 2, 0),
    ("-left", 0, 1), ("", 1, 1), ("-right", 2, 1),
    ("-bottomleft", 0, 2), ("-bottom", 1, 2), ("-bottomright", 2, 2),
]

# Our own element names: the stock theme's are shared with other controls
# that keep the stock look.
KVANTUM_TOOL_BAR_ELEMENT = "desktoptoolbar"
# the space Kvantum leaves between tool bar buttons in qt programs
TOOL_BUTTON_SPACING = 2
# Mavericks tool bar buttons: 8 px from outer edge to content, at least 28 px wide (Calendar's "+")
TOOL_BUTTON_SIDE_PADDING = 8
TOOL_BUTTON_MIN_WIDTH = 28
KVANTUM_TEXT_FIELD_ELEMENT = "desktopfield"
KVANTUM_POPUP_ELEMENT = "desktoppopup"
KVANTUM_TAB_ELEMENT = "desktoptab"
KVANTUM_TOOL_BUTTON_ELEMENT = "desktoptoolbutton"
KVANTUM_TOOL_ARROW_ELEMENT = "desktoptoolarrow"
KVANTUM_SCROLL_TRACK_ELEMENT = "desktopscrolltrack"
KVANTUM_SCROLL_KNOB_ELEMENT = "desktopscrollknob"
KVANTUM_HEADER_ELEMENT = "desktopheader"
KVANTUM_DISCLOSURE_ELEMENT = "desktopdisclosure"
KVANTUM_GROUP_BOX_ELEMENT = "desktopgroup"
KVANTUM_COMBO_BUTTON_ELEMENT = "desktopcombobutton"

KVANTUM_SECTIONS_WITHOUT_LABELS = ("%General", "GeneralColors", "Hacks")

# kvantum label states to the tool button label's own, each a top and bottom
# colour, with _inactive for a window behind others
KVANTUM_LABEL_STATES = {
    "normal": "normal",
    "focus": "normal",        # the pointer over a tool bar button changes nothing
    "press": "pressed",
    "toggle": "pressed",
    "disabled": "disabled",
}

# Kvantum's button states -> the theme's [controls.button] picture. Kvantum
# has no state for the default button.
KVANTUM_BUTTON_STATES = {
    "normal": "normal",
    "focused": "normal",      # pointer over the button: no change
    "pressed": "pressed",
    "toggled": "pressed",     # a button that stays down
    "disabled": "disabled",
}

# The same for checkboxes and radio buttons.
KVANTUM_INDICATOR_STATES = {
    "normal": "normal",
    "focused": "normal",
    "pressed": "pressed",
    "disabled": "disabled",
}


def fail(message):
    sys.exit(f"make_app_theme: {message}")


def smooth_labels(controls):
    """Whether the theme wants labels made the way its window titles are."""
    value = controls.get("label_smoothing", "plain")
    if value not in ("plain", "subpixel"):
        fail(f'label_smoothing is "{value}" in the theme\'s [controls] table, where it can be "plain" or "subpixel"')
    return value == "subpixel"


def double_density(path):
    """The "@2x" version of a picture if the theme has one, else the picture."""
    candidate = path.with_name(f"{path.stem}@2x{path.suffix}")
    return candidate if candidate.is_file() else path


def picture_as_data(image):
    """A picture as the text an SVG file can carry inside itself."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


# --- Kvantum -------------------------------------------------------------------

class KvantumPicture:
    """Kvantum's SVG file: a flat collection of pictures found by their names."""

    def __init__(self, path):
        ElementTree.register_namespace("", SVG_NAMESPACE)
        ElementTree.register_namespace("xlink", XLINK_NAMESPACE)
        self.tree = ElementTree.parse(path)
        self.root = self.tree.getroot()
        # New pictures go in a row below the stock ones.
        self.next_x = 0
        self.new_pictures_y = 5000

    def remove(self, name_pattern):
        """Removes every element whose name matches the pattern, wherever it is."""
        wanted = re.compile(name_pattern)
        for parent in list(self.root.iter()):
            for child in list(parent):
                if wanted.fullmatch(child.get("id", "")):
                    parent.remove(child)

    def copy_state(self, name_pattern, source_state, target_state):
        """Gives every element whose name matches the pattern its `source_state` look in `target_state` too."""
        wanted = re.compile(f"({name_pattern})-{target_state}")
        for parent in list(self.root.iter()):
            for index, child in enumerate(list(parent)):
                match = wanted.fullmatch(child.get("id", ""))
                if match is None:
                    continue
                source = self.root.find(f".//*[@id='{match.group(1)}-{source_state}']")
                if source is None:
                    continue
                twin = copy.deepcopy(source)
                twin.set("id", child.get("id"))
                parent.remove(child)
                parent.insert(index, twin)

    def copy_as(self, name_pattern, old_prefix, new_prefix):
        """Adds a copy of every element whose name matches, renamed from `old_prefix` to `new_prefix`."""
        wanted = re.compile(name_pattern)
        for element in [child for child in self.root.iter() if wanted.fullmatch(child.get("id", ""))]:
            twin = copy.deepcopy(element)
            twin.set("id", new_prefix + element.get("id")[len(old_prefix):])
            self.root.append(twin)

    def add(self, name, image, logical_width, logical_height):
        """Adds a picture under a name, shown at the given size."""
        element = ElementTree.SubElement(self.root, f"{{{SVG_NAMESPACE}}}image")
        element.set("id", name)
        element.set("x", str(self.next_x))
        element.set("y", str(self.new_pictures_y))
        element.set("width", str(logical_width))
        element.set("height", str(logical_height))
        element.set("preserveAspectRatio", "none")
        element.set(f"{{{XLINK_NAMESPACE}}}href", picture_as_data(image))
        self.next_x += logical_width + 4

    def add_nine_parts(self, name, picture_path, slice_edges):
        """Adds a stretching element cut from one picture.

        `slice_edges` is top, right, bottom, left in logical pixels: the
        strips that keep their size.
        """
        image = Image.open(double_density(picture_path)).convert("RGBA")
        logical = Image.open(picture_path).size
        self.add_nine_parts_of(name, image, logical, slice_edges)

    def add_nine_parts_of(self, name, image, logical, slice_edges):
        """The same from an image in memory, shown at the size `logical`."""
        top, right, bottom, left = slice_edges
        density = image.size[0] // logical[0]

        column_edges = [0, left, logical[0] - right, logical[0]]
        row_edges = [0, top, logical[1] - bottom, logical[1]]
        for ending, column, row in KVANTUM_FRAME_PARTS:
            box = (column_edges[column], row_edges[row], column_edges[column + 1], row_edges[row + 1])
            if box[2] == box[0] or box[3] == box[1]:
                continue
            part = image.crop(tuple(edge * density for edge in box))
            self.add(name + ending, part, box[2] - box[0], box[3] - box[1])

    def add_tab_line(self, name, picture_path, line_path, slice_edges):
        """Adds the line between two joined tabs, along the right edge of the tab's end strip.

        Kvantum stretches it over that strip, in three parts. It is the middle
        column of `line_path`, a picture of a tab as tall as the tab's own,
        or without one a line in the colour of the tab picture's rim.
        """
        image = Image.open(double_density(picture_path)).convert("RGBA")
        logical = Image.open(picture_path).size
        density = image.size[0] // logical[0]
        top, right, bottom, _ = slice_edges

        width = right * density
        line = Image.new("RGBA", (width, image.size[1]), (0, 0, 0, 0))
        if line_path is not None:
            art = Image.open(double_density(line_path)).convert("RGBA")
            middle = art.size[0] // 2
            line.paste(art.crop((middle, 0, middle + density, art.size[1])), (width - density, 0))
        else:
            middle_row = image.size[1] // 2
            rim = next(image.getpixel((x, middle_row)) for x in range(image.size[0])
                       if image.getpixel((x, middle_row))[3] > 0)
            # a shadow under the picture is left out
            rows = [y for y in range(image.size[1])
                    if image.getpixel((image.size[0] // 2, y))[3] > 64]
            line.paste(rim, (width - density, rows[0], width, rows[-1] + 1))

        lower_edge = logical[1] - bottom
        self.add(f"{name}-top", line.crop((0, 0, width, top * density)), right, top)
        self.add(name, line.crop((0, top * density, width, lower_edge * density)), right, lower_edge - top)
        self.add(f"{name}-bottom", line.crop((0, lower_edge * density, width, image.size[1])), right, bottom)

    def add_tool_separator(self, name, picture_path, line_path, slice_edges):
        """Adds the 1 px vertical divider along the right edge of a grouped tool bar button."""
        image = Image.open(double_density(picture_path)).convert("RGBA")
        logical = Image.open(picture_path).size
        density = image.size[0] // logical[0]
        top, right, bottom, _ = slice_edges

        width = right * density
        line = Image.new("RGBA", (width, image.size[1]), (0, 0, 0, 0))
        if line_path is not None:
            art = Image.open(double_density(line_path)).convert("RGBA")
            middle = art.size[0] // 2
            strip = art.crop((middle, 0, middle + density, min(art.size[1], image.size[1])))
            # inset 1 logical pixel from the top border, matching Mavericks' segmented separator
            offset = density if strip.size[1] + density <= image.size[1] else 0
            line.paste(strip, (width - density, offset))
        else:
            middle_row = image.size[1] // 2
            rim = next(image.getpixel((x, middle_row)) for x in range(image.size[0])
                       if image.getpixel((x, middle_row))[3] > 0)
            rows = [y for y in range(image.size[1]) if image.getpixel((image.size[0] // 2, y))[3] > 64]
            if rows:
                line.paste(rim, (width - density, rows[0], width, rows[-1] + 1))

        lower_edge = logical[1] - bottom
        self.add(f"{name}-top", line.crop((0, 0, width, top * density)), right, top)
        self.add(name, line.crop((0, top * density, width, lower_edge * density)), right, lower_edge - top)
        self.add(f"{name}-bottom", line.crop((0, lower_edge * density, width, image.size[1])), right, bottom)

    def add_whole(self, name, picture_path):
        """Adds a fixed-size element: one picture, shown at its own size."""
        image = Image.open(double_density(picture_path)).convert("RGBA")
        logical = Image.open(picture_path).size
        self.add(name, image, logical[0], logical[1])

    def write(self, path):
        self.tree.write(path, encoding="utf-8", xml_declaration=True)


# Highlighted items are drawn here from the theme's colours, then stretched
# with one-pixel edges kept.
ITEM_PICTURE_WIDTH = 4
ITEM_PICTURE_HEIGHT = 24
ITEM_PICTURE_EDGES = [1, 1, 1, 1]   # top, right, bottom, left


def color_tuple(text):
    """ "#rrggbb" or "#rrggbbaa" as (red, green, blue, alpha)."""
    digits = text.lstrip("#")
    if len(digits) == 6:
        digits += "ff"
    return tuple(int(digits[index:index + 2], 16) for index in (0, 2, 4, 6))


def kvantum_color(text):
    """A theme colour ("#rrggbb" or "#rrggbbaa") as Kvantum reads it, alpha last and left out when opaque."""
    red, green, blue, alpha = color_tuple(text)
    if alpha == 255:
        return f"#{red:02x}{green:02x}{blue:02x}"
    return f"#{red:02x}{green:02x}{blue:02x}{alpha:02x}"


BAR_PICTURE_WIDTH = 4
BAR_PICTURE_HEIGHT = 32


def css_color(text):
    """A theme colour in a form GTK 3 reads, which takes no eight digit colours."""
    red, green, blue, alpha = color_tuple(text)
    return text[:7] if alpha == 255 else f"rgba({red}, {green}, {blue}, {alpha / 255:.3g})"


def css_fill(fill):
    """A colour or gradient fill as a CSS image, None for a picture."""
    if "color" in fill:
        return f"linear-gradient(to bottom, {css_color(fill['color'])}, {css_color(fill['color'])})"
    if "gradient" not in fill:
        return None
    stops = [css_color(color) for color in fill["gradient"]]
    if "positions" in fill:
        stops = [f"{stop} {position * 100:g}%" for stop, position in zip(stops, fill["positions"])]
    return f"linear-gradient(to bottom, {', '.join(stops)})"


def filled_picture(width, height, fill, top_line=None, bottom_line=None):
    """Draws a fill, optionally with a one-pixel line along top and bottom.

    `fill` is one colour, or two for a run from the top to the bottom.
    """
    colors = [color_tuple(color) for color in fill]
    first, last = colors[0], colors[-1]
    image = Image.new("RGBA", (width, height))
    for row in range(height):
        share = row / (height - 1)
        color = tuple(round(first[part] + (last[part] - first[part]) * share) for part in range(4))
        if row == 0 and top_line is not None:
            color = color_tuple(top_line)
        if row == height - 1 and bottom_line is not None:
            color = color_tuple(bottom_line)
        for column in range(width):
            image.putpixel((column, row), color)
    return image


def item_picture(fill, top_line=None, bottom_line=None):
    return filled_picture(ITEM_PICTURE_WIDTH, ITEM_PICTURE_HEIGHT, fill, top_line, bottom_line)


def read_kvantum_settings(path):
    """Kvantum's settings file: sections of key=value lines, case kept."""
    settings = configparser.RawConfigParser(strict=False)
    settings.optionxform = str  # keep the keys' capital letters
    settings.read(path)
    return settings


def use_stretching_picture(section, element, slice_edges):
    """Makes a section of Kvantum's settings draw a stretching element.

    `slice_edges` is top, right, bottom, left: the strips that keep their
    size, as given to KvantumPicture.add_nine_parts for the same element.
    """
    top, right, bottom, left = slice_edges
    section["frame"] = "true"
    section["frame.element"] = element
    section["interior.element"] = element
    section["frame.top"] = str(top)
    section["frame.right"] = str(right)
    section["frame.bottom"] = str(bottom)
    section["frame.left"] = str(left)
    # Our frames have fixed edges; stock themes may let them grow.
    section["frame.expansion"] = "0"


def raised_label_keys(label, states):
    """Kvantum's text keys for a label drawn top to bottom in two colours."""
    keys = {}
    for kvantum_state in states:
        ours = KVANTUM_LABEL_STATES[kvantum_state]
        for kvantum_suffix, our_suffix in (("", ""), (".inactive", "_inactive")):
            top, bottom = label[ours + our_suffix]
            keys[f"text.{kvantum_state}{kvantum_suffix}.color"] = top
            keys[f"text.{kvantum_state}{kvantum_suffix}.bottom.color"] = bottom
    return keys


def label_shadow_keys(label):
    """The light line one pixel under a raised label, none if the label has no shadow."""
    if "shadow" not in label:
        return {}
    # an alpha of 255 keeps the colour's own, where a base theme's faint one would replace it
    return {"text.shadow": "true", "text.shadow.xshift": "0", "text.shadow.yshift": "1",
            "text.shadow.depth": "1", "text.shadow.color": label["shadow"],
            "text.inactive.shadow.color": label.get("shadow_inactive", label["shadow"]),
            "text.shadow.alpha": "255"}


def center_in_square(image, logical_w, logical_h, square):
    """Centers an indicator image inside a transparent square canvas so Kvantum never stretches it."""
    density = max(1, image.width // logical_w)
    canvas = Image.new("RGBA", (square * density, square * density), (0, 0, 0, 0))
    offset_x = (square * density - image.width) // 2
    offset_y = (square * density - image.height) // 2
    canvas.paste(image, (offset_x, offset_y), image)
    return canvas


def toolbar_down_arrow(path, density=None):
    """Mavericks' crisp 7x5 dark charcoal toolbar dropdown triangle plus emboss from the theme's down arrow."""
    glyph, box = glyph_of(path)
    logical_w, logical_h = box[2] - box[0], box[3] - box[1]
    src_density = max(1, glyph.width // logical_w)
    out_density = src_density if density is None else density
    if out_density != src_density:
        resized = glyph.resize((logical_w * out_density, logical_h * out_density), Image.LANCZOS)
    else:
        resized = glyph.copy()
    # strengthen dark fill alpha to match Mavericks Finder's crisp charcoal toolbar triangle
    pixels = list(resized.getdata())
    boosted = []
    for r, g, b, a in pixels:
        if a > 0 and max(r, g, b) < 120:
            boosted.append((r, g, b, min(235, round(a * 2.55))))
        else:
            boosted.append((r, g, b, a))
    resized.putdata(boosted)
    return resized, (logical_w, logical_h)


def add_tool_button_arrows(picture, tool_button, theme_directory, down_glyph=None):
    """Adds tool buttons' own left and right arrows, dimmed when disabled or in a window behind others,
    and Mavericks' compact 7x5 downward triangle when given, padded to the shared indicator square."""
    sides = {side: tool_button[f"{side}_arrow"] for side in ("left", "right") if f"{side}_arrow" in tool_button}
    if not sides and down_glyph is None:
        return 0
    size = 0
    for art in sides.values():
        size = max(size, *Image.open(theme_directory / art["normal"]).size)
    down_img = None
    down_size = (0, 0)
    if down_glyph is not None:
        down_img, down_size = toolbar_down_arrow(theme_directory / down_glyph)
        size = max(size, *down_size)
    for side, art in sides.items():
        normal_path = theme_directory / art["normal"]
        dimmed_path = theme_directory / art["dimmed"]
        nw, nh = Image.open(normal_path).size
        dw, dh = Image.open(dimmed_path).size
        normal_sq = center_in_square(Image.open(double_density(normal_path)).convert("RGBA"), nw, nh, size)
        dimmed_sq = center_in_square(Image.open(double_density(dimmed_path)).convert("RGBA"), dw, dh, size)
        for state in ("normal", "focused", "pressed", "toggled"):
            picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-{side}-{state}", normal_sq, size, size)
            picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-{side}-{state}-inactive", dimmed_sq, size, size)
        picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-{side}-disabled", dimmed_sq, size, size)
    if down_img is not None:
        picture.copy_as(r"arrow-up-.*", "arrow", KVANTUM_TOOL_ARROW_ELEMENT)
        dimmed = down_img.copy()
        dimmed.putalpha(dimmed.getchannel("A").point(lambda a: round(a * 0.58)))
        normal_sq = center_in_square(down_img, down_size[0], down_size[1], size)
        dimmed_sq = center_in_square(dimmed, down_size[0], down_size[1], size)
        for state in ("normal", "focused", "pressed", "toggled"):
            picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-down-{state}", normal_sq, size, size)
            picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-down-{state}-inactive", dimmed_sq, size, size)
        picture.add(f"{KVANTUM_TOOL_ARROW_ELEMENT}-down-disabled", dimmed_sq, size, size)
    else:
        picture.copy_as(r"arrow-(up|down)-.*", "arrow", KVANTUM_TOOL_ARROW_ELEMENT)
    return size


def button_kvantum_layout(button, theme_directory):
    """Trims transparent side margins off push button art and returns (x0, x1, slice, extra_left, extra_right)."""
    normal = Image.open(theme_directory / button["normal"]).convert("RGBA")
    width, _ = normal.size
    bbox = normal.getchannel("A").getbbox()
    x0, x1 = (bbox[0], bbox[2]) if bbox else (0, width)
    cropped_w = x1 - x0
    v_slice = button.get("gtk_slice", button["slice"])
    top, bottom = v_slice[0], v_slice[2]
    raw_left = max(1, button["slice"][3] - x0)
    raw_right = max(1, button["slice"][1] - (width - x1))
    # keep the rounded corner cap in frame.left/right and move inner padding to text.margin
    cap_left = min(raw_left, 5) if cropped_w > 10 else raw_left
    cap_right = min(raw_right, 5) if cropped_w > 10 else raw_right
    extra_left = max(0, raw_left - cap_left)
    extra_right = max(0, raw_right - cap_right)
    return x0, x1, [top, cap_right, bottom, cap_left], extra_left, extra_right


def cropped_picture(path, box):
    """Crops `path` at double density to logical `box` (x0, y0, x1, y1), returning (image, logical_size)."""
    logical = Image.open(path).size
    image = Image.open(double_density(path)).convert("RGBA")
    density = image.width // logical[0]
    x0, y0, x1, y1 = box
    return image.crop((x0 * density, y0 * density, x1 * density, y1 * density)), (x1 - x0, y1 - y0)


def nothing_picture(picture, element, states):
    """An empty picture under each state's name, so kvantum draws no stock mark there."""
    for state in states:
        picture.add(f"{element}-{state}", Image.new("RGBA", (1, 1), (0, 0, 0, 0)), 1, 1)


def padded_beside(path, before, after):
    """The picture at double density with clear columns added left and right, and its logical size."""
    image = Image.open(double_density(path)).convert("RGBA")
    width, height = Image.open(path).size
    density = image.width // width
    canvas = Image.new("RGBA", (image.width + (before + after) * density, image.height), (0, 0, 0, 0))
    canvas.paste(image, (before * density, 0))
    return canvas, (width + before + after, height)


def add_ring_picture(picture, name, bands):
    """A frame of bands around nothing, band i one pixel wide at distance i from the field."""
    width = len(bands)
    side = 2 * width + 2
    image = Image.new("RGBA", (side * 2, side * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for distance, color in enumerate(bands):
        inset = (width - 1 - distance) * 2
        draw.rectangle((inset, inset, side * 2 - 1 - inset, side * 2 - 1 - inset), outline=color, width=2)
    picture.add_nine_parts_of(name, image, (side, side), [width, width, width, width])


def add_kvantum_mavericks_parts(picture, settings, controls, theme_directory):
    """The control states and parts kvantum can draw from pictures alone."""
    general = settings["%General"]
    button = controls.get("button")
    if button is not None and "default" in button:
        x0, x1, kv_slice, _, _ = button_kvantum_layout(button, theme_directory)
        height = Image.open(theme_directory / button["normal"]).size[1]
        # drawn over the button in every state, and with a patched kvantum per state
        image, logical = cropped_picture(theme_directory / button["default"], (x0, 0, x1, height))
        picture.add_nine_parts_of("button-default", image, logical, kv_slice)
        looks = {"normal": "default", "focused": "default", "pressed": "default_pressed", "toggled": "default_pressed",
                 "disabled": "disabled", "normal-inactive": "default_inactive", "focused-inactive": "default_inactive",
                 "pressed-inactive": "default_pressed", "pulsed": "default_pulsed"}
        for state, key in looks.items():
            file_name = button.get(key, button["default"])
            image, logical = cropped_picture(theme_directory / file_name, (x0, 0, x1, height))
            picture.add_nine_parts_of(f"button-default-{state}", image, logical, kv_slice)
        settings["PanelButtonCommand"]["focusFrame"] = "false"
        if "default_pulsed" in button:
            general["default_button_pulse"] = str(button.get("pulse_ms", 1000))

    for kind in ("checkbox", "radio"):
        indicator = controls.get(kind)
        if indicator is None:
            continue
        for our_value, kvantum_value in (("off", ""), ("on", "checked-"), ("mixed", "tristate-")):
            states = indicator.get(our_value)
            if states is None:
                continue
            for kvantum_state, our_state in KVANTUM_INDICATOR_STATES.items():
                key = "inactive" if our_state == "normal" and "inactive" in states else our_state
                picture.add_whole(f"{kind}-{kvantum_value}{kvantum_state}-inactive",
                                  theme_directory / states.get(key, states["normal"]))

    progress_bar = controls.get("progress_bar")
    if progress_bar is not None:
        if "fill_inactive" in progress_bar:
            picture.remove(r"progress-pattern-normal-inactive")
            picture.add_whole("progress-pattern-normal-inactive", theme_directory / progress_bar["fill_inactive"])
        # the fill repeats along the bar as on os x instead of stretching
        fill_width = Image.open(theme_directory / progress_bar["fill"]).size[0]
        settings["ProgressbarContents"]["interior.x.patternsize"] = str(fill_width)
        for key, element in (("busy", "progress-busy-normal"), ("busy_inactive", "progress-busy-normal-inactive")):
            if key in progress_bar:
                picture.add_whole(element, theme_directory / progress_bar[key])
        speed = progress_bar.get("fill_speed", 0)
        general["progressbar_fill_speed"] = str(speed)
        general["progressbar_busy_speed"] = str(progress_bar.get("busy_speed", speed))
        general["textless_progressbar"] = str(not progress_bar.get("shows_percentage", True)).lower()

    ring = controls.get("focus_ring")
    if ring is not None:
        # bands from the inside out, square like the fields they go round
        add_ring_picture(picture, "textfocusring-normal", ring)
        general["text_focus_ring"] = str(len(ring))

    selection = controls.get("text_selection")
    if selection is not None:
        colors = settings["GeneralColors"]
        colors["text.selection.color"] = selection["color"]
        colors["inactive.text.selection.color"] = selection.get("color_inactive", selection["color"])
        colors["text.selection.text.color"] = selection["text_color"]

    slider = controls.get("slider")
    if slider is not None and "thumb_below" in slider:
        # kvantum draws a ticked knob upright, pointing right, and turns it for a level slider
        for state, key in (("normal", "thumb_below"), ("focused", "thumb_below"), ("pressed", "thumb_below_pressed"),
                           ("disabled", "thumb_below_disabled")):
            path = theme_directory / slider.get(key, slider["thumb_below"])
            width, height = Image.open(path).size
            upright = Image.open(double_density(path)).convert("RGBA").transpose(Image.Transpose.TRANSPOSE)
            picture.add(f"slidercursor-{state}", upright, height, width)
            picture.add_whole(f"slidercursor-tickless-{state}",
                              theme_directory / slider.get(key.replace("_below", ""), slider["thumb"]))
        width, height = Image.open(theme_directory / slider["thumb_below"]).size
        general["slider_handle_width"] = str(height)
        general["slider_handle_length"] = str(width)
        general["tickless_slider_handle_size"] = str(Image.open(theme_directory / slider["thumb"]).size[0])
        if "ticks" in slider:
            for state in ("normal", "disabled", "toggled", "normal-inactive", "toggled-inactive"):
                picture.add_whole(f"slider-tick-{state}", theme_directory / slider["ticks"])

    scroll_bar = controls.get("scroll_bar")
    if scroll_bar is not None:
        # kvantum draws upright bars and turns them for level ones
        track = theme_directory / scroll_bar["track"]
        width, height = Image.open(track).size
        for state in ("normal", "focused", "pressed", "toggled", "disabled"):
            picture.add_nine_parts(f"{KVANTUM_SCROLL_TRACK_ELEMENT}-{state}", track, [0, 0, 0, 0])
        before, after = scroll_bar["thumb_inset"]
        knob, logical = padded_beside(theme_directory / scroll_bar["thumb"], before, after)
        cap = (logical[1] - 1) // 2
        knob_slice = [cap, 0, cap, 0]
        for state in ("normal", "focused", "pressed", "toggled", "disabled"):
            picture.add_nine_parts_of(f"{KVANTUM_SCROLL_KNOB_ELEMENT}-{state}", knob, logical, knob_slice)
        groove = settings["ScrollbarGroove"]
        groove["frame"] = "false"
        groove["interior"] = "true"
        groove["interior.element"] = KVANTUM_SCROLL_TRACK_ELEMENT
        knob_section = settings["ScrollbarSlider"]
        use_stretching_picture(knob_section, KVANTUM_SCROLL_KNOB_ELEMENT, knob_slice)
        knob_section["interior"] = "true"
        knob_section["indicator.size"] = "0"
        general["scroll_width"] = str(width)
        general["scroll_arrows"] = "false"
        general["transient_groove"] = "false"
        general["scrollbar_in_view"] = "false"

    list_header = controls.get("list_header")
    if list_header is not None:
        # finder draws the column it sorts by like the others
        looks = {"normal": "normal", "focused": "normal", "pressed": "pressed", "toggled": "normal",
                 "normal-inactive": "normal", "focused-inactive": "normal", "pressed-inactive": "pressed",
                 "toggled-inactive": "normal"}
        logical = Image.open(theme_directory / list_header["normal"]).size
        for state, key in looks.items():
            key = key if key in list_header else "normal"
            picture.add_nine_parts_of(f"{KVANTUM_HEADER_ELEMENT}-{state}",
                                      header_cell(theme_directory, list_header, key, True), logical,
                                      list_header["slice"])
        section = settings["HeaderSection"]
        use_stretching_picture(section, KVANTUM_HEADER_ELEMENT, list_header["slice"])
        section["interior"] = "true"
        section["text.bold"] = "false"
        for state in ("normal", "focus", "press", "toggle"):
            section[f"text.{state}.color"] = controls.get("text_color", "#000000")
            section[f"text.{state}.inactive.color"] = controls.get("text_color", "#000000")
        # qt asks for a falling arrow on a rising sort, os x shows a rising one
        size = 0
        for our_key, direction in (("up", "down"), ("down", "up")):
            if our_key not in list_header:
                continue
            glyph, box = glyph_of(theme_directory / list_header[our_key])
            size = max(size, box[2] - box[0], box[3] - box[1])
            for state in ("normal", "focused", "pressed", "toggled", "disabled"):
                for ending in ("", "-inactive"):
                    picture.add(f"{KVANTUM_HEADER_ELEMENT}arrow-{direction}-{state}{ending}", glyph,
                                box[2] - box[0], box[3] - box[1])
        if size:
            section["indicator.element"] = f"{KVANTUM_HEADER_ELEMENT}arrow"
            section["indicator.size"] = str(size)

    disclosure = controls.get("disclosure")
    if disclosure is not None:
        for sign, closed in (("plus", "closed"), ("minus", "open")):
            for state, key in (("normal", closed), ("focused", closed), ("pressed", f"{closed}_pressed")):
                path = theme_directory / disclosure.get(key, disclosure[closed])
                for ending in ("", "-inactive"):
                    picture.add_whole(f"{KVANTUM_DISCLOSURE_ELEMENT}-{sign}-{state}{ending}", path)
        section = settings["TreeExpander"]
        section["indicator.element"] = KVANTUM_DISCLOSURE_ELEMENT
        section["indicator.size"] = str(Image.open(theme_directory / disclosure["closed"]).size[0])

    group_box = controls.get("group_box")
    if group_box is not None:
        for state in ("normal", "normal-inactive"):
            picture.add_nine_parts(f"{KVANTUM_GROUP_BOX_ELEMENT}-{state}", theme_directory / group_box["picture"],
                                   group_box["slice"])
        section = settings["GroupBox"]
        use_stretching_picture(section, KVANTUM_GROUP_BOX_ELEMENT, group_box["slice"])
        section["interior"] = "true"
        section["text.bold"] = "false"
        general["groupbox_top_label"] = "true"

    combo_box = controls.get("combo_box")
    if combo_box is not None:
        # the field beside it has no shadow rows under it, so neither may the button
        for state, key in (("normal", "button"), ("focused", "button"), ("pressed", "button_pressed"),
                           ("toggled", "button_pressed"), ("disabled", "button")):
            path = theme_directory / combo_box.get(key, combo_box["button"])
            width, height = Image.open(path).size
            empty = height - Image.open(path).convert("RGBA").getchannel("A").getbbox()[3]
            image = Image.open(double_density(path)).convert("RGBA")
            image = image.crop((0, 0, image.width, image.height - empty * image.width // width))
            top, right, bottom, left = combo_box["slice"]
            picture.add_nine_parts_of(f"{KVANTUM_COMBO_BUTTON_ELEMENT}-{state}", image, (width, height - empty),
                                      [top, right, max(1, bottom - empty), left])
        section = settings["DropDownButton"]
        use_stretching_picture(section, KVANTUM_COMBO_BUTTON_ELEMENT, combo_box["slice"])
        section["interior"] = "true"
        # the picture carries its own arrow
        nothing_picture(picture, f"{KVANTUM_COMBO_BUTTON_ELEMENT}nomark",
                        ("down-normal", "down-focused", "down-pressed", "down-toggled", "down-disabled"))
        section["indicator.element"] = f"{KVANTUM_COMBO_BUTTON_ELEMENT}nomark"
        # keep toolbar arrow size when tool_button set it so MenuButtonPopup tool buttons keep full width
        if "ToolbarButton" not in settings or settings["ToolbarButton"].get("indicator.element") != KVANTUM_TOOL_ARROW_ELEMENT:
            section["indicator.size"] = "1"
        general["combo_as_lineedit"] = "true"
        general["combo_lineedit_button"] = "true"

    stepper = controls.get("stepper")
    if stepper is not None:
        # the halves of one picture, the up one pressed alone and the down one alone
        width, height = Image.open(theme_directory / stepper["normal"]).size
        upper = height // 2
        for button, rows in (("up", (0, upper)), ("down", (upper, height))):
            for state, key in (("normal", "normal"), ("pressed", f"{button}_pressed"), ("disabled", "disabled")):
                path = theme_directory / stepper.get(key, stepper["normal"])
                image = Image.open(double_density(path)).convert("RGBA")
                density = image.width // width
                part = image.crop((0, rows[0] * density, image.width, rows[1] * density))
                picture.add(f"stepper-{button}-{state}", part, width, rows[1] - rows[0])
        general["spin_stepper_width"] = str(width)
        general["spin_stepper_height"] = str(height)
        general["inline_spin_indicators"] = "false"
        general["vertical_spin_indicators"] = "false"


def write_kvantum_theme(theme, theme_directory, output_directory):
    """Writes the theme for Qt applications; returns whether it could."""
    controls = theme["controls"]
    base_name = controls.get("kvantum_base")
    if base_name is None:
        fail("the theme's [controls] table needs kvantum_base, the stock Kvantum theme to start from")
    if not KVANTUM_STOCK_DIRECTORY.is_dir():
        # Skip Qt alone; GTK can still be themed.
        print(f"make_app_theme: Kvantum is not installed ({KVANTUM_STOCK_DIRECTORY} is missing), "
              "so Qt applications keep their own look. To theme them, install Kvantum "
              "(on Arch: sudo pacman -S --needed kvantum).", file=sys.stderr)
        return False
    base_directory = KVANTUM_STOCK_DIRECTORY / base_name
    if not (base_directory / f"{base_name}.svg").is_file():
        fail(f"Kvantum has no stock theme {base_name} in {KVANTUM_STOCK_DIRECTORY}; "
             "check kvantum_base in the theme's [controls] table")

    picture = KvantumPicture(base_directory / f"{base_name}.svg")
    settings = read_kvantum_settings(base_directory / f"{base_name}.kvconfig")

    # Translucent, blurred windows are not inherited from the stock theme.
    general = settings["%General"]
    general["translucent_windows"] = "false"
    general["blurring"] = "false"
    general["popup_blurring"] = "false"
    # overlay scroll bars leave old view pieces in dolphin after a toolbar click on wayland
    general["transient_scrollbar"] = "false"
    # words alone on push buttons, kvantum reads the kdeglobals key on a kde desktop only
    settings["Hacks"]["iconless_pushbutton"] = "true"

    colors = settings["GeneralColors"]
    if "window_color" in controls:
        settings["Window"]["interior"] = "false"
        if "Dialog" in settings:
            settings["Dialog"]["interior"] = "false"
        window_color = kvantum_color(controls["window_color"])
        colors["window.color"] = window_color
        colors["inactive.window.color"] = window_color
        colors["button.color"] = window_color
    if "text_color" in controls:
        # Inactive colours too: left out, Kvantum defaults them to dark.
        text_color = kvantum_color(controls["text_color"])
        for key in ("text.color", "window.text.color", "button.text.color",
                    "inactive.text.color", "inactive.window.text.color"):
            colors[key] = text_color
    if "disabled_text_color" in controls:
        colors["disabled.text.color"] = kvantum_color(controls["disabled_text_color"])
    if "base_color" in controls:
        base_color = kvantum_color(controls["base_color"])
        colors["base.color"] = base_color
        colors["inactive.base.color"] = base_color
        # Stock themes may make file managers' views see-through.
        for hack in ("transparent_dolphin_view", "transparent_pcmanfm_view",
                     "transparent_pcmanfm_sidepane"):
            settings["Hacks"][hack] = "false"
    if "highlight_color" in controls:
        highlight_color = kvantum_color(controls["highlight_color"])
        colors["highlight.color"] = highlight_color
        colors["inactive.highlight.color"] = highlight_color
    if "highlight_text_color" in controls:
        colors["highlight.text.color"] = kvantum_color(controls["highlight_text_color"])

    button = controls.get("button")
    if button is not None:
        picture.remove(r"button-(normal|focused|pressed|toggled|disabled)(-.*)?")
        x0, x1, kv_slice, extra_left, extra_right = button_kvantum_layout(button, theme_directory)
        height = Image.open(theme_directory / button["normal"]).size[1]
        for kvantum_state, our_state in KVANTUM_BUTTON_STATES.items():
            image, logical = cropped_picture(theme_directory / button[our_state], (x0, 0, x1, height))
            picture.add_nine_parts_of(f"button-{kvantum_state}", image, logical, kv_slice)

        top, right, bottom, left = kv_slice
        section = settings["PanelButtonCommand"]
        section["frame"] = "true"
        section["frame.element"] = "button"
        section["interior.element"] = "button"
        section.pop("frame.expandedElement", None)
        section.pop("interior.expandedElement", None)
        section["frame.top"] = str(top)
        section["frame.right"] = str(right)
        section["frame.bottom"] = str(bottom)
        section["frame.left"] = str(left)
        section["text.margin"] = "true"
        section["text.margin.top"] = "0"
        section["text.margin.bottom"] = "0"
        section["text.margin.left"] = str(extra_left)
        section["text.margin.right"] = str(extra_right)
        section["text.shadow"] = "false"
        text_color = kvantum_color(controls.get("text_color", "#000000"))
        for state in ("normal", "focus", "press", "toggle"):
            section[f"text.{state}.color"] = text_color
            section[f"text.{state}.inactive.color"] = text_color
        section["frame.expansion"] = "0"
        section["min_width"] = "0"

        # Kvantum marks the default button with bold text (the hack turns it
        # off) and a corner triangle (replaced by an empty picture).
        settings["Hacks"]["normal_default_pushbutton"] = "true"
        picture.remove("button-default-indicator")
        picture.add("button-default-indicator", Image.new("RGBA", (1, 1), (0, 0, 0, 0)), 1, 1)

        # Tool buttons inherit push buttons' pictures, which are wrong for
        # them; make them plain unless the theme brings their own (below).
        tool_button = settings["PanelButtonTool"]
        tool_button["frame"] = "false"
        tool_button["interior"] = "false"

    tooltip = controls.get("tooltip")
    if tooltip is not None:
        colors["tooltip.base.color"] = tooltip["color"]
        colors["tooltip.text.color"] = tooltip["text_color"]
        border = tooltip.get("padding", 2) + (1 if "edge" in tooltip else 0)
        side = 2 * border + 1
        box = Image.new("RGBA", (side, side), color_tuple(tooltip["color"]))
        if "edge" in tooltip:
            ImageDraw.Draw(box).rectangle((0, 0, side - 1, side - 1), outline=color_tuple(tooltip["edge"]))
        picture.remove(r"tooltip-normal(-.*)?")
        picture.add_nine_parts_of("tooltip-normal", box, (side, side), [border] * 4)
        for edge in ("top", "bottom", "left", "right"):
            settings["ToolTip"][f"frame.{edge}"] = str(border)
        # the stock shadow is drawn for the stock box
        general["tooltip_shadow_depth"] = "0"

    # as with buttons, the pointer over an arrow changes nothing
    picture.copy_state(r"(flat-)?arrow-[a-z]+", "normal", "focused")

    tool_button_pictures = controls.get("tool_button")
    if tool_button_pictures is not None and "normal" in tool_button_pictures:
        for kvantum_state, our_state in KVANTUM_BUTTON_STATES.items():
            file_name = tool_button_pictures.get(our_state, tool_button_pictures["normal"])
            picture.add_nine_parts(f"{KVANTUM_TOOL_BUTTON_ELEMENT}-{kvantum_state}",
                                   theme_directory / file_name, tool_button_pictures["slice"])
        # a click makes the window active so only the resting look fades
        if "normal_inactive" in tool_button_pictures:
            for kvantum_state in ("normal", "focused"):
                picture.add_nine_parts(f"{KVANTUM_TOOL_BUTTON_ELEMENT}-{kvantum_state}-inactive",
                                       theme_directory / tool_button_pictures["normal_inactive"],
                                       tool_button_pictures["slice"])
        app_store = theme.get("app_store", {})
        sep_entry = app_store.get("back_forward_separator", {})
        sep_path = theme_directory / sep_entry["image"] if isinstance(sep_entry, dict) and "image" in sep_entry else None
        sep_inactive_entry = app_store.get("back_forward_separator_inactive", {})
        sep_inactive_path = (theme_directory / sep_inactive_entry["image"]
                             if isinstance(sep_inactive_entry, dict) and "image" in sep_inactive_entry else sep_path)
        picture.add_tool_separator(f"{KVANTUM_TOOL_BUTTON_ELEMENT}-separator",
                                   theme_directory / tool_button_pictures["normal"], sep_path,
                                   tool_button_pictures["slice"])
        inactive_base = tool_button_pictures.get("normal_inactive", tool_button_pictures["normal"])
        picture.add_tool_separator(f"{KVANTUM_TOOL_BUTTON_ELEMENT}-separator-inactive",
                                   theme_directory / inactive_base, sep_inactive_path,
                                   tool_button_pictures["slice"])
        down_glyph = controls.get("list_header", {}).get("down")
        arrow_size = add_tool_button_arrows(picture, tool_button_pictures, theme_directory, down_glyph=down_glyph)
        _, tool_height = Image.open(theme_directory / tool_button_pictures["normal"]).size
        _, tool_right, _, tool_left = tool_button_pictures["slice"]
        pad_left = max(0, TOOL_BUTTON_SIDE_PADDING - tool_left)
        pad_right = max(0, TOOL_BUTTON_SIDE_PADDING - tool_right)
        # Buttons inside a tool bar use "ToolbarButton", others
        # "PanelButtonTool"; stock themes give the first its own picture.
        for section_name in ("PanelButtonTool", "ToolbarButton"):
            section = settings[section_name]
            use_stretching_picture(section, KVANTUM_TOOL_BUTTON_ELEMENT, tool_button_pictures["slice"])
            section.pop("frame.expandedElement", None)
            section.pop("interior.expandedElement", None)
            section["interior"] = "true"
            section["text.margin"] = "true"
            section["text.margin.top"] = "0"
            section["text.margin.bottom"] = "0"
            # Kvantum's ThemeConfig subtracts 1 px from PanelButtonTool text margins for compactness
            section["text.margin.left"] = str(pad_left + 1 if pad_left else 0)
            section["text.margin.right"] = str(pad_right + 1 if pad_right else 0)
            # override PanelButtonCommand's +4 increment and keep an even floor below odd art height
            section["min_width"] = str(TOOL_BUTTON_MIN_WIDTH)
            section["min_height"] = str(tool_height - tool_height % 2)
            for state in ("normal", "focus", "press", "toggle"):
                section[f"text.{state}.color"] = kvantum_color(controls.get("text_color", "#000000"))
            if "label" in tool_button_pictures:
                section.update(raised_label_keys(tool_button_pictures["label"], KVANTUM_LABEL_STATES))
                section.update(label_shadow_keys(tool_button_pictures["label"]))
                # raised letters get wider stems and colour filtered edges from the patched Kvantum
                section["text.smooth"] = "true"
            if arrow_size:
                section["indicator.element"] = KVANTUM_TOOL_ARROW_ELEMENT
                section["indicator.size"] = str(arrow_size)
        if arrow_size:
            # SC_ToolButtonMenu for MenuButtonPopup sizes its slot from DropDownButton
            settings["DropDownButton"]["indicator.size"] = str(arrow_size)

    for kind, kvantum_name in (("checkbox", "checkbox"), ("radio", "radio")):
        indicator = controls.get(kind)
        if indicator is None:
            continue
        picture.remove(rf"{kvantum_name}-.*")
        # Kvantum: "normal" is unchecked, "checked-normal" etc. the others.
        for our_value, kvantum_value in (("off", ""), ("on", "checked-"), ("mixed", "tristate-")):
            states = indicator.get(our_value)
            if states is None:
                continue
            for kvantum_state, our_state in KVANTUM_INDICATOR_STATES.items():
                file_name = states.get(our_state, states["normal"])
                picture.add_whole(f"{kvantum_name}-{kvantum_value}{kvantum_state}", theme_directory / file_name)

    text_field = controls.get("text_field")
    if text_field is not None:
        # "focused" is the field being typed in; it looks as usual.
        states = {"normal": "normal", "focused": "normal", "disabled": "disabled"}
        for kvantum_state, our_state in states.items():
            file_name = text_field.get(our_state, text_field["normal"])
            picture.add_nine_parts(f"{KVANTUM_TEXT_FIELD_ELEMENT}-{kvantum_state}",
                                   theme_directory / file_name, text_field["slice"])
        section = settings["LineEdit"]
        use_stretching_picture(section, KVANTUM_TEXT_FIELD_ELEMENT, text_field["slice"])
        # Stock themes may switch pictures for large fields.
        section.pop("frame.expandedElement", None)
        section.pop("interior.expandedElement", None)

    tabs = controls.get("tabs")
    if tabs is not None:
        # Kvantum's states of a tab: "toggled" is the selected one.
        states = {"normal": "normal", "focused": "normal", "pressed": "pressed",
                  "toggled": "selected", "disabled": "disabled"}
        for kvantum_state, our_state in states.items():
            file_name = tabs.get(our_state, tabs["normal"])
            picture.add_nine_parts(f"{KVANTUM_TAB_ELEMENT}-{kvantum_state}",
                                   theme_directory / file_name, tabs["slice"])
        section = settings["Tab"]
        use_stretching_picture(section, KVANTUM_TAB_ELEMENT, tabs["slice"])
        for side in ("top", "bottom"):
            section[f"text.margin.{side}"] = "0"
        if "label_padding" in tabs:
            section["text.margin.left"] = str(max(0, tabs["label_padding"] - tabs["slice"][3]))
            section["text.margin.right"] = str(max(0, tabs["label_padding"] - tabs["slice"][1]))
        text_color = kvantum_color(controls.get("text_color", "#000000"))
        for state in ("normal", "focus", "press"):
            section[f"text.{state}.color"] = text_color
        section["text.toggle.color"] = kvantum_color(tabs.get("selected_text_color", controls.get("text_color", "#000000")))
        section["text.bold"] = "false"
        # kvantum drops a shadow close to the label's colour, so only the selected tab shows it
        section["text.shadow"] = "false"
        if "selected_text_shadow" in tabs:
            section.update(label_shadow_keys({"shadow": tabs["selected_text_shadow"]}))
        if not tabs.get("selected_text_grown", True):
            section["text.smooth.thin"] = "toggle"

        general = settings["%General"]
        general["joined_inactive_tabs"] = str(tabs.get("joined", False)).lower()
        # with a line to draw kvantum joins the selected tab to the others too
        if tabs.get("joined", False):
            for kvantum_state, our_state, line_key in (("normal", "normal", "separator"),
                                                       ("toggled", "selected", "selected_separator")):
                line_path = theme_directory / tabs[line_key] if line_key in tabs else None
                picture.add_tab_line(f"{KVANTUM_TAB_ELEMENT}-separator-{kvantum_state}",
                                     theme_directory / tabs.get(our_state, tabs["normal"]), line_path,
                                     tabs["slice"])
        general["center_normal_tabs"] = str(tabs.get("centered", False)).lower()
        general["embedded_tabs"] = str(tabs.get("on_pane_edge", False)).lower()
        # The selected tab is a picture like the others, not a piece of the pane.
        general["attach_active_tab"] = "false"

        if "pane" in tabs:
            picture.add_nine_parts(f"{KVANTUM_TAB_ELEMENT}pane-normal",
                                   theme_directory / tabs["pane"], tabs["pane_slice"])
            use_stretching_picture(settings["TabFrame"], f"{KVANTUM_TAB_ELEMENT}pane", tabs["pane_slice"])
            settings["TabFrame"]["interior"] = "true"

    popup_button = controls.get("popup_button")
    if popup_button is not None:
        # kvantum uses "pressed" for a focused non-editable combo and "toggled" when open
        states = {"normal": "normal", "focused": "normal", "pressed": "normal",
                  "toggled": "pressed", "disabled": "disabled"}
        normal_popup = Image.open(theme_directory / popup_button["normal"]).convert("RGBA")
        pw, ph = normal_popup.size
        pbbox = normal_popup.getchannel("A").getbbox() or (0, 0, pw, ph)
        px0, py0, px1, py1 = pbbox
        raw_top, raw_right, raw_bottom, raw_left = popup_button["slice"]
        popup_slice = [
            min(3, max(1, raw_top - py0)),
            max(1, raw_right - (pw - px1)),
            min(3, max(1, raw_bottom - (ph - py1))),
            max(1, raw_left - px0),
        ]
        for kvantum_state, our_state in states.items():
            file_name = popup_button.get(our_state, popup_button["normal"])
            image, logical = cropped_picture(theme_directory / file_name, pbbox)
            picture.add_nine_parts_of(f"{KVANTUM_POPUP_ELEMENT}-{kvantum_state}", image, logical, popup_slice)
        section = settings["ComboBox"]
        use_stretching_picture(section, KVANTUM_POPUP_ELEMENT, popup_slice)
        section.pop("frame.expandedElement", None)
        section.pop("interior.expandedElement", None)
        section["text.shadow"] = "false"
        section["text.margin"] = "true"
        for side in ("top", "bottom", "left", "right"):
            section[f"text.margin.{side}"] = "0"
        if "text_inset" in popup_button:
            # Kvantum subtracts 1 px from ComboBox text margins in ThemeConfig
            inset = max(0, popup_button["text_inset"] - px0 - popup_slice[3])
            section["text.margin.left"] = str(inset + 1 if inset else 0)
        settings["%General"]["combo_focus_rect"] = "false"
        text_color = kvantum_color(controls.get("text_color", "#000000"))
        for state in ("normal", "focus", "press", "toggle"):
            section[f"text.{state}.color"] = text_color
            section[f"text.{state}.inactive.color"] = text_color

        if popup_button.get("includes_arrows", False):
            # The picture has the arrows; hide Kvantum's with an empty picture
            # (naming a missing one makes Kvantum draw its stock arrow).
            nothing = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
            for state in ("normal", "focused", "pressed", "toggled", "disabled"):
                picture.add(f"{KVANTUM_POPUP_ELEMENT}nomark-{state}", nothing, 1, 1)
            section["indicator.element"] = f"{KVANTUM_POPUP_ELEMENT}nomark"
            section["indicator.size"] = "1"

    progress_bar = controls.get("progress_bar")
    if progress_bar is not None:
        picture.remove(r"progress-(normal|pattern-.*)(-.*)?")
        track_file = theme_directory / progress_bar["track"]
        picture.add_nine_parts("progress-normal", track_file, progress_bar["track_slice"])
        use_stretching_picture(settings["Progressbar"], "progress", progress_bar["track_slice"])
        for state in ("normal", "disabled", "normal-inactive"):
            picture.add_whole(f"progress-pattern-{state}", theme_directory / progress_bar["fill"])
        contents = settings["ProgressbarContents"]
        contents["frame"] = "false"
        contents["interior.element"] = "progress-pattern"
        general = settings["%General"]
        # Bar thickness from the track picture; fill inside its edge strips.
        general["progressbar_thickness"] = str(Image.open(track_file).size[1])
        general["spread_progressbar"] = "false"
        # Kvantum always writes the percentage on a bar whose program asks
        # for it; `shows_percentage` can only be honoured for GTK.

    slider = controls.get("slider")
    if slider is not None:
        picture.remove(r"slider-(normal|toggled|disabled)(-.*)?")
        picture.remove(r"slidercursor-.*")
        track_file = theme_directory / slider["track"]
        # "toggled" is the part of the groove before the knob; the theme
        # has one look for the whole groove.
        for state in ("normal", "toggled", "disabled"):
            picture.add_nine_parts(f"slider-{state}", track_file, slider["track_slice"])
        use_stretching_picture(settings["Slider"], "slider", slider["track_slice"])
        thumb_states = {"normal": "thumb", "focused": "thumb", "pressed": "thumb_pressed",
                        "disabled": "thumb_disabled"}
        for kvantum_state, our_key in thumb_states.items():
            picture.add_whole(f"slidercursor-{kvantum_state}",
                              theme_directory / slider.get(our_key, slider["thumb"]))
        thumb_size = Image.open(theme_directory / slider["thumb"]).size
        general = settings["%General"]
        general["slider_width"] = str(Image.open(track_file).size[1])
        general["slider_handle_width"] = str(thumb_size[0])
        general["slider_handle_length"] = str(thumb_size[1])

    tool_bar = controls.get("tool_bar")
    if tool_bar is not None:
        # Own name: the stock menu bar shares the tool bar's picture.
        bar = filled_picture(BAR_PICTURE_WIDTH, BAR_PICTURE_HEIGHT, tool_bar["fill"],
                             tool_bar.get("top_line"), tool_bar.get("bottom_line"))
        top = 1 if "top_line" in tool_bar else 0
        bottom = 1 if "bottom_line" in tool_bar else 0
        picture.add_nine_parts_of(f"{KVANTUM_TOOL_BAR_ELEMENT}-normal", bar,
                                  (BAR_PICTURE_WIDTH, BAR_PICTURE_HEIGHT), [top, 0, bottom, 0])
        # Kvantum uses "NAME-inactive" in inactive windows.
        if "fill_inactive" in tool_bar:
            inactive_bar = filled_picture(BAR_PICTURE_WIDTH, BAR_PICTURE_HEIGHT, tool_bar["fill_inactive"],
                                          tool_bar.get("top_line_inactive", tool_bar.get("top_line")),
                                          tool_bar.get("bottom_line_inactive", tool_bar.get("bottom_line")))
            picture.add_nine_parts_of(f"{KVANTUM_TOOL_BAR_ELEMENT}-normal-inactive", inactive_bar,
                                      (BAR_PICTURE_WIDTH, BAR_PICTURE_HEIGHT), [top, 0, bottom, 0])
        section = settings["Toolbar"]
        section["interior.element"] = KVANTUM_TOOL_BAR_ELEMENT
        section["frame.element"] = KVANTUM_TOOL_BAR_ELEMENT
        section["frame"] = "true"
        section["frame.top"] = str(top)
        section["frame.bottom"] = str(bottom)
        section["frame.left"] = "0"
        section["frame.right"] = "0"
        # A stock theme with a dark bar has light text and icons on it.
        if "text_color" in controls:
            text_color = kvantum_color(controls["text_color"])
            for state in ("normal", "focus", "press", "toggle"):
                section[f"text.{state}.color"] = text_color
        # kvantum gives a resting tool bar button the bar's own text colours
        label = controls.get("tool_button", {}).get("label")
        if label is not None:
            section.update(raised_label_keys(label, ["normal"]))
        # A menu bar inside the window is not part of the tool bar's fill.
        settings["%General"]["merge_menubar_with_toolbar"] = "false"

    selected_item = controls.get("selected_item")
    if selected_item is not None:
        # "toggled" is selected, "pressed" clicked, "focused" hovered.
        picture.remove(r"itemview-(pressed|toggled|focused)(-.*)?")
        selected = item_picture(selected_item["fill"], selected_item.get("top_line"),
                                selected_item.get("bottom_line"))
        logical = (ITEM_PICTURE_WIDTH, ITEM_PICTURE_HEIGHT)
        # kvantum marks a pick "pressed" in the view with the keyboard and "toggled" elsewhere
        asleep = item_picture([selected_item["unfocused"]]) if "unfocused" in selected_item else selected
        for state, look in (("pressed", selected), ("toggled", asleep), ("pressed-inactive", asleep),
                            ("toggled-inactive", asleep)):
            picture.add_nine_parts_of(f"itemview-{state}", look, logical, ITEM_PICTURE_EDGES)
        if "hover_fill" in selected_item:
            # Without this key an item under the pointer is not marked.
            hovered = item_picture(selected_item["hover_fill"])
            picture.add_nine_parts_of("itemview-focused", hovered, logical, ITEM_PICTURE_EDGES)

        section = settings["ItemView"]
        top, right, bottom, left = ITEM_PICTURE_EDGES
        section["frame"] = "true"
        section["frame.top"] = str(top)
        section["frame.right"] = str(right)
        section["frame.bottom"] = str(bottom)
        section["frame.left"] = str(left)
        section["frame.expansion"] = "0"
        if "text_color" in selected_item:
            asleep_text = selected_item.get("unfocused_text_color", selected_item["text_color"])
            for state, color in (("press", selected_item["text_color"]), ("toggle", asleep_text),
                                 ("press.inactive", asleep_text), ("toggle.inactive", asleep_text)):
                section[f"text.{state}.color"] = kvantum_color(color)

    add_kvantum_mavericks_parts(picture, settings, controls, theme_directory)

    # stock themes tint these labels under the pointer
    for name in ("CheckBox", "RadioButton", "GroupBox", "ToolboxTab"):
        for tail in ("color", "inactive.color"):
            if settings.has_option(name, f"text.normal.{tail}"):
                settings[name][f"text.focus.{tail}"] = settings[name][f"text.normal.{tail}"]

    if smooth_labels(controls):
        # said in every section, as one that inherits would take a base theme's own value first
        greyed = settings["GeneralColors"].get("disabled.text.color")
        settings["%General"]["smooth_item_text"] = "true"
        for name in settings.sections():
            if name not in KVANTUM_SECTIONS_WITHOUT_LABELS:
                settings[name]["text.smooth"] = "true"
                # kvantum leaves a disabled label without a colour of its own to the toolkit's text
                if greyed is not None:
                    settings[name].setdefault("text.disabled.color", greyed)

    if "checkbox" in controls:
        # Checkboxes and radio buttons are drawn at this size.
        box = Image.open(theme_directory / controls["checkbox"]["off"]["normal"]).size
        settings["%General"]["check_size"] = str(box[0])

    kvantum_directory = output_directory / "share" / "themes" / APP_THEME_NAME / "Kvantum"
    kvantum_directory.mkdir(parents=True, exist_ok=True)
    picture.write(kvantum_directory / f"{APP_THEME_NAME}.svg")
    with open(kvantum_directory / f"{APP_THEME_NAME}.kvconfig", "w") as file:
        settings.write(file, space_around_delimiters=False)

    # The user's own ~/.config/Kvantum/ choice still wins over this.
    choice_directory = output_directory / "xdg" / "Kvantum"
    choice_directory.mkdir(parents=True, exist_ok=True)
    (choice_directory / "kvantum.kvconfig").write_text(f"[General]\ntheme={APP_THEME_NAME}\n")
    return True


# --- GTK -----------------------------------------------------------------------

# GTK's built-in theme, at different resource paths per major version.
GTK_BASE_IMPORT = {
    "gtk-3.0": '@import url("resource:///org/gtk/libgtk/theme/Adwaita/gtk-contained.css");',
    "gtk-4.0": '@import url("resource:///org/gtk/libgtk/theme/Default/Default-light.css");',
}
# Its dark variant, for themes with [controls] dark.
GTK_DARK_BASE_IMPORT = {
    "gtk-3.0": '@import url("resource:///org/gtk/libgtk/theme/Adwaita/gtk-contained-dark.css");',
    "gtk-4.0": '@import url("resource:///org/gtk/libgtk/theme/Default/Default-dark.css");',
}

# both gtk versions use the same syntax for images at different densities
def gtk_picture(version, file_name):
    stem, dot, extension = file_name.rpartition(".")
    return f'-gtk-scaled(url("assets/{file_name}"), url("assets/{stem}@2x.{extension}"))'


def middle_name(file_name):
    """The name of the picture that holds another picture's middle part."""
    stem, dot, extension = file_name.rpartition(".")
    return f"{stem}-middle.{extension}"


def padded(image, border):
    """`image` with its outermost rows and columns repeated `border` more times."""
    for _ in range(2):
        width, height = image.size
        wide = Image.new(image.mode, (width + 2 * border, height))
        wide.paste(image.crop((0, 0, 1, height)).resize((border, height), Image.NEAREST), (0, 0))
        wide.paste(image, (border, 0))
        wide.paste(image.crop((width - 1, 0, width, height)).resize((border, height), Image.NEAREST),
                   (width + border, 0))
        image = wide.transpose(Image.Transpose.TRANSPOSE)
    return image


def cut_middles(assets_directory, middles):
    """Cuts the middle out of stretching pictures, at both densities, one edge pixel wider all round.

    `middles` is a list of (file name, [top, right, bottom, left]).
    """
    for file_name, (top, right, bottom, left) in middles:
        stem, dot, extension = file_name.rpartition(".")
        for density, suffix in ((1, ""), (2, "@2x")):
            source = assets_directory / f"{stem}{suffix}.{extension}"
            if not source.is_file():
                continue
            image = Image.open(source).convert("RGBA")
            box = (left * density, top * density,
                   image.width - right * density, image.height - bottom * density)
            middle_stem = middle_name(file_name).rpartition(".")[0]
            padded(image.crop(box), density).save(assets_directory / f"{middle_stem}{suffix}.{extension}")


def steady(selector):
    """The selector also under the pointer and in an inactive window, states the theme draws no picture for.

    Every rule gets the same extra states, so ours keep their order among themselves.
    """
    return ", ".join(part + state for part in selector.split(", ")
                     for state in ("", ":hover", ":backdrop", ":backdrop:hover"))


def button_look(fill, picture, width, height):
    """What draws one state of a window button; `picture` names its image in CSS."""
    declarations = ["background-image: none; background-color: transparent;",
                    f"border-radius: {fill.get('radius', 0)}px;"]
    if "image" in fill:
        declarations += [f"background-image: {picture};",
                         "background-repeat: no-repeat; background-position: center;",
                         f"background-size: {width}px {height}px;"]
    elif "color" in fill:
        declarations.append(f"background-color: {fill['color']};")
    elif "gradient" in fill:
        colors = fill["gradient"]
        positions = fill.get("positions", [i / (len(colors) - 1) for i in range(len(colors))])
        stops = ", ".join(f"{color} {position * 100:g}%" for color, position in zip(colors, positions))
        declarations.append(f"background-image: linear-gradient(to bottom, {stops});")
    return declarations


def button_picture_name(looks, name, state):
    """The file a state's picture is copied to; a state the theme leaves out shows normal."""
    actual_state = state if state in looks else "normal"
    extension = Path(looks[actual_state]["image"]).suffix
    return f"window-{name}-{actual_state}{extension}"


def gtk_window_buttons(theme, version):
    buttons = theme.get("window", {}).get("buttons")
    if not buttons:
        return []
    width, height = buttons["size"]
    lines = []
    for name in ("close", "minimize", "maximize"):
        looks = buttons[name]
        selectors = [f"button.titlebutton.{name}", f"windowcontrols button.{name}",
                     f"headerbar windowcontrols button.{name}"]

        def rule(suffix, declarations):
            return [", ".join(selector + suffix for selector in selectors) + " {",
                    *[f"  {declaration}" for declaration in declarations], "}", ""]

        lines += rule("", [
            f"min-width: {width}px; min-height: {height}px;",
            "padding: 0; border: none; border-image: none; box-shadow: none;",
            "background-color: transparent; color: transparent;",
            "text-shadow: none; -gtk-icon-shadow: none; transition: none;",
        ])
        lines += rule(" image", ["opacity: 0; min-width: 0; min-height: 0;"])
        states = (("normal", ""), ("inactive", ":backdrop"),
                  ("hover", ":hover"), ("pressed", ":active"), ("disabled", ":disabled"),
                  ("inactive", ":backdrop:disabled"))
        for state, suffix in states:
            fill = looks.get(state, looks["normal"])
            picture = None
            if "image" in fill:
                picture = gtk_picture(version, button_picture_name(looks, name, state))
            declarations = button_look(fill, picture, width, height)
            lines += rule(suffix, declarations)
            if state in ("hover", "pressed", "disabled"):
                lines += rule(":backdrop" + suffix, declarations)
            # the pointer anywhere over the buttons lights all three, as in mavericks
            if state == "hover" and buttons.get("hover_together") and version == "gtk-4.0":
                lines += [f"windowcontrols:hover > button.{name}:not(:active) {{",
                          *[f"  {declaration}" for declaration in declarations], "}", ""]
    return lines


def copy_gtk_window_buttons(theme, theme_directory, assets_directory):
    buttons = theme.get("window", {}).get("buttons", {})
    for name in ("close", "minimize", "maximize"):
        for state, fill in buttons.get(name, {}).items():
            if "image" not in fill:
                continue
            source = theme_directory / fill["image"]
            for suffix in ("", "@2x"):
                picture = source.with_name(f"{source.stem}{suffix}{source.suffix}")
                if not picture.is_file() and suffix:
                    picture = source
                shutil.copyfile(picture, assets_directory / f"window-{name}-{state}{suffix}{source.suffix}")


# a window that draws its own frame while it floats, not a menu
FLOATING_CSD = ("window.csd:not(.popup):not(.maximized):not(.fullscreen):not(.tiled)"
                ":not(.tiled-top):not(.tiled-right):not(.tiled-bottom):not(.tiled-left)")


def csd_frame_lines(theme):
    """Corners of programs that draw their own frame, as round as the desktop's frames."""
    frame = theme.get("window", {}).get("frame", {})
    top = frame.get("corner_radius", 0)
    bottom = frame.get("bottom_corner_radius", 0)
    return [
        f"{FLOATING_CSD} decoration {{ border-radius: {top}px {top}px {bottom}px {bottom}px; }}",
        "",
        f"{FLOATING_CSD} headerbar, {FLOATING_CSD} .titlebar {{",
        f"  border-top-left-radius: {top}px;",
        f"  border-top-right-radius: {top}px;",
        "}",
        "",
    ]


def csd_header_bar_lines(theme):
    """A header bar that is a program's own title bar, filled and lined like the desktop's title bar."""
    title_bar = theme.get("window", {}).get("titlebar", {})
    # half a look would be worse than the stock one
    if css_fill(title_bar.get("background", {})) is None:
        return []
    lines = []
    for state, suffix in (("", ""), (":backdrop", "_inactive")):
        fill = css_fill(title_bar.get("background" + suffix, {}))
        if fill is None:
            continue
        bar = f"window.csd headerbar.titlebar{state}"
        lines += [f"{bar} {{", f"  background-image: {fill};"]
        if "separator" + suffix in title_bar:
            lines += [f"  border-bottom: 1px solid {css_color(title_bar['separator' + suffix][0])};"]
        if "highlight" + suffix in title_bar:
            lines += [f"  box-shadow: inset 0 1px {css_color(title_bar['highlight' + suffix][0])};"]
        lines += ["}"]
        if "title_color" + suffix in title_bar:
            lines += [f"{bar} .title {{ color: {css_color(title_bar['title_color' + suffix])}; }}"]
        lines += [""]
    return lines


def framed_header_bar_lines(theme):
    """A header bar under the desktop's own title bar, filled as the tool bar the joined title bar runs into."""
    tool_bar = theme["controls"].get("tool_bar")
    if tool_bar is None:
        return []
    lines = []
    for state, suffix in (("", ""), (":backdrop", "_inactive")):
        if "fill" + suffix not in tool_bar:
            continue
        fill = tool_bar["fill" + suffix]
        lines += [f".mavernix-ssd headerbar.titlebar{state} {{",
                  f"  background-image: linear-gradient(to bottom, {fill[0]}, {fill[-1]});",
                  "  border-top: none;",
                  "  box-shadow: none;"]
        if "bottom_line" + suffix in tool_bar:
            lines += [f"  border-bottom: 1px solid {tool_bar['bottom_line' + suffix]};"]
        lines += ["}", ""]
    return lines


def side_tab_lines():
    """Tabs down a side: the chosen one is a box around its picture and label, where stock draws a line beside it."""
    lines = []
    for side in ("left", "right"):
        header = f"notebook > header.{side}"
        lines += [
            f"{header} tabs tab {{ margin-left: 4px; margin-right: 4px; outline-offset: -2px; border-radius: 4px; }}",
            f"{header} > tabs > tab:hover {{ box-shadow: none; background-color: alpha(currentColor, 0.05); }}",
            f"{header} > tabs > tab:checked {{",
            "  box-shadow: inset 0 1px 2px alpha(currentColor, 0.18); background-color: alpha(currentColor, 0.12);",
            "}",
            # some programs pin the tab's own padding, so the room goes inside it
            f"{header} tab > box > image:first-child {{ margin-top: 6px; }}",
            f"{header} tab > box > label:last-child {{ margin-bottom: 6px; }}",
        ]
    return lines + [""]


def text_selection_lines(controls, version):
    """Selected text in fields and text views, in its own colours, another in a window behind others."""
    selection = controls.get("text_selection")
    if selection is None:
        return []
    if version == "gtk-3.0":
        parts, focus = ["entry selection", "spinbutton:not(.vertical) selection", "textview text selection",
                        ".view text selection", "label selection"], ":focus"
    else:
        parts, focus = ["entry > text > selection", "spinbutton > text > selection", "textview > text > selection",
                        "label > selection", "editablelabel > stack > text > selection"], ":focus-within"

    def rule(states, color):
        selector = ", ".join(part + state for part in parts for state in states)
        return f"{selector} {{ background-color: {css_color(color)}; color: {css_color(selection['text_color'])}; }}"

    return [rule(["", focus], selection["color"]),
            rule([":backdrop", ":backdrop" + focus], selection.get("color_inactive", selection["color"])), ""]


def tool_button_rules(tool_button, stretching_rule, picture_size, down_glyph=None, theme_directory=None,
                      smooth=False):
    """Tool bar buttons drawn as the tool bar art Qt programs get, one picture per state.

    GTK 3 calls a tool bar button whose label the bar style hides a text button, so it took the push button art.
    Menu tool buttons join their main button and dropdown arrow seamlessly with no inner divider, and adjacent
    tool buttons tagged by the GTK module join into Mavericks segmented controls with a 1 px divider.
    """
    _, height = picture_size(tool_button["normal"])
    top, right, bottom, left = tool_button["slice"]
    pad_left = max(0, TOOL_BUTTON_SIDE_PADDING - left)
    pad_right = max(0, TOOL_BUTTON_SIDE_PADDING - right)
    pad_side_join = max(0, TOOL_BUTTON_SIDE_PADDING - 1)
    min_width = max(0, TOOL_BUTTON_MIN_WIDTH - left - right - pad_left - pad_right)
    seg_first_min_w = max(0, TOOL_BUTTON_MIN_WIDTH - left - 1 - pad_left - pad_side_join)
    seg_mid_min_w = max(0, TOOL_BUTTON_MIN_WIDTH - 2 - 2 * pad_side_join)
    seg_last_min_w = max(0, TOOL_BUTTON_MIN_WIDTH - 1 - right - pad_side_join - pad_right)
    padding = f"0 {pad_right}px 0 {pad_left}px"
    seg_first_pad = f"0 {pad_side_join}px 0 {pad_left}px"
    seg_mid_pad = f"0 {pad_side_join}px"
    seg_last_pad = f"0 {pad_right}px 0 {pad_side_join}px"
    menu_first_pad = f"0 2px 0 {pad_left}px"
    menu_mid_pad = f"0 2px 0 {pad_side_join}px"
    common = [f"min-height: {height - top - bottom}px;", "margin: 0;", "outline-style: none;",
              "-gtk-icon-shadow: none;"]
    plain_more = [f"padding: {padding};", f"min-width: {min_width}px;"] + common
    seg_first_more = [f"padding: {seg_first_pad};", f"min-width: {seg_first_min_w}px;"] + common
    seg_mid_more = [f"padding: {seg_mid_pad};", f"min-width: {seg_mid_min_w}px;"] + common
    seg_last_more = [f"padding: {seg_last_pad};", f"min-width: {seg_last_min_w}px;"] + common
    menu_first_more = [f"padding: {menu_first_pad};", "min-width: 0;"] + common
    menu_mid_more = [f"padding: {menu_mid_pad};", "min-width: 0;"] + common
    arrow_more = ["padding: 0;", "min-width: 0;"] + common
    looks = (("normal", ("",)), ("normal_inactive", (":backdrop",)),
             ("pressed", (":active", ":hover:active", ":checked", ":hover:checked")),
             ("disabled", (":disabled", ":backdrop:disabled")))
    found = []

    def sels(pattern, states):
        return ", ".join(pattern.format(flat=flat, state=state)
                         for flat in (":not(.flat)", ".flat") for state in states)

    for look, states in looks:
        if look not in tool_button:
            continue
        size = picture_size(tool_button[look])
        stem = Path(tool_button[look]).stem
        found += stretching_rule(sels("toolbar toolbutton > button{flat}{state}", states),
                                 tool_button[look], tool_button["slice"], plain_more, size)
        found += stretching_rule(sels("toolbar toolbutton.mavernix-seg-first > button{flat}{state}", states),
                                 joined_name(tool_button[look], "first"), [top, 1, bottom, left], seg_first_more, size)
        found += stretching_rule(sels("toolbar toolbutton.mavernix-seg-middle > button{flat}{state}", states),
                                 joined_name(tool_button[look], "middle"), [top, 1, bottom, 1], seg_mid_more, size)
        found += stretching_rule(sels("toolbar toolbutton.mavernix-seg-last > button{flat}{state}", states),
                                 joined_name(tool_button[look], "last"), [top, right, bottom, 1], seg_last_more, size)
        # MenuToolButton: no inner divider before the arrow, outer divider between groups
        found += stretching_rule(sels("toolbar toolbutton > box > button{flat}:first-child{state}", states),
                                 f"{stem}-seam-first.png", [top, 1, bottom, left], menu_first_more, size)
        found += stretching_rule(
            sels("toolbar toolbutton.mavernix-seg-middle > box > button{flat}:first-child{state}", states) + ", " +
            sels("toolbar toolbutton.mavernix-seg-last > box > button{flat}:first-child{state}", states),
            f"{stem}-seam-middle.png", [top, 1, bottom, 1], menu_mid_more, size)
        found += stretching_rule(sels("toolbar toolbutton > box > button{flat}:last-child{state}", states),
                                 joined_name(tool_button[look], "last"), [top, right, bottom, 1], arrow_more, size)
        found += stretching_rule(
            sels("toolbar toolbutton.mavernix-seg-first > box > button{flat}:last-child{state}", states) + ", " +
            sels("toolbar toolbutton.mavernix-seg-middle > box > button{flat}:last-child{state}", states),
            joined_name(tool_button[look], "middle"), [top, 1, bottom, 1], arrow_more, size)
    # stock pads image buttons and spaces tool items with selectors that outrank the ones above
    bar = "toolbar:not(.inline-toolbar):not(.osd)"
    padded = ", ".join(f"{bar} toolbutton > {button}" for button in
                       ("button.image-button", "button.image-button.text-button"))
    seg_first_padded = ", ".join(f"{bar} toolbutton.mavernix-seg-first > {button}" for button in
                                 ("button.image-button", "button.image-button.text-button"))
    seg_mid_padded = ", ".join(f"{bar} toolbutton.mavernix-seg-middle > {button}" for button in
                               ("button.image-button", "button.image-button.text-button"))
    seg_last_padded = ", ".join(f"{bar} toolbutton.mavernix-seg-last > {button}" for button in
                                ("button.image-button", "button.image-button.text-button"))
    found += [f"{padded} {{ padding: {padding}; min-width: {min_width}px; }}",
              f"{seg_first_padded} {{ padding: {seg_first_pad}; min-width: {seg_first_min_w}px; }}",
              f"{seg_mid_padded} {{ padding: {seg_mid_pad}; min-width: {seg_mid_min_w}px; }}",
              f"{seg_last_padded} {{ padding: {seg_last_pad}; min-width: {seg_last_min_w}px; }}",
              f"{bar} toolbutton box > button:first-child {{ padding: {menu_first_pad}; min-width: 0; }}",
              f"{bar} toolbutton.mavernix-seg-middle box > button:first-child,"
              f" {bar} toolbutton.mavernix-seg-last box > button:first-child"
              f" {{ padding: {menu_mid_pad}; min-width: 0; }}",
              f"{bar} toolbutton box > button:last-child {{ padding: 0; min-width: 0; }}",
              f"{bar} > toolbutton:not(.toggle):not(.popup):not(.mavernix-seg-first):not(.mavernix-seg-middle) > *"
              f" {{ margin: 0 {TOOL_BUTTON_SPACING}px 0 0; }}",
              f"{bar} > toolbutton.mavernix-seg-first:not(.toggle):not(.popup) > *,"
              f" {bar} > toolbutton.mavernix-seg-middle:not(.toggle):not(.popup) > * {{ margin: 0; }}"]
    if down_glyph is not None and theme_directory is not None:
        glyph = f"{Path(down_glyph).stem}-tool-glyph.png"
        _, (gw, gh) = toolbar_down_arrow(theme_directory / down_glyph)
        found += [f"toolbar toolbutton > box > button:last-child image {{ color: transparent;"
                  f" background: {gtk_picture('gtk-3.0', glyph)} center / {gw}px {gh}px no-repeat;"
                  " margin: 0 -2px 0 -4px; }",
                  "toolbar toolbutton > box > button:last-child:backdrop image,"
                  " toolbar toolbutton > box > button:last-child:disabled image { opacity: 0.58; }"]
    else:
        found.append("toolbar toolbutton > box > button:last-child image { margin: 0 -2px 0 -4px; }")
    found.append("")
    buttons = ("toolbar toolbutton > button", "toolbar toolbutton > box > button")
    return found + tool_label_rules(tool_button.get("label"), buttons, smooth)


def tool_label_rules(label, buttons, smooth=False, version="gtk-3.0"):
    """Raised tool bar labels: the middle of the theme's top to bottom colours over a light line one pixel down.

    GTK cannot fill text with a gradient, and the middle is what the eye takes from a short one.
    With smooth the rule also marks the label for the desktop's GTK module and hands it both colours.
    GTK 3 takes the mark and the colours in properties a label never draws with. GTK 4 has no such
    property, so there the colours ride in two more shadows right under the letters, too faint to see.
    """
    if label is None:
        return []
    found = []
    for key, states in (("normal", ("",)), ("normal_inactive", (":backdrop",)),
                        ("pressed", (":active", ":checked")), ("pressed_inactive", (":backdrop:active", ":backdrop:checked")),
                        ("disabled", (":disabled",)), ("disabled_inactive", (":backdrop:disabled",))):
        if key not in label:
            continue
        top, bottom = (color_tuple(colour) for colour in label[key])
        middle = "#" + "".join(f"{(a + b) // 2:02x}" for a, b in zip(top[:3], bottom[:3])) + f"{top[3]:02x}"
        shadow = label.get("shadow_inactive" if "inactive" in key else "shadow")
        selector = ", ".join(f"{button}{state} label" for button in buttons for state in states)
        shadows = [f"0 1px {css_color(shadow)}"] if shadow else []
        marks = ""
        if smooth and version == "gtk-3.0":
            # the whole label is as see through as its top colour
            low = "#" + "".join(f"{part:02x}" for part in (*bottom[:3], top[3]))
            marks = (f" -GtkLabel-mavernix-smooth: 1; border-top-color: {css_color(label[key][0])};"
                     f" border-bottom-color: {css_color(low)};"
                     f" outline-color: {css_color(shadow) if shadow else 'transparent'};")
        elif smooth:
            # the faintest the toolkit still draws
            shadows += [f"0 0 rgba({side[0]}, {side[1]}, {side[2]}, 0.004)" for side in (top, bottom)]
        found.append(f"{selector} {{ color: {css_color(middle)}; text-shadow: {', '.join(shadows) or 'none'};{marks} }}")
    return found + [""]


def steady_text_lines(controls):
    """Labels keep their colour in a window behind others, where stock greys them."""
    if controls.get("dims_inactive_text", True) or "text_color" not in controls:
        return []
    return [f".background:backdrop {{ color: {css_color(controls['text_color'])}; }}", ""]


def field_box(slice_edges, height, controls):
    """A text field as tall as its picture, its text inside the picture's own strips."""
    top, _, bottom, _ = slice_edges
    return [f"min-height: {height - top - bottom}px;", "padding: 0 2px;",
            f"color: {css_color(controls.get('text_color', '#000000'))};"]


def focus_ring_lines(controls, version):
    """Mavericks outer blue focus ring on active text fields and keyboard-focused controls."""
    ring = controls.get("focus_ring")
    if ring is None:
        return []
    shadow = ", ".join(f"0 0 0 {width}px {css_color(color)}" for width, color in enumerate(ring, 1))
    btn = "button:not(.titlebutton):not(.close):not(.minimize):not(.maximize)"
    hb_btn = f"headerbar {btn}"
    hb_linked = (f"headerbar .linked:not(.vertical) > {btn}"
                 ":not(.suggested-action):not(.destructive-action)")
    if version == "gtk-3.0":
        fields, focus, inner = ["entry", "spinbutton:not(.vertical)"], ":focus", "entry"
    else:
        fields, focus, inner = ["entry", "spinbutton"], ":focus-within", "text"
    selector = ", ".join(f"{field}{focus}:not(:backdrop)" for field in fields)
    # a spin button's ring goes round its field and leaves the stepper out
    spin = f"{fields[1]}{focus}:not(:backdrop)"
    lines = [f"{', '.join(fields)} {{ outline-style: none; }}", f"{selector} {{ box-shadow: {shadow}; }}",
             f"{spin} {{ box-shadow: none; }}", f"{spin} > {inner} {{ box-shadow: {shadow}; }}"]
    if version == "gtk-3.0":
        # GTK 3 only paints outline when focus-visible is true, giving non-module apps an Aqua ring
        aqua = css_color(ring[0])
        tb_btn = "toolbar:not(.inline-toolbar):not(.osd) toolbutton button"
        lines += [
            f"{btn}:focus:not(:backdrop), {tb_btn}:focus:not(:backdrop), {hb_btn}:focus:not(:backdrop),"
            f" checkbutton:focus:not(:backdrop), radiobutton:focus:not(:backdrop), switch:focus:not(:backdrop) {{"
            f" outline: 2px solid {aqua}; outline-offset: 0px; -gtk-outline-radius: 4px; }}",
            # our GTK 3 module mirrors GtkWindow::focus-visible onto the window class (covers dialogs too)
            f".mavernix-focus-visible {btn}:focus:not(:backdrop),"
            f" .mavernix-focus-visible {tb_btn}:focus:not(:backdrop),"
            f" .mavernix-focus-visible {hb_btn}:focus:not(:backdrop) {{"
            f" outline-style: none; border-radius: 4px; box-shadow: {shadow}; }}",
            f".mavernix-focus-visible {hb_linked}:focus:not(:backdrop) {{"
            f" outline-style: none; box-shadow: {shadow}; }}",
            ".mavernix-focus-visible checkbutton:focus:not(:backdrop),"
            " .mavernix-focus-visible radiobutton:focus:not(:backdrop) { outline-style: none; }",
            f".mavernix-focus-visible checkbutton:focus:not(:backdrop) check {{"
            f" outline-style: none; border-radius: 3px; box-shadow: {shadow}; }}",
            f".mavernix-focus-visible radiobutton:focus:not(:backdrop) radio {{"
            f" outline-style: none; border-radius: 9999px; box-shadow: {shadow}; }}",
            f".mavernix-focus-visible switch:focus:not(:backdrop) {{"
            f" outline-style: none; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.16), {shadow}; }}",
            f".mavernix-focus-visible switch:checked:focus:not(:backdrop) {{"
            f" outline-style: none; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.22), {shadow}; }}",
            "switch slider { outline-style: none; }",
        ]
    else:
        # GTK 4 :focus-visible matches keyboard navigation only, matching Mavericks Full Keyboard Access
        lines += [
            f"{btn}, checkbutton, switch {{ outline-style: none; }}",
            f"{btn}:focus-visible:not(:backdrop), {hb_btn}:focus-visible:not(:backdrop) {{"
            f" outline-style: none; border-radius: 4px; box-shadow: {shadow}; }}",
            f"{hb_linked}:focus-visible:not(:backdrop) {{"
            f" outline-style: none; box-shadow: {shadow}; }}",
            "checkbutton:focus-visible:not(:backdrop) { outline-style: none; }",
            f"checkbutton:focus-visible:not(:backdrop) > check {{"
            f" outline-style: none; border-radius: 3px; box-shadow: {shadow}; }}",
            f"checkbutton:focus-visible:not(:backdrop) > radio {{"
            f" outline-style: none; border-radius: 9999px; box-shadow: {shadow}; }}",
            f"switch:focus-visible:not(:backdrop) {{"
            f" outline-style: none; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.16), {shadow}; }}",
            f"switch:checked:focus-visible:not(:backdrop) {{"
            f" outline-style: none; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.22), {shadow}; }}",
        ]
    return lines + [""]


def search_ring_lines(height, version):
    """A search field rounded to its pill, so the ring goes round the ends as on os x."""
    selectors = ["entry.search", ".linked:not(.vertical) > entry.search"]
    if version != "gtk-3.0":
        # gtk 4 squares joined fields from a selector one class heavier
        selectors.append(".linked:not(.vertical) > entry.search:dir(ltr)")
    return [f"{steady(', '.join(selectors))} {{ border-radius: {height // 2}px; }}", ""]


def joined_field_lines(controls, version):
    """Os x never joins a field to a button, so a joined row parts them by the ring and a little more."""
    ring = controls.get("focus_ring")
    if ring is None:
        return []
    row = ".linked:not(.vertical) >"
    # keep the button's real Mavericks art with rounded corners instead of falling back to stock CSS
    lines = [f"{row} entry:dir(ltr):not(:last-child) {{ margin-right: {len(ring) + 3}px; }}",
             f"{steady(f'{row} entry + button:dir(ltr):not(:first-child)')} {{ border-radius: 5px; }}"]
    if version == "gtk-3.0":
        # gtk 3 paints the focused field's edge onto its neighbour in the selection blue
        focused = f"{row} entry:focus + button"
        lines += [f"{focused}, {focused}:hover {{ border-left-color: @borders; }}",
                  f"{focused}:backdrop, {focused}:backdrop:hover {{ border-left-color: @unfocused_borders; }}"]
    return lines + [""]


def stepper_lines(stepper, text_field, version, stepper_size, field_height, field_rule):
    """A text field with os x's stepper beside it, its two buttons laid over each other as one picture."""
    width, height = stepper_size
    upper = height // 2
    spin = "spinbutton:not(.vertical)"
    field_margin = (height - field_height) // 2
    # gtk 4 marks them image buttons and draws the sign as an image inside
    kind = "" if version == "gtk-3.0" else ".image-button"
    flat = "" if version == "gtk-3.0" else ":not(.flat)"
    lines = [f"{steady(spin)}, {steady(spin + ':focus')}, {steady(spin + ':disabled')} {{ background: none; border: none;"
             " border-radius: 0; box-shadow: none; outline-style: none; padding: 0; min-height: 0; }"]
    lines += field_rule
    lines += [f"{spin} > {'entry' if version == 'gtk-3.0' else 'text'} {{"
              f" margin: {field_margin}px 0 {height - field_height - field_margin}px 0; }}"]

    def half(picture, button):
        stem = Path(picture).stem
        return gtk_picture(version, f"{stem}-{'upper' if button == 'up' else 'lower'}.png")

    # gtk 3 keeps a 16 pixel icon in each button, so its buttons overlap a little at the seam
    least = 16 if version == "gtk-3.0" else 0
    up_height, down_height = max(upper, least), max(height - upper, least)

    def look(button, picture):
        states = ("", ":hover", ":backdrop", ":backdrop:hover", ":disabled", ":backdrop:disabled", ":active", ":checked")
        selector = ", ".join(f"{spin} > button{kind}.{button}{flat}{state}" for state in states)
        size = upper if button == "up" else height - upper
        return [f"{selector} {{ background: {half(picture, button)} center {'top' if button == 'up' else 'bottom'}"
                f" / {width}px {size}px no-repeat; border: none; border-image: none; border-radius: 0; box-shadow: none;"
                " outline-style: none; padding: 0; color: transparent; -gtk-icon-source: none; }"]

    # the down button sits under the up one, which is pulled back over it
    lines += [f"{spin} > button{kind}.down{flat} {{ min-width: {width}px; min-height: {down_height}px;"
              f" margin: {height - down_height}px 0 0 4px; }}",
              f"{spin} > button{kind}.up{flat} {{ min-width: {width}px; min-height: {up_height}px;"
              f" margin: 0 0 {height - up_height}px -{width}px; }}"]
    if version != "gtk-3.0":
        lines += [f"{spin} > button > image {{ -gtk-icon-size: 1px; min-width: 0; min-height: 0; opacity: 0; }}"]
    lines += look("down", stepper["normal"]) + look("up", stepper["normal"])
    for button, key in (("down", "down_pressed"), ("up", "up_pressed")):
        if key in stepper:
            selector = f"{spin} > button{kind}.{button}{flat}:active"
            lines += [f"{selector}, {selector}:hover {{ background-image: {half(stepper[key], button)}; }}"]
    if "disabled" in stepper:
        for button in ("down", "up"):
            lines += [f"spinbutton:disabled > button{kind}.{button}{flat} {{ background-image: {half(stepper['disabled'], button)}; }}"]
    return lines + [""]


def progress_state_lines(progress_bar, version, fill_width):
    """The fill in a window behind others, the busy bar, and the fill moving along."""
    bar = "progressbar.horizontal > trough > progress"
    lines = []
    for key, selector in (("fill_inactive", f"{bar}:backdrop"), ("busy", f"{bar}.pulse, {bar}.pulse:hover"),
                          ("busy_inactive", f"{bar}.pulse:backdrop")):
        if key in progress_bar:
            lines += [f"{selector} {{ background-image: {gtk_picture(version, Path(progress_bar[key]).name)}; }}"]
    speed = progress_bar.get("fill_speed")
    if speed:
        lines += ["@keyframes mavernix-progress-fill {",
                  f"  from {{ background-position: 0 0; }} to {{ background-position: {fill_width}px 0; }}", "}",
                  f"{bar} {{ animation: mavernix-progress-fill {fill_width / speed:g}s linear infinite; }}"]
    return lines + [""]


def slider_extra_lines(slider, version, stretching_rule, picture_size):
    """The pointed knob over tick marks, the marks themselves, and the upright groove."""
    # the stock scale asks 10 pixels across, which stretches a thinner groove
    lines = ["scale.horizontal { min-height: 0; }", "scale.vertical { min-width: 0; }"]
    child = " " if version == "gtk-3.0" else " > trough > "
    ticked = f"scale.horizontal.marks-after:not(.marks-before){child}slider"
    track_height = picture_size(slider["track"])[1]
    top, _, bottom, _ = slider["track_slice"]
    # the pointed knob hangs below the groove, which keeps its own inner height
    inner = track_height - (track_height - top - bottom)
    if "thumb_below" in slider:
        width, height = picture_size(slider["thumb_below"])
        for key, state in (("thumb_below", ""), ("thumb_below_pressed", ":active"), ("thumb_below_disabled", ":disabled")):
            if key in slider:
                lines += [f"{steady(ticked + state)} {{ background: {gtk_picture(version, Path(slider[key]).name)} center"
                          f" / {width}px {height}px no-repeat; min-width: {width}px; min-height: {height}px;"
                          f" margin: -{height - track_height}px 0 -{inner}px 0; border: none; box-shadow: none; border-radius: 0; }}"]
    if "ticks" in slider:
        width, height = picture_size(slider["ticks"])
        marks = "scale marks.bottom mark indicator" if version == "gtk-3.0" else "scale > marks.bottom > mark > indicator"
        lines += [f"{marks} {{ background: {gtk_picture(version, Path(slider['ticks']).name)} center / 100% 100%;"
                  f" min-width: {width}px; min-height: {height}px; color: transparent; }}"]
    track_width, track_height = picture_size(slider["track"])
    top, right, bottom, left = slider["track_slice"]
    turned = f"{Path(slider['track']).stem}-vertical.png"
    lines += stretching_rule("scale.vertical trough", turned, [left, bottom, right, top],
                             [f"min-width: {track_height - top - bottom}px;", "margin: 0;"], (track_height, track_width))
    lines += [f"{steady('scale.vertical trough > highlight')} {{ background: none; border: none; margin: 0; }}", ""]
    return lines


def default_pulse_lines(button, slice_edges, version, default, middles, picture_name=None):
    """The default button fading to its deeper blue and back while its window is in front."""
    top, right, bottom, left = slice_edges
    name_of = picture_name or (lambda state: Path(button[state]).name)
    middles.append((name_of("default_pulsed"), slice_edges))

    def look(state):
        name = name_of(state)
        return (f"border-image: {gtk_picture(version, name)} {top} {right} {bottom} {left} fill"
                f" / {top}px {right}px {bottom}px {left}px stretch;"
                f" background-image: {gtk_picture(version, middle_name(name))};")

    resting = ", ".join(f"{part}:not(:backdrop):not(:active):not(:disabled)" for part in default.split(", "))
    return ["@keyframes mavernix-default-pulse {",
            f"  from {{ {look('default')} }}", f"  50% {{ {look('default_pulsed')} }}", f"  to {{ {look('default')} }}",
            "}",
            f"{resting} {{ animation: mavernix-default-pulse {button.get('pulse_ms', 1000)}ms ease-in-out infinite; }}", ""]


def scroll_bar_lines(scroll_bar, stretching_rule, picture_size):
    """Scroll bars that stay, a track with a knob in it, as with a mouse on OS X."""
    if scroll_bar is None:
        return []
    lines = ["scrollbar, scrollbar:hover, scrollbar:backdrop { background: none; border: none; transition: none; }", ""]
    for direction, track, thumb, thumb_slice in (("vertical", "track", "thumb", [5, 0, 5, 0]),
                                                 ("horizontal", "track_horizontal", "thumb_horizontal", [0, 5, 0, 5])):
        width, height = picture_size(scroll_bar[track])
        thumb_width, thumb_height = picture_size(scroll_bar[thumb])
        before, after = scroll_bar["thumb_inset"]
        if direction == "vertical":
            size = [f"min-width: {width}px;"]
            knob = [f"min-width: {thumb_width}px;", f"min-height: {thumb_height - 10}px;",
                    f"margin: 0 {after}px 0 {before}px;"]
        else:
            size = [f"min-height: {height}px;"]
            knob = [f"min-height: {thumb_height}px;", f"min-width: {thumb_width - 10}px;",
                    f"margin: {before}px 0 {after}px 0;"]
        lines += stretching_rule(f"scrollbar.{direction} trough", scroll_bar[track], [0, 0, 0, 0],
                                 size + ["margin: 0;", "padding: 0;"])
        lines += stretching_rule(f"scrollbar.{direction} slider", scroll_bar[thumb], thumb_slice, knob)
    if "corner" in scroll_bar:
        lines += [f"scrolledwindow junction {{ background: {gtk_picture(None, Path(scroll_bar['corner']).name)} center / 100% 100%; border: none; }}", ""]
    return lines


def joined_part(image, density, edges, line, part):
    """One button of a joined row: the picture's caps traded for its plain middle where it meets a neighbour,
    with the dividing line as its last column unless it ends the row."""
    left, right = edges[3] * density, edges[1] * density
    width, height = image.size
    plain = image.crop((left, 0, left + density, height))
    made = image.copy()
    if part in ("middle", "last"):
        made.paste(plain.resize((left, height), Image.NEAREST), (0, 0))
    if part in ("first", "middle"):
        made.paste(plain.resize((right, height), Image.NEAREST), (width - right, 0))
        made.paste(line.resize((density, height), Image.NEAREST), (width - density, 0))
    return made


def divider_column(picture, density):
    """The darkest column of a divider picture, at one logical pixel."""
    middle_row = picture.height // 2
    column = min(range(picture.width), key=lambda x: sum(picture.getpixel((x, middle_row))[:3]))
    column -= column % density
    return picture.crop((column, 0, column + density, picture.height))


def write_joined_parts(theme_directory, assets_directory, looks, separator, edges):
    """Writes NAME-join-first, -middle and -last of each picture in `looks`, at both densities."""
    for file_name in looks:
        source = theme_directory / file_name
        stem = Path(file_name).stem
        for suffix in ("", "@2x"):
            path = double_density(source) if suffix else source
            image = Image.open(path).convert("RGBA")
            density = image.width // Image.open(source).width
            divider = Image.open(double_density(theme_directory / separator) if suffix else theme_directory / separator)
            line = divider_column(divider.convert("RGBA"), density).resize((density, image.height), Image.NEAREST)
            for part in ("first", "middle", "last"):
                joined_part(image, density, edges, line, part).save(assets_directory / f"{stem}-join-{part}{suffix}.png")


def joined_name(file_name, part):
    return f"{Path(file_name).stem}-join-{part}.png"


def write_spinner(spinner, assets_directory):
    """Draws the spinner's steps side by side in one strip, its darkest spoke a step further round in each."""
    head, tail = color_tuple(spinner["head"]), color_tuple(spinner["tail"])
    inner, outer = spinner["radii"]
    count = spinner["spokes"]
    for density, suffix in ((1, ""), (2, "@2x")):
        size = spinner["size"] * density
        # the first step again at the end, so a step that lands on the strip's end still shows a spinner
        strip = Image.new("RGBA", (size * (count + 1), size), (0, 0, 0, 0))
        # drawn four times larger and scaled down, for smooth spokes
        fine = density * 4
        for step in range(count):
            image = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            centre, half = size * 2, spinner["spoke_width"] * fine / 2
            for spoke in range(count):
                share = spoke / (count - 1)
                color = tuple(round(head[part] + (tail[part] - head[part]) * share) for part in range(4))
                angle = math.radians(-90 + 360 * (step - spoke) / count)
                ends = [(centre + radius * fine * math.cos(angle), centre + radius * fine * math.sin(angle))
                        for radius in (inner + spinner["spoke_width"] / 2, outer - spinner["spoke_width"] / 2)]
                draw.line(ends, fill=color, width=round(spinner["spoke_width"] * fine))
                for x, y in ends:
                    draw.ellipse((x - half, y - half, x + half, y + half), fill=color)
            image = image.resize((size, size), Image.LANCZOS)
            strip.paste(image, (step * size, 0))
            if step == 0:
                strip.paste(image, (count * size, 0))
        strip.save(assets_directory / f"spinner{suffix}.png")


def write_turned(theme_directory, assets_directory, file_name):
    """The picture turned upright, for vertical controls, as NAME-vertical."""
    stem = Path(file_name).stem
    for suffix in ("", "@2x"):
        source = theme_directory / file_name
        path = double_density(source) if suffix else source
        Image.open(path).transpose(Image.Transpose.TRANSPOSE).save(assets_directory / f"{stem}-vertical{suffix}.png")


def header_cell(theme_directory, list_header, key, double):
    """A header picture with the column divider as its last column, at one density."""
    source = theme_directory / list_header[key]
    image = Image.open(double_density(source) if double else source).convert("RGBA")
    density = image.width // Image.open(source).width
    divider = theme_directory / list_header["separator"]
    divider = Image.open(double_density(divider) if double else divider).convert("RGBA")
    image.paste(divider_column(divider, density).resize((density, image.height), Image.NEAREST),
                (image.width - density, 0))
    return image


def write_header_cell(theme_directory, assets_directory, list_header):
    """Each header picture with the column divider as its last column."""
    for key in ("normal", "pressed"):
        if key in list_header:
            for double, suffix in ((False, ""), (True, "@2x")):
                header_cell(theme_directory, list_header, key, double).save(
                    assets_directory / f"{Path(list_header[key]).stem}-cell{suffix}.png")


def glyph_of(path):
    """The picture cut to what it draws, and that box in logical pixels."""
    box = Image.open(path).convert("RGBA").getchannel("A").getbbox()
    image = Image.open(double_density(path)).convert("RGBA")
    density = image.width // Image.open(path).width
    return image.crop(tuple(edge * density for edge in box)), box


def write_cropped(theme_directory, assets_directory, file_name):
    """A picture cut to what it draws, as NAME-glyph, for arrows drawn as icons."""
    stem = Path(file_name).stem
    box = Image.open(theme_directory / file_name).convert("RGBA").getchannel("A").getbbox()
    for suffix in ("", "@2x"):
        source = theme_directory / file_name
        image = Image.open(double_density(source) if suffix else source).convert("RGBA")
        density = image.width // Image.open(source).width
        image.crop(tuple(edge * density for edge in box)).save(assets_directory / f"{stem}-glyph{suffix}.png")


def write_halves(theme_directory, assets_directory, file_name):
    """A picture cut across its middle, as NAME-upper and NAME-lower."""
    stem = Path(file_name).stem
    source = theme_directory / file_name
    upper = Image.open(source).height // 2
    for suffix in ("", "@2x"):
        image = Image.open(double_density(source) if suffix else source).convert("RGBA")
        cut = upper * image.width // Image.open(source).width
        image.crop((0, 0, image.width, cut)).save(assets_directory / f"{stem}-upper{suffix}.png")
        image.crop((0, cut, image.width, image.height)).save(assets_directory / f"{stem}-lower{suffix}.png")


def headerbar_tool_button_rules(tool_button, stretching_rule, picture_size, version,
                                down_glyph=None, theme_directory=None, smooth=False):
    """GTK 3, GTK 4 and libadwaita header bar buttons drawn as Mavericks tool bar buttons."""
    _, height = picture_size(tool_button["normal"])
    top, right, bottom, left = tool_button["slice"]
    pad_left = max(0, TOOL_BUTTON_SIDE_PADDING - left)
    pad_right = max(0, TOOL_BUTTON_SIDE_PADDING - right)
    min_width = max(0, TOOL_BUTTON_MIN_WIDTH - left - right - pad_left - pad_right)
    # 6 px top + 7 px bottom inside 36 px GTK 3 headerbar gives exact 23 px height (7 px each in GTK 4)
    margin_decl = "margin: 6px 0 7px 0;" if version == "gtk-3.0" else "margin: 7px 0;"
    more = [f"padding: 0 {pad_right}px 0 {pad_left}px;", f"min-width: {min_width}px;",
            f"min-height: {height - top - bottom}px;", margin_decl, "outline-style: none;",
            "-gtk-icon-shadow: none;", "font-weight: normal;"]
    btn = ("button:not(.titlebutton):not(.close):not(.minimize):not(.maximize)"
           ":not(.suggested-action):not(.destructive-action)")
    base = f"headerbar {btn}"
    looks = (("normal", ("",)), ("normal_inactive", (":backdrop",)),
             ("pressed", (":active", ":hover:active", ":checked", ":hover:checked")),
             ("disabled", (":disabled", ":backdrop:disabled")))
    found = ["headerbar { min-height: 36px; }", ""]
    for look, states in looks:
        if look not in tool_button:
            continue
        selector = ", ".join(f"{base}{state}" for state in states)
        found += stretching_rule(selector, tool_button[look], tool_button["slice"], more)
    # join adjacent buttons inside headerbar .linked groups while leaving entry + button standalone
    linked = "headerbar .linked:not(.vertical) >"
    first_sel = f"{linked} {btn}:first-child:not(:last-child)"
    mid_sel = f"{linked} {btn} + {btn}:not(:last-child)"
    last_sel = f"{linked} {btn} + {btn}:last-child"
    first_slice = [top, 1, bottom, left]
    mid_slice = [top, 1, bottom, 1]
    last_slice = [top, right, bottom, 1]
    first_more = [f"padding: 0 {TOOL_BUTTON_SIDE_PADDING - 1}px 0 {pad_left}px;",
                  f"min-width: {max(0, TOOL_BUTTON_MIN_WIDTH - left - 1 - pad_left - (TOOL_BUTTON_SIDE_PADDING - 1))}px;",
                  f"min-height: {height - top - bottom}px;", margin_decl,
                  "outline-style: none;", "-gtk-icon-shadow: none;", "font-weight: normal;"]
    mid_more = [f"padding: 0 {TOOL_BUTTON_SIDE_PADDING - 1}px;",
                f"min-width: {max(0, TOOL_BUTTON_MIN_WIDTH - 2 - 2 * (TOOL_BUTTON_SIDE_PADDING - 1))}px;",
                f"min-height: {height - top - bottom}px;", margin_decl,
                "outline-style: none;", "-gtk-icon-shadow: none;", "font-weight: normal;"]
    last_more = [f"padding: 0 {pad_right}px 0 {TOOL_BUTTON_SIDE_PADDING - 1}px;",
                 f"min-width: {max(0, TOOL_BUTTON_MIN_WIDTH - right - 1 - pad_right - (TOOL_BUTTON_SIDE_PADDING - 1))}px;",
                 f"min-height: {height - top - bottom}px;", margin_decl,
                 "outline-style: none;", "-gtk-icon-shadow: none;", "font-weight: normal;"]
    for look, states in looks:
        if look not in tool_button:
            continue
        stem = Path(tool_button[look]).stem
        size = picture_size(tool_button[look])
        found += stretching_rule(", ".join(f"{first_sel}{state}" for state in states),
                                 f"{stem}-join-first.png", first_slice, first_more, size)
        found += stretching_rule(", ".join(f"{mid_sel}{state}" for state in states),
                                 f"{stem}-join-middle.png", mid_slice, mid_more, size)
        found += stretching_rule(", ".join(f"{last_sel}{state}" for state in states),
                                 f"{stem}-join-last.png", last_slice, last_more, size)
    # joined split-menu dropdown button (e.g. Lutris's view switcher + dropdown arrow)
    popup_last = f"{linked} {btn} + {btn}.popup:last-child"
    arrow_w = max(0, 17 - right - 1 - 4)
    found += [f"{popup_last} {{ min-width: {arrow_w}px; padding: 0 2px; }}", ""]
    if version == "gtk-3.0" and down_glyph is not None and theme_directory is not None:
        glyph_name = f"{Path(down_glyph).stem}-tool-glyph.png"
        _, (gw, gh) = toolbar_down_arrow(theme_directory / down_glyph)
        found += [f"{popup_last} > image {{",
                  "  color: transparent;",
                  f"  background: {gtk_picture(version, glyph_name)} center / {gw}px {gh}px no-repeat;",
                  "  margin: 0 -4px;",
                  "}",
                  f"{popup_last}:backdrop > image, {popup_last}:disabled > image {{ opacity: 0.58; }}", ""]
    return found + tool_label_rules(tool_button.get("label"), (base,), smooth, version)


def switch_lines(controls):
    """Mavericks Aqua switch track and bevelled round slider knob."""
    accent = css_color(controls.get("highlight_color", "#3584e4"))
    return [
        f"{steady('switch')} {{",
        "  min-height: 18px; min-width: 36px; padding: 1px; border-radius: 10px;",
        "  border: 1px solid rgba(0, 0, 0, 0.28);",
        "  background-image: linear-gradient(to bottom, #d4d4d4, #e9e9e9);",
        "  background-color: transparent;",
        "  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.16);",
        "  font-size: 0; color: transparent;",
        "}",
        f"{steady('switch:checked')} {{",
        f"  background-image: linear-gradient(to bottom, shade({accent}, 0.88), shade({accent}, 1.12));",
        "  background-color: transparent;",
        f"  border-color: shade({accent}, 0.72);",
        "  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.22);",
        "}",
        "switch:checked:backdrop, switch:checked:backdrop:hover {",
        "  background-image: linear-gradient(to bottom, #b8b8b8, #d2d2d2);",
        "  background-color: transparent;",
        "  border-color: rgba(0, 0, 0, 0.25);",
        "}",
        "switch > slider, switch > slider:hover, switch:hover > slider,"
        " switch:checked > slider, switch:checked:hover > slider, switch:backdrop > slider {",
        "  min-width: 16px; min-height: 16px; border-radius: 99px; margin: 0;",
        "  background-image: linear-gradient(to bottom, #ffffff, #e6e6e6);",
        "  border: 1px solid rgba(0, 0, 0, 0.32);",
        "  box-shadow: 0 1px 1px rgba(0, 0, 0, 0.18);",
        "}",
        "",
    ]


def write_trimmed_buttons(button, theme_directory, assets_directory):
    """Writes NAME-trim at both densities when button art carries transparent side margins."""
    x0, x1, _, _, _ = button_kvantum_layout(button, theme_directory)
    width, height = Image.open(theme_directory / button["normal"]).size
    if x0 == 0 and x1 == width:
        return
    keys = ("normal", "pressed", "disabled", "default", "default_pressed", "default_inactive", "default_pulsed")
    for file_name in dict.fromkeys(button[key] for key in keys if key in button):
        source = theme_directory / file_name
        stem = Path(file_name).stem
        for suffix in ("", "@2x"):
            path = double_density(source) if suffix else source
            image = Image.open(path).convert("RGBA")
            density = image.width // width
            image.crop((x0 * density, 0, x1 * density, height * density)).save(
                assets_directory / f"{stem}-trim{suffix}.png")


def write_joined_tool_parts(theme, theme_directory, assets_directory):
    """Writes joined left/right halves of tool bar button art with a 1 px divider between them."""
    tool_button = theme["controls"].get("tool_button")
    if tool_button is None or "normal" not in tool_button:
        return
    app_store = theme.get("app_store", {})
    sep_entry = app_store.get("back_forward_separator", {})
    sep_path = theme_directory / sep_entry["image"] if isinstance(sep_entry, dict) and "image" in sep_entry else None
    sep_inactive_entry = app_store.get("back_forward_separator_inactive", {})
    sep_inactive_path = (theme_directory / sep_inactive_entry["image"]
                         if isinstance(sep_inactive_entry, dict) and "image" in sep_inactive_entry else sep_path)
    edges = tool_button["slice"]
    for key in ("normal", "normal_inactive", "pressed", "disabled"):
        if key not in tool_button:
            continue
        source = theme_directory / tool_button[key]
        stem = Path(tool_button[key]).stem
        line_source = sep_inactive_path if key == "normal_inactive" else sep_path
        logical = Image.open(source).size
        for suffix in ("", "@2x"):
            path = double_density(source) if suffix else source
            image = Image.open(path).convert("RGBA")
            density = image.width // logical[0]
            left, right = edges[3] * density, edges[1] * density
            plain = image.crop((left, 0, left + density, image.height))
            seam_first = image.copy()
            seam_first.paste(plain.resize((right, image.height), Image.NEAREST), (image.width - right, 0))
            seam_first.save(assets_directory / f"{stem}-seam-first{suffix}.png")
            seam_middle = seam_first.copy()
            seam_middle.paste(plain.resize((left, image.height), Image.NEAREST), (0, 0))
            seam_middle.save(assets_directory / f"{stem}-seam-middle{suffix}.png")
            first = seam_first.copy()
            if line_source is not None:
                art = Image.open(double_density(line_source) if suffix else line_source).convert("RGBA")
                strip = divider_column(art, density)
                strip = strip.crop((0, 0, density, min(strip.height, image.height)))
                offset = density if strip.height + density <= image.height else 0
                first.paste(strip, (image.width - density, offset))
            else:
                middle_row = image.height // 2
                rim = next(image.getpixel((x, middle_row)) for x in range(image.width)
                           if image.getpixel((x, middle_row))[3] > 0)
                rows = [y for y in range(image.height) if image.getpixel((image.width // 2, y))[3] > 64]
                if rows:
                    first.paste(rim, (image.width - density, rows[0], image.width, rows[-1] + 1))
            first.save(assets_directory / f"{stem}-join-first{suffix}.png")
            middle = first.copy()
            middle.paste(plain.resize((left, image.height), Image.NEAREST), (0, 0))
            middle.save(assets_directory / f"{stem}-join-middle{suffix}.png")
            last = image.copy()
            last.paste(plain.resize((left, image.height), Image.NEAREST), (0, 0))
            last.save(assets_directory / f"{stem}-join-last{suffix}.png")


def write_trimmed_popup(popup_button, theme_directory, assets_directory):
    """Writes NAME-trim at both densities when popup button art carries transparent outer margins."""
    normal = Image.open(theme_directory / popup_button["normal"]).convert("RGBA")
    pw, ph = normal.size
    bbox = normal.getchannel("A").getbbox() or (0, 0, pw, ph)
    if bbox == (0, 0, pw, ph):
        return
    x0, y0, x1, y1 = bbox
    for file_name in dict.fromkeys(popup_button[key] for key in ("normal", "pressed", "disabled") if key in popup_button):
        source = theme_directory / file_name
        stem = Path(file_name).stem
        for suffix in ("", "@2x"):
            path = double_density(source) if suffix else source
            image = Image.open(path).convert("RGBA")
            density = image.width // pw
            image.crop((x0 * density, y0 * density, x1 * density, y1 * density)).save(
                assets_directory / f"{stem}-trim{suffix}.png")


def write_made_pictures(theme, theme_directory, assets_directory):
    """Pictures GTK needs that the theme holds only in another form."""
    controls = theme["controls"]
    if "button" in controls:
        write_trimmed_buttons(controls["button"], theme_directory, assets_directory)
    if "popup_button" in controls:
        write_trimmed_popup(controls["popup_button"], theme_directory, assets_directory)
    write_joined_tool_parts(theme, theme_directory, assets_directory)
    for key in ("segments", "tabs"):
        table = controls.get(key)
        if table is None or "separator" not in table:
            continue
        looks = [table[state] for state in ("normal", "pressed", "selected", "selected_inactive") if state in table]
        write_joined_parts(theme_directory, assets_directory, looks, table["separator"], table["slice"])
    if "spinner" in controls:
        write_spinner(controls["spinner"], assets_directory)
    for file_name in controls.get("stepper", {}).values():
        write_halves(theme_directory, assets_directory, file_name)
    if "slider" in controls:
        write_turned(theme_directory, assets_directory, controls["slider"]["track"])
    list_header = controls.get("list_header")
    if list_header is not None:
        write_header_cell(theme_directory, assets_directory, list_header)
        for key in ("up", "down"):
            if key in list_header:
                write_cropped(theme_directory, assets_directory, list_header[key])
        if "down" in list_header:
            down_path = theme_directory / list_header["down"]
            stem = Path(list_header["down"]).stem
            for density, suffix in ((1, ""), (2, "@2x")):
                img, _ = toolbar_down_arrow(down_path, density=density)
                img.save(assets_directory / f"{stem}-tool-glyph{suffix}.png")


def gtk_css(theme, theme_directory, version, libadwaita=False):
    """The CSS for one GTK version; returns (text, middles for cut_middles())."""
    controls = theme["controls"]
    middles = []
    lines = ["/* Written by make_app_theme.py from the desktop theme. Do not edit. */"]
    if not libadwaita:
        lines.append((GTK_DARK_BASE_IMPORT if controls.get("dark", False) else GTK_BASE_IMPORT)[version])
    lines += [
        "",
        *csd_frame_lines(theme),
        *csd_header_bar_lines(theme),
    ]
    # only the gtk 3 module gives a program the desktop's title bar
    if version == "gtk-3.0":
        lines += framed_header_bar_lines(theme)

    tooltip = theme.get("fonts", {}).get("tooltip", {})
    if tooltip.get("size"):
        lines += [f"tooltip {{ font-size: {tooltip['size']}px; }}", ""]

    if "window_color" in controls:
        text_rule = f" color: {controls['text_color']};" if "text_color" in controls else ""
        lines += [
            f"{steady('window, dialog, .background')} {{ background-color: {controls['window_color']};{text_rule} }}",
            "",
        ]

    if "highlight_color" in controls:
        selected_text = controls.get("highlight_text_color", "#ffffff")
        lines += [
            f"selection, *:selected {{ background-color: {controls['highlight_color']}; color: {selected_text}; }}",
            "",
            # some programs draw the chosen tab as selected, and stock marks it with a line
            f"notebook > header tab:selected {{ background-color: transparent; color: {controls.get('text_color', '#000000')}; }}",
            "",
        ]

    # Libadwaita (GTK 4) reads named @define-color tokens rather than GTK 3's
    # theme_bg_color / theme_fg_color, so provide them from [controls].
    if version == "gtk-4.0":
        adw_colors = []
        root_vars = []
        if "window_color" in controls:
            tool_bar = controls.get("tool_bar")
            header_bg = tool_bar["fill"][0] if tool_bar and tool_bar.get("fill") else controls["window_color"]
            header_bg_in = (tool_bar["fill_inactive"][0] if tool_bar and tool_bar.get("fill_inactive")
                            else controls["window_color"])
            adw_colors.append(f"@define-color window_bg_color {controls['window_color']};")
            adw_colors.append(f"@define-color headerbar_bg_color {header_bg};")
            adw_colors.append(f"@define-color sidebar_bg_color {controls['window_color']};")
            root_vars += [f"--window-bg-color: {controls['window_color']};",
                          f"--dialog-bg-color: {controls['window_color']};",
                          f"--headerbar-bg-color: {header_bg};",
                          f"--headerbar-backdrop-color: {header_bg_in};",
                          f"--sidebar-bg-color: {controls['window_color']};",
                          f"--sidebar-backdrop-color: {controls['window_color']};"]
        if "text_color" in controls:
            adw_colors.append(f"@define-color window_fg_color {controls['text_color']};")
            adw_colors.append(f"@define-color view_fg_color {controls['text_color']};")
            adw_colors.append(f"@define-color headerbar_fg_color {controls['text_color']};")
            adw_colors.append(f"@define-color sidebar_fg_color {controls['text_color']};")
            root_vars += [f"--window-fg-color: {controls['text_color']};",
                          f"--dialog-fg-color: {controls['text_color']};",
                          f"--view-fg-color: {controls['text_color']};",
                          f"--card-fg-color: {controls['text_color']};",
                          f"--headerbar-fg-color: {controls['text_color']};",
                          f"--sidebar-fg-color: {controls['text_color']};"]
        if "base_color" in controls:
            adw_colors.append(f"@define-color view_bg_color {controls['base_color']};")
            root_vars += [f"--view-bg-color: {controls['base_color']};",
                          f"--card-bg-color: {controls['base_color']};"]
        if "highlight_color" in controls:
            selected_text = controls.get("highlight_text_color", "#ffffff")
            adw_colors.append(f"@define-color accent_bg_color {controls['highlight_color']};")
            adw_colors.append(f"@define-color accent_fg_color {selected_text};")
            adw_colors.append(f"@define-color accent_color {controls['highlight_color']};")
            root_vars += [f"--accent-bg-color: {controls['highlight_color']};",
                          f"--accent-fg-color: {selected_text};",
                          f"--accent-color: {controls['highlight_color']};"]
        if adw_colors:
            lines += adw_colors + [""]
        if libadwaita and root_vars:
            lines += [":root {", *[f"  {var}" for var in root_vars], "}",
                      "list.boxed-list { border: 1px solid rgba(0, 0, 0, 0.16); border-radius: 6px;"
                      " box-shadow: none; }", ""]

    lines += text_selection_lines(controls, version)
    lines += steady_text_lines(controls)

    def stretching_rule(selector, file_name, slice_edges, more=(), size=None):
        """A rule that draws a node as a picture with fixed edge strips.

        GTK 3 ignores border-image's "fill", so the middle is cut out as a
        picture of its own and stretched as the background. GTK 3 fades the
        outer half pixel of a stretched picture, so the middle carries a
        spare pixel all round that the clip cuts off.
        """
        top, right, bottom, left = slice_edges
        edges = f"{top} {right} {bottom} {left}"
        widths = f"{top}px {right}px {bottom}px {left}px"
        name = Path(file_name).name
        middles.append((name, slice_edges))
        width, height = size or Image.open(theme_directory / file_name).size
        middle_width, middle_height = width - left - right, height - top - bottom
        return [
            f"{steady(selector)} {{",
            f"  background: {gtk_picture(version, middle_name(name))} center"
            f" / {100 * (middle_width + 2) / middle_width:g}% {100 * (middle_height + 2) / middle_height:g}% no-repeat;",
            "  background-origin: padding-box;",
            "  background-clip: padding-box;",
            "  box-shadow: none;",
            "  border-radius: 0;",
            "  border-style: solid;",
            f"  border-width: {widths};",
            f"  border-image: {gtk_picture(version, name)} {edges} fill / {widths} stretch;",
            *[f"  {line}" for line in more],
            "}",
            "",
        ]

    def picture_size(file_name):
        return Image.open(theme_directory / file_name).size

    button = controls.get("button")
    if button is not None:
        # trim clear outer margins and put the button's inner padding in CSS, before specialized controls
        x0, x1, trim_slice, extra_left, extra_right = button_kvantum_layout(button, theme_directory)
        orig_w, button_height = picture_size(button["normal"])
        trimmed = x0 > 0 or x1 < orig_w
        button_slice = trim_slice if trimmed else button.get("gtk_slice", button["slice"])
        trimmed_size = (x1 - x0, button_height) if trimmed else (orig_w, button_height)
        pad_left = max(0, extra_left - 1) if trimmed else 0
        pad_right = max(0, extra_right - 1) if trimmed else 0
        icon_pad = min(4, pad_left)

        def button_asset(state):
            return f"{Path(button[state]).stem}-trim.png" if trimmed else button[state]

        def button_rule(selector, state, extra=()):
            more = [f"padding: 0 {pad_right}px 0 {pad_left}px;",
                    f"color: {controls.get('text_color', '#000000')};",
                    f"min-height: {button_height - button_slice[0] - button_slice[2]}px;",
                    "min-width: 0;", "font-weight: normal;", *extra]
            return stretching_rule(selector, button_asset(state), button_slice, more, trimmed_size)

        lines += button_rule("button:not(.flat)", "normal")
        lines += button_rule("button:not(.flat):active, button:not(.flat):checked", "pressed")
        lines += button_rule("button:not(.flat):disabled", "disabled")
        lines += [f"button.image-button:not(.flat) {{ padding: 0 {icon_pad}px; }}",
                  f"button.flat {{ min-height: {button_height - button_slice[0] - button_slice[2]}px;"
                  " padding: 2px 6px; font-weight: normal; }",
                  "button.color:not(.flat), button.circular:not(.flat), button.osd:not(.flat) {"
                  " border-image: none; border-width: 1px; border-radius: 4px;"
                  " background-image: none; background-color: transparent; padding: 2px 4px; }", ""]
        if version == "gtk-3.0":
            # GtkButtonBox defaults to 27 px tall buttons
            lines += [f"buttonbox {{ -GtkButtonBox-child-min-height: {button_height}; -GtkButtonBox-child-min-width: 69; }}", ""]
        default = "button.suggested-action:not(.flat), button.default:not(.flat)"
        lines += button_rule(default, "default")
        lines += button_rule("button.suggested-action:not(.flat):active, button.default:not(.flat):active",
                             "default_pressed")
        # stock paints these red in rules that outrank the plain button's
        warning = "button.destructive-action:not(.flat)"
        lines += button_rule(warning, "normal", ["text-shadow: none;"])
        lines += button_rule(f"{warning}:active", "pressed")
        if "default_inactive" in button:
            backdrop = ", ".join(f"{part}{state}" for part in default.split(", ")
                                 for state in (":backdrop", ":backdrop:hover"))
            lines += button_rule(backdrop, "default_inactive")
        if "default_pulsed" in button:
            lines += default_pulse_lines(button, button_slice, version, default, middles, button_asset)
        # stock joins an alert's buttons into one strip, which cuts the pictures
        alert = "messagedialog.csd .dialog-action-area"
        lines += [f"{alert} {{ margin: 0 12px 12px 12px; }}",
                  f"{alert} button:not(.flat), {alert} button:not(.flat):first-child,"
                  f" {alert} button:not(.flat):last-child {{",
                  f"  padding: 0 {pad_right}px 0 {pad_left}px; border-style: solid; margin: 0 4px;",
                  "}", ""]

    text_field = controls.get("text_field")
    if text_field is not None:
        more = field_box(text_field["slice"], picture_size(text_field["normal"])[1], controls)
        lines += stretching_rule("entry", text_field["normal"], text_field["slice"], more)
        if "disabled" in text_field:
            lines += stretching_rule("entry:disabled", text_field["disabled"], text_field["slice"], more)
    search_field = controls.get("search_field")
    if search_field is not None:
        more = field_box(search_field["slice"], picture_size(search_field["normal"])[1], controls)
        lines += stretching_rule("entry.search", search_field["normal"], search_field["slice"], more)
        if "disabled" in search_field:
            lines += stretching_rule("entry.search:disabled", search_field["disabled"], search_field["slice"], more)
        lines += search_ring_lines(picture_size(search_field["normal"])[1], version)
    stepper = controls.get("stepper")
    if stepper is not None and text_field is not None:
        lines += stepper_lines(stepper, text_field, version, picture_size(stepper["normal"]),
                               picture_size(text_field["normal"])[1],
                               stretching_rule("spinbutton:not(.vertical) > " + ("entry" if version == "gtk-3.0" else "text"),
                                               text_field["normal"], text_field["slice"],
                                               field_box(text_field["slice"], picture_size(text_field["normal"])[1],
                                                         controls)))
    lines += joined_field_lines(controls, version)

    # [controls.tabs] is Kvantum-only: one border image per tab left gaps
    # and stray edges in GTK, so GTK keeps its stock tabs.
    lines += side_tab_lines()

    popup_button = controls.get("popup_button")
    if popup_button is not None:
        normal_popup = Image.open(theme_directory / popup_button["normal"]).convert("RGBA")
        pw, ph = normal_popup.size
        pbbox = normal_popup.getchannel("A").getbbox() or (0, 0, pw, ph)
        p_trimmed = pbbox != (0, 0, pw, ph)
        px0, py0, px1, py1 = pbbox
        raw_top, raw_right, raw_bottom, raw_left = popup_button["slice"]
        popup_slice = ([min(3, max(1, raw_top - py0)), max(1, raw_right - (pw - px1)),
                        min(3, max(1, raw_bottom - (ph - py1))), max(1, raw_left - px0)]
                       if p_trimmed else popup_button["slice"])
        popup_size = (px1 - px0, py1 - py0) if p_trimmed else (pw, ph)

        def popup_asset(state):
            return f"{Path(popup_button[state]).stem}-trim.png" if p_trimmed else popup_button[state]

        left_pad = (max(0, popup_button["text_inset"] - px0 - popup_slice[3])
                    if "text_inset" in popup_button else 0)
        more = [f"padding: 0 0 0 {left_pad}px;", f"color: {controls.get('text_color', '#000000')};",
                f"min-height: {popup_size[1] - popup_slice[0] - popup_slice[2]}px;", "font-weight: normal;"]
        boxes = ["combobox button.combo", "dropdown > button:not(.flat)"]

        def every(state):
            return ", ".join(box + state for box in boxes)

        lines += stretching_rule(every(""), popup_asset("normal"), popup_slice, more, popup_size)
        if "pressed" in popup_button:
            lines += stretching_rule(f"{every(':active')}, {every(':checked')}", popup_asset("pressed"),
                                     popup_slice, more, popup_size)
        if "disabled" in popup_button:
            lines += stretching_rule(every(":disabled"), popup_asset("disabled"), popup_slice, more, popup_size)
        if popup_button.get("includes_arrows", False):
            lines += [f"{', '.join(box + ' arrow' for box in boxes)} {{ -gtk-icon-source: none; min-width: 0; min-height: 0; }}",
                      "dropdown > button > box > stack > row { padding: 0; min-height: 0; }", ""]

    progress_bar = controls.get("progress_bar")
    if progress_bar is not None:
        track_height = picture_size(progress_bar["track"])[1]
        fill_width, fill_height = picture_size(progress_bar["fill"])
        top, right, bottom, left = progress_bar["track_slice"]
        # Horizontal bars only: the pictures are not turned for upright ones.
        # stock names the full node path, and a shorter selector loses to it in GTK 4
        lines += stretching_rule("progressbar.horizontal > trough", progress_bar["track"],
                                 progress_bar["track_slice"],
                                 [f"min-height: {track_height - top - bottom}px;", "padding: 0;"])
        if not progress_bar.get("shows_percentage", True):
            lines += ["progressbar text { opacity: 0; }", ""]
        lines += [
            f"{steady('progressbar.horizontal > trough > progress')} {{",
            f"  background: {gtk_picture(version, Path(progress_bar['fill']).name)} repeat-x;",
            f"  background-size: {fill_width}px {fill_height}px;",
            f"  min-height: {fill_height}px;",
            "  border: none;",
            "  border-radius: 0;",
            "  box-shadow: none;",
            "  margin: 0;",
            "}",
            "",
        ]
        lines += progress_state_lines(progress_bar, version, fill_width)

    slider = controls.get("slider")
    if slider is not None:
        track_height = picture_size(slider["track"])[1]
        top, right, bottom, left = slider["track_slice"]
        # GTK 3 puts a contents node between the scale and its trough
        lines += stretching_rule("scale.horizontal trough", slider["track"], slider["track_slice"],
                                 [f"min-height: {track_height - top - bottom}px;", "margin: 0;"])
        # The part of the groove before the knob has no look of its own.
        lines += [f"{steady('scale.horizontal trough > highlight')} {{ background: none; border: none; margin: 0; }}",
                  ""]

        def thumb_rule(selector, key, margin):
            width, height = picture_size(slider["thumb"])
            name = Path(slider.get(key, slider["thumb"])).name
            return [
                f"{steady(selector)} {{",
                f"  background: {gtk_picture(version, name)} center / {width}px {height}px no-repeat;",
                f"  min-width: {width}px;",
                f"  min-height: {height}px;",
                f"  margin: {margin};",
                "  border: none;",
                "  box-shadow: none;",
                "}",
                "",
            ]

        # the knob is centred on the groove and leaves it only its inner height across
        width, height = picture_size(slider["thumb"])
        along = (height - track_height) // 2
        spare = height - (track_height - top - bottom)
        near, far = spare // 2, spare - spare // 2
        for direction, margin in (("horizontal", f"-{near}px -{along}px -{far}px"),
                                  ("vertical", f"-{along}px -{far}px -{along}px -{near}px")):
            for state, key in (("", "thumb"), (":active", "thumb_pressed"), (":disabled", "thumb_disabled")):
                lines += thumb_rule(f"scale.{direction} trough > slider{state}", key, margin)

    tool_bar = controls.get("tool_bar")
    if tool_bar is not None:
        fill = tool_bar["fill"]
        lines += ["toolbar, .toolbar {"]
        lines += [f"  background-image: linear-gradient(to bottom, {fill[0]}, {fill[-1]});"]
        if "top_line" in tool_bar:
            lines += [f"  border-top: 1px solid {tool_bar['top_line']};"]
        if "bottom_line" in tool_bar:
            lines += [f"  border-bottom: 1px solid {tool_bar['bottom_line']};"]
        lines += ["}", ""]
        # "backdrop" is GTK's inactive window state.
        if "fill_inactive" in tool_bar:
            inactive_fill = tool_bar["fill_inactive"]
            lines += ["toolbar:backdrop, .toolbar:backdrop {"]
            lines += [f"  background-image: linear-gradient(to bottom, {inactive_fill[0]}, {inactive_fill[-1]});"]
            if "bottom_line_inactive" in tool_bar:
                lines += [f"  border-bottom: 1px solid {tool_bar['bottom_line_inactive']};"]
            lines += ["}", ""]

    selected_item = controls.get("selected_item")
    if selected_item is not None:
        items = "row:selected, treeview.view:selected, iconview:selected, flowboxchild:selected"
        fill = selected_item["fill"]
        lines += [f"{items} {{"]
        lines += [f"  background-image: linear-gradient(to bottom, {fill[0]}, {fill[-1]});"]
        edge_lines = []
        if "top_line" in selected_item:
            edge_lines.append(f"inset 0 1px {selected_item['top_line']}")
        if "bottom_line" in selected_item:
            edge_lines.append(f"inset 0 -1px {selected_item['bottom_line']}")
        if edge_lines:
            lines += [f"  box-shadow: {', '.join(edge_lines)};"]
        if "text_color" in selected_item:
            lines += [f"  color: {selected_item['text_color']};"]
        lines += ["}", ""]
        if "unfocused" in selected_item:
            # a list that is not being typed in, or sits in a window behind others, marks its pick in grey
            asleep = ("treeview.view:selected:not(:focus), treeview.view:selected:backdrop" if version == "gtk-3.0" else
                      "listview:not(:focus-within) > row:selected, columnview:not(:focus-within) row:selected,"
                      " treeview.view:selected:not(:focus), row:selected:backdrop, treeview.view:selected:backdrop")
            color = selected_item.get("unfocused_text_color", controls.get("text_color", "#000000"))
            lines += [f"{asleep} {{ background-image: none; background-color: {selected_item['unfocused']};"
                      f" box-shadow: none; color: {color}; }}", ""]

    # GTK 3 calls the boxes "check" and "radio"; GTK 4 kept the names.
    for kind, node in (("checkbox", "check"), ("radio", "radio")):
        indicator = controls.get(kind)
        if indicator is None:
            continue
        width, height = indicator["size"]

        def indicator_rule(selector, states, state):
            name = Path(states.get(state, states["normal"])).name
            return [
                f"{steady(selector)} {{",
                "  background: none; border: none; box-shadow: none;",
                f"  min-width: {width}px; min-height: {height}px;",
                f"  -gtk-icon-source: {gtk_picture(version, name)};",
                "}",
            ]

        for value, pseudo_class in (("off", ""), ("on", ":checked"), ("mixed", ":indeterminate")):
            states = indicator.get(value)
            if states is None:
                continue
            lines += indicator_rule(f"{node}{pseudo_class}", states, "normal")
            if "inactive" in states:
                lines += [f"{node}{pseudo_class}:backdrop, {node}{pseudo_class}:backdrop:hover {{"
                          f" -gtk-icon-source: {gtk_picture(version, Path(states['inactive']).name)}; }}"]
            lines += indicator_rule(f"{node}{pseudo_class}:active", states, "pressed")
            lines += indicator_rule(f"{node}{pseudo_class}:disabled", states, "disabled")
        lines.append("")

    lines += scroll_bar_lines(controls.get("scroll_bar"), stretching_rule, picture_size)

    def joined_rules(row, button, table, states, more, arrows=False):
        """A row of buttons joined into one control, each drawn as its place in the row.

        With `arrows` the row may hold a scroll arrow at each end, and the buttons beside them are its ends.
        A lone button is first and last as well, so its rule comes after theirs.
        """
        inner = ":not(:first-child):not(:last-child)"
        places = [("middle", [f"{button}{inner}"]), ("first", [f"{button}:first-child"]),
                  ("last", [f"{button}:last-child"]), (None, [f"{button}:only-child"])]
        if arrows:
            # gtk 3 keeps one place test per node, so the leading arrow's class outweighs the middle rule
            places[1][1].append(f"arrow + {button}{inner}")
            places[2][1].append(f"arrow.down ~ {button}:nth-last-child(2)")
            places[3][1].append(f"arrow.down + {button}:nth-last-child(2)")
        found = []
        for state, suffix in states:
            if state not in table:
                continue
            for part, selectors in places:
                top, right, bottom, left = table["slice"]
                edges = {None: table["slice"], "first": [top, 1, bottom, left], "last": [top, right, bottom, 1],
                         "middle": [top, 1, bottom, 1]}[part]
                name = table[state] if part is None else joined_name(table[state], part)
                selector = ", ".join(f"{row} > {each}{suffix}" for each in selectors)
                found += stretching_rule(selector, name, edges, more, picture_size(table[state]))
        return found

    text = css_color(controls.get("text_color", "#000000"))
    segments = controls.get("segments")
    if segments is not None:
        height = picture_size(segments["normal"])[1]
        top, _, bottom, _ = segments["slice"]
        more = ["padding: 0 8px;", f"min-height: {height - top - bottom}px;", "min-width: 0;", f"color: {text};",
                "margin: 0;", "outline-style: none;"]
        lines += joined_rules("stackswitcher", "button", segments,
                              (("normal", ""), ("pressed", ":active"), ("selected", ":checked"),
                               ("selected_inactive", ":checked:backdrop")), more)

    tabs = controls.get("tabs")
    if tabs is not None and "separator" in tabs:
        height = picture_size(tabs["normal"])[1]
        top, _, bottom, _ = tabs["slice"]
        selected_text = css_color(tabs.get("selected_text_color", controls.get("text_color", "#000000")))
        more = ["padding: 0 9px;", f"min-height: {height - top - bottom}px;", f"color: {text};", "margin: 0;",
                "outline-style: none;"]
        # the tabs sit across the pane's top edge
        lines += [f"{steady('notebook > header.top')} {{ background: none; border: none; padding: 0; box-shadow: none;"
                  f" margin-bottom: -{height // 2}px; }}",
                  f"{steady('notebook > header.top > tabs')} {{ margin: 0; }}", ""]
        lines += joined_rules("notebook > header.top > tabs", "tab", tabs,
                              (("normal", ""), ("pressed", ":active"), ("selected", ":checked")), more, arrows=True)
        lines += [f"{steady('notebook > header.top > tabs > tab:checked')} {{ color: {selected_text}; }}",
                  f"{steady('notebook > header.top > tabs > tab:checked label')} {{ color: {selected_text}; }}", ""]
        if "pane" in tabs:
            lines += stretching_rule("notebook > stack:not(:only-child)", tabs["pane"], tabs["pane_slice"],
                                     ["background-color: transparent;"])
            # the page starts where the tabs end, not under their lower half
            lines += [f"{steady('notebook > header.top + stack')} {{"
                      f" padding-top: {max(height // 2 - tabs['pane_slice'][0], 0)}px; }}", ""]
            # the pane is the box, stock draws another around the tabs too
            lines += [f"{steady('notebook.frame')} {{ border: none; }}", ""]

    list_header = controls.get("list_header")
    if list_header is not None:
        button = ("treeview.view header button" if version == "gtk-3.0"
                  else "columnview.view > header > button, treeview.view > header > button")
        height = picture_size(list_header["normal"])[1]
        top, _, bottom, _ = list_header["slice"]
        more = ["padding: 0 4px;", f"min-height: {height - top - bottom}px;", f"color: {text};",
                "font-weight: normal;", "border-radius: 0;"]
        if "label_size" in list_header:
            more.append(f"font-size: {list_header['label_size']}px;")

        def cell(key):
            return f"{Path(list_header[key]).stem}-cell.png"

        lines += stretching_rule(button, cell("normal"), list_header["slice"], more, picture_size(list_header["normal"]))
        if "pressed" in list_header:
            pressed = ", ".join(part + ":active" for part in button.split(", "))
            lines += stretching_rule(pressed, cell("pressed"), list_header["slice"], more,
                                     picture_size(list_header["pressed"]))
        arrow = "arrow" if version == "gtk-3.0" else "sort-indicator"
        for key, direction in (("up", "ascending"), ("down", "descending")):
            if key not in list_header:
                continue
            glyph = f"{Path(list_header[key]).stem}-glyph.png"
            left, top, right, bottom = Image.open(theme_directory / list_header[key]).convert("RGBA").getchannel("A").getbbox()
            width, height = right - left, bottom - top
            selector = ", ".join(f"{part} {arrow}.{direction}" for part in button.split(", "))
            if version == "gtk-3.0" and key == "up":
                # the program names the arrow's icon itself, so it goes clear and the glyph is drawn behind it
                lines += [f"{button} image {{ color: transparent; background: {gtk_picture(version, glyph)} center"
                          f" / {width}px {height}px no-repeat; }}"]
            elif version != "gtk-3.0":
                # as an icon gtk 4 stretches it to the row's height
                lines += [f"{selector} {{ -gtk-icon-source: none; background: {gtk_picture(version, glyph)} center"
                          f" / {width}px {height}px no-repeat; min-width: {width}px; min-height: {height}px; }}"]
        lines.append("")

    disclosure = controls.get("disclosure")
    if disclosure is not None:
        expanders = ("treeview.view.expander", "expander title > arrow") if version == "gtk-3.0" else \
            ("treeview.view.expander", "expander-widget > box > title > expander", "treeexpander > expander")
        for key, state in (("closed", ""), ("closed_pressed", ":active"), ("open", ":checked"),
                           ("open_pressed", ":checked:active")):
            if key in disclosure:
                selector = ", ".join(steady(part + state) for part in expanders)
                lines += [f"{selector} {{ -gtk-icon-source: {gtk_picture(version, Path(disclosure[key]).name)};"
                          f" color: transparent; min-width: 13px; min-height: 13px; }}"]
        lines.append("")

    spinner = controls.get("spinner")
    if spinner is not None:
        size, steps = spinner["size"], spinner["spokes"]
        # the steps are one strip that slides past, gtk animates no picture swaps
        lines += [f"@keyframes mavernix-spin {{ from {{ background-position: 0 0; }} to {{ background-position: -{size * steps}px 0; }} }}",
                  f"spinner {{ background: {gtk_picture(version, 'spinner.png')} 0 0 / {size * (steps + 1)}px {size}px no-repeat;"
                  f" -gtk-icon-source: none; min-width: {size}px; min-height: {size}px; color: transparent; opacity: 0; }}",
                  "spinner:checked { opacity: 1; }",
                  f"spinner:checked {{ animation: mavernix-spin {spinner['turn_ms']}ms steps({steps}) infinite; }}", ""]

    level_bar = controls.get("level_bar")
    if level_bar is not None:
        def bands(colors):
            count = len(colors)
            stops = ", ".join(f"{css_color(color)} {100 * row / count:g}%, {css_color(color)} {100 * (row + 1) / count:g}%"
                              for row, color in enumerate(colors))
            return f"linear-gradient(to bottom, {stops})"

        trough = "levelbar trough" if version == "gtk-3.0" else "levelbar > trough"
        lines += [f"{steady(trough)} {{ background-image: {bands(level_bar['track'])}; border: none; padding: 0;"
                  f" min-height: {len(level_bar['track'])}px; border-radius: 0; box-shadow: none; }}",
                  f"{steady(trough + ' block')} {{ border: none; border-radius: 0; min-height: {len(level_bar['fill'])}px; box-shadow: none; }}",
                  f"{steady(trough + ' block.empty')}, {steady(trough + ' block.full')} {{ background: none; }}",
                  f"{steady(trough + ' block:not(.empty)')}, {steady(trough + ' block.high')}, {steady(trough + ' block.low')}"
                  f" {{ background-image: {bands(level_bar['fill'])}; background-color: transparent; }}", ""]

    group_box = controls.get("group_box")
    if group_box is not None:
        # a frame without a shadow is only a container, as gimp's toolbox header
        selector = "frame > border:not(.flat)" if version == "gtk-3.0" else "frame:not(.flat)"
        lines += stretching_rule(selector, group_box["picture"], group_box["slice"], ["background-color: transparent;"])

    tool_button = controls.get("tool_button")
    # older imports hold tool bar settings without the pictures
    if tool_button is not None and "normal" in tool_button:
        down_glyph = controls.get("list_header", {}).get("down")
        smooth = smooth_labels(controls)
        if version == "gtk-3.0":
            lines += tool_button_rules(tool_button, stretching_rule, picture_size,
                                       down_glyph=down_glyph, theme_directory=theme_directory, smooth=smooth)
        lines += headerbar_tool_button_rules(tool_button, stretching_rule, picture_size, version,
                                             down_glyph=down_glyph, theme_directory=theme_directory, smooth=smooth)
    lines += switch_lines(controls)

    slider = controls.get("slider")
    if slider is not None:
        lines += slider_extra_lines(slider, version, stretching_rule, picture_size)

    combo_box = controls.get("combo_box")
    if combo_box is not None:
        box = "combobox entry.combo + button.combo" if version == "gtk-3.0" else "combobox > box > entry.combo + button.combo"
        more = ["padding: 0;", "min-height: 0;", "min-width: 0;", f"color: {text};"]
        lines += stretching_rule(box, combo_box["button"], combo_box["slice"], more)
        if "button_pressed" in combo_box:
            lines += stretching_rule(f"{box}:active, {box}:checked", combo_box["button_pressed"], combo_box["slice"], more)
        lines += [f"{box} arrow {{ -gtk-icon-source: none; min-width: {picture_size(combo_box['button'])[0] - combo_box['slice'][1] - combo_box['slice'][3]}px; }}", ""]
    lines += focus_ring_lines(controls, version)
    lines += gtk_window_buttons(theme, version)
    return "\n".join(lines) + "\n", middles


# which of mozilla's title bar buttons shows each of the theme's
MOZILLA_BUTTONS = {"close": ["titlebar-close"], "minimize": ["titlebar-min"],
                   "maximize": ["titlebar-max", "titlebar-restore"]}


def mozilla_picture(file_name):
    stem, dot, extension = file_name.rpartition(".")
    folder = "../gtk-3.0/assets"
    return f'image-set(url("{folder}/{file_name}") 1x, url("{folder}/{stem}@2x.{extension}") 2x)'


def mozilla_titlebar_css(theme):
    """Firefox and Thunderbird draw their own buttons from icon names and read no GTK style for them."""
    buttons = theme["window"]["buttons"]
    width, height = buttons["size"]
    spacing, inset = buttons["spacing"], buttons["edge_inset"]
    icon = "> .toolbarbutton-icon"
    lines = [
        "/* Written by make_app_theme.py from the desktop theme. Do not edit. */",
        ".titlebar-buttonbox {",
        f"  --titlebar-button-size: {width}px !important;",
        f"  --titlebar-button-spacing: {spacing / 2:g}px !important;",
        f"  --titlebar-button-end-spacing: {inset}px !important;",
        "}",
        "",
        "@media (-moz-gtk-csd-reversed-placement) {",
        "  .titlebar-buttonbox {",
        f"    padding-inline-start: {inset - spacing / 2:g}px !important;",
        "  }",
        "}",
        "",
        f".titlebar-button {icon} {{",
        "  appearance: none !important;",
        f"  width: {width}px !important;",
        f"  height: {height}px !important;",
        "  transition: none !important;",
        "}",
        "",
        # a theme add-on may round every window it is not told is maximized
        ":root[tiled] > body, :root[tiled] > body::before, :root[tiled] #gkshadow {",
        "  border-radius: 0 !important;",
        "}",
        "",
    ]
    for name, classes in MOZILLA_BUTTONS.items():
        looks = buttons[name]
        for state, selector in (("normal", ".{0} {1}"), ("inactive", ".{0} {1}:-moz-window-inactive"),
                                ("hover", ".titlebar-buttonbox:hover .{0} {1}" if buttons.get("hover_together") else ".{0}:hover {1}"),
                                ("pressed", ".{0}:hover:active {1}")):
            fill = looks.get(state, looks["normal"])
            picture = mozilla_picture(button_picture_name(looks, name, state)) if "image" in fill else None
            declarations = " ".join(button_look(fill, picture, width, height)).replace(";", " !important;")
            lines += [", ".join(selector.format(button, icon) for button in classes) + " {",
                      f"  {declarations}", "}", ""]
    return "\n".join(lines)


def write_mozilla_style(theme, output_directory):
    if not theme.get("window", {}).get("buttons"):
        return
    folder = output_directory / "share" / "themes" / APP_THEME_NAME / "mozilla"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "titlebar.css").write_text(mozilla_titlebar_css(theme))
    # the bar is hidden until a menu opens, then it stays and pushes the tabs down
    (folder / "global-menu.css").write_text("#toolbar-menubar { visibility: collapse !important; }\n")


STEAM_ROW = ".title-bar-actions.window-controls"
# the main window keeps its buttons in a slot after the title bar's tool buttons
STEAM_SLOT = f":has(> .tool-tip-source) ~ :has(> .title-area > {STEAM_ROW})"
STEAM_TITLE_BAR = 32
STEAM_BUTTONS = {"close": (["closeButton"], 1), "minimize": (["minimizeButton"], 2),
                 "maximize": (["maximizeButton", "restoreButton"], 3)}


def file_as_data(path):
    kind = "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def steam_picture(theme_directory, file_name):
    picture = theme_directory / file_name
    return f'image-set(url("{file_as_data(picture)}") 1x, url("{file_as_data(double_density(picture))}") 2x)'


def steam_titlebar_css(theme, theme_directory):
    """Steam draws its window buttons in web pages that cannot read the theme's files."""
    buttons = theme["window"]["buttons"]
    width, height = buttons["size"]
    spacing, inset = buttons["spacing"], buttons["edge_inset"]
    edge = inset - spacing / 2
    row_width = 3 * (width + spacing) + 2 * edge

    def rule(selectors, *declarations):
        # a data url holds a semicolon of its own
        strong = [re.sub(r";(?=\s|$)", " !important;", declaration) for declaration in declarations]
        return [", ".join(selectors) + " {", *(f"  {declaration}" for declaration in strong), "}", ""]

    lines = ["/* Written by make_app_theme.py from the desktop theme. Do not edit. */", ""]
    lines += rule([f".title-area > {STEAM_ROW}"], "order: -1;")
    lines += rule([STEAM_SLOT], "order: -1;", f"flex: 0 0 {row_width:g}px;")
    lines += rule([f"{STEAM_SLOT} > .title-area"], "left: 0;", "right: auto;")
    lines += rule([STEAM_ROW], "position: relative;", "z-index: 10;", "flex-direction: row;",
                  "justify-content: flex-start;", "align-items: stretch;", "margin: 0;", "gap: 0;",
                  f"padding: 0 {edge:g}px;")
    lines += rule([f"{STEAM_ROW} .windowControlButton"], "display: flex;", "align-items: center;",
                  "justify-content: center;", f"width: {width + spacing}px;", "min-width: 0;", "height: auto;",
                  "padding: 0;", "margin: 0;", "border-radius: 0;", "background: transparent;")
    lines += rule([f"{STEAM_ROW} .windowControlButton > *"], "display: none;")
    lines += rule([f"{STEAM_ROW} .windowControlButton::before"], 'content: "";', "flex: none;",
                  f"width: {width}px;", f"height: {height}px;")
    inactive_row = f".title-area:not(.WindowFocus) > {STEAM_ROW}"
    hover = "{row}:hover .{button}::before" if buttons.get("hover_together") else "{row} .{button}:hover::before"
    for name, (classes, place) in STEAM_BUTTONS.items():
        looks = buttons[name]
        lines += rule([f"{STEAM_ROW} .{button}" for button in classes], f"order: {place};")
        # hover and pressed also outrank the inactive look, as on a window in the background
        for state, selector, rows in (("normal", "{row} .{button}::before", [STEAM_ROW]),
                                      ("inactive", "{row} .{button}::before", [inactive_row]),
                                      ("hover", hover, [STEAM_ROW, inactive_row]),
                                      ("pressed", "{row} .{button}:active::before", [STEAM_ROW, inactive_row])):
            fill = looks.get(state, looks["normal"])
            picture = steam_picture(theme_directory, fill["image"]) if "image" in fill else None
            selectors = [selector.format(row=row, button=button) for row in rows for button in classes]
            lines += rule(selectors, *button_look(fill, picture, width, height))
    # the friends list and chat tabs make room for the buttons now at their left
    buttons_bottom = (STEAM_TITLE_BAR + height) // 2
    lines += rule([".friendListHeaderContainer .currentUserContainer"], f"padding-top: {buttons_bottom - 2}px;")
    # the status glow starts where the header's content does unless told otherwise
    lines += rule([".friendListHeaderContainer .statusHeaderGlow"], "top: 0;")
    lines += rule([".chatTabSetContainer.inclient"], f"padding-inline-start: {row_width + 2:g}px;")
    return "\n".join(lines)


def write_steam_style(theme, theme_directory, output_directory):
    if not theme.get("window", {}).get("buttons"):
        return
    folder = output_directory / "share" / "themes" / APP_THEME_NAME / "steam"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "window-buttons.css").write_text(steam_titlebar_css(theme, theme_directory))


def gimp_titlebar_css(theme):
    """GIMP's own stylesheet outranks the GTK theme and leaves its title bar buttons blank."""
    rules = "\n".join(gtk_window_buttons(theme, "gtk-3.0"))
    return rules.replace('url("assets/', 'url("../gtk-3.0/assets/') + "\n"


def write_gimp_style(theme, output_directory):
    if not theme.get("window", {}).get("buttons"):
        return
    folder = output_directory / "share" / "themes" / APP_THEME_NAME / "gimp"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "titlebar.css").write_text(gimp_titlebar_css(theme))


def write_craft_style(theme, output_directory):
    style = craft_theme(theme)
    if not style:
        return
    folder = output_directory / "share" / "themes" / APP_THEME_NAME / "craft"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "theme.json").write_text(json.dumps(style, indent=2) + "\n")


def kde_color(text):
    """ "#rrggbb" as KDE's settings write a colour: "red,green,blue"."""
    red, green, blue, alpha = color_tuple(text)
    return f"{red},{green},{blue}"


def mixed(first, second):
    """The colour halfway between two, as "#rrggbb"."""
    one, two = color_tuple(first), color_tuple(second)
    return "#" + "".join(f"{(one[part] + two[part]) // 2:02x}" for part in range(3))


def qt_font(font):
    points = round(font["size"] * POINTS_PER_PIXEL, 2)
    return f'"{font["family"]},{points:g},-1,5,400,0,0,0,0,0,0,0,0,0,0,1"'


def write_qt6ct_settings(theme, output_directory):
    """Writes the theme's font for Qt, which reads none of its own without a platform theme.

    qt6ct is that platform theme. The kde one would also bring its own colour
    scheme, dialogs and icon lookup into every program.
    """
    font = theme.get("fonts", {}).get("interface", {})
    if not font.get("family") or not font.get("size"):
        return
    lines = ["[Appearance]", "custom_palette=false", "standard_dialogs=xdgdesktopportal"]
    icon_theme = theme.get("icons", {}).get("theme")
    if icon_theme is not None:
        lines.append(f"icon_theme={icon_theme}")
    lines += ["", "[Fonts]", f"general={qt_font(font)}"]
    fixed = theme["fonts"].get("monospace", {})
    if fixed.get("family") and fixed.get("size"):
        lines.append(f"fixed={qt_font(fixed)}")
    lines.append("")
    settings_directory = output_directory / "xdg" / "qt6ct"
    settings_directory.mkdir(parents=True, exist_ok=True)
    (settings_directory / "qt6ct.conf").write_text("\n".join(lines))


def write_kde_settings(theme, output_directory):
    """Writes kdeglobals with the icon theme and colours.

    KDE programs read these from kdeglobals, not from the Qt style; without
    them they draw text and symbolic icons for a light desktop.
    """
    controls = theme["controls"]
    lines = []
    icon_theme = theme.get("icons", {}).get("theme")
    if icon_theme is not None:
        # the lock beats a theme chosen under plasma, a group's lock would spread to the user's file
        lines += ["[Icons]", f"Theme[$i]={icon_theme}", ""]
    sound_pack = theme.get("sounds", {}).get("pack")
    if sound_pack is not None:
        lines += ["[Sounds]", "Enable[$i]=true", f"Theme[$i]={sound_pack}", ""]

    text = controls.get("text_color")
    tool_bar = controls.get("tool_bar")
    header_bg = tool_bar["fill"][0] if tool_bar and tool_bar.get("fill") else controls.get("window_color")
    header_inactive_bg = (
        tool_bar["fill_inactive"][0] if tool_bar and tool_bar.get("fill_inactive") else header_bg
    )
    # KDE colour set, background, foreground.
    sets = [
        ("Window", controls.get("window_color"), text),
        ("View", controls.get("base_color"), text),
        ("Button", controls.get("window_color"), text),
        ("Header", header_bg, text),
        ("Tooltip", controls.get("tooltip", {}).get("color", controls.get("window_color")),
         controls.get("tooltip", {}).get("text_color", text)),
        ("Selection", controls.get("highlight_color"), controls.get("highlight_text_color")),
    ]
    for name, background, foreground in sets:
        if background is None or foreground is None:
            continue
        lines += [
            f"[Colors:{name}]",
            f"BackgroundNormal={kde_color(background)}",
            f"BackgroundAlternate={kde_color(background)}",
            f"ForegroundNormal={kde_color(foreground)}",
            # Secondary text: halfway between text and background.
            f"ForegroundInactive={kde_color(mixed(foreground, background))}",
            "",
        ]
    if header_bg is not None and text is not None:
        lines += [
            "[Colors:Header][Inactive]",
            f"BackgroundNormal={kde_color(header_inactive_bg)}",
            f"BackgroundAlternate={kde_color(header_inactive_bg)}",
            f"ForegroundNormal={kde_color(mixed(text, header_inactive_bg))}",
            f"ForegroundInactive={kde_color(mixed(text, header_inactive_bg))}",
            "",
            "[WM]",
            f"activeBackground={kde_color(header_bg)}",
            f"activeForeground={kde_color(text)}",
            f"inactiveBackground={kde_color(header_inactive_bg)}",
            f"inactiveForeground={kde_color(mixed(text, header_inactive_bg))}",
            "",
        ]
    if not lines:
        return

    # KDE programs also build their palette from a named colour scheme,
    # light without Plasma, so write the colours as a scheme too.
    color_lines = [line for line in lines if not line.startswith(("[Icons]", "Theme["))]
    if any(line.startswith("[Colors:") for line in color_lines):
        schemes_directory = output_directory / "share" / "color-schemes"
        schemes_directory.mkdir(parents=True, exist_ok=True)
        (schemes_directory / f"{APP_THEME_NAME}.colors").write_text(
            "\n".join(["[General]", f"ColorScheme={APP_THEME_NAME}", f"Name={APP_THEME_NAME}", ""] + color_lines))
        lines += ["[UiSettings]", f"ColorScheme={APP_THEME_NAME}", ""]
        # A program whose own settings say "Default" (Konsole writes it)
        # skips the line above for Breeze's scheme: one of the same file
        # name earlier in XDG_DATA_DIRS, as this folder is, takes its place.
        for scheme, breeze_name in KDE_DEFAULT_SCHEMES.items():
            name = f"{APP_THEME_NAME} (in place of {breeze_name})"
            (schemes_directory / f"{scheme}.colors").write_text(
                "\n".join(["[General]", f"ColorScheme={scheme}", f"Name={name}", ""] + color_lines))

    # KDE programs drawn by another style read this, their push buttons then carry words alone
    lines += ["[KDE]", "ShowIconsOnPushButtons=false", ""]

    settings_directory = output_directory / "xdg"
    settings_directory.mkdir(parents=True, exist_ok=True)
    (settings_directory / "kdeglobals").write_text("\n".join(lines))


def write_gtk_settings(theme, output_directory):
    """Writes GTK's settings.ini (read from every XDG config dir).

    GTK on Wayland reads font and pointer from dconf
    (write_interface_settings.py); on X11, with no XSETTINGS service, only
    from here, so they are written here too, the same."""
    lines = ["[Settings]"]
    icon_theme = theme.get("icons", {}).get("theme")
    if icon_theme is not None:
        lines.append(f"gtk-icon-theme-name={icon_theme}")
    sound_pack = theme.get("sounds", {}).get("pack")
    if sound_pack is not None:
        lines.append(f"gtk-sound-theme-name={sound_pack}")
        lines.append("gtk-enable-event-sounds=true")
    interface = wanted_interface_values(theme, {})
    for key, setting in (("font-name", "gtk-font-name"), ("cursor-theme", "gtk-cursor-theme-name"),
                         ("cursor-size", "gtk-cursor-theme-size"), ("overlay-scrolling", "gtk-overlay-scrolling")):
        if key in interface:
            lines.append(f"{setting}={interface[key]}")
    if theme["controls"].get("dark", False):
        # Editors and terminals pick their own colours from this.
        lines.append("gtk-application-prefer-dark-theme=true")
    if len(lines) == 1:
        return
    for version in GTK_BASE_IMPORT:
        settings_directory = output_directory / "xdg" / version
        settings_directory.mkdir(parents=True, exist_ok=True)
        (settings_directory / "settings.ini").write_text("\n".join(lines) + "\n")


def write_gtk_themes(theme, theme_directory, output_directory):
    for version in GTK_BASE_IMPORT:
        gtk_directory = output_directory / "share" / "themes" / APP_THEME_NAME / version
        assets_directory = gtk_directory / "assets"
        assets_directory.mkdir(parents=True, exist_ok=True)

        controls_pictures = theme_directory / "images" / "controls"
        if controls_pictures.is_dir():
            for picture in controls_pictures.glob("*.png"):
                shutil.copyfile(picture, assets_directory / picture.name)

        copy_gtk_window_buttons(theme, theme_directory, assets_directory)
        write_made_pictures(theme, theme_directory, assets_directory)
        text, middles = gtk_css(theme, theme_directory, version)
        (gtk_directory / "gtk.css").write_text(text)
        if version == "gtk-4.0":
            adw_text, adw_middles = gtk_css(theme, theme_directory, version, libadwaita=True)
            (gtk_directory / "libadwaita.css").write_text(adw_text)
            middles = middles + adw_middles
        cut_middles(assets_directory, middles)


# what each control needs before it is drawn at all
NEEDED_PICTURES = {"search_field": ["normal"], "scroll_bar": ["track", "thumb", "track_horizontal", "thumb_horizontal"],
                   "list_header": ["normal", "separator"], "disclosure": ["closed", "open"], "stepper": ["normal"],
                   "segments": ["normal", "separator"], "combo_box": ["button"], "group_box": ["picture"]}


def without_missing_pictures(value, theme_directory, where):
    """The value with every picture the theme names but lacks left out, each said once."""
    if isinstance(value, dict):
        kept = {key: without_missing_pictures(item, theme_directory, f"{where}.{key}") for key, item in value.items()}
        return {key: item for key, item in kept.items() if item is not None}
    if isinstance(value, str) and value.endswith(".png") and not (theme_directory / value).is_file():
        print(f"[app-theme] missing_picture key={where} path={value}", file=sys.stderr)
        return None
    return value


def usable_controls(controls, theme_directory):
    """The controls table with missing pictures left out, and controls that lost one they need."""
    controls = without_missing_pictures(controls, theme_directory, "controls")
    for name, keys in NEEDED_PICTURES.items():
        if name in controls and not all(key in controls[name] for key in keys):
            print(f"[app-theme] control_left_stock control={name} needs={','.join(keys)}", file=sys.stderr)
            del controls[name]
    return controls


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("theme", type=Path, help="desktop theme directory, holding theme.toml")
    parser.add_argument("output", type=Path, help="directory to write the toolkit themes into")
    parser.add_argument("--icon-theme", default="", help="the icon theme the user picked, if any")
    parser.add_argument("--cursor-size", default="", help="the pointer size the user picked, if any")
    arguments = parser.parse_args()

    theme_file = arguments.theme / "theme.toml"
    if not theme_file.is_file():
        fail(f"{theme_file} does not exist")
    with open(theme_file, "rb") as file:
        theme = usable_icon_theme(tomllib.load(file), arguments.theme, arguments.icon_theme)
    theme = with_pointer_size(theme, arguments.cursor_size)

    if "controls" not in theme:
        print(f"{theme_file} has no [controls] table; applications keep their own look")
        return
    theme["controls"] = usable_controls(theme["controls"], arguments.theme)

    # Start clean, so nothing from an earlier theme lingers.
    if arguments.output.exists():
        shutil.rmtree(arguments.output)

    wrote_qt = write_kvantum_theme(theme, arguments.theme, arguments.output)
    write_gtk_themes(theme, arguments.theme, arguments.output)
    write_gtk_settings(theme, arguments.output)
    write_mozilla_style(theme, arguments.output)
    write_gimp_style(theme, arguments.output)
    write_steam_style(theme, arguments.theme, arguments.output)
    write_craft_style(theme, arguments.output)
    write_kde_settings(theme, arguments.output)
    write_qt6ct_settings(theme, arguments.output)
    toolkits = "Qt and GTK" if wrote_qt else "GTK only"
    print(f"wrote toolkit themes named {APP_THEME_NAME} into {arguments.output} ({toolkits})")


if __name__ == "__main__":
    main()
