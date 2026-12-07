"""keep_icon_cache.py keeps the user's hicolor icon cache one that toolkits
use: valid, newer than every folder, and with every icon in it."""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

SESSION_DIR = Path(os.environ["SESSION_SOURCE_DIR"])
KEEPER = SESSION_DIR / "keep_icon_cache.py"
WINE_NAME = "2315_FL Cloud Plugins.0"
ACCENT_NAME = "C06E_Façade.0"
RUN_TIMEOUT_S = 60
WATCH_DEADLINE_S = 20


def png():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\0\0\0\0")) + chunk(b"IEND", b""))


class IconCache(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.data = root / "data"
        self.hicolor = self.data / "icons" / "hicolor"
        self.applications = self.data / "applications"
        self.runtime = root / "run"
        self.runtime.mkdir(mode=0o700)
        self.environment = {key: value for key, value in os.environ.items() if key != "WAYLAND_DISPLAY"}
        self.environment.update({"HOME": str(root), "XDG_DATA_HOME": str(self.data),
                                 "XDG_CONFIG_HOME": str(root / "config"), "XDG_RUNTIME_DIR": str(self.runtime)})
        for size in ("16x16", "48x48"):
            self.icon(size, "almanac")
        self.entry("almanac.desktop", "Icon=almanac\n")

    def tearDown(self):
        self.folder.cleanup()

    def icon(self, size, name):
        path = self.hicolor / size / "apps" / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png())
        return path

    def entry(self, relative, body):
        path = self.applications / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"[Desktop Entry]\nType=Application\nName=X\nExec=x\n{body}")
        return path

    def keep(self, *arguments, path=None):
        environment = dict(self.environment)
        if path is not None:
            environment["PATH"] = f"{path}:{environment['PATH']}"
        return subprocess.run([sys.executable, str(KEEPER), *arguments], env=environment, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_S)

    def build_cache_now(self):
        subprocess.run(["gtk-update-icon-cache", "-f", "-t", "-q", str(self.hicolor)], check=True,
                       capture_output=True, timeout=RUN_TIMEOUT_S)

    def age_cache(self, folder=None):
        cache = (folder or self.hicolor) / "icon-theme.cache"
        old = time.time() - 3600
        os.utime(cache, (old, old))

    def theme(self, name, icon_name="finder", themes=None):
        """A theme as the Theme Installer leaves it, its icon folder."""
        themes = themes or self.data / "mavernix" / "themes"
        folder = themes / name.lower() / "share" / "icons" / name
        folder.mkdir(parents=True)
        (folder / "index.theme").write_text(f"[Icon Theme]\nName={name}\nDirectories=16x16/apps\n\n"
                                            "[16x16/apps]\nSize=16\nContext=Applications\nType=Fixed\n")
        path = folder / "16x16" / "apps" / f"{icon_name}.png"
        path.parent.mkdir(parents=True)
        path.write_bytes(png())
        return folder

    def folders_in(self, folder):
        return [Path(path) for path, _, _ in os.walk(folder, followlinks=True)]

    def assert_cache_in_use(self, folder=None):
        folder = folder or self.hicolor
        cache = folder / "icon-theme.cache"
        self.assertTrue(cache.exists(), folder)
        valid = subprocess.run(["gtk-update-icon-cache", "--validate", str(folder)], capture_output=True,
                               text=True, timeout=RUN_TIMEOUT_S)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        newer = [str(path) for path in self.folders_in(folder) if path.stat().st_mtime_ns > cache.stat().st_mtime_ns]
        self.assertEqual(newer, [], "folders newer than the cache, toolkits would ignore it")
        self.assertFalse((folder / ".icon-theme.cache").exists())
        names = {Path(name).stem for _, _, names in os.walk(folder, followlinks=True) for name in names
                 if name.endswith(".png")}
        for name in names:
            self.assertIn(name.encode(), cache.read_bytes(), f"{name} is not in the cache")

    def test_made_theme_gets_a_cache(self):
        theme = self.theme("SeaLion")
        result = self.keep("once")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"action=rebuilt folder={theme} ", result.stderr)
        self.assert_cache_in_use(theme)
        self.assert_cache_in_use()

    def test_made_theme_names_are_never_renamed(self):
        theme = self.theme("SeaLion", icon_name="a b")
        result = self.keep("once")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"action=failed folder={theme} renamed=0", result.stderr)
        self.assertTrue((theme / "16x16" / "apps" / "a b.png").exists())
        self.assertIn(f"action=rebuilt folder={self.hicolor} ", result.stderr)

    def test_a_change_behind_a_linked_folder_makes_the_theme_stale(self):
        light = self.theme("SeaLion")
        dark = self.data / "mavernix" / "themes" / "sea-lion-dark" / "share" / "icons" / "SeaLionDark"
        dark.mkdir(parents=True)
        shutil.copy(light / "index.theme", dark / "index.theme")
        (dark / "16x16").symlink_to(light / "16x16")
        self.keep("once")
        self.assert_cache_in_use(dark)
        # both caches older than now, every folder older still, then one icon added to the light theme
        for folder in (light, dark):
            self.age_cache(folder)
        old = time.time() - 7200
        for folder in self.folders_in(light) + [dark]:
            os.utime(folder, (old, old))
        (light / "16x16" / "apps" / "safari.png").write_bytes(png())
        result = self.keep("once")
        self.assertIn(f"action=rebuilt folder={light} ", result.stderr)
        self.assertIn(f"action=rebuilt folder={dark} ", result.stderr)
        self.assertNotIn(f"folder={self.hicolor} ", result.stderr)
        self.assert_cache_in_use(dark)

    def test_icons_without_a_theme_index_are_left(self):
        pointers = self.data / "mavernix" / "themes" / "x" / "share" / "icons" / "Pointers"
        (pointers / "cursors").mkdir(parents=True)
        (pointers / "cursors" / "left_ptr.png").write_bytes(png())
        self.keep("once")
        self.assertFalse((pointers / "icon-theme.cache").exists())

    def test_wine_names_renamed_and_entries_follow(self):
        self.build_cache_now()
        self.age_cache()
        for size in ("16x16", "48x48"):
            self.icon(size, WINE_NAME)
        self.icon("32x32", ACCENT_NAME)
        program = self.entry("wine/Programs/FL Studio/FL Cloud Plugins.desktop",
                             f"Icon={WINE_NAME}\nComment=Icon={WINE_NAME}\n\n[Desktop Action New]\nIcon={WINE_NAME}\n")
        accented = self.entry("wine/Programs/Facade.desktop", f"Icon={ACCENT_NAME}\r\n")
        mode = 0o750
        program.chmod(mode)
        untouched = self.entry("other.desktop", f"Icon={WINE_NAME} extra\nIcon[nb]={WINE_NAME}\n")
        untouched_text = untouched.read_text()

        result = self.keep("once")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("action=rebuilt", result.stderr)
        self.assertIn("renamed=2 entries=2", result.stderr)
        self.assertEqual(sorted(path.name for path in self.hicolor.rglob("*.png")),
                         sorted(["almanac.png", "almanac.png", "2315_FL-Cloud-Plugins.0.png",
                                 "2315_FL-Cloud-Plugins.0.png", "C06E_Facade.0.png"]))
        self.assertEqual(program.read_text().splitlines()[4:],
                         ["Icon=2315_FL-Cloud-Plugins.0", f"Comment=Icon={WINE_NAME}", "", "[Desktop Action New]",
                          "Icon=2315_FL-Cloud-Plugins.0"])
        self.assertEqual(program.stat().st_mode & 0o777, mode)
        self.assertTrue(accented.read_bytes().endswith(b"Exec=x\nIcon=C06E_Facade.0\r\n"), accented.read_bytes())
        self.assertEqual(untouched.read_text(), untouched_text)
        self.assertEqual([path.name for path in self.applications.rglob(".*")], [])
        self.assert_cache_in_use()

    def test_desktop_launchers_follow_too(self):
        self.icon("48x48", WINE_NAME)
        config = Path(self.folder.name) / "config"
        config.mkdir()
        (config / "user-dirs.dirs").write_text('# written by xdg-user-dirs-update\nXDG_DESKTOP_DIR="$HOME/Skrivebord"\n')
        launcher = Path(self.folder.name) / "Skrivebord" / "FL Cloud Plugins.desktop"
        launcher.parent.mkdir()
        launcher.write_text(f"[Desktop Entry]\nType=Application\nIcon={WINE_NAME}\n")
        result = self.keep("once")
        self.assertIn("renamed=1 entries=1", result.stderr)
        self.assertIn("Icon=2315_FL-Cloud-Plugins.0\n", launcher.read_text())

    def test_desktop_folder_without_user_dirs_is_the_home_desktop(self):
        self.icon("48x48", WINE_NAME)
        launcher = Path(self.folder.name) / "Desktop" / "FL Cloud Plugins.desktop"
        launcher.parent.mkdir()
        launcher.write_text(f"[Desktop Entry]\nType=Application\nIcon={WINE_NAME}\n")
        result = self.keep("once")
        self.assertIn("renamed=1 entries=1", result.stderr)
        self.assertIn("Icon=2315_FL-Cloud-Plugins.0\n", launcher.read_text())

    def test_stale_cache_rebuilt_current_left_alone(self):
        self.build_cache_now()
        self.age_cache()
        self.icon("64x64", "bandstand")
        result = self.keep("once")
        self.assertIn("action=rebuilt", result.stderr)
        self.assertIn("renamed=0 entries=0", result.stderr)
        self.assert_cache_in_use()
        cache_time = (self.hicolor / "icon-theme.cache").stat().st_mtime_ns
        again = self.keep("once")
        self.assertEqual((again.returncode, again.stderr), (0, ""))
        self.assertEqual((self.hicolor / "icon-theme.cache").stat().st_mtime_ns, cache_time)
        # an icon added beside others changes only its own folder
        time.sleep(0.01)
        self.icon("16x16", "clippings")
        inside = self.keep("once")
        self.assertIn("action=rebuilt", inside.stderr)
        self.assert_cache_in_use()

    def test_missing_cache_built(self):
        result = self.keep("once")
        self.assertIn("action=rebuilt", result.stderr)
        self.assert_cache_in_use()

    def test_name_of_letters_outside_ascii_keeps_a_name(self):
        self.icon("16x16", "日本")
        result = self.keep("once")
        self.assertIn("action=rebuilt", result.stderr)
        self.assertTrue((self.hicolor / "16x16" / "apps" / "--.png").exists())
        self.assert_cache_in_use()

    def test_wine_writing_the_name_again_replaces_the_renamed_icon(self):
        self.icon("16x16", "2315_FL-Cloud-Plugins.0").write_bytes(b"old")
        self.icon("16x16", WINE_NAME)
        self.keep("once")
        self.assertEqual((self.hicolor / "16x16" / "apps" / "2315_FL-Cloud-Plugins.0.png").read_bytes(), png())

    def test_failed_tool_says_so_and_leaves_no_half_cache(self):
        stand_in = Path(self.folder.name) / "bin"
        stand_in.mkdir()
        tool = stand_in / "gtk-update-icon-cache"
        tool.write_text("#!/bin/sh\ntouch \"$4/.icon-theme.cache\"\necho 'The generated cache was invalid.' >&2\nexit 1\n")
        tool.chmod(0o755)
        result = self.keep("once", path=stand_in)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("action=failed", result.stderr)
        self.assertIn("The generated cache was invalid.", result.stderr)
        self.assertFalse((self.hicolor / ".icon-theme.cache").exists())

    def test_no_hicolor_folder_is_no_failure(self):
        shutil.rmtree(self.hicolor)
        result = self.keep("once")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_watch_rebuilds_after_a_change_and_ends_with_the_session(self):
        display = self.runtime / "wayland-test"
        display.touch()
        environment = dict(self.environment, WAYLAND_DISPLAY="wayland-test")
        keeper = subprocess.Popen([sys.executable, str(KEEPER)], env=environment, stdin=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, text=True)
        try:
            self.wait_for(lambda: (self.hicolor / "icon-theme.cache").exists(), "first rebuild")
            second = subprocess.run([sys.executable, str(KEEPER)], env=environment, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, timeout=RUN_TIMEOUT_S)
            self.assertIn("action=already_kept", second.stderr)
            self.icon("128x128", WINE_NAME)
            self.entry("wine/Programs/FL.desktop", f"Icon={WINE_NAME}\n")
            renamed = self.hicolor / "128x128" / "apps" / "2315_FL-Cloud-Plugins.0.png"
            self.wait_for(renamed.exists, "rename in a new folder")
            self.wait_for(lambda: not self.newer_than_cache(), "rebuild after the change")
            self.assert_cache_in_use()
            # the keeper wakes once more for its own cache, let that pass so only the burst can wake it
            time.sleep(4)
            # an install writes its sizes over a while, one rebuild once it is quiet
            for number in range(5):
                self.icon("128x128", f"later-{number}")
                time.sleep(0.3)
            self.wait_for(lambda: not self.newer_than_cache(), "rebuild after the burst")
            self.assert_cache_in_use()
            # the first theme of an account, its folders made while the keeper idles
            self.assertFalse((self.data / "mavernix").exists())
            time.sleep(4)
            first = self.theme("SeaLion")
            self.wait_for(lambda: (first / "icon-theme.cache").exists(), "cache of the first theme")
            self.assert_cache_in_use(first)
            # a later import renames the finished theme in from its staging folder
            staging = Path(self.folder.name) / "staging"
            later = self.theme("SeaLionDark", themes=staging)
            time.sleep(4)
            (staging / "sealiondark").rename(self.data / "mavernix" / "themes" / "sealiondark")
            later = self.data / "mavernix" / "themes" / later.relative_to(staging)
            self.wait_for(lambda: (later / "icon-theme.cache").exists(), "cache of a theme installed later")
            self.assert_cache_in_use(later)
            display.unlink()
            keeper.wait(timeout=30)
        finally:
            if keeper.poll() is None:
                keeper.kill()
                keeper.wait(timeout=5)
            output = keeper.stderr.read()
            keeper.stderr.close()
        self.assertEqual(output.count("action=rebuilt"), 5, output)

    def test_keepers_started_together_leave_one(self):
        display = self.runtime / "wayland-test"
        display.touch()
        environment = dict(self.environment, WAYLAND_DISPLAY="wayland-test")
        keepers = [subprocess.Popen([sys.executable, str(KEEPER)], env=environment, stdin=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, text=True) for _ in range(3)]
        try:
            self.wait_for(lambda: sum(keeper.poll() is not None for keeper in keepers) == 2, "two keepers to step back")
            display.unlink()
            for keeper in keepers:
                keeper.wait(timeout=30)
        finally:
            for keeper in keepers:
                if keeper.poll() is None:
                    keeper.kill()
                    keeper.wait(timeout=5)
            outputs = [keeper.stderr.read() for keeper in keepers]
            for keeper in keepers:
                keeper.stderr.close()
        self.assertEqual(sum("action=already_kept" in output for output in outputs), 2, outputs)
        self.assertEqual(sum(output.count("action=rebuilt") for output in outputs), 1, outputs)

    def newer_than_cache(self):
        cache = self.hicolor / "icon-theme.cache"
        folders = [self.hicolor] + [path for path in self.hicolor.rglob("*") if path.is_dir()]
        return not cache.exists() or any(path.stat().st_mtime_ns > cache.stat().st_mtime_ns for path in folders)

    def wait_for(self, condition, what):
        deadline = time.monotonic() + WATCH_DEADLINE_S
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.1)
        self.fail(f"no {what} within {WATCH_DEADLINE_S} s")


if __name__ == "__main__":
    unittest.main()
