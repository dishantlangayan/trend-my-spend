"""Tests the browser app on invented data: figures, changes and undo, the server's access rules, file drop and chat with a
stand-in for SAM. Standard library only; the browser-side figures are tested when Node is installed. From the repository root:

    python3 sam/tests/test_app.py
"""
import datetime as dt
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "app"))
import chat
import core
import data
import server
from core import categorize, config, db, manage

TODAY = dt.date(2027, 1, 2)
failures = 0


def ok(cond, msg):
    global failures
    print(("PASS " if cond else "FAIL ") + msg)
    failures += not cond


def raises(fn, kind=ValueError):
    try:
        fn()
    except kind:
        return True
    return False


# ---- a project with invented data: two accounts, November 2025 to December 2026, the card's last statement ends December 12
P = tempfile.mkdtemp(prefix="tms_app_")
config.write_defaults(P)
con = db.connect(config.db_path(P))
CARD, BANK = "td_visa_0001", "demo_chequing_0002"
con.executemany("INSERT INTO accounts(id, kind) VALUES (?,?)", [(CARD, "credit_card"), (BANK, "chequing")])


def add(account, day, merchant, dollars, kind="purchase", category=None, last4=None):
    sid = con.execute("SELECT id FROM statements WHERE account_id=? AND ? BETWEEN period_start AND period_end", (account, day)).fetchone()[0]
    seq = con.execute("SELECT COUNT(*) FROM transactions WHERE statement_id=?", (sid,)).fetchone()[0]
    return con.execute("INSERT INTO transactions(statement_id, account_id, seq, txn_date, description_raw, merchant_norm, amount_cents, txn_type, category, category_source, card_last4)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?,?)", (sid, account, seq, day, merchant, merchant, round(dollars * 100), kind, category, "rule" if category else None, last4)).lastrowid


months = ["2025-11", "2025-12"] + ["2026-%02d" % m for m in range(1, 13)]
for m in months:
    first, last = (d.isoformat() for d in db._month_bounds(m))
    for account in (CARD, BANK):
        end = "2026-12-12" if (m, account) == ("2026-12", CARD) else last
        con.execute("INSERT INTO statements(account_id, source, format, filename, sha256, period_start, period_end, cover_start, row_count, ingested_at) VALUES (?,?,?,?,?,?,?,?,0,'')",
                    (account, "pdf", "x", m + account, m + account, first, end, first))
    add(BANK, m + "-01", "HEARTH MORTGAGE", 2000, "loan_payment", "Mortgage & Loans")
    add(CARD, m + "-05", "MAPLE BASKET", 100, last4="1111")
    if m != "2026-12":
        add(CARD, m + "-20", "MAPLE BASKET", 60, last4="2222")
add(CARD, "2026-12-06", "LUMEN STUDIO", 48, last4="1111")
con.commit()


def rows(merchant):
    return [tuple(r) for r in con.execute("SELECT category, category_source, beneficiary FROM transactions WHERE merchant_norm=? ORDER BY id", (merchant,))]


# ---- changes and undo
before = rows("MAPLE BASKET")
done = manage.set_merchants(con, P, ["MAPLE BASKET"], "Groceries")
ok(set(rows("MAPLE BASKET")) == {("Groceries", "memory", "household")}, "a merchant's category reaches all its purchases")
manage.undo(con, P, done["undo"])
ok(rows("MAPLE BASKET") == before and not con.execute("SELECT 1 FROM merchant_map").fetchone(), "undo removes the saved answer and clears the rows")
manage.set_merchants(con, P, ["MAPLE BASKET"], "Groceries")
done = manage.set_merchants(con, P, ["MAPLE BASKET"], "Other")
manage.undo(con, P, done["undo"])
ok(set(rows("MAPLE BASKET")) == {("Groceries", "memory", "household")}, "undo goes back to the earlier answer")
ok(raises(lambda: manage.set_merchants(con, P, ["MAPLE BASKET"], "Income")) and raises(lambda: manage.set_merchants(con, P, ["NOBODY"], "Other")), "an unknown merchant or a category that is not spending is refused")

done = manage.set_unsorted_once(con, P, "LUMEN STUDIO", "Travel")
categorize.apply(con, P)
ok(rows("LUMEN STUDIO") == [("Travel", "manual", "personal")] and not con.execute("SELECT 1 FROM merchant_map WHERE merchant_norm='LUMEN STUDIO'").fetchone(), "sorting without remembering saves no merchant and is not overwritten")
manage.undo(con, P, done["undo"])
ok(rows("LUMEN STUDIO") == [(None, None, "personal")], "and can be undone")
one = con.execute("SELECT id FROM transactions WHERE merchant_norm='MAPLE BASKET' ORDER BY id LIMIT 1").fetchone()[0]
manage.set_transactions(con, P, [one], "Other")
ok(rows("MAPLE BASKET")[0][:2] == ("Other", "manual") and rows("MAPLE BASKET")[1][0] == "Groceries", "one purchase can differ from its merchant")
manage.set_transactions(con, P, [one], "")
ok(rows("MAPLE BASKET")[0] == ("Groceries", "memory", "household"), "and follow the merchant again")
loan = con.execute("SELECT id FROM transactions WHERE txn_type='loan_payment' LIMIT 1").fetchone()[0]
ok(raises(lambda: manage.set_transactions(con, P, [loan], "Other")), "a loan payment cannot be sorted by hand")

manage.forget_merchants(con, P, ["MAPLE BASKET"])
n = len(categorize.load_rules(P))
manage.add_contains_rule(con, P, "maple b", "Shopping (General)")
rules = categorize.load_rules(P)
ok(len(rules) == n + 1 and rules[0]["match"] == "MAPLE B" and rows("MAPLE BASKET")[0][:2] == ("Shopping (General)", "rule"), "a new rule goes first and applies at once")
manage.add_contains_rule(con, P, "a+b (c)", "Other")
ok(re.search(categorize.load_rules(P)[0]["match"], "X A+B (C)"), "the text of a rule is taken literally")
manage.change_rule(con, P, "up", 1, "MAPLE B")
ok(categorize.load_rules(P)[0]["match"] == "MAPLE B", "a rule moves up")
done = manage.change_rule(con, P, "remove", 0, "MAPLE B")
ok(rows("MAPLE BASKET")[0][0] is None, "removing a rule takes its category away")
manage.undo(con, P, done["undo"])
ok(categorize.load_rules(P)[0]["match"] == "MAPLE B" and rows("MAPLE BASKET")[0][0] == "Shopping (General)", "undo puts the rule back in its place")
ok(raises(lambda: manage.change_rule(con, P, "remove", 3, "MAPLE B")), "a rule list that changed meanwhile is not touched")

manage.rename_merchants(P, ["MAPLE BASKET"], "Maple & Co")
manage.rename_merchants(P, ["MAPLE BASKET"], "Maple")
ok([r["n"] for r in data.state(P, TODAY)["rows"] if r["m"] == "MAPLE BASKET"][0] == "Maple" and sum(b["match"] == "^MAPLE\\ BASKET$" for b in config.load(P, "brands")["brands"]) == 1, "a merchant is shown under its new name, saved once")
manage.rename_merchants(P, ["MAPLE BASKET"], "")
ok([r["n"] for r in data.state(P, TODAY)["rows"] if r["m"] == "MAPLE BASKET"][0] == "Maple Basket", "an empty name goes back to the usual one")

manage.set_owner(con, P, CARD, "2222", "partner")
who = lambda last4: {r[0] for r in con.execute("SELECT paid_by FROM transactions WHERE card_last4=?", (last4,))}
ok(who("2222") == {"partner"} and who("1111") == {"me"} and config.load(P, "owners")["card_last4"] == {"2222": "partner"}, "one card of a shared account changes hands")
manage.set_bill(P, "Groceries", True)
ok(config.is_bill(categorize.categories(P)["Groceries"]), "a category becomes a fixed bill")
manage.set_bill(P, "Groceries", False)
ok(config.is_bill({"name": "Utilities"}) and not config.is_bill({"name": "Groceries"}), "a config file from before fixed bills uses the defaults")
ok(not [f for f in os.listdir(os.path.join(P, "config")) if f.startswith(".")], "saving settings leaves no temporary file")
manage.set_merchants(con, P, ["MAPLE BASKET"], "Groceries")

# ---- what the page receives
s = data.state(P, TODAY)
ok(s["months"]["2026-11"]["full"] and not s["months"]["2026-12"]["full"] and s["months"]["2026-12"]["accounts"][CARD] == [["2026-12-13", "2026-12-31"]], "a month with missing days is not full")
ok("description_raw" not in json.dumps(s) and {r["d"][:4] for r in s["rows"]} == {"2025", "2026"}, "every loaded year is there")

NODE = """
import { build, unsorted, filter, usd } from %s;
import fs from 'fs';
const s = JSON.parse(fs.readFileSync(0, 'utf8')), c = build(s), all = filter({ who: 'both', cost: 'all', business: false });
const everyday = (r) => all(r) && !c.isBill(r), p = c.pace('2026-12', everyday);
console.log(JSON.stringify({ years: c.years, start: c.startYear, usual: c.usual('2026-11', everyday), capped: c.usual('2026-12', everyday), months: c.usualMonths('2026-12').months,
  around: c.usualMonths('2026-03').months, none: build({ ...s, rows: s.rows.filter((r) => r.d > '2026-12') }).usual('2026-12', all), note25: c.yearNote('2025'), note26: c.yearNote('2026'),
  title: c.yearTitle('2026'), through: p.through, last: p.usual.length, waiting: unsorted(s).map((w) => w.merchant), gap: c.gaps('2026-12').map((g) => g.text), empty: build({ ...s, rows: [], months: {} }).startYear, neg: usd(-20) }));
""" % json.dumps("file://" + os.path.join(ROOT, "app", "static", "calc.js"))
if shutil.which("node"):
    run = subprocess.run(["node", "--input-type=module", "-e", NODE], input=json.dumps(s), capture_output=True, text=True)
    r = json.loads(run.stdout) if run.returncode == 0 else {}
    ok(run.returncode == 0, "the page's figures run in Node %s" % run.stderr[-300:])
    ok(r.get("years") == ["2027", "2026", "2025"] and r["start"] == "2026", "the year list has the current year and every loaded one, and starts on the latest with data")
    ok(r.get("usual") == 16000 and r["capped"] == 10000, "usual counts only the days loaded: 160 for a full month, 100 when the card ends on the 12th")
    ok(r.get("months") == ["2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06"] and r["around"] == ["2026-02", "2026-04", "2026-01", "2026-05", "2025-12", "2026-06"], "usual uses the six nearest full months, across years")
    ok(r.get("none") is None, "with no other month there is no usual")
    ok(r.get("note25") == "Starts in November" and r["note26"] == "Statements missing in Dec" and r["title"] == "2026", "an incomplete year says so")
    ok(r.get("waiting") == ["LUMEN STUDIO"] and r["gap"] == ["TD Aeroplan Visa is missing Dec 13 to 31"] and r["empty"] == "2027" and r["neg"] == "$0", "waiting merchants, gaps, an empty project and rounding")
else:
    print("SKIP the page's figures (Node is not installed)")
con.close()


# ---- a stand-in for SAM's local address
class Sam(BaseHTTPRequestHandler):
    sent, mode, cancelled, tools = [], "normal", [], []

    def log_message(self, *a):
        pass

    def reply(self, value, status=200):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/v1/agentCards":
            return self.reply([{"name": "id-other", "capabilities": {}}, {"name": "id-analyst", "capabilities": {"extensions": [{"params": {"display_name": "tms-analyst"}}, {"params": {"tools": Sam.tools}}]}}])
        self.send_response(200)
        self.end_headers()
        def event(state, *parts):
            self.wfile.write(b"event: x\r\ndata: %s\r\n\r\n" % json.dumps({"result": {"status": {"state": state, "message": {"parts": list(parts)}}}}).encode())
            self.wfile.flush()
        event("working", {"kind": "data", "data": "SECRET INSTRUCTIONS"})
        event("working", {"kind": "text", "text": "Groceries "})
        if Sam.mode == "hang":
            Sam.hold.wait(10)
            event("working", {"kind": "text", "text": "more"})
            return
        if Sam.mode == "drop":
            return
        event("working", {"kind": "text", "text": "were $160."})
        event("completed", {"kind": "text", "text": "Groceries were $160."})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith(":cancel"):
            Sam.cancelled.append(self.path)
            Sam.hold.set()
            return self.reply({})
        if Sam.mode == "changed":
            return self.reply({"error": "gone"}, 404)
        Sam.sent.append(body["params"]["message"])
        self.reply({"result": {"id": "task-1", "contextId": "session-1", "kind": "task"}})


Sam.hold = threading.Event()
sam = ThreadingHTTPServer(("127.0.0.1", 0), Sam)
sam.daemon_threads = True
threading.Thread(target=sam.serve_forever, daemon=True).start()
os.environ["TMS_SAM_URL"] = "http://127.0.0.1:%d" % sam.server_address[1]
chat.DESKTOP_CLI = "/nonexistent"
real_which, chat.shutil.which = chat.shutil.which, lambda name: None

c = chat.Chat(P)
got = list(c.ask("How much on groceries?", "2026-11"))
ok([g.get("text") for g in got[:-1]] == ["", "Groceries ", "Groceries were $160.", "Groceries were $160."] and got[-1] == {"done": True}, "an answer arrives piece by piece")
ok("SECRET" not in json.dumps(got) and Sam.sent[0]["metadata"] == {"agent_name": "id-analyst"} and "2026-11" in Sam.sent[0]["parts"][0]["text"], "only the reply text comes through, and SAM gets the screen's filters")
list(c.ask("And dining?", ""))
ok("contextId" not in Sam.sent[0] and Sam.sent[1]["contextId"] == "session-1", "a follow-up stays in the same conversation")
ok([m["who"] for m in chat.Chat(P).messages()["messages"]] == ["you", "sam", "you", "sam"] and c.messages()["analyst"] == "ready", "the conversation is still there after a restart")
Sam.tools = ["trendmyspend__tag_reimbursable"]
ok(c.messages()["analyst"] == "can_write", "an analyst that can still change data is noticed")
Sam.mode = "drop"
got = list(c.ask("Lost?", ""))
ok("lost" in got[-1]["error"] and len(Sam.sent) == 3 and not c.busy, "a lost connection is reported and the question is not sent twice")
Sam.mode = "hang"
answers = c.ask("Stop me", "")
next(answers), next(answers)
ok("still answering" in next(c.ask("Second", ""))["error"], "one question at a time")
c.stop()
ok(list(answers)[-1] == {"error": "Stopped."} and Sam.cancelled == ["/api/v1/tasks/task-1:cancel"] and not c.busy, "an answer can be stopped")
Sam.mode = "changed"
ok("does not answer" in list(c.ask("Anyone?", ""))[-1]["error"], "without SAM's address or command the page says to open SAM")
fake = os.path.join(P, "fake-sam")
with open(fake, "w") as f:
    # like the real one: saves the reply in the -o folder, and prints nothing when told to be quiet
    f.write("#!/bin/sh\nfor a; do [ \"$before\" = -o ] && out=$a; [ \"$a\" = --quiet ] && quiet=1; before=$a; done\n"
            "echo \"$a\" > \"$out/response.txt\"; echo \"$out\" > \"$0.out\"\n[ -n \"$quiet\" ] || echo \"heard: $a\"\n")
os.chmod(fake, 0o755)
chat.shutil.which = lambda name: fake
ok(list(c.ask("--help me", ""))[-2]["text"] == "heard: --help me", "the documented command takes over when the address changed")
with open(fake + ".out") as f:
    ok(not os.path.exists(f.read().strip()), "the copy of the reply that the command saves is removed")
chat.shutil.which = real_which
os.environ["TMS_SAM_URL"] = "http://example.com"
ok(raises(chat.base_url, chat.ChatError), "an address on another computer is refused")
os.environ["TMS_SAM_URL"] = "http://127.0.0.1:%d" % sam.server_address[1]
c.clear()
ok(chat.Chat(P).messages()["messages"] == [], "start over forgets the conversation")

# ---- the server
web = server.Server(server.App(P, TODAY), 0)
threading.Thread(target=web.serve_forever, daemon=True).start()
PORT = web.server_address[1]
OWN = {"X-TrendMySpend": "1"}


def call(method, path, body=None, headers=None, host=None):
    h = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    h.putrequest(method, path, skip_host=True)
    h.putheader("Host", host or "127.0.0.1:%d" % PORT)
    raw = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b""
    for k, v in (headers or {}).items():
        h.putheader(k, v)
    if method == "POST":
        h.putheader("Content-Length", str(len(raw)))
    h.endheaders()
    h.send(raw)
    r = h.getresponse()
    out = r.read()
    h.close()
    return r.status, out, r.headers


ok(web.server_address[0] == "127.0.0.1" and call("GET", "/")[0] == 200 and call("GET", "/api/state")[0] == 200, "the page and its data are served on this computer only")
ok("script-src 'self'" in call("GET", "/")[2]["Content-Security-Policy"] and "Access-Control-Allow-Origin" not in call("GET", "/api/state", headers={"Origin": "http://127.0.0.1:%d" % PORT})[2], "no outside scripts, and no permission for other sites")
ok(call("GET", "/api/state", host="evil.example:%d" % PORT)[0] == 403, "another host name is refused")
ok(call("GET", "/api/state", headers={"Origin": "https://evil.example"})[0] == 403 and call("GET", "/api/state", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403, "another website is refused")
change = {"category": "Travel", "merchants": ["LUMEN STUDIO"]}
ok(call("POST", "/api/change/merchant-category", change)[0] == 403 and call("POST", "/api/change/merchant-category", change, dict(OWN, Origin="null"))[0] == 403, "a change without the page's own header or from another origin is refused")
ok({call("GET", p)[0] for p in ("/../config/rules.json", "/..%2f..%2fREADME.md", "/vendor/../server.py", "/api/nothing")} == {404}, "only the page's own files are served")
v = json.loads(call("GET", "/api/version")[1])["version"]
status, out, _ = call("POST", "/api/change/merchant-category", change, OWN)
ok(status == 200 and v != json.loads(call("GET", "/api/version")[1])["version"], "a change is saved and the version moves")
ok(call("POST", "/api/change/undo", json.loads(out), OWN)[0] == 200 and not [1 for r in data.state(P, TODAY)["rows"] if r["m"] == "LUMEN STUDIO" and r["c"]], "undo works through the server")
ok([call("POST", "/api/change/" + a, b, OWN)[0] for a, b in (("merchant-category", {}), ("merchant-category", {"merchants": ["X"], "category": "Other"}), ("nothing", {}), ("undo", [1]))] == [400, 400, 404, 400], "bad requests get an error, not a crash")

folder = os.path.join(P, "statements")
pdf = b"%PDF-1.4 invented"
drop = lambda name, body: call("POST", "/api/statements?name=" + name, body, OWN)
ok(json.loads(drop("..%2F..%2Fjan.pdf", pdf)[1]) == {"outcome": "saved", "name": "jan.pdf"} and os.listdir(folder) == ["jan.pdf"], "a dropped file lands in the statements folder, whatever its name says")
ok(json.loads(drop("jan.pdf", pdf)[1])["outcome"] == "already_there" and json.loads(drop("jan.pdf", pdf + b"2")[1])["name"] == "jan (2).pdf", "the same file is not added twice and another one never replaces it")
ok([drop(n, b)[0] for n, b in (("x.exe", b"a"), ("x.pdf", b"not a pdf"), ("", pdf), ("empty.csv", b""))] == [400] * 4 and len(os.listdir(folder)) == 2, "other files are refused")
Sam.mode = "normal"
status, out, _ = call("POST", "/api/chat/ask", {"question": "Groceries?"}, OWN)
ok(status == 200 and json.loads(out.splitlines()[-1]) == {"done": True}, "chat works through the server")
empty = tempfile.mkdtemp(prefix="tms_empty_")
ok(data.state(empty, TODAY)["rows"] == [] and data.state(empty, TODAY)["last_run"] is None, "a new project has an empty page, not an error")
web.shutdown()

# ---- the analyst keeps no tool that writes
with open(os.path.join(ROOT, "sam", "agents", "tms-analyst.yaml.tmpl"), encoding="utf-8") as f:
    block = f.read().split("toolsetExcludedTools:")[1].split("inputModes:")[0]
with open(os.path.join(ROOT, "sam", "toolsets", "trendmyspend", "src", "src", "trendmyspend", "__main__.py"), encoding="utf-8") as f:
    tools = set(re.findall(r"register_tool\nasync def (\w+)", f.read()))
excluded = set(re.findall(r"- (\w+)", block))
READS = {"check_environment", "coverage_report", "list_unclassified_merchants", "category_summary", "find_reimbursable_candidates", "list_deposits", "reimbursement_report",
         "generate_monthly_report", "generate_yearly_report", "spend_query", "find_transactions"}
ok(excluded == tools - READS and excluded == set(chat.WRITE_TOOLS), "every tool is either a reading one or taken away from tms-analyst")

for folder in (P, empty):
    shutil.rmtree(folder)
print("\n%s" % ("ALL PASSED" if not failures else "%d FAILED" % failures))
sys.exit(1 if failures else 0)
