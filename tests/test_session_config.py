"""The session's decisions at login (src/session): for each shipped desktop
config, the compositor's settings and the shell's are written without error and
name the right theme; the desktop that starts when none is named is the right
one; and themes are held to the format and may build on one another.

Run by `meson test`, which says where the sources are (tests/meson.build).
"""

import configparser
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import unittest.mock
from pathlib import Path

SESSION_SOURCE_DIR = Path(os.environ["SESSION_SOURCE_DIR"])
CONFIG_DIR = Path(os.environ["CONFIG_SOURCE_DIR"])
THEMES_DIR = Path(os.environ["THEMES_SOURCE_DIR"])
EXTENSIONS_DIR = Path(os.environ["EXTENSIONS_SOURCE_DIR"])
THEME_DOCS_DIR = Path(os.environ["THEME_DOCS_DIR"])
LOOKS_DIR = Path(os.environ["LOOKS_SOURCE_DIR"])

# The desktops whose themes are shipped.
DESKTOPS = ["plain"]


class SessionTestCase(unittest.TestCase):
    """Runs the session's scripts as if the desktop were installed, from the
    sources: a paths module of its own points at the shipped configs and
    themes, and a home of its own keeps the user's files out of it."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        # Run from inside a desktop session, the scripts would ask its compositor about its screens.
        without_compositor = unittest.mock.patch.dict(os.environ)
        without_compositor.start()
        self.addCleanup(without_compositor.stop)
        os.environ.pop("WAYFIRE_SOCKET", None)

        # The installed data folder, made of the sources' configs and themes.
        data = folder / "share" / "mavernix"
        data.mkdir(parents=True)
        (data / "config").symlink_to(CONFIG_DIR)
        (data / "themes").symlink_to(THEMES_DIR)
        (data / "extensions").symlink_to(EXTENSIONS_DIR)
        subprocess.run([sys.executable, str(SESSION_SOURCE_DIR / "check_theme.py"), "--collect",
                        str(THEME_DOCS_DIR), str(data / "theme-keys.json")], check=True)
        paths = (SESSION_SOURCE_DIR / "paths.py.in").read_text()
        paths = paths.replace("@LIBRARY_DIR@", str(folder / "lib" / "mavernix"))
        paths = paths.replace("@DATA_DIR@", str(data))
        paths = paths.replace("@QT_PLUGIN_DIR@", str(folder / "qt" / "plugins"))
        (folder / "paths.py").write_text(paths)

        self.home = folder / "home"
        self.environment = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local" / "share"),
            "XDG_RUNTIME_DIR": str(self.home / "runtime"),
            "PYTHONPATH": str(folder),
        }

    def tearDown(self):
        self.folder.cleanup()

    def run_script(self, script, *arguments, may_fail=False, environment=None):
        result = subprocess.run([sys.executable, str(SESSION_SOURCE_DIR / script), *map(str, arguments)],
                                env={**self.environment, **(environment or {})}, capture_output=True, text=True)
        if may_fail:
            return result
        self.assertEqual(result.returncode, 0, f"{script} failed:\n{result.stderr}")
        return result.stdout

    def wayfire_settings(self, choices):
        """What the compositor is told with these user choices over the plain desktop."""
        (self.home / ".config" / "mavernix").mkdir(parents=True, exist_ok=True)
        (self.home / ".config" / "mavernix" / "plain.json").write_text(json.dumps(choices))
        written = self.home / "session.ini"
        self.run_script("make_wayfire_config.py", str(CONFIG_DIR / "plain.toml"), str(written))
        settings = configparser.ConfigParser(interpolation=None, strict=False)
        settings.read(written)
        return settings

    def user_theme(self, name, text):
        """A theme of the user's own, with theme.toml holding `text`."""
        folder = self.home / ".local" / "share" / "mavernix" / "themes" / name
        folder.mkdir(parents=True)
        (folder / "theme.toml").write_text(text)
        return folder


class TestWrittenSettings(SessionTestCase):
    def test_compositor_settings(self):
        for desktop in DESKTOPS:
            with self.subTest(desktop=desktop):
                written = self.home / f"{desktop}.ini"
                self.run_script("make_wayfire_config.py", CONFIG_DIR / f"{desktop}.toml", written)
                settings = configparser.ConfigParser(interpolation=None, strict=False)
                settings.read(written)
                self.assertIn("themed-decoration", settings["core"]["plugins"].split())
                self.assertIn("entry-cursor", settings["core"]["plugins"].split())
                self.assertEqual(Path(settings["themed-decoration"]["theme"]).name, desktop)

    def test_a_program_asked_to_open_what_it_has_open_can_bring_its_window_back(self):
        for desktop in DESKTOPS:
            with self.subTest(desktop=desktop):
                written = self.home / f"{desktop}.ini"
                self.run_script("make_wayfire_config.py", CONFIG_DIR / f"{desktop}.toml", written)
                settings = configparser.ConfigParser(interpolation=None, strict=False)
                settings.read(written)
                self.assertIn("xdg-activation", settings["core"]["plugins"].split())

    def test_windows_that_leave_the_frame_to_the_desktop_get_its_frame(self):
        for desktop in DESKTOPS:
            with self.subTest(desktop=desktop):
                written = self.home / f"{desktop}.ini"
                self.run_script("make_wayfire_config.py", CONFIG_DIR / f"{desktop}.toml", written)
                settings = configparser.ConfigParser(interpolation=None, strict=False)
                settings.read(written)
                self.assertEqual(settings["core"].get("preferred_decoration_mode"), "server")
                self.assertNotEqual(settings["workarounds"].get("force_preferred_decoration_mode"), "true")

    def test_the_users_own_wayfire_settings_come_last(self):
        own = self.home / ".config" / "mavernix" / "wayfire.ini"
        own.parent.mkdir(parents=True)
        own.write_text("[workarounds]\ndisable_primary_selection = true\n")
        written = self.home / "plain.ini"
        self.run_script("make_wayfire_config.py", CONFIG_DIR / "plain.toml", written)
        text = written.read_text()
        self.assertIn("disable_primary_selection = false", text)
        self.assertTrue(text.rstrip().endswith("disable_primary_selection = true"))

    def test_the_users_own_plugins_are_added_to_the_list(self):
        own = self.home / ".config" / "mavernix" / "wayfire.ini"
        own.parent.mkdir(parents=True)
        own.write_text("[core]\nplugins = oswitch move\n\n[oswitch]\nnext_output_with_win = <shift> <super> KEY_RIGHT\n")
        written = self.home / "plain.ini"
        self.run_script("make_wayfire_config.py", CONFIG_DIR / "plain.toml", written)
        settings = configparser.ConfigParser(interpolation=None, strict=False)
        settings.read(written)
        plugins = settings["core"]["plugins"].split()
        self.assertIn("themed-decoration", plugins)
        self.assertIn("oswitch", plugins)
        self.assertEqual(plugins.count("move"), 1)
        self.assertEqual(written.read_text().count("plugins ="), 1)
        self.assertEqual(settings["oswitch"]["next_output_with_win"], "<shift> <super> KEY_RIGHT")

    def test_closed_programs_are_noted_unless_switched_off(self):
        for note in (True, False):
            with self.subTest(note=note):
                text = (CONFIG_DIR / "plain.toml").read_text()
                self.home.mkdir(parents=True, exist_ok=True)
                desktop = self.home / "plain.toml"
                desktop.write_text(text.replace("note_closed_programs = true",
                                                f"note_closed_programs = {str(note).lower()}"))
                written = self.home / "plain.ini"
                self.run_script("make_wayfire_config.py", desktop, written)
                settings = configparser.ConfigParser(interpolation=None, strict=False)
                settings.read(written)
                self.assertEqual("closed-programs" in settings["core"]["plugins"].split(), note)

    def test_login_items_can_open_hidden_while_they_start(self):
        for start in (True, False):
            with self.subTest(start=start):
                text = (CONFIG_DIR / "plain.toml").read_text()
                self.home.mkdir(parents=True, exist_ok=True)
                desktop = self.home / "plain.toml"
                desktop.write_text(text.replace("users_autostart = true", f"users_autostart = {str(start).lower()}"))
                written = self.home / "plain.ini"
                self.run_script("make_wayfire_config.py", desktop, written)
                settings = configparser.ConfigParser(interpolation=None, strict=False)
                settings.read(written)
                self.assertEqual("hide-at-login" in settings["core"]["plugins"].split(), start)

    def test_shell_settings(self):
        for desktop in DESKTOPS:
            with self.subTest(desktop=desktop):
                written = self.home / f"{desktop}.json"
                self.run_script("make_shell_config.py", CONFIG_DIR / f"{desktop}.toml", written)
                settings = json.loads(written.read_text())
                self.assertEqual(settings["desktop"], desktop)
                self.assertEqual(Path(settings["theme_directory"]).name, desktop)
                self.assertIn("window", settings["theme"])

    def test_a_half_installed_extension_is_not_taken_for_one(self):
        folder = self.home / ".config" / "mavernix" / "extensions"
        for name in ("echo", ".echo-old"):
            (folder / name).mkdir(parents=True)
            (folder / name / "extension.toml").write_text('title = "Echo"\n')
        written = self.home / "plain.json"
        self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", written)
        self.assertEqual(sorted(json.loads(written.read_text())["extensions"]),
                         ["borderless-maximized", "echo", "focus-follows-mouse", "rounded-corners"])


class TestRefreshedExtensions(SessionTestCase):
    """An extension installed while the desktop runs (refresh_extensions.py)."""

    def setUp(self):
        super().setUp()
        # only what a test adds, the shipped extensions would be listed too
        shipped = Path(self.folder.name) / "share" / "mavernix" / "extensions"
        shipped.unlink()
        shipped.mkdir()
        self.settings_file = self.home / "state" / "shell.json"
        self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", self.settings_file)
        self.settings = json.loads(self.settings_file.read_text())

        # A shell of its own, which notes what it is asked and whether the
        # list was written by then.
        shell_bin = Path(self.folder.name) / "bin"
        shell_bin.mkdir()
        self.asked_shell = Path(self.folder.name) / "asked-shell"
        shell = shell_bin / "qs"
        shell.write_text(f"""#!/bin/sh
listed=no; [ -f {self.settings["extensions_file"]} ] && listed=yes
echo "$* (list written: $listed)" >> {self.asked_shell}
""")
        shell.chmod(0o755)
        self.environment["PATH"] = f"{shell_bin}:{self.environment['PATH']}"

    def add_extension(self, name):
        folder = self.home / ".config" / "mavernix" / "extensions" / name
        folder.mkdir(parents=True)
        (folder / "extension.toml").write_text(f'title = "{name}"\n')

    def found(self):
        return list(json.loads(Path(self.settings["extensions_file"]).read_text())["extensions"])

    def asked(self):
        """What the shell was asked, one line for each time, without the shell's folder."""
        if not self.asked_shell.exists():
            return []
        return [line.split(" ipc ", 1)[1] for line in self.asked_shell.read_text().splitlines()]

    def test_the_list_beside_the_settings_follows_the_folder(self):
        self.assertEqual(Path(self.settings["extensions_file"]), self.settings_file.with_name("extensions.json"))
        self.run_script("refresh_extensions.py", self.settings_file)
        self.assertEqual(self.found(), [])
        self.add_extension("echo")
        self.run_script("refresh_extensions.py", self.settings_file)
        self.assertEqual(self.found(), ["echo"])
        self.assertEqual(self.asked(), [])

    def test_an_update_is_loaded_through_a_new_link(self):
        # The shell keeps code by its path; an update must come by a new one.
        def load_directory():
            self.run_script("refresh_extensions.py", self.settings_file)
            found = json.loads(Path(self.settings["extensions_file"]).read_text())["extensions"]
            return Path(found["echo"]["load_directory"])

        self.add_extension("echo")
        folder = self.home / ".config" / "mavernix" / "extensions" / "echo"
        first = load_directory()
        self.assertEqual(first.resolve(), folder.resolve())
        self.assertEqual(load_directory(), first)

        # As the App Store updates it: a new folder swapped in.
        staged = folder.with_name(".echo-new")
        staged.mkdir()
        (staged / "extension.toml").write_text('title = "echo"\nversion = "2"\n')
        shutil.rmtree(folder)
        staged.rename(folder)
        second = load_directory()
        self.assertNotEqual(second, first)
        self.assertEqual(second.resolve(), folder.resolve())

        # As someone working on it: a file changed in place.
        manifest = folder / "extension.toml"
        manifest.write_text(manifest.read_text() + 'description = "longer"\n')
        os.utime(manifest, ns=(1, manifest.stat().st_mtime_ns + 1))
        self.assertNotIn(load_directory(), (first, second))

    def test_enable_asks_the_shell_once_the_list_is_written(self):
        self.add_extension("echo")
        self.run_script("refresh_extensions.py", self.settings_file, "--enable", "echo")
        self.assertEqual(self.asked(), ["call extensions switchOn echo (list written: yes)"])

    def test_the_users_choices_are_left_to_the_shell(self):
        self.add_extension("echo")
        self.run_script("refresh_extensions.py", self.settings_file, "--enable", "echo")
        self.assertFalse(Path(self.settings["user_choices_file"]).exists())

    def test_a_name_not_found_still_writes_the_list(self):
        self.add_extension("echo")
        result = self.run_script("refresh_extensions.py", self.settings_file, "--enable", "nothing", may_fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no extension called nothing", result.stderr)
        self.assertEqual(self.found(), ["echo"])
        self.assertEqual(self.asked(), [])

    def test_a_shell_that_fails_is_reported(self):
        (Path(self.folder.name) / "bin" / "qs").write_text("#!/bin/sh\necho 'no shell running' >&2\nexit 1\n")
        self.add_extension("echo")
        result = self.run_script("refresh_extensions.py", self.settings_file, "--enable", "echo", may_fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no shell running", result.stderr)
        self.assertEqual(self.found(), ["echo"])


class TestExtensionPlugins(SessionTestCase):
    def test_off_loads_no_plugin(self):
        settings = self.wayfire_settings({})
        self.assertNotIn("focus-follows-mouse", settings["core"]["plugins"].split())
        self.assertNotIn("focus-follows-mouse", settings)

    def test_on_loads_its_plugin_with_the_default_settings(self):
        settings = self.wayfire_settings({"extensions": {"enabled": ["focus-follows-mouse"]}})
        self.assertIn("focus-follows-mouse", settings["core"]["plugins"].split())
        self.assertEqual(dict(settings["focus-follows-mouse"]), {"delay_ms": "100", "raise": "false", "menu_on_click": "false"})

    def test_the_users_settings_reach_the_plugin(self):
        settings = self.wayfire_settings({"extensions": {
            "enabled": ["focus-follows-mouse"],
            "focus-follows-mouse": {"delay_ms": 250, "raise": True, "menu_on_click": True},
        }})
        self.assertEqual(dict(settings["focus-follows-mouse"]), {"delay_ms": "250", "raise": "true", "menu_on_click": "true"})

    def test_hidden_title_bars_keep_their_bars_with_gaps_unless_asked(self):
        settings = self.wayfire_settings({"extensions": {"enabled": ["borderless-maximized"]}})
        self.assertIn("borderless-maximized", settings["core"]["plugins"].split())
        self.assertEqual(dict(settings["borderless-maximized"]), {"with_gaps": "false"})
        asked = self.wayfire_settings({"extensions": {"enabled": ["borderless-maximized"],
                                                      "borderless-maximized": {"with_gaps": True}}})
        self.assertEqual(dict(asked["borderless-maximized"]), {"with_gaps": "true"})

    def gtk_marker(self, folder, *choices):
        marker = folder / "hide-maximized-titlebars"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        self.wayfire_settings(*choices)
        return marker.exists()

    def test_a_marker_left_by_a_crash_goes_when_the_extension_is_off(self):
        self.assertFalse(self.gtk_marker(self.home, {}))

    def test_the_marker_stays_while_the_extension_is_on(self):
        self.assertTrue(self.gtk_marker(self.home, {"extensions": {"enabled": ["borderless-maximized"]}}))

    def test_another_config_leaves_the_running_sessions_marker_alone(self):
        self.assertTrue(self.gtk_marker(self.home / "runtime" / "mavernix", {}))

    def test_an_extension_that_is_gone_loads_nothing(self):
        settings = self.wayfire_settings({"extensions": {"enabled": ["not-here"]}})
        self.assertNotIn("not-here", settings["core"]["plugins"].split())


class TestPickedDesktop(SessionTestCase):
    def picked(self):
        return self.run_script("pick_desktop.py").strip()

    def choose(self, name):
        chosen = self.home / ".config" / "mavernix" / "desktop"
        chosen.parent.mkdir(parents=True, exist_ok=True)
        chosen.write_text(name + "\n")

    def import_sea_lion(self):
        """What the Theme Installer leaves: Sea Lion's themes and its desktops.
        Any theme will do as the imported one; the plain theme is at hand."""
        data = self.home / ".local" / "share" / "mavernix"
        for theme in ("sea-lion-dark", "sea-lion"):
            shutil.copytree(THEMES_DIR / "plain", data / "themes" / theme)
        (data / "config").mkdir(parents=True)
        for desktop in ("sea-lion-dark", "sea-lion"):
            shutil.copyfile(LOOKS_DIR / "sea-lion" / f"{desktop}.toml", data / "config" / f"{desktop}.toml")

    def test_plain_before_anything_is_imported(self):
        self.assertEqual(self.picked(), "plain")

    def test_sea_lion_once_its_theme_is_imported(self):
        self.import_sea_lion()
        self.assertEqual(self.picked(), "sea-lion")

    def test_the_users_choice_comes_first(self):
        self.import_sea_lion()
        self.choose("plain")
        self.assertEqual(self.picked(), "plain")

    def test_the_schedule_picks_by_the_time_of_login(self):
        self.import_sea_lion()
        self.choose("sea-lion")
        choices = self.home / ".config" / "mavernix" / "plain.json"
        choices.write_text(json.dumps({"theme_schedule": TestThemeSchedule.SCHEDULE}))

        def at(hour):
            asked = ("import datetime, sys; sys.path.insert(1, sys.argv[1]); import pick_desktop; "
                     "print(pick_desktop.for_time_of_day('sea-lion', datetime.datetime(2026, 11, 7, int(sys.argv[2]))))")
            result = subprocess.run([sys.executable, "-c", asked, str(SESSION_SOURCE_DIR), str(hour)],
                                    env=self.environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()

        self.assertEqual(at(22), "sea-lion-dark")
        self.assertEqual(at(12), "sea-lion")
        # One keeping its choices in a file of its own would not see the
        # schedule and never switch back: passed over.
        shutil.copy(CONFIG_DIR / "plain.toml", self.home / ".local" / "share" / "mavernix" / "config" / "mine.toml")
        choices.write_text(json.dumps({"theme_schedule": {**TestThemeSchedule.SCHEDULE, "night": "mine"}}))
        self.assertEqual(at(22), "sea-lion")
        choices.write_text(json.dumps({"theme_schedule": TestThemeSchedule.SCHEDULE}))
        # A night desktop that cannot start is passed over.
        shutil.rmtree(self.home / ".local" / "share" / "mavernix" / "themes" / "sea-lion-dark")
        self.assertEqual(at(22), "sea-lion")

    def test_a_choice_whose_theme_is_missing_is_passed_over(self):
        self.choose("sea-lion")
        self.assertEqual(self.picked(), "plain")
        self.choose("no-such-desktop")
        self.assertEqual(self.picked(), "plain")


class TestThemeSchedule(unittest.TestCase):
    """theme_schedule.py: which desktop the clock wants."""

    SCHEDULE = {"enabled": True, "day": "sea-lion", "night": "sea-lion-dark",
                "night_from": "19:00", "day_from": "07:00"}

    def wanted(self, time, **changes):
        sys.path.insert(0, str(SESSION_SOURCE_DIR))
        try:
            import theme_schedule
        finally:
            del sys.path[0]
        return theme_schedule.wanted_desktop({**self.SCHEDULE, **changes}, theme_schedule.minutes_of(time))

    def test_a_night_that_runs_past_midnight(self):
        self.assertEqual(self.wanted("06:59"), "sea-lion-dark")
        self.assertEqual(self.wanted("07:00"), "sea-lion")
        self.assertEqual(self.wanted("18:59"), "sea-lion")
        self.assertEqual(self.wanted("19:00"), "sea-lion-dark")
        self.assertEqual(self.wanted("00:00"), "sea-lion-dark")

    def test_a_night_within_one_day(self):
        self.assertEqual(self.wanted("01:00", night_from="00:30", day_from="06:00"), "sea-lion-dark")
        self.assertEqual(self.wanted("12:00", night_from="00:30", day_from="06:00"), "sea-lion")

    def test_off_or_unclear_wants_nothing(self):
        self.assertIsNone(self.wanted("22:00", enabled=False))
        self.assertIsNone(self.wanted("22:00", night=""))
        self.assertIsNone(self.wanted("22:00", night="sea-lion"))
        # As the shell: a time it can't read, or none between the two, turns it all off.
        for odd in ("7 pm", "19:0", "7:5", " 19:00", "+19:00", "24:00"):
            self.assertIsNone(self.wanted("22:00", night_from=odd), odd)
        self.assertIsNone(self.wanted("22:00", night_from="07:00"))
        self.assertEqual(self.wanted("22:00", night_from="7:30"), "sea-lion-dark")


class TestThemes(SessionTestCase):
    def check(self, theme_folder):
        return self.run_script("check_theme.py", theme_folder, may_fail=True)

    def test_plain_follows_the_format(self):
        result = self.check(THEMES_DIR / "plain")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_misspelt_key_is_named(self):
        folder = self.user_theme("misspelt", 'based_on = "plain"\n[menu]\nbackgrund = "#000000"\n')
        result = self.check(folder)
        self.assertEqual(result.returncode, 1)
        self.assertIn("menu.backgrund", result.stdout)

    def test_a_theme_built_on_another(self):
        folder = self.user_theme("darker", 'based_on = "plain"\n[menu]\nbackground = "#000000"\n'
                                 '[panel]\nbackground = { image = "images/panel.png" }\n')
        (folder / "images").mkdir()
        (folder / "images" / "trash-full.svg").write_text("<svg/>")
        config = self.home / "darker.toml"
        config.write_text((CONFIG_DIR / "plain.toml").read_text().replace('theme = "plain"', 'theme = "darker"'))

        written = self.home / "darker.json"
        self.run_script("make_shell_config.py", config, written)
        settings = json.loads(written.read_text())
        theme = settings["theme"]
        self.assertEqual(theme["menu"]["background"], "#000000")
        # A fill is taken whole: plain's colour does not stay beside the picture.
        self.assertEqual(theme["panel"]["background"], {"image": "images/panel.png"})
        self.assertIn("height", theme["panel"])

        joined = Path(settings["theme_directory"])
        self.assertEqual((joined / "images" / "trash-full.svg").read_text(), "<svg/>")
        self.assertTrue((joined / "images" / "app-grid.svg").is_file())

    def test_a_missing_icon_theme_is_replaced_by_an_installed_one(self):
        self.user_theme("odd-icons", 'based_on = "plain"\n[icons]\ntheme = "NoSuchIcons"\n')
        icons = self.home / "data-dir" / "icons" / "breeze"
        icons.mkdir(parents=True)
        (icons / "index.theme").write_text("[Icon Theme]\nName=Breeze\n")
        self.environment["XDG_DATA_DIRS"] = str(self.home / "data-dir")
        config = self.home / "odd-icons.toml"
        config.write_text((CONFIG_DIR / "plain.toml").read_text().replace('theme = "plain"', 'theme = "odd-icons"'))

        written = self.home / "odd-icons.json"
        self.run_script("make_shell_config.py", config, written)
        self.assertEqual(json.loads(written.read_text())["theme"]["icons"]["theme"], "breeze")

    def icon_themes_picked(self, picked):
        """The shell settings' icon themes on plain, for programs and for the
        shell itself, when the user picked `picked` (Settings, App Style)."""
        for installed in ("breeze", "Papirus"):
            icons = self.home / "data-dir" / "icons" / installed
            icons.mkdir(parents=True, exist_ok=True)
            (icons / "index.theme").write_text(f"[Icon Theme]\nName={installed}\n")
        self.environment["XDG_DATA_DIRS"] = str(self.home / "data-dir")
        choices = self.home / ".config" / "mavernix" / "plain.json"
        choices.parent.mkdir(parents=True, exist_ok=True)
        choices.write_text(json.dumps({"icons": picked}))

        written = self.home / "plain.json"
        self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", written)
        settings = json.loads(written.read_text())
        return settings["theme"]["icons"]["theme"], settings["shell_icon_theme"]

    def test_the_users_icon_theme_takes_the_themes_place(self):
        self.assertEqual(self.icon_themes_picked({"programs": "Papirus", "dock_and_menu_bar": "breeze"}),
                         ("Papirus", "breeze"))

    def test_programs_icons_leave_the_docks_alone(self):
        # plain's own is Adwaita; installed here only as the stand-in breeze.
        self.assertEqual(self.icon_themes_picked({"programs": "Papirus"}), ("Papirus", "breeze"))

    def test_a_picked_icon_theme_that_is_gone_is_replaced(self):
        self.assertEqual(self.icon_themes_picked({"programs": "Uninstalled", "dock_and_menu_bar": "Gone"}),
                         ("breeze", "breeze"))


class TestWindowAnimations(SessionTestCase):
    def test_pop_is_our_plugins_and_can_be_shortened(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        theme = {"animation": {"window_open": {"kind": "pop", "duration_ms": 200, "curve": "ease-out"}}}
        sections, plugins = make_wayfire_config.animation_sections(theme)
        self.assertIn("themed-open-close", plugins)
        self.assertIn("open_animation = pop", sections[0])
        # Not X11 menus, which Wayland menus are not either.
        self.assertIn('enabled_for = type equals "toplevel"', sections[0])
        self.assertIn(["[themed-open-close]", "pop_duration = 200ms circle"], sections)

        # overlays that move by themselves are left out of the fade
        self.assertIn('fade_enabled_for = type equals "overlay" & !(app_id equals "mavernix-entry")'
                      ' & !(app_id contains "mavernix-dock") & !(app_id equals "mavernix-zones")'
                      ' & !(app_id equals "mavernix-slide-back")', sections[0])

        # A desktop's [window] quick_open_close_ms keeps the curve.
        make_wayfire_config.shorten_open_and_close(sections, 120)
        self.assertIn(["[themed-open-close]", "pop_duration = 120ms circle"], sections)


    def minimize(self, theme_effect, chosen=None):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        theme = {"animation": {"minimize": theme_effect}} if theme_effect else {}
        sections, plugins = make_wayfire_config.animation_sections(theme, chosen)
        return sections, plugins, [line for line in sections[0] if line.startswith("minimize_animation")]

    def test_minimizing_is_the_themes_until_the_user_picks(self):
        sections, plugins, effect = self.minimize({"kind": "genie", "duration_ms": 640})
        self.assertEqual(effect, ["minimize_animation = genie"])
        self.assertIn(["[themed-minimize]", "genie_duration = 640ms linear"], sections)
        self.assertIn("themed-minimize", plugins)

    def test_a_picked_effect_takes_its_own_time(self):
        for chosen, duration in (("scale", 250), ("suck", 400)):
            sections, plugins, effect = self.minimize({"kind": "genie", "duration_ms": 640}, chosen)
            self.assertEqual(effect, [f"minimize_animation = {chosen}"])
            self.assertIn(["[themed-minimize]", f"{chosen}_duration = {duration}ms linear"], sections)
            self.assertIn("themed-minimize", plugins)
        # picking what the theme has keeps the theme's time
        sections, _, _ = self.minimize({"kind": "genie", "duration_ms": 640}, "genie")
        self.assertIn(["[themed-minimize]", "genie_duration = 640ms linear"], sections)

    def test_an_effect_can_be_picked_where_the_theme_has_none(self):
        sections, plugins, effect = self.minimize(None, "genie")
        self.assertEqual(effect, ["minimize_animation = genie"])
        self.assertIn(["[themed-minimize]", "genie_duration = 500ms linear"], sections)
        self.assertIn("themed-minimize", plugins)
        self.assertEqual(self.minimize(None)[2], ["minimize_animation = none"])

    def test_an_unknown_effect_is_refused(self):
        with self.assertRaises(SystemExit):
            self.minimize({"kind": "genie", "duration_ms": 640}, "melt")

    def test_shift_slows_it_down_only_when_that_is_switched_on(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config as make
        finally:
            del sys.path[:2]
        theme = {"animation": {"minimize": {"kind": "genie", "duration_ms": 640}}}
        for dock, line in (({}, False), ({"slow_motion": False}, False), ({"slow_motion": True}, True)):
            with self.subTest(dock=dock):
                written = [section for section in make.animation_sections(theme, dock=dock)[0]
                           if section[0] == "[themed-minimize]"][0]
                self.assertEqual("slow_with_shift = true" in written, line)
        with self.assertRaises(SystemExit):
            make.animation_sections(theme, dock={"slow_motion": "yes"})

    def icon_zoom(self, theme):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        return make_wayfire_config.animation_sections(theme)

    def test_windows_from_desktop_icons_zoom_out_and_back(self):
        theme = {"animation": {"window_open": {"kind": "pop", "duration_ms": 120, "curve": "ease-out"},
                               "icon_zoom": {"duration_ms": 200}}}
        sections, plugins = self.icon_zoom(theme)
        self.assertIn("themed-open-close", plugins)
        self.assertIn("open_animation = pop", sections[0])
        # every other window still closes at once
        self.assertIn("close_animation = icon-zoom", sections[0])
        self.assertIn(["[themed-open-close]", "pop_duration = 120ms circle", "icon_zoom_ms = 200"], sections)

    def test_an_icon_zoom_alone_takes_both_ways(self):
        sections, plugins = self.icon_zoom({"animation": {"icon_zoom": {"duration_ms": 200}}})
        self.assertIn("themed-open-close", plugins)
        self.assertIn("open_animation = icon-zoom", sections[0])
        self.assertIn("close_animation = icon-zoom", sections[0])
        self.assertIn(["[themed-open-close]", "icon_zoom_ms = 200"], sections)

    def test_a_themes_own_close_stays(self):
        theme = {"animation": {"window_close": {"kind": "fade", "duration_ms": 100, "curve": "linear"},
                               "icon_zoom": {"duration_ms": 200}}}
        sections, _ = self.icon_zoom(theme)
        self.assertIn("close_animation = fade", sections[0])

    def test_no_icon_zoom_leaves_closing_alone(self):
        sections, plugins = self.icon_zoom({"animation": {}})
        self.assertIn("close_animation = none", sections[0])
        self.assertNotIn("themed-open-close", plugins)


class TestUncoveredColour(SessionTestCase):
    def test_pushed_desktop_uncovers_the_lists_colour(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        theme = {"animation": {"notification_list": {"kind": "push"}},
                 "notifications": {"list": {"background": {"gradient": ["#000000", "#336699", "#ffffff"]}}}}
        self.assertEqual(make_wayfire_config.uncovered_color_lines(theme),
                         ["background_color = 0.200 0.400 0.600 1.000"])
        theme["notifications"]["list"]["background"] = {"color": "#ff000080"}
        self.assertEqual(make_wayfire_config.uncovered_color_lines(theme),
                         ["background_color = 1.000 0.000 0.000 0.502"])
        # A list that slides in over the desktop uncovers nothing.
        theme["animation"]["notification_list"]["kind"] = "slide"
        self.assertEqual(make_wayfire_config.uncovered_color_lines(theme), [])


class TestScreenScale(SessionTestCase):
    def test_a_stretched_mode_is_less_dense(self):
        # A dense panel shown at half its width is drawn at once, not twice.
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        panel = {"eDP-1": {"width": 2560, "dpi": 227.0}}
        with unittest.mock.patch.object(make_wayfire_config, "connected_screens", return_value=panel):
            native = make_wayfire_config.display_sections({})
            stretched = make_wayfire_config.display_sections(
                {"display": {"screens": {"eDP-1": {"mode": "1280x800@60000"}}}})
        self.assertIn("scale = 2", native[0])
        self.assertIn("scale = 1", stretched[0])

    def test_a_size_the_screen_does_not_list_gets_its_timings(self):
        # Wayfire sets only a listed size on a real screen; any other is
        # added to the list from a modeline, here as `cvt -r 1920 1200 120`.
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        panel = {"eDP-1": {"width": 2560, "dpi": 227.0, "sizes": {"2560x1600"}}}

        def written(mode):
            with unittest.mock.patch.object(make_wayfire_config, "connected_screens", return_value=panel):
                return make_wayfire_config.display_sections({"display": {"screens": {"eDP-1": {"mode": mode}}}})[0]

        self.assertIn("custom_mode = 317.00 1920 1968 2000 2080 1200 1203 1209 1271 +hsync -vsync",
                      written("1920x1200@120000"))
        self.assertFalse(any(line.startswith("custom_mode") for line in written("2560x1600@120000")))


    def test_an_unplaced_screen_keeps_where_it_is(self):
        # With several screens, rewriting the config keeps the running
        # arrangement; the config's own position still wins.
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        screens = {"DP-1": {"width": 2560, "height": 1440, "dpi": 93.0},
                   "HDMI-A-1": {"width": 1920, "height": 1080, "dpi": 96.0}}
        current = {"DP-1": {"position": "0,0", "width": 2560}, "HDMI-A-1": {"position": "2560,300", "width": 1920}}
        with unittest.mock.patch.object(make_wayfire_config, "connected_screens", return_value=screens), \
                unittest.mock.patch.object(make_wayfire_config, "screen_positions", return_value=current):
            kept = make_wayfire_config.display_sections({})
            placed = make_wayfire_config.display_sections(
                {"display": {"screens": {"HDMI-A-1": {"position": "0,1440"}}}})
            # DP-1 at scale 2 is half as wide, and HDMI-A-1 would stand off by itself.
            rescaled = make_wayfire_config.display_sections({"display": {"screens": {"DP-1": {"scale": 2}}}})
        self.assertIn("position = 2560,300", kept[1])
        self.assertIn("position = 0,1440", placed[1])
        self.assertEqual(1, sum(line.startswith("position") for line in placed[1]))
        self.assertFalse(any(line.startswith("position") for section in rescaled for line in section))

    def test_placed_screens_touch_again_after_a_change_of_size(self):
        # DP-1 at scale 2 is half as wide: HDMI-A-1, placed beside it at its
        # old width, is moved back to its edge instead of standing apart.
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        screens = {"DP-1": {"width": 2560, "height": 1440, "dpi": 93.0},
                   "HDMI-A-1": {"width": 1920, "height": 1080, "dpi": 96.0}}
        placed = {"DP-1": {"position": "0,0"}, "HDMI-A-1": {"position": "2560,0"}}
        with unittest.mock.patch.object(make_wayfire_config, "connected_screens", return_value=screens), \
                unittest.mock.patch.object(make_wayfire_config, "screen_positions", return_value={}):
            same = make_wayfire_config.display_sections({"display": {"screens": placed}})
            placed["DP-1"]["scale"] = 2
            rescaled = make_wayfire_config.display_sections({"display": {"screens": placed}})
        self.assertIn("position = 2560,0", same[1])
        self.assertIn("position = 0,0", rescaled[0])
        self.assertIn("position = 1280,0", rescaled[1])


class TestRefreshDesktops(SessionTestCase):
    def test_an_imported_desktop_is_brought_up_to_date(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import refresh_desktops
        finally:
            del sys.path[:2]
        folder = Path(self.folder.name)
        looks = folder / "looks"
        (looks / "lion").mkdir(parents=True)
        (looks / "lion" / "look.toml").write_text('desktops = ["lion", "lion-dark"]\n')
        (looks / "lion" / "lion.toml").write_text('theme = "lion"\nnew_word = "Zoom"\n')
        (looks / "lion" / "lion-dark.toml").write_text('theme = "lion-dark"\n')
        (looks / "other").mkdir()
        (looks / "other" / "look.toml").write_text('desktops = ["other"]\n')
        (looks / "other" / "other.toml").write_text('theme = "other"\n')
        configs = folder / "configs"
        configs.mkdir()
        # Imported before records were kept, and up to date: one stale, one not.
        (configs / "lion.toml").write_text('theme = "lion"\n')
        (configs / "lion-dark.toml").write_text('theme = "lion-dark"\n')

        self.assertEqual(refresh_desktops.refresh(looks, configs), ["lion"])
        self.assertIn("new_word", (configs / "lion.toml").read_text())
        # Without a record it may have been changed by hand, so it is kept.
        self.assertEqual((configs / "lion.toml.before-update").read_text(), 'theme = "lion"\n')
        # A look never imported is not added.
        self.assertFalse((configs / "other.toml").exists())

        # Next time, a copy as it was installed is replaced without a spare.
        (configs / "lion.toml.before-update").unlink()
        (looks / "lion" / "lion.toml").write_text('theme = "lion"\nnewer_word = "Zoom"\n')
        self.assertEqual(refresh_desktops.refresh(looks, configs), ["lion"])
        self.assertFalse((configs / "lion.toml.before-update").exists())
        self.assertEqual(refresh_desktops.refresh(looks, configs), [])


class TestPanelLogo(unittest.TestCase):
    """The menu bar's logo is Mavernix's own cube, at both densities, lit and plain."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_theme
        self.make_theme = make_theme
        self.images = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_an_import_writes_the_cube(self):
        self.make_theme.copy_panel_logo(self.images)
        from PIL import Image
        for name in ("panel-logo", "panel-logo-highlighted"):
            for suffix, size in (("", 22), ("@2x", 44)):
                with self.subTest(name=name + suffix):
                    written = self.images / f"{name}{suffix}.png"
                    self.assertTrue(written.is_file(), f"{written.name} was not written")
                    self.assertEqual((LOOKS_DIR.parent / "panel-logo" / written.name).read_bytes(), written.read_bytes())
                    with Image.open(written) as picture:
                        self.assertEqual(picture.size, (size, size))

    def test_the_seams_stay_open_for_the_dark_themes_flat_paint(self):
        # the dark theme keeps only the alpha, so the faces must be parted by clear pixels
        self.make_theme.copy_panel_logo(self.images)
        from PIL import Image
        for suffix, seam, faces, rows in (("", [10], [9, 11], range(11, 18)), ("@2x", [21, 22], [20, 23], range(22, 35))):
            written = self.images / f"panel-logo{suffix}.png"
            self.assertTrue(written.is_file(), f"{written.name} was not written")
            with Image.open(written) as picture:
                alpha = picture.getchannel("A")
            for row in rows:
                with self.subTest(density=suffix or "1x", row=row):
                    self.assertEqual([alpha.getpixel((x, row)) for x in seam], [0] * len(seam))
                    self.assertEqual([alpha.getpixel((x, row)) for x in faces], [255] * len(faces))


class TestInstallerPicture(unittest.TestCase):
    """The Theme Installer's disc picture names a file the icon theme really has."""

    OLD = "share/icons/SeaLion/128x128/devices/media-optical.png"

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_dark_theme
        import make_icons
        import make_theme
        import updates
        self.make_dark_theme, self.make_icons, self.make_theme, self.updates = make_dark_theme, make_icons, make_theme, updates
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def light_picture(self):
        import inspect
        line = re.search(r'^drop_well_picture = "([^"]+)"$', inspect.getsource(self.make_theme), re.M)
        self.assertIsNotNone(line, "make_theme writes no drop_well_picture")
        return line.group(1)

    def test_the_light_picture_survives_the_side_bar_drawings(self):
        from PIL import Image
        icons = self.folder / "share" / "icons" / "SeaLion"
        for size in ("22x22", "128x128"):
            (icons / size / "devices").mkdir(parents=True)
            Image.new("RGBA", (8, 8), "#808080").save(icons / size / "devices" / "media-optical.png")
        (icons / "index.theme").write_text("[Icon Theme]\nName=SeaLion\nInherits=hicolor\n")
        self.make_icons.draw_side_bar_names(icons)
        picture = self.folder / self.light_picture()
        self.assertTrue(picture.is_file(), f"{picture.relative_to(self.folder)} is not in the icon theme")

    def test_the_dark_picture_is_in_its_own_icon_folder(self):
        light = "\n".join(["[theme_installer]", f'drop_well_picture = "{self.light_picture()}"',
                           "[icons]", 'theme = "SeaLion"', "[cursors]", 'theme = "SeaLion"'])
        theme = self.make_dark_theme.ThemeText(light)
        self.make_dark_theme.change_icons(theme)
        made = tomllib.loads(theme.text())["theme_installer"]["drop_well_picture"]
        self.assertEqual(made, self.light_picture().replace("/SeaLion/", "/SeaLionDark/"))

    def test_older_themes_get_the_picture_that_is_there(self):
        with open(LOOKS_DIR / "sea-lion" / "updates.toml", "rb") as file:
            updates = tomllib.load(file)["update"]
        light = self.light_picture()
        dark = light.replace("/SeaLion/", "/SeaLionDark/")
        for name, held, wanted in (("sea-lion", self.OLD, light), ("sea-lion-dark", self.OLD, dark),
                                   ("sea-lion", "share/mine.png", "share/mine.png")):
            with self.subTest(theme=name, held=held):
                theme_file = self.folder / name / "theme.toml"
                theme_file.parent.mkdir(exist_ok=True)
                theme_file.write_text(f'[theme]\nname = "x"\nrevision = 45\n\n[theme_installer]\ndrop_well_picture = "{held}"\n')
                self.updates.refresh_theme(theme_file, updates)
                self.assertEqual(tomllib.loads(theme_file.read_text())["theme_installer"]["drop_well_picture"], wanted)


class TestSeaLionUpdates(unittest.TestCase):
    """Sea Lion's updates.toml carries tables to themes imported before they
    existed: the App Store's and the menus' fade. Each is a copy of what an
    import writes, so it must stay the same as make_theme's, and Sea Lion
    Dark's App Store table must have the same keys."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_theme
        self.make_theme = make_theme
        with open(LOOKS_DIR / "sea-lion" / "updates.toml", "rb") as file:
            self.updates = {update["revision"]: update for update in tomllib.load(file)["update"]}

    def test_the_light_table_is_the_imports(self):
        made = tomllib.loads(self.make_theme.APP_STORE_TABLE + self.make_theme.APP_STORE_STAND_INS)
        self.assertEqual(self.updates[2]["themes"], ["sea-lion"])
        self.assertEqual(self.updates[2]["settings"]["app_store"], made["app_store"])

    def test_the_dark_table_has_the_same_keys(self):
        self.assertEqual(self.updates[3]["themes"], ["sea-lion-dark"])
        self.assertEqual(self.updates[3]["settings"]["app_store"].keys(), self.updates[2]["settings"]["app_store"].keys())
        self.assertEqual(self.updates[3]["settings"]["fonts"], self.updates[2]["settings"]["fonts"])

    def test_older_themes_get_the_imports_menu_fade(self):
        made = tomllib.loads(self.make_theme.MENU_CLOSE_TABLE)
        self.assertNotIn("themes", self.updates[5])
        self.assertEqual(self.updates[5]["settings"]["animation.menu_close"], made["animation"]["menu_close"])

    def test_older_themes_get_the_imports_plate_of_layouts(self):
        made = tomllib.loads(self.make_theme.ZONE_PICKER_TABLE)
        fonts = tomllib.loads(self.make_theme.FONTS_TABLE)["fonts"]
        update = self.updates[21]
        self.assertNotIn("themes", update)
        self.assertEqual(update["settings"]["zone_picker"], made["zone_picker"])
        self.assertEqual(update["settings"]["animation.zone_picker"], made["animation"]["zone_picker"])
        self.assertEqual(update["settings"]["fonts"], {"zone_picker": fonts["zone_picker"]})

    def test_older_themes_get_the_imports_side_dock(self):
        made = tomllib.loads(self.make_theme.DOCK_SIDE_TABLES)["dock"]["side"]
        update = self.updates[38]
        self.assertNotIn("themes", update)
        given = {key: value for key, value in made.items() if not isinstance(value, dict)}
        self.assertEqual(update["settings"]["dock.side"], given)
        for table in ("indicator", "separator", "label"):
            with self.subTest(table=table):
                self.assertEqual(update["settings"]["dock.side." + table], made[table])
        shelf = dict(update["settings"]["dock.side.shelf"], fill=self.updates[39]["settings"]["dock.side.shelf"]["fill"])
        self.assertEqual(shelf, made["shelf"])
        self.assertEqual(self.updates[39]["themes"], ["sea-lion"])
        self.assertEqual(self.updates[40]["themes"], ["sea-lion-dark"])
        self.assertEqual(self.updates[40]["settings"]["dock.side.shelf"]["fill"], self.make_theme_dark().DOCK_SIDE_FILL)

    def test_older_themes_get_the_imports_side_icon_shadow(self):
        made = tomllib.loads(self.make_theme.DOCK_SIDE_TABLES)["dock"]["side"]
        update = self.updates[42]
        self.assertNotIn("themes", update)
        self.assertEqual(update["settings"]["dock.side.icon_shadow"], made["icon_shadow"])
        self.assertEqual(made["icon_shadow"], {"color": "#000000", "blur": 3, "drop": 1})

    def make_theme_dark(self):
        import make_dark_theme
        return make_dark_theme

    def test_older_light_themes_get_the_imports_panel_edge(self):
        for start in (["#00000000"], ["#000000"], ["#00000080"]):
            edge = start
            for revision in sorted(self.updates):
                update = self.updates[revision]
                if update.get("themes", ["sea-lion"]) != ["sea-lion"]:
                    continue
                for correction in update.get("corrections", []):
                    if (correction["table"], correction["key"]) == ("panel", "separator") and correction["was"] == edge:
                        edge = correction["now"]
            with self.subTest(start=start):
                self.assertEqual(edge, [self.make_theme.PANEL_EDGE])

    def test_the_line_between_back_and_forward_fades_with_its_window(self):
        from PIL import Image

        self.assertEqual(self.make_theme.CONTROL_PICTURES["toolbar-segments-separator-inactive"],
                         "tbsegments-inactive-regular-separator")
        self.assertIn('back_forward_separator_inactive = { image = "images/controls/toolbar-segments-separator-inactive.png" }',
                      self.make_theme.APP_STORE_PICTURES)
        with tempfile.TemporaryDirectory() as folder:
            controls = Path(folder) / "controls"
            controls.mkdir()
            for name, grey in (("toolbar-segments-separator", 60), ("toolbar-segments-separator-inactive", 200)):
                for suffix, density in (("", 1), ("@2x", 2)):
                    art = Image.new("RGBA", (7 * density, 23 * density), (255, 255, 255, 0))
                    art.paste((grey, grey, grey, 255), (3 * density, 0, 4 * density, 23 * density))
                    art.save(controls / f"{name}{suffix}.png")
            self.make_theme.trim_toolbar_separator(Path(folder))
            for name, grey in (("toolbar-segments-separator", 60), ("toolbar-segments-separator-inactive", 200)):
                with self.subTest(name=name):
                    line = Image.open(controls / f"{name}.png").convert("RGBA")
                    self.assertEqual(line.size, (1, 20))
                    self.assertEqual(line.getpixel((0, 0)), (grey, grey, grey, 255))
                    self.assertEqual(Image.open(controls / f"{name}@2x.png").size, (2, 40))

    def test_older_light_themes_are_offered_rounded_pop_ups(self):
        update = self.updates[49]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertEqual(update["import_brings"], ["Pop-up buttons in programs get Mavericks' rounded left end."])

    def test_a_pop_up_takes_its_rounded_left_end_from_the_label_end_picture(self):
        from PIL import Image

        popups = sorted(name for name in self.make_theme.CONTROL_PICTURES if name.startswith("popup"))
        self.assertEqual(sorted(self.make_theme.POPUP_LABEL_ENDS), popups)
        with tempfile.TemporaryDirectory() as folder:
            artwork, images = Path(folder) / "art", Path(folder) / "images"
            controls = images / "controls"
            for sub, density in (("artfile-1x", 1), ("artfile-2x", 2)):
                (artwork / sub).mkdir(parents=True)
                for number, tags in enumerate(set(self.make_theme.CONTROL_PICTURES.values())):
                    Image.new("RGBA", (29 * density, 25 * density), (0, 0, 200, 255)).save(
                        artwork / sub / f"{number}-{tags}.png")
                for number, tags in enumerate(self.make_theme.POPUP_LABEL_ENDS.values()):
                    end = Image.new("RGBA", (22 * density, 25 * density), (200, 0, 0, 255))
                    end.save(artwork / sub / f"{900 + number}-{tags}.png")
                    Image.new("RGBA", (22 * density, 25 * density), (1, 2, 3, 255)).save(
                        artwork / sub / f"{800 + number}-inset-{tags}.png")
            self.make_theme.copy_control_pictures(artwork, images)
            for name in self.make_theme.POPUP_LABEL_ENDS:
                for suffix, density in (("", 1), ("@2x", 2)):
                    with self.subTest(name=name, density=density):
                        made = Image.open(controls / f"{name}{suffix}.png").convert("RGBA")
                        self.assertEqual(made.size, (29 * density, 25 * density))
                        half = 11 * density
                        self.assertEqual(made.getpixel((half - 1, 0)), (200, 0, 0, 255))
                        self.assertEqual(made.getpixel((half, 24 * density)), (0, 0, 200, 255))

    def test_older_light_themes_get_the_imports_tool_bar_buttons(self):
        made = tomllib.loads("[t]\n" + self.make_theme.TOOL_BUTTON_LOOKS)["t"]
        update = self.updates[45]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertEqual(update["settings"]["controls.tool_button"], made)
        slice_ = [c for c in update["corrections"] if (c["table"], c["key"]) == ("controls.tool_button", "slice")]
        self.assertEqual(slice_, [{"table": "controls.tool_button", "key": "slice", "was": [4, 6, 4, 6],
                                   "now": self.make_theme.CONTROL_TOOL_BUTTON_SLICE}])

    def test_older_themes_are_offered_the_cube_logo(self):
        update = self.updates[43]
        self.assertNotIn("themes", update)
        self.assertEqual(update["import_brings"], ["The menu bar's logo is the Mavernix cube."])

    def test_older_light_themes_get_an_opaque_menu_bar(self):
        self.assertIn(22, self.updates)
        self.assertTrue(hasattr(self.make_theme, "PANEL_OPAQUE_STAND_IN"))
        update = self.updates[22]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertEqual(update["settings"]["panel"]["opaque_background"],
                         {"gradient": self.make_theme.PANEL_OPAQUE_STAND_IN})
        self.assertNotIn("import_brings", update)

    # the clear strip over black reads 244 then 229 to 160, under a solid black line
    def test_older_light_themes_get_the_strip_over_black_and_a_solid_line(self):
        self.assertIn(44, self.updates)
        update = self.updates[44]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertNotIn("import_brings", update)
        fill = {"image": "images/panel-background.png", "under": "#000000"}
        self.assertEqual(tomllib.loads("fill = " + self.make_theme.PANEL_OPAQUE_FILL)["fill"], fill)
        import updates
        for old in ('{ image = "images/panel-background-opaque.png" }', '{ gradient = ["#f9f9f9", "#c3c3c3"] }'):
            with self.subTest(old=old), tempfile.TemporaryDirectory() as folder:
                theme_file = Path(folder) / "sea-lion" / "theme.toml"
                theme_file.parent.mkdir()
                theme_file.write_text('[theme]\nname = "Sea Lion"\nrevision = 43\n\n[panel]\n'
                                      f'opaque_background = {old}\nseparator = ["#00000080"]\n')
                self.assertTrue(updates.refresh_theme(theme_file, [update]))
                panel = tomllib.loads(theme_file.read_text())["panel"]
                self.assertEqual(panel["opaque_background"], fill)
                self.assertEqual(panel["separator"], ["#000000"])

    def test_the_strip_update_leaves_a_users_own_bar_alone(self):
        update = self.updates[44]
        import updates
        with tempfile.TemporaryDirectory() as folder:
            theme_file = Path(folder) / "sea-lion" / "theme.toml"
            theme_file.parent.mkdir()
            theme_file.write_text('[theme]\nname = "Sea Lion"\nrevision = 43\n\n[panel]\n'
                                  'opaque_background = { color = "#e8e8e8" }\nseparator = ["#ff000080"]\n')
            updates.refresh_theme(theme_file, [update])
            panel = tomllib.loads(theme_file.read_text())["panel"]
            self.assertEqual(panel["opaque_background"], {"color": "#e8e8e8"})
            self.assertEqual(panel["separator"], ["#ff000080"])

    def test_older_dark_themes_keep_their_own_bar_when_opaque(self):
        self.assertIn(23, self.updates)
        update = self.updates[23]
        self.assertEqual(update["themes"], ["sea-lion-dark"])
        self.assertEqual(update["settings"]["panel"]["opaque_background"], {"image": "images/panel-background.png"})

    def test_older_themes_get_the_imports_fading_band(self):
        made = tomllib.loads(self.make_theme.DESKTOP_BAND_LINE)["band"]
        self.assertEqual(made["fade_ms"], 200)
        self.assertIn(24, self.updates)
        update = self.updates[24]
        self.assertNotIn("themes", update)
        self.assertNotIn("import_brings", update)
        # the band line of a theme imported on 2026-11-06
        old = 'band = { color = "#ffffff26", border_color = "#ffffff91", border_width = 1 }\n'
        with tempfile.TemporaryDirectory() as folder:
            theme_file = Path(folder) / "sea-lion" / "theme.toml"
            theme_file.parent.mkdir()
            theme_file.write_text('[theme]\nname = "Sea Lion"\nrevision = 19\n\n[desktop.icons]\nicon_size = 64\n' + old)
            import updates
            self.assertTrue(updates.refresh_theme(theme_file, [update]))
            self.assertEqual(tomllib.loads(theme_file.read_text())["desktop"]["icons"]["band"], made)

    def test_older_light_themes_get_the_imports_title_letters(self):
        made = tomllib.loads(self.make_theme.TITLE_LETTERS_LINES)
        # measured on os x 10.9.5: 46 to 77 over white at 140, behind 149 of 255 over 77
        self.assertEqual(made, {"title_gradient": ["#2e2e2e", "#4d4d4d"],
                                "title_gradient_inactive": ["#2e2e2e95", "#4d4d4d95"],
                                "title_shadow_color": "#ffffff8c",
                                "title_shadow_color_inactive": "#ffffff4d"})
        self.assertIn(25, self.updates)
        update = self.updates[25]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertNotIn("import_brings", update)
        self.assertEqual(update["settings"], {"window.titlebar": made})

    def test_older_themes_get_the_imports_icon_glide(self):
        made = tomllib.loads(self.make_theme.DESKTOP_ICON_MOTION_LINES)
        # finder moves desktop icons over 350 ms, eased in and out
        self.assertEqual(made, {"move_ms": 350})
        self.assertIn(29, self.updates)
        update = self.updates[29]
        self.assertNotIn("themes", update)
        self.assertNotIn("import_brings", update)
        self.assertEqual(update["settings"], {"desktop.icons": made})
        import inspect
        self.assertIn("{DESKTOP_ICON_MOTION_LINES}", inspect.getsource(self.make_theme.build_theme_text))

    def test_older_themes_get_the_imports_icon_zoom(self):
        import inspect
        made = tomllib.loads(self.make_theme.ICON_ZOOM_TABLE)
        self.assertEqual(made, {"animation": {"icon_zoom": {"duration_ms": 200}}})
        self.assertIn(31, self.updates)
        launch = tomllib.loads(self.make_theme.DESKTOP_LAUNCH_LINES)
        # finder's ghost of a program's icon grows and fades in about 150 ms
        self.assertEqual(launch, {"launch_ms": 150})
        self.assertEqual(self.updates[31]["settings"], {"animation.icon_zoom": made["animation"]["icon_zoom"],
                                                        "desktop.icons": launch})
        self.assertIn("{DESKTOP_LAUNCH_LINES}", inspect.getsource(self.make_theme.build_theme_text))
        self.assertNotIn("themes", self.updates[31])
        self.assertIn("{ICON_ZOOM_TABLE}", inspect.getsource(self.make_theme.build_theme_text))

    def test_older_themes_get_two_line_desktop_names(self):
        import inspect
        import re
        line = re.search(r"^name = \{\{ color = .*picked_background.*$", inspect.getsource(self.make_theme), re.M).group(0)
        made = tomllib.loads(line.replace("{{", "{").replace("}}", "}"))["name"]
        # finder's names take 2 lines of ceil(12.64 zeros) at grid spacing 54, 101 px in bold lucida 12
        self.assertEqual((made["lines"], made["most_width"]), (2, 101))
        self.assertIn(32, self.updates)
        correction = self.updates[32]["corrections"][0]
        self.assertEqual((correction["table"], correction["key"], correction["now"]), ("desktop.icons", "name", made))
        with tempfile.TemporaryDirectory() as folder:
            theme_file = Path(folder) / "sea-lion" / "theme.toml"
            theme_file.parent.mkdir()
            theme_file.write_text('[theme]\nname = "Sea Lion"\nrevision = 31\n\n[desktop.icons]\nname = '
                                  + self.inline(correction["was"]) + "\n")
            import updates
            self.assertTrue(updates.refresh_theme(theme_file, [self.updates[32]]))
            self.assertEqual(tomllib.loads(theme_file.read_text())["desktop"]["icons"]["name"], made)

    def test_older_themes_get_the_imports_drag_picture(self):
        import inspect
        made = tomllib.loads(self.make_theme.DESKTOP_DRAG_LINES)
        # measured on 10.9.5: page white 227 over the wallpaper, the slide back 283 ms, a 20 px badge
        self.assertEqual((made["drag_opacity"], made["slide_back_ms"], made["drag_badge"]["size"]), (0.85, 280, 20))
        self.assertIn(33, self.updates)
        self.assertEqual(self.updates[33]["settings"], {"desktop.icons": made})
        self.assertNotIn("themes", self.updates[33])
        self.assertIn("{DESKTOP_DRAG_LINES}", inspect.getsource(self.make_theme.build_theme_text))

    def test_older_themes_get_spring_loaded_folders(self):
        import inspect
        made = tomllib.loads(self.make_theme.DESKTOP_SPRING_LINES)
        # filmed on 10.9.5: the first blink 670 ms after arrival, then 83 ms apart
        self.assertEqual(made, {"spring_ms": 670, "spring_blink_ms": 83})
        self.assertEqual(self.updates[34]["settings"], {"desktop.icons": made})
        self.assertIn("{DESKTOP_SPRING_LINES}", inspect.getsource(self.make_theme.build_theme_text))

    def test_links_get_the_alias_badge_after_a_new_import(self):
        import inspect
        made = tomllib.loads(self.make_theme.DESKTOP_LINK_LINE)
        self.assertEqual(made, {"link_emblem": {"icon": "emblem-alias-badge", "share": 1}})
        self.assertEqual(self.updates[35]["settings"], {"desktop.icons": made})
        # the badge is a new file from the installer, so only an import brings it
        self.assertTrue(self.updates[35]["import_brings"])
        self.assertIn("{DESKTOP_LINK_LINE}", inspect.getsource(self.make_theme.build_theme_text))

    @staticmethod
    def inline(value):
        if isinstance(value, dict):
            return "{ " + ", ".join(f"{key} = {TestSeaLionUpdates.inline(item)}" for key, item in value.items()) + " }"
        return '"' + value + '"' if isinstance(value, str) else str(value)

    def test_moving_files_to_the_trash_sounds_as_finder_does(self):
        import make_sounds
        # finder's move to trash task plays system sound 0x10, drag to trash.aif
        self.assertTrue(make_sounds.EVENT_SOUNDS["file-trash"].endswith("/dock/drag to trash.aif"))
        self.assertIn(30, self.updates)
        self.assertEqual(len(self.updates[30]["import_brings"]), 1)
        self.assertNotIn("settings", self.updates[30])

    def test_titles_are_built_as_os_x_builds_its_letters_in_both_looks(self):
        made = tomllib.loads(self.make_theme.TITLE_SMOOTHING_LINES)
        self.assertEqual(made, {"title_smoothing": "subpixel"})
        self.assertIn(27, self.updates)
        update = self.updates[27]
        self.assertEqual(update["themes"], ["sea-lion", "sea-lion-dark"])
        self.assertNotIn("import_brings", update)
        self.assertEqual(update["settings"], {"window.titlebar": made})

    def test_the_dark_generator_keeps_its_letters_one_colour(self):
        import make_dark_theme

        class Prokit:
            def colour(self, name):
                return "#d0d0d0ff"
        light = "\n".join(["[window.titlebar]",
                           'background = { gradient = ["#e8e8e8", "#d1d1d1"], positions = [0, 1] }',
                           'background_inactive = { gradient = ["#f8f8f8", "#eeeeee"] }',
                           'background_joined = { gradient = ["#e8e8e8", "#d1d1d1"], positions = [0, 1] }',
                           'background_joined_inactive = { gradient = ["#f8f8f8", "#eeeeee"], positions = [0, 1] }',
                           'separator = ["#000000"]', 'separator_inactive = ["#000000"]',
                           'highlight = ["#ffffff4d"]', 'highlight_inactive = ["#ffffff4d"]',
                           'title_color = "#000000"', 'title_color_inactive = "#000000a1"',
                           self.make_theme.TITLE_LETTERS_LINES.rstrip("\n"),
                           self.make_theme.TITLE_SMOOTHING_LINES.rstrip("\n")])
        theme = make_dark_theme.ThemeText(light)
        make_dark_theme.change_window(theme, Prokit())
        bar = tomllib.loads(theme.text())["window"]["titlebar"]
        self.assertEqual(bar["title_color"], "#d0d0d0ff")
        self.assertEqual([key for key in bar if key.startswith(("title_gradient", "title_shadow"))], [])
        self.assertEqual(bar["title_smoothing"], "subpixel")

    def test_the_dark_generator_keeps_its_own_tool_bar_buttons(self):
        import make_dark_theme

        class Colours(dict):
            def __missing__(self, number):
                return {"hex": "#808080", "alpha": 1.0}

        class Prokit:
            def colour(self, name):
                return "#202020ff"
        light = self.make_theme.build_theme_text(Colours(), (16, 16), {}, {}, [])
        self.assertIn("label", tomllib.loads(light)["controls"]["tool_button"])
        theme = make_dark_theme.ThemeText(light)
        make_dark_theme.change_controls(theme, Prokit())
        buttons = tomllib.loads(theme.text())["controls"]["tool_button"]
        self.assertEqual(sorted(buttons), ["disabled", "normal", "pressed", "slice"])

    def test_control_labels_are_built_as_titles_are_in_the_light_look(self):
        made = tomllib.loads(self.make_theme.CONTROL_LABEL_LINES)
        self.assertEqual(made, {"label_smoothing": "subpixel", "disabled_text_color": "#808080"})
        tabs = tomllib.loads(self.make_theme.TAB_LABEL_LINES)
        self.assertEqual(tabs, {"selected_text_shadow": "#0000004d", "selected_text_grown": False})
        self.assertIn(57, self.updates)
        update = self.updates[57]
        self.assertEqual(update["themes"], ["sea-lion"])
        self.assertNotIn("import_brings", update)
        self.assertEqual(update["settings"], {"controls": made, "controls.tabs": tabs})

        class Colours(dict):
            def __missing__(self, number):
                return {"hex": "#808080", "alpha": 1.0}
        controls = tomllib.loads(self.make_theme.build_theme_text(Colours(), (16, 16), {}, {}, []))["controls"]
        self.assertEqual({key: controls[key] for key in made}, made)
        self.assertEqual({key: controls["tabs"][key] for key in tabs}, tabs)

    @staticmethod
    def as_an_update_names_them(creative_apps):
        shared = {key: value for key, value in creative_apps.items() if key != "apps"}
        return {"creative_apps": shared} | {f"creative_apps.apps.{app}": own for app, own in creative_apps["apps"].items()}

    def light_theme_text(self):
        class Colours(dict):
            def __missing__(self, number):
                return {"hex": "#808080", "alpha": 1.0}
        return self.make_theme.build_theme_text(Colours(), (16, 16), {}, {}, [])

    def test_the_craft_apps_look_like_the_programs_they_stand_in_for(self):
        made = tomllib.loads(self.light_theme_text())["creative_apps"]
        apps = made["apps"]
        self.assertEqual((made["canvas_color"], made["selected_color"]), ("#929292", "#3875d7"))
        self.assertEqual((apps["filmcraft"]["window_color"], apps["filmcraft"]["text_color"]), ("#505050", "#ffffff"))
        self.assertEqual((apps["wordcraft"]["canvas_color"], apps["gridcraft"]["canvas_color"]), ("#bac0c7", "#d2d2d2"))
        self.assertEqual((apps["effectcraft"], apps["designcraft"]), (apps["filmcraft"], apps["wordcraft"]))
        update = self.updates[58]
        self.assertEqual((update["themes"], "import_brings" in update), (["sea-lion"], False))
        self.assertEqual(update["settings"], self.as_an_update_names_them(made))

    def test_the_dark_look_keeps_only_the_video_apps_apart(self):
        import inspect

        import make_dark_theme
        theme = make_dark_theme.ThemeText(self.light_theme_text())
        make_dark_theme.change_creative_apps(theme)
        made = tomllib.loads(theme.text())["creative_apps"]
        self.assertEqual(set(made["apps"]), {"filmcraft", "effectcraft"})
        self.assertEqual(made["apps"], {app: tomllib.loads(self.light_theme_text())["creative_apps"]["apps"][app] for app in made["apps"]})
        self.assertEqual((made["accent_color"], "canvas_color" in made), ("#3c7dd6", False))
        self.assertIn("change_creative_apps(theme)", inspect.getsource(make_dark_theme.build).split("theme.text()")[0])
        update = self.updates[59]
        self.assertEqual((update["themes"], "import_brings" in update), (["sea-lion-dark"], False))
        self.assertEqual(update["settings"], self.as_an_update_names_them(made))

    def test_every_colour_set_for_the_craft_apps_is_one_they_get(self):
        sys.path.insert(0, str(SESSION_SOURCE_DIR))
        self.addCleanup(sys.path.remove, str(SESSION_SOURCE_DIR))
        import craft_theme
        for revision in (58, 59):
            for table, own in self.updates[revision]["settings"].items():
                with self.subTest(revision=revision, table=table):
                    self.assertEqual(craft_theme.own_parts(own), own)

    def test_the_dark_generator_leaves_control_labels_to_the_toolkit(self):
        import make_dark_theme

        class Colours(dict):
            def __missing__(self, number):
                return {"hex": "#808080", "alpha": 1.0}

        class Prokit:
            def colour(self, name):
                return "#202020ff"
        theme = make_dark_theme.ThemeText(self.make_theme.build_theme_text(Colours(), (16, 16), {}, {}, []))
        make_dark_theme.change_controls(theme, Prokit())
        controls = tomllib.loads(theme.text())["controls"]
        light_only = ["label_smoothing", "disabled_text_color"]
        self.assertEqual([key for key in light_only if key in controls], [])
        self.assertEqual([key for key in ("selected_text_shadow", "selected_text_grown") if key in controls["tabs"]], [])

    def test_the_dark_generator_keeps_its_own_bar_when_opaque(self):
        import make_dark_theme
        self.assertTrue(hasattr(self.make_theme, "PANEL_OPAQUE_FILL"))

        class Prokit:
            def colour(self, name):
                return "#202020ff"
        light = "\n".join(["[panel]", 'background = { image = "images/panel-background.png" }',
                           f'opaque_background = {self.make_theme.PANEL_OPAQUE_FILL}',
                           'separator = ["#000000"]','highlight = ["#ffffff"]', 'text_color = "#000000"',
                           'title_highlight_text_color = "#ffffff"'])
        theme = make_dark_theme.ThemeText(light)
        make_dark_theme.change_panel(theme, Prokit())
        panel = tomllib.loads(theme.text())["panel"]
        self.assertEqual(panel["opaque_background"], panel["background"])

    def test_the_opaque_stand_in_runs_light_to_dark_and_lets_nothing_through(self):
        self.assertTrue(hasattr(self.make_theme, "PANEL_OPAQUE_STAND_IN"))
        stops = self.make_theme.PANEL_OPAQUE_STAND_IN
        self.assertEqual(len(stops), 2)
        greys = [int(stop[1:3], 16) for stop in stops]
        for stop in stops:
            self.assertRegex(stop, r"^#([0-9a-f]{2})\1\1$")
        self.assertGreater(greys[0], greys[1])

    # read 0 under both bars on os x 10.9.5, the user's slider softens it
    def test_the_panel_edge_is_solid_black(self):
        self.assertEqual(self.make_theme.PANEL_EDGE, "#000000")


class TestSeaLionFonts(unittest.TestCase):
    """Sizes Mavericks 10.9.5 itself uses, as its Dock, Finder and AppKit set them."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import installer_image
        import make_theme
        self.installer_image = installer_image
        self.make_theme = make_theme
        self.fonts = tomllib.loads(make_theme.FONTS_TABLE)["fonts"]
        with open(LOOKS_DIR / "sea-lion" / "updates.toml", "rb") as file:
            self.updates = {update["revision"]: update for update in tomllib.load(file)["update"]}

    def face(self, name):
        self.assertIn(name, self.fonts)
        font = self.fonts[name]
        return font["family"], font["size"], font.get("bold", False)

    def test_overlay_labels_have_the_docks_sizes(self):
        ui = self.make_theme.TITLE_FONT_FAMILY
        self.assertEqual(self.face("lock_name"), (ui, 13, False))
        self.assertEqual(self.face("app_grid_label"), (ui, 12, True))
        self.assertEqual(self.face("window_overview_label"), (ui, 12, True))
        self.assertEqual(self.face("program_switcher"), (ui, 14, True))
        self.assertEqual(self.face("dock_label"), (ui, 14, True))

    def test_programs_get_the_tooltip_document_and_fixed_pitch_faces(self):
        self.assertEqual(self.face("tooltip"), (self.make_theme.TITLE_FONT_FAMILY, 11, False))
        self.assertEqual(self.face("document"), ("Helvetica", 12, False))
        self.assertEqual(self.face("monospace"), ("Menlo", 11, False))

    def test_every_named_face_comes_with_the_theme(self):
        taken = self.installer_image.needed_files(LOOKS_DIR / "sea-lion")["Essentials"]
        self.assertTrue(hasattr(self.make_theme, "TYPEFACE_FILES"))
        for path in self.make_theme.TYPEFACE_FILES:
            with self.subTest(path=path):
                self.assertIn(path, taken)
        self.assertIn("System/Library/Fonts/Menlo.ttc", self.make_theme.TYPEFACE_FILES)
        # calendar draws its views and its dock date in helvetica neue
        self.assertIn("System/Library/Fonts/HelveticaNeue.dfont", self.make_theme.TYPEFACE_FILES)

    def test_older_themes_get_the_new_sizes(self):
        self.assertIn(19, self.updates)
        update = self.updates[19]
        corrected = {}
        for correction in update["corrections"]:
            self.assertEqual(correction["table"], "fonts")
            corrected[correction["key"]] = correction
        self.assertEqual(set(corrected), {"lock_name", "app_grid_label", "window_overview_label", "program_switcher"})
        for key, correction in corrected.items():
            with self.subTest(key=key):
                self.assertEqual(correction["now"], self.fonts[key])
                self.assertNotEqual(correction["was"], self.fonts[key])
        self.assertEqual(update["settings"]["fonts"], {key: self.fonts[key] for key in ("tooltip", "document")})
        # menlo is only in themes imported after it, so only an import can name it
        self.assertTrue(any("Menlo" in line for line in update["import_brings"]))


class TestSeaLionMusic(unittest.TestCase):
    """Bandstand's [music] table names pictures make_music_pictures cuts from
    iTunes' resource files, which the import must take from the installer;
    Sea Lion Dark writes ProKit's under the same names."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import installer_image
        import make_dark_theme
        import make_theme
        self.installer_image = installer_image
        self.make_dark_theme = make_dark_theme
        self.make_theme = make_theme

    def pictures_named(self, table):
        names = set()
        for value in table.values():
            if isinstance(value, dict):
                names |= self.pictures_named(value)
            elif isinstance(value, str) and value.startswith("images/music/"):
                names.add(value.removeprefix("images/music/").removesuffix(".png"))
        return names

    def test_every_named_picture_is_cut(self):
        music = tomllib.loads(self.make_theme.MUSIC_TABLE)["music"]
        self.assertLessEqual(self.pictures_named(music), set(self.make_theme.MUSIC_PICTURES))

    def test_itunes_files_are_taken_and_read_by_position(self):
        taken = self.installer_image.needed_files(LOOKS_DIR / "sea-lion")["Essentials"]
        for name in self.make_theme.ITUNES_NORMAL_FILES + self.make_theme.ITUNES_DOUBLE_FILES:
            path = f"{self.make_theme.ITUNES_RESOURCES}/{name}.rsrc"
            with self.subTest(path=path):
                self.assertIn(path, taken)
                self.assertIn(path, self.installer_image.DECODED_BY_POSITION)

    def test_the_dark_pictures_have_light_names(self):
        dark = self.make_dark_theme
        written = {name + suffix for name in dark.MUSIC_GLYPHS for suffix in dark.MUSIC_GLYPH_STATES}
        written |= set(dark.MUSIC_PICTURES) - set(dark.MUSIC_DARK_ONLY)
        # the -inactive glyphs are the dark theme's own addition
        self.assertLessEqual({name for name in written if not name.endswith("-inactive")},
                             set(self.make_theme.MUSIC_PICTURES))


class TestSeaLionIcons(unittest.TestCase):
    """make_icons.py reads only what the import takes from the installer, so
    every icon it names must be in needed-files.txt."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import installer_image
        import make_icons
        self.make_icons = make_icons
        self.taken = {path for files in installer_image.needed_files(LOOKS_DIR / "sea-lion").values()
                      for path in files}

    def test_every_toolbar_picture_read_from_a_file_is_taken(self):
        icons = self.make_icons
        files = [source for source in [*icons.ACTION_TEMPLATES.values(), *icons.ACTION_PICTURES.values()]
                 if isinstance(source, str)]
        self.assertTrue(any(source.endswith(".pdf") for source in files))
        for source in files:
            with self.subTest(source=source):
                self.assertIn(source, self.taken)

    def test_every_source_is_taken(self):
        icons = self.make_icons
        sources = [source for _, source in [*icons.ICONS.values(), *icons.SIDE_BAR_ICONS.values()]]
        for source in sources + icons.BUNDLES:
            with self.subTest(source=source):
                if source.endswith(".icns"):
                    self.assertIn(source if "/" in source else f"{icons.SYSTEM_ICONS}/{source}", self.taken)
                else:
                    # The icon's file name is in the Info.plist, which only the installer has.
                    self.assertIn(f"{source}/Contents/Info.plist", self.taken)
                    resources = f"{source}/Contents/Resources/"
                    self.assertTrue(any(path.startswith(resources) and path.endswith(".icns") for path in self.taken))

    def test_links_get_finders_alias_badge_under_a_name_of_their_own(self):
        icons = self.make_icons
        # kde draws emblem-symbolic-link small in a corner, the badge lies over the whole icon
        self.assertEqual(icons.ICONS["emblem-alias-badge"], ("emblems", "AliasBadgeIcon.icns"))
        self.assertNotIn("emblem-symbolic-link", icons.ICONS)
        self.assertIn("[64x64/emblems]\nSize=64\nContext=Emblems", icons.index_text({(64, 1): {"emblems"}}))

    def test_torrent_art_replaces_fallback_without_changing_generic_document(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            for size in self.make_icons.SIZES:
                target = theme / f"{size}x{size}" / "mimetypes"
                target.mkdir(parents=True)
                (target / "text-x-generic.png").write_bytes(b"generic")
                (target / "application-x-bittorrent.png").symlink_to("text-x-generic.png")
            self.make_icons.write_file_icons(theme)
            self.make_icons.write_file_icons(theme)
            from PIL import Image
            for size in self.make_icons.SIZES:
                target = theme / f"{size}x{size}" / "mimetypes"
                picture = target / "application-x-bittorrent.png"
                self.assertFalse(picture.is_symlink())
                with Image.open(picture) as icon:
                    self.assertEqual(icon.size, (size, size))
                    self.assertEqual(icon.mode, "RGBA")
                self.assertEqual((target / "text-x-generic.png").read_bytes(), b"generic")

    def test_cartridge_art_replaces_the_program_link_of_rom_files(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            for size in self.make_icons.SIZES:
                target = theme / f"{size}x{size}" / "mimetypes"
                target.mkdir(parents=True)
                (target / "application-x-executable.png").write_bytes(b"program")
                (target / "application-x-n64-rom.png").symlink_to("application-x-executable.png")
            self.make_icons.write_file_icons(theme)
            from PIL import Image
            for size in self.make_icons.SIZES:
                target = theme / f"{size}x{size}" / "mimetypes"
                picture = target / "application-x-n64-rom.png"
                self.assertFalse(picture.is_symlink())
                with Image.open(picture) as icon:
                    self.assertEqual((icon.size, icon.mode), ((size, size), "RGBA"))
                self.assertEqual((target / "application-x-executable.png").read_bytes(), b"program")

    def file_type_icons(self, types, subclasses="", generic_icons="", icons="", program_icons=()):
        database = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, database)
        (database / "types").write_text("".join(f"{name}\n" for name in types))
        (database / "subclasses").write_text(subclasses)
        (database / "generic-icons").write_text(generic_icons)
        (database / "icons").write_text(icons)
        return self.make_icons.file_type_icons(database, set(program_icons))

    def test_a_type_mavericks_never_drew_gets_the_plain_document(self):
        word = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        found = self.file_type_icons(
            [word, "application/x-unheard-of"],
            subclasses=f"{word} application/zip\n",
            generic_icons=f"{word}:x-office-document\n")
        # being a zip file inside must not make it look like an archive
        self.assertEqual(found, {
            "application-vnd.openxmlformats-officedocument.wordprocessingml.document": "text-x-generic",
            "application-x-unheard-of": "text-x-generic",
        })

    def test_office_text_is_still_text(self):
        # textedit claims all of public.text, spreadsheets and markup too
        found = self.file_type_icons(
            ["text/markdown", "text/csv", "application/x-lyx"],
            subclasses="text/markdown text/plain\ntext/csv text/plain\napplication/x-lyx text/plain\n",
            generic_icons="text/markdown:x-office-document\ntext/csv:x-office-spreadsheet\n"
                          "application/x-lyx:x-office-document\n")
        self.assertEqual(found, {name: "text-plain" for name in ("text-markdown", "text-csv", "application-x-lyx")})

    def test_text_gets_textedits_document_however_it_is_reached(self):
        found = self.file_type_icons(
            ["text/x-python", "text/x-cython", "application/toml", "application/json", "application/x-subtitle"],
            subclasses="text/x-python application/x-executable\ntext/x-python text/x-cython\n"
                       "application/toml text/plain\napplication/x-subtitle text/plain\n",
            generic_icons="application/toml:text-x-generic\napplication/json:text-x-script\n")
        self.assertEqual(found, {name: "text-plain" for name in (
            "text-x-python", "text-x-cython", "application-toml", "application-json", "application-x-subtitle")})

    def test_a_family_takes_its_generic_icon(self):
        found = self.file_type_icons(
            ["application/vnd.efi.iso", "application/vnd.appimage", "application/x-zstd-compressed-tar",
             "font/ttf2", "image/webp", "audio/flac", "video/matroska"],
            generic_icons="application/vnd.efi.iso:media-optical\napplication/vnd.appimage:application-x-executable\n"
                          "application/x-zstd-compressed-tar:package-x-generic\nfont/ttf2:font-x-generic\n")
        self.assertEqual(found, {
            "application-vnd.efi.iso": "application-x-cd-image",
            "application-vnd.appimage": "application-x-executable",
            "application-x-zstd-compressed-tar": "package-x-generic",
            "font-ttf2": "font-x-generic",
            "image-webp": "image-x-generic",
            "audio-flac": "audio-x-generic",
            "video-matroska": "video-x-generic",
        })

    def test_every_target_is_an_icon_of_the_theme(self):
        targets = {*self.make_icons.GENERIC_FILE_ICONS.values(), *self.make_icons.MEDIA_FILE_ICONS.values(),
                   self.make_icons.TEXT_FILE_ICON, self.make_icons.ANY_FILE_ICON}
        for target in targets:
            with self.subTest(target=target):
                self.assertEqual(self.make_icons.ICONS[target][0], "mimetypes")

    def test_an_icon_the_theme_or_a_program_has_stays(self):
        found = self.file_type_icons(
            ["application/pdf", "application/vnd.oasis.opendocument.text", "application/x-lutris",
             "application/x-vectorcraft", "inode/mount-point", "x-content/video-dvd"],
            icons="application/x-vectorcraft:ai.storyteller.vectorcraft\n",
            program_icons=["application-x-lutris"])
        self.assertEqual(found, {"application-vnd.oasis.opendocument.text": "text-x-generic"})

    def test_the_links_stand_beside_their_target_in_every_size(self):
        theme = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, theme)
        for folder in ("16x16", "64x64"):
            (theme / folder / "mimetypes").mkdir(parents=True)
            (theme / folder / "mimetypes" / "text-plain.png").write_bytes(b"picture")
        (theme / "32x32" / "mimetypes").mkdir(parents=True)

        self.make_icons.write_file_type_links(theme, {"text-x-python": "text-plain"})

        for folder in ("16x16", "64x64"):
            link = theme / folder / "mimetypes" / "text-x-python.png"
            self.assertEqual(os.readlink(link), "text-plain.png")
            self.assertEqual(link.read_bytes(), b"picture")
        self.assertFalse(os.path.lexists(theme / "32x32" / "mimetypes" / "text-x-python.png"))

    def test_office_art_becomes_a_program_icon_at_every_size(self):
        from PIL import Image
        programs = ("writer", "calc", "impress", "draw", "math", "base", "startcenter")
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            written = self.make_icons.write_program_art(theme)
            self.assertEqual(written, {(size, 1) for size in self.make_icons.SIZES})
            seen = set()
            for name in programs:
                for size in self.make_icons.SIZES:
                    picture = theme / f"{size}x{size}" / "apps" / f"libreoffice-{name}.png"
                    self.assertTrue(picture.is_file(), picture)
                    with self.subTest(picture=picture.name, size=size), Image.open(picture) as icon:
                        self.assertEqual((icon.size, icon.mode), ((size, size), "RGBA"))
                        drawn = sum(icon.getchannel("A").histogram()[129:])
                        self.assertGreater(drawn, size * size // 5)
                    seen.add(picture.read_bytes())
            self.assertEqual(len(seen), len(programs) * len(self.make_icons.SIZES))


class TestRestoredInstaller(unittest.TestCase):
    """A disk image of a restored installer volume: the base system itself, its
    packages in System/Installation/Packages, and a partition map that may
    claim free space past the end of the file."""

    VOLUME = "OS X Base System/"
    PACKAGES = ["BaseSystemBinaries", "Essentials", "AdditionalEssentials", "MediaFiles"]

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import import_theme
        import installer_image
        self.import_theme = import_theme
        self.installer_image = installer_image
        bin_dir = self.folder / "bin"
        bin_dir.mkdir()
        seven_zip = bin_dir / "7z"
        seven_zip.write_text('#!/bin/sh\ncat "$FAKE_LISTING"\nexit "$FAKE_STATUS"\n')
        seven_zip.chmod(0o755)
        patcher = unittest.mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{os.environ['PATH']}",
                                                        "FAKE_LISTING": str(self.folder / "listing"),
                                                        "FAKE_STATUS": "0"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def image(self, partitions, size):
        """An Apple partition map of (type, start, end) in bytes, padded to size."""
        block = 512
        data = bytearray(size)
        struct.pack_into(">2sH", data, 0, b"ER", block)
        for number, (kind, start, end) in enumerate(partitions, start=1):
            struct.pack_into(">2s2xIII", data, block * number, b"PM", len(partitions), start // block,
                             (end - start) // block)
            data[block * number + 48:block * number + 48 + len(kind)] = kind.encode()
        path = self.folder / "installer.iso"
        path.write_bytes(data)
        return path

    def listing(self, paths, status):
        (self.folder / "listing").write_text("".join(f"Path = {path}\nSize = 7\n\n" for path in paths))
        os.environ["FAKE_STATUS"] = str(status)

    def restored_paths(self):
        return [self.VOLUME + "System/Library/CoreServices/SystemVersion.plist"] + [
            f"{self.VOLUME}System/Installation/Packages/{name}.pkg" for name in self.PACKAGES]

    def test_a_cut_off_end_of_free_space_is_read(self):
        image = self.image([("Apple_partition_map", 512, 4096), ("Apple_HFS", 4096, 16384),
                            ("Apple_Free", 16384, 18432)], 16384)
        self.listing(self.restored_paths(), 2)
        self.assertEqual(len(self.installer_image.list_archive(image)), 5)

    def test_a_cut_off_volume_is_refused(self):
        image = self.image([("Apple_partition_map", 512, 4096), ("Apple_HFS", 4096, 18432)], 16384)
        self.listing(self.restored_paths(), 2)
        with self.assertRaises(self.installer_image.InstallerProblem):
            self.installer_image.list_archive(image)

    def test_other_failures_are_refused(self):
        not_apm = self.folder / "other.iso"
        not_apm.write_bytes(bytes(16384))
        self.listing(self.restored_paths(), 2)
        with self.assertRaises(self.installer_image.InstallerProblem):
            self.installer_image.list_archive(not_apm)
        unsigned = self.image([("Apple_partition_map", 512, 4096), ("Apple_HFS", 4096, 16384),
                               ("Apple_Free", 16384, 18432)], 16384)
        unsigned.write_bytes(b"XX" + unsigned.read_bytes()[2:])
        with self.assertRaises(self.installer_image.InstallerProblem):
            self.installer_image.list_archive(unsigned)
        image = self.image([("Apple_partition_map", 512, 4096), ("Apple_HFS", 4096, 16384),
                            ("Apple_Free", 16384, 18432)], 16384)
        self.listing(self.restored_paths(), 1)
        with self.assertRaises(self.installer_image.InstallerProblem):
            self.installer_image.list_archive(image)

    def test_a_restored_volume_is_its_own_base_system(self):
        members = [self.installer_image.Member(path, 7) for path in self.restored_paths()]
        image = self.folder / "installer.iso"
        image.write_bytes(b"image")
        archive, parts = self.installer_image.find_installer(image, self.folder, unittest.mock.Mock(),
                                                             lambda path: members)
        self.assertEqual(archive, image)
        self.assertEqual(parts["BaseSystem"].path, self.installer_image.WHOLE_IMAGE)
        self.assertEqual(parts["Essentials"].path, f"{self.VOLUME}System/Installation/Packages/Essentials.pkg")
        without_system = members[1:]
        with self.assertRaises(self.installer_image.InstallerProblem):
            self.installer_image.find_installer(image, self.folder, unittest.mock.Mock(),
                                                lambda path: without_system)

    def test_the_theme_installer_knows_a_restored_volume(self):
        image = self.folder / "installer.iso"
        image.write_bytes(b"image")
        listed = [self.installer_image.Member(path, 7) for path in self.restored_paths()]
        self.assertEqual(self.import_theme.identify(image, lambda path: listed), "sea-lion")
        looks = {"other": {"recognise": ["Other.dmg"], "wrapped_in": "Other.dmg"}}
        with unittest.mock.patch.object(self.import_theme, "read_looks", lambda: looks):
            with self.assertRaises(self.installer_image.InstallerProblem):
                self.import_theme.identify(image, lambda path: listed)

    def test_unpacking_a_restored_volume_keeps_the_image(self):
        image = self.folder / "installer.iso"
        image.write_bytes(b"image")
        members = [self.installer_image.Member(path, 7) for path in self.restored_paths()]
        _, parts = self.installer_image.find_installer(image, self.folder, unittest.mock.Mock(), lambda path: members)
        copied_names = []

        def copy_members(archive, wanted, destination, report):
            copied_names.extend(member.path for member in wanted)
            destination.mkdir(parents=True, exist_ok=True)
            copies = {}
            for member in wanted:
                copies[member.path] = destination / Path(member.path).name
                copies[member.path].write_bytes(b"part")
            return copies

        base_system_from = []
        with unittest.mock.patch.object(self.installer_image, "copy_members", copy_members), \
                unittest.mock.patch.object(self.installer_image, "take_files_from_base_system",
                                           lambda part, paths, root, report: base_system_from.append(part)), \
                unittest.mock.patch.object(self.installer_image, "take_files_from_package",
                                           lambda part, paths, root, report: None), \
                unittest.mock.patch.object(self.import_theme, "check_space", lambda *arguments: None):
            self.import_theme.unpack(image, parts, self.folder / "work", LOOKS_DIR / "sea-lion",
                                     unittest.mock.Mock(), check=False)
        self.assertTrue(image.is_file())
        self.assertEqual(image.read_bytes(), b"image")
        self.assertEqual(base_system_from, [image])
        self.assertNotIn(self.installer_image.WHOLE_IMAGE, copied_names)


class TestTypefaceWidths(unittest.TestCase):
    """Apple's Lucida Grande has a negative average width, which leaves
    Chrome's find box with no room to type in."""

    def setUp(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_theme
        self.make_theme = make_theme
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def face(self, base, average, advances):
        tables = {b"OS/2": struct.pack(">Hh", 2, average) + b"\1\2\3",
                  b"hhea": bytes(34) + struct.pack(">H", len(advances)),
                  b"hmtx": b"".join(struct.pack(">HH", width, 0) for width in advances)}
        records, body = b"", b""
        offset = base + 12 + 16 * len(tables)
        for tag, table in tables.items():
            records += tag + struct.pack(">LLL", 0, offset + len(body), len(table))
            body += table + bytes(-len(table) % 4)
        return b"\0\1\0\0" + struct.pack(">HHHH", len(tables), 0, 0, 0) + records + body

    def collection(self, *faces):
        start = 12 + 4 * len(faces)
        built, bases = b"", []
        for average, advances in faces:
            bases.append(start + len(built))
            built += self.face(bases[-1], average, advances)
        path = self.folder / "faces.ttc"
        path.write_bytes(b"ttcf\0\1\0\0" + struct.pack(f">L{len(faces)}L", len(faces), *bases) + built)
        return path

    def averages(self, path):
        data = path.read_bytes()
        count = struct.unpack_from(">L", data, 8)[0]
        found = []
        for base in struct.unpack_from(f">{count}L", data, 12):
            tag_at = data.index(b"OS/2", base)
            table_at = struct.unpack_from(">L", data, tag_at + 8)[0]
            found.append(struct.unpack_from(">h", data, table_at + 2)[0])
        return found

    def test_a_negative_average_becomes_the_mean_of_the_real_advances(self):
        path = self.collection((-1003, [1000, 0, 2000, 3000]), (-7, [600, 600]))
        self.make_theme.mend_average_widths(path)
        self.assertEqual(self.averages(path), [2000, 600])

    def test_a_sound_average_stays(self):
        path = self.collection((900, [1000, 2000]))
        self.make_theme.mend_average_widths(path)
        self.assertEqual(self.averages(path), [900])

    def test_the_table_checksum_follows_the_new_value(self):
        path = self.collection((-1003, [1000, 2000]))
        self.make_theme.mend_average_widths(path)
        data = path.read_bytes()
        tag_at = data.index(b"OS/2", 16)
        checksum, table_at, length = struct.unpack_from(">LLL", data, tag_at + 4)
        padded = data[table_at:table_at + length].ljust((length + 3) // 4 * 4, b"\0")
        self.assertEqual(checksum, sum(struct.unpack(f">{len(padded) // 4}L", padded)) & 0xffffffff)

    def test_faces_sharing_a_table_all_get_its_new_checksum(self):
        path = self.collection((-1003, [1000, 2000]), (-1003, [1000, 2000]))
        data = bytearray(path.read_bytes())
        first = data.index(b"OS/2", 16)
        second = data.index(b"OS/2", first + 4)
        struct.pack_into(">L", data, second + 8, struct.unpack_from(">L", data, first + 8)[0])
        path.write_bytes(data)
        self.make_theme.mend_average_widths(path)
        data = path.read_bytes()
        self.assertNotEqual(data[first + 4:first + 8], bytes(4))
        self.assertEqual(data[first + 4:first + 8], data[second + 4:second + 8])

    def test_the_import_mends_the_collection_it_copies(self):
        fonts = self.folder / "root" / "System" / "Library" / "Fonts"
        fonts.mkdir(parents=True)
        self.collection((-1003, [1000, 2000])).rename(fonts / "LucidaGrande.ttc")
        (fonts / "Helvetica.dfont").write_bytes(b"resources")
        (fonts / "Menlo.ttc").write_bytes(b"menlo")
        (fonts / "HelveticaNeue.dfont").write_bytes(b"neue")
        self.make_theme.copy_typeface(self.folder / "root", self.folder / "theme")
        self.assertEqual((self.folder / "theme" / "HelveticaNeue.dfont").read_bytes(), b"neue")
        self.assertEqual(self.averages(self.folder / "theme" / "LucidaGrande.ttc"), [1500])
        self.assertEqual((self.folder / "theme" / "Menlo.ttc").read_bytes(), b"menlo")


class TestThemeUpdates(unittest.TestCase):
    """The Theme Installer's updates.py: what imported themes get at login,
    and when a new import is offered."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import updates
        self.updates = updates
        self.look = self.folder / "looks" / "lion"
        self.look.mkdir(parents=True)
        (self.look / "look.toml").write_text('themes = ["lion"]\n')
        self.themes = self.folder / "themes"
        (self.themes / "lion").mkdir(parents=True)

    def write_updates(self, text):
        (self.look / "updates.toml").write_text(text)

    def theme_text(self):
        return (self.themes / "lion" / "theme.toml").read_text()

    def test_settings_and_corrections_are_applied_once(self):
        self.write_updates('[[update]]\nrevision = 1\n'
                           '[update.settings."dock.grid"]\nshare = 0.8\n'
                           '[update.settings.fan]\nmost = 8\n'
                           '[[update.corrections]]\ntable = "dock.grid"\nkey = "width"\nwas = 96\nnow = 100\n')
        # From before revisions were kept; a comment after a header, too.
        (self.themes / "lion" / "theme.toml").write_text(
            '# made by hand\n[theme]\nname = "Lion"\n\n[dock.grid]  # the grid\nwidth = 96\n')

        self.assertEqual(self.updates.refresh(self.folder / "looks", self.themes), ["lion"])
        theme = tomllib.loads(self.theme_text())
        self.assertEqual(theme["dock"]["grid"], {"share": 0.8, "width": 100})
        self.assertEqual(theme["fan"], {"most": 8})
        self.assertEqual(theme["theme"]["updated_to"], 1)
        self.assertTrue(self.theme_text().startswith("# made by hand\n"))

        # What the user changes afterwards stays, even back to the old value.
        edited = self.theme_text().replace("width = 100", "width = 96").replace("share = 0.8\n", "")
        (self.themes / "lion" / "theme.toml").write_text(edited)
        self.assertEqual(self.updates.refresh(self.folder / "looks", self.themes), [])
        self.assertEqual(self.theme_text(), edited)

    def test_an_update_can_be_for_some_themes_only(self):
        (self.look / "look.toml").write_text('themes = ["lion", "lion-dark"]\n')
        (self.themes / "lion-dark").mkdir()
        self.write_updates('[[update]]\nrevision = 1\nthemes = ["lion"]\n[update.settings.window]\ncolor = "#ffffff"\n'
                           '[[update]]\nrevision = 2\nthemes = ["lion-dark"]\n[update.settings.window]\ncolor = "#202020"\n')
        for name in ("lion", "lion-dark"):
            (self.themes / name / "theme.toml").write_text('[theme]\nname = "Lion"\n')

        self.assertEqual(sorted(self.updates.refresh(self.folder / "looks", self.themes)), ["lion", "lion-dark"])
        light = tomllib.loads(self.theme_text())
        dark = tomllib.loads((self.themes / "lion-dark" / "theme.toml").read_text())
        self.assertEqual((light["window"]["color"], light["theme"]["updated_to"]), ("#ffffff", 2))
        self.assertEqual((dark["window"]["color"], dark["theme"]["updated_to"]), ("#202020", 2))

    def test_a_table_written_inline_is_left_alone(self):
        self.write_updates('[[update]]\nrevision = 1\n[update.settings."dock.grid"]\nshare = 0.8\n')
        old = '[theme]\nname = "Lion"\n[dock]\ngrid = { width = 96 }\n'
        (self.themes / "lion" / "theme.toml").write_text(old)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.updates.refresh(self.folder / "looks", self.themes), [])
        self.assertEqual(self.theme_text(), old)

    def test_later_holds_until_an_update_brings_more(self):
        os.environ["XDG_CONFIG_HOME"] = str(self.folder / "config")
        self.addCleanup(os.environ.pop, "XDG_CONFIG_HOME")
        look = {"themes": ["lion"], "folder": self.look}
        (self.themes / "lion" / "theme.toml").write_text('[theme]\nname = "Lion"\n')
        self.write_updates('[[update]]\nrevision = 1\nimport_brings = ["An icon."]\n')
        self.assertTrue(self.updates.offers_import("lion", look, self.themes))

        self.updates.put_off({"lion": 1})
        self.assertFalse(self.updates.offers_import("lion", look, self.themes))
        # An update with settings only does not bring the offer back.
        self.write_updates('[[update]]\nrevision = 1\nimport_brings = ["An icon."]\n'
                           '[[update]]\nrevision = 2\n[update.settings.fan]\nmost = 8\n')
        self.assertFalse(self.updates.offers_import("lion", look, self.themes))
        # One that brings something new does.
        self.write_updates('[[update]]\nrevision = 1\nimport_brings = ["An icon."]\n'
                           '[[update]]\nrevision = 2\nimport_brings = ["A button."]\n')
        self.assertTrue(self.updates.offers_import("lion", look, self.themes))


class TestPointerSettings(SessionTestCase):
    def test_speed_and_acceleration_reach_the_compositor(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        lines = make_wayfire_config.input_section(
            {"input": {"mouse_speed": -0.5, "mouse_acceleration": False, "touchpad_acceleration": True}}, {})
        self.assertIn("mouse_cursor_speed = -0.5", lines)
        self.assertIn("mouse_accel_profile = flat", lines)
        self.assertIn("touchpad_accel_profile = adaptive", lines)
        self.assertFalse(any(line.startswith("touchpad_cursor_speed") for line in lines))
        more = make_wayfire_config.input_section({"input": {"mouse_scroll_speed": 2.5, "left_handed": True}}, {})
        self.assertIn("mouse_scroll_speed = 2.5", more)
        self.assertIn("left_handed_mode = true", more)
        with self.assertRaises(SystemExit):
            make_wayfire_config.input_section({"input": {"mouse_speed": 2}}, {})


class TestGtkSettingsFile(SessionTestCase):
    def test_x11_gtk_programs_get_the_font_and_pointer(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
        finally:
            del sys.path[:2]
        theme = {"controls": {}, "fonts": {"interface": {"family": "Lucida Grande", "size": 13}},
                 "cursors": {"theme": "Aqua", "size": 32}}
        make_app_theme.write_gtk_settings(theme, self.home)
        written = (self.home / "xdg" / "gtk-3.0" / "settings.ini").read_text().splitlines()
        self.assertIn("gtk-font-name=Lucida Grande 9.75", written)
        self.assertIn("gtk-cursor-theme-name=Aqua", written)
        self.assertIn("gtk-cursor-theme-size=32", written)

    def test_gtk_csd_window_buttons_and_scaled_syntax(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
        finally:
            del sys.path[:2]
        theme = {
            "controls": {"window_color": "#ededed", "text_color": "#000000"},
            "window": {
                "buttons": {
                    "size": [16, 16],
                    "spacing": 4,
                    "hover_together": True,
                    "close": {"normal": {"image": "images/close-normal.png"},
                              "hover": {"image": "images/close-hover.png"}},
                    "minimize": {"normal": {"image": "images/minimize-normal.png"}},
                    "maximize": {"normal": {"image": "images/maximize-normal.png"}},
                }
            },
        }
        together = "windowcontrols:hover > button.close:not(:active) {"
        for version in ("gtk-3.0", "gtk-4.0"):
            css, _ = make_app_theme.gtk_css(theme, self.home, version)
            with self.subTest(version=version):
                self.assertNotIn("!important", css)
                self.assertNotIn("image-set(", css)
                self.assertIn('-gtk-scaled(url("assets/window-close-normal.png")', css)
                self.assertIn("min-width: 16px;", css)
                if version == "gtk-4.0":
                    block = css.split(together, 1)[1].split("}", 1)[0]
                    self.assertIn('url("assets/window-close-hover.png")', block)
                else:
                    self.assertNotIn(together, css)
        theme["window"]["buttons"]["hover_together"] = False
        css, _ = make_app_theme.gtk_css(theme, self.home, "gtk-4.0")
        self.assertNotIn(together, css)


class TestProgramFaces(SessionTestCase):
    FONTS = {"interface": {"family": "Lucida Grande", "size": 13},
             "tooltip": {"family": "Lucida Grande", "size": 11},
             "document": {"family": "Helvetica", "size": 12},
             "monospace": {"family": "Menlo", "size": 11}}

    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
            import write_interface_settings
        finally:
            del sys.path[:2]
        self.make = make_app_theme
        self.interface = write_interface_settings

    def test_gtk_gets_the_document_and_fixed_pitch_faces(self):
        values = self.interface.wanted_interface_values({"fonts": self.FONTS}, {})
        self.assertEqual(values.get("document-font-name"), "Helvetica 9")
        self.assertEqual(values.get("monospace-font-name"), "Menlo 8.25")
        bare = self.interface.wanted_interface_values({"fonts": {"interface": self.FONTS["interface"]}}, {})
        self.assertNotIn("document-font-name", bare)
        self.assertNotIn("monospace-font-name", bare)
        sizeless = self.interface.wanted_interface_values({"fonts": {"monospace": {"family": "Menlo"}}}, {})
        self.assertNotIn("monospace-font-name", sizeless)

    def test_qt_gets_the_fixed_pitch_face(self):
        self.make.write_qt6ct_settings({"fonts": self.FONTS}, self.home)
        settings = configparser.ConfigParser(interpolation=None)
        settings.read(self.home / "xdg" / "qt6ct" / "qt6ct.conf")
        self.assertEqual(settings.get("Fonts", "fixed", fallback=None), '"Menlo,8.25,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"')
        self.make.write_qt6ct_settings({"fonts": {"interface": self.FONTS["interface"]}}, self.home)
        settings = configparser.ConfigParser(interpolation=None)
        settings.read(self.home / "xdg" / "qt6ct" / "qt6ct.conf")
        self.assertIsNone(settings.get("Fonts", "fixed", fallback=None))

    def test_gtk_tooltips_take_the_tooltip_size(self):
        for version in ("gtk-3.0", "gtk-4.0"):
            with self.subTest(version=version):
                css, _ = self.make.gtk_css({"controls": {}, "fonts": self.FONTS}, self.home, version)
                self.assertIn("tooltip { font-size: 11px; }", css)
                css, _ = self.make.gtk_css({"controls": {}, "fonts": {}}, self.home, version)
                self.assertNotIn("tooltip { font-size", css)


class TestGameSettings(SessionTestCase):
    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        self.make = make_wayfire_config

    def test_variable_refresh_rate_per_screen(self):
        screens = {"DP-1": {"vrr": "always"}, "DP-2": {"vrr": "games"}, "HDMI-A-1": {}}
        config = {"display": {"screens": screens}}
        with unittest.mock.patch.object(self.make, "connected_screens", return_value={}):
            sections = {section[0]: section for section in self.make.display_sections(config)}
        self.assertIn("vrr = true", sections["[output:DP-1]"])
        self.assertNotIn("vrr = true", sections["[output:DP-2]"])
        self.assertNotIn("vrr = true", sections["[output:HDMI-A-1]"])
        self.assertEqual(self.make.game_vrr_section(config), (["[game-vrr]", "screens = DP-2"], ["game-vrr"]))
        self.assertEqual(self.make.game_vrr_section({}), (None, []))
        with self.assertRaises(SystemExit):
            self.make.game_vrr_section({"display": {"screens": {"DP-1": {"vrr": "sometimes"}}}})

    def test_screens_can_be_turned_off(self):
        config = {"display": {"screens": {"HDMI-A-1": {"enabled": False}}}}
        self.assertEqual(self.make.screens_off(config, ["eDP-1", "HDMI-A-1"]), {"HDMI-A-1"})
        # One screen always stays on.
        self.assertEqual(self.make.screens_off(config, ["HDMI-A-1"]), set())
        lid = {"power": {"lid_turns_off_screen": True}}
        with unittest.mock.patch.object(self.make, "lid_is_closed", return_value=True):
            self.assertEqual(self.make.screens_off(lid, ["eDP-1", "HDMI-A-1"]), {"eDP-1"})
            self.assertEqual(self.make.screens_off(lid, ["eDP-1"]), set())
            # Shut lid, external turned off by hand: the external one stays off.
            both = {**lid, **config}
            self.assertEqual(self.make.screens_off(both, ["eDP-1", "HDMI-A-1"]), {"HDMI-A-1"})
        with unittest.mock.patch.object(self.make, "lid_is_closed", return_value=False):
            self.assertEqual(self.make.screens_off(lid, ["eDP-1", "HDMI-A-1"]), set())
        screens = {"eDP-1": {"width": 1920, "height": 1080, "dpi": None, "sizes": {"1920x1080"}},
                   "HDMI-A-1": {"width": 1920, "height": 1080, "dpi": None, "sizes": {"1920x1080"}}}
        with unittest.mock.patch.object(self.make, "connected_screens", return_value=screens):
            sections = {section[0]: section for section in self.make.display_sections(config)}
        self.assertEqual(sections["[output:HDMI-A-1]"], ["[output:HDMI-A-1]", "mode = off"])
        self.assertNotIn("mode = off", sections["[output:eDP-1]"])
        # While the compositor shows only eDP-1 (HDMI-A-1 turned off), turning
        # HDMI-A-1 on again writes it on; a connector the compositor never
        # shows (a nested session's host screen) is no screen of ours.
        shown = {"eDP-1": {"width": 1920, "height": 1080}}
        with unittest.mock.patch.object(self.make, "connected_screens", return_value=screens), \
                unittest.mock.patch.object(self.make, "screen_modes", return_value=shown):
            on_again = {section[0]: section for section in self.make.display_sections({})}
            hidden_host = self.make.display_sections({"display": {"screens": {"eDP-1": {"enabled": False}}}})
        self.assertNotIn("mode = off", on_again["[output:HDMI-A-1]"])
        # eDP-1 is the only one shown, so it stays on.
        self.assertNotIn(["[output:eDP-1]", "mode = off"], hidden_host)

    def test_quit_can_close_the_whole_program(self):
        config = {"shortcuts": {"close_window": "<super> KEY_Q"}, "window": {"quit_closes_app": True}}
        self.assertEqual(self.make.with_quit_closing_app(config)["shortcuts"],
                         {"quit_app": "<super> KEY_Q", "close_window": ""})
        # Wayfire's own close key ("<super> KEY_Q | <alt> KEY_F4") must not come back.
        keys = self.make.compositor_key_sections(self.make.with_quit_closing_app(config))
        self.assertIn("close_top_view = none", keys["core"])
        own_key = {"shortcuts": {"close_window": "KEY_W", "quit_app": "KEY_Q"}, "window": {"quit_closes_app": True}}
        self.assertEqual(self.make.with_quit_closing_app(own_key)["shortcuts"], own_key["shortcuts"])
        off = {"shortcuts": {"close_window": "<super> KEY_Q"}}
        self.assertEqual(self.make.with_quit_closing_app(off)["shortcuts"], off["shortcuts"])
        command = self.make.shortcut_section(self.make.with_quit_closing_app(config), {})
        self.assertIn("binding_quit_app = <super> KEY_Q", command)

    def test_shipped_config_binds_the_emoji_menu(self):
        config = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        command = self.make.shortcut_section(config, {})
        self.assertIn("binding_emoji = <super> KEY_DOT", command)
        asked = [line for line in command if line.startswith("command_emoji = ")]
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].endswith(" ipc call shell run emoji"), asked[0])

    def test_title_bars_fade_with_focus_unless_turned_off(self):
        self.assertIn("fade_title_bars = true", self.make.decoration_section({}, "/t"))
        off = self.make.decoration_section({"window": {"fade_title_bars": False}}, "/t")
        self.assertIn("fade_title_bars = false", off)
        self.assertNotIn("fade_title_bars = true", off)
        shipped = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        self.assertIs(shipped["window"]["fade_title_bars"], True)
        for bad in (1, "yes"):
            with self.assertRaises(SystemExit):
                self.make.decoration_section({"window": {"fade_title_bars": bad}}, "/t")

    def test_tiled_title_bars_are_square_unless_turned_on(self):
        default = self.make.decoration_section({}, "/t")
        self.assertIn("round_tiled_title_bars = false", default)
        self.assertNotIn("round_tiled_title_bars = true", default)
        on = self.make.decoration_section({"window": {"round_tiled_title_bars": True}}, "/t")
        self.assertIn("round_tiled_title_bars = true", on)
        self.assertNotIn("round_tiled_title_bars = false", on)
        off = self.make.decoration_section({"window": {"round_tiled_title_bars": False}}, "/t")
        self.assertIn("round_tiled_title_bars = false", off)
        shipped = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        self.assertIs(shipped["window"]["round_tiled_title_bars"], False)
        for bad in (1, "yes"):
            with self.assertRaises(SystemExit):
                self.make.decoration_section({"window": {"round_tiled_title_bars": bad}}, "/t")

    def test_shake_sensitivity(self):
        self.assertEqual(self.make.shake_to_find_section({}), ["[shake-to-find]", "sensitivity = 3"])
        self.assertEqual(self.make.shake_to_find_section({"input": {"shake_sensitivity": 5}})[1], "sensitivity = 5")
        with self.assertRaises(SystemExit):
            self.make.shake_to_find_section({"input": {"shake_sensitivity": 9}})

    def test_x11_primary_and_middle_click_paste(self):
        self.assertEqual(self.make.x11_windows_section({}),
                         ["[x11-windows]", "games = true", "moves_need_button = true"])
        self.assertEqual(self.make.x11_windows_section({"window": {"borderless_full_screen": False}})[1],
                         "games = false")
        self.assertEqual(self.make.x11_windows_section({"window": {"x11_moves_need_button": False}})[2],
                         "moves_need_button = false")
        self.assertEqual(self.make.x11_settings_section({}),
                         ["[x11-settings]", "primary_screen = true", "main_screen = ", "dpi = false"])
        sharp = {"display": {"x11_primary": False, "sharp_x11": True, "main_screen": "DP-1"}}
        self.assertEqual(self.make.x11_settings_section(sharp),
                         ["[x11-settings]", "primary_screen = false", "main_screen = DP-1", "dpi = true"])
        for bad in (3, "DP-1\nprimary_screen = false"):
            with self.assertRaises(SystemExit):
                self.make.x11_settings_section({"display": {"main_screen": bad}})
        self.assertIn("force_xwayland_scaling = true", self.make.workarounds_section(sharp))
        self.assertIn("force_xwayland_scaling = false", self.make.workarounds_section({}))
        self.assertIn("disable_primary_selection = false", self.make.workarounds_section({}))
        self.assertIn("use_native_buffer_size = true", self.make.workarounds_section({}))
        self.assertIn("disable_primary_selection = true",
                      self.make.workarounds_section({"input": {"middle_click_paste": False}}))
        with self.assertRaises(SystemExit):
            self.make.workarounds_section({"input": {"middle_click_paste": "no"}})

    def test_hide_pointer_loads_its_plugin_only_when_asked(self):
        self.assertEqual(self.make.hide_pointer_plugins({}), [])
        self.assertEqual(self.make.hide_pointer_plugins({"input": {"hide_pointer_after_seconds": 0}}), [])
        self.assertEqual(self.make.hide_pointer_plugins({"input": {"hide_pointer_when_typing": True}}),
                         ["hide-pointer"])
        self.assertEqual(self.make.hide_pointer_plugins({"input": {"hide_pointer_after_seconds": 5}}),
                         ["hide-pointer"])

    def test_hide_pointer_section(self):
        self.assertEqual(self.make.hide_pointer_section({}),
                         ["[hide-pointer]", "when_typing = false", "after_seconds = 0"])
        both = {"input": {"hide_pointer_when_typing": True, "hide_pointer_after_seconds": 30}}
        self.assertEqual(self.make.hide_pointer_section(both),
                         ["[hide-pointer]", "when_typing = true", "after_seconds = 30"])
        for wrong in ({"hide_pointer_when_typing": "yes"}, {"hide_pointer_after_seconds": -1},
                      {"hide_pointer_after_seconds": True}, {"hide_pointer_after_seconds": 2.5}):
            with self.assertRaises(SystemExit):
                self.make.hide_pointer_section({"input": wrong})

    def test_the_dock_hears_of_digs_at_other_screens(self):
        self.assertIn("dock-dig", self.make.BASE_PLUGINS)

    def test_a_window_shows_on_every_screen_it_reaches(self):
        self.assertIn("across-screens", self.make.BASE_PLUGINS)

    def test_shake_to_find_loads_its_plugin_only_when_asked(self):
        self.assertEqual(self.make.shake_to_find_plugins({}), [])
        self.assertEqual(self.make.shake_to_find_plugins({"input": {"shake_to_find": True}}), ["shake-to-find"])
        with self.assertRaises(SystemExit):
            self.make.shake_to_find_plugins({"input": {"shake_to_find": "yes"}})

    def test_scroll_momentum_loads_its_plugin_only_when_asked(self):
        self.assertNotIn("scroll-momentum", self.make.BASE_PLUGINS)
        self.assertEqual(self.make.scroll_momentum_plugins({}), [])
        self.assertEqual(self.make.scroll_momentum_plugins({"input": {"scroll_momentum": True}}),
                         ["scroll-momentum"])
        with self.assertRaises(SystemExit):
            self.make.scroll_momentum_plugins({"input": {"scroll_momentum": "yes"}})


class TestTheWindowsOfOneProgram(SessionTestCase):
    def test_keys_and_a_swipe_ask_the_shell_for_them_in_both_looks(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config as make
        finally:
            del sys.path[:2]
        theme = {"window_overview": {"drawn_by": "shell"}}
        asked = "ipc call shell run program_windows"
        for look in ("sea-lion", "mojave"):
            with self.subTest(look=look), open(LOOKS_DIR / look / f"{look}.toml", "rb") as file:
                config = tomllib.load(file)
                swipes = dict(line.split(" = ", 1) for line in make.gesture_section(config, theme)[0][1:])
                self.assertTrue(swipes["swipe_down_4"].endswith(asked), swipes)
                keys = "\n".join(make.shortcut_section({"shortcuts": config["shortcuts"]}, theme))
                self.assertIn("binding_program_windows = <ctrl> KEY_DOWN | <ctrl> KEY_SCALE", keys)
                self.assertRegex(keys, rf"command_program_windows = .*{asked}")
                # the plain desktop's, which both build on
                self.assertNotIn("focus_dock", config["shortcuts"])
        # a theme that leaves the overview to the compositor has it too
        self.assertIn("program_windows", make.shell_actions({}))

    def test_in_slow_motion_their_keys_work_with_shift_too(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config as make
        finally:
            del sys.path[:2]
        config = {"shortcuts": {"window_overview": "KEY_F3 | <ctrl> KEY_UP", "app_grid": "", "lock": "<super> KEY_L",
                                "program_windows": "<shift> <super> KEY_W", "minimize_window": "<super> KEY_M"},
                  "commands": {"mail": {"key": "<super>  <shift> KEY_M", "run": ["mail"]}, "gone": None}}
        for dock in ({}, {"slow_motion": False}):
            self.assertEqual(make.with_slow_keys({**config, "dock": dock}), {**config, "dock": dock})
        slowed = make.with_slow_keys({**config, "dock": {"slow_motion": True}})["shortcuts"]
        self.assertEqual(slowed, {
            "window_overview": "KEY_F3 | <ctrl> KEY_UP | <shift> KEY_F3 | <shift> <ctrl> KEY_UP",
            "app_grid": "", "lock": "<super> KEY_L",
            # it has Shift already, and another program has the other's
            "program_windows": "<shift> <super> KEY_W", "minimize_window": "<super> KEY_M"})
        # one that is another's own shortcut stays that one's
        plain = {"shortcuts": {"window_overview": "<super> KEY_W", "program_windows": "<shift> <super> KEY_W"},
                 "dock": {"slow_motion": True}}
        self.assertEqual(make.with_slow_keys(plain)["shortcuts"], plain["shortcuts"])


class TestGameKeys(SessionTestCase):
    def test_bare_function_keys_are_let_through_but_not_full_screens(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        section = make_wayfire_config.game_keys_section({
            "shortcuts": {
                "window_overview": "KEY_F3 | KEY_SCALE | <ctrl> KEY_UP",
                "show_desktop": "<super> KEY_F11",
                "app_grid": "KEY_F4",
                "fullscreen_window": "KEY_F11",
                "lock": "",
            },
            "commands": {"terminal": {"key": "KEY_F12", "run": ["foot"]}, "gone": None},
        })
        self.assertEqual(section, ["[game-keys]", "keys = KEY_F3 KEY_F4 KEY_F12",
                                   "programs = steam_app_* Minecraft*", "all_x11 = false",
                                   "not_games = "])
        own = make_wayfire_config.game_keys_section({"game_keys": {"games": ["osu!"], "all_x11": True}})
        self.assertEqual(own[2:], ["programs = osu!", "all_x11 = true", "not_games = "])
        with self.assertRaises(SystemExit):
            make_wayfire_config.game_keys_section({"game_keys": {"games": "steam_app_*"}})

    def game_keys(self, config):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        return make_wayfire_config.game_keys_section(config)

    def test_listed_games_and_exceptions_are_written(self):
        section = self.game_keys({"games": {"programs": ["com.mojang.minecraft", "org.example.game"],
                                            "not_games": ["org.example.video"]}})
        self.assertIn("programs = steam_app_* Minecraft* com.mojang.minecraft org.example.game", section)
        self.assertIn("not_games = org.example.video", section)

    def test_every_desktop_lists_minecraft(self):
        desktops = sorted(CONFIG_DIR.glob("*.toml"))
        self.assertTrue(desktops)
        for desktop in desktops:
            with open(desktop, "rb") as file:
                section = self.game_keys(tomllib.load(file))
            games = next((line for line in section if line.startswith("programs = ")), "")
            self.assertIn("com.mojang.minecraft", games.split(), desktop.name)

    def test_app_id_that_cannot_be_listed_is_refused(self):
        for bad in (["two words"], [""], "com.mojang.minecraft", [3]):
            with self.assertRaises(SystemExit, msg=repr(bad)):
                self.game_keys({"games": {"programs": bad}})


class TestProgramDesktops(SessionTestCase):
    def test_programs_reach_the_compositor_with_their_desktop(self):
        settings = self.wayfire_settings({"desktops": {"assigned": {"foot": 2, "Mod Organizer=#%": "all"}}})
        self.assertIn("program-desktops", settings["core"]["plugins"].split())
        self.assertEqual(settings["program-desktops"]["assigned"], "Mod%20Organizer%3D%23%25=all foot=2")

    def test_without_any_the_option_is_still_there_to_follow(self):
        settings = self.wayfire_settings({})
        self.assertIn("program-desktops", settings["core"]["plugins"].split())
        self.assertEqual(settings["program-desktops"]["assigned"], "")

    def test_a_desktop_that_is_none_is_refused(self):
        (self.home / ".config" / "mavernix").mkdir(parents=True)
        for bad in ({"foot": 0}, {"foot": "two"}, {"foot": True}, {"": 1}, ["foot"]):
            with self.subTest(assigned=bad):
                (self.home / ".config" / "mavernix" / "plain.json").write_text(json.dumps({"desktops": {"assigned": bad}}))
                result = self.run_script("make_wayfire_config.py", str(CONFIG_DIR / "plain.toml"),
                                         str(self.home / "s.ini"), may_fail=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("desktops.assigned", result.stderr)


class TestWindowGaps(SessionTestCase):
    def setUp(self):
        super().setUp()
        # the host's own entries would add its games
        self.system = self.home / "data-dir"
        self.environment["XDG_DATA_DIRS"] = str(self.system)

    def refused(self, window):
        (self.home / ".config" / "mavernix").mkdir(parents=True, exist_ok=True)
        (self.home / ".config" / "mavernix" / "plain.json").write_text(json.dumps({"window": window}))
        result = self.run_script("make_wayfire_config.py", str(CONFIG_DIR / "plain.toml"), str(self.home / "s.ini"),
                                 may_fail=True)
        self.assertNotEqual(result.returncode, 0, window)
        return result.stderr

    def entry(self, name, text, data=None):
        path = (data or self.home / ".local" / "share") / "applications" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def game(self, name, command, categories="Game;", extra="", data=None):
        self.entry(name, f"[Desktop Entry]\nType=Application\nName=Some Game\nExec={command}\n"
                         f"Categories={categories}\n{extra}", data)

    def games(self):
        return self.wayfire_settings({})["window-gaps"]["programs"].split()

    def test_the_plain_desktop_loads_the_plugin_with_no_gap(self):
        settings = self.wayfire_settings({})
        self.assertIn("window-gaps", settings["core"]["plugins"].split())
        plugins = settings["core"]["plugins"].split()
        self.assertLess(plugins.index("shared-edges"), plugins.index("window-gaps"))
        self.assertEqual(settings["window-gaps"]["gap"], "0")
        self.assertEqual(settings["window-gaps"]["games_fill"], "true")

    def test_the_chosen_gap_reaches_the_plugin_only_while_on(self):
        on = self.wayfire_settings({"window": {"gaps": True, "gap_size": 16}})
        self.assertEqual(on["window-gaps"]["gap"], "16")
        off = self.wayfire_settings({"window": {"gaps": False, "gap_size": 16}})
        self.assertEqual(off["window-gaps"]["gap"], "0")
        usual = self.wayfire_settings({"window": {"gaps": True}})
        self.assertEqual(usual["window-gaps"]["gap"], "12")

    def test_a_gap_the_plugin_could_not_use_is_refused(self):
        for size in (-2, 49, "12", True, 12.5):
            self.assertIn("gap_size", self.refused({"gaps": True, "gap_size": size}), repr(size))
        for flag in ("gaps", "games_fill_screen"):
            self.assertIn(flag, self.refused({flag: "yes"}))

    def test_listed_apps_are_matched_by_their_entry_window_class_and_program(self):
        self.entry("org.gimp.GIMP.desktop", "[Desktop Entry]\nType=Application\nName=GIMP\nExec=gimp\n"
                                            "StartupWMClass=gimp-2.10\n")
        self.entry("foot.desktop", "[Desktop Entry]\nType=Application\nName=Foot\nExec=foot\n")
        # an entry in a subfolder has its folder joined to its name by a dash, as GIO names it
        self.entry("wine/Programs/Notepad++.desktop", "[Desktop Entry]\nType=Application\nName=Notepad++\n"
                                                      "Exec=wine notepad++.exe\nStartupWMClass=notepad++.exe\n")
        # SDL names a window after the program file when the program names nothing
        self.entry("io.example.Park.desktop", "[Desktop Entry]\nType=Application\nName=Park\n"
                                              "Exec=/usr/bin/parkgame --windowed %u\n")
        self.entry("spaced.desktop", "[Desktop Entry]\nType=Application\nName=Spaced\nStartupWMClass=Two Words\n")
        settings = self.wayfire_settings({"window": {"full_size_apps": [
            "org.gimp.GIMP.desktop", "foot.desktop", "wine-Programs-Notepad++.desktop", "io.example.Park.desktop",
            "spaced.desktop", "gone.desktop"]}})
        self.assertEqual(settings["window-gaps"]["full_size_apps"].split(),
                         ["org.gimp.GIMP", "gimp-2.10", "gimp", "foot", "wine-Programs-Notepad++", "notepad++.exe",
                          "io.example.Park", "parkgame", "spaced", "gone"])

    def test_a_listed_app_that_cannot_be_matched_is_refused(self):
        for apps in ("foot.desktop", ["two words.desktop"], [""], [3]):
            self.assertIn("full_size_apps", self.refused({"full_size_apps": apps}), repr(apps))

    def test_games_come_from_both_lists_and_exceptions(self):
        settings = self.wayfire_settings({"window": {"games_fill_screen": False},
                                          "games": {"programs": ["org.example.game"], "not_games": ["steam_app_7"]},
                                          "game_keys": {"games": ["osu!"]}})
        programs = settings["window-gaps"]["programs"].split()
        self.assertEqual(programs[:3], ["steam_app_*", "steam_proton", "gamescope"])
        for game in ("osu!", "org.example.game"):
            self.assertIn(game, programs)
        self.assertEqual(len(programs), len(set(programs)))
        self.assertEqual(settings["window-gaps"]["not_games"], "steam_app_7")
        self.assertEqual(settings["window-gaps"]["games_fill"], "false")
        plain = self.wayfire_settings({})
        self.assertIn("com.mojang.minecraft", plain["window-gaps"]["programs"].split())

    def test_programs_filed_under_games_fill_their_share(self):
        self.game("io.example.Park.desktop", "parkgame %u", "Game;Simulation;", data=self.system)
        self.game("supertux.desktop", "supertux", "Game;ArcadeGame;", "StartupWMClass=SuperTux\n")
        self.game("games/Pikmin.desktop", '"/opt/Pikmin 1/launcher"')
        self.game("ge-port.desktop", "env SDL_VIDEODRIVER=wayland /opt/ge/goldeneye")
        self.game("mupen.desktop", "mupen %f", "Game;Emulator;", "NoDisplay=true\n", data=self.system)
        self.game("odd.desktop", '"unclosed %f')
        games = self.games()
        for app_id in ("io.example.Park", "parkgame", "supertux", "SuperTux", "games-Pikmin", "launcher",
                       "goldeneye", "mupen", "odd"):
            self.assertIn(app_id, games)
        self.assertEqual(len(games), len(set(games)))

    def test_launchers_filed_under_games_keep_their_room(self):
        self.game("steam.desktop", "steam %U", "Network;FileTransfer;Game;", data=self.system)
        self.game("net.example.Lutris.desktop", "lutris %U", "Game;PackageManager;",
                  "StartupWMClass=net.example.Lutris\n")
        self.game("protonup.desktop", "protonup", "Game;Utility;")
        # a game that runs through a launcher names the launcher, whose window is no game
        self.game("Quake.desktop", "steam steam://rungameid/2310")
        self.game("net.lutris.quake-3.desktop", "env LUTRIS_SKIP_INIT=1 lutris lutris:rungameid/3")
        self.game("DOOM + DOOM II.desktop", "steam steam://rungameid/2280")
        self.game("gone.desktop", "gone", extra="Hidden=true\n")
        self.game("editor.desktop", "editor", "Office;TextEditor;")
        self.entry("guide.desktop", "[Desktop Entry]\nType=Link\nName=Guide\nURL=https://example.org\n"
                                    "Categories=Game;\n")
        self.game("kept.desktop~", "keptgame")
        (self.home / ".local" / "share" / "applications" / "uninstalled.desktop").symlink_to(self.home / "nowhere")
        games = self.games()
        for app_id in ("steam", "net.example.Lutris", "lutris", "protonup", "DOOM", "II", "gone", "editor", "guide",
                       "keptgame"):
            self.assertNotIn(app_id, games)
        self.assertIn("Quake", games)
        self.assertIn("net.lutris.quake-3", games)

    def test_a_users_entry_hides_the_systems_entry_of_that_name(self):
        self.game("org.example.Kart.desktop", "kart", data=self.system)
        self.game("org.example.Kart.desktop", "kart", "Graphics;")
        self.game("org.example.Pinball.desktop", "pinball", "Graphics;", data=self.system)
        self.game("org.example.Pinball.desktop", "pinball")
        games = self.games()
        self.assertNotIn("kart", games)
        self.assertIn("pinball", games)

    def test_games_by_their_category_keep_the_desktops_keys(self):
        self.game("io.example.Park.desktop", "parkgame %u")
        settings = self.wayfire_settings({})
        self.assertIn("parkgame", settings["window-gaps"]["programs"].split())
        self.assertNotIn("parkgame", settings["game-keys"]["programs"].split())

    def test_tile_keys_go_through_the_gaps(self):
        settings = self.wayfire_settings({"shortcuts": {"tile_top_left": "<ctrl> <alt> KEY_U",
                                                        "maximize_window": "<super> KEY_PAGEUP"}})
        self.assertEqual(settings["window-gaps"]["slot_tl"], "<ctrl> <alt> KEY_U")
        self.assertEqual(settings["window-gaps"]["slot_c"], "<super> KEY_PAGEUP")
        for slot in ("slot_tl", "slot_c", "slot_l"):
            self.assertEqual(settings["grid"][slot], "none")


class TestShellBlur(SessionTestCase):
    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
            self.generator = make_wayfire_config
        finally:
            del sys.path[:2]

    # The menu bar's translucency checkbox, and the Desktop pane's blur
    # checkboxes (blur.menu_bar and blur.dock_shelf).
    SWITCHED_ON = {"panel": {"translucent_menu_bar": True}}
    WANTED = {"menu_bar": True, "dock_shelf": True}

    def matcher(self, config, theme=None):
        section, plugins = self.generator.blur_section(config, theme or {})
        self.assertEqual(plugins, ["blur"] if section else [])
        return next((line for line in section if line.startswith("blur_by_default")), "")

    def test_blur_is_opt_in_and_targets_only_selected_shell_surfaces(self):
        self.assertEqual(self.generator.blur_section({}, {}), ([], []))
        for enabled, expected in (({"panel": True}, ['desktop-panel']),
                                  ({"dock": True}, ['mavernix-dock-shelf']),
                                  ({"panel": True, "dock": True}, ['desktop-panel', 'mavernix-dock-shelf'])):
            with self.subTest(enabled=enabled):
                section, plugins = self.generator.blur_section(
                    {"blur": {**enabled, **self.WANTED}, **self.SWITCHED_ON}, {})
                self.assertEqual(plugins, ["blur"])
                matcher = next(line for line in section if line.startswith("blur_by_default"))
                self.assertEqual(matcher, "blur_by_default = " + " | ".join(f'app_id is "{name}"' for name in expected))
                self.assertNotIn("toplevel", matcher)
                self.assertIn("toggle = none", section)
        self.assertEqual(self.generator.blur_section(
            {"blur": {"panel": False, **self.WANTED}, **self.SWITCHED_ON}, {"blur": {"panel": True}}), ([], []))

    def test_older_imports_blur_nothing_until_a_checkbox_is_on(self):
        # Sea Lion imports before 0.5.8 wrote panel = true and dock = true.
        older = {"blur": {"panel": True, "dock": True}}
        self.assertEqual(self.generator.blur_section(older, {}), ([], []))
        self.assertEqual(self.generator.blur_section({**older, **self.SWITCHED_ON}, {}), ([], []))

    def test_opaque_menu_bar_does_not_disable_dock_blur(self):
        matcher = self.matcher({"blur": {"panel": True, "dock": True, **self.WANTED},
                                "panel": {"translucent_menu_bar": False}})
        self.assertEqual(matcher, 'blur_by_default = app_id is "mavernix-dock-shelf"')

    def test_only_the_docks_glass_is_blurred_with_and_without_reflections(self):
        # a blur over the whole dock smears the desktop around the icons' shadows
        for reflections in (False, True):
            with self.subTest(reflections=reflections):
                matcher = self.matcher({"dock": {"window_reflections": reflections},
                                        "blur": {"dock": True, "dock_shelf": True}})
                self.assertEqual(matcher, 'blur_by_default = app_id is "mavernix-dock-shelf"')

    def test_glass_with_its_own_surface_gets_what_keeps_the_icons_above_it(self):
        blurred = {"dock": True, "dock_shelf": True}
        for name, choices, apart in (("neither", {}, False),
                                     ("reflecting", {"dock": {"window_reflections": True}}, True),
                                     ("blurred", {"blur": blurred}, True),
                                     ("both", {"dock": {"window_reflections": True}, "blur": blurred}, True),
                                     ("a look without dock blur", {"blur": {**blurred, "dock": False}}, False),
                                     ("not switched on", {"blur": {"dock": True}}, False)):
            with self.subTest(name=name):
                settings = self.wayfire_settings({**choices, "desktops": {"still": ["dock"]}})
                self.assertEqual("dock-window-reflections" in settings["core"]["plugins"].split(), apart)
                self.assertEqual("mavernix-dock-shelf" in settings["still-surfaces"]["names"].split(), apart)
                self.assertIn("mavernix-dock", settings["still-surfaces"]["names"].split())

    def test_a_themes_own_dock_blur_counts_too(self):
        self.assertTrue(self.generator.dock_glass_apart({"blur": {"dock_shelf": True}}, {"blur": {"dock": True}}))
        self.assertFalse(self.generator.dock_glass_apart({"blur": {"dock_shelf": True}}, {}))

    def test_menu_bar_blur_is_independent_and_optional(self):
        for translucent, blurred, expected in ((True, False, False), (True, True, True),
                                                (False, True, False), (False, False, False)):
            with self.subTest(translucent=translucent, blurred=blurred):
                matcher = self.matcher({"panel": {"translucent_menu_bar": translucent},
                                        "blur": {"panel": True, "dock": True,
                                                 "menu_bar": blurred, "dock_shelf": True}})
                self.assertEqual('desktop-panel' in matcher, expected)
                self.assertIn('mavernix-dock', matcher)

    def test_dock_blur_is_its_own_checkbox(self):
        for wanted, expected in ((False, False), (True, True)):
            with self.subTest(wanted=wanted):
                matcher = self.matcher({"blur": {"dock": True, "dock_shelf": wanted}})
                self.assertEqual('mavernix-dock' in matcher, expected)

    def test_reflective_shelf_gets_dock_blur(self):
        config = {"dock": {"window_reflections": True}, "blur": {"dock": True, "dock_shelf": True}}
        lines, _ = self.generator.blur_section(config, {})
        self.assertIn('blur_by_default = app_id is "mavernix-dock-shelf"', lines)

    def test_strength_values_are_validated(self):
        for key, value in (("method", "bad"), ("iterations", -1), ("iterations", 2.5),
                           ("degrade", 0), ("saturation", 4), ("offset", float("nan"))):
            with self.subTest(key=key, value=value), self.assertRaises(SystemExit):
                self.generator.blur_section({"blur": {"panel": True, key: value, **self.WANTED}, **self.SWITCHED_ON}, {})

    def test_overlay_blur_is_opt_in(self):
        self.assertEqual(self.generator.blur_section({}, {"blur": {"overlays": False}}), ([], []))
        lines, plugins = self.generator.blur_section({}, {"blur": {"overlays": True}})
        self.assertEqual(plugins, ["blur"])
        matcher = next(line for line in lines if line.startswith("blur_by_default"))
        for surface in ("desktop-menu", "desktop-search", "desktop-volume-display",
                        "desktop-notifications", "desktop-banner", "desktop-program-switcher"):
            self.assertIn(f'app_id is "{surface}"', matcher)

    def test_mojave_blur_avoids_full_res_passes(self):
        mojave_blur = tomllib.loads((LOOKS_DIR / "mojave" / "mojave.toml").read_text())["blur"]
        self.assertGreaterEqual(mojave_blur["degrade"], 2)
        self.assertLessEqual(mojave_blur["iterations"], 2)

    def test_every_blurred_overlay_is_a_surface_the_shell_makes(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        shell = "".join(path.read_text() for path in (SESSION_SOURCE_DIR.parent / "shell").glob("*.qml"))
        for surface in make_wayfire_config.OVERLAY_BLUR_SURFACES:
            with self.subTest(surface=surface):
                self.assertIn(f'WlrLayershell.namespace: "{surface}"', shell)
        # the folder overlay covers the whole screen, and a blur there would blur all of it
        self.assertNotIn('namespace: "desktop-folder"', shell)


class TestKdeColours(SessionTestCase):
    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
        finally:
            del sys.path[:2]
        self.make = make_app_theme

    def test_kvantum_color_keeps_alpha_last_as_kvantum_reads_it(self):
        # kvantum's getFromRGBA takes the last two digits of a nine character colour as its alpha
        self.assertEqual(self.make.kvantum_color("#323232ff"), "#323232")
        self.assertEqual(self.make.kvantum_color("#ffffff19"), "#ffffff19")
        self.assertEqual(self.make.kvantum_color("#FFFFFF19"), "#ffffff19")
        self.assertEqual(self.make.kvantum_color("#0a84ff"), "#0a84ff")

    def test_the_desktops_icon_theme_beats_the_users_kde_settings(self):
        # Without the lock, a theme chosen under Plasma in ~/.config wins here.
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        lines = (output / "xdg" / "kdeglobals").read_text().split("\n")
        # the key, not the group: kconfig copies a group's lock into the user's file on the next write
        self.assertEqual(lines[:2], ["[Icons]", "Theme[$i]=Adwaita"])
        scheme = (output / "share" / "color-schemes" / "DesktopTheme.colors").read_text()
        self.assertNotIn("Icons", scheme)
        self.assertNotIn("Theme[", scheme)

    def test_the_desktops_sounds_beat_the_users_kde_settings_by_key(self):
        output = self.home / "app-theme"
        self.make.write_kde_settings({"controls": {}, "sounds": {"pack": "Sea Lion"}}, output)
        lines = (output / "xdg" / "kdeglobals").read_text().split("\n")
        self.assertEqual(lines[:3], ["[Sounds]", "Enable[$i]=true", "Theme[$i]=Sea Lion"])

    def test_qt6ct_gets_the_themes_font_and_nothing_else_it_could_change(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        settings = configparser.ConfigParser(interpolation=None)
        settings.read(output / "xdg" / "qt6ct" / "qt6ct.conf")
        self.assertEqual(settings["Fonts"]["general"], '"DejaVu Sans,9.75,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"')
        self.assertEqual(settings["Appearance"]["custom_palette"], "false")
        # Platform.FileDialog does nothing at all without a dialog from the theme
        self.assertEqual(settings["Appearance"]["standard_dialogs"], "xdgdesktopportal")
        self.assertEqual(settings["Appearance"]["icon_theme"], "Adwaita")

    def test_kde_push_buttons_carry_words_alone(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        lines = (output / "xdg" / "kdeglobals").read_text().split("\n")
        # unlocked group and key, a user who wants the icons back sets it in their own file
        self.assertIn("[KDE]", lines)
        self.assertEqual(lines[lines.index("[KDE]") + 1], "ShowIconsOnPushButtons=false")
        self.assertFalse([line for line in lines if line.startswith("[KDE]") and line != "[KDE]"])

    def test_kdeglobals_carries_no_fonts(self):
        # nothing reads them without the kde platform theme, which recolours and rewires every program
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        text = (output / "xdg" / "kdeglobals").read_text()
        self.assertNotIn("[General]", text)
        self.assertNotIn("font[", text.lower())

    def themed_with_tabs(self, joined):
        """The plain theme with one 30x24 tab picture, a line along its edge at x=2."""
        from PIL import Image

        theme = self.home / ("joined" if joined else "apart")
        shutil.copytree(THEMES_DIR / "plain", theme)
        pictures = theme / "images" / "controls"
        pictures.mkdir(parents=True, exist_ok=True)
        for name, rim in (("tab", (0, 0, 0, 99)), ("tab-selected", (114, 114, 114, 255))):
            for suffix, density in (("", 1), ("@2x", 2)):
                image = Image.new("RGBA", (30 * density, 24 * density), (0, 0, 0, 0))
                image.paste((240, 240, 240, 255), (3 * density, 2 * density, 27 * density, 21 * density))
                image.paste(rim, (2 * density, 5 * density, 3 * density, 18 * density))
                image.save(pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text() + f"""
[controls.tabs]
slice = [5, 6, 6, 6]
normal = "images/controls/tab.png"
selected = "images/controls/tab-selected.png"
joined = {str(joined).lower()}
""")
        return theme

    def tab_separators(self, theme):
        import base64
        from io import BytesIO
        from xml.etree import ElementTree

        from PIL import Image

        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        svg = ElementTree.parse(output / "share/themes/DesktopTheme/Kvantum/DesktopTheme.svg")
        pictures = {}
        for element in svg.getroot().iter():
            name = element.get("id", "")
            if "separator" in name and name.startswith("desktoptab"):
                data = element.get("{http://www.w3.org/1999/xlink}href").split(",", 1)[1]
                pictures[name] = Image.open(BytesIO(base64.b64decode(data))).convert("RGBA")
        return pictures

    def test_joined_tabs_get_a_line_between_them_from_the_tab_pictures_rim(self):
        pictures = self.tab_separators(self.themed_with_tabs(True))
        self.assertEqual(sorted(pictures), sorted(
            f"desktoptab-separator-{state}{part}"
            for state in ("normal", "toggled") for part in ("", "-top", "-bottom")))
        for state, rim in (("normal", (0, 0, 0, 99)), ("toggled", (114, 114, 114, 255))):
            line = pictures[f"desktoptab-separator-{state}"]
            self.assertEqual(line.size[0], 12)
            self.assertEqual(line.getpixel((11, 0)), rim)
            self.assertEqual(line.getpixel((10, 0)), rim)
            self.assertEqual(line.getpixel((9, 0))[3], 0)

    def test_the_line_reaches_the_tab_pictures_top_and_bottom_edges(self):
        pictures = self.tab_separators(self.themed_with_tabs(True))
        top = pictures["desktoptab-separator-normal-top"]
        bottom = pictures["desktoptab-separator-normal-bottom"]
        self.assertEqual(top.size, (12, 10))
        self.assertEqual(top.getpixel((11, 3))[3], 0)
        self.assertEqual(top.getpixel((11, 4))[3], 99)
        self.assertEqual(top.getpixel((11, 9))[3], 99)
        self.assertEqual(bottom.size, (12, 12))
        self.assertEqual(bottom.getpixel((11, 0))[3], 99)
        self.assertEqual(bottom.getpixel((11, 5))[3], 99)
        self.assertEqual(bottom.getpixel((11, 6))[3], 0)

    def with_separator_art(self, theme):
        """Pictures of a tab with the line in their middle column, grey at the top, darker below."""
        from PIL import Image

        for name, grey in (("tab-separator", 204), ("tab-selected-separator", 91)):
            for suffix, density in (("", 1), ("@2x", 2)):
                image = Image.new("RGBA", (30 * density, 24 * density), (255, 0, 0, 255))
                for y in range(24 * density):
                    shade = grey if y < 12 * density else grey - 20
                    image.paste((shade, shade, shade, 255), (15 * density, y, 16 * density, y + 1))
                image.save(theme / "images" / "controls" / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('joined = true\n', """joined = true
separator = "images/controls/tab-separator.png"
selected_separator = "images/controls/tab-selected-separator.png"
"""))
        return theme

    def test_the_line_is_the_middle_column_of_the_themes_own_picture(self):
        pictures = self.tab_separators(self.with_separator_art(self.themed_with_tabs(True)))
        line = pictures["desktoptab-separator-normal"]
        # kvantum stretches it over the tab's end strip, so it keeps that width
        self.assertEqual(line.size[0], 12)
        self.assertEqual(line.getpixel((11, 0)), (204, 204, 204, 255))
        self.assertEqual(line.getpixel((10, line.size[1] - 1)), (184, 184, 184, 255))
        self.assertEqual(line.getpixel((9, 0))[3], 0)
        self.assertEqual(pictures["desktoptab-separator-toggled"].getpixel((11, 0)), (91, 91, 91, 255))

    def test_the_lines_three_parts_stack_to_the_whole_picture(self):
        pictures = self.tab_separators(self.with_separator_art(self.themed_with_tabs(True)))
        heights = [pictures[f"desktoptab-separator-normal{part}"].size[1] for part in ("-top", "", "-bottom")]
        self.assertEqual(heights, [10, 26, 12])
        self.assertEqual(pictures["desktoptab-separator-normal-top"].getpixel((11, 0)), (204, 204, 204, 255))
        self.assertEqual(pictures["desktoptab-separator-normal-bottom"].getpixel((11, 11)), (184, 184, 184, 255))

    def test_a_tabs_label_padding_counts_its_end_strips(self):
        theme = self.themed_with_tabs(True)
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace("joined = true\n", "joined = true\nlabel_padding = 10\n"))
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        settings = (output / "share/themes/DesktopTheme/Kvantum/DesktopTheme.kvconfig").read_text()
        tab = settings[settings.index("[Tab]"):].split("\n[", 1)[0]
        self.assertIn("text.margin.left=4", tab)
        self.assertIn("text.margin.right=4", tab)

    def kvantum_output(self, theme):
        from xml.etree import ElementTree

        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        kvantum = output / "share/themes/DesktopTheme/Kvantum"
        svg = ElementTree.parse(kvantum / "DesktopTheme.svg").getroot()
        names = [element.get("id") for element in svg.iter() if element.get("id")]
        # kvantum takes one picture per name, a second one beside it is a mistake
        self.assertEqual(sorted(name for name in set(names) if names.count(name) > 1), [])
        return {element.get("id"): element for element in svg.iter() if element.get("id")}, \
            (kvantum / "DesktopTheme.kvconfig").read_text()

    def test_dialogs_stand_on_the_window_colour_with_words_alone_on_their_buttons(self):
        theme = self.themed_with_tabs(True)
        toml = theme / "theme.toml"
        # mojave light paints dialogs with a darker picture of its own
        toml.write_text(toml.read_text().replace('kvantum_base = "KvFlatLight"', 'kvantum_base = "KvMojaveLight"'))
        _, text = self.kvantum_output(theme)
        settings = configparser.ConfigParser(interpolation=None, strict=False)
        settings.read_string(text)
        self.assertEqual(settings["Window"]["interior"], "false")
        self.assertEqual(settings["Dialog"]["interior"], "false")
        self.assertEqual(settings["Hacks"]["iconless_pushbutton"], "true")

    def test_arrows_keep_their_look_under_the_pointer(self):
        elements, _ = self.kvantum_output(self.themed_with_tabs(True))
        focused = [name for name in elements if re.fullmatch(r"(flat-)?arrow-[a-z]+-focused", name)]
        self.assertTrue({"arrow-down-focused", "arrow-up-focused", "arrow-plus-focused"} <= set(focused))
        for name in focused:
            normal = elements[name.replace("-focused", "-normal")]
            with self.subTest(name=name):
                twin = dict(elements[name].attrib, id=normal.get("id"))
                self.assertEqual(twin, dict(normal.attrib))
                self.assertEqual(len(elements[name]), len(normal))

    def test_tooltips_take_the_themes_box(self):
        import base64
        from io import BytesIO

        from PIL import Image

        theme = self.themed_with_tabs(True)
        toml = theme / "theme.toml"
        # mojave light brings a tooltip picture of its own, which must go
        text = toml.read_text().replace('kvantum_base = "KvFlatLight"', 'kvantum_base = "KvMojaveLight"')
        toml.write_text(text + '\n[controls.tooltip]\ncolor = "#ffffc7f2"\ntext_color = "#000000"\npadding = 2\nedge = "#00000040"\n')
        elements, settings = self.kvantum_output(theme)
        colors = settings[settings.index("[GeneralColors]"):].split("\n[", 1)[0]
        self.assertIn("tooltip.base.color=#ffffc7f2", colors)
        self.assertIn("tooltip.text.color=#000000", colors)
        tooltip = settings[settings.index("[ToolTip]"):].split("\n[", 1)[0]
        # the edge line sits outside the padding, and kvantum's own shadow belongs to its own box
        for side in ("top", "bottom", "left", "right"):
            self.assertIn(f"frame.{side}=3", tooltip)
        general = settings[settings.index("[%General]"):].split("\n[", 1)[0]
        self.assertIn("\ntooltip_shadow_depth=0", general)
        pictures = {}
        for part in ("", "-top", "-left", "-bottomright"):
            data = elements[f"tooltip-normal{part}"].get("{http://www.w3.org/1999/xlink}href").split(",", 1)[1]
            pictures[part] = Image.open(BytesIO(base64.b64decode(data))).convert("RGBA")
        fill, edge = (255, 255, 199, 242), (0, 0, 0, 64)
        self.assertEqual(set(pictures[""].getdata()), {fill})
        self.assertEqual(pictures["-top"].size, (1, 3))
        self.assertEqual([pictures["-top"].getpixel((0, y)) for y in range(3)], [edge, fill, fill])
        self.assertEqual(pictures["-left"].getpixel((0, 0)), edge)
        self.assertEqual(pictures["-bottomright"].getpixel((2, 2)), edge)
        self.assertEqual(pictures["-bottomright"].getpixel((1, 1)), fill)
        scheme = (self.home / "app-theme" / "xdg" / "kdeglobals").read_text()
        block = scheme[scheme.index("[Colors:Tooltip]"):].split("\n\n", 1)[0]
        self.assertIn("BackgroundNormal=255,255,199", block)
        self.assertIn("ForegroundNormal=0,0,0", block)

    def test_scroll_bars_stay_in_place(self):
        _, settings = self.kvantum_output(self.themed_with_tabs(True))
        general = settings[settings.index("[%General]"):].split("\n[", 1)[0]
        self.assertIn("\ntransient_scrollbar=false\n", general + "\n")

    def test_tool_buttons_keep_their_arrows(self):
        # back and forward arrows and split button arrows all take this indicator size, older imports still hold the key
        theme = self.themed_with_tabs(True)
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text() + "\n[controls.tool_button]\nslice = [4, 6, 4, 6]\nhold_menu_arrow = false\n")
        _, settings = self.kvantum_output(theme)
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string(settings)
        for section in ("PanelButtonTool", "ToolbarButton"):
            with self.subTest(section=section):
                name, size = section, None
                while size is None and name in parser:
                    size = parser[name].get("indicator.size")
                    name = parser[name].get("inherits")
                self.assertGreaterEqual(int(size or 0), 8, f"section={section} indicator.size={size}")

    def themed_with_tool_buttons(self):
        """The tab theme with tool bar buttons, their inactive bezel, triangles and a raised label."""
        from PIL import Image

        theme = self.themed_with_tabs(True)
        pictures = theme / "images" / "controls"
        for name, grey in (("bezel", 200), ("bezel-inactive", 120), ("left", 10), ("left-dim", 90),
                           ("right", 20), ("right-dim", 100)):
            size = (32, 23) if name.startswith("bezel") else (9, 11)
            for suffix, density in (("", 1), ("@2x", 2)):
                Image.new("RGBA", (size[0] * density, size[1] * density), (grey, grey, grey, 255)).save(
                    pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text() + """
[controls.tool_button]
slice = [3, 6, 4, 6]
normal = "images/controls/bezel.png"
normal_inactive = "images/controls/bezel-inactive.png"
left_arrow = { normal = "images/controls/left.png", dimmed = "images/controls/left-dim.png" }
right_arrow = { normal = "images/controls/right.png", dimmed = "images/controls/right-dim.png" }
label = { normal = ["#2e2e2e", "#4d4d4d"], normal_inactive = ["#2e2e2e94", "#4d4d4d"], pressed = ["#333333", "#1a1a1a"], pressed_inactive = ["#2e2e2eb3", "#4d4d4d"], disabled = ["#2e2e2e94", "#4d4d4d"], disabled_inactive = ["#2e2e2e59", "#4d4d4d"], shadow = "#ffffff8c", shadow_inactive = "#ffffff4d" }
""")
        return theme

    def kvantum_sections(self, settings):
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string(settings)
        return parser

    def picture_grey(self, element):
        import base64
        from io import BytesIO

        from PIL import Image

        data = element.get("{http://www.w3.org/1999/xlink}href").split(",", 1)[1]
        with Image.open(BytesIO(base64.b64decode(data))).convert("RGBA") as image:
            return image.getpixel((image.width // 2, image.height // 2))[0]

    def test_tool_bar_button_labels_are_raised_text(self):
        _, settings = self.kvantum_output(self.themed_with_tool_buttons())
        parser = self.kvantum_sections(settings)
        wanted = {
            "text.normal.color": "#2e2e2e", "text.normal.bottom.color": "#4d4d4d",
            "text.normal.inactive.color": "#2e2e2e94", "text.normal.inactive.bottom.color": "#4d4d4d",
            "text.focus.color": "#2e2e2e", "text.focus.bottom.color": "#4d4d4d",
            "text.focus.inactive.color": "#2e2e2e94", "text.focus.inactive.bottom.color": "#4d4d4d",
            "text.press.color": "#333333", "text.press.bottom.color": "#1a1a1a",
            "text.press.inactive.color": "#2e2e2eb3", "text.press.inactive.bottom.color": "#4d4d4d",
            "text.toggle.color": "#333333", "text.toggle.bottom.color": "#1a1a1a",
            "text.toggle.inactive.color": "#2e2e2eb3", "text.toggle.inactive.bottom.color": "#4d4d4d",
            "text.disabled.color": "#2e2e2e94", "text.disabled.bottom.color": "#4d4d4d",
            "text.disabled.inactive.color": "#2e2e2e59", "text.disabled.inactive.bottom.color": "#4d4d4d",
            "text.shadow": "true", "text.shadow.xshift": "0", "text.shadow.yshift": "1", "text.shadow.depth": "1",
            "text.shadow.color": "#ffffff8c", "text.inactive.shadow.color": "#ffffff4d",
            # the base theme's faint shadow alpha would replace the shadow colour's own
            "text.shadow.alpha": "255",
            "text.smooth": "true",
        }
        for section in ("PanelButtonTool", "ToolbarButton"):
            with self.subTest(section=section):
                self.assertEqual({key: parser[section].get(key) for key in wanted}, wanted)
        # a button's normal label on a tool bar takes the bar's colours
        normal = {key: value for key, value in wanted.items() if key.startswith("text.normal.")}
        self.assertEqual({key: parser["Toolbar"].get(key) for key in normal}, normal)

    def test_the_pointer_over_a_control_leaves_its_label_alone(self):
        theme = self.themed_with_tool_buttons()
        toml = theme / "theme.toml"
        text = toml.read_text()
        self.assertIn('kvantum_base = "KvFlatLight"', text)
        for base in ("KvFlatLight", "KvMojaveLight", "KvMojave"):
            toml.write_text(text.replace('kvantum_base = "KvFlatLight"', f'kvantum_base = "{base}"'))
            parser = self.kvantum_sections(self.kvantum_output(theme)[1])
            for section in ("CheckBox", "RadioButton", "GroupBox", "ToolboxTab"):
                with self.subTest(base=base, section=section):
                    colors = parser[section]
                    self.assertIsNotNone(colors.get("text.normal.color"))
                    self.assertEqual(colors.get("text.focus.color"), colors["text.normal.color"])
                    self.assertEqual(colors.get("text.focus.inactive.color"), colors.get("text.normal.inactive.color"))

    def themed_with_smooth_labels(self, tab_keys=""):
        theme = self.themed_with_tool_buttons()
        toml = theme / "theme.toml"
        text = toml.read_text().replace('kvantum_base = "KvFlatLight"',
                                        'kvantum_base = "KvFlatLight"\nlabel_smoothing = "subpixel"')
        toml.write_text(text.replace('selected = "images/controls/tab-selected.png"',
                                     'selected = "images/controls/tab-selected.png"\n' + tab_keys))
        return theme

    def test_every_label_is_smooth_when_the_theme_asks(self):
        _, settings = self.kvantum_output(self.themed_with_smooth_labels())
        parser = self.kvantum_sections(settings)
        # a section that inherits must say it too, or a base theme's own value would win
        labelled = [name for name in parser.sections() if name not in ("%General", "GeneralColors", "Hacks")]
        self.assertTrue({"PanelButtonCommand", "ComboBox", "Tab", "CheckBox", "RadioButton", "MenuItem",
                         "HeaderSection", "PanelButtonTool", "ToolbarButton"} <= set(labelled))
        self.assertEqual({name: parser[name].get("text.smooth") for name in labelled},
                         {name: "true" for name in labelled})
        self.assertEqual([name for name in labelled if "text.smooth.thin" in parser[name]], [])
        unlabelled = [name for name in ("%General", "GeneralColors", "Hacks")
                      if "text.smooth" in parser[name] or "text.disabled.color" in parser[name]]
        self.assertEqual(unlabelled, [])
        # text a widget hands to the style whole, a plain label or a group's title
        self.assertEqual(parser["%General"].get("smooth_item_text"), "true")
        # kvantum hands a disabled label without a colour of its own to the toolkit's text
        greyed = parser["GeneralColors"]["disabled.text.color"]
        own = {name: parser[name].get("text.disabled.color") for name in labelled}
        self.assertEqual(own, {name: "#2e2e2e94" if name in ("PanelButtonTool", "ToolbarButton") else greyed
                               for name in labelled})

    def test_disabled_labels_take_the_themes_colour(self):
        theme = self.themed_with_smooth_labels()
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('label_smoothing = "subpixel"',
                                                 'label_smoothing = "subpixel"\ndisabled_text_color = "#808080"'))
        _, settings = self.kvantum_output(theme)
        parser = self.kvantum_sections(settings)
        self.assertEqual(parser["GeneralColors"]["disabled.text.color"], "#808080")
        self.assertEqual({name: parser[name]["text.disabled.color"] for name in ("PanelButtonCommand", "ComboBox", "Tab")},
                         {"PanelButtonCommand": "#808080", "ComboBox": "#808080", "Tab": "#808080"})

    def test_labels_stay_the_toolkits_own_without_the_key(self):
        _, settings = self.kvantum_output(self.themed_with_tool_buttons())
        parser = self.kvantum_sections(settings)
        smooth = sorted(name for name in parser.sections() if "text.smooth" in parser[name])
        self.assertEqual(smooth, ["PanelButtonTool", "ToolbarButton"])
        self.assertNotIn("smooth_item_text", parser["%General"])

    def gtk_label_rules(self, theme):
        """Each GTK version's rules for raised tool bar and header bar labels, by selector."""
        output = self.home / "app-theme-labels"
        self.run_script("make_app_theme.py", theme, output)
        found = {}
        for version in ("gtk-3.0", "gtk-4.0"):
            css = (output / "share/themes/DesktopTheme" / version / "gtk.css").read_text()
            self.assertNotIn("mavernix-smooth", css.replace("-GtkLabel-mavernix-smooth: 1;", ""))
            found[version] = dict(line.rstrip(" }").split(" { ") for line in css.splitlines()
                                  if " label { color: " in line and "text-shadow: " in line)
        return found

    def test_gtk3_tool_labels_ask_for_smooth_text_in_the_themes_colours(self):
        rules = self.gtk_label_rules(self.themed_with_smooth_labels())
        bar = ("headerbar button:not(.titlebutton):not(.close):not(.minimize):not(.maximize)"
               ":not(.suggested-action):not(.destructive-action)")
        tools = "toolbar toolbutton > button{0} label, toolbar toolbutton > box > button{0} label"
        fallback = "color: #3d3d3d; text-shadow: 0 1px rgba(255, 255, 255, 0.549);"
        wanted = {
            "": fallback + " -GtkLabel-mavernix-smooth: 1; border-top-color: #2e2e2e; border-bottom-color: #4d4d4d;"
                " outline-color: rgba(255, 255, 255, 0.549);",
            # the whole label is as see through as its top colour
            ":backdrop": "color: rgba(61, 61, 61, 0.58); text-shadow: 0 1px rgba(255, 255, 255, 0.302);"
                         " -GtkLabel-mavernix-smooth: 1; border-top-color: rgba(46, 46, 46, 0.58);"
                         " border-bottom-color: rgba(77, 77, 77, 0.58); outline-color: rgba(255, 255, 255, 0.302);",
        }
        for state, rule in wanted.items():
            with self.subTest(state=state):
                self.assertEqual(rules["gtk-3.0"].get(tools.format(state)), rule)
                self.assertEqual(rules["gtk-3.0"].get(f"{bar}{state} label"), rule)
        # every state names its colours beside the mark, so none is drawn in another state's
        self.assertEqual(len(rules["gtk-3.0"]), 12)
        unmarked = [selector for selector, rule in rules["gtk-3.0"].items()
                    if not all(key in rule for key in ("-GtkLabel-mavernix-smooth: 1;", "border-top-color: ",
                                                       "border-bottom-color: ", "outline-color: "))]
        self.assertEqual(unmarked, [])
        # gtk 4 knows no such property and would warn about it, so there two more shadows hold the colours,
        # too faint to see where nothing reads them
        marks = ", 0 0 rgba(46, 46, 46, 0.004), 0 0 rgba(77, 77, 77, 0.004);"
        for state, rule in wanted.items():
            with self.subTest(version="gtk-4.0", state=state):
                self.assertEqual(rules["gtk-4.0"].get(f"{bar}{state} label"), rule.split("; -GtkLabel")[0] + marks)
        self.assertEqual(len(rules["gtk-4.0"]), 6)
        unmarked = [selector for selector, rule in rules["gtk-4.0"].items()
                    if rule.count(", 0 0 rgba(") != 2 or not rule.endswith(", 0.004);") or "-GtkLabel" in rule
                    or "border-" in rule or "outline-color" in rule]
        self.assertEqual(unmarked, [])

    def test_a_smooth_label_without_a_shadow_names_none(self):
        theme = self.themed_with_smooth_labels()
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace(', shadow = "#ffffff8c", shadow_inactive = "#ffffff4d"', ""))
        found = self.gtk_label_rules(theme)
        rules = found["gtk-3.0"]
        self.assertEqual(len(rules), 12)
        self.assertEqual({rule.split("outline-color: ")[1] for rule in rules.values()}, {"transparent;"})
        # said outright, or the stock theme's own shadow would show
        self.assertEqual({rule.split("text-shadow: ")[1].split(";")[0] for rule in rules.values()}, {"none"})
        self.assertEqual(len(found["gtk-4.0"]), 6)
        self.assertEqual({rule.split("text-shadow: ")[1][:9] for rule in found["gtk-4.0"].values()}, {"0 0 rgba("})

    def test_gtk_tool_labels_stay_the_toolkits_own_without_the_key(self):
        rules = self.gtk_label_rules(self.themed_with_tool_buttons())
        self.assertEqual(len(rules["gtk-3.0"]), 12)
        for version, found in rules.items():
            marked = [selector for selector, rule in found.items() if "smooth" in rule or "border-" in rule
                      or "outline-color" in rule or " 0 0 " in rule]
            self.assertEqual(marked, [], version)

    def test_an_unknown_label_smoothing_is_refused_by_name(self):
        theme = self.themed_with_smooth_labels()
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('label_smoothing = "subpixel"', 'label_smoothing = "crisp"'))
        result = self.run_script("make_app_theme.py", theme, self.home / "app-theme", may_fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('label_smoothing is "crisp"', result.stderr)
        self.assertIn('"plain" or "subpixel"', result.stderr)

    def test_a_selected_tabs_label_keeps_its_stems_over_a_shadow(self):
        _, settings = self.kvantum_output(self.themed_with_smooth_labels(
            'selected_text_color = "#ffffff"\nselected_text_shadow = "#0000004d"\nselected_text_grown = false\n'))
        tab = self.kvantum_sections(settings)["Tab"]
        wanted = {"text.smooth": "true", "text.smooth.thin": "toggle", "text.toggle.color": "#ffffff",
                  "text.shadow": "true", "text.shadow.color": "#0000004d", "text.inactive.shadow.color": "#0000004d",
                  "text.shadow.xshift": "0", "text.shadow.yshift": "1", "text.shadow.depth": "1",
                  "text.shadow.alpha": "255"}
        self.assertEqual({key: tab.get(key) for key in wanted}, wanted)

    def test_a_selected_tabs_label_grows_like_the_rest_by_default(self):
        _, settings = self.kvantum_output(self.themed_with_smooth_labels('selected_text_color = "#ffffff"\n'))
        tab = self.kvantum_sections(settings)["Tab"]
        self.assertNotIn("text.smooth.thin", tab)
        self.assertEqual(tab.get("text.shadow"), "false")

    def test_tool_bar_buttons_fade_in_an_inactive_window(self):
        elements, _ = self.kvantum_output(self.themed_with_tool_buttons())
        for state in ("normal", "focused"):
            with self.subTest(state=state):
                self.assertEqual(self.picture_grey(elements[f"desktoptoolbutton-{state}-inactive"]), 120)
                self.assertEqual(self.picture_grey(elements[f"desktoptoolbutton-{state}"]), 200)
        # a click makes the window active, so a pressed button keeps its own look
        self.assertNotIn("desktoptoolbutton-pressed-inactive", elements)

    def test_tool_bar_buttons_follow_the_unified_size_rule(self):
        # 8 px from outer edge to content (Kvantum subtracts 1 px from PanelButtonTool margins),
        # at least 28 px wide (Calendar's "+"), and even min_height so odd 23 px art is not rounded to 24
        theme = self.themed_with_tool_buttons()
        toml = theme / "theme.toml"
        original = toml.read_text()
        for base, slice_edges, want_pad in (("KvFlatLight", [3, 6, 4, 6], "3"), ("KvMojaveLight", [3, 5, 4, 5], "4")):
            text = original.replace('kvantum_base = "KvFlatLight"', f'kvantum_base = "{base}"')
            text = text.replace("slice = [3, 6, 4, 6]", f"slice = {slice_edges}")
            toml.write_text(text)
            _, settings = self.kvantum_output(theme)
            parser = self.kvantum_sections(settings)
            for section in ("PanelButtonTool", "ToolbarButton"):
                with self.subTest(base=base, section=section):
                    self.assertEqual(parser[section].get("text.margin"), "true")
                    self.assertEqual(parser[section].get("text.margin.left"), want_pad)
                    self.assertEqual(parser[section].get("text.margin.right"), want_pad)
                    self.assertEqual(parser[section].get("text.margin.top"), "0")
                    self.assertEqual(parser[section].get("text.margin.bottom"), "0")
                    self.assertEqual(parser[section].get("min_width"), "28")
                    self.assertEqual(parser[section].get("min_height"), "22")
        # real Kvantum sizes: 32x23 for 16 px icon, 28 wide for 10 px glyph, 23 tall for text
        output = self.home / "app-theme-qt"
        toml.write_text(original.replace('kvantum_base = "KvFlatLight"', 'kvantum_base = "KvMojaveLight"'))
        self.run_script("make_app_theme.py", theme, output)
        config = self.home / "qt-cfg"
        (config / "Kvantum").mkdir(parents=True, exist_ok=True)
        shutil.copytree(output / "share" / "themes" / "DesktopTheme" / "Kvantum",
                        config / "Kvantum" / "DesktopTheme", dirs_exist_ok=True)
        (config / "Kvantum" / "kvantum.kvconfig").write_text("[General]\ntheme=DesktopTheme\n")
        probe = """
import sys
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QToolButton
app = QApplication(sys.argv)
w = QMainWindow(); tb = w.addToolBar("t")
b16 = QToolButton(); pm16 = QPixmap(16, 16); pm16.fill(Qt.black)
b16.setIcon(QIcon(pm16)); tb.addWidget(b16)
b10 = QToolButton(); pm10 = QPixmap(10, 10); pm10.fill(Qt.black)
b10.setIcon(QIcon(pm10)); b10.setIconSize(QSize(10, 10))
btxt = QToolButton(); btxt.setText("Show All"); tb.addWidget(btxt)
w.show(); app.processEvents()
for name, b in (("i16", b16), ("i10", b10), ("txt", btxt)):
    s = b.sizeHint()
    print(f"{name}={s.width()}x{s.height()}")
"""
        env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(config),
                   XDG_RUNTIME_DIR=str(self.home / "run"), QT_QPA_PLATFORM="offscreen",
                   QT_STYLE_OVERRIDE="kvantum", KDE_DEBUG="1", PULSE_SERVER="unix:/nonexistent")
        (self.home / "run").mkdir(exist_ok=True)
        ran = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        got = dict(line.split("=", 1) for line in ran.stdout.splitlines() if "=" in line)
        self.assertEqual(got.get("i16"), "32x23", got)
        self.assertTrue(got.get("i10", "").startswith("28x"), got)
        self.assertTrue(got.get("txt", "").endswith("x23"), got)

    def test_push_buttons_have_mavericks_height_no_shadow_and_trimmed_ends(self):
        from PIL import Image

        theme = self.home / "push-check"
        shutil.copytree(THEMES_DIR / "plain", theme)
        pictures = theme / "images" / "controls"
        pictures.mkdir(parents=True, exist_ok=True)
        # 48x22 button with 6 px clear margins left and right, like Sea Lion's button-box.png
        for name, colour in (("btn", (220, 220, 220, 255)), ("btn-def", (90, 150, 230, 255))):
            for suffix, density in (("", 1), ("@2x", 2)):
                canvas = Image.new("RGBA", (48 * density, 22 * density), (0, 0, 0, 0))
                fill = Image.new("RGBA", (36 * density, 22 * density), colour)
                canvas.paste(fill, (6 * density, 0))
                canvas.save(pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('kvantum_base = "KvFlatLight"', 'kvantum_base = "KvMojaveLight"') + """
[controls.button]
slice = [5, 20, 5, 20]
gtk_slice = [3, 20, 3, 20]
normal = "images/controls/btn.png"
pressed = "images/controls/btn.png"
disabled = "images/controls/btn.png"
default = "images/controls/btn-def.png"
default_pressed = "images/controls/btn-def.png"
""")
        elements, settings = self.kvantum_output(theme)
        parser = self.kvantum_sections(settings)
        cmd = parser["PanelButtonCommand"]
        self.assertEqual(cmd.get("text.shadow"), "false")
        self.assertEqual(cmd.get("text.normal.inactive.color"), "#202020")
        self.assertEqual(cmd.get("text.toggle.inactive.color"), "#202020")
        self.assertEqual(cmd.get("frame.top"), "3")
        self.assertEqual(cmd.get("frame.bottom"), "3")
        self.assertEqual(cmd.get("text.margin.left"), "9")
        self.assertEqual(cmd.get("text.margin.right"), "9")
        self.assertEqual(cmd.get("min_width"), "0")
        self.assertLessEqual(int(elements["button-normal-left"].get("width")), 6)
        self.assertEqual(self.picture_grey(elements["button-normal-left"]), 220)
        self.assertLessEqual(int(elements["button-default-normal-left"].get("width")), 6)

        output = self.home / "app-theme-push"
        self.run_script("make_app_theme.py", theme, output)
        config = self.home / "qt-push-cfg"
        (config / "Kvantum").mkdir(parents=True, exist_ok=True)
        shutil.copytree(output / "share" / "themes" / "DesktopTheme" / "Kvantum",
                        config / "Kvantum" / "DesktopTheme", dirs_exist_ok=True)
        (config / "Kvantum" / "kvantum.kvconfig").write_text("[General]\ntheme=DesktopTheme\n")
        probe = """
import sys
from PySide6.QtWidgets import QApplication, QPushButton
app = QApplication(sys.argv)
for name, label in (("cancel", "Cancel"), ("restore", "Restore Defaults...")):
    b = QPushButton(label)
    s = b.sizeHint()
    print(f"{name}={s.width()}x{s.height()}")
"""
        (self.home / "run").mkdir(exist_ok=True)
        env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(config),
                   XDG_RUNTIME_DIR=str(self.home / "run"), QT_QPA_PLATFORM="offscreen",
                   QT_STYLE_OVERRIDE="kvantum", KDE_DEBUG="1", PULSE_SERVER="unix:/nonexistent")
        ran = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        got = dict(line.split("=", 1) for line in ran.stdout.splitlines() if "=" in line)
        cw, ch = (int(v) for v in got["cancel"].split("x"))
        _, rh = (int(v) for v in got["restore"].split("x"))
        self.assertEqual(ch, 22, got)
        self.assertLessEqual(cw, 90, got)
        self.assertEqual(rh, 22, got)

    def test_combo_box_matches_mavericks_height_and_no_shadow(self):
        from PIL import Image

        theme = self.home / "combo-check"
        shutil.copytree(THEMES_DIR / "plain", theme)
        pictures = theme / "images" / "controls"
        pictures.mkdir(parents=True, exist_ok=True)
        # 29x25 popup with transparent outer margins (2, 1, 26, 23), like Sea Lion's popup.png
        for suffix, density in (("", 1), ("@2x", 2)):
            for name, grey in (("popup", 225), ("popup-pressed", 160)):
                canvas = Image.new("RGBA", (29 * density, 25 * density), (0, 0, 0, 0))
                fill = Image.new("RGBA", (24 * density, 22 * density), (grey, grey, grey, 255))
                canvas.paste(fill, (2 * density, 1 * density))
                canvas.save(pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('kvantum_base = "KvFlatLight"', 'kvantum_base = "KvMojaveLight"') + """
[controls.popup_button]
slice = [5, 16, 7, 6]
normal = "images/controls/popup.png"
pressed = "images/controls/popup-pressed.png"
includes_arrows = true
text_inset = 12
""")
        elements, settings = self.kvantum_output(theme)
        self.assertEqual(self.picture_grey(elements["desktoppopup-pressed"]), 225)
        self.assertEqual(self.picture_grey(elements["desktoppopup-toggled"]), 160)
        sections = self.kvantum_sections(settings)
        combo = sections["ComboBox"]
        self.assertEqual(sections["%General"].get("combo_focus_rect"), "false")
        self.assertEqual(combo.get("text.shadow"), "false")
        self.assertEqual(combo.get("text.toggle.inactive.color"), "#202020")
        self.assertEqual(combo.get("frame.top"), "3")
        self.assertEqual(combo.get("frame.bottom"), "3")
        self.assertEqual(combo.get("text.margin.left"), "7")

        output = self.home / "app-theme-combo"
        self.run_script("make_app_theme.py", theme, output)
        config = self.home / "qt-combo-cfg"
        (config / "Kvantum").mkdir(parents=True, exist_ok=True)
        shutil.copytree(output / "share" / "themes" / "DesktopTheme" / "Kvantum",
                        config / "Kvantum" / "DesktopTheme", dirs_exist_ok=True)
        (config / "Kvantum" / "kvantum.kvconfig").write_text("[General]\ntheme=DesktopTheme\n")
        probe = """
import sys
from PySide6.QtWidgets import QApplication, QComboBox
app = QApplication(sys.argv)
cb = QComboBox(); cb.addItem("Sea Lion")
s = cb.sizeHint()
print(f"combo={s.width()}x{s.height()}")
"""
        (self.home / "run").mkdir(exist_ok=True)
        env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(config),
                   XDG_RUNTIME_DIR=str(self.home / "run"), QT_QPA_PLATFORM="offscreen",
                   QT_STYLE_OVERRIDE="kvantum", KDE_DEBUG="1", PULSE_SERVER="unix:/nonexistent")
        ran = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        got = dict(line.split("=", 1) for line in ran.stdout.splitlines() if "=" in line)
        _, ch = (int(v) for v in got["combo"].split("x"))
        self.assertEqual(ch, 22, got)

    def test_tool_bar_buttons_carry_separators_and_mavericks_dropdown_arrow(self):
        import base64
        from PIL import Image

        theme = self.themed_with_tool_buttons()
        pictures = theme / "images" / "controls"
        for suffix, density in (("", 1), ("@2x", 2)):
            Image.new("RGBA", (1 * density, 20 * density), (150, 150, 150, 255)).save(
                pictures / f"tb-sep{suffix}.png")
            Image.new("RGBA", (1 * density, 20 * density), (210, 210, 210, 255)).save(
                pictures / f"tb-sep-inactive{suffix}.png")
            tri = Image.new("RGBA", (29 * density, 17 * density), (0, 0, 0, 0))
            tri.paste((40, 40, 40, 180), (16 * density, 6 * density, 23 * density, 13 * density))
            tri.save(pictures / f"down{suffix}.png")
            Image.new("RGBA", (24 * density, 23 * density), (180, 180, 180, 255)).save(
                pictures / f"combo{suffix}.png")
        toml = theme / "theme.toml"
        text = re.sub(r'^back_forward_separator\s*=.*$',
                      'back_forward_separator = { image = "images/controls/tb-sep.png" }\n'
                      'back_forward_separator_inactive = { image = "images/controls/tb-sep-inactive.png" }',
                      toml.read_text(), count=1, flags=re.M)
        toml.write_text(text + """
[controls.list_header]
slice = [1, 1, 1, 1]
normal = "images/controls/bezel.png"
separator = "images/controls/tb-sep.png"
down = "images/controls/down.png"

[controls.combo_box]
slice = [3, 6, 4, 3]
button = "images/controls/combo.png"
""")
        elements, raw_settings = self.kvantum_output(theme)
        settings = self.kvantum_sections(raw_settings)
        for ending in ("", "-top", "-bottom", "-inactive", "-inactive-top", "-inactive-bottom"):
            with self.subTest(sep=ending):
                self.assertIn(f"desktoptoolbutton-separator{ending}", elements)
        self.assertEqual(settings["PanelButtonTool"]["indicator.size"], "11")
        self.assertEqual(settings["DropDownButton"]["indicator.size"], "11")
        down_el = elements["desktoptoolarrow-down-normal"]
        # padded to the shared indicator square so Kvantum never scales the 7x5 triangle up to 11x11
        self.assertEqual((down_el.get("width"), down_el.get("height")), ("11", "11"))
        self.assertIn("desktoptoolarrow-down-normal-inactive", elements)
        href = next(v for k, v in down_el.attrib.items() if k.endswith("href"))
        with Image.open(io.BytesIO(base64.b64decode(href.split(",", 1)[1]))) as rendered:
            # padded to the shared indicator square so Kvantum never scales the 7x7 glyph up to 11x11
            self.assertEqual(rendered.size, (22, 22))
            x0, y0, x1, y1 = rendered.getchannel("A").getbbox()
            self.assertLessEqual(x1 - x0, 14)
            self.assertLessEqual(y1 - y0, 14)
        left_el = elements["desktoptoolarrow-left-normal"]
        self.assertEqual((left_el.get("width"), left_el.get("height")), ("11", "11"))

    def test_gtk3_headerbar_uses_mavericks_tool_buttons_and_joined_linked_groups(self):
        from PIL import Image

        theme = self.themed_with_tool_buttons()
        pictures = theme / "images" / "controls"
        for suffix, density in (("", 1), ("@2x", 2)):
            tri = Image.new("RGBA", (29 * density, 17 * density), (0, 0, 0, 0))
            tri.paste((40, 40, 40, 180), (16 * density, 6 * density, 23 * density, 13 * density))
            tri.save(pictures / f"down{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace(
            "[controls]\n",
            '[controls]\nfocus_ring = ["#79abdc", "#c6d7e7"]\n', 1) + """
[controls.list_header]
slice = [1, 1, 1, 1]
normal = "images/controls/bezel.png"
separator = "images/controls/bezel.png"
down = "images/controls/down.png"
""")
        output = self.home / "app-theme-hb3"
        self.run_script("make_app_theme.py", theme, output)
        gtk3 = output / "share" / "themes" / "DesktopTheme" / "gtk-3.0"
        css = (gtk3 / "gtk.css").read_text()
        self.assertIn("headerbar { min-height: 36px; }", css)
        self.assertIn("headerbar button:not(.titlebutton):not(.close):not(.minimize):not(.maximize)", css)
        self.assertIn("-join-first.png", css)
        self.assertIn("-join-middle.png", css)
        self.assertIn("-join-last.png", css)
        self.assertIn("headerbar .linked:not(.vertical) > button", css)
        self.assertTrue((gtk3 / "assets" / "bezel-join-middle.png").is_file())
        self.assertNotIn("background-image: linear-gradient(to bottom, #f6f6f6, #e8e8e8);", css)

    def test_gtk4_writes_libadwaita_overlay_and_mavericks_controls(self):
        from PIL import Image

        theme = self.themed_with_tool_buttons()
        pictures = theme / "images" / "controls"
        for suffix, density in (("", 1), ("@2x", 2)):
            canvas = Image.new("RGBA", (29 * density, 25 * density), (0, 0, 0, 0))
            canvas.paste((225, 225, 225, 255), (2 * density, 1 * density, 26 * density, 23 * density))
            canvas.save(pictures / f"popup{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text() + """
[controls.popup_button]
slice = [5, 16, 7, 6]
normal = "images/controls/popup.png"
includes_arrows = true
text_inset = 12
""")
        output = self.home / "app-theme-adw"
        self.run_script("make_app_theme.py", theme, output)
        gtk4 = output / "share" / "themes" / "DesktopTheme" / "gtk-4.0"
        overlay = gtk4 / "libadwaita.css"
        self.assertTrue(overlay.is_file(), "missing gtk-4.0/libadwaita.css")
        text = overlay.read_text()
        self.assertNotIn("@import", text)
        self.assertIn("--window-bg-color:", text)
        self.assertIn("--accent-bg-color:", text)
        self.assertIn("headerbar { min-height: 36px; }", text)
        self.assertIn("font-weight: normal;", text)
        self.assertIn("switch > slider", text)
        self.assertIn("headerbar button:not(.titlebutton):not(.close):not(.minimize):not(.maximize)", text)
        trimmed = gtk4 / "assets" / "popup-trim.png"
        self.assertTrue(trimmed.is_file(), "popup.png transparent margins were not trimmed for GTK")
        with Image.open(trimmed) as image:
            self.assertEqual(image.size, (24, 22))

    def themed_with_mavericks_controls(self):
        """The plain theme with a default button, stepper, combo button, scroll bar, list header and field states,
        each picture one grey so its element can be told by its colour."""
        from PIL import Image

        theme = self.home / "mavericks"
        shutil.copytree(THEMES_DIR / "plain", theme)
        pictures = theme / "images" / "controls"
        pictures.mkdir(parents=True, exist_ok=True)
        for name, size, grey in (("button", (48, 22), 230), ("default", (48, 22), 60), ("default-pressed", (48, 22), 40),
                                 ("default-asleep", (48, 22), 210), ("default-pulsed", (48, 22), 90),
                                 ("stepper", (19, 27), 150), ("stepper-up", (19, 27), 70), ("stepper-down", (19, 27), 80),
                                 ("combo", (24, 23), 140), ("thumb", (10, 11), 120), ("track", (15, 15), 245),
                                 ("thumb-across", (11, 10), 120), ("track-across", (15, 15), 245),
                                 ("header", (20, 17), 235), ("header-line", (1, 17), 180),
                                 ("bar", (20, 20), 220), ("fill", (32, 20), 100)):
            for suffix, density in (("", 1), ("@2x", 2)):
                image = Image.new("RGBA", (size[0] * density, size[1] * density), (grey, grey, grey, 255))
                if name == "combo":
                    # two clear rows of shadow room under the button
                    image.paste((0, 0, 0, 0), (0, 21 * density, 24 * density, 23 * density))
                image.save(pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        text = toml.read_text().replace('[controls]\n', '[controls]\ntext_selection = { color = "#b5d5ff", '
                                        'text_color = "#000000", color_inactive = "#d4d4d4" }\n'
                                        'focus_ring = ["#79abdc", "#c6d7e7"]\n', 1)
        text = text.replace('hover_fill = ["#00000014"]\n', 'hover_fill = ["#00000014"]\nunfocused = "#d4d4d4"\n'
                            'unfocused_text_color = "#000000"\n', 1)
        toml.write_text(text + """
[controls.button]
slice = [3, 6, 4, 6]
normal = "images/controls/button.png"
pressed = "images/controls/button.png"
disabled = "images/controls/button.png"
default = "images/controls/default.png"
default_pressed = "images/controls/default-pressed.png"
default_inactive = "images/controls/default-asleep.png"
default_pulsed = "images/controls/default-pulsed.png"
pulse_ms = 1000

[controls.stepper]
normal = "images/controls/stepper.png"
up_pressed = "images/controls/stepper-up.png"
down_pressed = "images/controls/stepper-down.png"

[controls.combo_box]
slice = [3, 6, 4, 3]
button = "images/controls/combo.png"

[controls.scroll_bar]
thumb_inset = [3, 2]
thumb = "images/controls/thumb.png"
track = "images/controls/track.png"
thumb_horizontal = "images/controls/thumb-across.png"
track_horizontal = "images/controls/track-across.png"

[controls.list_header]
slice = [0, 1, 1, 0]
normal = "images/controls/header.png"
separator = "images/controls/header-line.png"

[controls.progress_bar]
track = "images/controls/bar.png"
track_slice = [4, 4, 4, 4]
fill = "images/controls/fill.png"
shows_percentage = false
fill_speed = 30
""")
        return theme

    def picture_size(self, element):
        return float(element.get("width")), float(element.get("height"))

    def test_default_button_has_a_look_per_state_and_pulses(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        general = self.kvantum_sections(settings)["%General"]
        for state, grey in (("normal", 60), ("pressed", 40), ("normal-inactive", 210), ("pulsed", 90)):
            with self.subTest(state=state):
                self.assertEqual(self.picture_grey(elements[f"button-default-{state}"]), grey)
        self.assertEqual(general.get("default_button_pulse"), "1000")

    def test_spin_box_has_a_stepper_beside_its_field(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        general = self.kvantum_sections(settings)["%General"]
        self.assertEqual(self.picture_size(elements["stepper-up-normal"]), (19, 13))
        self.assertEqual(self.picture_size(elements["stepper-down-normal"]), (19, 14))
        # each half pressed alone takes its own picture
        self.assertEqual(self.picture_grey(elements["stepper-up-pressed"]), 70)
        self.assertEqual(self.picture_grey(elements["stepper-down-pressed"]), 80)
        self.assertEqual(self.picture_grey(elements["stepper-down-normal"]), 150)
        self.assertEqual({key: general.get(key) for key in ("spin_stepper_width", "spin_stepper_height",
                                                            "inline_spin_indicators", "vertical_spin_indicators")},
                         {"spin_stepper_width": "19", "spin_stepper_height": "27", "inline_spin_indicators": "false",
                          "vertical_spin_indicators": "false"})

    def test_editable_combo_keeps_its_button_level_with_the_field(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        general = self.kvantum_sections(settings)["%General"]
        self.assertEqual(general.get("combo_as_lineedit"), "true")
        self.assertEqual(general.get("combo_lineedit_button"), "true")
        # the clear rows under the picture are cut so the button ends where the field does
        self.assertEqual(self.picture_size(elements["desktopcombobutton-normal-bottom"])[1], 2)
        self.assertEqual(self.picture_size(elements["desktopcombobutton-normal"])[1], 21 - 3 - 2)

    def test_scroll_knob_is_upright_with_its_caps_at_the_ends(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        parser = self.kvantum_sections(settings)
        knob = parser["ScrollbarSlider"]
        self.assertEqual({key: knob.get(key) for key in ("frame.top", "frame.bottom", "frame.left", "frame.right")},
                         {"frame.top": "5", "frame.bottom": "5", "frame.left": "0", "frame.right": "0"})
        self.assertEqual(parser["%General"].get("scroll_width"), "15")
        # the inset is clear columns beside the knob, three before and two after
        self.assertEqual(self.picture_size(elements["desktopscrollknob-normal-top"]), (15, 5))

    def test_text_fields_get_their_selection_colours_and_ring(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        parser = self.kvantum_sections(settings)
        self.assertEqual({key: parser["GeneralColors"].get(key) for key in (
            "text.selection.color", "inactive.text.selection.color", "text.selection.text.color")},
            {"text.selection.color": "#b5d5ff", "inactive.text.selection.color": "#d4d4d4",
             "text.selection.text.color": "#000000"})
        self.assertEqual(parser["%General"].get("text_focus_ring"), "2")
        self.assertEqual(self.picture_size(elements["textfocusring-normal-top"])[1], 2)

    def test_progress_moves_without_a_percentage(self):
        _, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        general = self.kvantum_sections(settings)["%General"]
        self.assertEqual({key: general.get(key) for key in ("progressbar_fill_speed", "progressbar_busy_speed",
                                                            "textless_progressbar")},
                         {"progressbar_fill_speed": "30", "progressbar_busy_speed": "30",
                          "textless_progressbar": "true"})

    def test_a_pick_greys_out_of_focus_and_in_a_window_behind(self):
        elements, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        view = self.kvantum_sections(settings)["ItemView"]
        self.assertEqual(self.picture_grey(elements["itemview-pressed"]), 0x3a)
        for state in ("toggled", "pressed-inactive", "toggled-inactive"):
            with self.subTest(state=state):
                self.assertEqual(self.picture_grey(elements[f"itemview-{state}"]), 0xd4)
        self.assertEqual(view.get("text.press.color"), "#ffffff")
        self.assertEqual(view.get("text.toggle.color"), "#000000")

    def test_a_sorted_column_keeps_the_plain_header_and_arrows(self):
        from PIL import Image

        theme = self.themed_with_mavericks_controls()
        pictures = theme / "images" / "controls"
        for name, size, grey in (("header-sorted", (20, 17), 50), ("header-sorted-asleep", (20, 17), 55),
                                 ("arrow-up", (7, 6), 110), ("arrow-down", (7, 6), 111),
                                 ("arrow-sorted-up", (7, 6), 30), ("arrow-sorted-down", (7, 6), 31)):
            for suffix, density in (("", 1), ("@2x", 2)):
                Image.new("RGBA", (size[0] * density, size[1] * density), (grey, grey, grey, 255)).save(
                    pictures / f"{name}{suffix}.png")
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace('separator = "images/controls/header-line.png"\n',
                                                 'separator = "images/controls/header-line.png"\n'
                                                 'sorted = "images/controls/header-sorted.png"\n'
                                                 'sorted_inactive = "images/controls/header-sorted-asleep.png"\n'
                                                 'up = "images/controls/arrow-up.png"\n'
                                                 'down = "images/controls/arrow-down.png"\n'
                                                 'sorted_up = "images/controls/arrow-sorted-up.png"\n'
                                                 'sorted_down = "images/controls/arrow-sorted-down.png"\n', 1))
        elements, _ = self.kvantum_output(theme)
        # finder draws the column it sorts by like the others, with the plain arrow
        for state in ("toggled", "toggled-inactive", "pressed"):
            with self.subTest(state=state):
                self.assertEqual(self.picture_grey(elements[f"desktopheader-{state}"]), 235)
        for direction, grey in (("down", 110), ("up", 111)):
            for state in ("normal", "pressed", "toggled", "toggled-inactive"):
                with self.subTest(direction=direction, state=state):
                    self.assertEqual(self.picture_grey(elements[f"desktopheaderarrow-{direction}-{state}"]), grey)

    def test_header_labels_keep_their_colour_in_a_window_behind(self):
        _, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        header = self.kvantum_sections(settings)["HeaderSection"]
        for state in ("normal", "focus", "press", "toggle"):
            with self.subTest(state=state):
                self.assertEqual(header.get(f"text.{state}.inactive.color"), "#202020")

    def test_tool_bar_arrows_are_the_themes_triangles(self):
        elements, settings = self.kvantum_output(self.themed_with_tool_buttons())
        parser = self.kvantum_sections(settings)
        for section in ("PanelButtonTool", "ToolbarButton"):
            with self.subTest(section=section):
                self.assertEqual(parser[section].get("indicator.element"), "desktoptoolarrow")
                self.assertEqual(parser[section].get("indicator.size"), "11")
        for side, normal, dimmed in (("left", 10, 90), ("right", 20, 100)):
            for state in ("normal", "focused", "pressed", "toggled"):
                with self.subTest(side=side, state=state):
                    self.assertEqual(self.picture_grey(elements[f"desktoptoolarrow-{side}-{state}"]), normal)
                    self.assertEqual(self.picture_grey(elements[f"desktoptoolarrow-{side}-{state}-inactive"]), dimmed)
            self.assertEqual(self.picture_grey(elements[f"desktoptoolarrow-{side}-disabled"]), dimmed)
        # a menu button's arrow keeps the stock look under the new name
        for state in ("normal", "focused", "pressed", "disabled"):
            with self.subTest(arrow="down", state=state):
                stock = dict(elements[f"arrow-down-{state}"].attrib, id=None)
                self.assertEqual(dict(elements[f"desktoptoolarrow-down-{state}"].attrib, id=None), stock)

    def test_kvantum_keeps_state_animations_and_mavericks_focus_ring_enabled(self):
        # hover cross-fade and button Aqua focus rings are adapted in Kvantum, never disabled in config
        _, settings = self.kvantum_output(self.themed_with_mavericks_controls())
        parser = self.kvantum_sections(settings)
        self.assertEqual(parser["%General"].get("animate_states"), "true")
        self.assertEqual(parser["%General"].get("text_focus_ring"), "2")
        self.assertNotIn("Focus", parser)

    def test_toolbar_down_arrow_keeps_full_seven_by_seven_charcoal_triangle(self):
        # Mavericks Finder draws a 7x5 dark charcoal triangle plus emboss, never squished to 5x3
        from PIL import Image
        theme = self.themed_with_mavericks_controls()
        toml = theme / "theme.toml"
        toml.write_text(toml.read_text().replace(
            "[controls.list_header]\n", '[controls.list_header]\ndown = "images/controls/list-down.png"\n', 1))
        down = theme / "images" / "controls" / "list-down.png"
        down2 = theme / "images" / "controls" / "list-down@2x.png"
        src = Image.new("RGBA", (29, 17), (0, 0, 0, 0))
        for dy, width in enumerate((7, 5, 3, 3, 1)):
            start = 16 + (7 - width) // 2
            for x in range(start, start + width):
                src.putpixel((x, 6 + dy), (0, 0, 0, 102 if dy == 0 else 64))
        src.putpixel((19, 11), (255, 255, 255, 89))
        src.putpixel((19, 12), (255, 255, 255, 77))
        src.save(down)
        src.resize((58, 34), Image.NEAREST).save(down2)
        output = self.home / "arrow-out"
        self.run_script("make_app_theme.py", theme, output)
        glyph = Image.open(output / "share" / "themes" / "DesktopTheme" / "gtk-3.0" / "assets" /
                           f"{down.stem}-tool-glyph.png").convert("RGBA")
        self.assertEqual(glyph.size, (7, 7))
        dark_ys = [y for y in range(glyph.height) for x in range(glyph.width)
                   if glyph.getpixel((x, y))[3] >= 140 and max(glyph.getpixel((x, y))[:3]) < 120]
        self.assertEqual((min(dark_ys), max(dark_ys)), (0, 4))
        self.assertGreaterEqual(glyph.getpixel((3, 0))[3], 220)
        self.assertGreaterEqual(glyph.getpixel((3, 2))[3], 155)

    def test_gtk_menu_tool_buttons_have_no_inner_divider_and_focus_rings_cover_controls(self):
        theme = self.themed_with_mavericks_controls()
        output = self.home / "gtk-focus-ring"
        self.run_script("make_app_theme.py", theme, output)
        css3 = (output / "share" / "themes" / "DesktopTheme" / "gtk-3.0" / "gtk.css").read_text()
        css4 = (output / "share" / "themes" / "DesktopTheme" / "gtk-4.0" / "gtk.css").read_text()
        adw4 = (output / "share" / "themes" / "DesktopTheme" / "gtk-4.0" / "libadwaita.css").read_text()
        for snippet in (".mavernix-focus-visible button:not(.titlebutton)",
                        ".mavernix-focus-visible checkbutton:focus:not(:backdrop) check",
                        ".mavernix-focus-visible radiobutton:focus:not(:backdrop) radio",
                        ".mavernix-focus-visible switch:focus:not(:backdrop)",
                        "switch:hover > slider"):
            self.assertIn(snippet, css3)
        for text in (css4, adw4):
            for snippet in ("button:not(.titlebutton):not(.close):not(.minimize):not(.maximize):focus-visible:not(:backdrop)",
                            "checkbutton:focus-visible:not(:backdrop) > check",
                            "checkbutton:focus-visible:not(:backdrop) > radio",
                            "switch:focus-visible:not(:backdrop)",
                            "switch:hover > slider"):
                self.assertIn(snippet, text)
        tb_theme = self.themed_with_tool_buttons()
        tb_out = self.home / "gtk-tb-no-div"
        self.run_script("make_app_theme.py", tb_theme, tb_out)
        tb_css3 = (tb_out / "share" / "themes" / "DesktopTheme" / "gtk-3.0" / "gtk.css").read_text()
        self.assertIn("-seam-first.png", tb_css3)
        self.assertIn("mavernix-seg-first", tb_css3)
        self.assertIn("mavernix-seg-middle", tb_css3)
        self.assertIn("mavernix-seg-last", tb_css3)


    def test_tabs_that_are_not_joined_have_no_line(self):
        self.assertEqual(self.tab_separators(self.themed_with_tabs(False)), {})

    def test_a_theme_without_an_interface_font_writes_no_qt6ct_settings(self):
        theme = self.home / "themed"
        shutil.copytree(THEMES_DIR / "plain", theme)
        toml = theme / "theme.toml"
        toml.write_text(re.sub(r"^interface .*\n", "", toml.read_text(), count=1, flags=re.M))
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        self.assertFalse((output / "xdg" / "qt6ct").exists())

    def session_functions(self, *names, setup="", qt_theme="yes", environment=None):
        """Functions of configure-desktop on their own, with the settings stubbed."""
        source = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        pattern = "|".join(names)
        functions = "".join(re.findall(rf"^(?:{pattern})\(\) \{{.*?^\}}\n", source, re.M | re.S))
        state = self.home / "state"
        state.mkdir(exist_ok=True)
        output = self.home / "app-theme"
        script = (f"setting() {{ echo; }}\nconfig_flag() {{ echo {qt_theme}; }}\n{functions}"
                  f"app_theme={shlex.quote(str(output))}\nstate_dir={shlex.quote(str(state))}\n{setup}\n")
        runs = {key: value for key, value in os.environ.items() if not key.startswith("DESKTOP_")}
        runs.update(self.environment_for_link(), **(environment or {}))
        # a caller that ignores the hangup signal would hand that on, and a shell cannot trap it then
        return subprocess.run(["bash", "-c", script], check=True, env=runs, timeout=10, capture_output=True, text=True,
                              preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))

    def environment_for_link(self):
        return {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")}

    def desktop_environment(self, **options):
        self.session_functions("environment_line", "write_environment", setup="write_environment", **options)
        return (self.home / "state" / "desktop.env").read_text()

    def reload_steps(self, pid_file=True):
        state = self.home / "state"
        state.mkdir(parents=True, exist_ok=True)
        hup = self.home / "hup"
        # the stand in says when it listens, a signal sent before that would end it unheard
        ready = self.home / "ready"
        setup = f"""
order={shlex.quote(str(self.home / "order"))}
refresh_themes() {{ echo themes >> "$order"; }}
configure_everything() {{ echo configure >> "$order"; }}
tell_services() {{ echo services >> "$order"; }}
timeout 5 bash -c 'trap "echo hup > {hup}; exit 0" HUP; : > {ready}; while :; do sleep 0.05; done' &
shell=$!
{"echo $shell > " + shlex.quote(str(state / "shell.pid")) if pid_file else ""}
for _ in $(seq 100); do [[ -e {ready} ]] && break; sleep 0.05; done
apply_and_restart || echo "restart failed" >> "$order"
wait $shell || true
"""
        self.session_functions("apply_and_restart", "restart_shell", setup=setup)
        return (self.home / "order").read_text().split(), hup

    def test_a_reload_takes_theme_updates_then_settings_then_restarts_the_shell(self):
        order, hup = self.reload_steps()
        self.assertEqual(order, ["themes", "configure", "services"])
        self.assertEqual(hup.read_text().strip(), "hup")

    def test_a_reload_without_a_shell_number_says_so(self):
        order, hup = self.reload_steps(pid_file=False)
        self.assertEqual(order, ["themes", "configure", "services", "restart", "failed"])
        self.assertFalse(hup.exists())

    def test_a_reload_brings_an_imported_looks_words_up_to_date_too(self):
        scripts = self.home / "session"
        scripts.mkdir(parents=True)
        for name, status in (("refresh_desktops", 1), ("refresh_themes", 0)):
            (scripts / f"{name}.py").write_text(
                f"open({str(self.home / 'ran')!r}, 'a').write('{name}\\n')\nraise SystemExit({status})\n")
        # one that fails keeps the other from nothing, as at a login
        ran = self.session_functions("refresh_themes", setup=f"session_dir={shlex.quote(str(scripts))}\nset -e\nrefresh_themes")
        self.assertEqual((self.home / "ran").read_text().split(), ["refresh_desktops", "refresh_themes"])
        self.assertIn("desktops were not brought up to date", ran.stderr)
        self.assertNotIn("themes were not", ran.stderr)

    def test_the_reload_command_reaches_configure_desktop(self):
        command = (SESSION_SOURCE_DIR / "bin" / "mavernix-reload").read_text()
        self.assertIn('configure-desktop" reload', command)
        script = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        self.assertRegex(script, r"\nreload\)\n(.*\n)*?    apply_and_restart\n")

    def test_qt_takes_the_themes_font_through_qt6ct(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.assertIn("export QT_QPA_PLATFORMTHEME=qt6ct\n", self.desktop_environment())

    def test_no_qt6ct_settings_means_no_platform_theme(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        (self.home / "app-theme" / "xdg" / "qt6ct" / "qt6ct.conf").unlink()
        self.assertIn("unset QT_QPA_PLATFORMTHEME\n", self.desktop_environment())

    def test_a_user_who_turned_the_qt_theme_off_gets_no_platform_theme(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.assertIn("unset QT_QPA_PLATFORMTHEME\n", self.desktop_environment(qt_theme="no"))

    def locked_widget_styles(self, **options):
        self.desktop_environment(**options)
        settings = (self.home / "app-theme" / "xdg" / "kdeglobals").read_text().splitlines()
        return [(settings[index - 1], line) for index, line in enumerate(settings) if line.startswith("widgetStyle")]

    def test_the_desktops_widget_style_beats_one_plasma_left(self):
        # kde's quick programs without widgets read the style here, unlocked the user's Breeze wins
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.assertEqual(self.locked_widget_styles(), [("[KDE]", "widgetStyle[$i]=kvantum")])

    def test_a_user_who_turned_the_qt_theme_off_keeps_their_widget_style(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.assertEqual(self.locked_widget_styles(qt_theme="no"), [])

    def test_a_desktop_without_a_kvantum_theme_names_no_widget_style(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        shutil.rmtree(self.home / "app-theme" / "xdg" / "Kvantum")
        self.assertEqual(self.locked_widget_styles(), [])

    def link_settings(self, **options):
        return self.session_functions("link_qt6ct_settings", setup="link_qt6ct_settings", **options)

    def test_the_users_config_links_to_the_sessions_qt6ct_settings(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.link_settings()
        link = self.home / ".config" / "qt6ct" / "qt6ct.conf"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (self.home / "app-theme" / "xdg" / "qt6ct" / "qt6ct.conf").resolve())

    def test_a_qt6ct_file_of_the_users_own_stays_and_is_named(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        own = self.home / ".config" / "qt6ct" / "qt6ct.conf"
        own.parent.mkdir(parents=True)
        own.write_text("mine")
        done = self.link_settings()
        self.assertEqual(own.read_text(), "mine")
        self.assertFalse(own.is_symlink())
        self.assertIn(str(own), done.stderr)

    def test_a_nested_desktop_leaves_the_real_sessions_link_alone(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.link_settings(environment={"DESKTOP_NESTED": "1"})
        self.assertFalse((self.home / ".config" / "qt6ct" / "qt6ct.conf").exists())

    def link_driver_profile(self, nvidia=True, mode="compositor", **options):
        version = self.home / "nvidia-version"
        self.home.mkdir(parents=True, exist_ok=True)
        if nvidia:
            version.write_text("NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  620.73.04  Release Build\n")
        reads = self.home / "setting-reads"
        setup = (f"setting() {{ echo \"$*\" >> {shlex.quote(str(reads))}; echo {shlex.quote(mode)}; }}\n"
                 f"session_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                 f"nvidia_version_file={shlex.quote(str(version))}\nlink_driver_profile")
        (self.home / "state").mkdir(parents=True, exist_ok=True)
        return self.session_functions("link_driver_profile", setup=setup, **options)

    def program_entry(self, built=True):
        programs = self.home / "programs"
        programs.mkdir(parents=True, exist_ok=True)
        if built:
            (programs / "mavernix-progress").write_text("")
            (programs / "mavernix-progress").chmod(0o755)
        setup = f"setting() {{ echo \"$4\"; }}\nprogram_dir={shlex.quote(str(programs))}\nwrite_hidden_program_entry progress Progress utilities-terminal System\\;"
        self.session_functions("write_program_entry", "write_hidden_program_entry", setup=setup)
        return self.home / "state" / "share" / "applications" / "mavernix-progress.desktop"

    def test_a_hidden_program_entry_names_the_icon_but_stays_out_of_the_app_grid(self):
        lines = self.program_entry().read_text().splitlines()
        self.assertIn("Icon=utilities-terminal", lines)
        self.assertIn("NoDisplay=true", lines)

    def test_a_hidden_program_entry_is_not_written_for_a_program_not_built(self):
        self.assertFalse(self.program_entry(built=False).exists())

    def driver_profile_link(self, name="mavernix-job-timing"):
        return self.home / ".nv" / "nvidia-application-profiles-rc.d" / name

    def sessions_driver_profile(self, mode):
        return (SESSION_SOURCE_DIR / "nvidia" / f"{mode}-profile").resolve()

    def test_the_driver_profile_link_points_at_the_sessions_compositor_profile(self):
        done = self.link_driver_profile()
        link = self.driver_profile_link()
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), self.sessions_driver_profile("compositor"))
        self.assertIn("[driver_profile] state=on mode=compositor nvidia=620.73.04", done.stderr)

    def test_the_global_mode_links_the_profile_for_every_program(self):
        done = self.link_driver_profile(mode="global")
        self.assertEqual(self.driver_profile_link().resolve(), self.sessions_driver_profile("global"))
        self.assertIn("[driver_profile] state=on mode=global nvidia=620.73.04", done.stderr)

    def test_changing_the_mode_moves_the_link_at_the_next_login(self):
        self.link_driver_profile(mode="global")
        self.link_driver_profile(mode="compositor")
        self.assertEqual(self.driver_profile_link().resolve(), self.sessions_driver_profile("compositor"))

    def test_the_mode_is_read_from_the_nvidia_table(self):
        self.link_driver_profile()
        self.assertEqual((self.home / "setting-reads").read_text(), "config nvidia stop_job_timing compositor\n")

    def test_without_the_nvidia_driver_there_is_no_driver_profile(self):
        done = self.link_driver_profile(nvidia=False)
        self.assertFalse((self.home / ".nv").exists())
        self.assertIn("[driver_profile] state=off reason=no_nvidia", done.stderr)

    def test_the_off_mode_takes_the_driver_profile_away_at_the_next_login(self):
        for mode in ("compositor", "global"):
            with self.subTest(mode=mode):
                self.link_driver_profile(mode=mode)
                done = self.link_driver_profile(mode="off")
                self.assertFalse(self.driver_profile_link().is_symlink())
                self.assertFalse(self.driver_profile_link().exists())
                self.assertIn("[driver_profile] state=off reason=setting", done.stderr)

    def test_moving_to_another_gpu_takes_the_driver_profile_away(self):
        self.link_driver_profile(mode="global")
        (self.home / "nvidia-version").unlink()
        self.link_driver_profile(nvidia=False)
        self.assertFalse(self.driver_profile_link().is_symlink())

    def test_an_unknown_mode_is_refused_and_leaves_the_link_as_it_was(self):
        self.link_driver_profile(mode="global")
        done = self.link_driver_profile(mode="everything")
        self.assertEqual(self.driver_profile_link().resolve(), self.sessions_driver_profile("global"))
        self.assertIn("[driver_profile] refused: unknown stop_job_timing=everything", done.stderr)

    def test_the_old_compositor_link_goes_when_it_points_at_the_sessions_profile(self):
        old = self.driver_profile_link("mavernix-compositor")
        old.parent.mkdir(parents=True)
        old.symlink_to(self.sessions_driver_profile("compositor"))
        self.link_driver_profile(mode="global")
        self.assertFalse(old.is_symlink())
        self.assertEqual(self.driver_profile_link().resolve(), self.sessions_driver_profile("global"))

    def test_an_old_compositor_link_of_the_users_own_stays(self):
        old = self.driver_profile_link("mavernix-compositor")
        old.parent.mkdir(parents=True)
        mine = self.home / "mine"
        mine.write_text("{}")
        old.symlink_to(mine)
        self.link_driver_profile(mode="off")
        self.assertEqual(old.resolve(), mine.resolve())

    def test_the_off_mode_leaves_a_driver_profile_link_of_the_users_own(self):
        own = self.driver_profile_link()
        own.parent.mkdir(parents=True)
        mine = self.home / "mine"
        mine.write_text("{}")
        own.symlink_to(mine)
        self.link_driver_profile(mode="off")
        self.assertEqual(own.resolve(), mine.resolve())

    def test_the_shipped_config_keeps_the_compositor_mode(self):
        with open(CONFIG_DIR / "plain.toml", "rb") as f:
            nvidia = tomllib.load(f)["nvidia"]
        self.assertEqual(nvidia, {"stop_job_timing": "compositor"})

    def test_both_driver_profiles_are_installed(self):
        build = (SESSION_SOURCE_DIR / "meson.build").read_text()
        for mode in ("compositor", "global"):
            self.assertIn(f"'nvidia/{mode}-profile'", build)

    def test_the_global_profile_turns_off_gpu_job_logging_for_every_program(self):
        profile = json.loads((SESSION_SOURCE_DIR / "nvidia" / "global-profile").read_text())
        self.assertEqual([rule["pattern"] for rule in profile["rules"]], [{"feature": "true", "matches": ""}])
        self.assertEqual([p["name"] for p in profile["profiles"]], [profile["rules"][0]["profile"]])
        self.assertEqual(profile["profiles"][0]["settings"], [{"key": "GL4718a5", "value": 0}])

    def test_the_driver_profile_turns_off_gpu_job_logging_for_the_compositor_and_xwayland_alone(self):
        profile = json.loads((SESSION_SOURCE_DIR / "nvidia" / "compositor-profile").read_text())
        names = {rule["profile"] for rule in profile["rules"]}
        self.assertEqual(sorted((rule["pattern"]["feature"], rule["pattern"]["matches"]) for rule in profile["rules"]),
                         [("procname", "Xwayland"), ("procname", "wayfire")])
        self.assertEqual({p["name"] for p in profile["profiles"]}, names)
        for p in profile["profiles"]:
            self.assertEqual(p["settings"], [{"key": "GL4718a5", "value": 0}])

    def test_a_driver_profile_of_the_users_own_stays_and_is_named(self):
        own = self.driver_profile_link()
        own.parent.mkdir(parents=True)
        own.write_text("mine")
        done = self.link_driver_profile()
        self.assertEqual(own.read_text(), "mine")
        self.assertFalse(own.is_symlink())
        self.assertIn(str(own), done.stderr)

    def test_a_nested_desktop_leaves_the_users_driver_profiles_alone(self):
        self.link_driver_profile(environment={"DESKTOP_NESTED": "1"})
        self.assertFalse((self.home / ".nv").exists())

    def test_login_links_the_driver_profile_before_the_compositor_starts(self):
        source = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        everything = re.search(r"^configure_everything\(\) \{.*?^\}", source, re.M | re.S).group(0)
        self.assertIn("link_driver_profile", everything)

    def linked_mozilla_profile(self, **options):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        profile = self.home / ".config/thunderbird/abc"
        profile.mkdir(parents=True, exist_ok=True)
        (profile.parent / "profiles.ini").write_text("[Profile0]\nIsRelative=1\nPath=abc\n")
        setup = f"session_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\nlink_mozilla_style"
        self.session_functions("link_mozilla_style", setup=setup, **options)
        return profile / "chrome/mavernix"

    def test_mozilla_profiles_link_the_written_theme(self):
        link = self.linked_mozilla_profile()
        self.assertTrue((link / "mozilla/titlebar.css").is_file())
        self.assertIn("#toolbar-menubar { visibility: collapse !important; }",
                      (link / "mozilla/global-menu.css").read_text())

    def test_mozilla_profiles_lose_the_link_when_gtk_is_left_alone(self):
        link = self.linked_mozilla_profile()
        self.linked_mozilla_profile(qt_theme="no")
        self.assertFalse(link.is_symlink())

    def libreoffice_registry(self, themed=True, **options):
        if themed:
            self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        registry = self.home / ".config/libreoffice/4/user/registrymodifications.xcu"
        registry.parent.mkdir(parents=True, exist_ok=True)
        if not registry.exists():
            registry.write_text("<oor:items>\n</oor:items>\n")
        setup = f"session_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\nlink_libreoffice_style"
        self.session_functions("link_libreoffice_style", setup=setup, **options)
        return registry.read_text()

    def test_libreoffice_loses_its_tinted_rim_with_the_written_theme_and_gets_it_back_without(self):
        self.assertIn("NotebookbarColorTransparency", self.libreoffice_registry())
        self.assertEqual(self.libreoffice_registry(qt_theme="no"), "<oor:items>\n</oor:items>\n")

    def test_libreoffice_keeps_its_own_rim_when_no_theme_was_written(self):
        self.assertNotIn("NotebookbarColorTransparency", self.libreoffice_registry(themed=False))

    def test_a_nested_desktop_leaves_the_real_sessions_libreoffice_alone(self):
        self.assertEqual(self.libreoffice_registry(environment={"DESKTOP_NESTED": "1"}), "<oor:items>\n</oor:items>\n")

    def test_a_libreoffice_registry_that_cannot_be_read_does_not_stop_the_login(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        registry = self.home / ".config/libreoffice/4/user/registrymodifications.xcu"
        registry.parent.mkdir(parents=True)
        registry.write_bytes(b"\xff\xfe</oor:items>")
        setup = f"set -e\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\nlink_libreoffice_style\necho carried on"
        result = self.session_functions("link_libreoffice_style", setup=setup)
        self.assertIn("carried on", result.stdout)
        self.assertIn("configure-desktop", result.stderr)
        self.assertEqual(registry.read_bytes(), b"\xff\xfe</oor:items>")

    def libreoffice_launchers(self, setup_line="write_libreoffice_launchers", **options):
        log = self.home / "ran"
        self.home.mkdir(parents=True, exist_ok=True)
        setup = (f"python3() {{ echo \"$@\" >> {shlex.quote(str(log))}; return ${{FAILS:-0}}; }}\n"
                 f"session_dir=/session\n{setup_line}")
        result = self.session_functions("write_libreoffice_launchers", setup=setup, **options)
        return result, log.read_text() if log.exists() else ""

    def test_libreoffice_gets_its_launchers_in_the_sessions_folder_of_programs(self):
        _, ran = self.libreoffice_launchers()
        self.assertEqual(ran, f"/session/write_libreoffice_launchers.py {self.home / 'state' / 'bin'}\n")

    def test_libreoffice_loses_its_launchers_when_its_own_file_dialog_is_wanted(self):
        _, ran = self.libreoffice_launchers(qt_theme="no")
        self.assertEqual(ran, f"/session/write_libreoffice_launchers.py {self.home / 'state' / 'bin'} --off\n")

    def test_launchers_that_cannot_be_written_do_not_stop_the_login(self):
        result, _ = self.libreoffice_launchers("set -e\nwrite_libreoffice_launchers\necho carried on", environment={"FAILS": "1"})
        self.assertIn("carried on", result.stdout)
        self.assertIn("configure-desktop", result.stderr)

    def test_libreoffice_keeps_its_colour_icons_only_while_it_has_its_launchers(self):
        self.assertIn('oor:name="SymbolStyle" oor:op="fuse"><value>elementary', self.libreoffice_registry())
        self.assertNotIn("SymbolStyle", self.libreoffice_registry(qt_theme="no"))

    def test_setting_the_desktop_up_writes_libreoffices_launchers(self):
        source = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        steps = re.search(r"^configure_everything\(\) \{(.*?)^\}", source, re.M | re.S)[1].split()
        self.assertIn("write_libreoffice_launchers", steps)

    def steam_launchers(self, setup_line="take_steam_drops_out", **options):
        log = self.home / "ran"
        self.home.mkdir(parents=True, exist_ok=True)
        setup = (f"python3() {{ echo \"$@\" >> {shlex.quote(str(log))}; return ${{FAILS:-0}}; }}\n"
                 f"session_dir=/session\n{setup_line}")
        result = self.session_functions("take_steam_drops_out", setup=setup, **options)
        return result, log.read_text() if log.exists() else ""

    def test_every_setup_takes_the_old_steam_drops_out_of_steams_launchers(self):
        self.assertEqual(self.steam_launchers(qt_theme="yes")[1], "/session/undo_steam_drops.py\n")
        (self.home / "ran").unlink()
        self.assertEqual(self.steam_launchers(qt_theme="no")[1], "/session/undo_steam_drops.py\n")

    def test_a_nested_desktop_leaves_steams_launchers_alone(self):
        self.assertEqual(self.steam_launchers(environment={"DESKTOP_NESTED": "1"})[1], "")

    def test_steam_launchers_that_cannot_be_changed_do_not_stop_the_login(self):
        result, _ = self.steam_launchers("set -e\ntake_steam_drops_out\necho carried on", environment={"FAILS": "1"})
        self.assertIn("carried on", result.stdout)
        self.assertIn("configure-desktop", result.stderr)

    def test_setup_takes_the_old_steam_drops_out(self):
        source = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        steps = re.search(r"^configure_everything\(\) \{(.*?)^\}", source, re.M | re.S)[1].split()
        self.assertIn("take_steam_drops_out", steps)
        self.assertNotIn("steam_drops.py", source.replace("undo_steam_drops.py", ""))

    def test_writing_the_themes_sets_up_each_program_that_needs_its_own_step(self):
        steps = ("link_kvantum_theme", "link_qt6ct_settings", "link_mozilla_style", "link_gimp_style", "link_libreoffice_style",
                 "link_craft_style")
        stubs = "".join(f"{step}() {{ echo {step}; }}\n" for step in steps)
        self.home.mkdir(parents=True)
        setup = f"python3() {{ :; }}\n{stubs}session_dir=/nowhere\nwrite_application_themes"
        result = self.session_functions("write_application_themes", setup=setup)
        self.assertEqual(result.stdout.split(), list(steps))

        # the second login finds the written themes kept and still needs every step
        theme, scripts = self.home / "theme", self.home / "scripts"
        theme.mkdir()
        scripts.mkdir()
        (theme / "theme.toml").touch()
        for name in ("make_app_theme.py", "write_interface_settings.py", "craft_theme.py"):
            (scripts / name).touch()
        made = self.home / "made"
        setup = (f"setting() {{ [[ $1 == theme_directory ]] && echo {shlex.quote(str(theme))} || echo; }}\n"
                 f"python3() {{ mkdir -p \"$3/share\"; echo made >> {shlex.quote(str(made))}; }}\n"
                 f"{stubs}session_dir={shlex.quote(str(scripts))}\nwrite_application_themes")
        cached = {"XDG_CACHE_HOME": str(self.home / "cache")}
        for writes in (1, 1):
            result = self.session_functions("write_application_themes", setup=setup, environment=cached)
            self.assertEqual((result.stdout.split(), made.read_text().count("made")), (list(steps), writes))
        (scripts / "craft_theme.py").write_text("changed")
        self.session_functions("write_application_themes", setup=setup, environment=cached)
        self.assertEqual(made.read_text().count("made"), 2)

    def craft_theme(self, setup="link_craft_style", **options):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        setup = f"set -e\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\nunset CRAFT_SUITE_DIR\n{setup}\necho carried on"
        result = self.session_functions("link_craft_style", setup=setup, **options)
        self.assertIn("carried on", result.stdout)
        return self.home / ".config/ArtCraft/themes/library/mavernix.json", result

    def test_the_craft_apps_get_the_written_theme_and_lose_it_without(self):
        self.assertTrue(self.craft_theme()[0].exists())
        self.assertFalse(self.craft_theme(qt_theme="no")[0].exists())
        self.assertTrue(self.craft_theme()[0].exists())
        self.assertFalse(self.craft_theme(setup="rm -r \"$app_theme\"\nlink_craft_style")[0].exists())

    def test_a_nested_desktop_leaves_the_real_sessions_craft_apps_alone(self):
        self.assertFalse(self.craft_theme(environment={"DESKTOP_NESTED": "1"})[0].exists())

    def test_a_selection_of_the_craft_apps_that_cannot_be_read_does_not_stop_the_login(self):
        selection = self.home / ".config/ArtCraft/themes/selection.json"
        selection.parent.mkdir(parents=True)
        selection.write_text("{")
        library, result = self.craft_theme()
        self.assertFalse(library.exists())
        self.assertIn("configure-desktop", result.stderr)

    def test_every_script_the_login_runs_is_installed(self):
        run = set(re.findall(r'\$session_dir/(\w+\.py)', (SESSION_SOURCE_DIR / "configure-desktop").read_text()))
        build = (SESSION_SOURCE_DIR / "meson.build").read_text()
        self.assertIn("link_libreoffice_style.py", run)
        self.assertIn("craft_theme.py", run)
        self.assertEqual([name for name in sorted(run) if f"'{name}'" not in build], [])

    def linked_reaper(self, built=True, **options):
        folder = self.home / ".config/REAPER"
        folder.mkdir(parents=True, exist_ok=True)
        library = self.home / "lib"
        (library / "reaper").mkdir(parents=True, exist_ok=True)
        for name in ("reaper_mavernix_menu.so", "reaper_mavernix_files.so"):
            plugin = library / "reaper" / name
            plugin.touch() if built else plugin.unlink(missing_ok=True)
        setup = (f"session_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                 f"library_dir={shlex.quote(str(library))}\nlink_reaper_menu")
        self.session_functions("link_reaper_menu", setup=setup, **options)
        return folder / "UserPlugins/reaper_mavernix_menu.so"

    def test_reaper_gets_the_built_plugin(self):
        self.assertTrue(self.linked_reaper().is_symlink())

    def test_the_menu_opt_out_reaches_reaper(self):
        link = self.linked_reaper()
        self.linked_reaper(environment={"MAVERNIX_GLOBAL_MENU": "0"})
        self.assertFalse(link.is_symlink())

    def test_reaper_gets_the_file_dialogs_without_the_menu(self):
        files = self.linked_reaper(environment={"MAVERNIX_GLOBAL_MENU": "0"}).parent / "reaper_mavernix_files.so"
        self.assertTrue(files.is_symlink())
        self.linked_reaper(built=False)
        self.assertFalse(files.is_symlink())

    def test_a_missing_plugin_gives_reaper_its_bar_back(self):
        link = self.linked_reaper()
        self.linked_reaper(built=False)
        self.assertFalse(link.is_symlink())

    def test_a_bad_reaper_theme_does_not_stop_the_desktop(self):
        link = self.linked_reaper()
        (link.parent.parent / "libSwell-user.colortheme").write_bytes(b"\xff\xfe")
        library = self.home / "lib"
        setup = (f"set -e\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                 f"library_dir={shlex.quote(str(library))}\nlink_reaper_menu\necho carried on")
        result = self.session_functions("link_reaper_menu", setup=setup)
        self.assertIn("carried on", result.stdout)
        self.assertIn("configure-desktop", result.stderr)

    def rom_previews(self, rc_text, environment=None):
        rc = self.home / ".config/dolphinrc"
        rc.parent.mkdir(parents=True, exist_ok=True)
        if rc_text is None:
            rc.mkdir()
        else:
            rc.write_text(rc_text)
        setup = (f"set -euo pipefail\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                 f"enable_rom_previews\necho carried on")
        runs = {"XDG_STATE_HOME": str(self.home / ".local/state"), **(environment or {})}
        return self.session_functions("enable_rom_previews", setup=setup, environment=runs), rc

    def test_dolphins_own_preview_list_gets_the_cartridges(self):
        result, rc = self.rom_previews("[PreviewSettings]\nPlugins=imagethumbnail,opendocumentthumbnail\n")
        self.assertIn("carried on", result.stdout)
        self.assertEqual(rc.read_text(), "[PreviewSettings]\nPlugins=imagethumbnail,mavernix-office,mavernix-n64\n")
        self.assertTrue((self.home / ".local/state/mavernix/office-previews-added").exists())
        self.assertTrue((self.home / ".local/state/mavernix/n64-previews-added").exists())

    def test_an_unreadable_dolphinrc_does_not_stop_the_desktop(self):
        result, _ = self.rom_previews(None)
        self.assertIn("carried on", result.stdout)
        self.assertIn("configure-desktop", result.stderr)

    def test_a_nested_desktop_leaves_dolphin_alone(self):
        text = "[PreviewSettings]\nPlugins=imagethumbnail\n"
        _, rc = self.rom_previews(text, environment={"DESKTOP_NESTED": "1"})
        self.assertEqual(rc.read_text(), text)

    def exported_greeter_look(self, settings=None, environment=None):
        inbox = self.home / "inbox"
        (inbox / "ada").mkdir(parents=True, exist_ok=True)
        state = self.home / "state"
        state.mkdir(exist_ok=True)
        (state / "session.ini").write_text("[input]\nxkb_layout = no\n\n[output:DP-1]\nscale = 1\n")
        (state / "shell.json").write_text(settings if settings is not None else json.dumps({
            "theme": {"theme": {"name": "Plain"}, "cursors": {}}, "theme_directory": str(THEMES_DIR / "plain"),
            "config": {"display": {"main_screen": "DP-1"}}, "user": {"name": "ada"}}))
        setup = (f"set -euo pipefail\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                 f"shell_settings=$state_dir/shell.json\ncompositor_settings=$state_dir/session.ini\n"
                 f"login_log=$state_dir/login.log\nunset WLR_DRM_DEVICES\nexport_greeter_look wait\necho carried on")
        runs = {"USER": "ada", "MAVERNIX_GREETER_INBOX_ROOT": str(inbox), **(environment or {})}
        result = self.session_functions("export_greeter_look", setup=setup, environment=runs)
        return result, inbox / "ada"

    def test_the_login_screen_gets_the_look_without_a_gpu_choice(self):
        result, inbox = self.exported_greeter_look()
        self.assertIn("carried on", result.stdout)
        look = json.loads((inbox / "snapshot" / "theme.json").read_text())
        self.assertEqual((look["id"], look["keyboard"]), ("plain", {"layout": "no"}))
        self.assertNotIn("drm_driver", look["display"])

    def test_a_broken_settings_file_does_not_stop_the_desktop(self):
        result, inbox = self.exported_greeter_look(settings="{")
        self.assertIn("carried on", result.stdout)
        self.assertIn("login screen keeps its old look", result.stderr)
        self.assertFalse((inbox / "snapshot").exists())

    def test_no_inbox_no_export(self):
        result, inbox = self.exported_greeter_look(environment={"MAVERNIX_GREETER_INBOX_ROOT": str(self.home / "none")})
        self.assertIn("carried on", result.stdout)
        self.assertFalse((inbox / "snapshot").exists())

    def test_a_nested_desktop_leaves_reaper_alone(self):
        self.assertFalse(self.linked_reaper(environment={"DESKTOP_NESTED": "1"}).is_symlink())

    def test_a_nested_desktop_leaves_mozilla_profiles_alone(self):
        link = self.linked_mozilla_profile(environment={"DESKTOP_NESTED": "1"})
        self.assertFalse(link.exists())

    def test_a_link_left_by_an_earlier_theme_goes_when_there_is_no_font(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        self.link_settings()
        (self.home / "app-theme" / "xdg" / "qt6ct" / "qt6ct.conf").unlink()
        self.link_settings()
        self.assertFalse((self.home / ".config" / "qt6ct" / "qt6ct.conf").is_symlink())

    def source_list_environment(self, controls):
        self.home.mkdir(parents=True, exist_ok=True)
        settings = self.home / "settings.json"
        settings.write_text(json.dumps({"theme": {"controls": controls}}))
        self.session_functions("environment_line", "list_setting", "write_environment",
                               setup=f"shell_settings={shlex.quote(str(settings))}\nwrite_environment")
        return (self.home / "state" / "desktop.env").read_text()

    def test_side_bar_lists_the_theme_names_stay_lit_with_their_window(self):
        text = self.source_list_environment({"selected_item": {"source_lists": ["KFilePlacesView", "KateFileTree"]}})
        self.assertIn("export QT_WINDOW_SELECTION_VIEWS=KFilePlacesView\\,KateFileTree\n", text)
        self.assertEqual(subprocess.run(["bash", "-c", f"{text}\nprintf %s \"$QT_WINDOW_SELECTION_VIEWS\""],
                                        capture_output=True, text=True, timeout=10).stdout,
                         "KFilePlacesView,KateFileTree")

    def test_a_theme_without_side_bar_lists_names_none(self):
        for controls in ({}, {"selected_item": {"fill": ["#3a6ea5"]}}, {"selected_item": {"source_lists": []}}):
            with self.subTest(controls=controls):
                self.assertIn("unset QT_WINDOW_SELECTION_VIEWS\n", self.source_list_environment(controls))

    def test_services_and_logins_carry_the_side_bar_lists(self):
        for script in ("configure-desktop", "start-desktop", "at_login.py"):
            with self.subTest(script=script):
                self.assertIn("QT_WINDOW_SELECTION_VIEWS", (SESSION_SOURCE_DIR / script).read_text())

    def test_sea_lion_names_finders_side_bars(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_theme
        with open(LOOKS_DIR / "sea-lion" / "updates.toml", "rb") as file:
            updates = {update["revision"]: update for update in tomllib.load(file)["update"]}
        made = tomllib.loads(make_theme.SOURCE_LISTS_LINE)["source_lists"]
        self.assertEqual(made, ["KFilePlacesView", "KateFileTree"])
        self.assertNotIn("themes", updates[26])
        self.assertEqual(updates[26]["settings"], {"controls.selected_item": {"source_lists": made}})

    def test_services_and_logins_carry_the_platform_theme(self):
        for script in ("configure-desktop", "start-desktop", "at_login.py"):
            with self.subTest(script=script):
                self.assertIn("QT_QPA_PLATFORMTHEME", (SESSION_SOURCE_DIR / script).read_text())

    def test_default_scheme_is_the_themes(self):
        # A KDE program set to "Default" takes Breeze's scheme by its file
        # name; the session's own copy of that name must hold the theme's.
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        schemes = output / "share" / "color-schemes"

        def colours(path):
            scheme = configparser.ConfigParser(interpolation=None, strict=False)
            scheme.optionxform = str
            scheme.read(path)
            return {name: dict(scheme[name]) for name in scheme.sections() if name.startswith("Colors:")}

        theme = colours(schemes / "DesktopTheme.colors")
        self.assertIn("Colors:View", theme)
        for name in ("BreezeLight", "BreezeDark"):
            with self.subTest(scheme=name):
                self.assertEqual(colours(schemes / f"{name}.colors"), theme)

    def test_the_picked_icon_theme_is_locked_over_plasmas(self):
        # Unlocked, a Plasma user's ~/.config/kdeglobals wins and KDE programs
        # alone show Plasma's icons.
        icons = self.home / "data-dir" / "icons" / "Papirus"
        icons.mkdir(parents=True)
        (icons / "index.theme").write_text("[Icon Theme]\nName=Papirus\n")
        self.environment["XDG_DATA_DIRS"] = str(self.home / "data-dir")
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output, "--icon-theme", "Papirus")
        written = (output / "xdg" / "kdeglobals").read_text().splitlines()
        self.assertEqual(written[:2], ["[Icons]", "Theme[$i]=Papirus"])
        self.assertIn("gtk-icon-theme-name=Papirus",
                      (output / "xdg" / "gtk-3.0" / "settings.ini").read_text().splitlines())


class TestDefaultPrograms(SessionTestCase):
    def written_kdeglobals(self, config):
        settings = self.home / "shell.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        if config is None:
            self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", settings)
        else:
            settings.write_text(json.dumps({"config": config}))
        output = self.home / "default-programs"
        self.run_script("make_default_programs.py", settings, output)
        written = output / "kdeglobals"
        return written.read_text().splitlines() if written.exists() else None

    def test_kde_programs_open_the_terminal_super_enter_opens(self):
        # unlocked, a terminal plasma left in the user's kdeglobals wins
        self.assertEqual(self.written_kdeglobals(None),
                         ["[General]", "TerminalApplication[$i]=foot", "TerminalService[$i]="])

    def test_a_terminal_command_keeps_its_words(self):
        config = {"commands": {"terminal": {"key": "<super> KEY_ENTER", "run": ["foot", "-e", "tmux new"]}}}
        self.assertIn("TerminalApplication[$i]=foot -e 'tmux new'", self.written_kdeglobals(config) or [])

    def test_a_terminal_command_that_is_not_a_list_is_refused(self):
        settings = self.home / "shell.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"config": {"commands": {"terminal": {"run": "foot"}}}}))
        result = self.run_script("make_default_programs.py", settings, self.home / "out", may_fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[commands] terminal", result.stderr)

    def test_without_a_terminal_command_kde_keeps_its_own(self):
        self.assertIsNone(self.written_kdeglobals({"commands": {}}))

    def test_a_removed_terminal_command_leaves_kde_its_own(self):
        # Settings removes a command by writing null in its place
        self.assertIsNone(self.written_kdeglobals({"commands": {"terminal": None}}))

    def test_a_terminal_picked_in_settings_reaches_kde_programs_without_a_new_login(self):
        source = (SESSION_SOURCE_DIR / "configure-desktop").read_text()
        step = re.search(r"^choices\)\n(.*?)^    ;;", source, re.M | re.S)[1]
        writer = re.search(r"^write_default_programs\(\) \{.*?^\}\n", source, re.M | re.S)[0]
        others = "".join(f"{name}() {{ :; }}\n" for name in
                         ("read_current", "write_compositor_settings", "write_interface_settings", "export_greeter_look"))
        state = self.home / "state"
        state.mkdir(parents=True)
        choices = self.home / ".config" / "mavernix" / "plain.json"
        choices.parent.mkdir(parents=True)
        for run in (["kwi"], ["through-tunnel", "alacritty"]):
            choices.write_text(json.dumps({"commands": {"terminal": {"key": "<super> KEY_ENTER", "run": run}}}))
            script = (f"set -euo pipefail\n{others}{writer}set -- choices {shlex.quote(str(state))}\nstate_dir=$2\n"
                      f"shell_settings=$state_dir/shell.json\nsession_dir={shlex.quote(str(SESSION_SOURCE_DIR))}\n"
                      f"config={shlex.quote(str(CONFIG_DIR / 'plain.toml'))}\n{step}")
            subprocess.run(["bash", "-c", script], check=True, env=self.environment, timeout=30, capture_output=True)
            written = state / "default-programs" / "kdeglobals"
            self.assertTrue(written.exists(), "the settings change wrote no programs for KDE")
            self.assertIn(f"TerminalApplication[$i]={shlex.join(run)}", written.read_text().splitlines())


class TestCsdFrames(SessionTestCase):
    FLOATING = ("window.csd:not(.popup):not(.maximized):not(.fullscreen):not(.tiled)"
                ":not(.tiled-top):not(.tiled-right):not(.tiled-bottom):not(.tiled-left)")

    def written(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        return output / "share" / "themes" / "DesktopTheme"

    def rule(self, text, selector):
        found = re.search(re.escape(selector) + r" \{([^}]*)\}", text)
        self.assertIsNotNone(found, f"no rule for {selector} in {text[-800:]}")
        return found.group(1)

    def test_floating_csd_windows_take_the_frames_corner_radii(self):
        theme = self.written()
        for version in ("gtk-3.0", "gtk-4.0"):
            css = (theme / version / "gtk.css").read_text()
            self.assertIn("border-radius: 5px 5px 0px 0px;", self.rule(css, f"{self.FLOATING} decoration"))
            title = self.rule(css, f"{self.FLOATING} headerbar, {self.FLOATING} .titlebar")
            self.assertIn("border-top-left-radius: 5px;", title)
            self.assertIn("border-top-right-radius: 5px;", title)


class TestHeaderBarLooks(SessionTestCase):
    """A header bar under the desktop's own title bar continues it as a tool bar, one that draws its own frame looks like the desktop's title bar."""
    TITLE_BAR = {
        "background": {"gradient": ["#ebebeb", "#d2d2d2", "#b4b4b4"], "positions": [0, 0.5, 1]},
        "background_inactive": {"color": "#fafafa"},
        "separator": ["#00000066"], "separator_inactive": ["#00000040"],
        "highlight": ["#ffffff4d"], "highlight_inactive": ["#ffffff4d"],
        "title_color": "#000000", "title_color_inactive": "#000000a1",
    }
    TOOL_BAR = {"fill": ["#d1d1d1", "#b0b0b0"], "bottom_line": "#696969",
                "fill_inactive": ["#eeeeee", "#e0e0e0"], "bottom_line_inactive": "#a6a6a6"}

    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
        finally:
            del sys.path[:2]
        self.make = make_app_theme

    def rules(self, theme, version="gtk-3.0"):
        css, _ = self.make.gtk_css(theme, self.home, version)
        return {selector.strip(): body for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", css)}

    def body(self, rules, selector):
        found = [body for selectors, body in rules.items() if selector in [s.strip() for s in selectors.split(",")]]
        self.assertEqual(len(found), 1, f"selector={selector!r} rules={len(found)} selectors={list(rules)[-12:]}")
        return found[0]

    def test_a_framed_programs_bar_takes_the_tool_bar_fill_and_line(self):
        rules = self.rules({"controls": {"tool_bar": self.TOOL_BAR}})
        active = self.body(rules, ".mavernix-ssd headerbar.titlebar")
        self.assertIn("background-image: linear-gradient(to bottom, #d1d1d1, #b0b0b0);", active)
        self.assertIn("border-bottom: 1px solid #696969;", active)
        # the stock bar's white top line would cut it off from our title bar above
        self.assertIn("box-shadow: none;", active)
        self.assertIn("border-top: none;", active)
        inactive = self.body(rules, ".mavernix-ssd headerbar.titlebar:backdrop")
        self.assertIn("background-image: linear-gradient(to bottom, #eeeeee, #e0e0e0);", inactive)
        self.assertIn("border-bottom: 1px solid #a6a6a6;", inactive)

    def test_only_gtk3_bars_are_framed(self):
        rules = self.rules({"controls": {"tool_bar": self.TOOL_BAR}}, "gtk-4.0")
        self.assertFalse([s for s in rules if ".mavernix-ssd" in s], list(rules))

    def test_without_a_tool_bar_the_framed_bar_keeps_the_stock_look(self):
        rules = self.rules({"controls": {}, "window": {"titlebar": self.TITLE_BAR}})
        self.assertFalse([s for s in rules if ".mavernix-ssd" in s], list(rules))

    def test_a_bar_with_its_own_frame_takes_the_title_bar_look(self):
        for version in ("gtk-3.0", "gtk-4.0"):
            rules = self.rules({"controls": {}, "window": {"titlebar": self.TITLE_BAR}}, version)
            active = self.body(rules, "window.csd headerbar.titlebar")
            self.assertIn("background-image: linear-gradient(to bottom, #ebebeb 0%, #d2d2d2 50%, #b4b4b4 100%);", active)
            self.assertIn("border-bottom: 1px solid rgba(0, 0, 0, 0.4);", active)
            self.assertIn("box-shadow: inset 0 1px rgba(255, 255, 255, 0.302);", active)
            self.assertIn("color: #000000;", self.body(rules, "window.csd headerbar.titlebar .title"))
            inactive = self.body(rules, "window.csd headerbar.titlebar:backdrop")
            self.assertIn("background-image: linear-gradient(to bottom, #fafafa, #fafafa);", inactive)
            self.assertIn("border-bottom: 1px solid rgba(0, 0, 0, 0.251);", inactive)
            self.assertIn("color: rgba(0, 0, 0, 0.631);", self.body(rules, "window.csd headerbar.titlebar:backdrop .title"))

    def test_a_picture_title_bar_leaves_the_stock_bar(self):
        title_bar = dict(self.TITLE_BAR, background={"image": "bar.png"})
        rules = self.rules({"controls": {}, "window": {"titlebar": title_bar}})
        self.assertFalse([s for s in rules if s.startswith("window.csd headerbar")], list(rules))

    def test_a_picture_backdrop_keeps_the_active_look_inactive(self):
        title_bar = dict(self.TITLE_BAR, background_inactive={"image": "bar.png"})
        rules = self.rules({"controls": {}, "window": {"titlebar": title_bar}})
        self.body(rules, "window.csd headerbar.titlebar")
        self.assertFalse([s for s in rules if s.startswith("window.csd headerbar.titlebar:backdrop")], list(rules))

    def test_a_tool_bar_without_an_inactive_fill_has_no_backdrop_rule(self):
        rules = self.rules({"controls": {"tool_bar": {"fill": ["#d1d1d1"]}}})
        self.assertNotIn("border-bottom", self.body(rules, ".mavernix-ssd headerbar.titlebar"))
        self.assertFalse([s for s in rules if ".mavernix-ssd headerbar.titlebar:backdrop" in s], list(rules))

    def test_a_title_bar_without_lines_or_title_colour_gets_only_its_fill(self):
        rules = self.rules({"controls": {}, "window": {"titlebar": {"background": {"color": "#405060"}}}})
        self.assertEqual(self.body(rules, "window.csd headerbar.titlebar").split(),
                         "background-image: linear-gradient(to bottom, #405060, #405060);".split())
        self.assertFalse([s for s in rules if s.endswith(".title")], list(rules))

    def test_an_opaque_eight_digit_colour_is_written_as_six(self):
        title_bar = dict(self.TITLE_BAR, title_color="#102030ff")
        rules = self.rules({"controls": {}, "window": {"titlebar": title_bar}})
        self.assertIn("color: #102030;", self.body(rules, "window.csd headerbar.titlebar .title"))

    def test_switching_the_theme_rewrites_both_bars(self):
        output = self.home / "app-theme"
        css = output / "share" / "themes" / "DesktopTheme" / "gtk-3.0" / "gtk.css"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        before = css.read_text()
        self.assertIn("background-image: linear-gradient(to bottom, #e4e4e4, #e4e4e4);",
                      self.body({s.strip(): b for s, b in re.findall(r"([^{}]+)\{([^}]*)\}", before)},
                                ".mavernix-ssd headerbar.titlebar"))
        other = self.home / "other-theme"
        shutil.copytree(THEMES_DIR / "plain", other)
        toml_file = other / "theme.toml"
        toml_file.write_text(toml_file.read_text()
                             .replace('fill = ["#e4e4e4"]\nbottom_line = "#c0c0c0"', 'fill = ["#304050"]\nbottom_line = "#102030"')
                             .replace('background          = { color = "#e4e4e4" }', 'background          = { color = "#405060" }'))
        self.run_script("make_app_theme.py", other, output)
        after = {s.strip(): b for s, b in re.findall(r"([^{}]+)\{([^}]*)\}", css.read_text())}
        self.assertIn("linear-gradient(to bottom, #304050, #304050);", self.body(after, ".mavernix-ssd headerbar.titlebar"))
        self.assertIn("border-bottom: 1px solid #102030;", self.body(after, ".mavernix-ssd headerbar.titlebar"))
        self.assertIn("linear-gradient(to bottom, #405060, #405060);", self.body(after, "window.csd headerbar.titlebar"))


class TestLogGuard(unittest.TestCase):
    """The shell's log keeps repeated lines short, and a shell stuck saying
    one line over and over is ended so keep-running starts it again."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.log = Path(self.folder.name) / "login.log"
        self.pid_file = Path(self.folder.name) / "shell.pid"

    def guard(self, text):
        subprocess.run([sys.executable, SESSION_SOURCE_DIR / "log_guard.py", self.log, self.pid_file],
                       input=text.encode(), check=True, timeout=30)
        return self.log.read_text()

    def test_repeated_lines_are_counted(self):
        log = self.guard("starting\n" + "same\n" * 4 + "done\n")
        self.assertEqual(log, "starting\nsame\nlog_guard: the line above came 3 more times\ndone\n")

    def test_count_comes_at_the_end_too(self):
        log = self.guard("same\n" * 3)
        self.assertEqual(log, "same\nlog_guard: the line above came 2 more times\n")

    def test_stuck_shell_is_ended(self):
        # A stand-in shell: a program named qs, as the real one is.
        shell_program = Path(self.folder.name) / "qs"
        shutil.copy(shutil.which("sleep"), shell_program)
        shell = subprocess.Popen([shell_program, "60"])
        self.addCleanup(shell.kill)
        self.pid_file.write_text(f"{shell.pid}\n")
        log = self.guard("Invalid socket 285\n" * 6000)
        self.assertEqual(shell.wait(timeout=10), -15)
        self.assertIn("seems stuck; starting it again", log)
        self.assertLess(len(log), 1000)

    def test_stuck_shell_saying_two_things_is_ended(self):
        shell_program = Path(self.folder.name) / "qs"
        shutil.copy(shutil.which("sleep"), shell_program)
        shell = subprocess.Popen([shell_program, "60"])
        self.addCleanup(shell.kill)
        self.pid_file.write_text(f"{shell.pid}\n")
        log = self.guard("Invalid socket 285\nInvalid socket 286\n" * 3000)
        self.assertEqual(shell.wait(timeout=10), -15)
        self.assertIn("seems stuck; starting it again", log)

    def test_other_program_is_left_alone(self):
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.kill)
        self.pid_file.write_text(f"{other.pid}\n")
        self.guard("Invalid socket 285\n" * 6000)
        self.assertIsNone(other.poll())



class TestStartProgram(unittest.TestCase):
    """bin/mavernix-start-program, which starts programs as their own services."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.script = SESSION_SOURCE_DIR / "bin" / "mavernix-start-program"

    def tearDown(self):
        self.folder.cleanup()

    def run_it(self, note, *arguments):
        settings = Path(self.folder.name) / "shell.json"
        settings.write_text(json.dumps({"config": {"session": {"note_program_ends": note}}}))
        return subprocess.run([sys.executable, str(self.script), *arguments], capture_output=True, text=True,
                              env={**os.environ, "DESKTOP_SHELL_SETTINGS": str(settings)})

    def test_switched_off_it_runs_the_program_itself(self):
        result = self.run_it(False, "echo", "echo", "started")
        self.assertEqual((result.returncode, result.stdout), (0, "started\n"))

    def test_it_starts_in_the_entrys_folder(self):
        result = self.run_it(False, "--in", self.folder.name, "pwd", "pwd")
        self.assertEqual(result.stdout.strip(), str(Path(self.folder.name).resolve()))

    def loaded(self):
        """The script as a module whose journal lines are kept here, not sent."""
        loader = importlib.machinery.SourceFileLoader("start_program", str(self.script))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        self.journal = []
        module.syslog = unittest.mock.Mock(syslog=lambda priority, line: self.journal.append(line))
        return module

    def ends(self):
        path = Path(self.folder.name) / "mavernix-program-ends"
        return path.read_text() if path.exists() else "\t"

    def test_an_end_is_told_to_the_dock(self):
        module = self.loaded()
        with unittest.mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.folder.name, "EXIT_CODE": "exited",
                                                   "EXIT_STATUS": "1"}):
            module.ended("wine-Programs-Atari-RollerCoaster Tycoon 3", "1797283886")
            module.ended("firefox", "1797283890")
        self.assertEqual(self.ends(), "1797283886\twine-Programs-Atari-RollerCoaster Tycoon 3\n1797283890\tfirefox\n")
        self.assertTrue(self.journal[0].startswith("wine-Programs-Atari-RollerCoaster Tycoon 3 ended with exit code 1"))

    def test_a_program_that_cannot_start_is_told_to_the_dock(self):
        module = self.loaded()
        before = int(time.time())
        with unittest.mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.folder.name}), \
                self.assertRaises(SystemExit):
            module.start("gone", ["/nonexistent/gone"])
        started, name = self.ends().rstrip("\n").split("\t")
        self.assertEqual(name, "gone")
        self.assertLessEqual(before, int(started))

    def test_ids_are_escaped_for_unit_names(self):
        loader = importlib.machinery.SourceFileLoader("start_program", str(self.script))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        self.assertEqual(module.unit_part("org.kde.dolphin"), "org.kde.dolphin")
        self.assertEqual(module.unit_part("google-chrome"), "google\\x2dchrome")
        self.assertEqual(module.how_long(7500), "2 h 5 min")
        self.assertEqual(module.exec_word('my$app "50%" \\'), '"my$$app \\"50%%\\" \\\\"')


class TestMojaveTheme(SessionTestCase):
    """macOS 10.14 Mojave theme generation, archive decoders, and schema checks."""

    def test_apple_lzfse_decodes_raw_and_lzvn(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import apple_lzfse

        payload = b"Mojave-CoreUI-Test"
        # bvx- uncompressed block (magic, raw_size u32, raw_bytes, bvx$)
        raw_stream = b"bvx-" + len(payload).to_bytes(4, "little") + payload + b"bvx$"
        self.assertEqual(apple_lzfse.decode(raw_stream), payload)

        # bvxn LZVN block: sml_l literals (0xE1..0xEF), lrg_m repeat match (0xF0 + len-16), and sml_m (0xF1..0xFF).
        # Build "AppleMojave!AAAA" + 20x 'A' using sml_l + sml_d(dist=1, len=4) + lrg_m(len=16) + eos
        short = b"AppleMojave!"
        lzvn_body = bytes([0xE0 | len(short)]) + short + b"\x48\x01A" + b"\xf0\x00" + b"\x06"
        expected = short + (b"A" * (1 + 4 + 16))
        lzvn_stream = b"bvxn" + len(expected).to_bytes(4, "little") + len(lzvn_body).to_bytes(4, "little") + lzvn_body + b"bvx$"
        self.assertEqual(apple_lzfse.decode(lzvn_stream), expected)

    def test_pbzx_streaming_mixed_chunks(self):
        import io
        import lzma

        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import installer_image

        part1 = b"chunk-one-xz-" * 20
        part2 = b"chunk-two-raw-" * 10
        comp1 = lzma.compress(part1)
        pbzx_bytes = (
            b"pbzx"
            + (0).to_bytes(8, "big")
            + (0).to_bytes(8, "big") + len(comp1).to_bytes(8, "big") + comp1
            + (0).to_bytes(8, "big") + len(part2).to_bytes(8, "big") + part2
            + (0).to_bytes(8, "big") + (0).to_bytes(8, "big")
        )
        src = io.BytesIO(pbzx_bytes)
        first = src.read(64)
        out = io.BytesIO()

        class SilentReport:
            def fraction(self, _value):
                pass

        installer_image._stream_pbzx(first, src, out, len(pbzx_bytes), SilentReport())
        self.assertEqual(out.getvalue(), part1 + part2)

    def test_identify_distinguishes_sea_lion_and_mojave(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import import_theme
        import installer_image

        listings = {
            "mavericks.dmg": [
                installer_image.Member("BaseSystem.dmg", 10),
                installer_image.Member("Packages/Essentials.pkg", 20),
            ],
            "mojave-esd.dmg": [
                installer_image.Member("Packages/Core.pkg", 30),
            ],
            "Install-Mojave.iso": [
                installer_image.Member("Install macOS Mojave.app/Contents/SharedSupport/InstallESD.dmg", 40),
            ],
            "not-macos.iso": [
                installer_image.Member("README.txt", 5),
            ],
        }

        def fake_list(path):
            return listings[Path(path).name]

        dummy_dir = Path(self.folder.name) / "imgs"
        dummy_dir.mkdir(exist_ok=True)
        for name in listings:
            (dummy_dir / name).write_bytes(b"stub")

        self.assertEqual(import_theme.identify(dummy_dir / "mavericks.dmg", list_image=fake_list), "sea-lion")
        self.assertEqual(import_theme.identify(dummy_dir / "mojave-esd.dmg", list_image=fake_list), "mojave")
        self.assertEqual(import_theme.identify(dummy_dir / "Install-Mojave.iso", list_image=fake_list), "mojave")
        with self.assertRaises(installer_image.InstallerProblem):
            import_theme.identify(dummy_dir / "not-macos.iso", list_image=fake_list)

    def test_generated_mojave_themes_pass_check_theme(self):
        from PIL import Image

        work = Path(self.folder.name) / "mojave-work"
        root = work / "root"
        (root / "Library/Desktop Pictures").mkdir(parents=True)
        (root / "System/Library/Fonts").mkdir(parents=True)
        (root / "System/Library/Sounds").mkdir(parents=True)
        (root / "System/Library/CoreServices/CoreTypes.bundle/Contents/Resources").mkdir(parents=True)

        # Synthetic wallpaper + alert sound (only testing theme generator output + schema)
        Image.new("RGB", (64, 36), (180, 200, 220)).save(root / "Library/Desktop Pictures/Mojave.jpg")
        Image.new("RGBA", (12, 12), (255, 95, 87, 255)).save(
            root / "System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/TrashIcon.png"
        )
        for car_dir in ("system-appearance", "dark-appearance"):
            d = work / "artwork" / car_dir / "assets"
            d.mkdir(parents=True)
            Image.new("RGBA", (12, 12), (255, 95, 87, 255)).save(d / "close.png")
            (work / "artwork" / car_dir / "index.json").write_text(json.dumps([{
                "name": "close", "source_name": "titlebar_close",
                "width": 12, "height": 12, "scale": 1,
                "theme_state": 0, "theme_presentation_state": 0,
                "file": "assets/close.png",
            }]))
            (work / "artwork" / car_dir / "colors.json").write_text(json.dumps({
                "controlAccentColor": "#0a60ff",
                "windowBackgroundColor": "#ececec" if car_dir == "system-appearance" else "#323232",
            }))

        light_out = Path(self.folder.name) / "themes" / "mojave"
        dark_out = Path(self.folder.name) / "themes" / "mojave-dark"
        backend = LOOKS_DIR.parent
        subprocess.run([sys.executable, str(backend / "make_mojave_theme.py"), str(work), str(light_out),
                        "--variant", "light"], check=True)
        subprocess.run([sys.executable, str(backend / "make_mojave_theme.py"), str(work), str(dark_out),
                        "--variant", "dark", "--light-theme", str(light_out)], check=True)

        for out in (light_out, dark_out):
            with self.subTest(theme=out.name):
                check = self.run_script("check_theme.py", out, may_fail=True)
                self.assertEqual((check.returncode, check.stdout, check.stderr), (0, "", ""))

        light_cfg = tomllib.loads((light_out / "theme.toml").read_text())
        dark_cfg = tomllib.loads((dark_out / "theme.toml").read_text())
        self.assertEqual(light_cfg["animation"]["notification_list"]["kind"], "slide")
        self.assertEqual(dark_cfg["animation"]["notification_list"]["kind"], "slide")
        self.assertEqual(light_cfg["dock"]["shelf"]["shape"], "box")
        self.assertEqual(dark_cfg["dock"]["shelf"]["shape"], "box")
        self.assertTrue(light_cfg["dock"]["shelf"]["flat_bottom"])
        for cfg in (light_cfg, dark_cfg):
            self.assertEqual(cfg["search"]["placement"], "centered")
            self.assertEqual(cfg["search"]["headings"], "above")
            self.assertEqual(cfg["search"]["header_background"], {"color": "#00000000"})
            self.assertEqual(cfg["search"]["box"]["corner_radius"], 12)
        self.assertEqual(light_cfg["dock"]["shelf"]["background"]["radius"], 5)
        for cfg in (light_cfg, dark_cfg):
            self.assertIsInstance(cfg["dock"]["base"], list)
            self.assertIsInstance(cfg["dock"]["end_padding"], list)
            self.assertIsInstance(cfg["dock"]["magnification_ramp_ms"], list)
            self.assertLessEqual(cfg["dock"]["magnification_reach"], 10)
        self.assertEqual(light_cfg["controls"]["kvantum_base"], "KvMojaveLight")
        self.assertEqual(dark_cfg["controls"]["kvantum_base"], "KvMojave")
        self.assertTrue(dark_cfg["controls"]["dark"])
        self.assertEqual(light_cfg["controls"]["tool_button"]["slice"], [5, 5, 5, 5])
        for cfg in (light_cfg, dark_cfg):
            self.assertRegex(cfg["controls"]["window_color"], r"^#[0-9a-f]{6}$")
            self.assertRegex(cfg["controls"]["text_color"], r"^#[0-9a-f]{6}$")
            self.assertRegex(cfg["controls"]["highlight_color"], r"^#[0-9a-f]{6}$")
            self.assertRegex(cfg["settings"]["overview"]["stripe"], r"^#[0-9a-f]{6}$")
            for line_c in cfg["settings"]["overview"]["line_colors"]:
                self.assertRegex(line_c, r"^#[0-9a-f]{6}$")
            ov = cfg["window_overview"]
            self.assertEqual(ov["stage_scale"], 1.0)
            self.assertEqual(ov["stage_top_share"], 0.0)
            self.assertGreater(ov["stage_blur"], 0)
            self.assertIn("stage_veil", ov)
            self.assertIn("background", ov["strip"])
            self.assertIs(ov["close_button"], False)
            self.assertEqual(ov["selection"]["border"]["color"], "#2e8bf7eb")
            self.assertEqual(ov["selection_reach"], 4)
            self.assertEqual(ov["hover_label"]["background"]["radius"], 5)
            self.assertEqual(cfg["notifications"]["banner"]["heights"], [52, 58, 70])
            self.assertEqual(cfg["panel"]["height"], 24)
            self.assertEqual(len(cfg["panel"]["separator"]), 1)
            self.assertNotEqual(cfg["window"]["frame"]["rim"][0][1:7], "ffffff")
            self.assertEqual(cfg["dock"]["end_padding"], [0.0, 3])
            self.assertEqual(cfg["dock"]["base"], [0.0, 5])
            self.assertEqual(cfg["dock"]["headroom"], 1)
            self.assertEqual(cfg["volume_display"]["segments"]["width"], 9)
            self.assertIn("track_color", cfg["volume_display"]["segments"])
            self.assertEqual(cfg["lock"]["backdrop_veil"], {"color": "#00000000"})
            self.assertEqual(cfg["lock"]["box"]["fill"], {"color": "#00000000"})
            self.assertEqual(cfg["dock"]["shelf"]["height_above_base"], [1.0, 1])
            self.assertEqual(cfg["dock"]["indicator"]["center_height"], 3)

        # Look desktop configs validate via mojave.toml + mojave-dark.toml
        look_mojave = tomllib.loads((LOOKS_DIR / "mojave" / "mojave.toml").read_text())
        look_dark = tomllib.loads((LOOKS_DIR / "mojave" / "mojave-dark.toml").read_text())
        look_sealion = tomllib.loads((LOOKS_DIR / "sea-lion" / "sea-lion.toml").read_text())
        self.assertEqual(look_mojave["theme"], "mojave")
        self.assertEqual(look_dark["based_on"], "mojave")
        self.assertEqual(look_dark["theme"], "mojave-dark")
        self.assertIs(look_mojave["window_overview"]["show_group_icons"], False)
        self.assertIsNot(look_sealion["window_overview"].get("show_group_icons"), False)

        # Every control 1x/@2x slice leaves positive middle crop box for make_app_theme.cut_middles.
        for cfg, td in ((light_cfg, light_out), (dark_cfg, dark_out)):
            for sec, img_k, sl_k in (
                ("button", "normal", "slice"),
                ("text_field", "normal", "slice"),
                ("progress_bar", "track", "track_slice"),
                ("tabs", "normal", "slice"),
                ("tabs", "pane", "pane_slice"),
                ("popup_button", "normal", "slice"),
                ("tool_button", "normal", "slice"),
                ("slider", "track", "track_slice"),
            ):
                top, right, bottom, left = cfg["controls"][sec][sl_k]
                p1 = td / cfg["controls"][sec][img_k]
                p2 = p1.parent / f"{p1.stem}@2x{p1.suffix}"
                for d, p in ((1, p1), (2, p2)):
                    with Image.open(p) as im:
                        w, h = im.size
                    self.assertGreater(w - right * d, left * d)
                    self.assertGreater(h - bottom * d, top * d)
                with Image.open(p1) as im1, Image.open(p2) as im2:
                    self.assertEqual(im2.size, (im1.width * 2, im1.height * 2))

            app_out = Path(self.folder.name) / f"app-theme-{td.name}"
            self.run_script("make_app_theme.py", td, app_out)
            self.assertTrue((app_out / "share/themes/DesktopTheme/gtk-3.0/gtk.css").is_file())
            self.assertTrue((app_out / "share/themes/DesktopTheme/gtk-4.0/gtk.css").is_file())
            self.assertTrue((app_out / "xdg/kdeglobals").is_file())
            if Path("/usr/share/Kvantum").is_dir():
                self.assertTrue((app_out / "share/themes/DesktopTheme/Kvantum/DesktopTheme.kvconfig").is_file())

    def test_carfile_unpremultiplies_ga8_grayscale_alpha(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        import carfile
        img = carfile.to_picture(bytes([41, 41]), 1, 1, b" 8AG")
        self.assertEqual(img.getpixel((0, 0)), (255, 255, 255, 41))

    def test_cursor_asset_skips_32_byte_bitmap_header_without_breaking_kcgx(self):
        import struct
        from types import SimpleNamespace
        sys.path.insert(0, str(LOOKS_DIR.parent))
        import make_cursors

        class FakeBinary:
            def __init__(self, symbols, buf):
                self.path = Path("CursorAsset")
                self.symbols = symbols
                self._buf = buf

            def bytes_at(self, address, count):
                return bytes(self._buf[address:address + count])

        buf = bytearray(4096)

        # CursorAsset layout: _cursors -> (cid=1, entry_ptr) -> entry -> bmp_ptr -> 32-byte header + pixels
        cursors_addr = 64
        entry_ptr = 128
        bmp_ptr = 256
        struct.pack_into("<QQQQ", buf, cursors_addr, 1, entry_ptr, 0, 0)
        struct.pack_into("<4dQfIQ", buf, entry_ptr, 9.0, 18.0, 4.0, 9.0, 1, 0.0, 0, 1)
        struct.pack_into("<Q", buf, entry_ptr + 56, bmp_ptr)
        struct.pack_into("<QQdd", buf, bmp_ptr, 9, 18, 4.0, 9.0)
        pixels = bytearray(9 * 18 * 4)
        pixels[0:4] = bytes([10, 20, 30, 255])       # (0, 0) BGRA -> RGBA (30, 20, 10, 255)
        pixels[8 * 4:8 * 4 + 4] = bytes([40, 50, 60, 255])  # (8, 0) BGRA -> RGBA (60, 50, 40, 255)
        buf[bmp_ptr + 32:bmp_ptr + 32 + len(pixels)] = pixels

        ca_cursor = make_cursors.core_graphics_cursor(
            FakeBinary([SimpleNamespace(name="_cursors", address=cursors_addr)], buf),
            "IBeam",
        )
        ca_img = ca_cursor["bitmaps"][0][1][0]
        self.assertEqual(ca_img.size, (9, 18))
        self.assertEqual(ca_img.getpixel((0, 0)), (30, 20, 10, 255))
        self.assertEqual(ca_img.getpixel((8, 0)), (60, 50, 40, 255))

        # Sea Lion _kCGXIBeamCursor layout: 8-byte (<II) header + pixels
        cg_ptr = 1280
        cg_bmp_ptr = 1408
        struct.pack_into("<4d", buf, cg_ptr, 9.0, 18.0, 4.0, 9.0)
        struct.pack_into("<IfQ", buf, cg_ptr + 32, 1, 0.0, 1)
        struct.pack_into("<Q", buf, cg_ptr + 48, cg_bmp_ptr)
        struct.pack_into("<II", buf, cg_bmp_ptr, 9, 18)
        cg_pixels = bytearray(9 * 18 * 4)
        cg_pixels[0:4] = bytes([70, 80, 90, 255])
        buf[cg_bmp_ptr + 8:cg_bmp_ptr + 8 + len(cg_pixels)] = cg_pixels

        cg_cursor = make_cursors.core_graphics_cursor(
            FakeBinary([SimpleNamespace(name="_kCGXIBeamCursor", address=cg_ptr)], buf),
            "IBeam",
        )
        cg_img = cg_cursor["bitmaps"][0][1][0]
        self.assertEqual(cg_img.size, (9, 18))
        self.assertEqual(cg_img.getpixel((0, 0)), (90, 80, 70, 255))

    def test_backlight_and_media_keys_bind_to_shell_actions(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        plain = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        for action, key in (
            ("brightness_up", "KEY_BRIGHTNESSUP"),
            ("brightness_down", "KEY_BRIGHTNESSDOWN"),
            ("media_play_pause", "KEY_PLAYPAUSE"),
            ("media_next", "KEY_NEXTSONG"),
            ("media_previous", "KEY_PREVIOUSSONG"),
        ):
            self.assertEqual(plain["shortcuts"][action], key)
        lines = make_wayfire_config.shortcut_section(plain, {})
        self.assertIn("repeatable_binding_brightness_up = KEY_BRIGHTNESSUP", lines)
        self.assertIn("repeatable_binding_brightness_down = KEY_BRIGHTNESSDOWN", lines)
        self.assertIn("binding_media_play_pause = KEY_PLAYPAUSE", lines)
        self.assertIn("binding_media_next = KEY_NEXTSONG", lines)
        self.assertIn("binding_media_previous = KEY_PREVIOUSSONG", lines)


class TestOpen(unittest.TestCase):
    """bin/mavernix-open, which xdg-open hands what it opens to in this desktop."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.settings = self.root / "state" / "shell.json"
        self.settings.parent.mkdir()
        self.record = self.root / "started.json"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.stand_in("mavernix-start-program", f"""import json, os, sys
with open({str(self.record)!r}, "w") as file:
    json.dump({{"arguments": sys.argv[1:], "folder": os.getcwd(), "environment": dict(os.environ)}}, file)
""")
        self.stand_in("xdg-mime", """import sys
answers = {"query default x-scheme-handler/https": "google-chrome.desktop",
           "query filetype /papers/my report.pdf": "application/pdf",
           "query default application/pdf": "org.gnome.Evince.desktop"}
print(answers.get(" ".join(sys.argv[1:]), ""))
""")
        self.home = self.root / "home"
        self.home.mkdir()

    def stand_in(self, name, body):
        script = self.bin / name
        script.write_text(f"#!{sys.executable}\n{body}")
        script.chmod(0o755)

    def start_shell(self, settings):
        environment = {"PATH": f"{self.bin}:/usr/bin:/bin", "DESKTOP_SHELL_SETTINGS": str(settings),
                       "XDG_SESSION_DESKTOP": "mavernix", "SHELL_ONLY": "yes"}
        shell = subprocess.Popen(["sleep", "60"], env=environment, cwd=self.home)
        self.addCleanup(shell.wait)
        self.addCleanup(shell.kill)
        (self.settings.parent / "shell.pid").write_text(f"{shell.pid}\n")
        return shell

    def open(self, *arguments, compositor=None, token=None):
        caller = {"PATH": "/usr/bin:/bin", "DESKTOP_SHELL_SETTINGS": str(self.settings),
                  "STEAMVIDEOTOKEN": "secret"}
        if compositor:
            caller["WAYFIRE_SOCKET"] = compositor
        if token:
            caller["XDG_ACTIVATION_TOKEN"] = token
        return subprocess.run([sys.executable, str(SESSION_SOURCE_DIR / "bin" / "mavernix-open"), *arguments],
                              capture_output=True, text=True, env=caller, cwd=self.root, timeout=30)

    def compositor(self):
        """A stand-in control socket that answers ok and keeps every request."""
        path = str(self.root / "wayfire.socket")
        server = socket.socket(socket.AF_UNIX)
        server.bind(path)
        server.listen()
        server.settimeout(20)
        heard = []

        def serve():
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection:
                (length,) = struct.unpack("<I", connection.recv(4, socket.MSG_WAITALL))
                heard.append(json.loads(connection.recv(length, socket.MSG_WAITALL)))
                answer = json.dumps({"result": "ok"}).encode()
                connection.sendall(struct.pack("<I", len(answer)) + answer)
        thread = threading.Thread(target=serve)
        thread.start()
        # closed first, so a server that heard nothing stops waiting
        self.addCleanup(thread.join, 25)
        self.addCleanup(server.close)
        self.addCleanup(server.shutdown, socket.SHUT_RDWR)
        return path, heard

    def started(self):
        self.assertTrue(self.record.exists(), "mavernix-start-program was not run")
        return json.loads(self.record.read_text())

    def test_a_link_starts_like_a_program_from_the_dock(self):
        self.start_shell(self.settings)
        result = self.open("https://example.com/watch?v=1")
        self.assertEqual(result.returncode, 0, result.stderr)
        started = self.started()
        self.assertEqual(started["arguments"],
                         ["--in", str(self.home), "google-chrome", "/usr/bin/xdg-open", "https://example.com/watch?v=1"])
        self.assertEqual(started["folder"], str(self.root))
        self.assertEqual(started["environment"].get("SHELL_ONLY"), "yes")
        self.assertNotIn("STEAMVIDEOTOKEN", started["environment"])
        self.assertEqual(started["environment"].get("MAVERNIX_OPEN_HERE"), "1")

    def test_the_token_of_the_click_that_asked_reaches_the_program(self):
        self.start_shell(self.settings)
        result = self.open("https://example.com/", token="from-the-click")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.started()["environment"].get("XDG_ACTIVATION_TOKEN"), "from-the-click")

    def test_the_shells_own_token_from_its_start_is_never_handed_on(self):
        environment = {"PATH": f"{self.bin}:/usr/bin:/bin", "DESKTOP_SHELL_SETTINGS": str(self.settings),
                       "XDG_SESSION_DESKTOP": "mavernix", "XDG_ACTIVATION_TOKEN": "spent-at-login"}
        shell = subprocess.Popen(["sleep", "60"], env=environment, cwd=self.home)
        self.addCleanup(shell.wait)
        self.addCleanup(shell.kill)
        (self.settings.parent / "shell.pid").write_text(f"{shell.pid}\n")
        result = self.open("https://example.com/")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("XDG_ACTIVATION_TOKEN", self.started()["environment"])

    def test_a_file_is_named_after_the_program_for_its_type(self):
        self.start_shell(self.settings)
        result = self.open("file:///papers/my%20report.pdf")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.started()["arguments"][2], "org.gnome.Evince")

    def test_a_kind_without_a_program_keeps_the_openers_name(self):
        self.start_shell(self.settings)
        result = self.open("magnet:?xt=urn:btih:0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.started()["arguments"][2], "xdg-open")

    def test_a_file_from_an_icon_tells_the_compositor_where_its_window_comes_from(self):
        self.start_shell(self.settings)
        path, heard = self.compositor()
        result = self.open("--origin", "/home/me/Desktop/my report.pdf", "file:///papers/my%20report.pdf", compositor=path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.started()["arguments"][2], "org.gnome.Evince")
        self.assertEqual(heard, [{"method": "themed-open-close/expect",
                                  "data": {"ids": ["org.gnome.Evince", "Evince"],
                                           "origin": "/home/me/Desktop/my report.pdf", "seconds": 10}}])

    def test_a_compositor_out_of_reach_still_opens_the_file(self):
        self.start_shell(self.settings)
        result = self.open("--origin", "/x", "file:///papers/my%20report.pdf", compositor=str(self.root / "none.socket"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.started()["arguments"][2], "org.gnome.Evince")

    def test_without_an_origin_the_compositor_is_not_asked(self):
        self.start_shell(self.settings)
        path, heard = self.compositor()
        result = self.open("file:///papers/my%20report.pdf", compositor=path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(heard, [])

    def test_without_a_running_shell_it_refuses(self):
        shell = self.start_shell(self.settings)
        shell.kill()
        shell.wait()
        result = self.open("https://example.com")
        self.assertEqual(result.returncode, 1)
        self.assertIn("refused", result.stderr)
        self.assertFalse(self.record.exists())

    def test_a_pid_left_from_another_desktop_is_refused(self):
        self.start_shell(self.root / "other" / "shell.json")
        result = self.open("https://example.com")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not this desktop's shell", result.stderr)
        self.assertFalse(self.record.exists())


class TestWineMenuBridge(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name) / "lib"
        (Path(folder.name) / "paths.py").write_text(f"from pathlib import Path\nLIBRARY_DIR = Path({str(self.library)!r})\n")
        sys.path[:0] = [folder.name, str(SESSION_SOURCE_DIR)]
        sys.modules.pop("paths", None)
        try:
            import at_login
        finally:
            del sys.path[:2]
            sys.modules.pop("paths", None)
        self.addCleanup(sys.modules.pop, "at_login", None)
        self.at_login = at_login
        self.bridge = self.library / "wine-menu" / "mavernix-wine-menu"
        self.bridge.parent.mkdir(parents=True)
        self.bridge.write_text("#!/bin/sh\n")
        self.bridge.chmod(0o755)

    def started(self, environment):
        with unittest.mock.patch.dict(os.environ, environment, clear=False), \
                unittest.mock.patch("at_login.start") as start, unittest.mock.patch("at_login.say") as say:
            if "MAVERNIX_GLOBAL_MENU" not in environment:
                os.environ.pop("MAVERNIX_GLOBAL_MENU", None)
            self.at_login.start_wine_menu()
        return start, say

    def test_starts_the_bridge(self):
        start, _ = self.started({})
        start.assert_called_once_with([str(self.bridge)])

    def test_global_menu_off_leaves_it(self):
        start, say = self.started({"MAVERNIX_GLOBAL_MENU": "0"})
        start.assert_not_called()
        say.assert_not_called()

    def test_a_missing_bridge_is_said(self):
        self.bridge.unlink()
        start, say = self.started({})
        start.assert_not_called()
        self.assertIn("wine", say.call_args.args[0])

    def test_login_starts_it(self):
        settings = Path(tempfile.mkdtemp()) / "shell.json"
        self.addCleanup(shutil.rmtree, settings.parent)
        settings.write_text(json.dumps({"config": {"session": {"users_autostart": False}}}))
        names = ["place_launchers_once", "hand_login_to_wallet", "tell_services", "start_xsettings",
                 "set_up_steam_buttons", "start_listed_programs", "offer_new_theme_imports", "wait_for_x11_primary",
                 "start_icon_cache_keeper", "start_wine_entries_keeper", "start_steam_unread", "start_wine_menu"]
        patchers = [unittest.mock.patch(f"at_login.{name}") for name in names]
        mocks = [patcher.start() for patcher in patchers]
        for patcher in patchers:
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(settings)]), \
                unittest.mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DESKTOP_NESTED", None)
            self.at_login.main()
        for mock in mocks[-4:]:
            mock.assert_called_once_with()

    def test_starts_the_count_of_steams_unread_chats(self):
        helper = self.library / "steam-unread" / "mavernix-steam-unread"
        with unittest.mock.patch("at_login.start") as start, unittest.mock.patch("at_login.say") as say:
            self.at_login.start_steam_unread()
            start.assert_not_called()
            self.assertIn("Steam", say.call_args.args[0])
            helper.parent.mkdir()
            helper.write_text("#!/bin/sh\n")
            helper.chmod(0o755)
            self.at_login.start_steam_unread()
        start.assert_called_once_with([str(helper)])

    def taken_back(self, before):
        """What is put back after the session when the services held these values before it."""
        with unittest.mock.patch("at_login.services_environment", return_value=before), \
                unittest.mock.patch("at_login.subprocess.run") as run, \
                unittest.mock.patch.dict(os.environ, {"DESKTOP_SESSION_PID": "77"}):
            run.return_value.returncode = 0
            self.assertTrue(self.at_login.arrange_taking_settings_back({}, "/state"))
        command = run.call_args.args[0]
        return command[command.index("77") + 1:]

    def test_modules_a_crashed_session_left_are_not_put_back(self):
        back = self.taken_back({"GTK3_MODULES": "other:/usr/lib/mavernix/gtk-3.0/libmavernix-global-menu.so",
                                "GTK_PATH": "/opt/gtk:/usr/lib/mavernix/gtk-4.0:/opt/more",
                                "GTK_THEME": "DesktopTheme", "XCURSOR_THEME": "Plain"})
        self.assertEqual([word for word in back if word.startswith(("GTK", "XCURSOR_THEME"))],
                         ["GTK_THEME", "GTK3_MODULES=other", "GTK_PATH=/opt/gtk:/opt/more", "XCURSOR_THEME=Plain"])
        alone = self.taken_back({"GTK3_MODULES": "/usr/lib/mavernix/gtk-3.0/libmavernix-global-menu.so",
                                 "GTK_PATH": "/usr/lib/mavernix/gtk-4.0"})
        self.assertEqual([word for word in alone if word.startswith("GTK")], ["GTK_THEME", "GTK3_MODULES", "GTK_PATH"])
        # another program's folder of the same name is not ours
        self.assertIn("GTK_PATH=/opt/gtk-4.0", self.taken_back({"GTK_PATH": "/opt/gtk-4.0"}))

    def test_programs_started_on_demand_find_the_session_settings(self):
        runtime = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, runtime)
        (runtime / "systemd" / "private").mkdir(parents=True)
        settings = "/run/user/1000/mavernix/shell.json"
        with unittest.mock.patch("at_login.subprocess.run") as run, \
                unittest.mock.patch("at_login.shutil.which", return_value="/usr/bin/true"), \
                unittest.mock.patch("at_login.arrange_taking_settings_back", return_value=True) as arrange, \
                unittest.mock.patch("at_login.restart_early_portals"), \
                unittest.mock.patch("at_login.stop_early_kde_service"), \
                unittest.mock.patch("at_login.stop_early_file_managers"), \
                unittest.mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(runtime),
                                                      "DESKTOP_SHELL_SETTINGS": settings}):
            run.return_value.returncode = 0
            self.at_login.tell_services({}, "/state")
            self.assertIn("DESKTOP_SHELL_SETTINGS", run.call_args.args[0])
            # not handed out when nothing would take it back
            arrange.return_value = False
            self.at_login.tell_services({}, "/state")
            self.assertNotIn("DESKTOP_SHELL_SETTINGS", run.call_args.args[0])
        for before in ({}, {"DESKTOP_SHELL_SETTINGS": settings}):
            self.assertIn("DESKTOP_SHELL_SETTINGS", self.taken_back(before))

    def test_keeper_of_the_icon_cache_is_started(self):
        with unittest.mock.patch("at_login.start") as start:
            self.at_login.start_icon_cache_keeper()
        keeper = SESSION_SOURCE_DIR / "keep_icon_cache.py"
        self.assertTrue(keeper.is_file())
        start.assert_called_once_with([sys.executable, str(keeper)])

    def test_keeper_of_the_wine_entries_is_started(self):
        with unittest.mock.patch("at_login.start") as start:
            self.at_login.start_wine_entries_keeper()
        keeper = SESSION_SOURCE_DIR / "keep_wine_entries.py"
        self.assertTrue(keeper.is_file())
        start.assert_called_once_with([sys.executable, str(keeper)])


class TestAutostartWaitsForTray(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "paths.py").write_text("from pathlib import Path\nLIBRARY_DIR = Path('/nowhere')\n")
        sys.path[:0] = [folder.name, str(SESSION_SOURCE_DIR)]
        sys.modules.pop("paths", None)
        try:
            import at_login
        finally:
            del sys.path[:2]
            sys.modules.pop("paths", None)
        self.addCleanup(sys.modules.pop, "at_login", None)
        self.at_login = at_login
        self.answers = []
        self.clock = [0.0]

        def answer(command, **_):
            self.assertEqual(command[:2], ["busctl", "--user"])
            reply = self.answers.pop(0) if self.answers else "b false\n"
            return subprocess.CompletedProcess(command, 0, stdout=reply, stderr="")

        def sleep(seconds):
            self.clock[0] += seconds

        for name, stand_in in (("subprocess.run", answer), ("time.sleep", sleep),
                               ("time.monotonic", lambda: self.clock[0]),
                               ("shutil.which", lambda name: "/usr/bin/" + name)):
            patcher = unittest.mock.patch(f"at_login.{name}", stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_waits_until_a_host_is_there(self):
        self.answers = ["b false\n", "b false\n", "b true\n"]
        self.at_login.wait_for_tray({"panel": {"right": ["tray", "clock"]}})
        self.assertEqual(self.answers, [])
        self.assertGreater(self.clock[0], 0)

    def test_gives_up_at_the_deadline(self):
        self.at_login.wait_for_tray({"panel": {"right": ["tray"]}})
        self.assertAlmostEqual(self.clock[0], self.at_login.TRAY_HOST_SECONDS, delta=0.5)

    def test_a_watcher_that_is_not_there_yet_is_waited_for(self):
        missing = subprocess.CompletedProcess([], 1, stdout="", stderr="no watcher")
        with unittest.mock.patch("at_login.subprocess.run", side_effect=[missing, missing, self.tray_is_up()]) as run:
            self.at_login.wait_for_tray({"panel": {"left": ["tray"]}})
        self.assertEqual(run.call_count, 3)

    def test_a_hanging_question_counts_as_no_answer(self):
        hung = subprocess.TimeoutExpired("busctl", 1)
        with unittest.mock.patch("at_login.subprocess.run", side_effect=[hung, self.tray_is_up()]) as run:
            self.at_login.wait_for_tray({"panel": {"right": ["tray"]}})
        self.assertEqual(run.call_count, 2)

    def test_no_wait_without_a_tray_in_the_panel(self):
        self.at_login.wait_for_tray({"panel": {"right": ["clock"]}})
        self.assertEqual(self.clock[0], 0)

    def test_no_wait_without_busctl(self):
        with unittest.mock.patch("at_login.shutil.which", lambda name: None):
            self.at_login.wait_for_tray({"panel": {"right": ["tray"]}})
        self.assertEqual(self.clock[0], 0)

    def test_users_programs_start_after_the_wait(self):
        calls = unittest.mock.Mock()
        settings = Path(tempfile.mkdtemp()) / "shell.json"
        self.addCleanup(shutil.rmtree, settings.parent)
        settings.write_text(json.dumps({"config": {"panel": {"right": ["tray"]}}}))
        for name in ("wait_for_tray", "start_users_programs"):
            patcher = unittest.mock.patch(f"at_login.{name}", getattr(calls, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("hand_login_to_wallet", "tell_services", "start_xsettings", "wait_for_x11_primary",
                     "start_listed_programs", "offer_new_theme_imports", "set_up_steam_buttons",
                     "start_icon_cache_keeper", "start_wine_entries_keeper", "start_steam_unread"):
            patcher = unittest.mock.patch(f"at_login.{name}")
            patcher.start()
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(settings)]), \
             unittest.mock.patch.dict(os.environ, {"DESKTOP_NESTED": ""}):
            self.at_login.main()
        self.assertEqual([call[0] for call in calls.mock_calls], ["wait_for_tray", "start_users_programs"])

    @staticmethod
    def tray_is_up():
        return subprocess.CompletedProcess([], 0, stdout="b true\n", stderr="")

    def primary_answers(self, *answers):
        replies = list(answers)
        def call(method, data):
            self.assertEqual((method, data), ("x11-settings/primary", {}))
            reply = replies.pop(0) if replies else {"result": "ok", "name": ""}
            if isinstance(reply, Exception):
                raise reply
            return reply
        patcher = unittest.mock.patch("at_login.compositor_call.call", side_effect=call)
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def test_x11_programs_wait_for_the_primary(self):
        asked = self.primary_answers(OSError("no socket"), {"error": "No such method found!"},
                                     {"result": "ok", "name": ""}, {"result": "ok", "name": "DP-1"})
        with unittest.mock.patch.dict(os.environ, {"DISPLAY": ":0"}), \
             contextlib.redirect_stderr(io.StringIO()) as said:
            self.at_login.wait_for_x11_primary({})
        self.assertEqual(asked.call_count, 4)
        self.assertIn("x11_primary result=set name=DP-1", said.getvalue())

    def test_the_primary_wait_gives_up_at_the_deadline(self):
        self.primary_answers()
        with unittest.mock.patch.dict(os.environ, {"DISPLAY": ":0"}), \
             contextlib.redirect_stderr(io.StringIO()) as said:
            self.at_login.wait_for_x11_primary({})
        self.assertAlmostEqual(self.clock[0], self.at_login.X11_PRIMARY_SECONDS, delta=0.5)
        self.assertIn("x11_primary result=timeout", said.getvalue())

    def test_no_primary_wait_without_x11_or_with_the_primary_off(self):
        asked = self.primary_answers()
        with unittest.mock.patch.dict(os.environ, {"DISPLAY": ":0"}):
            self.at_login.wait_for_x11_primary({"display": {"x11_primary": False}})
        with unittest.mock.patch.dict(os.environ, {}):
            os.environ.pop("DISPLAY", None)
            self.at_login.wait_for_x11_primary({})
        asked.assert_not_called()
        self.assertEqual(self.clock[0], 0)

    def test_programs_start_after_the_primary(self):
        calls = unittest.mock.Mock()
        settings = Path(tempfile.mkdtemp()) / "shell.json"
        self.addCleanup(shutil.rmtree, settings.parent)
        settings.write_text(json.dumps({"config": {}}))
        for name in ("wait_for_x11_primary", "start_xsettings", "start_wine_menu", "start_listed_programs",
                     "start_users_programs", "wait_for_tray", "hand_login_to_wallet", "tell_services",
                     "offer_new_theme_imports", "set_up_steam_buttons", "place_launchers_once",
                     "start_icon_cache_keeper", "start_wine_entries_keeper", "start_steam_unread"):
            patcher = unittest.mock.patch(f"at_login.{name}", getattr(calls, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(settings)]), \
             unittest.mock.patch.dict(os.environ, {"DESKTOP_NESTED": ""}):
            self.at_login.main()
        names = [call[0] for call in calls.mock_calls]
        self.assertIn("wait_for_x11_primary", names)
        for later in ("start_xsettings", "start_wine_menu", "start_listed_programs", "start_users_programs"):
            self.assertLess(names.index("wait_for_x11_primary"), names.index(later), later)

    def test_the_wallet_opens_between_the_services_and_the_first_program(self):
        calls = unittest.mock.Mock()
        settings = Path(tempfile.mkdtemp()) / "shell.json"
        self.addCleanup(shutil.rmtree, settings.parent)
        settings.write_text(json.dumps({"config": {}}))
        for name in ("hand_login_to_wallet", "tell_services", "let_shell_start", "wait_for_x11_primary",
                     "start_xsettings", "start_wine_menu", "start_listed_programs", "start_users_programs",
                     "wait_for_tray", "offer_new_theme_imports", "set_up_steam_buttons", "place_launchers_once",
                     "start_icon_cache_keeper", "start_wine_entries_keeper", "start_steam_unread"):
            patcher = unittest.mock.patch(f"at_login.{name}", getattr(calls, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(settings)]), \
             unittest.mock.patch.dict(os.environ, {"DESKTOP_NESTED": ""}):
            self.at_login.main()
        names = [call[0] for call in calls.mock_calls]
        # the wallet asks for the portal as soon as it has the login, and the portal needs the display
        self.assertLess(names.index("tell_services"), names.index("hand_login_to_wallet"))
        for later in ("let_shell_start", "start_listed_programs", "start_users_programs"):
            self.assertLess(names.index("hand_login_to_wallet"), names.index(later), later)

    def test_file_dialog_portal_is_left_out_of_the_restart(self):
        calls = []
        def record(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        with unittest.mock.patch("at_login.subprocess.run", record):
            self.at_login.restart_early_portals()
        restart = next(command for command in calls if "try-restart" in command)
        self.assertNotIn("plasma-xdg-desktop-portal-kde.service", restart)

    def test_early_file_dialog_portal_is_stopped_before_the_portal_restarts(self):
        calls = []
        def record(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        with unittest.mock.patch("at_login.subprocess.run", record):
            self.at_login.restart_early_portals()
        stop = ["systemctl", "--user", "stop", "plasma-xdg-desktop-portal-kde.service"]
        self.assertIn(stop, calls)
        restart = next(index for index, command in enumerate(calls) if "try-restart" in command)
        self.assertLess(calls.index(stop), restart)

    def test_file_dialog_portal_takes_the_session_style_but_not_its_qt_theme(self):
        drop_in = SESSION_SOURCE_DIR / "portals" / "plasma-xdg-desktop-portal-kde.conf"
        lines = drop_in.read_text().splitlines()
        self.assertIn("[Service]", lines)
        self.assertIn("Environment=QT_QPA_PLATFORMTHEME=kde", lines)
        # a cleared style leaves the dialog in breeze beside programs drawn by kvantum
        self.assertNotIn("QT_STYLE_OVERRIDE", drop_in.read_text())
        build = (SESSION_SOURCE_DIR / "meson.build").read_text()
        self.assertIn("plasma-xdg-desktop-portal-kde.service.d", build)
        self.assertIn("'portals' / 'plasma-xdg-desktop-portal-kde.conf'", build)


class TestHideAtLogin(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "paths.py").write_text("from pathlib import Path\nLIBRARY_DIR = Path('/nowhere')\n")
        sys.path[:0] = [folder.name, str(SESSION_SOURCE_DIR)]
        sys.modules.pop("paths", None)
        try:
            import at_login
        finally:
            del sys.path[:2]
            sys.modules.pop("paths", None)
        self.addCleanup(sys.modules.pop, "at_login", None)
        self.addCleanup(sys.modules.pop, "compositor_call", None)
        self.at_login = at_login
        self.users = self.folder / "config" / "autostart"
        self.system = self.folder / "xdg" / "autostart"
        self.users.mkdir(parents=True)
        self.system.mkdir(parents=True)
        environment = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.folder / "config"),
                                                           "XDG_CONFIG_DIRS": str(self.folder / "xdg")})
        environment.start()
        self.addCleanup(environment.stop)

    @staticmethod
    def entry(folder, name, *lines):
        (folder / name).write_text("[Desktop Entry]\nType=Application\nName=X\nExec=x\n" + "".join(f"{line}\n" for line in lines))

    def test_marked_programs_are_named_by_entry_and_window_class(self):
        self.entry(self.users, "org.mozilla.Thunderbird.desktop", "StartupWMClass=thunderbird", "X-Mavernix-HideAtLogin=true")
        self.entry(self.users, "net.lutris.Lutris.desktop", "StartupWMClass=net.lutris.Lutris", "X-Mavernix-HideAtLogin=true")
        self.entry(self.users, "steam.desktop", "StartupWMClass=steam")
        self.assertEqual(self.at_login.programs_to_hide(),
                         [["net.lutris.Lutris"], ["org.mozilla.Thunderbird", "thunderbird"]])

    def test_only_a_true_mark_counts(self):
        self.entry(self.users, "a.desktop", "X-Mavernix-HideAtLogin=false")
        self.entry(self.users, "b.desktop", "X-Mavernix-HideAtLogin=yes")
        self.entry(self.users, "c.desktop")
        self.entry(self.users, "d.desktop", "X-Mavernix-HideAtLogin=1")
        self.entry(self.users, "e.desktop", "X-Mavernix-HideAtLogin=true", "Hidden=1")
        self.assertEqual(self.at_login.programs_to_hide(), [["d"]])

    def test_a_program_switched_off_is_not_waited_for(self):
        self.entry(self.users, "a.desktop", "Hidden=true", "X-Mavernix-HideAtLogin=true")
        self.assertEqual(self.at_login.programs_to_hide(), [])

    def test_the_users_entry_counts_over_the_systems(self):
        self.entry(self.system, "shadowed.desktop", "X-Mavernix-HideAtLogin=true")
        self.entry(self.users, "shadowed.desktop")
        self.entry(self.system, "kept.desktop")
        self.entry(self.users, "kept.desktop", "X-Mavernix-HideAtLogin=true")
        self.entry(self.system, "system-only.desktop", "X-Mavernix-HideAtLogin=true")
        self.assertEqual(self.at_login.programs_to_hide(), [["kept"], ["system-only"]])

    def test_an_unreadable_entry_is_skipped(self):
        (self.users / "broken.desktop").write_bytes(b"\xff\xfe not an entry")
        self.entry(self.users, "fine.desktop", "X-Mavernix-HideAtLogin=true")
        self.assertEqual(self.at_login.programs_to_hide(), [["fine"]])

    def started(self, call):
        order = []
        with unittest.mock.patch("at_login.shutil.which", lambda name: "/usr/bin/" + name), \
                unittest.mock.patch("at_login.start", lambda command: order.append(("start", command))), \
                unittest.mock.patch("at_login.say") as say, \
                unittest.mock.patch("at_login.compositor_call.call", side_effect=lambda *args: (order.append(("call", args)), call(*args))[1]):
            self.at_login.start_users_programs()
        return order, say

    def test_the_compositor_is_told_before_the_programs_start(self):
        self.entry(self.users, "net.lutris.Lutris.desktop", "X-Mavernix-HideAtLogin=true")
        order, say = self.started(lambda *args: {"result": "ok", "waiting": 1})
        self.assertEqual(order[0], ("call", ("hide-at-login/expect", {"programs": [["net.lutris.Lutris"]],
                                                                     "seconds": self.at_login.HIDE_AT_LOGIN_SECONDS})))
        self.assertEqual(order[1][0], "start")
        self.assertIn("hide_at_login result=ok", say.call_args.args[0])

    def test_nothing_is_asked_with_nothing_marked(self):
        self.entry(self.users, "net.lutris.Lutris.desktop")
        order, _ = self.started(lambda *args: {"result": "ok"})
        self.assertEqual([kind for kind, _ in order], ["start"])

    def test_programs_still_start_when_the_compositor_does_not_answer(self):
        self.entry(self.users, "net.lutris.Lutris.desktop", "X-Mavernix-HideAtLogin=true")
        for failure in (OSError("no socket"), TimeoutError("timed out"), ValueError("not json")):
            def refuse(*args, failure=failure):
                raise failure
            order, say = self.started(refuse)
            self.assertEqual([kind for kind, _ in order], ["call", "start"])
            self.assertIn("hide_at_login result=failed", say.call_args_list[0].args[0])

    def test_programs_still_start_when_the_compositor_refuses(self):
        self.entry(self.users, "net.lutris.Lutris.desktop", "X-Mavernix-HideAtLogin=true")
        order, say = self.started(lambda *args: {"error": "No such method found!"})
        self.assertEqual([kind for kind, _ in order], ["call", "start"])
        self.assertIn("No such method found!", say.call_args_list[0].args[0])


class TestCompositorCall(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SESSION_SOURCE_DIR))
        try:
            import compositor_call
        finally:
            del sys.path[0]
        self.addCleanup(sys.modules.pop, "compositor_call", None)
        self.compositor_call = compositor_call
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "wf.sock")

    def serve(self, reply):
        import socket, threading
        server = socket.socket(socket.AF_UNIX)
        server.bind(self.path)
        server.listen(1)
        heard = []

        def answer():
            connection, _ = server.accept()
            with connection:
                (length,) = struct.unpack("<I", connection.recv(4, socket.MSG_WAITALL))
                heard.append(json.loads(connection.recv(length, socket.MSG_WAITALL)))
                if reply == "hang up":
                    connection.shutdown(socket.SHUT_RDWR)
                elif reply is not None:
                    body = json.dumps(reply).encode()
                    connection.sendall(struct.pack("<I", len(body)) + body)
                    connection.shutdown(socket.SHUT_RDWR)
                else:
                    time.sleep(1.5)

        thread = threading.Thread(target=answer)
        thread.start()
        self.addCleanup(server.close)
        self.addCleanup(thread.join, 5)
        return heard

    def test_sends_the_method_and_data_and_reads_the_answer(self):
        heard = self.serve({"result": "ok", "waiting": 2})
        with unittest.mock.patch.dict(os.environ, {"WAYFIRE_SOCKET": self.path}):
            answer = self.compositor_call.call("hide-at-login/expect", {"programs": [["a"]], "seconds": 60})
        self.assertEqual(answer, {"result": "ok", "waiting": 2})
        self.assertEqual(heard, [{"method": "hide-at-login/expect", "data": {"programs": [["a"]], "seconds": 60}}])

    def test_a_silent_compositor_times_out(self):
        self.serve(None)
        started = time.monotonic()
        with unittest.mock.patch.dict(os.environ, {"WAYFIRE_SOCKET": self.path}), \
                unittest.mock.patch.object(self.compositor_call, "ANSWER_SECONDS", 0.3):
            with self.assertRaises(OSError):
                self.compositor_call.call("hide-at-login/expect", {})
        self.assertLess(time.monotonic() - started, 1.2)

    def test_hanging_up_without_an_answer_is_an_error(self):
        self.serve("hang up")
        with unittest.mock.patch.dict(os.environ, {"WAYFIRE_SOCKET": self.path}):
            with self.assertRaises(ValueError):
                self.compositor_call.call("hide-at-login/expect", {})

    def test_no_socket_is_an_error(self):
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("WAYFIRE_SOCKET", None)
            with self.assertRaises(OSError):
                self.compositor_call.call("hide-at-login/expect", {})


class TestPointerSize(SessionTestCase):
    """[pointer] size is the user's own, so a new import of the theme keeps it."""

    def choose(self, size):
        choices = self.home / ".config" / "mavernix" / "plain.json"
        choices.parent.mkdir(parents=True, exist_ok=True)
        choices.write_text(json.dumps({"pointer": {"size": size}}))

    def fake_gsettings(self):
        fake_bin = self.home / "bin"
        fake_bin.mkdir(parents=True)
        log = self.home / "gsettings.log"
        gsettings = fake_bin / "gsettings"
        gsettings.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$SETTINGS_LOG"\n')
        gsettings.chmod(0o755)
        self.environment.update(PATH=f"{fake_bin}:{os.environ['PATH']}", SETTINGS_LOG=str(log))
        return log

    def test_the_shell_and_x11_take_the_chosen_size(self):
        self.choose(48)
        written = self.home / "shell.json"
        self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", written)
        settings = json.loads(written.read_text())
        self.assertEqual(settings["theme"]["cursors"], {"theme": "Adwaita", "size": 48})

    def test_without_a_choice_the_theme_decides(self):
        written = self.home / "shell.json"
        self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", written)
        self.assertEqual(json.loads(written.read_text())["theme"]["cursors"]["size"], 24)

    def test_the_compositor_takes_the_chosen_size(self):
        self.choose(60)
        written = self.home / "session.ini"
        self.run_script("make_wayfire_config.py", CONFIG_DIR / "plain.toml", written)
        self.assertIn("cursor_size = 60", written.read_text().splitlines())

    def test_a_size_that_is_not_one_is_refused(self):
        for wrong in ("big", True, 0, 1000):
            with self.subTest(size=wrong):
                self.choose(wrong)
                result = self.run_script("make_shell_config.py", CONFIG_DIR / "plain.toml", self.home / "shell.json",
                                         may_fail=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("pointer", result.stderr)

    def test_gtk_settings_take_the_chosen_size(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output, "--cursor-size", "72")
        written = (output / "xdg" / "gtk-3.0" / "settings.ini").read_text().splitlines()
        self.assertIn("gtk-cursor-theme-size=72", written)

    def test_a_change_in_settings_reaches_gtk_at_once(self):
        log = self.fake_gsettings()
        settings = self.home / "shell.json"
        settings.write_text(json.dumps({"theme": {"cursors": {"theme": "Adwaita", "size": 36}}, "config": {}}))
        self.run_script("write_interface_settings.py", settings, "--window-buttons-only")
        self.assertIn("set org.gnome.desktop.interface cursor-size 36", log.read_text().splitlines())


class TestZonePicker(SessionTestCase):
    def module(self):
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_wayfire_config
        finally:
            del sys.path[:2]
        return make_wayfire_config

    def refused(self, config):
        with self.assertRaises(SystemExit) as stopped:
            self.module().zone_picker_section(config, {})
        return str(stopped.exception)

    def test_layouts_and_looks_reach_the_plugin(self):
        module = self.module()
        self.assertIn("zone-picker", module.BASE_PLUGINS)
        halves = [{"name": "Left Half", "box": [0, 0, 50, 100]}, {"name": "Right Half", "box": [50, 0, 50, 100]}]
        thirds = [{"name": "Middle Third", "box": [33.3333, 0, 33.3334, 100]}]
        config = {"window": {"snap_to_edges": True, "zone_layouts": [halves, thirds], "zone_picker_distance": 90}}
        theme = {"zone_picker": {"padding": 20, "gap": 12, "gutter": 4, "peek": 24, "margin": 8,
                                 "layout_width_share": 0.04, "layout_min_width": 70, "layout_max_width": 150,
                                 "dragged_window_opacity": 0.25, "dragged_window_fade_ms": 120}}
        self.assertEqual(module.zone_picker_section(config, theme), [
            "[zone-picker]",
            "enabled = true",
            "layouts = Left Half,0,0,50,100;Right Half,50,0,50,100|Middle Third,33.3333,0,33.3334,100",
            "distance = 90",
            "padding = 20",
            "gap = 12",
            "gutter = 4",
            "peek = 24",
            "margin = 8",
            "mini_share = 0.04",
            "mini_min = 70",
            "mini_max = 150",
            "window_opacity = 0.25",
            "window_fade_ms = 120",
        ])

    def test_shipped_themes_give_every_size_the_plate_is_laid_out_with(self):
        sys.path.insert(0, str(LOOKS_DIR.parent))
        self.addCleanup(sys.path.remove, str(LOOKS_DIR.parent))
        import make_theme
        sizes = set(self.module().ZONE_PICKER_LOOKS)
        self.assertLessEqual(sizes, set(tomllib.loads(make_theme.ZONE_PICKER_TABLE)["zone_picker"]))
        plain = tomllib.loads((THEMES_DIR / "plain" / "theme.toml").read_text())
        self.assertLessEqual(sizes, set(plain["zone_picker"]))

    def test_a_theme_without_looks_leaves_the_plugins_own(self):
        config = {"window": {"snap_to_edges": True, "zone_layouts": [[{"name": "Whole", "box": [0, 0, 100, 100]}]]}}
        self.assertEqual(self.module().zone_picker_section(config, {}),
                         ["[zone-picker]", "enabled = true", "layouts = Whole,0,0,100,100", "distance = 75"])

    def test_it_is_off_without_snapping_layouts_or_by_choice(self):
        layouts = [[{"name": "Whole", "box": [0, 0, 100, 100]}]]
        module = self.module()
        for window in ({"snap_to_edges": False, "zone_layouts": layouts},
                       {"snap_to_edges": True, "zone_layouts": layouts, "zone_picker": False},
                       {"snap_to_edges": True, "zone_layouts": []},
                       {"snap_to_edges": True}):
            self.assertEqual(module.zone_picker_section({"window": window}, {})[1], "enabled = false", window)

    def test_a_layout_the_plugin_could_not_read_is_refused(self):
        def config(zone):
            return {"window": {"snap_to_edges": True, "zone_layouts": [[zone]]}}
        for mark in ",;|#\\\n":
            self.assertIn("name", self.refused(config({"name": f"Left{mark}Half", "box": [0, 0, 50, 100]})), repr(mark))
        self.assertIn("name", self.refused(config({"name": "", "box": [0, 0, 50, 100]})))
        self.assertIn("name", self.refused(config({"box": [0, 0, 50, 100]})))
        for box in ([0, 0, 50], [0, 0, 0, 100], [60, 0, 50, 100], [0, 60, 50, 50], [-1, 0, 50, 100],
                    [0, 0, "50", 100], [0, 0, True, 100], "wide", None):
            self.assertIn("box", self.refused(config({"name": "Zone", "box": box})), repr(box))
        self.assertIn("zone_layouts", self.refused({"window": {"snap_to_edges": True, "zone_layouts": [[]]}}))
        self.assertIn("zone_layouts", self.refused({"window": {"snap_to_edges": True, "zone_layouts": "halves"}}))

    def test_the_plain_desktop_offers_layouts(self):
        plain = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        section = self.module().zone_picker_section(plain, {})
        self.assertEqual(section[1], "enabled = true")
        layouts = section[2].removeprefix("layouts = ").split("|")
        self.assertEqual(len(layouts), 6)
        self.assertEqual(layouts[0], "Left Half,0,0,50,100;Right Half,50,0,50,100")
        self.assertEqual(layouts[1], "Whole Screen,0,0,100,100")


class TestGtkWindowButtons(SessionTestCase):
    def test_session_theme_name_is_published_to_x11_and_wayland(self):
        settings = self.home / "shell.json"
        self.home.mkdir(parents=True)
        settings.write_text(json.dumps({"theme": {"controls": {}, "icons": {"theme": "Adwaita"}},
                                        "config": {"window": {"button_side": "right"}}}))
        fake_bin = self.home / "bin"
        fake_bin.mkdir()
        log = self.home / "gsettings.log"
        gsettings = fake_bin / "gsettings"
        gsettings.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$SETTINGS_LOG"\n')
        gsettings.chmod(0o755)
        self.environment.update(PATH=f"{fake_bin}:{os.environ['PATH']}", SETTINGS_LOG=str(log))
        output = self.home / "xsettingsd.conf"
        self.run_script("write_interface_settings.py", settings, "--xsettings-file", output)
        self.assertIn('Net/ThemeName "DesktopTheme"', output.read_text())
        self.assertIn('Gtk/DecorationLayout ":close,minimize,maximize"', output.read_text())
        self.assertIn("set org.gnome.desktop.interface gtk-theme DesktopTheme", log.read_text())
        settings.write_text(json.dumps({"theme": {"controls": {}}, "config": {"gtk": {"use_theme": False}}}))
        log.write_text("")
        self.run_script("write_interface_settings.py", settings, "--xsettings-file", output)
        self.assertNotIn("Net/ThemeName", output.read_text())
        self.assertIn("reset org.gnome.desktop.interface gtk-theme", log.read_text())

    def test_plain_buttons_keep_their_shapes_and_states(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        for version in ("gtk-3.0", "gtk-4.0"):
            css = (output / "share/themes/DesktopTheme" / version / "gtk.css").read_text()
            self.assertIn("button.titlebutton.close", css)
            self.assertIn("background-color: #e06060;", css)
            self.assertIn("background-color: #b04040;", css)
            self.assertIn("border-radius: 3px;", css)

    def test_button_artwork_is_copied_without_control_name_collisions(self):
        from PIL import Image

        theme = self.home / "theme"
        theme.mkdir(parents=True)
        text = (THEMES_DIR / "plain/theme.toml").read_text()
        text = text.replace('normal   = { color = "#d0d0d0", radius = 3 }',
                            'normal   = { image = "close.png" }', 1)
        (theme / "theme.toml").write_text(text)
        for suffix, size in (("", 16), ("@2x", 32)):
            Image.new("RGBA", (size, size), "red").save(theme / f"close{suffix}.png")
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        for version in ("gtk-3.0", "gtk-4.0"):
            gtk = output / "share/themes/DesktopTheme" / version
            for suffix in ("", "@2x"):
                self.assertTrue((gtk / f"assets/window-close-normal{suffix}.png").is_file())
                self.assertEqual((gtk / f"assets/window-close-normal{suffix}.png").read_bytes(),
                                 (theme / f"close{suffix}.png").read_bytes())
            self.assertIn("assets/window-close-normal.png", (gtk / "gtk.css").read_text())


class TestGtkDialogButtons(SessionTestCase):
    BUTTON = {"slice": [5, 20, 5, 20], "normal": "box.png", "pressed": "pressed.png", "disabled": "off.png",
              "default": "default.png", "default_pressed": "default-pressed.png"}

    def setUp(self):
        super().setUp()
        sys.path[:0] = [self.folder.name, str(SESSION_SOURCE_DIR)]
        try:
            import make_app_theme
        finally:
            del sys.path[:2]
        self.make = make_app_theme
        from PIL import Image
        self.home.mkdir(parents=True, exist_ok=True)
        for state in ("normal", "pressed", "disabled", "default", "default_pressed"):
            Image.new("RGBA", (48, 22), "white").save(self.home / self.BUTTON[state])

    def rules(self, controls):
        css, _ = self.make.gtk_css({"controls": controls}, self.home, "gtk-3.0")
        return {selector.strip(): body for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", css)}

    def body_for(self, rules, selector):
        found = [body for selectors, body in rules.items() if selector in [s.strip() for s in selectors.split(",")]]
        self.assertEqual(len(found), 1, f"selector={selector!r} rules={len(found)}")
        return found[0]

    def test_a_destructive_button_is_drawn_as_a_plain_one_in_every_state_stock_colours_red(self):
        rules = self.rules({"button": self.BUTTON})
        for state in ("", ":hover", ":backdrop"):
            body = self.body_for(rules, f"button.destructive-action:not(.flat){state}")
            self.assertIn('url("assets/box.png")', body)
            self.assertIn("color: #000000;", body)
            self.assertIn("text-shadow: none;", body)
        self.assertIn('url("assets/pressed.png")', self.body_for(rules, "button.destructive-action:not(.flat):active"))

    def test_alert_buttons_keep_the_whole_picture_where_stock_joins_them_into_a_strip(self):
        rules = self.rules({"button": self.BUTTON})
        box = "messagedialog.csd .dialog-action-area button:not(.flat)"
        for place in ("", ":first-child", ":last-child"):
            body = self.body_for(rules, box + place)
            self.assertIn("padding: 0 0px 0 0px;", body)
            self.assertIn("border-style: solid;", body)
        self.assertIn("margin:", self.body_for(rules, "messagedialog.csd .dialog-action-area"))

    def test_a_theme_with_no_button_picture_leaves_stock_alerts_alone(self):
        self.assertFalse([s for s in self.rules({"highlight_color": "#123456"}) if "messagedialog" in s or "destructive" in s])

    def test_the_selection_fill_stays_off_the_chosen_tab(self):
        rules = self.rules({"highlight_color": "#123456", "text_color": "#222222"})
        body = self.body_for(rules, "notebook > header tab:selected")
        self.assertIn("background-color: transparent;", body)
        self.assertIn("color: #222222;", body)
        self.assertFalse([s for s in self.rules({}) if "tab:selected" in s])

    def test_a_chosen_side_tab_is_a_box_around_its_picture_and_label(self):
        rules = self.rules({})
        for side in ("left", "right"):
            chosen = self.body_for(rules, f"notebook > header.{side} > tabs > tab:checked")
            self.assertIn("background-color: alpha(currentColor, 0.12);", chosen)
            self.assertIn("box-shadow: inset 0 1px 2px alpha(currentColor, 0.18);", chosen)
            self.assertIn("box-shadow: none;", self.body_for(rules, f"notebook > header.{side} > tabs > tab:hover"))
            tab = self.body_for(rules, f"notebook > header.{side} tabs tab")
            self.assertIn("outline-offset: -2px;", tab)
            self.assertIn("margin-left: 4px;", tab)
            self.assertIn("margin-right: 4px;", tab)
            self.assertIn("margin-top: 6px;", self.body_for(rules, f"notebook > header.{side} tab > box > image:first-child"))
            self.assertIn("margin-bottom: 6px;", self.body_for(rules, f"notebook > header.{side} tab > box > label:last-child"))
        self.assertFalse([s for s in rules if "header.top" in s or "header.bottom" in s])


class TitlebarStyleCase(SessionTestCase):
    def picture_theme(self, buttons_table):
        from PIL import Image

        theme = self.home / "theme"
        theme.mkdir(parents=True)
        text = re.sub(r"\[window\.buttons\].*?(?=\[window\.frame\])", buttons_table, (THEMES_DIR / "plain/theme.toml").read_text(), flags=re.S)
        (theme / "theme.toml").write_text(text)
        for suffix, size in (("", 16), ("@2x", 32)):
            Image.new("RGBA", (size, size), "red").save(theme / f"dot{suffix}.png")
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", theme, output)
        return output

    def rule(self, css, selector):
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css)):
            if selector in [part.strip() for part in selectors.split(",")]:
                return body
        self.fail(f"no rule for {selector}:\n{css}")

    PICTURE_BUTTONS = """[window.buttons]
size = [16, 14]
spacing = 4
edge_inset = 9
hover_together = true

[window.buttons.close]
normal   = { image = "dot.png" }
hover    = { image = "dot.png" }
pressed  = { image = "dot.png" }
inactive = { image = "dot.png" }

[window.buttons.minimize]
normal   = { image = "dot.png" }

[window.buttons.maximize]
normal   = { image = "dot.png" }

"""


class TestMozillaTitlebar(TitlebarStyleCase):
    STYLE = "share/themes/DesktopTheme/mozilla/titlebar.css"

    def test_colours_of_every_state_reach_every_button(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        css = (output / self.STYLE).read_text()
        icon = "> .toolbarbutton-icon"
        self.assertIn("background-color: #d0d0d0 !important;", self.rule(css, f".titlebar-close {icon}"))
        self.assertIn("background-color: #e0e0e0 !important;", self.rule(css, f".titlebar-close {icon}:-moz-window-inactive"))
        self.assertIn("background-color: #e06060 !important;", self.rule(css, f".titlebar-close:hover {icon}"))
        self.assertIn("background-color: #b04040 !important;", self.rule(css, f".titlebar-close:hover:active {icon}"))
        self.assertIn("background-color: #b8b8b8 !important;", self.rule(css, f".titlebar-min:hover {icon}"))
        for button in (".titlebar-max", ".titlebar-restore"):
            self.assertIn("background-color: #a0a0a0 !important;", self.rule(css, f"{button}:hover:active {icon}"))
        self.assertIn("border-radius: 3px !important;", self.rule(css, f".titlebar-close {icon}"))

    def test_buttons_take_the_frames_size_and_spacing(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        box = self.rule(css, ".titlebar-buttonbox")
        self.assertIn("--titlebar-button-size: 16px !important;", box)
        self.assertIn("--titlebar-button-spacing: 2px !important;", box)
        self.assertIn("--titlebar-button-end-spacing: 9px !important;", box)
        icon = self.rule(css, ".titlebar-button > .toolbarbutton-icon")
        self.assertIn("width: 16px !important;", icon)
        self.assertIn("height: 14px !important;", icon)
        self.assertIn("appearance: none !important;", icon)
        self.assertIn("transition: none !important;", icon)
        self.assertRegex(css, r"@media \(-moz-gtk-csd-reversed-placement\) \{\s*\.titlebar-buttonbox \{\s*padding-inline-start: 7px !important;")

    def test_a_tiled_window_is_square_whatever_rounds_it(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        for part in ("> body", "> body::before", "#gkshadow"):
            self.assertEqual(self.rule(css, f":root[tiled] {part}").strip(), "border-radius: 0 !important;")
        self.assertEqual(css.count("body"), css.count(":root[tiled] > body"))

    def test_pictures_come_from_the_gtk_assets_at_both_densities(self):
        output = self.picture_theme(self.PICTURE_BUTTONS)
        css = (output / self.STYLE).read_text()
        body = self.rule(css, ".titlebar-close > .toolbarbutton-icon")
        self.assertIn('image-set(url("../gtk-3.0/assets/window-close-normal.png") 1x, '
                      'url("../gtk-3.0/assets/window-close-normal@2x.png") 2x)', body)
        self.assertIn("background-size: 16px 14px !important;", body)
        for name in re.findall(r'url\("\.\./(gtk-3\.0/assets/[^"]+)"\)', css):
            self.assertTrue((output / "share/themes/DesktopTheme" / name).is_file(), name)

    def test_hover_together_lights_all_buttons_from_the_box(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        self.rule(css, ".titlebar-buttonbox:hover .titlebar-close > .toolbarbutton-icon")
        self.assertNotIn(".titlebar-close:hover >", css)
        self.rule(css, ".titlebar-close:hover:active > .toolbarbutton-icon")

    def test_a_state_the_theme_leaves_out_shows_its_normal_picture(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        body = self.rule(css, ".titlebar-min > .toolbarbutton-icon:-moz-window-inactive")
        self.assertIn("window-minimize-normal.png", body)

    def test_no_buttons_in_the_theme_writes_no_style(self):
        output = self.picture_theme("")
        self.assertFalse((output / self.STYLE).exists())
        self.assertFalse((output / "share/themes/DesktopTheme/gimp/titlebar.css").exists())

    def test_gimp_style_reaches_the_gtk_pictures(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / "share/themes/DesktopTheme/gimp/titlebar.css").read_text()
        self.assertIn('url("../gtk-3.0/assets/', css)
        self.assertNotIn('url("assets/', css)
        self.assertIn("padding: 0", self.rule(css, "button.titlebutton.close"))


class TestSteamTitlebar(TitlebarStyleCase):
    STYLE = "share/themes/DesktopTheme/steam/window-buttons.css"
    ROW = ".title-bar-actions.window-controls"

    def picture_data(self, name):
        import base64
        return "data:image/png;base64," + base64.b64encode((self.home / "theme" / name).read_bytes()).decode()

    def test_pictures_are_carried_inside_at_both_densities(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        body = self.rule(css, f"{self.ROW} .closeButton::before")
        self.assertIn(f'image-set(url("{self.picture_data("dot.png")}") 1x, url("{self.picture_data("dot@2x.png")}") 2x)', body)
        self.assertIn("background-size: 16px 14px !important;", body)
        self.assertEqual(re.findall(r'url\("(?!data:image/png;base64,)', css), [])

    def test_every_state_has_its_rule(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        self.rule(css, f".title-area:not(.WindowFocus) > {self.ROW} .closeButton::before")
        self.rule(css, f"{self.ROW}:hover .closeButton::before")
        self.rule(css, f"{self.ROW} .closeButton:active::before")
        self.assertNotIn(f"{self.ROW} .closeButton:hover::before", css)
        self.assertIn(self.picture_data("dot.png"), self.rule(css, f".title-area:not(.WindowFocus) > {self.ROW} .minimizeButton::before"))
        for button in ("maximizeButton", "restoreButton"):
            self.rule(css, f"{self.ROW} .{button}:active::before")

    def test_pointing_at_a_background_window_still_lights_its_buttons(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        inactive = f".title-area:not(.WindowFocus) > {self.ROW}"
        self.rule(css, f"{inactive}:hover .closeButton::before")
        self.rule(css, f"{inactive} .closeButton:active::before")
        places = [css.index(f"{inactive} .closeButton::before"), css.index(f"{inactive}:hover .closeButton::before"),
                  css.index(f"{inactive} .closeButton:active::before")]
        self.assertEqual(places, sorted(places))

    def test_colours_and_corners_reach_the_buttons(self):
        output = self.home / "app-theme"
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", output)
        css = (output / self.STYLE).read_text()
        self.assertIn("background-color: #d0d0d0 !important;", self.rule(css, f"{self.ROW} .closeButton::before"))
        self.assertIn("border-radius: 3px !important;", self.rule(css, f"{self.ROW} .closeButton::before"))
        self.assertIn("background-color: #e06060 !important;", self.rule(css, f"{self.ROW} .closeButton:hover::before"))
        self.assertIn("background-color: #e0e0e0 !important;", self.rule(css, f".title-area:not(.WindowFocus) > {self.ROW} .minimizeButton::before"))

    def test_buttons_sit_at_the_left_in_mac_order(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        self.assertIn("order: -1 !important;", self.rule(css, f".title-area > {self.ROW}"))
        slot = f":has(> .tool-tip-source) ~ :has(> .title-area > {self.ROW})"
        self.assertIn("order: -1 !important;", self.rule(css, slot))
        self.assertIn("left: 0 !important;", self.rule(css, f"{slot} > .title-area"))
        for button, place in (("closeButton", 1), ("minimizeButton", 2), ("maximizeButton", 3), ("restoreButton", 3)):
            self.assertIn(f"order: {place} !important;", self.rule(css, f"{self.ROW} .{button}"))
        self.assertIn("display: none !important;", self.rule(css, f"{self.ROW} .windowControlButton > *"))

    def test_the_row_takes_the_themes_size_spacing_and_inset(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        self.assertIn("padding: 0 7px !important;", self.rule(css, self.ROW))
        self.assertIn("width: 20px !important;", self.rule(css, f"{self.ROW} .windowControlButton"))
        before = self.rule(css, f"{self.ROW} .windowControlButton::before")
        self.assertIn("width: 16px !important;", before)
        self.assertIn("height: 14px !important;", before)
        row = 3 * 20 + 2 * 7
        slot = f":has(> .tool-tip-source) ~ :has(> .title-area > {self.ROW})"
        self.assertIn(f"flex: 0 0 {row}px !important;", self.rule(css, slot))
        self.assertIn(f"padding-inline-start: {row + 2}px !important;", self.rule(css, ".chatTabSetContainer.inclient"))

    def test_the_friends_header_glow_reaches_up_behind_the_buttons(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS) / self.STYLE).read_text()
        self.assertIn("padding-top: 21px !important;", self.rule(css, ".friendListHeaderContainer .currentUserContainer"))
        self.assertIn("top: 0 !important;", self.rule(css, ".friendListHeaderContainer .statusHeaderGlow"))

    def test_buttons_hover_alone_unless_the_theme_says_together(self):
        css = (self.picture_theme(self.PICTURE_BUTTONS.replace("hover_together = true\n", "")) / self.STYLE).read_text()
        self.rule(css, f"{self.ROW} .closeButton:hover::before")
        self.assertNotIn(f"{self.ROW}:hover .closeButton::before", css)

    def test_no_buttons_in_the_theme_writes_no_style(self):
        self.assertFalse((self.picture_theme("") / self.STYLE).exists())


def import_steam_window_buttons(case):
    sys.path.insert(0, str(SESSION_SOURCE_DIR))
    try:
        import steam_window_buttons
    finally:
        sys.path.remove(str(SESSION_SOURCE_DIR))
    case.addCleanup(sys.modules.pop, "steam_window_buttons", None)
    return steam_window_buttons


class SteamFolderCase(unittest.TestCase):
    # Steam's own sheet starts with a selector, minified
    STEAM_SHEET = b"button.DialogButton{color:#fff}" + b".Panel{display:flex}" * 60
    STYLE = ".title-bar-actions { order: -1 !important; }\n"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        environment = unittest.mock.patch.dict(os.environ, {"HOME": str(self.home), "XDG_DATA_HOME": str(self.home / "data")})
        environment.start()
        self.addCleanup(environment.stop)
        self.native = self.home / "data" / "Steam"
        self.flatpak = self.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"

    # the page as Steam ships it, the sheet named by a build hash
    SHEET = "chunk~7c8d31ab0c.css"
    PAGE = ('<!doctype html>\n<html>\n\t<head>\n\t\t<title>SharedJSContext</title>\n\t<script>globalThis.CLSTAMP="1";</script>'
            '<link rel="stylesheet" href="/css/{}?contenthash=CVi2CKiF"><link rel="modulepreload" href="/chunk~f025431ab0.js?contenthash=C8f2gWku">'
            '<script type="module" src="/library.js?contenthash=CVZWwsCP"></script></head>\n</html>\n')

    def install(self, folder, sheet=STEAM_SHEET, name=SHEET, page=PAGE):
        css = folder / "steamui" / "css"
        css.mkdir(parents=True, exist_ok=True)
        (folder / "steamui" / "index.html").write_text(page.format(name))
        (css / name).write_bytes(sheet)
        (css / name).chmod(0o755)
        return css / name

    def original(self, folder, name=SHEET):
        return folder / "steamui" / "css" / name.replace(".css", ".mavernix-original.css")

    def ours(self, folder):
        return folder / "steamui" / "mavernix" / "window-buttons.css"


class TestSteamSheetPatch(SteamFolderCase):
    def setUp(self):
        super().setUp()
        self.module = import_steam_window_buttons(self)
        settle = unittest.mock.patch.object(self.module, "SETTLE_SECONDS", 0)
        settle.start()
        self.addCleanup(settle.stop)

    def test_the_stub_imports_steams_sheet_and_the_style_at_the_same_size(self):
        sheet = self.install(self.native)
        self.assertEqual(self.module.patch(self.native, self.STYLE), "patched")
        stub = sheet.read_bytes()
        self.assertEqual(len(stub), len(self.STEAM_SHEET))
        self.assertEqual(stub.rstrip(b" "), self.module.HEADER
                         + b'@import url("chunk~7c8d31ab0c.mavernix-original.css");\n@import url("../mavernix/window-buttons.css");\n')
        self.assertEqual(self.original(self.native).read_bytes(), self.STEAM_SHEET)
        self.assertEqual(self.ours(self.native).read_text(), self.STYLE)
        self.assertEqual(sheet.stat().st_mode & 0o777, 0o755)

    def test_patching_again_writes_nothing(self):
        sheet = self.install(self.native)
        self.module.patch(self.native, self.STYLE)
        before = sheet.stat().st_ino, self.ours(self.native).stat().st_ino, self.original(self.native).stat().st_ino
        self.assertEqual(self.module.patch(self.native, self.STYLE), "unchanged")
        self.assertEqual(before, (sheet.stat().st_ino, self.ours(self.native).stat().st_ino,
                                  self.original(self.native).stat().st_ino))

    def test_a_sheet_steam_wrote_again_is_patched_again(self):
        sheet = self.install(self.native)
        self.module.patch(self.native, self.STYLE)
        update = b"button.DialogButton{color:#eee}" + b".Panel{display:grid}" * 90
        sheet.write_bytes(update)
        self.assertEqual(self.module.patch(self.native, self.STYLE), "patched")
        self.assertEqual(self.original(self.native).read_bytes(), update)
        self.assertEqual(len(sheet.read_bytes()), len(update))
        self.assertTrue(sheet.read_bytes().startswith(self.module.HEADER))

    def test_a_sheet_from_another_program_is_left_alone(self):
        for foreign in (b'/* Adwaita-for-Steam */\n@import url("library.original.css");' + b" " * 900,
                        b'@import url("theme.css");' + b" " * 900):
            sheet = self.install(self.native, foreign)
            self.assertEqual(self.module.patch(self.native, self.STYLE), "foreign_sheet")
            self.assertEqual(sheet.read_bytes(), foreign)
            self.assertFalse(self.original(self.native).exists())
            self.assertFalse(self.ours(self.native).exists())

    def test_a_sheet_still_being_written_waits(self):
        sheet = self.install(self.native)
        with unittest.mock.patch.object(self.module, "SETTLE_SECONDS", 60):
            self.assertEqual(self.module.patch(self.native, self.STYLE), "settling")
        self.assertEqual(sheet.read_bytes(), self.STEAM_SHEET)
        self.assertFalse(self.ours(self.native).exists())
        self.assertEqual(self.module.patch(self.native, self.STYLE), "patched")

    def test_steam_restamping_an_old_time_does_not_hide_a_fresh_write(self):
        sheet = self.install(self.native)
        os.utime(sheet, (1_000_000_000, 1_000_000_000))
        with unittest.mock.patch.object(self.module, "SETTLE_SECONDS", 60):
            self.assertEqual(self.module.patch(self.native, self.STYLE), "settling")

    def test_a_sheet_too_small_for_the_stub_is_left_alone(self):
        sheet = self.install(self.native, b"a{b:c}")
        self.assertEqual(self.module.patch(self.native, self.STYLE), "sheet_too_small")
        self.assertEqual(sheet.read_bytes(), b"a{b:c}")

    def test_no_sheet_writes_nothing(self):
        self.native.mkdir(parents=True)
        self.assertEqual(self.module.patch(self.native, self.STYLE), "no_sheet")
        self.assertEqual(list(self.native.iterdir()), [])

    def test_a_page_that_links_no_sheet_of_steams_writes_nothing(self):
        for page in ("<html><head></head></html>",
                     '<link rel="modulepreload" href="/css/{}">',
                     '<link rel="stylesheet" href="https://example.org/css/{}">',
                     '<link rel="stylesheet" href="/css/../{}">',
                     '<link rel="stylesheet" href="/css/missing.css">'):
            sheet = self.install(self.native, page=page)
            outside = sheet.parent.parent / sheet.name
            outside.write_bytes(self.STEAM_SHEET)
            self.assertEqual(self.module.patch(self.native, self.STYLE), "no_sheet", page)
            self.assertEqual((sheet.read_bytes(), outside.read_bytes()), (self.STEAM_SHEET, self.STEAM_SHEET))
            self.assertFalse(self.ours(self.native).parent.exists(), page)

    def test_the_sheet_is_the_first_one_steams_page_links(self):
        for name, page in (("library.css", '<link href="/css/{}" rel="stylesheet">'),
                           ("chunk~0a1b2c3d4e.css", "<link rel='stylesheet' href='/css/{}?contenthash=Ab_c-1'>"),
                           ("first.css", self.PAGE + '<link rel="stylesheet" href="/css/second.css">')):
            sheet = self.install(self.native, name=name, page=page)
            (sheet.parent / "second.css").write_bytes(self.STEAM_SHEET)
            self.assertEqual(self.module.patch(self.native, self.STYLE), "patched", page)
            self.assertIn(f'@import url("{self.original(self.native, name).name}");'.encode(), sheet.read_bytes())
            self.assertEqual(self.original(self.native, name).read_bytes(), self.STEAM_SHEET)
            self.assertEqual((sheet.parent / "second.css").read_bytes(), self.STEAM_SHEET)
            self.assertEqual(self.module.unpatch(self.native), "restored")

    def test_a_sheet_steam_renamed_is_patched_and_the_old_copy_dropped(self):
        old = self.install(self.native, name="library.css")
        self.module.patch(self.native, self.STYLE)
        old.unlink()
        update = b"button.DialogButton{color:#eee}" + b".Panel{display:grid}" * 90
        sheet = self.install(self.native, update)
        self.assertEqual(self.module.patch(self.native, self.STYLE), "patched")
        self.assertTrue(sheet.read_bytes().startswith(self.module.HEADER))
        self.assertEqual(self.original(self.native).read_bytes(), update)
        self.assertCountEqual([path.name for path in sheet.parent.iterdir()], [self.SHEET, self.original(self.native).name])
        self.assertEqual(self.module.patch(self.native, self.STYLE), "unchanged")

    def test_a_stub_steams_page_no_longer_links_gets_its_sheet_back(self):
        old = self.install(self.native, name="library.css")
        self.module.patch(self.native, self.STYLE)
        sheet = self.install(self.native)
        self.assertEqual(self.module.patch(self.native, self.STYLE), "patched")
        self.assertEqual(old.read_bytes(), self.STEAM_SHEET)
        self.assertEqual(old.stat().st_mode & 0o777, 0o755)
        self.assertFalse(self.original(self.native, "library.css").exists())
        self.assertTrue(sheet.read_bytes().startswith(self.module.HEADER))

    def test_a_new_style_reaches_steam(self):
        self.install(self.native)
        self.module.patch(self.native, self.STYLE)
        self.assertEqual(self.module.patch(self.native, ".closeButton { order: 9; }\n"), "style_updated")
        self.assertEqual(self.ours(self.native).read_text(), ".closeButton { order: 9; }\n")

    def test_a_lost_original_lets_steam_repair_the_sheet(self):
        # a stub of another size fails Steam's size check, so its next start writes the sheet again
        for undo in ("patch", "unpatch"):
            sheet = self.install(self.native)
            self.module.patch(self.native, self.STYLE)
            self.original(self.native).unlink()
            self.assertEqual(getattr(self.module, undo)(self.native, *((self.STYLE,) if undo == "patch" else ())),
                             "original_lost")
            self.assertNotEqual(len(sheet.read_bytes()), len(self.STEAM_SHEET))

    def test_unpatch_gives_steam_its_sheet_back(self):
        sheet = self.install(self.native)
        self.module.patch(self.native, self.STYLE)
        self.assertEqual(self.module.unpatch(self.native), "restored")
        self.assertEqual(sheet.read_bytes(), self.STEAM_SHEET)
        self.assertEqual(sheet.stat().st_mode & 0o777, 0o755)
        self.assertFalse(self.original(self.native).exists())
        self.assertFalse(self.ours(self.native).parent.exists())

    def test_unpatch_after_a_steam_update_drops_only_our_files(self):
        sheet = self.install(self.native)
        self.module.patch(self.native, self.STYLE)
        sheet.write_bytes(self.STEAM_SHEET + b"x")
        self.assertEqual(self.module.unpatch(self.native), "restored")
        self.assertEqual(sheet.read_bytes(), self.STEAM_SHEET + b"x")
        self.assertFalse(self.original(self.native).exists())
        self.assertFalse(self.ours(self.native).parent.exists())

    def test_unpatch_after_steam_renamed_its_sheet_drops_every_file_of_ours(self):
        old = self.install(self.native, name="library.css")
        self.module.patch(self.native, self.STYLE)
        old.unlink()
        sheet = self.install(self.native)
        self.assertEqual(self.module.unpatch(self.native), "restored")
        self.assertEqual([path.name for path in sheet.parent.iterdir()], [self.SHEET])
        self.assertEqual(sheet.read_bytes(), self.STEAM_SHEET)
        self.assertFalse(self.ours(self.native).parent.exists())

    def test_unpatch_gives_back_a_stub_steams_page_no_longer_links(self):
        old = self.install(self.native, name="library.css")
        self.module.patch(self.native, self.STYLE)
        self.install(self.native)
        self.assertEqual(self.module.unpatch(self.native), "restored")
        self.assertEqual(old.read_bytes(), self.STEAM_SHEET)
        self.assertCountEqual([path.name for path in old.parent.iterdir()], [self.SHEET, "library.css"])

    def test_unpatch_leaves_sheets_that_are_not_ours(self):
        for sheet_bytes in (self.STEAM_SHEET, b"/* Adwaita-for-Steam */\n" + b" " * 900):
            sheet = self.install(self.native, sheet_bytes)
            self.assertEqual(self.module.unpatch(self.native), "unchanged")
            self.assertEqual(sheet.read_bytes(), sheet_bytes)

    def test_every_steam_is_patched_and_each_change_logged_once(self):
        for folder in (self.native, self.flatpak):
            self.install(folder)
        (self.home / ".steam").mkdir()
        (self.home / ".steam" / "steam").symlink_to(self.native)
        last = {}
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.module.patch_every_steam(self.STYLE, last)
            self.module.patch_every_steam(self.STYLE, last)
        for folder in (self.native, self.flatpak):
            self.assertTrue((folder / "steamui/css" / self.SHEET).read_bytes().startswith(self.module.HEADER))
        self.assertEqual(said.getvalue().count("result=patched"), 2, said.getvalue())
        self.assertNotIn("unchanged", said.getvalue())

    def test_a_lasting_refusal_is_logged_once(self):
        self.install(self.native, b"/* Adwaita-for-Steam */\n" + b" " * 900)
        last = {}
        with contextlib.redirect_stderr(io.StringIO()) as said:
            for _ in range(3):
                self.module.patch_every_steam(self.STYLE, last)
        self.assertEqual(said.getvalue().count("result=foreign_sheet"), 1, said.getvalue())

    def test_without_a_style_every_steam_gets_its_sheet_back(self):
        for folder in (self.native, self.flatpak):
            self.install(folder)
            self.module.patch(folder, self.STYLE)
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.module.patch_every_steam(None, {})
        for folder in (self.native, self.flatpak):
            self.assertEqual((folder / "steamui/css" / self.SHEET).read_bytes(), self.STEAM_SHEET)
        self.assertEqual(said.getvalue().count("result=restored"), 2, said.getvalue())

    def test_a_failing_folder_is_logged_and_the_others_still_patched(self):
        for folder in (self.native, self.flatpak):
            self.install(folder)
        (self.native / "steamui" / "css").chmod(0o555)
        self.addCleanup((self.native / "steamui" / "css").chmod, 0o755)
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.module.patch_every_steam(self.STYLE, {})
        self.assertIn("result=failed", said.getvalue())
        self.assertIn(json.dumps(str(self.native)), said.getvalue())
        self.assertTrue((self.flatpak / "steamui/css" / self.SHEET).read_bytes().startswith(self.module.HEADER))

    def test_no_steam_gets_no_folder(self):
        self.module.patch_every_steam(self.STYLE, {})
        self.module.take_back_debugging()
        self.assertFalse((self.home / "data").exists())
        self.assertFalse((self.home / ".var").exists())


class TestSteamDebuggingFlag(SteamFolderCase):
    def setUp(self):
        super().setUp()
        self.module = import_steam_window_buttons(self)

    def flag(self, folder):
        return folder / ".cef-enable-remote-debugging"

    def test_our_old_flag_is_taken_back_and_the_users_kept(self):
        for folder in (self.native, self.flatpak):
            folder.mkdir(parents=True)
        self.flag(self.native).write_text(self.module.OUR_MARK)
        self.flag(self.flatpak).write_text("")
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.module.take_back_debugging()
        self.assertFalse(self.flag(self.native).exists())
        self.assertEqual(self.flag(self.flatpak).read_text(), "")
        self.assertIn("result=debugging_off", said.getvalue())

    def test_nothing_opens_the_port(self):
        self.install(self.native)
        self.module.patch_every_steam(self.STYLE, {})
        self.module.take_back_debugging()
        self.assertFalse(self.flag(self.native).exists())


class TestSteamButtonsWatcher(SteamFolderCase):
    def setUp(self):
        super().setUp()
        self.style = self.home / "window-buttons.css"
        self.style.write_text(self.STYLE)
        self.log = self.home / "watcher.log"
        self.session = subprocess.Popen(["sleep", "120"])
        self.addCleanup(self.end_session)
        self.sheet = self.install(self.native)

    def end_session(self):
        if self.session.poll() is None:
            self.session.kill()
            self.session.wait(5)

    def start(self):
        output = self.log.open("w")
        self.addCleanup(output.close)
        watcher = subprocess.Popen([sys.executable, str(SESSION_SOURCE_DIR / "steam_window_buttons.py"), str(self.style)],
                                   env={**os.environ, "DESKTOP_SESSION_PID": str(self.session.pid)},
                                   stderr=output, stdout=subprocess.DEVNULL)

        def stop():
            if watcher.poll() is None:
                watcher.kill()
                watcher.wait(5)
        self.addCleanup(stop)
        return watcher

    def wait_for(self, condition, what, seconds=10):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.05)
        self.fail(f"{what} did not happen within {seconds} s; the watcher said:\n{self.log.read_text()}")

    def patched(self):
        return self.sheet.read_bytes().startswith(b"/* mavernix")

    def test_a_steam_update_is_patched_again(self):
        self.start()
        self.wait_for(self.patched, "the first patch")
        update = self.STEAM_SHEET + b".New{}"
        self.sheet.write_bytes(update)
        self.wait_for(self.patched, "patching Steam's new sheet")
        self.assertEqual(self.original(self.native).read_bytes(), update)
        self.assertEqual(self.log.read_text().count("result=patched"), 2, self.log.read_text())

    def test_a_sheet_steam_renames_is_patched(self):
        self.start()
        self.wait_for(self.patched, "the first patch")
        self.sheet.unlink()
        self.sheet = self.install(self.native, name="chunk~0a1b2c3d4e.css")
        self.wait_for(self.patched, "patching the renamed sheet")
        self.wait_for(lambda: not self.original(self.native).exists(), "dropping the old copy")
        self.assertEqual(self.original(self.native, "chunk~0a1b2c3d4e.css").read_bytes(), self.STEAM_SHEET)

    def test_a_changed_style_reaches_steam(self):
        self.start()
        self.wait_for(self.patched, "the first patch")
        self.style.write_text(".closeButton { order: 9; }\n")
        self.wait_for(lambda: self.ours(self.native).read_text() == ".closeButton { order: 9; }\n", "copying the new style")
        self.assertIn("result=style_updated", self.log.read_text())

    def test_it_ends_with_the_session(self):
        watcher = self.start()
        self.wait_for(self.patched, "the first patch")
        self.end_session()
        self.assertEqual(watcher.wait(10), 0)
        self.assertIn("result=session_over", self.log.read_text())
        self.assertTrue(self.patched())


class TestSteamButtonsAtLogin(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name)
        (self.state / "paths.py").write_text("from pathlib import Path\nLIBRARY_DIR = Path('/nowhere')\n")
        sys.path[:0] = [str(self.state), str(SESSION_SOURCE_DIR)]
        sys.modules.pop("paths", None)
        try:
            import at_login
        finally:
            del sys.path[:2]
            sys.modules.pop("paths", None)
        self.addCleanup(sys.modules.pop, "at_login", None)
        self.addCleanup(sys.modules.pop, "steam_window_buttons", None)
        self.at_login = at_login
        self.settings = self.state / "shell.json"
        self.style = self.state / "app-theme/share/themes/DesktopTheme/steam/window-buttons.css"
        self.style.parent.mkdir(parents=True)
        self.style.write_text("/* style */\n")
        self.calls = unittest.mock.Mock()
        for name in ("start", "take_back_debugging", "patch_every_steam"):
            patcher = unittest.mock.patch(f"at_login.{name}", getattr(self.calls, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def set_up(self, config):
        self.at_login.set_up_steam_buttons(config, str(self.settings))
        return [(call[0], call[1]) for call in self.calls.mock_calls]

    def test_on_patches_steam_then_starts_the_watcher(self):
        calls = self.set_up({"steam": {"window_buttons": True}})
        self.assertEqual(calls[0], ("take_back_debugging", ()))
        self.assertEqual(calls[1], ("patch_every_steam", ("/* style */\n", {})))
        self.assertEqual(calls[2][0], "start")
        self.assertEqual(calls[2][1][0][1:], [str(SESSION_SOURCE_DIR / "steam_window_buttons.py"), str(self.style)])
        self.assertEqual(len(calls), 3)

    def test_off_restores_steam(self):
        for config in ({}, {"steam": {"window_buttons": False}}):
            self.calls.reset_mock()
            self.assertEqual(self.set_up(config), [("take_back_debugging", ()), ("patch_every_steam", (None, {}))])

    def test_a_theme_without_buttons_restores_steam(self):
        self.style.unlink()
        self.assertEqual(self.set_up({"steam": {"window_buttons": True}}),
                         [("take_back_debugging", ()), ("patch_every_steam", (None, {}))])

    def test_programs_kept_in_their_own_look_restore_steam(self):
        calls = self.set_up({"steam": {"window_buttons": True}, "gtk": {"use_theme": False}})
        self.assertEqual(calls, [("take_back_debugging", ()), ("patch_every_steam", (None, {}))])

    def test_steam_is_patched_before_any_program_starts(self):
        calls = unittest.mock.Mock()
        self.settings.write_text(json.dumps({"config": {"steam": {"window_buttons": True}}}))
        for name in ("set_up_steam_buttons", "start_listed_programs", "start_users_programs", "wait_for_tray",
                     "place_launchers_once", "hand_login_to_wallet", "tell_services", "start_xsettings",
                     "offer_new_theme_imports", "wait_for_x11_primary", "start_icon_cache_keeper",
                     "start_wine_entries_keeper", "start_steam_unread"):
            patcher = unittest.mock.patch(f"at_login.{name}", getattr(calls, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(self.settings)]), \
             unittest.mock.patch.dict(os.environ, {"DESKTOP_NESTED": ""}):
            self.at_login.main()
        names = [call[0] for call in calls.mock_calls]
        self.assertLess(names.index("set_up_steam_buttons"), names.index("start_listed_programs"))
        self.assertLess(names.index("set_up_steam_buttons"), names.index("start_users_programs"))

    def test_a_failure_does_not_stop_the_login(self):
        self.calls.take_back_debugging.side_effect = PermissionError("read-only")
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.set_up({"steam": {"window_buttons": True}}), [("take_back_debugging", ())])
        self.assertIn("read-only", said.getvalue())

    def test_the_real_steps_run_without_steam_or_optional_settings(self):
        real = sys.modules["steam_window_buttons"]
        with tempfile.TemporaryDirectory() as home, \
             unittest.mock.patch.dict(os.environ, {"HOME": home}), \
             unittest.mock.patch("at_login.take_back_debugging", real.take_back_debugging), \
             unittest.mock.patch("at_login.patch_every_steam", real.patch_every_steam), \
             contextlib.redirect_stderr(io.StringIO()):
            for name in ("XDG_DATA_HOME", "DESKTOP_SESSION_PID"):
                os.environ.pop(name, None)
            calls = self.set_up({"steam": {"window_buttons": True}})
            self.assertEqual(os.listdir(home), [])
        self.assertEqual([name for name, _ in calls], ["start"])


class TestGimpTitlebar(SessionTestCase):
    IMPORT = '@import url("mavernix/gimp/titlebar.css");\n'

    def config(self, version="3.2", style=None):
        folder = self.home / ".config/GIMP" / version
        folder.mkdir(parents=True)
        if style is not None:
            (folder / "gimp.css").write_text(style)
        return folder

    def link(self, *theme):
        return self.run_script("link_gimp_style.py", *theme)

    def test_each_version_gets_the_link_and_import(self):
        folders = [self.config("3.0"), self.config("3.2")]
        self.link("/run/theme")
        for folder in folders:
            self.assertEqual(os.readlink(folder / "mavernix"), "/run/theme")
            self.assertEqual((folder / "gimp.css").read_text(), self.IMPORT)

    def test_the_users_rules_stay_and_the_import_is_not_repeated(self):
        folder = self.config(style="#a { color: red; }\n")
        self.link("/run/theme")
        self.link("/run/theme")
        self.assertEqual((folder / "gimp.css").read_text(), self.IMPORT + "#a { color: red; }\n")

    def test_leaving_the_theme_removes_link_and_import(self):
        folder = self.config(style="#a { color: red; }\n")
        self.link("/run/theme")
        self.link()
        self.assertFalse((folder / "mavernix").is_symlink())
        self.assertEqual((folder / "gimp.css").read_text(), "#a { color: red; }\n")

    def test_a_folder_of_the_users_own_is_left_alone(self):
        folder = self.config()
        (folder / "mavernix").mkdir()
        self.link("/run/theme")
        self.assertFalse((folder / "gimp.css").exists())


class TestLibreOfficeBarRim(SessionTestCase):
    HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry">\n'
    OTHER = '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="SymbolStyle" oor:op="fuse"><value>auto</value></prop></item>\n'
    TAIL = "</oor:items>\n"

    def rim(self, value):
        return ('<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="NotebookbarColorTransparency" oor:op="fuse">'
                f"<value>{value}</value></prop></item>\n")

    def profile(self, body, version="4"):
        folder = self.home / ".config/libreoffice" / version / "user"
        folder.mkdir(parents=True)
        registry = folder / "registrymodifications.xcu"
        registry.write_text(self.HEAD + body + self.TAIL)
        return registry

    def link(self, *theme):
        return self.run_script("link_libreoffice_style.py", *theme)

    def test_every_profile_gets_a_bar_rim_in_the_dialog_colour(self):
        registries = [self.profile(self.OTHER, "4"), self.profile("", "5")]
        self.link("/run/theme")
        self.link("/run/theme")
        self.assertEqual(registries[0].read_text(), self.HEAD + self.OTHER + self.rim(255) + self.TAIL)
        self.assertEqual(registries[1].read_text(), self.HEAD + self.rim(255) + self.TAIL)

    def test_a_value_the_user_chose_stays(self):
        registry = self.profile(self.rim(40) + self.OTHER)
        self.link("/run/theme")
        self.assertEqual(registry.read_text(), self.HEAD + self.rim(40) + self.OTHER + self.TAIL)
        self.link()
        self.assertEqual(registry.read_text(), self.HEAD + self.rim(40) + self.OTHER + self.TAIL)

    def test_leaving_the_theme_gives_the_program_its_own_rim_back(self):
        registry = self.profile(self.OTHER)
        self.link("/run/theme")
        self.link()
        self.assertEqual(registry.read_text(), self.HEAD + self.OTHER + self.TAIL)

    def test_a_profile_never_started_and_a_file_of_another_shape_are_left_alone(self):
        (self.home / ".config/libreoffice/4/user").mkdir(parents=True)
        odd = self.home / ".config/libreoffice/5/user/registrymodifications.xcu"
        odd.parent.mkdir(parents=True)
        odd.write_text("not a registry")
        self.link("/run/theme")
        self.assertEqual(os.listdir(self.home / ".config/libreoffice/4/user"), [])
        self.assertEqual(odd.read_text(), "not a registry")

    def test_a_linked_registry_file_stays_a_link(self):
        registry = self.profile(self.OTHER)
        kept = self.home / "dotfiles.xcu"
        registry.rename(kept)
        registry.symlink_to(kept)
        self.link("/run/theme")
        self.assertTrue(registry.is_symlink())
        self.assertIn(self.rim(255), kept.read_text())

    ICONS = '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="SymbolStyle" oor:op="fuse"><value>elementary</value></prop></item>\n'

    def test_colour_icons_come_and_go_apart_from_the_rim(self):
        registry = self.profile("")
        self.link("--colour-icons")
        self.assertEqual(registry.read_text(), self.HEAD + self.ICONS + self.TAIL)
        self.link("/run/theme", "--colour-icons")
        self.link("/run/theme", "--colour-icons")
        self.assertEqual(registry.read_text(), self.HEAD + self.ICONS + self.rim(255) + self.TAIL)
        self.link("/run/theme")
        self.assertEqual(registry.read_text(), self.HEAD + self.rim(255) + self.TAIL)

    def test_icons_the_user_chose_stay(self):
        registry = self.profile(self.OTHER)
        self.link("--colour-icons")
        self.link()
        self.assertEqual(registry.read_text(), self.HEAD + self.OTHER + self.TAIL)


class TestLibreOfficeLaunchers(SessionTestCase):
    def setUp(self):
        super().setUp()
        self.program = self.home / "opt/libreoffice/program"
        self.program.mkdir(parents=True)
        soffice = self.program / "soffice"
        soffice.write_text('#!/bin/sh\necho "desktop=$OOO_FORCE_DESKTOP theme=$QT_QPA_PLATFORMTHEME"\n'
                           'printf "<%s>" "$@"\nexit 7\n')
        soffice.chmod(0o755)
        (self.program / "libvclplug_kf6lo.so").touch()
        self.system = self.home / "usr/local bin"
        self.system.mkdir(parents=True)
        (self.system / "libreoffice").symlink_to(soffice)
        writer = self.system / "lowriter"
        writer.write_text(f'#!/bin/sh\n{shlex.quote(str(soffice))} --writer "$@"\n')
        writer.chmod(0o755)
        self.plugins = Path(self.folder.name) / "qt/plugins"
        (self.plugins / "platformthemes").mkdir(parents=True)
        (self.plugins / "platformthemes/KDEPlasmaPlatformTheme6.so").touch()
        self.bin = self.home / "state/bin"
        self.path = f"{self.bin}:{self.system}"

    def write(self, *arguments):
        return self.run_script("write_libreoffice_launchers.py", self.bin, *arguments, environment={"PATH": self.path})

    def start(self, name, *arguments):
        return subprocess.run([name, *arguments], env={"PATH": self.path}, capture_output=True, text=True, timeout=10)

    def launchers(self):
        return sorted(os.listdir(self.bin)) if self.bin.exists() else []

    def test_each_installed_name_starts_it_as_a_plasma_program(self):
        self.write()
        self.write()
        self.assertEqual(self.launchers(), ["libreoffice", "lowriter"])
        started = self.start("libreoffice", "--calc", "two words.ods", "")
        self.assertEqual(started.stdout, "desktop=plasma6 theme=kde\n<--calc><two words.ods><>")
        self.assertEqual(started.returncode, 7)
        self.assertEqual(self.start("lowriter").stdout, "desktop=plasma6 theme=kde\n<--writer>")

    def test_without_its_kde_plugin_it_starts_as_before(self):
        self.write()
        (self.program / "libvclplug_kf6lo.so").unlink()
        self.write()
        self.assertEqual(self.launchers(), [])
        self.assertEqual(self.start("libreoffice").stdout, "desktop= theme=\n<>")

    def test_without_kdes_part_for_qt_programs_it_starts_as_before(self):
        (self.plugins / "platformthemes/KDEPlasmaPlatformTheme6.so").unlink()
        self.write()
        self.assertEqual(self.launchers(), [])

    def test_switched_off_only_its_own_launchers_go(self):
        self.write()
        own = self.bin / "lowriter"
        own.write_text("#!/bin/sh\necho mine\n")
        other = self.bin / "mavernix-sound"
        other.write_text("sound")
        self.write("--off")
        self.assertEqual(self.launchers(), ["lowriter", "mavernix-sound"])
        self.assertEqual(own.read_text(), "#!/bin/sh\necho mine\n")

    def test_a_program_of_the_users_own_under_that_name_is_kept(self):
        self.bin.mkdir(parents=True)
        own = self.bin / "libreoffice"
        own.write_text("#!/bin/sh\necho mine\n")
        self.write()
        self.assertEqual(own.read_text(), "#!/bin/sh\necho mine\n")
        self.assertEqual(self.launchers(), ["libreoffice", "lowriter"])


class TestCraftTheme(SessionTestCase):
    """The desktop theme as a theme file of the Craft apps."""

    CONTROLS = '[theme]\nname = "Slate"\n\n[controls]\nkvantum_base = "KvFlatLight"\n'
    LIGHT = 'window_color = "#ededed"\ntext_color = "#000000"\nbase_color = "#ffffff"\nhighlight_color = "#5199db"\n'
    DARK = 'window_color = "#2c2c2c"\ntext_color = "#aaaaaa"\nbase_color = "#282828"\nhighlight_color = "#223e66"\n'
    # an app refuses the whole file for one name it does not know, and these are the ones every version knows
    SHARED_NAMES = set("""
        accent.border accent.on_soft accent.soft accent.text caption.close_hover caption.close_text
        data.blue data.cyan data.green data.luma data.magenta data.red data.scope data.yellow
        data.series.0 data.series.1 data.series.2 data.series.3 data.series.4 data.series.5 data.series.6 data.series.7
        line.border line.control_edge line.divider line.focus line.frame line.grip line.knob_edge line.mark
        overlay.checker_dark overlay.checker_light overlay.grid overlay.guide overlay.halo overlay.handle_fill
        overlay.handle_stroke overlay.line overlay.marquee overlay.stroke
        state.disabled_fill state.hover state.match state.match_current state.pressed state.selected state.selected_hover
        state.stripe state.text_selection
        status.bad.border status.bad.solid status.bad.solid_hover status.bad.solid_pressed
        status.good.border status.good.solid status.good.solid_hover status.good.solid_pressed
        status.info.border status.info.solid status.info.solid_hover status.info.solid_pressed
        status.warn.border status.warn.solid status.warn.solid_hover status.warn.solid_pressed
        surface.background surface.canvas surface.canvas_pattern surface.chrome surface.control surface.inverse surface.knob
        surface.page surface.panel surface.raised surface.scrim surface.shadow surface.sunken
        text.disabled text.faint text.muted text.normal text.on_inverse text.on_selected text.on_status
    """.split())

    def written(self, theme):
        folder = self.home / "theme"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "theme.toml").write_text(theme)
        self.run_script("make_app_theme.py", folder, self.home / "app-theme")
        file = self.home / "app-theme/share/themes/DesktopTheme/craft/theme.json"
        return json.loads(file.read_text()) if file.exists() else None

    @staticmethod
    def luminance(color):
        parts = [int(color[at:at + 2], 16) / 255 for at in (1, 3, 5)]
        red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    def contrast(self, first, second):
        dim, bright = sorted((self.luminance(first), self.luminance(second)))
        return (bright + 0.05) / (dim + 0.05)

    def test_the_file_carries_the_themes_name_and_colours(self):
        theme = self.written(self.CONTROLS + self.LIGHT)
        self.assertEqual((theme["schema"], theme["schema_version"], theme["id"], theme["name"], theme["variants"]),
                         ("craft-design-theme", 1, "mavernix", "Slate", "light"))
        colors = theme["light"]
        self.assertEqual((colors["surface.panel"], colors["surface.sunken"], colors["text.normal"], colors["state.selected"]),
                         ("#ededed", "#ffffff", "#000000", "#5199db"))
        self.assertNotIn("dark", theme)
        self.assertEqual(list(theme["apps"]), ["designcraft"])

    def test_a_dark_theme_fills_the_dark_form(self):
        theme = self.written(self.CONTROLS + self.DARK)
        self.assertEqual(theme["variants"], "dark")
        self.assertEqual(theme["dark"]["surface.panel"], "#2c2c2c")
        self.assertNotIn("light", theme)

    def test_designcrafts_selected_rows_stay_legible_on_the_tint_it_lays_there(self):
        light = self.LIGHT.replace("#5199db", "#3875d7")
        table = '[creative_apps.apps.designcraft]\ncanvas_color = "#bac0c7"\nselected_text_color = "#101010"\n'
        dark = '[creative_apps]\naccent_color = "#3c7dd6"\n'
        # the tints are what its window shows for these two themes
        for look, colors, own, tint, ink in (("light", light, "", "#bacbe7", "#000000"), ("light", light, table, "#bacbe7", "#101010"),
                                             ("dark", self.DARK, dark, "#324868", "#ffffff")):
            with self.subTest(look=look, own=own):
                theme = self.written(self.CONTROLS + colors + own)
                app = theme["apps"]["designcraft"][look]
                self.assertEqual((app["text.on_selected"], theme[look]["text.on_selected"]), (ink, "#ffffff"))
                self.assertGreaterEqual(self.contrast(app["text.on_selected"], tint), 4.5)
                self.assertEqual(app["state.selected_hover"], tint)
                self.assertEqual(app.get("surface.canvas"), "#bac0c7" if own == table else None)

    def test_only_names_every_app_version_knows_are_written(self):
        own = '[creative_apps]\nred_color = "#fb2500"\n[creative_apps.apps.filmcraft]\nwindow_color = "#505050"\n'
        theme = self.written(self.CONTROLS + self.LIGHT + own)
        self.assertEqual(set(theme["light"]) - self.SHARED_NAMES, set())
        self.assertEqual(set(theme["apps"]["filmcraft"]["light"]) - self.SHARED_NAMES, set())

    def test_a_theme_sets_the_apps_colours_apart_from_its_controls(self):
        theme = self.written(self.CONTROLS + self.LIGHT + '[creative_apps]\ncanvas_color = "#929292"\nmisspelt = "#123456"\n')
        self.assertEqual(theme["light"]["surface.canvas"], "#929292")
        self.assertEqual(theme["light"]["surface.panel"], "#ededed")
        self.assertNotIn("#123456", json.dumps(theme))

    def test_one_app_gets_colours_of_its_own_over_the_shared_ones(self):
        own = ('[creative_apps]\ncanvas_color = "#929292"\nmatch_color = "#f7e800"\n'
               '[creative_apps.apps.filmcraft]\ncanvas_color = "#363636"\nred_color = "#fb2500"\n')
        theme = self.written(self.CONTROLS + self.LIGHT + own)
        film = theme["apps"]["filmcraft"]["light"]
        self.assertEqual((theme["light"]["surface.canvas"], film["surface.canvas"]), ("#929292", "#363636"))
        self.assertEqual((film["state.match"], film["data.red"]), ("#f7e800", "#fb2500"))
        self.assertNotIn("data.red", theme["light"])
        self.assertEqual(list(theme["apps"]["filmcraft"]), ["light"])

    def test_a_dark_app_look_inside_a_light_theme_stays_legible(self):
        own = '[creative_apps.apps.filmcraft]\nwindow_color = "#505050"\ntext_color = "#ffffff"\nbase_color = "#363636"\n'
        theme = self.written(self.CONTROLS + self.LIGHT + own)
        for name, colors in (("shared", theme["light"]), ("filmcraft", theme["apps"]["filmcraft"]["light"])):
            for ink, ratio in (("text.normal", 4.5), ("text.muted", 4.5), ("accent.text", 4.5), ("line.focus", 3), ("accent.border", 3),
                               *((f"status.{name}.border", 3) for name in ("good", "warn", "bad", "info"))):
                for ground in ("surface.panel", "surface.background"):
                    with self.subTest(look=name, ink=ink, ground=ground):
                        self.assertGreaterEqual(self.contrast(colors[ink], colors[ground]), ratio)

    def test_an_open_tab_stands_out_from_the_strip_it_is_on(self):
        film = '[creative_apps.apps.filmcraft]\nwindow_color = "#505050"\n'
        for controls, look, panel, strip in ((self.LIGHT, "light", "#ededed", "#dcdcdc"), (self.DARK, "dark", "#2c2c2c", "#232323")):
            with self.subTest(look=look):
                theme = self.written(self.CONTROLS + controls + film)
                colors, own = theme[look], theme["apps"]["filmcraft"][look]
                self.assertEqual((colors["surface.panel"], colors["surface.background"]), (panel, strip))
                self.assertEqual((own["surface.panel"], own["surface.background"]), ("#505050", "#404040"))

    def test_a_theme_can_give_the_strip_behind_tabs_a_colour(self):
        theme = self.written(self.CONTROLS + self.LIGHT + '[creative_apps]\ntab_bar_color = "#a2a2a2"\n')
        self.assertEqual((theme["light"]["surface.background"], theme["light"]["surface.panel"]), ("#a2a2a2", "#ededed"))
        self.assertGreaterEqual(self.contrast(theme["light"]["accent.text"], "#a2a2a2"), 4.5)

    def test_a_tool_bar_running_between_two_colours_gives_the_one_between_them(self):
        theme = self.written(self.CONTROLS + self.LIGHT + '[controls.tool_bar]\nfill = ["#f0f0f0ff", "#e0e0e0"]\n')
        self.assertEqual(theme["light"]["surface.chrome"], "#e8e8e8")

    def test_every_colour_is_one_the_apps_read(self):
        see_through = 'tooltip = { color = "#ffffc7f2", text_color = "#000000" }\n'
        theme = self.written(self.CONTROLS + self.LIGHT + see_through)
        self.assertEqual(theme["light"]["surface.inverse"], "#ffffc7")
        for name, color in theme["light"].items():
            with self.subTest(name=name):
                self.assertRegex(color, r"^#[0-9a-f]{6}([0-9a-f]{2})?$")

    def test_the_plain_theme_gets_a_file(self):
        self.run_script("make_app_theme.py", THEMES_DIR / "plain", self.home / "app-theme")
        file = self.home / "app-theme/share/themes/DesktopTheme/craft/theme.json"
        self.assertEqual(json.loads(file.read_text())["variants"], "light")

    def test_a_theme_without_the_colours_writes_none(self):
        self.assertIsNone(self.written(self.CONTROLS + 'window_color = "#ededed"\ntext_color = "#000000"\n'))


class TestCraftApps(SessionTestCase):
    """The desktop theme in the folder the Craft apps share."""

    def setUp(self):
        super().setUp()
        self.environment.pop("CRAFT_SUITE_DIR", None)
        self.suite = self.home / ".config/ArtCraft/themes"
        self.selection = self.suite / "selection.json"
        self.library = self.suite / "library/mavernix.json"

    def theme(self, variant="light", name="Slate"):
        folder = self.home / f"theme-{variant}"
        (folder / "craft").mkdir(parents=True, exist_ok=True)
        (folder / "craft/theme.json").write_text(json.dumps({"id": "mavernix", "name": name, "variants": variant}))
        return folder

    def link(self, *theme, **options):
        return self.run_script("link_craft_style.py", *theme, **options)

    def read(self):
        return json.loads(self.selection.read_text())

    def write(self, **values):
        self.suite.mkdir(parents=True, exist_ok=True)
        self.selection.write_text(json.dumps({"schema_version": 2, "revision": 7, "library_revision": 3, **values}))

    def test_the_apps_get_the_theme_and_show_it(self):
        self.link(self.theme())
        self.assertEqual(json.loads(self.library.read_text())["name"], "Slate")
        state = self.read()
        self.assertEqual(state["schema_version"], 2)
        self.assertEqual(state["suite"], {"theme": {"light": "mavernix"}, "mode": "light"})
        self.assertEqual((state["shown"], state["adopted"]), (["mavernix"], ["designcraft"]))
        self.assertEqual((state["revision"], state["library_revision"]), (1, 1))

    def test_a_second_login_changes_nothing(self):
        self.link(self.theme())
        before = [(file.read_text(), file.stat().st_mtime_ns) for file in (self.selection, self.library)]
        self.link(self.theme())
        self.assertEqual([(file.read_text(), file.stat().st_mtime_ns) for file in (self.selection, self.library)], before)

    def test_new_colours_reach_open_apps(self):
        self.link(self.theme())
        self.link(self.theme(name="Slate 2"))
        self.assertEqual(json.loads(self.library.read_text())["name"], "Slate 2")
        self.assertEqual((self.read()["revision"], self.read()["library_revision"]), (2, 2))

    def test_a_switch_to_a_dark_theme_takes_the_mode_along(self):
        self.link(self.theme())
        self.link(self.theme("dark"))
        self.assertEqual(self.read()["suite"], {"theme": {"dark": "mavernix"}, "mode": "dark"})
        self.link(self.theme())
        self.assertEqual(self.read()["suite"], {"theme": {"light": "mavernix"}, "mode": "light"})

    def test_what_the_user_picked_in_an_app_stays(self):
        picked = {"theme": {"light": "craft.pro", "dark": "ocean"}, "mode": "dark", "contrast": "high"}
        self.write(suite=picked, apps={"photocraft": {"mode": "dark"}}, shown=["ocean"])
        self.link(self.theme())
        state = self.read()
        self.assertEqual((state["suite"], state["apps"]), (picked, {"photocraft": {"mode": "dark"}}))
        self.assertEqual(state["shown"], ["mavernix", "ocean"])

    def test_what_filmcraft_writes_at_its_first_start_is_no_choice(self):
        start = {"theme": {"dark": "craft.studio", "light": "craft.pro"}, "mode": "dark", "contrast": "standard"}
        self.write(suite=start | {"motion": "reduced"}, written_by="filmcraft 0.21.1")
        self.link(self.theme())
        self.assertEqual(self.read()["suite"], {"theme": {"light": "mavernix"}, "mode": "light", "contrast": "standard", "motion": "reduced"})
        for suite, writer in ((start | {"mode": "light"}, "filmcraft 0.21.1"), (start | {"contrast": "high"}, "filmcraft 0.21.1"),
                              (start | {"theme": {"dark": "craft.studio", "light": "ocean"}}, "filmcraft 0.21.1"), (start, "photocraft 0.24.6"),
                              (start, None)):
            with self.subTest(suite=suite, writer=writer):
                self.write(suite=suite, written_by=writer)
                self.link(self.theme())
                self.assertEqual(self.read()["suite"], suite)

    def test_a_mode_goes_unset_beside_a_theme_the_user_picked(self):
        self.write(suite={"theme": {"light": "ocean"}})
        self.link(self.theme())
        self.assertEqual(self.read()["suite"], {"theme": {"light": "ocean"}})

    def test_a_mode_the_user_picked_stays_while_the_theme_does(self):
        self.link(self.theme())
        state = self.read()
        state["suite"]["mode"] = "system"
        self.selection.write_text(json.dumps(state))
        self.link(self.theme())
        self.assertEqual(self.read()["suite"]["mode"], "system")
        self.link(self.theme("dark"))
        self.assertEqual(self.read()["suite"], {"theme": {"dark": "mavernix"}, "mode": "system"})

    def test_keys_of_other_versions_are_kept(self):
        self.write(suite={"theme": {"later": "x"}, "hue": 4}, icons="round", favorites=["ocean"])
        self.link(self.theme())
        state = self.read()
        self.assertEqual((state["icons"], state["favorites"], state["suite"]["hue"]), ("round", ["ocean"], 4))
        self.assertEqual(state["suite"]["theme"], {"later": "x", "light": "mavernix"})
        self.assertEqual((state["revision"], state["library_revision"]), (8, 4))

    def test_the_first_form_of_the_file_is_brought_along(self):
        self.write(schema_version=1, suite={"theme": "ocean", "mode": "dark"}, apps={"wordcraft": {"theme": "navy"}})
        self.link(self.theme())
        self.assertEqual(self.read()["schema_version"], 2)
        self.assertEqual(self.read()["suite"], {"theme": {"light": "ocean", "dark": "ocean"}, "mode": "dark"})
        self.assertEqual(self.read()["apps"], {"wordcraft": {"theme": {"light": "navy", "dark": "navy"}}})

    def test_a_file_that_lists_no_shown_themes_shows_the_ones_in_use(self):
        self.write(suite={"theme": {"light": "ocean", "dark": "craft.pro"}})
        self.link(self.theme())
        self.assertEqual(self.read()["shown"], ["mavernix", "ocean"])

    def test_parts_an_app_left_empty_are_no_fault(self):
        self.write(suite=None, apps=None, shown=None, favorites=None, adopted=None)
        self.link(self.theme())
        state = self.read()
        self.assertEqual((state["suite"]["theme"], state["shown"]), ({"light": "mavernix"}, ["mavernix"]))
        self.assertEqual({"apps", "favorites"} & state.keys(), set())

    def test_without_the_theme_the_apps_get_their_own_look_back(self):
        self.link(self.theme())
        self.link()
        self.assertFalse(self.library.exists())
        state = self.read()
        self.assertEqual((state["suite"], state["shown"]), ({}, []))
        self.assertNotIn("adopted", state)
        self.assertEqual(state["library_revision"], 2)
        self.link()
        self.assertEqual(self.read(), state)

    def test_leaving_keeps_the_users_own_choices(self):
        self.link(self.theme())
        state = self.read()
        state["suite"] = {"theme": {"light": "mavernix", "dark": "ocean"}, "mode": "dark"}
        state["apps"] = {"designcraft": {"mode": "dark"}, "wordcraft": {"theme": {"light": "mavernix"}, "size": "compact"},
                         "gridcraft": {"theme": {"light": "mavernix"}}}
        state["shown"].append("ocean")
        state["favorites"] = ["mavernix", "ocean"]
        self.selection.write_text(json.dumps(state))
        self.link()
        state = self.read()
        self.assertEqual(state["suite"], {"theme": {"dark": "ocean"}, "mode": "dark"})
        self.assertEqual(state["apps"], {"designcraft": {"mode": "dark"}, "wordcraft": {"size": "compact"}})
        self.assertEqual((state["shown"], state["favorites"], state["adopted"]), (["ocean"], ["ocean"], ["designcraft"]))

    def test_an_app_the_user_set_apart_is_left_as_it_was_asked(self):
        self.write(apps={"designcraft": {"mode": "dark"}}, adopted=["designcraft"])
        self.link(self.theme())
        self.link()
        self.assertEqual(self.read()["adopted"], ["designcraft"])
        self.write(apps={"designcraft": {"mode": "dark"}})
        self.link(self.theme())
        self.assertNotIn("adopted", self.read())

    def test_the_library_counts_as_changed_only_when_it_is(self):
        self.link(self.theme())
        self.write()
        self.link(self.theme())
        self.assertEqual((self.read()["revision"], self.read()["library_revision"]), (8, 3))

    def test_an_app_reading_meanwhile_sees_the_old_file_whole(self):
        self.write(shown=["ocean"])
        with open(self.selection) as reader:
            self.link(self.theme())
            self.assertEqual(json.load(reader)["shown"], ["ocean"])

    def test_nothing_is_made_for_a_user_without_the_theme_or_the_apps(self):
        self.link()
        self.assertFalse(self.suite.exists())

    def test_a_file_that_cannot_be_read_is_left_as_it_is(self):
        for text in ("{", "[]", '{"schema_version": 3}', '{"revision": 1}', '{"schema_version": 2, "suite": []}',
                     '{"schema_version": 2, "suite": {"theme": "x"}}', '{"schema_version": 2, "shown": "x"}',
                     '{"schema_version": 2, "apps": {"wordcraft": 1}}', '{"schema_version": 2, "revision": "x"}'):
            for theme in ((self.theme(),), ()):
                with self.subTest(text=text, linked=bool(theme)):
                    self.suite.mkdir(parents=True, exist_ok=True)
                    self.selection.write_text(text)
                    result = self.link(*theme, may_fail=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("link_craft_style: ", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(self.selection.read_text(), text)
                    self.assertFalse(self.library.exists())

    def test_a_library_file_of_ours_that_was_damaged_is_written_again(self):
        self.link(self.theme())
        self.library.write_bytes(b"\xff\xfe{")
        self.link(self.theme())
        self.assertEqual(json.loads(self.library.read_text())["name"], "Slate")

    def test_a_folder_that_cannot_be_made_is_said_in_one_line(self):
        self.suite.parent.parent.mkdir(parents=True)
        self.suite.parent.write_text("a file where the folder belongs")
        result = self.link(self.theme(), may_fail=True)
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"\Alink_craft_style: .*ArtCraft.*\n\Z")

    def test_the_folder_the_apps_are_told_to_share_is_used(self):
        other = self.home / "suite"
        self.link(self.theme(), environment={"CRAFT_SUITE_DIR": str(other)})
        self.assertTrue((other / "library/mavernix.json").exists())
        self.assertFalse(self.suite.exists())

    def test_apps_told_to_share_nothing_get_nothing(self):
        self.link(self.theme(), environment={"CRAFT_SUITE_DIR": ""})
        self.assertFalse(self.suite.exists())

    def test_it_waits_for_an_app_that_is_writing(self):
        import fcntl
        self.suite.mkdir(parents=True)
        with open(self.suite / "selection.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = self.link(self.theme(), may_fail=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("busy", result.stderr)
            self.assertFalse(self.selection.exists())
        self.link(self.theme())
        self.assertEqual(self.read()["revision"], 1)


class TestReaperMenu(SessionTestCase):
    PLUGIN = "/lib/mavernix/reaper/reaper_mavernix_menu.so"
    FILES = "/lib/mavernix/reaper/reaper_mavernix_files.so"
    LINE = "menubar_height 0\n"

    def config(self, theme=None):
        folder = self.home / ".config/REAPER"
        folder.mkdir(parents=True)
        if theme is not None:
            (folder / "libSwell-user.colortheme").write_text(theme)
        return folder

    def link(self, *arguments):
        return self.run_script("link_reaper_menu.py", *arguments)

    def test_the_plugin_and_the_empty_bar_come_together(self):
        folder = self.config()
        self.link(self.PLUGIN)
        self.assertEqual(os.readlink(folder / "UserPlugins/reaper_mavernix_menu.so"), self.PLUGIN)
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), self.LINE)

    def test_the_users_theme_lines_stay(self):
        folder = self.config("default_font_face Inter\n")
        self.link(self.PLUGIN)
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "default_font_face Inter\n" + self.LINE)
        self.link()
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "default_font_face Inter\n")

    def test_a_theme_without_a_last_newline_stays_readable(self):
        folder = self.config("default_font_face Inter")
        self.link(self.PLUGIN)
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "default_font_face Inter\n" + self.LINE)

    def test_a_height_the_user_chose_is_left_alone(self):
        folder = self.config("menubar_height 30\n")
        self.link(self.PLUGIN)
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "menubar_height 30\n")
        self.assertFalse((folder / "UserPlugins/reaper_mavernix_menu.so").is_symlink())
        self.link()
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "menubar_height 30\n")

    def test_without_the_plugin_reaper_gets_its_bar_back(self):
        folder = self.config()
        self.link(self.PLUGIN)
        self.link()
        self.assertFalse((folder / "UserPlugins/reaper_mavernix_menu.so").is_symlink())
        self.assertFalse((folder / "libSwell-user.colortheme").exists())

    def test_a_second_run_changes_nothing(self):
        folder = self.config()
        self.link(self.PLUGIN)
        self.link(self.PLUGIN)
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), self.LINE)

    def test_a_file_of_the_users_own_is_not_replaced(self):
        folder = self.config()
        (folder / "UserPlugins").mkdir()
        (folder / "UserPlugins/reaper_mavernix_menu.so").write_text("mine")
        result = self.run_script("link_reaper_menu.py", self.PLUGIN, may_fail=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("reaper_mavernix_menu.so", result.stderr)
        self.assertEqual((folder / "UserPlugins/reaper_mavernix_menu.so").read_text(), "mine")
        self.assertFalse((folder / "libSwell-user.colortheme").exists())

    def test_the_file_dialogs_link_on_their_own(self):
        folder = self.config("default_font_face Inter\n")
        self.link("--files", self.FILES)
        self.assertEqual(os.readlink(folder / "UserPlugins/reaper_mavernix_files.so"), self.FILES)
        self.assertFalse((folder / "UserPlugins/reaper_mavernix_menu.so").exists())
        self.assertEqual((folder / "libSwell-user.colortheme").read_text(), "default_font_face Inter\n")
        self.link("--files", self.FILES, self.PLUGIN)
        self.assertTrue((folder / "UserPlugins/reaper_mavernix_menu.so").is_symlink())
        self.link(self.PLUGIN)
        self.assertFalse((folder / "UserPlugins/reaper_mavernix_files.so").is_symlink())
        self.assertTrue((folder / "UserPlugins/reaper_mavernix_menu.so").is_symlink())

    def test_a_file_dialog_plugin_of_the_users_own_is_kept(self):
        folder = self.config()
        (folder / "UserPlugins").mkdir()
        (folder / "UserPlugins/reaper_mavernix_files.so").write_text("mine")
        result = self.run_script("link_reaper_menu.py", "--files", self.FILES, may_fail=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("reaper_mavernix_files.so", result.stderr)
        self.link()
        self.assertEqual((folder / "UserPlugins/reaper_mavernix_files.so").read_text(), "mine")

    def test_reaper_never_started_is_fine(self):
        self.home.mkdir(parents=True)
        self.link(self.PLUGIN)
        self.assertFalse((self.home / ".config/REAPER").exists())


class TestMozillaProfiles(SessionTestCase):
    def profile(self, root, name="abc.default", user_chrome=None, user_js=None):
        profile = self.home / root / name
        (profile).mkdir(parents=True)
        (self.home / root / "profiles.ini").write_text(f"[General]\nVersion=2\n\n[Profile0]\nName=d\nIsRelative=1\nPath={name}\n")
        if user_chrome is not None:
            (profile / "chrome").mkdir()
            (profile / "chrome/userChrome.css").write_text(user_chrome)
        if user_js is not None:
            (profile / "user.js").write_text(user_js)
        return profile

    def link(self, theme="/run/theme"):
        return self.run_script("link_mozilla_style.py", theme)

    MENU_IMPORT = '@import url("mavernix/mozilla/global-menu.css");\n'
    IMPORT = MENU_IMPORT + '@import url("mavernix/mozilla/titlebar.css");\n'
    MENU_PREFS = ('user_pref("widget.gtk.global-menu.enabled", {0}); // mavernix\n'
                  'user_pref("widget.gtk.global-menu.wayland.enabled", {0}); // mavernix\n')
    PREF = 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n' + MENU_PREFS.format("true")

    def test_every_program_folder_gets_the_style(self):
        profiles = [self.profile(root) for root in (".config/mozilla/firefox", ".mozilla/firefox", ".config/thunderbird", ".thunderbird")]
        self.link()
        for profile in profiles:
            self.assertEqual(os.readlink(profile / "chrome/mavernix"), "/run/theme")
            self.assertEqual((profile / "chrome/userChrome.css").read_text(), self.IMPORT)
            self.assertEqual((profile / "user.js").read_text(), self.PREF)

    def test_the_users_own_rules_stay_behind_the_import(self):
        profile = self.profile(".config/thunderbird", user_chrome="#a { color: red; }\n", user_js='user_pref("a", 1);\n')
        self.link()
        self.assertEqual((profile / "chrome/userChrome.css").read_text(), self.IMPORT + "#a { color: red; }\n")
        self.assertEqual((profile / "user.js").read_text(), 'user_pref("a", 1);\n' + self.PREF)

    def test_a_linked_style_file_stays_a_link(self):
        profile = self.profile(".config/thunderbird")
        dotfiles = self.home / "dotfiles"
        dotfiles.mkdir()
        (dotfiles / "style.css").write_text("#a { color: red; }\n")
        (profile / "chrome").mkdir()
        (profile / "chrome/userChrome.css").symlink_to(dotfiles / "style.css")
        self.link()
        self.assertTrue((profile / "chrome/userChrome.css").is_symlink())
        self.assertEqual((dotfiles / "style.css").read_text(), self.IMPORT + "#a { color: red; }\n")

    def test_a_second_run_changes_nothing(self):
        profile = self.profile(".config/thunderbird", user_chrome="#a { color: red; }\n")
        self.link()
        first = ((profile / "chrome/userChrome.css").read_text(), (profile / "user.js").read_text())
        self.link("/run/other")
        self.assertEqual(first, ((profile / "chrome/userChrome.css").read_text(), (profile / "user.js").read_text()))
        self.assertEqual(os.readlink(profile / "chrome/mavernix"), "/run/other")

    def test_a_setting_the_user_chose_is_left_alone(self):
        chosen = 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", false);\n'
        profile = self.profile(".config/thunderbird", user_js=chosen)
        self.link()
        self.assertEqual((profile / "user.js").read_text(), chosen + self.MENU_PREFS.format("true"))

    def test_a_profile_outside_the_folder_is_found(self):
        elsewhere = self.home / "mail/profile"
        elsewhere.mkdir(parents=True)
        root = self.home / ".thunderbird"
        root.mkdir()
        (root / "profiles.ini").write_text(f"[Profile0]\nIsRelative=0\nPath={elsewhere}\n")
        self.link()
        self.assertTrue((elsewhere / "chrome/mavernix").is_symlink())

    def test_a_profile_that_is_gone_is_skipped(self):
        root = self.home / ".thunderbird"
        root.mkdir(parents=True)
        (root / "profiles.ini").write_text("[Profile0]\nIsRelative=1\nPath=gone\n")
        self.link()
        self.assertFalse((root / "gone").exists())

    def test_a_folder_of_the_users_own_is_not_replaced(self):
        profile = self.profile(".config/thunderbird")
        (profile / "chrome/mavernix").mkdir(parents=True)
        result = self.run_script("link_mozilla_style.py", "/run/theme", may_fail=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("chrome/mavernix", result.stderr)
        self.assertFalse((profile / "chrome/mavernix").is_symlink())
        self.assertFalse((profile / "chrome/userChrome.css").exists())

    def test_menus_turn_off_when_the_theme_goes(self):
        profile = self.profile(".config/thunderbird")
        self.link()
        self.run_script("link_mozilla_style.py")
        text = (profile / "user.js").read_text()
        self.assertIn(self.MENU_PREFS.format("false"), text)
        self.assertNotIn(self.MENU_PREFS.format("true"), text)
        self.link()
        self.assertEqual((profile / "user.js").read_text().count("global-menu"), 2)
        self.assertIn(self.MENU_PREFS.format("true"), (profile / "user.js").read_text())

    def test_a_profile_that_never_had_menus_gets_no_settings_without_a_theme(self):
        profile = self.profile(".config/thunderbird", user_js='user_pref("a", 1);\n')
        self.run_script("link_mozilla_style.py")
        self.assertEqual((profile / "user.js").read_text(), 'user_pref("a", 1);\n')

    def test_the_opt_out_keeps_the_local_menu_bar(self):
        profile = self.profile(".config/thunderbird")
        self.link()
        self.run_script("link_mozilla_style.py", "/run/theme", environment={"MAVERNIX_GLOBAL_MENU": "0"})
        self.assertNotIn(self.MENU_IMPORT, (profile / "chrome/userChrome.css").read_text())
        self.assertIn("titlebar.css", (profile / "chrome/userChrome.css").read_text())
        self.assertIn(self.MENU_PREFS.format("false"), (profile / "user.js").read_text())

    def test_a_menu_setting_the_user_chose_is_left_alone(self):
        chosen = 'user_pref("widget.gtk.global-menu.enabled", false);\n'
        profile = self.profile(".config/thunderbird", user_js=chosen)
        self.link()
        text = (profile / "user.js").read_text()
        self.assertIn(chosen, text)
        self.assertEqual(text.count("widget.gtk.global-menu.enabled"), 1)
        self.assertIn('user_pref("widget.gtk.global-menu.wayland.enabled", true); // mavernix\n', text)

    def test_no_theme_takes_the_link_away_and_nothing_else(self):
        profile = self.profile(".config/thunderbird", user_chrome="#a { color: red; }\n")
        self.link()
        self.run_script("link_mozilla_style.py")
        self.assertFalse((profile / "chrome/mavernix").is_symlink())
        self.assertIn("#a { color: red; }", (profile / "chrome/userChrome.css").read_text())

    def test_no_programs_at_all_is_fine(self):
        self.home.mkdir(parents=True)
        self.link()


class SessionLog(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        self.state = self.root / "state"

    def new_log(self, state=None):
        result = subprocess.run(
            ["bash", str(SESSION_SOURCE_DIR / "new-session-log"), str(self.runtime)],
            env={**os.environ, "XDG_STATE_HOME": str(state or self.state)},
            capture_output=True, text=True, timeout=10, check=True,
        )
        return Path(result.stdout.strip())

    def test_log_is_on_disk_and_linked_from_runtime(self):
        log = self.new_log()
        self.assertTrue(log.exists())
        self.assertTrue(log.is_relative_to(self.state))
        self.assertEqual((self.runtime / "session.log").resolve(), log.resolve())

    def test_replaces_a_plain_runtime_log(self):
        (self.runtime / "session.log").write_text("old")
        self.new_log()
        self.assertTrue((self.runtime / "session.log").is_symlink())

    def test_keeps_the_last_five(self):
        logs = self.state / "mavernix" / "logs"
        logs.mkdir(parents=True)
        for day in range(1, 9):
            old = logs / f"session-2026-01-0{day}-000000.log"
            old.write_text("x")
            os.utime(old, (day * 86400, day * 86400))
        newest = self.new_log()
        kept = sorted(p.name for p in logs.iterdir())
        self.assertEqual(len(kept), 5, kept)
        self.assertIn(newest.name, kept)
        self.assertIn("session-2026-01-08-000000.log", kept)
        self.assertNotIn("session-2026-01-04-000000.log", kept)

    def test_falls_back_to_runtime_when_disk_cannot_be_written(self):
        blocked = self.root / "file"
        blocked.write_text("")
        self.assertEqual(self.new_log(state=blocked), self.runtime / "session.log")


class ShellStart(unittest.TestCase):
    def test_shell_starts_when_runtime_dir_is_full(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copy(SESSION_SOURCE_DIR / "run-shell", root)
            (root / "paths.sh").write_text("shell_dir=/nowhere\n")
            (root / "desktop.env").write_text("")
            (root / "shell.pid").symlink_to("/dev/full")
            fake = root / "qs"
            fake.write_text('#!/bin/sh\necho started > "$STARTED"\n')
            fake.chmod(0o755)
            started = root / "started"
            result = subprocess.run(
                ["bash", str(root / "run-shell")],
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}",
                     "STARTED": str(started),
                     "DESKTOP_SHELL_SETTINGS": str(root / "shell.json")},
                capture_output=True, text=True, timeout=10,
            )
            self.assertTrue(started.exists(), f"rc={result.returncode} stderr={result.stderr}")



class SettingsPanesTest(unittest.TestCase):
    def test_every_group_names_a_pane_the_program_has(self):
        window = (SESSION_SOURCE_DIR.parent / "apps" / "settings" / "settings-window.cpp").read_text()
        known = set(re.findall(r'^    \{"([a-z]+)", "', window, re.M))
        self.assertIn("datetime", known)
        config = tomllib.loads((CONFIG_DIR / "plain.toml").read_text())
        named = [name for group in config["settings"]["groups"] for name in group]
        self.assertEqual(sorted(set(named) - known), [])
        self.assertEqual(sorted(known - set(named)), [])
        self.assertEqual(len(named), len(set(named)))


class ProgramMenuTest(unittest.TestCase):
    """KDE's Open With lists programs from the session's applications.menu, read by KDE's own menu builder."""

    PROGRAMS = {
        "painter": "Graphics;", "uncategorised": None, "files": "System;FileManager;",
        "terminal": "System;TerminalEmulator;", "game": "Game;", "system-game": "System;Game;",
        "mavernix-settings": "Settings;", "mavernix-app-store": "Settings;PackageManager;",
        "mavernix-app-grid": "System;", "mavernix-theme-installer": "System;", "tweaker": "Settings;Qt;",
    }

    def menu_environment(self, folder):
        return {"PATH": os.environ["PATH"], "HOME": str(folder / "home"),
                "XDG_CONFIG_HOME": str(folder / "home" / ".config"),
                "XDG_DATA_HOME": str(folder / "home" / ".local" / "share"),
                "XDG_CACHE_HOME": str(folder / "cache"), "XDG_RUNTIME_DIR": str(folder / "runtime"),
                "XDG_CONFIG_DIRS": str(folder / "settings"), "XDG_DATA_DIRS": str(folder / "data")}

    def menu_places(self, with_menu=True, folder=None):
        folder = folder or Path(self.enterContext(tempfile.TemporaryDirectory()))
        applications = folder / "data" / "applications"
        applications.mkdir(parents=True)
        for name, categories in self.PROGRAMS.items():
            lines = ["[Desktop Entry]", "Type=Application", f"Name={name}", "Exec=true"]
            lines += [f"Categories={categories}"] if categories else []
            (applications / f"{name}.desktop").write_text("\n".join(lines) + "\n")
        shutil.copytree(SESSION_SOURCE_DIR / "menus", folder / "data" / "desktop-directories",
                        ignore=shutil.ignore_patterns("*.menu"))
        (folder / "settings" / "menus").mkdir(parents=True)
        if with_menu:
            (folder / "settings" / "menus" / "applications.menu").symlink_to(SESSION_SOURCE_DIR / "menus" / "applications.menu")
        environment = self.menu_environment(folder)
        result = subprocess.run(["kbuildsycoca6", "--menutest"], env=environment, capture_output=True,
                                text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return {line.split("\t")[1].removesuffix(".desktop"): line.split("\t")[0]
                for line in result.stdout.splitlines() if line.count("\t") >= 1}

    def test_every_program_is_listed_with_games_and_utilities_in_folders(self):
        self.assertEqual(self.menu_places(), {
            "painter": "/", "uncategorised": "/", "files": "/", "terminal": "Utilities/", "game": "Games/",
            "system-game": "Games/", "mavernix-settings": "/", "mavernix-app-store": "/",
            "mavernix-app-grid": "/", "mavernix-theme-installer": "Utilities/", "tweaker": "Utilities/",
        })

    def test_without_the_menu_no_program_is_listed(self):
        self.assertEqual(self.menu_places(with_menu=False), {})

    def test_folders_have_finders_folder_pictures(self):
        for name, icon in (("games", "folder-games"), ("utilities", "folder-utilities")):
            entry = configparser.ConfigParser(interpolation=None)
            entry.read(SESSION_SOURCE_DIR / "menus" / f"mavernix-{name}.directory")
            self.assertEqual(entry["Desktop Entry"]["Icon"], icon)

    def test_the_session_hands_the_menu_to_programs(self):
        start = (SESSION_SOURCE_DIR / "start-desktop").read_text()
        self.assertIn('ln -s "$session_dir/menus/applications.menu" "$session_settings/menus/applications.menu"', start)
        self.assertLess(start.index("menus/applications.menu"), start.index('add_config_dir "$session_settings"'))

    def cache_lists_games(self, environment):
        caches = list(Path(environment["XDG_CACHE_HOME"]).glob("ksycoca6_*"))
        self.assertEqual(len(caches), 1, caches)
        return "Games/".encode("utf-16-be") in caches[0].read_bytes()

    def test_login_rebuilds_a_program_cache_made_before_the_menu_was_linked(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.menu_places(with_menu=False, folder=folder)
        environment = self.menu_environment(folder)
        self.assertEqual(subprocess.run(["kbuildsycoca6"], env=environment, capture_output=True, timeout=60).returncode, 0)
        self.assertFalse(self.cache_lists_games(environment))
        (folder / "settings" / "menus" / "applications.menu").symlink_to(SESSION_SOURCE_DIR / "menus" / "applications.menu")
        start = (SESSION_SOURCE_DIR / "start-desktop").read_text()
        rebuilds = [line for line in start.splitlines() if "kbuildsycoca6" in line and not line.lstrip().startswith("#")]
        self.assertEqual(len(rebuilds), 1, rebuilds)
        self.assertLess(start.rindex("add_data_dir "), start.index(rebuilds[0]))
        self.assertLess(start.index(rebuilds[0]), start.index("exec wayfire"))
        result = subprocess.run(["bash", "-euo", "pipefail", "-c", rebuilds[0]], env={**environment, "state_dir": str(folder)},
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.cache_lists_games(environment))
        self.assertFalse((folder / "login.log").exists())

    def test_a_failed_program_cache_rebuild_is_logged_and_login_goes_on(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "bin").mkdir()
        (folder / "bin" / "kbuildsycoca6").write_text("#!/bin/sh\nexit 3\n")
        (folder / "bin" / "kbuildsycoca6").chmod(0o755)
        start = (SESSION_SOURCE_DIR / "start-desktop").read_text()
        line = next(line for line in start.splitlines() if "kbuildsycoca6" in line and not line.lstrip().startswith("#"))
        result = subprocess.run(["bash", "-euo", "pipefail", "-c", line + "\necho went_on"],
                                env={"PATH": f"{folder / 'bin'}:/usr/bin", "state_dir": str(folder)},
                                capture_output=True, text=True, timeout=60)
        self.assertEqual((result.returncode, result.stdout), (0, "went_on\n"), result.stderr)
        self.assertEqual((folder / "login.log").read_text(), "[start-desktop] program_cache result=failed rc=3\n")


class TestSteamDropsTakenOut(unittest.TestCase):
    """The Steam drops library is gone, so a login takes it back out of every
    Steam launcher an older version put it in, and leaves the rest as it was."""

    OURS = "env LD_PRELOAD=/usr/lib/mavernix/steam-drops/libmavernix-steam-drops.so "
    USER_ENTRY = ("[Desktop Entry]\nName=Steam\nExec=/usr/bin/mullvad-exclude /usr/bin/steam %U\nActions=Store;\n\n"
                  "[Desktop Action Store]\nName=Store\nExec=/usr/bin/mullvad-exclude /usr/bin/steam steam://store\n")
    AUTOSTART = ("[Desktop Entry]\nName=Steam\n"
                 "Exec=/usr/bin/mullvad-exclude env STEAM_FORCE_DESKTOPUI_SCALING=1 /usr/bin/steam -silent %U\n")
    SYSTEM_ENTRY = "[Desktop Entry]\nName=Steam\nExec=/usr/bin/steam %U\n"
    MARK = "X-Mavernix-Steam-Drops=copy\n"

    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        self.apps, self.autostart = root / "data" / "applications", root / "config" / "autostart"
        system = root / "system" / "applications"
        for folder in (self.apps, self.autostart, system):
            folder.mkdir(parents=True)
        (system / "steam.desktop").write_text(self.SYSTEM_ENTRY)
        self.env = {"HOME": str(root), "XDG_DATA_HOME": str(root / "data"), "XDG_CONFIG_HOME": str(root / "config"),
                    "XDG_DATA_DIRS": str(root / "system")}
        spec = importlib.util.spec_from_file_location("undo_steam_drops", SESSION_SOURCE_DIR / "undo_steam_drops.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def ours(self, text, library=None):
        insert = self.OURS if library is None else f"env LD_PRELOAD={library} "
        return text.replace("/usr/bin/steam ", insert + "/usr/bin/steam ")

    def test_our_part_comes_out_of_both_launchers_byte_for_byte(self):
        (self.apps / "steam.desktop").write_text(self.ours(self.USER_ENTRY))
        (self.autostart / "steam.desktop").write_text(self.ours(self.AUTOSTART))
        lines = self.module.apply(self.env)
        self.assertEqual((self.apps / "steam.desktop").read_text(), self.USER_ENTRY)
        self.assertEqual((self.autostart / "steam.desktop").read_text(), self.AUTOSTART)
        self.assertEqual(len(lines), 2, lines)

    def test_a_library_from_any_folder_comes_out(self):
        moved = "/run/host/usr/lib/mavernix/steam-drops/libmavernix-steam-drops.so"
        (self.apps / "steam.desktop").write_text(self.ours(self.USER_ENTRY, moved))
        self.module.apply(self.env)
        self.assertEqual((self.apps / "steam.desktop").read_text(), self.USER_ENTRY)

    def test_our_unchanged_copy_of_the_system_launcher_is_removed(self):
        (self.apps / "steam.desktop").write_text(self.ours(self.SYSTEM_ENTRY.replace(
            "[Desktop Entry]\n", "[Desktop Entry]\n" + self.MARK)))
        self.module.apply(self.env)
        self.assertFalse((self.apps / "steam.desktop").exists())

    def test_a_copy_the_user_changed_stays_without_our_part(self):
        changed = self.SYSTEM_ENTRY.replace("[Desktop Entry]\n", "[Desktop Entry]\n" + self.MARK).replace(
            "Name=Steam", "Name=My Steam")
        (self.apps / "steam.desktop").write_text(self.ours(changed))
        self.module.apply(self.env)
        self.assertEqual((self.apps / "steam.desktop").read_text(), self.SYSTEM_ENTRY.replace("Name=Steam", "Name=My Steam"))

    def test_a_launcher_without_our_part_is_not_written(self):
        entry = self.apps / "steam.desktop"
        entry.write_text(self.USER_ENTRY.replace("/usr/bin/steam %U", "env LD_PRELOAD=/opt/mine.so /usr/bin/steam %U"))
        entry.chmod(0o750)
        os.utime(entry, (1, 1))
        self.assertEqual(self.module.apply(self.env), [])
        self.assertEqual(entry.stat().st_mtime, 1)
        self.assertEqual(entry.stat().st_mode & 0o777, 0o750)

    def test_the_mode_of_a_launcher_is_kept(self):
        entry = self.apps / "steam.desktop"
        entry.write_text(self.ours(self.USER_ENTRY))
        entry.chmod(0o750)
        self.module.apply(self.env)
        self.assertEqual(entry.stat().st_mode & 0o777, 0o750)

    def test_no_launchers_is_nothing_to_do(self):
        self.assertEqual(self.module.apply(self.env), [])
        self.assertEqual(list(self.apps.iterdir()), [])


class TestShellWaitsForServices(unittest.TestCase):
    """At login the shell starts once services have the session's environment,
    or a portal it asks at once comes up without a display."""

    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        (folder / "session").mkdir()
        shutil.copy(SESSION_SOURCE_DIR / "run-shell", folder / "session" / "run-shell")
        (folder / "session" / "paths.sh").write_text(f"shell_dir={folder / 'shell'}\n")
        self.state = folder / "state"
        self.state.mkdir()
        (self.state / "desktop.env").write_text("")
        (folder / "bin").mkdir()
        self.started_file = folder / "qs-started"
        qs = folder / "bin" / "qs"
        qs.write_text(f"#!/bin/sh\ndate +%s.%N > {self.started_file}\n")
        qs.chmod(0o755)
        self.folder = folder

    def run_shell(self, pid, mark_later=None):
        environment = dict(os.environ, PATH=f"{self.folder / 'bin'}:{os.environ['PATH']}",
                           DESKTOP_SHELL_SETTINGS=str(self.state / "shell.json"), DESKTOP_SESSION_PID=pid)
        began = time.time()
        shell = subprocess.Popen([str(self.folder / "session" / "run-shell")], env=environment,
                                 stderr=subprocess.PIPE, text=True)
        marked = None
        if mark_later is not None:
            time.sleep(mark_later)
            (self.state / "services-told").write_text(pid)
            marked = time.time()
        _, errors = shell.communicate(timeout=15)
        self.assertEqual(shell.returncode, 0, errors)
        return began, marked, float(self.started_file.read_text()), errors

    def test_at_login_the_shell_starts_once_services_are_told(self):
        _, marked, started, _ = self.run_shell("4242", mark_later=0.6)
        self.assertGreaterEqual(started, marked)
        self.assertLess(started - marked, 0.5)

    def test_a_mark_from_an_earlier_login_does_not_count(self):
        (self.state / "services-told").write_text("1111")
        _, marked, started, _ = self.run_shell("4242", mark_later=0.6)
        self.assertGreaterEqual(started, marked)

    def test_a_restart_in_the_same_session_starts_at_once(self):
        (self.state / "services-told").write_text("4242")
        began, _, started, errors = self.run_shell("4242")
        self.assertLess(started - began, 0.4)
        self.assertNotIn("[run-shell]", errors)

    def test_with_no_mark_the_shell_still_starts_and_says_why(self):
        began, _, started, errors = self.run_shell("4242")
        self.assertGreater(started - began, 4.5)
        self.assertIn("[run-shell] services result=deadline waited_s=5", errors)


class TestAtLoginTellsTheShell(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        (folder / "paths.py").write_text(f"from pathlib import Path\nLIBRARY_DIR = Path({str(folder / 'lib')!r})\n")
        sys.path[:0] = [str(folder), str(SESSION_SOURCE_DIR)]
        sys.modules.pop("paths", None)
        try:
            import at_login
        finally:
            del sys.path[:2]
            sys.modules.pop("paths", None)
        self.addCleanup(sys.modules.pop, "at_login", None)
        self.at_login = at_login
        self.settings = folder / "shell.json"
        self.settings.write_text(json.dumps({"config": {"session": {"users_autostart": False}}}))
        self.mark = folder / "services-told"

    def login(self, environment, told=None):
        names = ["place_launchers_once", "hand_login_to_wallet", "start_xsettings", "set_up_steam_buttons",
                 "start_listed_programs", "offer_new_theme_imports", "wait_for_x11_primary",
                 "start_icon_cache_keeper", "start_wine_entries_keeper", "start_steam_unread", "start_wine_menu", "say"]
        patchers = [unittest.mock.patch(f"at_login.{name}") for name in names]
        patchers.append(unittest.mock.patch("at_login.tell_services", side_effect=told))
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        with unittest.mock.patch.object(sys, "argv", ["at_login.py", str(self.settings)]), \
                unittest.mock.patch.dict(os.environ, environment, clear=False):
            if "DESKTOP_NESTED" not in environment:
                os.environ.pop("DESKTOP_NESTED", None)
            self.at_login.main()

    def test_the_shell_is_let_start_after_services_are_told(self):
        seen = []
        self.login({"DESKTOP_SESSION_PID": "4242"}, told=lambda *_: seen.append(self.mark.exists()))
        self.assertEqual(seen, [False])
        self.assertEqual(self.mark.read_text(), "4242")

    def test_a_nested_desktop_lets_the_shell_start_too(self):
        self.login({"DESKTOP_SESSION_PID": "4242", "DESKTOP_NESTED": "1"})
        self.assertEqual(self.mark.read_text(), "4242")


def every_test(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from every_test(entry)
        else:
            yield entry


def run_part(part, parts):
    """Every parts-th test in the loader's order, so the parts together are the whole file."""
    tests = list(every_test(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])))
    result = unittest.TextTestRunner().run(unittest.TestSuite(tests[part - 1::parts]))
    print(f"[session-config] part={part}/{parts} ran={result.testsRun} of={len(tests)}", file=sys.stderr)
    sys.exit(not result.wasSuccessful())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--part"]:
        run_part(*map(int, sys.argv[2:]))
    unittest.main()
