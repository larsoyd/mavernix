"""The drops library stays only on the way from Steam's launcher to its web helper, and leaves every other process.

test_scope.py LIBRARY CHAIN_STEP OTHER_LIBRARY
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LIBRARY, STEP, OTHER = (str(Path(a).resolve()) for a in sys.argv[1:4])
results = []


def check(case, ok, detail=""):
    results.append(ok)
    print(f"[steam-drops-test] case={case} result={'PASS' if ok else 'FAIL'} {detail}", flush=True)


def chain(folder, steps, preload, **extra):
    """Runs the steps nested, each named like the process it stands for. sh:PATH is a shell script at PATH,
    env:PATH one that starts itself through env as a distro launcher does, and c runs the next step through sh -c."""
    argv = []
    for step in reversed(steps):
        name, *flags = step.split(" @")
        flags = ["@" + f for f in flags]
        kind, _, where = name.rpartition(":")
        if kind in ("sh", "env"):
            script = folder / where
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text(f'#!{"/usr/bin/env bash" if kind == "env" else "/bin/sh"}\nexec "$@"\n')
            script.chmod(0o755)
            argv = [str(script), *argv]
        elif name == "c":
            argv = ["/bin/sh", "-c", "exec " + " ".join(f"'{a}'" for a in argv)]
        else:
            path = folder / name
            if not path.exists():
                shutil.copyfile(STEP, path)
                path.chmod(0o755)
            argv = [str(path), *flags, *argv]
    env = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "MAVERNIX_STEAM_DROPS")}
    env.update(LD_PRELOAD=preload, **extra)
    out = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=20)
    rows = re.findall(r"\[step\] name=(\S+) mapped=(\d) preload=(\S+)", out.stdout)
    return [(name, mapped == "1", value) for name, mapped, value in rows], out.stderr


def main():
    with tempfile.TemporaryDirectory(prefix="mavernix-scope-") as folder:
        folder = Path(folder)

        # the path steam takes from its launcher into the runtime container and on to the web helper
        runtime = "Steam/steamrt64/pv-runtime/steam-runtime-steamrt"
        rows, err = chain(folder, ["sh:Steam/steam.sh", "steam", "sh:Steam/steamrt64/pv-run.sh", "srt-client-container",
                                   f"sh:{runtime}/run", f"sh:{runtime}/pressure-vessel/bin/pressure-vessel-unruntime",
                                   "srt-bwrap", "pv-adverb", "steam", "c", "sh:My Games/Steam/steamrt64/steamwebhelper.sh",
                                   "steamwebhelper", "steamwebhelper @type=renderer"], LIBRARY)
        names = [r[0] for r in rows]
        check("web-helper-chain-carries", names == ["steam", "srt-client-container", "srt-bwrap", "pv-adverb", "steam",
                                                    "steamwebhelper", "steamwebhelper"]
              and all(mapped and value == LIBRARY for _, mapped, value in rows[:-2]), f"rows={rows[:-2]}")
        check("web-helper-loads-and-leaves", rows[-2] == ("steamwebhelper", True, "-"), f"helper={rows[-2]}")
        check("web-helper-children-left-out", rows[-1] == ("steamwebhelper", False, "-"), f"renderer={rows[-1]}")
        check("web-helper-without-sdl-refuses", "refused: SDL_SetX11EventHook is missing" in err, err.strip()[:200])

        rows, _ = chain(folder, ["sh:usr/bin/steam", "env:usr/lib/steam/steam", "sh:Steam/steam.sh", "steam",
                                 "steamwebhelper"], LIBRARY)
        check("distro-launcher-through-env-carries", [r[0] for r in rows] == ["steam", "steamwebhelper"]
              and rows[0][1] and rows[0][2] == LIBRARY and rows[1] == ("steamwebhelper", True, "-"), f"rows={rows}")

        rows, _ = chain(folder, ["steam", "env:games/start", "game"], LIBRARY)
        check("other-env-script-left", rows[-1] == ("game", False, "-"), f"rows={rows}")
        rows, _ = chain(folder, ["steam", "c", "tool"], LIBRARY)
        check("other-command-left", rows[-1] == ("tool", False, "-"), f"rows={rows}")
        rows, _ = chain(folder, ["steam", "c", "tool @logs/Steam/console.txt"], LIBRARY)
        check("other-command-on-a-steam-file-left", rows[-1] == ("tool", False, "-"), f"rows={rows}")
        rows, _ = chain(folder, ["steam", "c", "sh:Steam/steamapps/common/SteamLinuxRuntime_4/_v2-entry-point", "srt-bwrap",
                                 "pv-adverb", "reaper", "game"], LIBRARY)
        check("game-through-steam-scripts-left", rows[-1] == ("game", False, "-") and rows[-2] == ("reaper", True, "-"),
              f"rows={rows}")

        rows, _ = chain(folder, ["steam", "x86_64-linux-gnu-srt-launcher-service", "steam-runtime-supervisor",
                                 "steam-launch-wrapper", "reaper", "game"], LIBRARY)
        check("game-chain-left", rows[0][2] == LIBRARY and rows[1][1] and all(v == "-" and not m for _, m, v in rows[2:]),
              f"rows={rows}")

        rows, _ = chain(folder, ["steam", "gameoverlayui", "overlay-child"], LIBRARY)
        check("overlay-left", rows[2] == ("overlay-child", False, "-"), f"rows={rows}")

        rows, _ = chain(folder, ["steam", "sh:usr/bin/xdg-open", "browser"], LIBRARY)
        check("other-script-left", rows[-1] == ("browser", False, "-"), f"rows={rows}")

        rows, _ = chain(folder, ["steam", "game"], f"{OTHER}:{LIBRARY}")
        check("other-preload-kept", rows[0][2] == f"{OTHER}:{LIBRARY}", f"rows={rows}")
        rows, _ = chain(folder, ["steam", "steam-launch-wrapper", "game"], f"{OTHER}:{LIBRARY}")
        check("other-preload-kept-for-games", rows[-1][2] == OTHER and not rows[-1][1], f"rows={rows}")

        rows, _ = chain(folder, ["steam", "steam", "game"], LIBRARY, MAVERNIX_STEAM_DROPS="0")
        check("switched-off-leaves-at-once", rows[0][1] and all(v == "-" and not m for _, m, v in rows[1:]), f"rows={rows}")

    failed = results.count(False)
    print(f"[steam-drops-test] summary passed={len(results) - failed} failed={failed}", flush=True)
    return 1 if failed or not results else 0


if __name__ == "__main__":
    sys.exit(main())
