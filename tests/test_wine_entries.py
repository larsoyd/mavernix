"""keep_wine_entries.py takes away the menu entries, menu folders, file
handlers and file types Wine made for a prefix that no longer exists, at login
and when a prefix goes while the session runs, and leaves every other entry."""

import importlib.machinery
import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SESSION_DIR = Path(os.environ["SESSION_SOURCE_DIR"])
KEEPER = SESSION_DIR / "keep_wine_entries.py"
RUN_TIMEOUT_S = 60
WATCH_DEADLINE_S = 20

MENU_HEAD = ('<!DOCTYPE Menu PUBLIC "-//freedesktop//DTD Menu 1.0//EN"\n'
             '"http://www.freedesktop.org/standards/menu-spec/menu-1.0.dtd">\n')


def windows_path(*parts):
    return "\\\\\\\\".join(parts)


class WineEntries(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.root = root
        self.data = root / "data"
        self.config = root / "config"
        self.state = root / "state"
        self.applications = self.data / "applications"
        self.merged = self.config / "menus" / "applications-merged"
        self.directories = self.data / "desktop-directories"
        self.packages = self.data / "mime" / "packages"
        self.runtime = root / "run"
        self.runtime.mkdir(mode=0o700)
        for folder in (self.applications, self.merged, self.directories, self.packages):
            folder.mkdir(parents=True)
        self.environment = {key: value for key, value in os.environ.items()
                            if key not in ("WAYLAND_DISPLAY", "WINEPREFIX")}
        self.environment.update({"HOME": str(root), "XDG_DATA_HOME": str(self.data),
                                 "XDG_CONFIG_HOME": str(self.config), "XDG_STATE_HOME": str(self.state),
                                 "XDG_RUNTIME_DIR": str(self.runtime)})
        self.live = self.prefix(root / "games" / "prefix")
        self.gone = root / "throwaway" / "prefix"
        self.watcher = None

    def tearDown(self):
        if self.watcher is not None and self.watcher.poll() is None:
            self.watcher.send_signal(signal.SIGTERM)
            self.watcher.wait(timeout=RUN_TIMEOUT_S)
        self.folder.cleanup()

    def prefix(self, path):
        (path / "drive_c").mkdir(parents=True)
        (path / "system.reg").write_text("WINE REGISTRY Version 2\n")
        return path

    def program(self, prefix, folder, name):
        """A Start menu shortcut as winemenubuilder writes it: the entry, its menu and the menu's folders."""
        relative = Path("wine", "Programs", folder, f"{name}.desktop")
        entry = self.applications / relative
        entry.parent.mkdir(parents=True, exist_ok=True)
        target = windows_path("C:", "users", "x", "AppData", "Roaming", "Microsoft", "Windows", "Start Menu",
                              "Programs", folder, f"{name}.lnk")
        prefix_word = f'env "WINEPREFIX={prefix}" ' if prefix is not None else ""
        entry.write_text(f"[Desktop Entry]\nName={name}\nExec={prefix_word}wine \"{target}\"\nType=Application\n"
                         f"StartupNotify=true\nPath={prefix or self.root / '.wine'}/drive_c/Program Files/{folder}\n"
                         f"Icon=1010_{name}.0\nStartupWMClass={name.lower()}.exe\n")
        menu_id = f"wine-Programs-{folder}-{name}"
        menu = self.merged / f"{menu_id}.menu"
        self.merged.mkdir(parents=True, exist_ok=True)
        self.directories.mkdir(parents=True, exist_ok=True)
        menu.write_text(MENU_HEAD + "<Menu>\n  <Name>Applications</Name>\n  <Menu>\n    <Name>wine-wine</Name>\n"
                        "    <Directory>wine-wine.directory</Directory>\n  <Menu>\n    <Name>wine-Programs</Name>\n"
                        "    <Directory>wine-Programs.directory</Directory>\n  <Menu>\n"
                        f"    <Name>wine-Programs-{folder}</Name>\n"
                        f"    <Directory>wine-Programs-{folder}.directory</Directory>\n    <Include>\n"
                        f"      <Filename>{menu_id}.desktop</Filename>\n    </Include>\n"
                        "  </Menu>\n  </Menu>\n  </Menu>\n</Menu>\n")
        for name_part, title in (("wine-wine", "Wine"), ("wine-Programs", "Programs"),
                                 (f"wine-Programs-{folder}", folder)):
            (self.directories / f"{name_part}.directory").write_text(
                f"[Desktop Entry]\nType=Directory\nName={title}\nIcon=folder\n")
        return entry, menu, self.directories / f"wine-Programs-{folder}.directory"

    def handler(self, prefix, extension, mime_type):
        """A file handler and its file type as winemenubuilder writes them."""
        prefix_word = f'env "WINEPREFIX={prefix}" ' if prefix is not None else ""
        entry = self.applications / f"wine-extension-{extension}.desktop"
        entry.write_text(f"[Desktop Entry]\nType=Application\nName=Host\nMimeType={mime_type};\n"
                         f"Exec={prefix_word}wine start /ProgIDOpen \"Windows.{extension}\" %f\n"
                         "NoDisplay=true\nStartupNotify=true\nIcon=0637_Host.0\n")
        package = self.packages / f"x-wine-extension-{extension}.xml"
        package.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                           '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n'
                           f'  <mime-type type="{mime_type}">\n    <glob pattern="*.{extension}"/>\n'
                           f'    <comment>{extension}</comment>\n  </mime-type>\n</mime-info>\n')
        return entry, package

    def keep(self, *arguments):
        return subprocess.run([sys.executable, str(KEEPER), *arguments], env=self.environment, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_S)

    def snapshot(self, *paths):
        return {path: (path.read_bytes(), path.stat().st_mtime_ns) if path.exists() else "missing" for path in paths}

    def refresh_databases(self):
        subprocess.run(["update-desktop-database", "-q", str(self.applications)], check=True, timeout=RUN_TIMEOUT_S)
        subprocess.run(["update-mime-database", str(self.data / "mime")], check=True, capture_output=True,
                       timeout=RUN_TIMEOUT_S)

    def test_a_gone_prefix_takes_its_programs_and_their_menu_folders(self):
        lost, lost_menu, lost_folder = self.program(self.gone, "Atari", "RollerCoaster Tycoon 3")
        kept, kept_menu, kept_folder = self.program(self.live, "Image-Line", "FL Studio 2026")
        wine_menu = self.merged / "wine.menu"
        wine_menu.write_text(MENU_HEAD + "<Menu>\n  <Name>Applications</Name>\n  <Menu>\n    <Name>wine-wine</Name>\n"
                             "    <Directory>wine-wine.directory</Directory>\n    <Include>\n"
                             "      <Category>Wine</Category>\n    </Include>\n  </Menu>\n</Menu>\n")
        shared = [self.directories / "wine-wine.directory", self.directories / "wine-Programs.directory"]
        before = self.snapshot(kept, kept_menu, kept_folder, wine_menu, *shared)

        result = self.keep("once")
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in (lost, lost_menu, lost_folder, lost.parent):
            self.assertFalse(path.exists(), f"{path} is still there")
        self.assertEqual(self.snapshot(kept, kept_menu, kept_folder, wine_menu, *shared), before)
        self.assertIn(f"action=removed prefix={self.gone} entry={lost}", result.stderr)
        self.assertIn("action=cleaned entries=1 menus=1 folders=1 types=0", result.stderr)
        backups = [path.relative_to(self.state) for path in self.state.rglob("*") if path.is_file()]
        self.assertEqual(sorted(path.name for path in backups),
                         sorted([lost.name, lost_menu.name, lost_folder.name]), backups)

    def test_a_gone_prefix_takes_its_file_handlers_and_their_types(self):
        lost, lost_type = self.handler(self.gone, "xbap", "application/x-ms-xbap")
        (self.root / ".wine").mkdir()
        kept, kept_type = self.handler(None, "crd", "application/x-mscardfile")
        self.refresh_databases()
        self.assertIn("wine-extension-xbap.desktop", (self.applications / "mimeinfo.cache").read_text())
        before = self.snapshot(kept, kept_type)

        result = self.keep("once")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(lost.exists())
        self.assertFalse(lost_type.exists())
        self.assertEqual(self.snapshot(kept, kept_type), before)
        self.assertIn("action=cleaned entries=1 menus=0 folders=0 types=1", result.stderr)
        cache = (self.applications / "mimeinfo.cache").read_text()
        self.assertNotIn("wine-extension-xbap.desktop", cache)
        self.assertIn("wine-extension-crd.desktop", cache)
        globs = (self.data / "mime" / "globs2").read_text()
        self.assertNotIn("*.xbap", globs)
        self.assertIn("*.crd", globs)

    def test_a_type_another_prefix_still_handles_stays(self):
        lost, package = self.handler(self.gone, "xbap", "application/x-ms-xbap")
        # a program in a living prefix that opens the same type
        (self.applications / "wine" / "Programs").mkdir(parents=True)
        kept = self.applications / "wine" / "Programs" / "Viewer.desktop"
        kept.write_text(f'[Desktop Entry]\nName=Viewer\nExec=env "WINEPREFIX={self.live}" wine C:\\\\\\\\v.exe %f\n'
                        "Type=Application\nMimeType=application/x-ms-xbap;\n")
        result = self.keep("once")
        self.assertFalse(lost.exists(), result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(package.exists(), "the living prefix's handler lost its file type")
        self.assertIn("types=0", result.stderr)

    def test_without_a_prefix_named_it_is_the_default_one(self):
        lost, _, _ = self.program(None, "Paradox Interactive", "Launcher")
        result = self.keep("once")
        self.assertFalse(lost.exists(), result.stderr)
        self.assertIn(f"prefix={self.root / '.wine'} ", result.stderr)

        (self.root / ".wine").mkdir()
        kept, _, _ = self.program(None, "Paradox Interactive", "Launcher")
        result = self.keep("once")
        self.assertTrue(kept.exists(), result.stderr)

    def test_a_prefix_with_a_space_in_its_path(self):
        spaced = self.root / "My Games" / "prefix"
        kept, _, _ = self.program(self.prefix(spaced), "Firewatch", "Firewatch")
        lost, _, _ = self.program(self.root / "Old Games" / "prefix", "Facade", "Facade")
        result = self.keep("once")
        self.assertTrue(kept.exists(), result.stderr)
        self.assertFalse(lost.exists(), result.stderr)

    def test_entries_that_are_not_wines_are_left(self):
        other = self.applications / "steam_app_22380.desktop"
        other.write_text("[Desktop Entry]\nName=Game\nExec=env WINEPREFIX=/nowhere steam steam://rungameid/22380\n"
                         "Path=/nowhere\nType=Application\n")
        portable = self.applications / "tool.desktop"
        portable.write_text(f'[Desktop Entry]\nName=Tool\nExec=env "WINEPREFIX={self.gone}" /opt/tool/run\n'
                            "Type=Application\n")
        orphan_of_another = self.merged / "user-chrome-apps.menu"
        orphan_of_another.write_text(MENU_HEAD + "<Menu><Name>Applications</Name><Include>"
                                     "<Filename>chrome-gone.desktop</Filename></Include></Menu>\n")
        before = self.snapshot(other, portable, orphan_of_another)
        result = self.keep("once")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(other, portable, orphan_of_another), before)
        self.assertIn("action=cleaned entries=0 menus=0 folders=0 types=0", result.stderr)

    def test_a_wine_menu_whose_programs_are_all_gone_goes(self):
        entry, menu, folder = self.program(self.live, "Inno Setup 6", "Inno Setup Compiler")
        entry.unlink()
        result = self.keep("once")
        self.assertFalse(menu.exists(), result.stderr)
        self.assertFalse(folder.exists(), result.stderr)

    def test_a_prefix_on_a_drive_that_is_not_there_is_kept(self):
        loader = importlib.machinery.SourceFileLoader("keep_wine_entries", str(KEEPER))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        unmounted = self.root / "mnt" / "games"
        unmounted.mkdir(parents=True)
        fstab = self.root / "fstab"
        fstab.write_text(f"# comment\nUUID=1 / ext4 defaults 0 1\nUUID=2 {unmounted} ext4 noauto,nofail 0 2\n"
                         "UUID=3 /home/x\\040y ext4 defaults 0 2\n")
        module.FSTAB = fstab
        self.assertFalse(module.gone(unmounted / "wine" / "prefix"))
        self.assertFalse(module.gone(Path("/run/media/someone/USB/prefix")))
        self.assertFalse(module.gone(Path("/media/USB/prefix")))
        self.assertFalse(module.gone(self.live))
        self.assertTrue(module.gone(self.gone))
        self.assertEqual(module.mount_points(), [Path("/"), unmounted, Path("/home/x y")])

    def start_watching(self):
        self.log = self.root / "keeper.log"
        with open(self.log, "w") as log:
            self.watcher = subprocess.Popen([sys.executable, str(KEEPER)], env=self.environment,
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log)
        self.wait_until(lambda: "action=watching" in self.log.read_text(), "the keeper never started watching")

    def wait_until(self, done, what):
        deadline = time.monotonic() + WATCH_DEADLINE_S
        while time.monotonic() < deadline:
            if done():
                return
            self.assertIsNone(self.watcher.poll(), self.log.read_text())
            time.sleep(0.05)
        self.fail(f"{what} within {WATCH_DEADLINE_S} s:\n{self.log.read_text()}")

    def test_a_prefix_deleted_while_the_session_runs(self):
        entry, menu, _ = self.program(self.live, "Firewatch", "Firewatch")
        other = self.prefix(self.root / "other" / "prefix")
        kept, _, _ = self.program(other, "Atari", "RollerCoaster Tycoon 3")
        self.start_watching()
        shutil.rmtree(self.live.parent)
        self.wait_until(lambda: not entry.exists() and not menu.exists(), "the deleted prefix kept its entry")
        self.assertTrue(kept.exists())

        # a prefix made after login, then renamed away
        late = self.prefix(self.root / "late" / "prefix")
        late_entry, _, _ = self.program(late, "Image-Line", "FL Studio 2026")
        time.sleep(3)
        self.assertTrue(late_entry.exists(), "an entry of a living prefix went")
        late.rename(self.root / "late" / "prefix-old")
        self.wait_until(lambda: not late_entry.exists(), "the renamed prefix kept its entry")
        self.assertTrue(kept.exists())

    def test_folders_made_after_login_are_watched(self):
        shutil.rmtree(self.data)
        shutil.rmtree(self.config)
        self.start_watching()
        entry, menu, _ = self.program(self.live, "Firewatch", "Firewatch")
        time.sleep(3)
        self.assertTrue(entry.exists(), "an entry of a living prefix went")
        shutil.rmtree(self.live)
        self.wait_until(lambda: not entry.exists() and not menu.exists(), "the deleted prefix kept its entry")

    def test_one_keeper_a_session(self):
        self.start_watching()
        second = self.keep()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("action=already_kept", second.stderr)


if __name__ == "__main__":
    unittest.main()
