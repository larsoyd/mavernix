"""The Settings window makes a pane only when it is first shown, so it opens
without running what every pane runs to fill itself."""

import json
import os
import select
import subprocess
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

SETTINGS_PROGRAM = os.environ["SETTINGS_PROGRAM"]
CONFIG_DIR = Path(os.environ["CONFIG_SOURCE_DIR"])
THEMES_DIR = Path(os.environ["THEMES_SOURCE_DIR"])

# panes fill themselves from these: sound lists devices and volumes, general reads the icon theme
STAND_INS = ("pw-dump", "wpctl", "dconf")
READY_WAIT_S = 30


def load(path):
    with open(path, "rb") as file:
        return tomllib.load(file)


def config_panes(config):
    named = [name for group in config["settings"]["groups"] for name in group]
    return {"general" if name in ("theme", "toolkits") else name for name in named}


class SettingsStart(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.config = load(CONFIG_DIR / "plain.toml")
        settings = folder / "settings.json"
        settings.write_text(json.dumps({
            "config": self.config,
            "default_config": self.config,
            "theme": load(THEMES_DIR / "plain" / "theme.toml"),
            "theme_directory": str(THEMES_DIR / "plain"),
            "user_choices_file": str(folder / "choices.json"),
        }))
        self.ran = folder / "ran.log"
        stand_ins = folder / "bin"
        stand_ins.mkdir()
        for name in STAND_INS:
            program = stand_ins / name
            program.write_text(f"#!/bin/sh\necho {name} >> '{self.ran}'\nexit 1\n")
            program.chmod(0o755)
        runtime = folder / "runtime"
        runtime.mkdir(mode=0o700)
        dropped = ("DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY", "QT_QPA_PLATFORMTHEME", "QT_STYLE_OVERRIDE")
        self.environment = {key: value for key, value in os.environ.items() if key not in dropped}
        self.environment.update({
            "DESKTOP_SHELL_SETTINGS": str(settings), "QT_QPA_PLATFORM": "offscreen",
            "PATH": f"{stand_ins}:{os.environ['PATH']}", "HOME": str(folder),
            "XDG_CONFIG_HOME": str(folder / "config"), "XDG_DATA_HOME": str(folder / "data"),
            "XDG_CACHE_HOME": str(folder / "cache"), "XDG_RUNTIME_DIR": str(runtime),
            "PULSE_SERVER": "unix:/nonexistent",
        })

    def tearDown(self):
        self.folder.cleanup()

    def start(self, *arguments):
        """The [settings] lines up to the one saying the window is up."""
        program = subprocess.Popen([SETTINGS_PROGRAM, *arguments], env=self.environment, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        lines = []
        deadline = time.monotonic() + READY_WAIT_S
        try:
            while time.monotonic() < deadline:
                readable, _, _ = select.select([program.stderr], [], [], deadline - time.monotonic())
                if not readable:
                    break
                line = program.stderr.readline()
                if not line:
                    break
                lines.append(line.rstrip("\n"))
                if line.startswith("[settings] ready"):
                    return [line for line in lines if line.startswith("[settings]")]
        finally:
            program.terminate()
            try:
                program.wait(timeout=5)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait(timeout=5)
            program.stderr.close()
        self.fail(f"no ready line within {READY_WAIT_S} s, exit={program.returncode}\n" + "\n".join(lines))

    def made(self, lines):
        return [line.split("name=")[1].split()[0] for line in lines if line.startswith("[settings] pane_made")]

    def ran_programs(self):
        return sorted(set(self.ran.read_text().split())) if self.ran.exists() else []

    def test_overview_makes_no_pane(self):
        lines = self.start()
        self.assertEqual(self.made(lines), [], "\n".join(lines))
        self.assertIn("place=overview", lines[-1])
        self.assertIn("panes_made=0", lines[-1])
        self.assertEqual(self.ran_programs(), [])

    def test_named_pane_makes_only_itself(self):
        lines = self.start("sound")
        self.assertEqual(self.made(lines), ["sound"], "\n".join(lines))
        self.assertIn("place=sound", lines[-1])
        self.assertEqual(self.ran_programs(), ["pw-dump", "wpctl"])

    def test_old_pane_name_makes_general(self):
        lines = self.start("theme")
        self.assertEqual(self.made(lines), ["general"], "\n".join(lines))
        self.assertEqual(self.ran_programs(), ["dconf"])

    def test_unknown_pane_shows_overview(self):
        lines = self.start("nothing-like-it")
        self.assertEqual(self.made(lines), [], "\n".join(lines))
        self.assertIn("place=overview", lines[-1])

    def check_fit(self):
        return subprocess.run([SETTINGS_PROGRAM, "--check-fit"], env=self.environment, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=120)

    def test_fit_check_still_makes_every_pane(self):
        result = self.check_fit()
        made = self.made(result.stderr.splitlines())
        self.assertEqual(sorted(made), sorted(config_panes(self.config)), result.stderr[-2000:])

    def test_fit_check_still_sees_inside_panes(self):
        words = self.config["settings"].setdefault("words", {})
        words["windows_snap"] = "W" * 90
        words["windows_gaps"] = "Tiled  windows have margins"
        settings = Path(self.environment["DESKTOP_SHELL_SETTINGS"])
        written = json.loads(settings.read_text())
        written["config"] = written["default_config"] = self.config
        settings.write_text(json.dumps(written))
        result = self.check_fit()
        self.assertEqual(result.returncode, 1, result.stderr[-2000:])
        self.assertIn("[settings] too_wide pane=windows", result.stderr)
        self.assertIn('pane=windows kind=bad_text control=button text="Tiled  windows have margins"', result.stderr)


if __name__ == "__main__":
    unittest.main()
