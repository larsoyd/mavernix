"""mavernix-progress runs one command in its window and ends with that command's exit code."""

import json
import os
import subprocess
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

PROGRESS_PROGRAM = os.environ["PROGRESS_PROGRAM"]
QML_DIR = os.environ["PROGRESS_QML_DIR"]
CONFIG_DIR = Path(os.environ["CONFIG_SOURCE_DIR"])
THEMES_DIR = Path(os.environ["THEMES_SOURCE_DIR"])
RUN_LIMIT_S = 30


def load(path):
    with open(path, "rb") as file:
        return tomllib.load(file)


class ProgressWindow(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        settings = folder / "settings.json"
        settings.write_text(json.dumps({
            "config": load(CONFIG_DIR / "plain.toml"),
            "theme": load(THEMES_DIR / "plain" / "theme.toml"),
            "theme_directory": str(THEMES_DIR / "plain"),
        }))
        runtime = folder / "runtime"
        runtime.mkdir(mode=0o700)
        dropped = ("DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY", "QT_QPA_PLATFORMTHEME", "QT_STYLE_OVERRIDE")
        self.environment = {key: value for key, value in os.environ.items() if key not in dropped}
        self.environment.update({
            "DESKTOP_SHELL_SETTINGS": str(settings), "QT_QPA_PLATFORM": "offscreen",
            "MAVERNIX_PROGRESS_QML": QML_DIR, "HOME": str(folder),
            "XDG_CONFIG_HOME": str(folder / "config"), "XDG_DATA_HOME": str(folder / "data"),
            "XDG_CACHE_HOME": str(folder / "cache"), "XDG_RUNTIME_DIR": str(runtime),
        })

    def tearDown(self):
        self.folder.cleanup()

    def run_window(self, *arguments, environment=None):
        return subprocess.run([PROGRESS_PROGRAM, *arguments], env=environment or self.environment,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=RUN_LIMIT_S)

    def assert_no_qml_warnings(self, done):
        warnings = [line for line in done.stderr.splitlines() if ".qml:" in line]
        self.assertEqual(warnings, [])

    def test_a_finished_command_closes_the_window_with_its_exit_code(self):
        done = self.run_window("--title", "Check", "--close-when-done", "--",
                               "sh", "-c", "echo '@status Working'; echo '@fraction 0.5'; echo line; exit 3")
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertIn("[progress] state=failed exit=3", done.stderr)
        self.assert_no_qml_warnings(done)

    def test_a_command_that_succeeds_ends_with_zero(self):
        done = self.run_window("--title", "Check", "--icon", "utilities-terminal", "--close-when-done", "--", "true")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("[progress] state=done exit=0", done.stderr)
        self.assert_no_qml_warnings(done)

    def test_a_missing_command_fails_with_127(self):
        done = self.run_window("--title", "Check", "--close-when-done", "--", "/nonexistent/program")
        self.assertEqual(done.returncode, 127, done.stderr)
        self.assert_no_qml_warnings(done)

    def test_a_terminated_window_stops_its_command_and_everything_it_started(self):
        pid_file = Path(self.folder.name) / "grandchild"
        program = subprocess.Popen(
            [PROGRESS_PROGRAM, "--", "sh", "-c", f"sleep 100 & echo $! > {pid_file}; wait"],
            env=self.environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if pid_file.exists() and pid_file.read_text().strip():
                    break
                time.sleep(0.05)
            grandchild = int(pid_file.read_text())
            program.terminate()
            _, errors = program.communicate(timeout=RUN_LIMIT_S)
        finally:
            if program.poll() is None:
                program.kill()
        self.assertEqual(program.returncode, 143, errors)
        self.assertIn("[progress] state=stopped exit=143", errors)
        for _ in range(100):
            if not Path(f"/proc/{grandchild}").exists():
                break
            time.sleep(0.05)
        self.assertFalse(Path(f"/proc/{grandchild}").exists())

    def test_without_a_command_it_refuses(self):
        done = self.run_window("--title", "Check")
        self.assertEqual(done.returncode, 2)
        self.assertIn("usage", done.stderr)

    def test_without_the_desktops_settings_it_refuses_and_runs_nothing(self):
        marker = Path(self.folder.name) / "ran"
        environment = {key: value for key, value in self.environment.items() if key != "DESKTOP_SHELL_SETTINGS"}
        done = self.run_window("--close-when-done", "--", "touch", str(marker), environment=environment)
        self.assertEqual(done.returncode, 1)
        self.assertIn("DESKTOP_SHELL_SETTINGS", done.stderr)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
