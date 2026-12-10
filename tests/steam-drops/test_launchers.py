"""steam_drops.py puts the drops library in front of Steam in its launchers and takes it out again, leaving the rest as it was.

Run by meson with SESSION_SOURCE_DIR pointing at src/session.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

SESSION = Path(os.environ["SESSION_SOURCE_DIR"])
INSTALL = tempfile.TemporaryDirectory(prefix="mavernix-lib-")
LIBRARY_DIR = Path(INSTALL.name)
LIBRARY = LIBRARY_DIR / "steam-drops" / "libmavernix-steam-drops.so"
INSERT = f"env LD_PRELOAD={LIBRARY} "

USER_ENTRY = """[Desktop Entry]
Name=Steam
Exec=/usr/bin/mullvad-exclude /usr/bin/steam %U
Icon=steam
Actions=Store;Friends;

[Desktop Action Store]
Name=Store
Exec=/usr/bin/mullvad-exclude /usr/bin/steam steam://store

[Desktop Action Friends]
Name=Friends
Exec=/usr/bin/mullvad-exclude /usr/bin/steam steam://open/friends
"""
AUTOSTART = """[Desktop Entry]
Name=Steam
Exec=/usr/bin/mullvad-exclude env STEAM_FORCE_DESKTOPUI_SCALING=1 /usr/bin/steam -silent %U
X-GNOME-Autostart-enabled=true
"""
SYSTEM_ENTRY = """[Desktop Entry]
Name=Steam
Exec=/usr/bin/steam %U
Actions=Store;

[Desktop Action Store]
Name=Store
Exec=/usr/bin/steam steam://store
"""


def load_module():
    sys.modules["paths"] = types.SimpleNamespace(LIBRARY_DIR=LIBRARY_DIR)
    spec = importlib.util.spec_from_file_location("steam_drops", SESSION / "steam_drops.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Launchers(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.data, self.config, self.system = root / "data", root / "config", root / "system"
        self.apps, self.autostart = self.data / "applications", self.config / "autostart"
        for folder in (self.apps, self.autostart, self.system / "applications"):
            folder.mkdir(parents=True)
        self.env = {"XDG_DATA_HOME": str(self.data), "XDG_CONFIG_HOME": str(self.config),
                    "XDG_DATA_DIRS": str(self.system), "HOME": str(root)}
        self.module = load_module()
        (self.system / "applications" / "steam.desktop").write_text(SYSTEM_ENTRY)
        LIBRARY.parent.mkdir(exist_ok=True)
        LIBRARY.write_bytes(b"")
        self.addCleanup(LIBRARY.unlink, missing_ok=True)

    def apply(self, on):
        return self.module.apply(on, self.env)

    def test_inserted_right_before_steam_keeping_the_vpn_exclusion_and_arguments(self):
        (self.apps / "steam.desktop").write_text(USER_ENTRY)
        self.apply(True)
        text = (self.apps / "steam.desktop").read_text()
        self.assertIn(f"Exec=/usr/bin/mullvad-exclude {INSERT}/usr/bin/steam %U\n", text)
        self.assertIn(f"Exec=/usr/bin/mullvad-exclude {INSERT}/usr/bin/steam steam://store\n", text)
        self.assertIn(f"Exec=/usr/bin/mullvad-exclude {INSERT}/usr/bin/steam steam://open/friends\n", text)
        self.assertEqual(text.replace(INSERT, ""), USER_ENTRY)

    def test_autostart_keeps_its_own_env_and_silent_start(self):
        (self.autostart / "steam.desktop").write_text(AUTOSTART)
        self.apply(True)
        self.assertEqual((self.autostart / "steam.desktop").read_text(), AUTOSTART.replace(
            "STEAM_FORCE_DESKTOPUI_SCALING=1 /usr/bin/steam", f"STEAM_FORCE_DESKTOPUI_SCALING=1 {INSERT}/usr/bin/steam"))

    def test_off_gives_back_every_byte(self):
        (self.apps / "steam.desktop").write_text(USER_ENTRY)
        (self.autostart / "steam.desktop").write_text(AUTOSTART)
        self.apply(True)
        self.apply(True)
        self.assertEqual((self.apps / "steam.desktop").read_text().count(INSERT), 3)
        self.apply(False)
        self.assertEqual((self.apps / "steam.desktop").read_text(), USER_ENTRY)
        self.assertEqual((self.autostart / "steam.desktop").read_text(), AUTOSTART)

    def test_no_user_entry_gets_a_marked_copy_that_off_removes(self):
        self.apply(True)
        copy = (self.apps / "steam.desktop").read_text()
        self.assertIn(f"Exec={INSERT}/usr/bin/steam %U\n", copy)
        self.assertIn("X-Mavernix-Steam-Drops=copy\n", copy)
        self.assertFalse((self.autostart / "steam.desktop").exists())
        self.apply(False)
        self.assertFalse((self.apps / "steam.desktop").exists())

    def test_a_copy_the_user_changed_stays_without_our_part(self):
        self.apply(True)
        entry = self.apps / "steam.desktop"
        entry.write_text(entry.read_text().replace("Name=Steam", "Name=My Steam"))
        self.apply(False)
        text = entry.read_text()
        self.assertIn("Name=My Steam", text)
        self.assertNotIn(INSERT, text)
        self.assertNotIn("X-Mavernix-Steam-Drops", text)

    def test_a_launcher_that_sets_its_own_preload_is_refused(self):
        entry = USER_ENTRY.replace("/usr/bin/steam %U", "env LD_PRELOAD=/opt/mine.so /usr/bin/steam %U")
        (self.apps / "steam.desktop").write_text(entry)
        lines = self.apply(True)
        self.assertEqual((self.apps / "steam.desktop").read_text(), entry)
        self.assertTrue(any("refused" in line and "launcher_sets_preload" in line for line in lines), lines)

    def test_a_session_preload_is_refused(self):
        (self.apps / "steam.desktop").write_text(USER_ENTRY)
        lines = self.module.apply(True, dict(self.env, LD_PRELOAD="/opt/session.so"))
        self.assertEqual((self.apps / "steam.desktop").read_text(), USER_ENTRY)
        self.assertTrue(any("session_sets_preload" in line for line in lines), lines)

    def test_a_missing_library_gives_the_launchers_back(self):
        (self.apps / "steam.desktop").write_text(USER_ENTRY)
        (self.autostart / "steam.desktop").write_text(AUTOSTART)
        self.apply(True)
        LIBRARY.unlink()
        lines = self.apply(True)
        self.assertTrue(any("library_missing" in line for line in lines), lines)
        self.assertEqual((self.apps / "steam.desktop").read_text(), USER_ENTRY)
        self.assertEqual((self.autostart / "steam.desktop").read_text(), AUTOSTART)

    def test_a_fresh_install_without_the_library_writes_nothing(self):
        LIBRARY.unlink()
        self.apply(True)
        self.assertFalse((self.apps / "steam.desktop").exists())

    def test_flatpak_steam_is_left_alone(self):
        entry = "[Desktop Entry]\nName=Steam\nExec=/usr/bin/flatpak run com.valvesoftware.Steam %U\n"
        (self.apps / "steam.desktop").write_text(entry)
        lines = self.apply(True)
        self.assertEqual((self.apps / "steam.desktop").read_text(), entry)
        self.assertTrue(any("no_steam_command" in line for line in lines), lines)

    def test_a_wrapper_named_like_steam_is_not_mistaken_for_it(self):
        entry = "[Desktop Entry]\nName=Steam\nExec=/opt/bin/launch-steam /usr/bin/steam %U\n"
        (self.apps / "steam.desktop").write_text(entry)
        self.apply(True)
        self.assertEqual((self.apps / "steam.desktop").read_text(),
                         entry.replace(" /usr/bin/steam", f" {INSERT}/usr/bin/steam"))

    def test_quoted_steam_path_and_mode_are_kept(self):
        entry = '[Desktop Entry]\nName=Steam\nExec="/usr/bin/steam" -silent\n'
        path = self.apps / "steam.desktop"
        path.write_text(entry)
        path.chmod(0o750)
        self.apply(True)
        self.assertEqual(path.read_text(), entry.replace('"/usr/bin/steam"', f'{INSERT}"/usr/bin/steam"'))
        self.assertEqual(path.stat().st_mode & 0o777, 0o750)
        self.apply(False)
        self.assertEqual(path.read_text(), entry)

    def test_a_moved_library_is_replaced_not_doubled(self):
        old = "env LD_PRELOAD=/usr/local/lib/mavernix/steam-drops/libmavernix-steam-drops.so "
        (self.apps / "steam.desktop").write_text(USER_ENTRY.replace("/usr/bin/steam %U", f"{old}/usr/bin/steam %U"))
        self.apply(True)
        text = (self.apps / "steam.desktop").read_text()
        self.assertNotIn(old, text)
        self.assertEqual(text.replace(INSERT, ""), USER_ENTRY)

    def test_the_entry_still_starts_steam_through_env(self):
        (self.apps / "steam.desktop").write_text(USER_ENTRY)
        self.apply(True)
        line = next(l for l in (self.apps / "steam.desktop").read_text().splitlines() if l.startswith("Exec="))
        words = line[5:].replace("%U", "").split()
        probe = Path(self.folder.name) / "steam"
        probe.write_text('#!/bin/sh\nprintf "%s" "$LD_PRELOAD"\n')
        probe.chmod(0o755)
        words = [str(probe) if w == "/usr/bin/steam" else w for w in words[1:]]
        out = subprocess.run(words, capture_output=True, text=True, timeout=10).stdout
        self.assertEqual(out, str(LIBRARY))


if __name__ == "__main__":
    unittest.main(verbosity=2)
