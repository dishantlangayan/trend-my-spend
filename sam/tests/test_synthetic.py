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
print("FAILURES: %d" % failures)
sys.exit(1 if failures else 0)
