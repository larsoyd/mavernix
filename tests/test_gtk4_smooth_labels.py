# gtk4 button labels a theme marks are drawn with smoothed text, every other label by the toolkit
# usage: test_gtk4_smooth_labels.py GTK4_MODULE
import os
import shutil
import sys
import time
from pathlib import Path

from test_gtk_smooth_labels import (GROUND, Fixture, blue, check, count, failures, green, ink, ink_box, red, rows,
                                    run, tinted, under)
from wayfire_session import rerun_private


class Fixture4(Fixture):
    script = "label4_fixture.py"

    def __init__(self, compositor, environment):
        # gtk 4 loads what lies in an immodules folder of its module path
        modules = Path(os.environ["XDG_RUNTIME_DIR"]) / "gtk4/immodules"
        modules.mkdir(parents=True, exist_ok=True)
        shutil.copy(sys.argv[1], modules)
        # freed memory is overwritten, so libraries let go in the wrong order as the fixture ends crash it
        super().__init__(compositor, dict(environment, GTK_PATH=str(modules.parent), MALLOC_PERTURB_="85"))


def same(one, other):
    return list(one.getdata()) == list(other.getdata())


def smooth(fixture):
    flat, outside = fixture.shot("flat"), fixture.shot("outside")
    check("smooth4", "marked_label_has_fringes", tinted(flat) > 20,
          f"tinted={tinted(flat)} renderer={fixture.state['renderer']}")
    check("smooth4", "other_label_is_the_toolkits", tinted(outside) == 0 and ink(outside) > 10,
          f"tinted={tinted(outside)} ink={ink(outside):.1f}")

    grad = fixture.shot("grad")
    reds, blues = rows(grad, red), rows(grad, blue)
    check("smooth4", "letters_run_from_top_colour_to_bottom_colour", reds and blues and reds[0] < blues[0]
          and reds[-1] < blues[-1], f"red_rows={reds} blue_rows={blues}")
    check("smooth4", "shadow_one_row_under", under(fixture, 1),
          f"shadow={ink_box(fixture.shot('shade'))} letters={ink_box(flat)}")

    off = fixture.shot("off")
    darkest = min(min(p) for p in off.getdata())
    check("smooth4", "a_state_takes_its_own_colours", 0x70 <= darkest <= 0x90 and tinted(off) > 5,
          f"darkest={darkest:#x} tinted={tinted(off)}")

    low, lowshade = ink_box(fixture.shot("low")), ink_box(fixture.shot("lowshade"))
    check("smooth4", "shadow_under_the_lowest_letters_too", lowshade == (low[0], low[1] + 1, low[2], low[3] + 1),
          f"shadow={lowshade} letters={low}")
    deep = ink_box(fixture.shot("deep"))
    check("smooth4", "a_shadow_may_fall_under_the_label", deep == (low[0], low[1] + 3, low[2], low[3] + 3)
          and deep[3] > fixture.state["labels"]["deep"]["box"][3] + 1, f"shadow={deep} letters={low}")

    for name in ("lines", "select", "faded", "scaled", "shifted", "strong", "aside"):
        shot = fixture.shot(name)
        check("smooth4", f"{name}_left_to_toolkit", not count(shot, red) and not count(shot, blue) and ink(shot) > 5,
              f"red={count(shot, red)} blue={count(shot, blue)} ink={ink(shot):.1f}")
    colour = fixture.shot("colour")
    check("smooth4", "colour_left_to_toolkit", count(colour, red) > 5 and not count(colour, blue),
          f"red={count(colour, red)} blue={count(colour, blue)}")

    back = fixture.shot("back")
    check("smooth4", "label_keeps_its_own_ground", back.getpixel((3, 3)) == (0xc0, 0xc0, 0xff)
          and count(back, lambda r, g, b: max(r, g, b) < 100) > 20, f"corner={back.getpixel((3, 3))}")

    # each thing the label lies in draws its ground in its own box, here white for the label's upper rows,
    # and the capture's first column, left of the letters, says which rows those are
    split, white, plain = fixture.shot("split"), fixture.shot("white"), fixture.shot("plain")
    lit = [y for y in range(split.height) if split.getpixel((0, y)) == (255, 255, 255)]
    halves = plain.copy()
    for y in lit:
        halves.paste(white.crop((0, y, white.width, y + 1)), (0, y))
    letters = ink_box(plain)
    check("smooth4", "letters_mixed_with_the_ground_behind_each_row", same(split, halves) and tinted(split) > 20
          and lit and letters[1] + 2 < lit[-1] < letters[3] - 2,
          f"tinted={tinted(split)} lit_rows={lit} letters={letters}")
    # a ground that changes with no word to the label must not stay in its picture
    fixture.ask("class plain white")
    stale = count(fixture.shot("plain"), lambda *pixel: pixel == GROUND)
    check("smooth4", "ground_beside_the_letters_stays_the_toolkits", not stale, f"old_ground_pixels={stale}")
    quiet = fixture.log.read_text()
    fixture.ask("loose")
    complaints = fixture.log.read_text()[len(quiet):]
    check("smooth4", "a_label_in_no_window_is_the_toolkits", not complaints, f"complaints={complaints[:300]}")

    # letters mixed twice into the same pixels would come out darker
    for _ in range(3):
        fixture.ask("redraw grad")
    check("smooth4", "redraw_keeps_pixels", same(fixture.shot("grad"), grad))

    fixture.ask("text flat LOHE")
    renamed = fixture.shot("flat")
    check("smooth4", "new_text_is_drawn", not same(renamed, flat) and tinted(renamed) > 20,
          f"tinted={tinted(renamed)}")
    fixture.ask("text flat HOLE")

    # here the ground under the letters' edges changes with no word to the label
    before, twin = fixture.shot("fade"), fixture.shot("twin")
    check("smooth4", "ground_differs_before", not same(before, twin) and count(before, red) > 5,
          f"red={count(before, red)}")
    fixture.ask("check fade")
    time.sleep(1.5)
    check("smooth4", "letters_follow_a_ground_that_fades", same(fixture.shot("fade"), twin),
          f"ink={ink(fixture.shot('fade')):.1f} twin={ink(twin):.1f}")

    fixture.ask("backdrop on")
    behind = fixture.shot("flat")
    check("smooth4", "window_behind_takes_its_colours", count(behind, blue) > 20, f"blue={count(behind, blue)}")
    fixture.ask("backdrop off")
    check("smooth4", "window_in_front_again", same(fixture.shot("flat"), flat))
    return flat


def stock(fixture, single):
    smooth_box = single and ink_box(single)
    flat, grad = fixture.shot("flat"), fixture.shot("grad")
    check("off4", "flat_is_the_toolkits", tinted(flat) == 0 and ink(flat) > 10,
          f"tinted={tinted(flat)} ink={ink(flat):.1f}")
    check("off4", "grad_is_the_toolkits", not count(grad, red) and not count(grad, blue) and count(grad, green) > 5,
          f"red={count(grad, red)} blue={count(grad, blue)} green={count(grad, green)}")
    box = ink_box(flat)
    near = smooth_box and all(abs(a - b) <= 1 for a, b in zip(box, smooth_box)) and box[3] == smooth_box[3]
    check("off4", "smooth_letters_stand_where_the_toolkits_do", near, f"toolkit={box} smooth={smooth_box}")


def doubled(fixture, single):
    check("doubled4", "scale", fixture.state["drawn_scale"] == 2, f"scale={fixture.state['drawn_scale']}")
    flat = fixture.shot("flat")
    check("doubled4", "fringes", tinted(flat) > 40, f"tinted={tinted(flat)}")
    check("doubled4", "four_times_the_ink", single and 3.5 * ink(single) < ink(flat) < 4.5 * ink(single),
          f"ink={ink(flat):.1f} single={single and ink(single)}")
    check("doubled4", "shadow_two_rows_under", under(fixture, 2),
          f"shadow={ink_box(fixture.shot('shade'))} letters={ink_box(flat)}")
    # the toolkit keeps a label's picture across a change of scale unless told to draw it again
    fixture.rescale(1)
    fixture.find()
    check("doubled4", "drawn_anew_at_a_new_scale", single and same(fixture.shot("flat"), single),
          f"scale={fixture.state['drawn_scale']} tinted={tinted(fixture.shot('flat'))}")


def between(fixture, case):
    """a screen scaled between whole steps would smear coloured edges, so letters are grey there"""
    flat, grad = fixture.shot("flat"), fixture.shot("grad")
    check(case, "grey_letters", tinted(flat) == 0 and ink(flat) > 10,
          f"tinted={tinted(flat)} ink={ink(flat):.1f} drawn_scale={fixture.state['drawn_scale']}")
    if case == "between4":
        # half a pixel off the surface's corner here, stems must still fill whole pixels
        black = count(flat, lambda r, g, b: max(r, g, b) < 16)
        check(case, "letters_on_whole_pixels", black > 40, f"black={black}")
    check(case, "still_the_themes_colours", count(grad, red) > 5 and count(grad, blue) > 5,
          f"red={count(grad, red)} blue={count(grad, blue)}")


def session():
    single = run(1, {}, smooth, Fixture4)
    run(1, {"MAVERNIX_SMOOTH_LABELS": "0"}, lambda fixture: stock(fixture, single), Fixture4)
    run(2, {}, lambda fixture: doubled(fixture, single), Fixture4)
    run(1.5, {}, lambda fixture: between(fixture, "between4"), Fixture4)
    run(0.75, {}, lambda fixture: between(fixture, "shrunk4"), Fixture4)
    print(f"[labels] result failures={len(failures)}", flush=True)
    for line in failures:
        print(f"[labels] failure {line}", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if "--session" in sys.argv:
        session()
    rerun_private(__file__, sys.argv[1:2], 110, {})
