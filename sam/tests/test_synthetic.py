"""End-to-end test on invented data. No real statements needed. Run from the repository root:

    PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_synthetic.py

(needs `pip install pdfplumber sam-tool-sdk`; the SDK is only imported by the tool entry point, not by this test.)
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile
from trendmyspend import ops, db, config, report

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODAY = dt.date(2026, 11, 7)
failures = 0
def ok(cond, msg):
    global failures
    print(("PASS " if cond else "FAIL ") + msg)
    failures += (not cond)

d = tempfile.mkdtemp(prefix="tms_syn_")
ops.init_project(d)
subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_demo_data.py"), os.path.join(d, "statements", "Demo Bank")], check=True, capture_output=True)
with open(os.path.join(d, "config", "accounts.json"), "w") as f:
    json.dump({"csv_sources": [{"filename_regex": "Demo Bank Activity", "account": "demo_chequing_0001"}]}, f)
with open(os.path.join(d, "config", "settings.json"), "w") as f:
    json.dump({"statements_dir": "statements", "payroll_regex": "ACME CORP"}, f)

sc = ops.scan(d)
ok(len(sc["files"]) == 1 and sc["files"][0]["format"] == "td_bank_csv" and len(sc["paths_to_ingest"]) == 1, "scan finds the demo CSV inside a sub-folder")
ok(len(ops.scan(d, match="demo bank")["files"]) == 1 and len(ops.scan(d, match="visa")["files"]) == 0 and len(ops.scan(d, month="2026-03", match="td_bank")["files"]) == 1, "scan can narrow by text and by month")
res = ops.ingest_one(d, sc["paths_to_ingest"][0], today=TODAY)
ok(res["outcome"] == "ingested" and res["rows_inserted"] == 163, "ingest loads 163 rows and its balance chain reconciles")
ok(ops.ingest_one(d, sc["paths_to_ingest"][0], today=TODAY)["outcome"] == "skipped", "loading the same file again is skipped")
ops.finalize(d, "2026-10", today=TODAY)
cat = ops.categorize_all(d)
left = sorted(ops.list_unclassified(d, 50)["merchant_names"])
ok(left == ["GOLDEN DRAGON", "THE LOCAL PUB"], "the starter rules leave exactly the two unknown restaurants for review: %s" % left)
dec = [{"answers": {"category": {"choice": "Dining & Takeout", "confidence": 0.5}}} for _ in left]
con = db.connect(config.db_path(d))
from trendmyspend import categorize
res = categorize.apply_decisions(con, d, left, dec)
con.close()
ok(res["saved"] == 0 and len(res["needs_review"]) == 2, "low-confidence model answers are not saved, they come back for review")
page = ops.list_unclassified(d, limit=1, offset=0)
ok(page["shown"] == 1 and page["remaining_after_this_batch"] == 1 and page["markdown_table"].count("\n") == 2 and "Dining & Takeout (0.50)" in page["markdown_table"], "the review table is ready-made, paged, and shows the model's suggestion")
ok(ops.list_unclassified(d, limit=5, offset=1)["shown"] == 1, "offset pages through the list")
for name in left:
    ops.set_merchant_category(d, name, "Dining & Takeout")
ok(ops.categorize_all(d)["coverage"]["rows_pct"] == 100.0, "after the user answers, every spend row is categorized")

con = db.connect(config.db_path(d))
inc = con.execute("SELECT COUNT(*), COALESCE(SUM(amount_cents),0) FROM transactions WHERE txn_type='income'").fetchone()
ok(inc[0] == 20 and inc[1] == -4200000, "payroll_regex types the 20 pay deposits as income (%s, %s)" % (inc[0], inc[1]))
ok(con.execute("SELECT category FROM transactions WHERE merchant_norm LIKE 'CANADA LIFE%'").fetchone()[0] == "Health & Personal Care", "insurance payouts offset health spend")
con.close()

q = ops.spend_query(d, group_by="none", start="2026-10", end="2026-10", today=TODAY)
cats = ops.spend_query(d, group_by="category", start="2026-10", end="2026-10", today=TODAY)
ok(abs(sum(g["net_dollars"] for g in cats["groups"]) - q["total_net_dollars"]) < 0.02, "category totals add up to the month total (%.2f)" % q["total_net_dollars"])
z = ops.spend_query(d, group_by="brand", merchant_contains="zara", today=TODAY)["groups"]
ok(len(z) == 1 and z[0]["key"] == "Zara" and z[0]["purchases_dollars"] == 120.0 and z[0]["refunds_dollars"] == 80.0 and z[0]["net_dollars"] == 40.0,
   "a refund booked under another store name nets against its purchase: %s" % z)
ok(len(ops.spend_query(d, group_by="merchant", merchant_contains="zara", today=TODAY)["groups"]) == 2, "grouped by raw merchant the two names stay separate")
me = ops.spend_query(d, group_by="none", who="me", today=TODAY)["total_net_dollars"]
pa = ops.spend_query(d, group_by="none", who="partner", today=TODAY)["total_net_dollars"]
both = ops.spend_query(d, group_by="none", today=TODAY)["total_net_dollars"]
ok(abs(me + pa - both) < 0.02 and pa == 0, "me + partner = both (everything is 'me' with one account)")
ok(ops.spend_query(d, group_by="none", kind="income", today=TODAY)["total_net_dollars"] == 42000.0, "income query returns 42,000.00")

m = ops.generate_monthly_report(d, "", today=TODAY)
y = ops.generate_yearly_report(d, 0, today=TODAY)
ok(m["month"] == "2026-10" and os.path.exists(m["path"]) and y["year"] == 2026 and os.path.exists(y["path"]), "monthly and yearly reports are written")
for p in (m["path"], y["path"]):
    html = open(p, encoding="utf-8").read()
    ok(not re.search(r"""(src|href)\s*=\s*["']https?://""", html) and html.count("</script>") == 1 and 'id="f-income"' in html, "%s is self-contained with the income switch" % os.path.basename(p))
# ---------- unattended runs (each case gets its own empty project) ----------
def project(accounts=(("Invented A", "demo_a"), ("Invented B", "demo_b"))):
    p = tempfile.mkdtemp(prefix="tms_run_")
    ops.init_project(p)
    os.makedirs(os.path.join(p, "statements"))
    with open(os.path.join(p, "config", "accounts.json"), "w") as f:
        json.dump({"csv_sources": [{"filename_regex": rx, "account": a} for rx, a in accounts]}, f)
    return p

def write_csv(p, name, first, last, desc="CORNER STORE", broken=False):
    """One invented 10.00 purchase a day from first to last; broken=True puts a break in the running balance."""
    day, end, bal, lines = dt.date.fromisoformat(first), dt.date.fromisoformat(last), 100000, []
    while day <= end:
        bal -= 1000
        lines.append('"%s","%s","10.00",,"%.2f"' % (day, desc, (bal + (500 if broken and len(lines) == 1 else 0)) / 100))
        day += dt.timedelta(days=1)
    path = os.path.join(p, "statements", name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path

def run(p):
    """What the workflow does, minus the categorizing. Returns (scan, outcomes, finalize, monthly report)."""
    scanned = ops.scan(p)
    outcomes = [ops.ingest_one(p, x, today=TODAY)["outcome"] for x in scanned["paths_to_ingest"]]
    return scanned, outcomes, ops.finalize(p, today=TODAY), ops.generate_monthly_report(p, today=TODAY)

def rows(p, sql):
    con = db.connect(config.db_path(p))
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()

BY_MONTH = "SELECT substr(txn_date,1,7), COUNT(*), MIN(merchant_norm), MAX(merchant_norm) FROM transactions GROUP BY 1 ORDER BY 1"

# 1. the report covers the month of the file that was loaded
p = project()
write_csv(p, "Invented A oct.csv", "2026-10-01", "2026-10-31")
ok(run(p)[3]["month"] == "2026-10", "first run reports on the month it loaded")
write_csv(p, "Invented B mar.csv", "2026-03-01", "2026-03-31")
ok(run(p)[3]["month"] == "2026-03", "a March file dropped after October gets the March report")
ok(ops.generate_monthly_report(p, today=TODAY)["month"] == "2026-03" and ops.generate_monthly_report(p, "2026-10", today=TODAY)["month"] == "2026-10", "asking again gives the same month, and a named month always wins")
ok(run(p)[3]["month"] == "2026-10", "a run that loads nothing falls back to the latest finished month")
write_csv(p, "Invented B 2025.csv", "2025-06-01", "2025-06-30")
ops.ingest_one(p, ops.scan(p)["paths_to_ingest"][0], today=TODAY)  # this run stops before finalize and reports
scanned, outcomes, fin, rep = run(p)
ok(outcomes == [] and rep["month"] == "2025-06" and ops.generate_yearly_report(p, today=TODAY)["year"] == 2025, "the run after an interrupted one still builds the report (and year) for the file that was loaded")
sm = lambda a, b: db.statement_month(dt.date.fromisoformat(a), dt.date.fromisoformat(b))
ok([sm("2026-03-10", "2026-04-09"), sm("2026-01-01", "2026-11-07"), sm("2026-10-01", "2026-10-30"), sm("2026-11-01", "2026-11-05"), sm("2025-12-20", "2026-01-10")]
   == ["2026-03", "2026-10", "2026-10", "2026-11", "2025-12"], "a statement that spans months counts for the right one")

# 2. a refused file is not tried again by itself
p = project()
bad = write_csv(p, "Invented A bad.csv", "2026-05-01", "2026-05-10", broken=True)
garbled = os.path.join(p, "statements", "Invented B garbled.csv")
with open(garbled, "w") as f:
    f.write('"2026-05-01","CORNER STORE","10.00",,"90.00"\n"2026-05-02","CORNER STORE","ten",,"80.00"\n')
write_csv(p, "Invented A good.csv", "2026-06-01", "2026-06-30")
scanned, outcomes, fin, rep = run(p)
ok(sorted(outcomes) == ["failed_reconciliation", "failed_to_parse", "ingested"] and fin["run"]["status"] == "needs_attention", "two bad files are refused and the good one still loads")
scanned, outcomes, fin, rep = run(p)
ok(outcomes == [] and sorted(f["outcome"] for f in scanned["refused_files"]) == ["failed_reconciliation", "failed_to_parse"], "the next run does not try them again but still lists them")
ok(fin["run"]["status"] == "nothing_new" and fin["run"]["still_refused"] == ["Invented A bad.csv", "Invented B garbled.csv"], "the run record names the files still refused")
ok(ops.ingest_one(p, bad, today=TODAY)["outcome"] == "failed_reconciliation", "naming a refused file tries it again")
write_csv(p, "Invented A bad.csv", "2026-05-01", "2026-05-10")
ok([os.path.basename(x) for x in ops.scan(p)["paths_to_ingest"]] == ["Invented A bad.csv"], "a corrected copy counts as new")
p = project(accounts=())
write_csv(p, "Invented A.csv", "2026-05-01", "2026-05-31")
try:
    ops.ingest_one(p, ops.scan(p)["paths_to_ingest"][0], today=TODAY)
    raised = False
except ValueError:
    raised = True
ok(raised and len(ops.scan(p)["paths_to_ingest"]) == 1 and ops.run_history(p)[1]["files"][0]["outcome"] == "error", "a file with no account mapped is recorded as an error and stays new, so it loads once the mapping is added")

# 3. an older TD CSV never removes newer data, whatever the load order
older, newer = ("Invented A 1.csv", "2026-03-01", "2026-05-15", "OLD EXPORT"), ("Invented A 2.csv", "2026-05-01", "2026-06-30", "NEW EXPORT")
want = [("2026-03", 31, "OLD EXPORT", "OLD EXPORT"), ("2026-04", 30, "OLD EXPORT", "OLD EXPORT"), ("2026-05", 31, "NEW EXPORT", "NEW EXPORT"), ("2026-06", 30, "NEW EXPORT", "NEW EXPORT")]
for label, order in (("older file last", (newer, older)), ("newer file last", (older, newer))):
    p = project()
    res = [ops.ingest_one(p, write_csv(p, *x), today=TODAY) for x in order]
    ok(rows(p, BY_MONTH) == want, "%s: newer export wins where they overlap, the other days are kept" % label)
    ok(ops.scan(p)["paths_to_ingest"] == [] and rows(p, "SELECT SUM(row_count) FROM statements") == [(122,)], "%s: neither file is picked up again and row counts add up" % label)
    ok((res[1]["rows_skipped_covered_by_newer_csv"], res[1]["older_csv_rows_replaced"]) == ((15, 0) if order[1] is older else (0, 15)), "%s: the result says what was skipped or replaced" % label)
p = project()
ops.ingest_one(p, write_csv(p, "Invented A 2.csv", "2026-01-01", "2026-06-30", "NEW EXPORT"), today=TODAY)
res = ops.ingest_one(p, write_csv(p, "Invented A 1.csv", "2026-02-01", "2026-02-28", "OLD EXPORT"), today=TODAY)
ok(res["outcome"] == "ingested" and res["rows_inserted"] == 0 and len(rows(p, "SELECT id FROM transactions WHERE merchant_norm='NEW EXPORT'")) == 181, "an older export with nothing to add changes nothing")

# 4. every run leaves a record
p = project()
write_csv(p, "Invented A.csv", "2026-05-01", "2026-05-31")
with open(os.path.join(p, "statements", "notes.csv"), "w") as f:
    f.write("not,a,statement\n")
run(p); run(p)
ops.scan(p)
ops.scan(p)
h = ops.run_history(p)
ok([r["status"] for r in h] == ["started", "interrupted", "nothing_new", "needs_attention"], "each run keeps its outcome, and one that stops early is marked interrupted: %s" % [r["status"] for r in h])
ok(sorted((f["filename"], f["outcome"], f["month"]) for f in h[3]["files"]) == [("Invented A.csv", "ingested", "2026-05"), ("notes.csv", "unrecognized", None)] and h[3]["report_month"] == "2026-05",
   "the record holds each file's outcome and the month reported")
ok(h[2]["files"] == [] and ops.run_history(p, limit=1)[0]["id"] == h[0]["id"], "an unrecognized file is recorded once, not on every run")

# 5. tags and repayments survive when a newer file replaces the rows they are on
def tagged_project():
    """A trip purchase on 2 May, tagged, and repaid inside a pay deposit on 15 May."""
    p = project()
    with open(os.path.join(p, "config", "settings.json"), "w") as f:
        json.dump({"statements_dir": "statements", "payroll_regex": "ACME CORP"}, f)
    load(p, "Invented A 1.csv", TRIP)
    con = db.connect(config.db_path(p))
    ids = {r["merchant_norm"][:4]: r["id"] for r in con.execute("SELECT id, merchant_norm FROM transactions")}
    con.close()
    ops.tag_reimbursable(p, [ids["HOTE"]], "trip")
    ops.record_reimbursement(p, "trip", ids["ACME"])
    return p

def load(p, name, lines, force=False):
    bal, out = 100000, []
    for day, desc, wd, dp in lines:
        bal += dp - wd
        out.append('"%s","%s",%s,%s,"%.2f"' % (day, desc, '"%.2f"' % (wd / 100) if wd else "", '"%.2f"' % (dp / 100) if dp else "", bal / 100))
    path = os.path.join(p, "statements", name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return ops.ingest_one(p, path, force=force, today=TODAY)

TRIP = [("2026-05-02", "HOTEL INVENTED", 30000, 0), ("2026-05-15", "ACME CORP PAYROLL", 0, 210000)]
CLAIM = ("SELECT t.txn_date, t.reimbursement_status, t.claim_label, (SELECT d.txn_date || ' ' || r.amount_cents FROM reimbursements r JOIN transactions d ON d.id=r.deposit_txn_id)"
         " FROM transactions t WHERE t.claim_label IS NOT NULL")
LATER = [("2026-05-30", "CORNER STORE", 1000, 0)]
p = tagged_project()
res = load(p, "Invented A 2.csv", TRIP + LATER)
ok(res["outcome"] == "ingested" and res["tags_carried_over"] == 2 and rows(p, CLAIM) == [("2026-05-02", "reimbursed", "trip", "2026-05-15 30000")], "a newer export keeps the tag and the linked repayment")
res = load(p, "Invented A 2.csv", TRIP + LATER, force=True)
ok(res["outcome"] == "ingested" and rows(p, CLAIM) == [("2026-05-02", "reimbursed", "trip", "2026-05-15 30000")], "so does loading the same file again with force")
p = tagged_project()
load(p, "Invented A 2.csv", [("2026-05-01", "CORNER STORE", 1000, 0), ("2026-05-03", "HOTEL INVENTED", 30000, 0)] + TRIP[1:] + LATER)
ok(rows(p, CLAIM) == [("2026-05-03", "reimbursed", "trip", "2026-05-15 30000")], "a purchase whose date moved by a day keeps its tag")
p = tagged_project()
from trendmyspend.parsers.common import Txn
from decimal import Decimal
pdf = {"format": "td_bank_pdf", "kind": "chequing", "account": "demo_a", "period": (dt.date(2026, 4, 30), dt.date(2026, 5, 31)), "opening": Decimal("1000.00"), "closing": Decimal("2800.00"), "checks": [],
       "txns": [Txn("td_bank_pdf", "demo_a", dt.date.fromisoformat(x[0]), None, x[1], Decimal(x[2] - x[3]) / 100) for x in TRIP]}
con = db.connect(config.db_path(p))
res = db.ingest(con, pdf, "invented-sha", "invented.pdf", {}, [], TODAY)
con.close()
ok(res["outcome"] == "ingested" and rows(p, CLAIM) == [("2026-05-02", "reimbursed", "trip", "2026-05-15 30000")], "a PDF statement that replaces CSV rows keeps them too")
p = tagged_project()
before = rows(p, "SELECT * FROM transactions"), rows(p, "SELECT * FROM reimbursements")
res = load(p, "Invented A 2.csv", [("2026-05-01", "CORNER STORE", 1000, 0)] + TRIP[1:] + LATER)
ok(res["outcome"] == "would_lose_tags" and res["rows_at_risk"] == [{"date": "2026-05-02", "claim_label": "trip", "repayment_linked": False}]
   and before == (rows(p, "SELECT * FROM transactions"), rows(p, "SELECT * FROM reimbursements")), "a file that is missing a tagged purchase is not loaded and nothing changes")
ok(len(ops.scan(p)["paths_to_ingest"]) == 1, "that file stays new, because the fix is outside the file")
res = load(p, "Invented A 2.csv", [("2026-05-01", "CORNER STORE", 1000, 0)] + TRIP[1:] + LATER, force=True)
ok(res["outcome"] == "ingested" and res["tags_dropped"] == 1 and rows(p, CLAIM) == [], "force loads it and says a tag was dropped")
p = tagged_project()
ok(load(p, "Invented A 2.csv", [("2026-05-01", "CORNER STORE", 1000, 0)] + TRIP[:1] + LATER, force=True)["outcome"] == "would_lose_tags", "a linked repayment is never dropped, even with force")

print("FAILURES: %d" % failures)
sys.exit(1 if failures else 0)
