"""Shared pieces of the steam drops tests: processes with logs, and checks that print one line each."""

import hashlib
import os
import re
import signal
import subprocess
import time
from pathlib import Path


class Run:
    def __init__(self, folder, env):
        self.folder, self.env = Path(folder), env
        self.procs, self.results = {}, []

    def start(self, name, argv, **extra):
        log = (self.folder / f"{name}.log").open("w")
        env = dict(self.env, **extra)
        self.procs[name] = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        return self.procs[name]

    def text(self, name):
        path = self.folder / f"{name}.log"
        return path.read_text(errors="replace") if path.exists() else ""

    def count(self, name, pattern):
        return len(re.findall(pattern, self.text(name)))

    def wait_count(self, name, pattern, n, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.count(name, pattern) >= n:
                return True
            self.alive_or_fail(name)
            time.sleep(.05)
        return False

    def alive_or_fail(self, name):
        p = self.procs.get(name)
        if p and p.poll() is not None and p.returncode not in (0, -9, -15):
            raise AssertionError(f"[steam-drops-test] {name} exited {p.returncode}\n{self.text(name)[-2000:]}")

    def settle(self, seconds=6):
        """Waits until every log has stopped growing, so a late line is not counted against the next step."""
        end, last, quiet = time.monotonic() + seconds, None, 0
        while time.monotonic() < end:
            now = tuple((self.folder / f"{n}.log").stat().st_size for n in self.procs)
            quiet = quiet + 1 if now == last else 0
            if quiet >= 8:
                return
            last = now
            time.sleep(.1)

    def kill(self, name):
        p = self.procs[name]
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait(5)

    def stop_all(self):
        for name, p in reversed(list(self.procs.items())):
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        for p in self.procs.values():
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait(5)

    def check(self, case, ok, detail=""):
        self.results.append((case, bool(ok)))
        print(f"[steam-drops-test] case={case} result={'PASS' if ok else 'FAIL'} {detail}", flush=True)

    def finish(self):
        failed = [case for case, ok in self.results if not ok]
        print(f"[steam-drops-test] summary passed={len(self.results) - len(failed)} failed={len(failed)}", flush=True)
        return 1 if failed or not self.results else 0


def fingerprint(path):
    data = Path(path).read_bytes()
    stat = os.stat(path)
    return hashlib.sha256(data).hexdigest(), stat.st_mtime_ns, stat.st_size


def view_drops(run, name):
    # the page ends its lines with a section sign, as chrome puts its source after them
    return re.findall(r"\[view\] drop files=(\d+) names=([^\n§]*)", run.text(name))
