"""Runs the Steam helper against a stand-in for Steam and its client library.

    python test_steam_unread.py HELPER FAKE_CLIENT_LIBRARY PART PARTS

The cases mostly wait, so they are shared out over PARTS runs side by side. Needs a private session bus (meson runs it under dbus-run-session).
"""

import contextlib
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from gi.repository import Gio, GLib

HELPER, FAKE_CLIENT = sys.argv[1:3]
ENTRY_INTERFACE = "com.canonical.Unity.LauncherEntry"
DOCK_NAME = "com.canonical.Unity"
STAND_IN = """import ctypes, sys, time
ctypes.CDLL(None).prctl(15, sys.argv[1].encode())
print("ready", flush=True)
time.sleep(120)"""


class SteamUnread(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        self.fake = self.home / "fake"
        self.fake.mkdir()
        (self.home / ".steam" / "sdk64").mkdir(parents=True)
        self.library = self.home / ".steam" / "sdk64" / "steamclient.so"
        shutil.copy(FAKE_CLIENT, self.library)
        self.answer("ready", 2)
        self.log = []
        self.told = []
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        subscription = self.bus.signal_subscribe(None, ENTRY_INTERFACE, "Update", None, None,
                                                 Gio.DBusSignalFlags.NONE, self.hear)
        self.addCleanup(self.bus.signal_unsubscribe, subscription)
        self.session = self.stand_in("session")

    def hear(self, _bus, sender, _path, _interface, _signal, parameters):
        self.told.append((sender, *parameters.unpack()))

    def numbers(self):
        return [(properties["count"], properties["count-visible"]) for _, _, properties in self.told]

    def answer(self, name, value):
        # written whole, the library may read it at any moment
        fresh = self.fake / f"{name}.new"
        fresh.write_text(str(value))
        fresh.replace(self.fake / name)

    def calls(self, name):
        path = self.fake / "calls"
        return path.read_text().splitlines().count(name) if path.exists() else 0

    def end(self, process):
        if process.poll() is None:
            process.kill()
        process.wait(5)
        if process.stdout:
            process.stdout.close()

    def stand_in(self, name):
        process = subprocess.Popen([sys.executable, "-c", STAND_IN, name], stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end, process)
        self.assertEqual(process.stdout.readline(), "ready\n")
        return process

    def steam(self, name="steam"):
        process = self.stand_in(name)
        (self.home / ".steam" / "steam.pid").write_text(f"{process.pid}\n")
        return process

    def helper(self):
        environment = dict(os.environ, HOME=str(self.home), DESKTOP_SESSION_PID=str(self.session.pid))
        process = subprocess.Popen([HELPER], env=environment, stderr=subprocess.PIPE, text=True, start_new_session=True)
        reader = threading.Thread(target=lambda: self.log.extend(process.stderr), daemon=True)
        reader.start()

        def stop():
            # with the process that reads Steam, should it have been left behind
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait(5)
            reader.join(5)
            process.stderr.close()

        self.addCleanup(stop)
        return process

    def wait(self, test, what, seconds=8):
        end = time.monotonic() + seconds
        while not test():
            if time.monotonic() > end:
                self.fail(f"waited {seconds} s for {what}: told={self.told} log={self.log}")
            self.pump()

    def pump(self, seconds=0.02):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            while GLib.MainContext.default().iteration(False):
                pass
            time.sleep(0.005)

    def start_dock(self):
        owned = Gio.bus_own_name_on_connection(self.bus, DOCK_NAME, Gio.BusNameOwnerFlags.NONE, None, None)
        self.addCleanup(Gio.bus_unown_name, owned)
        self.wait(lambda: self.on_the_bus(DOCK_NAME), "the dock's name")

    def on_the_bus(self, name):
        return self.bus.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner",
                                  GLib.Variant("(s)", (name,)), None, 0, 1000).unpack()[0]

    def said(self, text):
        return sum(text in line for line in self.log)

    def test_the_dock_hears_the_number_and_each_change(self):
        self.answer("unread", 3)
        self.steam()
        self.helper()
        self.wait(lambda: self.told, "the first number")
        self.assertEqual(self.told[0][1:], ("application://steam.desktop", {"count": 3, "count-visible": True}))
        self.answer("unread", 12)
        self.wait(lambda: len(self.told) == 2, "the change")
        self.answer("unread", 0)
        self.wait(lambda: len(self.told) == 3, "the end of it")
        # a number that stays is not sent again
        self.pump(2.5)
        self.assertEqual(self.numbers(), [(3, True), (12, True), (0, False)])

    def test_a_dock_that_starts_later_is_told(self):
        self.answer("unread", 2)
        self.steam()
        self.helper()
        self.wait(lambda: self.told, "the first number")
        self.start_dock()
        self.wait(lambda: len(self.told) == 2, "the number for the new dock")
        self.assertEqual(self.numbers(), [(2, True), (2, True)])

    def test_what_steam_tells_every_program_is_taken(self):
        self.answer("messages", 5)
        self.steam()
        self.helper()
        self.wait(lambda: self.calls("took message") == 5, "all five messages")

    def test_a_steam_that_is_still_starting(self):
        self.start_dock()
        self.answer("ready", 0)
        self.answer("unread", 4)
        self.steam()
        self.helper()
        self.wait(lambda: self.calls("pipe") > 1, "a second try")
        self.answer("ready", 1)
        self.pump(2.5)
        opened = self.calls("pipe")
        # waiting for a login takes hours at times, on one pipe
        self.pump(1.5)
        self.assertEqual(self.calls("pipe"), opened)
        self.assertEqual(self.told, [])
        self.answer("ready", 2)
        self.wait(lambda: self.told, "the number")
        self.assertEqual(self.numbers(), [(4, True)])
        self.assertEqual(self.calls("loaded"), 1)

    def test_the_number_goes_with_steam_and_comes_with_the_next(self):
        self.answer("unread", 1)
        steam = self.steam()
        helper = self.helper()
        self.wait(lambda: self.told, "the first number")
        first = self.told[0][0]
        self.end(steam)
        self.wait(lambda: not self.on_the_bus(first), "the sender to leave the bus", 3)
        self.assertIsNone(helper.poll())
        self.answer("unread", 6)
        self.steam()
        self.wait(lambda: len(self.told) == 2, "the next Steam's number")
        self.assertEqual(self.numbers(), [(1, True), (6, True)])
        self.assertNotEqual(self.told[1][0], first)

    def test_an_old_pid_that_another_program_has_now(self):
        self.answer("unread", 2)
        self.steam("other")
        self.helper()
        self.pump(3)
        self.assertEqual(self.calls("loaded"), 0)
        self.steam()
        self.wait(lambda: self.told, "the real Steam's number")
        self.assertEqual(self.numbers(), [(2, True)])

    def test_a_library_that_crashes_is_left_alone_until_the_next_steam(self):
        self.answer("crash", 1)
        steam = self.steam()
        helper = self.helper()
        self.wait(lambda: self.calls("crash") == 3, "three tries", 12)
        self.pump(3)
        self.assertEqual(self.calls("crash"), 3)
        self.assertEqual(self.said("result=failed"), 3)
        self.assertIsNone(helper.poll())
        self.answer("crash", 0)
        self.answer("unread", 9)
        self.end(steam)
        self.steam()
        self.wait(lambda: self.told, "the next Steam's number")
        self.assertEqual(self.numbers(), [(9, True)])

    def test_no_library(self):
        self.library.unlink()
        self.steam()
        self.helper()
        self.wait(lambda: self.said("refused: no client library"), "the reason")
        self.assertEqual(self.told, [])

    def refuses(self, old, reason):
        self.answer("old", old)
        self.steam()
        self.helper()
        self.wait(lambda: self.said("result=failed"), "it to give up")
        # it says no and ends, a crash has another status
        self.assertEqual(self.said("status=0x100"), 1)
        self.assertEqual(self.said(reason), 1)
        self.assertEqual(self.told, [])

    def test_a_library_without_the_client_interface(self):
        self.refuses(1, "refused: no SteamClient020")

    def test_a_library_without_the_friends_interface(self):
        self.refuses(2, "refused: no SteamFriends017")

    def test_it_ends_with_the_session(self):
        for running in (True, False):
            with self.subTest(steam=running):
                self.told.clear()
                self.session = self.stand_in("session")
                helper = self.helper()
                if running:
                    self.steam()
                    self.wait(lambda: self.told, "the number")
                else:
                    (self.home / ".steam" / "steam.pid").unlink()
                self.end(self.session)
                self.assertEqual(helper.wait(5), 0)

    def test_nothing_stays_when_it_is_killed(self):
        self.steam()
        helper = self.helper()
        self.wait(lambda: self.told, "the number")
        helper.send_signal(signal.SIGKILL)
        self.wait(lambda: not self.on_the_bus(self.told[0][0]), "the sender to leave the bus", 3)


if __name__ == "__main__":
    if os.environ.get("DBUS_SESSION_BUS_ADDRESS", "") in ("", f"unix:path=/run/user/{os.getuid()}/bus"):
        sys.exit("refused: no private session bus, run under dbus-run-session")
    for needed in (HELPER, FAKE_CLIENT):
        if not os.path.isfile(needed):
            sys.exit(f"refused: {needed} is missing")
    # one case crashes the library on purpose
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    part, parts = map(int, sys.argv[3:])
    cases = unittest.defaultTestLoader.getTestCaseNames(SteamUnread)[part::parts]
    unittest.main(argv=sys.argv[:1] + [f"SteamUnread.{case}" for case in cases], verbosity=2)
