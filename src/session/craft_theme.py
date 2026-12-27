"""The desktop theme as a theme file for the Craft apps.

Colours come from [controls]. A theme can set or replace any of PARTS in
[creative_apps], and for one app in [creative_apps.apps.<app id>].

An app refuses the whole file for one colour name it does not know, and the
names differ between the apps' versions: palette() keeps to those all accept.
"""

THEME_ID = "mavernix"
MAX_ALPHA = 255
MARK_CONTRAST = 3
TEXT_CONTRAST = 4.5

# the colours a palette is built from, by their name in [creative_apps]
PARTS = (
    "window_color", "text_color", "base_color", "disabled_text_color",
    "bar_color", "bar_line_color", "canvas_color", "line_color", "control_color", "stripe_color",
    "selected_color", "selected_text_color", "accent_color", "text_selection_color", "focus_color",
    "object_color", "guide_color", "match_color", "tooltip_color", "tooltip_text_color",
)
# parts with no colour of the desktop theme to stand in: without one the app keeps its own
CHANNELS = ("red", "green", "blue")
STATUS = {"good": "#66c547", "warn": "#ffc11f", "bad": "#f34648", "info": "#3875d7"}
# how much darker the strip behind a panel's tabs is than the panel, whose colour an open tab has
TAB_BAR, TAB_BAR_SHADE = "tab_bar_color", {"light": 0.07, "dark": 0.2}
# this app lays so much of the accent under a selected row, whatever colour a theme names
TINTED_ROWS, ROW_TINT = "designcraft", {"light": 0.28, "dark": 0.35}


def channels(color):
    return [int(color[start:start + 2], 16) for start in (1, 3, 5)]


def solid(color):
    return color[:7]


def mix(first, second, amount):
    """`first` with `amount` (0 to 1) of `second` in it."""
    pairs = zip(channels(first), channels(second), strict=True)
    return "#" + "".join(f"{round(one + (two - one) * amount):02x}" for one, two in pairs)


def faded(color, amount):
    return f"{solid(color)}{round(MAX_ALPHA * amount):02x}"


def is_dark(color):
    red, green, blue = channels(color)
    return red * 299 + green * 587 + blue * 114 < 128_000


def luminance(color):
    steps = [part / 255 for part in channels(color)]
    red, green, blue = (step / 12.92 if step <= 0.04045 else ((step + 0.055) / 1.055) ** 2.4 for step in steps)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    dim, bright = sorted((luminance(first), luminance(second)))
    return (bright + 0.05) / (dim + 0.05)


def legible(color, background, ratio):
    """The colour, moved towards white or black until it stands out this much."""
    end = "#ffffff" if is_dark(background) else "#000000"
    steps = (mix(color, end, step / 20) for step in range(21))
    return next((step for step in steps if contrast(step, background) >= ratio), end)


def middle(fill):
    return mix(solid(fill[0]), solid(fill[-1]), 0.5)


def theme_parts(controls):
    """PARTS as the desktop theme's own controls give them."""
    window, text, base = controls["window_color"], controls["text_color"], controls["base_color"]
    highlight = controls.get("highlight_color", STATUS["info"])
    tool_bar = controls.get("tool_bar", {})
    tooltip = controls.get("tooltip", {})
    bar = middle(tool_bar["fill"]) if tool_bar.get("fill") else window
    return {
        "window_color": window,
        "text_color": text,
        "base_color": base,
        "disabled_text_color": controls.get("disabled_text_color", mix(text, window, 0.5)),
        "bar_color": bar,
        "bar_line_color": tool_bar.get("bottom_line", mix(bar, "#000000", 0.4)),
        "canvas_color": mix(window, "#000000", 0.3),
        "line_color": mix(window, text, 0.2),
        "control_color": mix(window, "#ffffff", 0.07 if is_dark(window) else 0.5),
        "stripe_color": mix(base, highlight, 0.06),
        "selected_color": highlight,
        "selected_text_color": controls.get("highlight_text_color", "#ffffff"),
        "accent_color": highlight,
        "text_selection_color": controls.get("text_selection", {}).get("color", highlight),
        "focus_color": controls.get("focus_ring", [highlight])[0],
        "object_color": highlight,
        "guide_color": highlight,
        "match_color": STATUS["warn"],
        "tooltip_color": tooltip.get("color", window),
        "tooltip_text_color": tooltip.get("text_color", text),
    }


def own_parts(table):
    """The parts a [creative_apps] table names."""
    names = (*PARTS, TAB_BAR, *(f"{name}_color" for name in CHANNELS))
    return {name: table[name] for name in names if name in table}


def palette(parts):
    """The Craft theme's colour names, from PARTS."""
    part = {name: solid(color) for name, color in parts.items()}
    window, text, base = part["window_color"], part["text_color"], part["base_color"]
    control, accent, line = part["control_color"], part["accent_color"], part["line_color"]
    dark = is_dark(window)
    tab_bar = part.get(TAB_BAR, mix(window, "#000000", TAB_BAR_SHADE["dark" if dark else "light"]))
    # the ground that leaves a mark the least room
    ground = min(window, tab_bar, key=lambda color: contrast(color, "#ffffff" if dark else "#000000"))
    channel_colors = {f"data.{name}": part[f"{name}_color"] for name in CHANNELS if f"{name}_color" in part}
    return channel_colors | {
        "surface.background": tab_bar,
        "surface.panel": window,
        "surface.page": window,
        "surface.chrome": part["bar_color"],
        "surface.canvas": part["canvas_color"],
        "surface.canvas_pattern": part["canvas_color"],
        "surface.raised": mix(window, base, 0.5),
        "surface.sunken": base,
        "surface.control": control,
        "surface.knob": control,
        "surface.inverse": part["tooltip_color"],
        "surface.shadow": faded("#000000", 0.3),
        "text.normal": text,
        "text.muted": mix(text, window, 0.08 if dark else 0.2),
        "text.faint": mix(text, window, 0.12 if dark else 0.3),
        "text.disabled": part["disabled_text_color"],
        "text.on_selected": part["selected_text_color"],
        "text.on_inverse": part["tooltip_text_color"],
        "line.divider": line,
        "line.border": mix(line, text, 0.15),
        "line.control_edge": mix(line, text, 0.25),
        "line.knob_edge": mix(line, text, 0.25),
        "line.frame": part["bar_line_color"],
        "line.mark": mix(text, window, 0.3),
        "line.grip": mix(line, text, 0.25),
        "line.focus": legible(part["focus_color"], ground, MARK_CONTRAST),
        "accent.border": legible(accent, ground, MARK_CONTRAST),
        "accent.text": legible(accent, ground, TEXT_CONTRAST),
        "accent.soft": mix(window, accent, 0.3),
        "accent.on_soft": text,
        "state.hover": mix(window, text, 0.08),
        "state.pressed": mix(window, text, 0.13 if dark else 0.2),
        "state.disabled_fill": mix(control, window, 0.5),
        "state.selected": part["selected_color"],
        "state.selected_hover": part["selected_color"],
        "state.text_selection": part["text_selection_color"],
        "state.stripe": part["stripe_color"],
        "state.match": part["match_color"],
        "overlay.stroke": part["object_color"],
        "overlay.handle_stroke": part["object_color"],
        "overlay.handle_fill": "#ffffff",
        "overlay.guide": part["guide_color"],
    } | {f"status.{name}.border": legible(color, ground, MARK_CONTRAST) for name, color in STATUS.items()}


def tinted_rows(parts, accent, variant):
    """The hover and text colours that go with the app's own tint."""
    tint = mix(solid(parts["window_color"]), solid(accent), ROW_TINT[variant])
    chosen, text = solid(parts["selected_text_color"]), solid(parts["text_color"])
    readable = contrast(chosen, tint) >= TEXT_CONTRAST
    return {"state.selected_hover": tint, "text.on_selected": chosen if readable else text}


def craft_theme(theme):
    """The whole theme file, or None for a desktop theme without the colours it needs."""
    controls, own = theme.get("controls", {}), theme.get("creative_apps", {})
    if not {"window_color", "text_color", "base_color"} <= controls.keys():
        return None
    parts = theme_parts(controls) | own_parts(own)
    variant = "dark" if is_dark(parts["window_color"]) else "light"
    tables = {app: own_parts(table) for app, table in own.get("apps", {}).items()}
    apps = {app: {variant: palette(parts | table)} for app, table in tables.items()}
    rows = tinted_rows(parts | tables.get(TINTED_ROWS, {}), parts["accent_color"], variant)
    apps[TINTED_ROWS] = {variant: apps.get(TINTED_ROWS, {}).get(variant, {}) | rows}
    return {
        "schema": "craft-design-theme",
        "schema_version": 1,
        "id": THEME_ID,
        "name": theme.get("theme", {}).get("name", "Mavernix"),
        "version": 1,
        "variants": variant,
        "contrast_intent": "standard",
        "seeds": {
            "neutral": solid(parts["window_color"]),
            "accent": solid(parts["accent_color"]),
            "status": STATUS,
        },
        "shape": {
            "radius": {"control": 4.0, "button": 4.0, "surface": 4.0, "panel": 0.0, "window": 4.0, "pill": 4.0},
            "edge": "flat",
            "knob": "round",
        },
        variant: palette(parts),
        "apps": apps,
    }
