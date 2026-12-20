# gtk3 tool bar labels the theme marks are drawn with smoothed text, every other label by the toolkit
# usage: test_gtk_smooth_labels.py GTK_MODULE
import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

from wayfire_session import region, rerun_private, wayfire

here = Path(__file__).resolve().parent
failures = []
GROUND = (0xd0, 0xd0, 0xd0)


def check(case, name, ok, detail=""):
    print(f"[labels] case={case} {name}={'pass' if ok else 'FAIL'} {detail}", flush=True)
    if not ok:
        failures.append(f"case={case} {name} {detail}")


class Fixture:
    script = "label_fixture.py"

    def __init__(self, compositor, environment):
        self.log = Path(os.environ["XDG_RUNTIME_DIR"]) / "fixture.log"
        self.switch = environment.get("MAVERNIX_SMOOTH_LABELS", "")
        env = dict(os.environ, GDK_BACKEND="wayland", NO_AT_BRIDGE="1", **environment)
        self.process = subprocess.Popen([sys.executable, str(here / self.script)], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self.log.open("w"), text=True, start_new_session=True)
        self.answer(10)
        self.compositor = compositor
        self.find()

    def find(self):
        found = self.compositor.wait_views(["labels"])
        if not found:
            raise AssertionError("no mapped window")
        self.origin = found["labels"]["geometry"]
        self.state = self.ask("state")

    def rescale(self, scale):
        """the screen at another scale while the compositor runs, which may move the window: find it after"""
        (Path(os.environ["XDG_RUNTIME_DIR"]) / "wayfire.ini").write_text(settings(scale))
        time.sleep(1)

    def answer(self, seconds=5):
        if not select.select([self.process.stdout], [], [], seconds)[0]:
            raise AssertionError(f"fixture silent exit={self.process.poll()} log={self.log.read_text()[-600:]}")
        line = self.process.stdout.readline()
        if not line:
            raise AssertionError(f"fixture closed exit={self.process.poll()} log={self.log.read_text()[-600:]}")
        return json.loads(line)

    def ask(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        answer = self.answer()
        time.sleep(.4)
        return answer

    def shot(self, name):
        """the label's box with two pixels around it, in the screen's own pixels"""
        x, y, w, h = self.state["labels"][name]["box"]
        shot = region(self.origin["x"] + x - 2, self.origin["y"] + y - 2, w + 4, h + 4)
        if os.environ.get("LABEL_SHOTS"):
            shot.save(Path(os.environ["LABEL_SHOTS"]) / f"{name}-{self.state['scale']}{self.switch}.png")
        return shot

    def painted(self, name, how):
        """the label as the fixture drew it into a picture of its own, the label's corner at the picture's"""
        from PIL import Image
        return Image.open(self.ask(f"paint {name} {how}")["picture"]).convert("RGB")

    def close(self):
        self.process.stdin.write("close\n")
        self.process.stdin.flush()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
        if self.process.returncode != 0:
            failures.append(f"fixture exit={self.process.returncode} log={self.log.read_text()[-600:]}")
        time.sleep(.3)


def spread(pixel):
    return max(pixel) - min(pixel)


def tinted(image):
    return sum(spread(p) > 24 for p in image.getdata())


def ink(image):
    """how much of the ground is gone, in whole pixels"""
    return sum(sum(g - c for g, c in zip(GROUND, p)) for p in image.getdata()) / sum(GROUND)


def ink_box(image):
    marked = [(i % image.width, i // image.width) for i, p in enumerate(image.getdata())
              if sum(abs(g - c) for g, c in zip(GROUND, p)) > 60]
    if not marked:
        return None
    xs, ys = [x for x, _ in marked], [y for _, y in marked]
    return min(xs), min(ys), max(xs), max(ys)


def count(image, wanted):
    return sum(bool(wanted(*p)) for p in image.getdata())


def rows(image, wanted):
    return sorted({i // image.width for i, p in enumerate(image.getdata()) if wanted(*p)})


def red(r, g, b):
    return r > g + 60 and r > b + 60


def green(r, g, b):
    return g > r + 60 and g > b + 60


def blue(r, g, b):
    return b > r + 60 and b > g + 60


def under(fixture, rows_down):
    """the label with see-through letters shows only its shadow, the same letters that many rows lower"""
    letters, shadow = ink_box(fixture.shot("flat")), ink_box(fixture.shot("shade"))
    return shadow is not None and shadow == (letters[0], letters[1] + rows_down, letters[2], letters[3] + rows_down)


def own_picture(fixture):
    """a program may draw a label into a picture of its own, clipped, moved, scaled or recorded for later"""
    plain = fixture.painted("grad", "plain")
    check("picture", "smooth_there_too", count(plain, red) > 5 and count(plain, blue) > 5,
          f"red={count(plain, red)} blue={count(plain, blue)}")
    letters = ink_box(fixture.painted("flat", "plain"))
    clipped = fixture.painted("flat", "clipped")
    middle = fixture.state["labels"]["flat"]["box"][2] // 2
    left, right = clipped.crop((0, 0, middle, clipped.height)), clipped.crop((middle, 0, clipped.width, clipped.height))
    check("picture", "nothing_past_the_clip", ink(left) > 2 and ink(right) == 0,
          f"left={ink(left):.1f} right={ink(right):.1f}")
    moved = ink_box(fixture.painted("flat", "offset"))
    check("picture", "follows_the_pictures_own_origin", moved == (letters[0] + 5, letters[1] + 3, letters[2] + 5,
                                                                 letters[3] + 3), f"moved={moved} letters={letters}")
    empty = fixture.painted("empty", "plain")
    check("picture", "a_label_without_text_draws_nothing", fixture.state["labels"]["empty"]["smooth"] == 1
          and ink(empty) == 0, f"asks={fixture.state['labels']['empty']['smooth']} ink={ink(empty):.1f}")
    for how in ("scaled", "recorded"):
        picture = fixture.painted("grad", how)
        check("picture", f"{how}_left_to_toolkit", not count(picture, red) and not count(picture, blue)
              and ink(picture) > 5, f"red={count(picture, red)} blue={count(picture, blue)} ink={ink(picture):.1f}")


def smooth(fixture):
    asks = {name: label["smooth"] for name, label in fixture.state["labels"].items()}
    check("smooth", "theme_marks_tool_labels", all(asks[n] == 1 for n in ("flat", "shade", "grad", "off", "colour",
                                                                          "lines", "turned", "select")), f"asks={asks}")
    check("smooth", "thin_mark", asks["thin"] == 2, f"asks={asks['thin']}")
    check("smooth", "other_labels_unmarked", asks["outside"] == 0, f"asks={asks['outside']}")

    flat, outside = fixture.shot("flat"), fixture.shot("outside")
    check("smooth", "marked_label_has_fringes", tinted(flat) > 20, f"tinted={tinted(flat)}")
    check("smooth", "other_label_is_the_toolkits", tinted(outside) == 0 and ink(outside) > 10,
          f"tinted={tinted(outside)} ink={ink(outside):.1f}")
    thin = fixture.shot("thin")
    check("smooth", "thin_mark_keeps_stems", tinted(thin) > 20 and 10 < 1.1 * ink(thin) < ink(flat),
          f"flat={ink(flat):.2f} thin={ink(thin):.2f} tinted={tinted(thin)}")

    grad = fixture.shot("grad")
    reds, blues = rows(grad, red), rows(grad, blue)
    check("smooth", "letters_run_from_top_colour_to_bottom_colour", reds and blues and reds[0] < blues[0]
          and reds[-1] < blues[-1], f"red_rows={reds} blue_rows={blues}")
    check("smooth", "shadow_one_row_under", under(fixture, 1), f"shadow={ink_box(fixture.shot('shade'))} letters={ink_box(flat)}")

    off = fixture.shot("off")
    darkest = min(min(p) for p in off.getdata())
    check("smooth", "a_state_takes_its_own_colours", 0x70 <= darkest <= 0x90 and tinted(off) > 5,
          f"darkest={darkest:#x} tinted={tinted(off)}")

    for name in ("lines", "turned", "select", "accel"):
        shot = fixture.shot(name)
        check("smooth", f"{name}_left_to_toolkit", tinted(shot) == 0 and ink(shot) > 10,
              f"tinted={tinted(shot)} ink={ink(shot):.1f}")
    faded = fixture.shot("faded")
    check("smooth", "faded_left_to_toolkit", not count(faded, red) and not count(faded, blue) and ink(faded) > 5,
          f"red={count(faded, red)} blue={count(faded, blue)} ink={ink(faded):.1f}")
    colour = fixture.shot("colour")
    check("smooth", "colour_left_to_toolkit", count(colour, red) > 5 and not count(colour, blue)
          and not count(colour, green), f"red={count(colour, red)} blue={count(colour, blue)}")

    back = fixture.shot("back")
    check("smooth", "label_keeps_its_own_ground", back.getpixel((3, 3)) == (0xc0, 0xc0, 0xff)
          and count(back, lambda r, g, b: max(r, g, b) < 100) > 20, f"corner={back.getpixel((3, 3))}")

    # letters mixed twice into the same pixels would come out darker
    before = list(grad.getdata())
    for redraw in ("redraw", "half"):
        for _ in range(3):
            fixture.ask(f"{redraw} grad")
        check("smooth", f"{redraw}_keeps_pixels", list(fixture.shot("grad").getdata()) == before)

    fixture.ask("text flat LOHE")
    renamed = fixture.shot("flat")
    check("smooth", "new_text_is_drawn", list(renamed.getdata()) != list(flat.getdata()) and tinted(renamed) > 20,
          f"tinted={tinted(renamed)}")
    fixture.ask("text flat HOLE")

    own_picture(fixture)
    fixture.ask("backdrop on")
    behind = fixture.shot("flat")
    check("smooth", "window_behind_takes_its_colours", count(behind, blue) > 20, f"blue={count(behind, blue)}")
    fixture.ask("backdrop off")
    check("smooth", "window_in_front_again", list(fixture.shot("flat").getdata()) == list(flat.getdata()))
    return ink_box(flat), ink(flat)


def stock(fixture, smooth_box):
    asks = {name: label["smooth"] for name, label in fixture.state["labels"].items()}
    check("off", "switch_leaves_labels_unmarked", set(asks.values()) == {None}, f"asks={asks}")
    for name in ("flat", "grad", "shade"):
        shot = fixture.shot(name)
        check("off", f"{name}_is_the_toolkits", tinted(shot) == 0 and ink(shot) > 10,
              f"tinted={tinted(shot)} ink={ink(shot):.1f}")
    box = ink_box(fixture.shot("flat"))
    near = smooth_box and all(abs(a - b) <= 1 for a, b in zip(box, smooth_box)) and box[3] == smooth_box[3]
    check("off", "smooth_letters_stand_where_the_toolkits_do", near, f"toolkit={box} smooth={smooth_box}")


def doubled(fixture, single_ink):
    check("doubled", "scale", fixture.state["scale"] == 2, f"scale={fixture.state['scale']}")
    flat = fixture.shot("flat")
    x, y, w, h = fixture.state["labels"]["flat"]["box"]
    check("doubled", "device_pixels", flat.size == (2 * (w + 4), 2 * (h + 4)), f"size={flat.size}")
    check("doubled", "fringes", tinted(flat) > 40, f"tinted={tinted(flat)}")
    check("doubled", "four_times_the_ink", single_ink and 3.5 * single_ink < ink(flat) < 4.5 * single_ink,
          f"ink={ink(flat):.1f} single={single_ink}")
    check("doubled", "shadow_two_rows_under", under(fixture, 2), f"shadow={ink_box(fixture.shot('shade'))} letters={ink_box(flat)}")


def resampled(fixture):
    """the compositor shrinks the window's picture here, which would smear coloured fringes"""
    flat, grad = fixture.shot("flat"), fixture.shot("grad")
    check("resampled", "grey_letters", tinted(flat) == 0 and ink(flat) > 10, f"tinted={tinted(flat)} ink={ink(flat):.1f}")
    check("resampled", "still_the_themes_colours", count(grad, red) > 5 and count(grad, blue) > 5,
          f"red={count(grad, red)} blue={count(grad, blue)}")
    fixture.rescale(1)
    fixture.find()
    flat = fixture.shot("flat")
    check("resampled", "colour_once_shown_one_to_one", tinted(flat) > 20, f"tinted={tinted(flat)}")
    # a window shown again has a new surface, whose scale has to be asked for anew
    fixture.ask("hide")
    fixture.rescale(.75)
    fixture.ask("show")
    fixture.find()
    flat = fixture.shot("flat")
    check("resampled", "grey_again_after_being_hidden", tinted(flat) == 0 and ink(flat) > 10,
          f"tinted={tinted(flat)} ink={ink(flat):.1f}")


def settings(scale):
    return ("[core]\nplugins = ipc ipc-rules stipc\nxwayland = false\n"
            f"[output:HEADLESS-1]\nmode = 1280x720@60000\nscale = {scale}\n"
            "[workarounds]\nuse_native_buffer_size = true\n")


def run(scale, environment, scenario, made=Fixture):
    try:
        with wayfire(settings(scale), failures) as compositor:
            fixture = made(compositor, environment)
            try:
                return scenario(fixture)
            finally:
                fixture.close()
    except (AssertionError, OSError, RuntimeError) as error:
        failures.append(f"{scenario.__name__}: {type(error).__name__}: {error}")
    return None


def session():
    smooth_box, smooth_ink = run(1, {}, smooth) or (None, None)
    run(1, {"MAVERNIX_SMOOTH_LABELS": "0"}, lambda fixture: stock(fixture, smooth_box))
    run(2, {}, lambda fixture: doubled(fixture, smooth_ink))
    run(0.75, {}, resampled)
    print(f"[labels] result failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[labels] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    rerun_private(__file__, sys.argv[1:2], 100, dict(GTK3_MODULES=str(Path(sys.argv[1]).resolve())))
