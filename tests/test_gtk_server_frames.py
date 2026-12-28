# a gtk3 header bar under the desktop's title bar still works and empty ones collapse
# usage: test_gtk_server_frames.py GTK_MODULE DECORATION_PLUGIN_DIR
import os
import sys
import time
from pathlib import Path

from test_decorations import Fixture, framed
from wayfire_session import JOINED, NORMAL, joined_theme, pixel, region, rerun_private, wayfire

here = Path(__file__).resolve().parent
failures = []


def check(case, name, ok, detail=""):
    print(f"[ssd] case={case} {name}={'pass' if ok else 'FAIL'} {detail}", flush=True)
    if not ok:
        failures.append(f"case={case} {name} {detail}")


def collapsed(st):
    return (st["bar"] is None or st["bar"][3] == 0) and st["surface"] == st["size"] and st["content"][1] == 0


def shape(st):
    return f"bar={st['bar']} content={st['content']} surface={st['surface']} size={st['size']}"


class Window:
    def __init__(self, compositor, case):
        self.compositor, self.case = compositor, case
        self.fixture = Fixture("gtk3", case, os.environ["XDG_RUNTIME_DIR"])

    def view(self, title=None):
        found = self.compositor.wait_views([title or self.case])
        if not found:
            raise AssertionError(f"case={self.case} no mapped window")
        return found[title or self.case]

    def state(self, command="state"):
        return self.fixture.ask(command)["windows"][0]

    def press(self, x, y, count=1):
        self.compositor.call("stipc/move_cursor", x=x, y=y)
        time.sleep(.15)
        for _ in range(count):
            self.compositor.call("stipc/feed_button", mode="press", combo="BTN_LEFT")
            time.sleep(.04)
            self.compositor.call("stipc/feed_button", mode="release", combo="BTN_LEFT")
            time.sleep(.06)
        time.sleep(.3)

    def click(self, box):
        base = self.view()["base-geometry"]
        x, y, w, h = box
        self.press(base["x"] + x + w / 2, base["y"] + y + h / 2)

    def drag(self, x, y):
        before = self.view()["geometry"]
        self.compositor.call("stipc/move_cursor", x=x, y=y)
        time.sleep(.15)
        self.compositor.call("stipc/feed_button", mode="press", combo="BTN_LEFT")
        time.sleep(.1)
        for step in range(1, 11):
            self.compositor.call("stipc/move_cursor", x=x + 6 * step, y=y + 4 * step)
            time.sleep(.03)
        self.compositor.call("stipc/feed_button", mode="release", combo="BTN_LEFT")
        time.sleep(.4)
        after = self.view()["geometry"]
        return tuple(round(after[k] - before[k]) for k in ("x", "y", "width", "height"))

    def bar_colour(self):
        g = self.view()["geometry"]
        return pixel(g["x"] + g["width"] * .8, g["y"] + 12)

    def close(self):
        self.fixture.close()
        if self.fixture.process.returncode != 0:
            failures.append(f"case={self.case} fixture exit={self.fixture.process.returncode}")
        time.sleep(.3)


def header_bar(compositor):
    w = Window(compositor, "bar")
    try:
        st, view = w.state(), w.view()
        check("bar", "framed", framed(view), f"geometry={view['geometry']} base={view['base-geometry']}")
        check("bar", "classes", st["ssd"] and not st["csd"], f"ssd={st['ssd']} csd={st['csd']}")
        check("bar", "no_window_buttons", st["layout"] == "", f"layout={st['layout']!r}")
        check("bar", "no_shadow_margin", st["surface"][0] == 480, f"surface={st['surface']}")
        check("bar", "bar_at_top", st["bar"][:2] == [0, 0], f"bar={st['bar']}")
        check("bar", "frame_joined", w.bar_colour() == JOINED, f"colour={w.bar_colour()}")
        w.click(st["act"])
        check("bar", "button_clicks", "bar:act" in w.state()["events"], f"events={w.state()['events']}")
        w.click(st["menu"])
        opened = w.state()
        check("bar", "popover_opens", opened["popover_mapped"], f"item={opened['item']}")
        if opened["item"]:
            w.click(opened["item"])
            check("bar", "popover_item_clicks", "bar:item" in w.state()["events"], f"events={w.state()['events']}")
        # an empty stretch of the bar between the search field and the menu button
        gap = ((st["search"][0] + st["search"][2] + st["menu"][0]) / 2, st["bar"][1] + st["bar"][3] / 2)
        base = w.view()["base-geometry"]
        corner, middle = pixel(base["x"] + 1, base["y"] + 1), pixel(base["x"] + gap[0], base["y"] + 1)
        check("bar", "square_bar_corner", corner == middle, f"corner={corner} middle={middle}")
        moved = w.drag(base["x"] + gap[0], base["y"] + gap[1])
        check("bar", "bar_drags_window", moved == (60, 40, 0, 0), f"changed={moved}")
        w.fixture.ask("title renamed")
        time.sleep(.3)
        check("bar", "title_reaches_frame", w.view("renamed")["title"] == "renamed")
        base = w.view("renamed")["base-geometry"]
        w.press(base["x"] + gap[0], base["y"] + gap[1], count=2)
        time.sleep(.4)
        check("bar", "bar_double_press_maximizes", w.state()["maximized"], f"size={w.state()['size']}")
    finally:
        w.close()


def dialog(compositor):
    w = Window(compositor, "dialog")
    try:
        st = w.state()
        check("dialog", "framed", framed(w.view()))
        check("dialog", "no_shadow_margin", st["surface"][0] == 400, f"surface={st['surface']}")
        # the bar's centred title would repeat the frame's
        base = w.view()["base-geometry"]
        title = region(base["x"] + 150, base["y"] + 10, 100, 26)
        dark = sum(count for count, p in title.getcolors(title.width * title.height) if sum(p) < 300)
        check("dialog", "bar_title_hidden", dark == 0, f"dark_pixels={dark}")
        w.click(st["save"])
        check("dialog", "action_button_answers", "response:-5" in w.state()["events"], f"events={w.state()['events']}")
    finally:
        w.close()


def hide_and_show(compositor):
    w = Window(compositor, "hideshow")
    try:
        w.state("hide")
        time.sleep(.6)
        w.state("show")
        time.sleep(.6)
        st = w.state()
        check("hideshow", "framed_after_show", framed(w.view()), f"geometry={w.view()['geometry']}")
        check("hideshow", "joined_after_show", w.bar_colour() == JOINED, f"colour={w.bar_colour()}")
        w.click(st["act"])
        check("hideshow", "button_clicks_after_show", "hideshow:act" in w.state()["events"])
    finally:
        w.close()


def empty_bar(compositor):
    w = Window(compositor, "empty")
    try:
        st = w.state()
        check("empty", "framed", framed(w.view()))
        check("empty", "bar_collapsed", collapsed(st), shape(st))
        base = w.view()["base-geometry"]
        moved = w.drag(base["x"] + 200, base["y"] + .5)
        check("empty", "top_row_does_not_drag", moved == (0, 0, 0, 0), f"changed={moved}")
        # gtk shows its title box again on every window state change, focus included
        w.state("focus-away")
        time.sleep(.6)
        w.state("focus-back")
        time.sleep(.6)
        st = w.state()
        check("empty", "collapsed_after_focus_change", collapsed(st), shape(st))
        check("empty", "frame_apart_after_focus_change", w.bar_colour() == NORMAL, f"colour={w.bar_colour()}")
        # gtk shows its title box again whenever it updates the window buttons, as on a modal change
        w.state("modal")
        time.sleep(.6)
        st = w.state()
        check("empty", "collapsed_after_modal_change", collapsed(st), shape(st))
        check("empty", "frame_apart_after_modal_change", w.bar_colour() == NORMAL, f"colour={w.bar_colour()}")
        w.state("modal")
        check("empty", "frame_not_joined", w.bar_colour() == NORMAL, f"colour={w.bar_colour()}")
        st = w.state("fill")
        time.sleep(.4)
        st = w.state()
        check("empty", "bar_back_with_content", st["bar"] is not None and st["bar"][3] > 20, f"bar={st['bar']}")
        check("empty", "frame_joined_with_content", w.bar_colour() == JOINED, f"colour={w.bar_colour()}")
        if st.get("act"):
            w.click(st["act"])
            check("empty", "added_button_clicks", "filled:act" in w.state()["events"])
        w.state("unfill")
        time.sleep(.4)
        st = w.state()
        check("empty", "bar_collapsed_again", collapsed(st), shape(st))
        check("empty", "frame_apart_again", w.bar_colour() == NORMAL, f"colour={w.bar_colour()}")
        # taking a child out only tells its old parent
        w.state("fill")
        w.state("remove")
        time.sleep(.4)
        st = w.state()
        check("empty", "collapsed_after_remove", collapsed(st), shape(st))
        w.state("fill-title")
        time.sleep(.4)
        st = w.state()
        check("empty", "bar_back_with_custom_title", st["bar"] is not None and st["bar"][3] > 20, f"bar={st['bar']}")
        w.state("unfill-title")
        time.sleep(.4)
        st = w.state()
        check("empty", "collapsed_without_custom_title", collapsed(st), shape(st))
        check("empty", "frame_apart_without_custom_title", w.bar_colour() == NORMAL, f"colour={w.bar_colour()}")
    finally:
        w.close()


def layout_lock(compositor):
    w = Window(compositor, "layout")
    try:
        st = w.state("layout")
        time.sleep(.3)
        st = w.state()
        check("layout", "buttons_stay_off", st["layout"] == "", f"layout={st['layout']!r}")
    finally:
        w.close()


def replaced_bar(compositor):
    # gtk does not realize the window again for a new bar, so only the bar's arrival can prepare it
    w = Window(compositor, "replace")
    try:
        w.state("replace")
        time.sleep(.6)
        st = w.state()
        check("replace", "new_bar_without_window_buttons", st["layout"] == "", f"layout={st['layout']!r}")
        check("replace", "new_bar_joined", w.bar_colour() == JOINED, f"colour={w.bar_colour()}")
        w.click(st["act"])
        check("replace", "new_bar_clicks", "act2" in w.state()["events"], f"events={w.state()['events']}")
    finally:
        w.close()


def late_refusal(compositor):
    # the hint arrives after the bar, so the window was prepared and has to be put back at realize
    w = Window(compositor, "utility")
    try:
        st = w.state()
        check("utility", "own_frame_back", st["csd"] and not st["ssd"], f"csd={st['csd']} ssd={st['ssd']}")
        check("utility", "own_layout_back", st["layout"] is None, f"layout={st['layout']!r}")
        check("utility", "bar_kept", st["bar"] is not None and st["bar"][3] > 20, f"bar={st['bar']}")
    finally:
        w.close()


def popup(compositor):
    w = Window(compositor, "popup")
    try:
        st = w.state()
        check("popup", "left_alone", not st["ssd"], f"csd={st['csd']} ssd={st['ssd']}")
        lines = [l for l in w.fixture.log.read_text().splitlines() if "[mavernix-ssd]" in l]
        check("popup", "not_logged", not lines, f"lines={lines}")
    finally:
        w.close()


def inner_bar(compositor):
    w = Window(compositor, "inner")
    try:
        check("inner", "framed", framed(w.view()))
        w.state("empty-inner")
        time.sleep(.4)
        st = w.state()
        check("inner", "content_bar_kept", st["inner"] is not None and st["inner"][3] > 20, f"inner={st['inner']}")
        check("inner", "content_bar_layout_kept", st["inner_layout"] is None, f"layout={st['inner_layout']!r}")
    finally:
        w.close()


def client_mode(compositor):
    w = Window(compositor, "bar")
    try:
        st = w.state()
        check("client", "own_frame", st["csd"] and not st["ssd"], f"csd={st['csd']} ssd={st['ssd']}")
        decided = w.fixture.decisions("bar")
        check("client", "reason", decided == [("kept", "compositor-wants-csd")], f"decisions={decided}")
    finally:
        w.close()


def session():
    theme = joined_theme(os.environ["XDG_RUNTIME_DIR"])
    ini = ("[core]\nplugins = ipc ipc-rules stipc move themed-decoration\nxwayland = false\n"
           f"preferred_decoration_mode = server\n[themed-decoration]\ntheme = {theme}\n")
    only = os.environ.get("SSD_CASES", "").split()
    # every parts-th scenario, so the parts together are all of them
    part, parts = map(int, os.environ.get("SSD_PART", "1/1").split("/"))
    client_ini = ini.replace("preferred_decoration_mode = server", "preferred_decoration_mode = client")
    every = [empty_bar, header_bar, dialog, hide_and_show, layout_lock, replaced_bar, late_refusal, popup, inner_bar,
             client_mode]
    chosen = [s for s in every[part - 1::parts] if not only or s.__name__ in only]
    print(f"[ssd] part={part}/{parts} scenarios={','.join(s.__name__ for s in chosen)}", flush=True)
    for config, scenarios in ((ini, [s for s in chosen if s is not client_mode]),
                              (client_ini, [s for s in chosen if s is client_mode])):
        if not scenarios:
            continue
        try:
            with wayfire(config, failures) as compositor:
                for scenario in scenarios:
                    if compositor.process.poll() is not None:
                        raise AssertionError(f"compositor died before {scenario.__name__}")
                    try:
                        scenario(compositor)
                    except AssertionError as error:
                        failures.append(f"{scenario.__name__}: {error}")
        except (AssertionError, OSError, RuntimeError) as error:
            failures.append(f"{type(error).__name__}: {error}")
    print(f"[ssd] result failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[ssd] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    module, plugin_dir = str(Path(sys.argv[1]).resolve()), str(Path(sys.argv[2]).resolve())
    rerun_private(__file__, sys.argv[1:3], 100,
                  dict(GTK3_MODULES=module, WAYFIRE_PLUGIN_PATH=plugin_dir,
                       WAYFIRE_PLUGIN_XML_PATH=str(here.parent / "src/compositor/decoration/metadata")))
