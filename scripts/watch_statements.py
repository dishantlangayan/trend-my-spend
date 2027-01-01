#!/usr/bin/env python3
"""Watch the statements folder and start the analysis workflow in SAM Desktop when new statements are dropped.

    python3 scripts/watch_statements.py check      # show what is waiting and whether SAM answers; sends nothing
    python3 scripts/watch_statements.py            # watch in this terminal until Ctrl+C
    python3 scripts/watch_statements.py install    # macOS: watch in the background, now and after every login
    python3 scripts/watch_statements.py uninstall  # macOS: stop and remove the background watcher

A file is new when its content hash is not in the database, so files dropped while the watcher or SAM was off are found
later. The event is an empty JSON object: the workflow finds the files itself, loads every new one and reports on their
latest month. Needs only the Python standard library. The log holds counts, never file names.
"""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import sam_events

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOPIC = "tms/statements/dropped/v1"
LABEL = "com.trendmyspend.watcher"
PLIST = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % LABEL)

POLL_SECONDS = 5
SETTLE_SECONDS = 15        # the folder must be unchanged this long, so a copy can finish and a batch makes one event
UNREACHABLE_SECONDS = 30   # wait before trying again when SAM does not answer
NO_RUN_SECONDS = 180       # an accepted event that led to no run is sent again after this
MAX_EVENTS = 3             # for the same set of files
BUSY_MINUTES = 15          # a run that has not built its report after this long is taken as dead


def log(text):
    print("%s %s" % (dt.datetime.now().isoformat(sep=" ", timespec="seconds"), text), flush=True)


def statements_dir(project):
    """Same rule as trendmyspend.config.statements_dir, which cannot be imported without the SAM SDK."""
    folder = "statements"
    path = os.path.join(project, "config", "settings.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            folder = json.load(f).get("statements_dir", folder)
    return os.path.join(project, os.path.expanduser(folder))


def list_files(folder):
    """{path: (size, mtime)} of the files the workflow's scan would look at."""
    if not os.path.isdir(folder):
        raise FileNotFoundError("the statements folder does not exist")
    found = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if name.startswith(".") or not name.lower().endswith((".pdf", ".csv")):
                continue
            path = os.path.join(dirpath, name)
            try:
                st = os.stat(path)
            except FileNotFoundError:  # moved or deleted since the folder was listed
                continue
            found[path] = (st.st_size, st.st_mtime_ns)
    return found


def read_database(project):
    """(hashes a run has already dealt with, whether a run is in progress). Read-only."""
    path = Path(project, "data", "trendmyspend.sqlite")
    if not path.exists():
        return set(), False
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        handled, last = set(), None
        # Any recorded outcome counts, also a refusal or an error: sending the same file again would not change it.
        for table in tables & {"statements", "run_files"}:
            handled |= {r[0] for r in con.execute("SELECT sha256 FROM %s WHERE sha256 IS NOT NULL" % table)}
        if "runs" in tables:
            last = con.execute("SELECT started_at, report_month FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    finally:
        con.close()
    # A run is over when its monthly report is recorded, which is later than finished_at (that only closes the loading).
    busy = bool(last) and last[1] is None and dt.datetime.now() - dt.datetime.fromisoformat(last[0]) < dt.timedelta(minutes=BUSY_MINUTES)
    return handled, busy


class Watcher:
    def __init__(self, project, topic=TOPIC, publish=sam_events.publish, clock=time.monotonic, log=log):
        self.project, self.topic, self.publish, self.clock, self.log = project, topic, publish, clock, log
        self.seen, self.changed_at = None, 0
        self.hashes = {}
        self.waiting, self.events, self.next_try = frozenset(), 0, 0
        self.last_problem = None

    def new_files(self, files, handled):
        """Hashes of the files no run has dealt with. An empty file is still arriving."""
        self.hashes = {key: sha for key, sha in self.hashes.items() if files.get(key[0]) == key[1]}
        for path, stamp in files.items():
            if stamp[0] and (path, stamp) not in self.hashes:
                with open(path, "rb") as f:
                    self.hashes[path, stamp] = hashlib.sha256(f.read()).hexdigest()
        return frozenset(self.hashes.values()) - handled

    def tick(self):
        """One look at the folder. Sends at most one event."""
        try:
            self._tick()
        except (OSError, ValueError, sqlite3.Error) as e:
            self.problem("could not check the folder (%s); trying again" % type(e).__name__)

    def problem(self, text):
        """Log a problem once, not on every look."""
        if text != self.last_problem:
            self.log(text)
        self.last_problem = text

    def _tick(self):
        now = self.clock()
        files = list_files(statements_dir(self.project))
        if files != self.seen:
            self.seen, self.changed_at = files, now
        if now - self.changed_at < SETTLE_SECONDS:
            return
        handled, busy = read_database(self.project)
        waiting = self.new_files(files, handled)
        if waiting != self.waiting:
            self.waiting, self.events, self.next_try = waiting, 0, 0
        if not waiting:
            self.last_problem = None
            return
        if busy or now < self.next_try:
            return
        if self.events >= MAX_EVENTS:
            self.problem("%d new file(s) still not loaded after %d events; look at the workflow in SAM, then restart the watcher" % (len(waiting), MAX_EVENTS))
            return
        try:
            self.publish(self.topic, {})
        except sam_events.BrokerError as e:
            self.next_try = now + UNREACHABLE_SECONDS
            self.problem("%d new file(s) waiting: %s. Is SAM Desktop running? Trying again" % (len(waiting), e))
            return
        self.events += 1
        self.next_try = now + NO_RUN_SECONDS
        self.last_problem = None
        self.log("%d new file(s): sent event %d of at most %d" % (len(waiting), self.events, MAX_EVENTS))


def watch(project, topic):
    os.makedirs(os.path.join(project, "data"), exist_ok=True)
    with open(os.path.join(project, "data", "watcher.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("another watcher is already running for this project")
            return 1
        log("watching for new statements")
        watcher = Watcher(project, topic)
        try:
            while True:
                watcher.tick()
                time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            return 0


def check(project):
    try:
        files = list_files(statements_dir(project))
    except FileNotFoundError as e:
        print("%s: %s" % (e, statements_dir(project)))
        return 1
    handled, busy = read_database(project)
    print("statement files: %d, new: %d" % (len(files), len(Watcher(project).new_files(files, handled))))
    print("a run is in progress: %s" % ("yes" if busy else "no"))
    try:
        sam_events.check()
    except sam_events.BrokerError as e:
        print("SAM Desktop: %s" % e)
        return 1
    print("SAM Desktop: its broker answers")
    return 0


def launchctl(*args):
    return subprocess.run(("launchctl",) + args, capture_output=True, text=True)


def uninstall():
    launchctl("bootout", "gui/%d/%s" % (os.getuid(), LABEL))
    if os.path.exists(PLIST):
        os.remove(PLIST)


def install(project, topic):
    uninstall()
    log_path = os.path.join(project, "data", "watcher.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "wb") as f:
        plistlib.dump({
            "Label": LABEL,
            "ProgramArguments": [sys.executable, os.path.abspath(__file__), "run", "--project", project, "--topic", topic],
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "ProcessType": "Background",
            "StandardOutPath": log_path, "StandardErrorPath": log_path}, f)
    for _ in range(10):  # launchd may still be stopping the previous watcher
        res = launchctl("bootstrap", "gui/%d" % os.getuid(), PLIST)
        if res.returncode == 0:
            print("The watcher is running and will start at every login. Log: %s" % log_path)
            return 0
        time.sleep(1)
    os.remove(PLIST)
    print("launchd did not start the watcher: %s" % res.stderr.strip(), file=sys.stderr)
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", default="run", choices=("run", "check", "install", "uninstall"))
    ap.add_argument("--project", default=ROOT, help="folder holding config/, data/ and statements/ (default: this repository)")
    ap.add_argument("--topic", default=TOPIC, help="event topic, for testing against another entrypoint")
    args = ap.parse_args()
    project = os.path.abspath(os.path.expanduser(args.project))
    if not os.path.isdir(project):
        ap.error("no such folder: %s" % project)
    if args.action in ("install", "uninstall") and sys.platform != "darwin":
        ap.error("%s works on macOS only" % args.action)
    if args.action == "check":
        return check(project)
    if args.action == "install":
        return install(project, args.topic)
    if args.action == "uninstall":
        uninstall()
        print("The background watcher is removed.")
        return 0
    return watch(project, args.topic)


if __name__ == "__main__":
    sys.exit(main())
