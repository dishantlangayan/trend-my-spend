"""Test of the folder watcher on invented data, with a stand-in for SAM's broker. Run from the repository root:

    PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_watcher.py

(needs `pip install pdfplumber sam-tool-sdk`, because it runs the real scan, load and report steps; the watcher itself needs neither.)
"""
import datetime as dt, json, os, shutil, socketserver, subprocess, sys, tempfile, threading
from trendmyspend import config, db, ops

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sam_events, watch_statements as ws

TODAY = dt.date(2026, 11, 7)
failures = 0
def ok(cond, msg):
    global failures
    print(("PASS " if cond else "FAIL ") + msg)
    failures += (not cond)

tmp = tempfile.mkdtemp(prefix="tms_watch_")
subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_demo_data.py"), os.path.join(tmp, "demo")], check=True, capture_output=True)
DEMO = os.path.join(tmp, "demo", os.listdir(os.path.join(tmp, "demo"))[0])

class Bench:
    """A project folder, a watcher on a clock the test moves, and the events it sent."""
    def __init__(self, mapped=True):
        self.dir = tempfile.mkdtemp(prefix="p_", dir=tmp)
        ops.init_project(self.dir)
        self.folder = os.path.join(self.dir, "statements")
        os.makedirs(self.folder, exist_ok=True)
        if mapped:
            with open(os.path.join(self.dir, "config", "accounts.json"), "w") as f:
                json.dump({"csv_sources": [{"filename_regex": "Demo Bank", "account": "demo_chequing_0001"}]}, f)
        self.now, self.sent, self.logged, self.down = 1000.0, [], [], False
        self.start()
    def start(self):
        self.w = ws.Watcher(self.dir, publish=self.publish, clock=lambda: self.now, log=self.logged.append)
    def publish(self, topic, payload):
        if self.down:
            raise sam_events.BrokerError("down")
        self.sent.append((topic, payload))
    def drop(self, name="Demo Bank Activity.csv", extra=""):
        with open(DEMO) as src, open(os.path.join(self.folder, name), "w") as dst:
            dst.write(src.read() + extra)
    def go(self, seconds):
        """Let time pass, looking at the folder every POLL_SECONDS. Returns how many events that sent."""
        before = len(self.sent)
        for _ in range(int(seconds / ws.POLL_SECONDS)):
            self.w.tick()
            self.now += ws.POLL_SECONDS
        return len(self.sent) - before
    def sql(self, text, *args):
        con = db.connect(config.db_path(self.dir))
        with con:
            con.execute(text, args)
        con.close()
    def workflow(self, report=True):
        """What the SAM workflow does, without the decision model."""
        for path in ops.scan(self.dir)["paths_to_ingest"]:
            try:
                ops.ingest_one(self.dir, path, today=TODAY)
            except ValueError:
                pass
        ops.finalize(self.dir, today=TODAY)
        if report:
            ops.generate_monthly_report(self.dir, today=TODAY)

# One drop, one event
b = Bench()
ok(ws.statements_dir(b.dir) == config.statements_dir(b.dir), "the watcher and the toolset look in the same folder")
ok(b.go(60) == 0, "an empty folder sends nothing")
b.drop()
ok(b.go(ws.SETTLE_SECONDS) == 0, "nothing is sent while the folder is settling")
ok(b.go(60) == 1 and b.sent == [("tms/statements/dropped/v1", {})], "then one event goes out, and it names nothing")
b.workflow()
ok(b.go(3600) == 0, "no more events once the workflow loaded the file")
b.start()
ok(b.go(3600) == 0, "nor after the watcher restarts")
shutil.copy(os.path.join(b.folder, "Demo Bank Activity.csv"), os.path.join(b.folder, "Copy of Demo Bank.csv"))
ok(b.go(3600) == 0, "a second copy of a loaded file sends nothing")
b.drop("notes.txt"); b.drop(".Demo Bank hidden.csv")
ok(b.go(3600) == 0, "files the scan ignores send nothing")

# Copies in progress and batches
b = Bench()
for i in range(10):
    b.drop("Demo Bank 1.csv", "x" * i)
    b.go(10)
ok(b.sent == [], "a file that keeps growing is left alone")
b.drop("Demo Bank 2.csv", "\n")
ok(b.go(60) == 1, "files dropped together make one event")
b = Bench()
open(os.path.join(b.folder, "Demo Bank.csv"), "w").close()
ok(b.go(600) == 0, "an empty file is still arriving")

# SAM is off, or takes the event and does nothing
b = Bench(); b.down = True; b.drop()
b.go(600)
ok(b.sent == [] and len(b.logged) == 1, "SAM being off is logged once")
b.down = False
ok(b.go(60) == 1, "and the event goes out when SAM is back")
ok(b.go(ws.NO_RUN_SECONDS - 60) == 0 and b.go(60) == 1, "an event that led to no run is sent again")
ok(b.go(7200) == ws.MAX_EVENTS - 2, "but only %d times in all" % ws.MAX_EVENTS)
b.drop("Demo Bank 2.csv", "\n")
ok(b.go(60) == 1, "a new drop starts over")
ok(not any("Demo" in line for line in b.logged), "the log names no files")

# One run at a time
b = Bench(); b.drop()
b.sql("INSERT INTO runs(started_at) VALUES (?)", dt.datetime.now().isoformat(timespec="seconds"))
ok(b.go(600) == 0, "nothing is sent while a run is loading files")
b.sql("UPDATE runs SET finished_at=started_at")
ok(b.go(600) == 0, "nor before that run has built its report")
b.sql("UPDATE runs SET report_month='2026-10'")
ok(b.go(60) == 1, "the event goes out when it is done")
b = Bench(); b.drop()
b.sql("INSERT INTO runs(started_at) VALUES ('2026-01-01T00:00:00')")
ok(b.go(60) == 1, "a run that died long ago does not block the watcher")

# Files the workflow could not load
b = Bench(mapped=False); b.drop()
with open(os.path.join(b.folder, "other.csv"), "w") as f:
    f.write("not,a,statement\n")
b.go(60); b.workflow(report=False)
ok(len(b.sent) == 1 and b.go(7200) == 0, "a file with no account mapped and one nobody recognizes are not sent again")
b = Bench(); b.drop()
with open(config.db_path(b.dir), "wb") as f:
    f.write(b"not a database" * 100)
b.go(600)
ok(b.sent == [] and len(b.logged) == 1, "an unreadable database is logged once and sends nothing")

# The publisher, against a stand-in broker
received, status = [], ["OK"]
class Broker(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            received.append(json.loads(line))
            self.wfile.write((json.dumps({"status": status[0]}) + "\n").encode())
server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Broker)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["TMS_SAM_LOG"] = os.path.join(tmp, "desktop.log")
def refused(fn, *args):
    try:
        fn(*args)
    except sam_events.BrokerError:
        return True
    return False
ok(refused(sam_events.check), "no SAM log is a BrokerError")
with open(os.environ["TMS_SAM_LOG"], "w") as f:
    f.write('level=INFO msg="dev broker server started" addr=127.0.0.1:1\nlevel=INFO msg=other addr=127.0.0.1:2\n'
            'level=INFO msg="dev broker server started" addr=127.0.0.1:%d\n' % server.server_address[1])
sam_events.publish("a/topic", {})
ok([r["cmd"] for r in received] == ["CONNECT", "PUBLISH"] and received[1] == {"cmd": "PUBLISH", "topic": "a/topic", "payload": {}}, "the publisher uses the newest port and sends one event")
received.clear(); sam_events.check()
ok([r["cmd"] for r in received] == ["CONNECT"], "check publishes nothing")
status[0] = "ERROR"
ok(refused(sam_events.publish, "a/topic", {}), "a refusal is a BrokerError")
server.shutdown(); server.server_close()
ok(refused(sam_events.publish, "a/topic", {}), "so is a closed port")

# The command line
b = Bench(); b.drop()
def cli(*args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "watch_statements.py"), *args, "--project", b.dir], capture_output=True, text=True, timeout=30)
ok("statement files: 1, new: 1" in cli("check").stdout, "check counts the new files")
ok(cli("--hepl").returncode == 2, "an unknown option is refused")
first = subprocess.Popen([sys.executable, os.path.join(ROOT, "scripts", "watch_statements.py"), "--project", b.dir], stdout=subprocess.PIPE, text=True)
first.stdout.readline()
ok(cli("run").returncode == 1, "a second watcher on the same project refuses to start")
first.terminate(); first.wait()

shutil.rmtree(tmp)
print("FAILURES: %d" % failures)
sys.exit(1 if failures else 0)
