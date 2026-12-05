#!/usr/bin/env python3
import pathlib
import sys
import time

root = pathlib.Path(__file__).parent
args = sys.argv[1:]
mode = (root / "mode").read_text().strip() if (root / "mode").exists() else ""
with (root / "calls").open("a") as log:
    log.write(" ".join(args) + "\n")
if mode == "timeout":
    time.sleep(2)
if mode == "permission":
    print("Permission denied", file=sys.stderr)
    sys.exit(1)
if "detect" in args:
    print((root / "detection").read_text())
    sys.exit(0)
bus = args[args.index("--bus") + 1]
value = root / ("value-" + bus)
if "setvcp" in args:
    if mode == "slow":
        time.sleep(0.15)
    if mode == "write-error":
        sys.exit(1)
    if mode != "ignored":
        value.write_text(args[args.index("setvcp") + 2])
elif "getvcp" in args:
    if mode == "unsupported":
        print("Unsupported VCP code 10", file=sys.stderr)
        print("VCP 10 ERR")
        sys.exit(1)
    if mode == "malformed":
        print("VCP 10 C 800 100")
    else:
        print("VCP 10 C", value.read_text().strip(), "200")
