"""Seeded layouts answered by the proved rules.

cases.py PROGRAM FILE [COUNT] [SEED] writes COUNT layouts of each kind to FILE, one to a line:
the kind, what was asked and, after an equals sign, the answer.

The program needs a checkout of Rattle beside this one. In this folder:

    bazel build --experimental_convenience_symlinks=normal //:layout //cli:layout_replay
    python3 cases.py bazel-bin/cli/layout_replay ../tests/fixtures/layout-cases.txt

The test takes a longer list from the variable LAYOUT_CASES.
"""

import random
import struct
import subprocess
import sys

STILL = 1 << 30
KINDS = {
    "gap": 1,
    "key": 2,
    "seam": 3,
    "drag": 4,
    "fit": 5,
    "hold": 6,
    "drop": 7,
    "bounce": 8,
}


def gap(rng):
    first = rng.randrange(3000)
    last = first + rng.randrange(400, 4000)
    size = rng.choice((0, 1, 2, 3, 7, 12, 25, 48))
    # sides on the border, around the nearest one that is told apart from it, and anywhere
    close = 2 * (size // 2)
    start = rng.choice(
        (first, first + close, first + close + 1, first + rng.randrange(1, 200))
    )
    end = rng.choice(
        (last, last - close, last - close - 1, last - rng.randrange(1, 180))
    )
    return [
        first,
        last,
        start,
        end,
        size,
        rng.choice((0, 0, rng.randrange(size // 2 + 1))),
    ]


def seam(rng):
    # a coarse grid, so windows often touch at a corner or share part of a side
    at, tolerance = 1000, rng.choice((0, 4))
    windows = []
    for _ in range(rng.randrange(2, 9)):
        off = rng.choice(
            (0, 0, 0, tolerance, -tolerance, tolerance + 1, -tolerance - 1)
        )
        length, across = rng.choice((200, 300)), 100 * rng.randrange(1, 8)
        start = at + off if rng.random() < 0.5 else at + off - length
        windows.append((start, length, across, 100 * rng.randrange(1, 4)))
    dragged = rng.randrange(len(windows))
    start, length = windows[dragged][:2]
    line = start if abs(start - at) < 100 else start + length
    return [line, tolerance, dragged, *(n for w in windows for n in w)]


def drag(rng):
    first = rng.randrange(500, 2000)
    last = first + rng.randrange(600, 2500)
    line = rng.randrange(first + 100, last - 99)
    floor = rng.choice((1, 80, 80, 200))
    # some hold a window that already breaks a limit, so that few moves or none are left
    broken = rng.random() < 0.25
    wanted = (
        rng.choice((0, 1, -1, 5000, -5000))
        if rng.random() < 0.4
        else rng.randrange(-300, 300)
    )
    words = [STILL + wanted, floor, first, last]
    for _ in range(rng.randrange(1, 6)):
        before = rng.random() < 0.5
        room = line - first if before else last - line
        length = rng.choice((room, room, rng.randrange(1, room + 1)))
        least = rng.choice((1, 1, min(100, length), length))
        most = rng.choice((0, 0, 0, length, length + rng.randrange(1, 300)))
        if broken and rng.random() < 0.4:
            length, least, most = rng.choice(
                (
                    (room + rng.randrange(1, 90), 1, 0),
                    (length, length + 20, 0),
                    (length, 1, max(1, length - 20)),
                )
            )
        words += [int(before), line - length if before else line, length, least, most]
    return words


def fit(rng):
    # 0 for a tile on the left or top border, 1 on the right or bottom one, 2 on both or neither
    own = [rng.choice((0, 0, 1, 1, 2)) for _ in range(2)]
    left, top = rng.randrange(2000), rng.randrange(2000)
    # a work area of 1000 by 600, of which the tile first takes a half each way
    x, y = left + 500 * (own[0] == 1), top + 300 * (own[1] == 1)
    right, bottom = x + 500 * (1 + (own[0] == 2)), y + 300 * (1 + (own[1] == 2))
    words = [*own, x, y, right, bottom, rng.choice((1, 80, 80, 150))]
    for _ in range(rng.randrange(1, 5)):
        width = (
            rng.choice((1000, 500)) if rng.random() < 0.3 else rng.randrange(20, 980)
        )
        height = (
            rng.choice((600, 300)) if rng.random() < 0.3 else rng.randrange(20, 580)
        )
        far = [rng.random() < 0.7 if side == 0 else rng.random() < 0.3 for side in own]
        faces = [
            side != 2 and size != whole and there == (side == 0)
            for side, size, whole, there in zip(own, (width, height), (1000, 600), far)
        ]
        words += [
            *map(int, faces),
            left + (1000 - width) * far[0],
            top + (600 - height) * far[1],
            width,
            height,
        ]
    return words


def hold(rng):
    # a dock of a few icons, some with a space between them, and the pointer on or beside a quarter of one
    at, row = 400, []
    for _ in range(rng.randrange(1, 7)):
        width = rng.choice((16, 64, 64, 66, 79))
        row.append((at, at + width, int(rng.random() < 0.6)))
        at += width + rng.choice((0, 0, 0, 1, 66))
    under = rng.randrange(len(row))
    left, right = row[under][:2]
    line = left + (right - left) * rng.randrange(5) // 4
    x = rng.choice((line, line, line - 1, line + 1, rng.randrange(390, at + 10)))
    last = x + rng.choice((0, -1, 1, -30, 30))
    # the gap that is open now counted from 1, mostly on one side of that icon, or 0 for none
    gap = rng.choice((0, 0, 0, under + 1, under + 1, under + 2, under + 2, 1, len(row) + 1))
    return [x, last, gap, int(rng.random() < 0.2), *(n for icon in row for n in icon)]


def bounce(rng):
    # beside the start of a bounce, a rest or a minute, or anywhere in the first ten minutes
    edge = rng.choice((0, 2000, 4000, 58000, 60000, 62000, 120000, 122000, 124000))
    if edge >= 120000:
        edge += 60000 * rng.choice((0, 0, 1, 7))
    near = edge + rng.choice((-1, 0, 1))
    return [max(0, rng.choice((near, near, rng.randrange(600000))))]


def every_drop():
    for held in range(8):
        yield [held & 1, held >> 1 & 1, held >> 2 & 1]


def every_key():
    for key in range(4):
        for edges in range(16):
            yield [key, edges & 1, edges >> 1 & 1, edges >> 2 & 1, edges >> 3 & 1]


def answers(program, cases):
    words = [n for kind, case in cases for n in (KINDS[kind], len(case), *case)]
    done = subprocess.run(
        [program],
        input=struct.pack(f"<{len(words)}I", *words),
        capture_output=True,
        timeout=120,
    )
    if done.returncode != 0:
        sys.exit(
            f"[cases] failed: status={done.returncode} {done.stderr.decode(errors='replace').strip()}"
        )
    told, at = struct.unpack(f"<{len(done.stdout) // 4}I", done.stdout), 0
    for _ in cases:
        yield told[at + 1 : at + 1 + told[at]]
        at += 1 + told[at]


def main():
    program, file = sys.argv[1:3]
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    rng = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    cases = [("key", case) for case in every_key()]
    cases += [
        (make.__name__, make(rng))
        for make in (gap, seam, drag, fit, hold)
        for _ in range(count)
    ]
    cases += [("drop", case) for case in every_drop()]
    cases += [("bounce", bounce(rng)) for _ in range(count)]
    with open(file, "w") as out:
        for (kind, case), answer in zip(cases, answers(program, cases), strict=True):
            print(kind, *case, "=", *answer, file=out)
    print(f"[cases] result=done cases={len(cases)} file={file}")


if __name__ == "__main__":
    main()
