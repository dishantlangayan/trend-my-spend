"""SQLite store. Money is integer cents, debit-positive. Ingestion is idempotent per file (SHA-256)."""
import collections
import datetime as dt
import json
import os
import re
import sqlite3
from decimal import Decimal, ROUND_HALF_UP

from .classify import classify, normalize_merchant, BANK_TO_CARD

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, issuer TEXT, default_paid_by TEXT NOT NULL DEFAULT 'me');
CREATE TABLE IF NOT EXISTS statements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id TEXT NOT NULL REFERENCES accounts(id),
  source TEXT NOT NULL, format TEXT NOT NULL, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
  period_start TEXT NOT NULL, period_end TEXT NOT NULL, cover_start TEXT NOT NULL,
  opening_cents INTEGER, closing_cents INTEGER, row_count INTEGER NOT NULL,
  ingested_at TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS transactions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  statement_id INTEGER NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
  account_id TEXT NOT NULL REFERENCES accounts(id),
  seq INTEGER NOT NULL, txn_date TEXT NOT NULL, post_date TEXT,
  description_raw TEXT NOT NULL, merchant_norm TEXT NOT NULL,
  amount_cents INTEGER NOT NULL, currency TEXT NOT NULL DEFAULT 'CAD',
  fx_currency TEXT, fx_amount_cents INTEGER, fx_rate TEXT,
  cardholder TEXT, card_last4 TEXT,
  paid_by TEXT NOT NULL DEFAULT 'me', beneficiary TEXT NOT NULL DEFAULT 'personal',
  txn_type TEXT NOT NULL,
  category TEXT, category_source TEXT, confidence REAL,
  needs_review INTEGER NOT NULL DEFAULT 0, review_reason TEXT,
  reimbursement_status TEXT NOT NULL DEFAULT 'none', claim_label TEXT,
  UNIQUE(statement_id, seq));
CREATE INDEX IF NOT EXISTS idx_txn_date ON transactions(txn_date);
CREATE INDEX IF NOT EXISTS idx_txn_acct_date ON transactions(account_id, txn_date);
CREATE TABLE IF NOT EXISTS reimbursements(
  id INTEGER PRIMARY KEY AUTOINCREMENT, claim_label TEXT NOT NULL,
  deposit_txn_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE RESTRICT,
  amount_cents INTEGER NOT NULL, recorded_at TEXT NOT NULL, note TEXT);
CREATE INDEX IF NOT EXISTS idx_reimb_claim ON reimbursements(claim_label);
CREATE TABLE IF NOT EXISTS merchant_map(
  merchant_norm TEXT PRIMARY KEY, category TEXT NOT NULL, origin TEXT NOT NULL DEFAULT 'user', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS merchant_suggestions(
  merchant_norm TEXT PRIMARY KEY, suggested TEXT, confidence REAL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transfer_links(
  bank_txn_id INTEGER PRIMARY KEY REFERENCES transactions(id) ON DELETE CASCADE,
  card_txn_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL DEFAULT 'started', still_refused TEXT NOT NULL DEFAULT '[]', report_month TEXT);
CREATE TABLE IF NOT EXISTS run_files(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  filename TEXT NOT NULL, sha256 TEXT, outcome TEXT NOT NULL, reason TEXT, month TEXT, recorded_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_run_files_sha ON run_files(sha256);
"""

# The file itself is the problem, so trying the same bytes again cannot help. Other errors (an account that is not mapped
# yet, a locked database) can be fixed outside the file, so those files stay new.
REFUSED_OUTCOMES = ("failed_reconciliation", "failed_to_parse")

LINK_REASONS = ("transfer to a card with no matching card payment (is that card's statement loaded?)",
                "card payment with no matching bank transfer (paid from another account?)")


def connect(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    return con


def cents(d):
    return int((Decimal(d) * 100).to_integral_value(ROUND_HALF_UP))


def _iso(d):
    return d.isoformat() if d else None


def _cover_start(fmt, period_start):
    # a TD bank statement's opening balance is the END of its first day, so that day belongs to the previous statement
    return period_start + dt.timedelta(days=1) if fmt == "td_bank_pdf" else period_start


def _norm(desc):
    return " ".join(desc.upper().split())


def compare_rows(a, b, day_tolerance=2):
    """a, b: lists of (iso_date, description, cents). Exact matches first, then same text+amount within a few days."""
    ca = collections.Counter((d, _norm(x), c) for d, x, c in a)
    cb = collections.Counter((d, _norm(x), c) for d, x, c in b)
    exact = sum((ca & cb).values())
    left_a, left_b = list((ca - cb).elements()), list((cb - ca).elements())
    tol, used = 0, set()
    for ra in list(left_a):
        for j, rb in enumerate(left_b):
            if j in used or ra[1] != rb[1] or ra[2] != rb[2]:
                continue
            if abs((dt.date.fromisoformat(ra[0]) - dt.date.fromisoformat(rb[0])).days) <= day_tolerance:
                used.add(j); tol += 1; left_a.remove(ra); break
    left_b = [r for j, r in enumerate(left_b) if j not in used]
    return {"matched_exact": exact, "matched_within_days": tol,
            "only_in_new": len(left_a), "only_in_existing": len(left_b),
            "examples_only_in_new": left_a[:3], "examples_only_in_existing": left_b[:3]}


def _ensure_account(con, parsed, owners):
    con.execute("INSERT OR IGNORE INTO accounts(id, kind, issuer, default_paid_by) VALUES (?,?,?,?)",
                (parsed["account"], parsed["kind"], parsed["format"].split("_")[0],
                 owners.get("account_default", {}).get(parsed["account"], "me")))


def _pdf_cover_ranges(con, account_id):
    return [(dt.date.fromisoformat(r["cover_start"]), dt.date.fromisoformat(r["period_end"]))
            for r in con.execute("SELECT cover_start, period_end FROM statements WHERE account_id=? AND source='pdf'", (account_id,))]


def _make_room_for_csv(con, account_id, start, end):
    """For each day the export with the latest end date wins. Removes the days this export supersedes from older exports
    and returns (rows removed, date ranges that newer exports already cover). The statements rows stay, so an older file
    is still known as loaded and is not picked up again."""
    removed, newer = 0, []
    for s in con.execute("SELECT id, period_start, period_end FROM statements WHERE account_id=? AND source='csv'", (account_id,)).fetchall():
        if s["period_end"] > _iso(end):
            newer.append((dt.date.fromisoformat(s["period_start"]), dt.date.fromisoformat(s["period_end"])))
            continue
        n = con.execute("DELETE FROM transactions WHERE statement_id=? AND txn_date BETWEEN ? AND ?", (s["id"], _iso(start), _iso(end))).rowcount
        if n:
            con.execute("UPDATE statements SET row_count=(SELECT COUNT(*) FROM transactions WHERE statement_id=?) WHERE id=?", (s["id"], s["id"]))
            removed += n
    return removed, newer


class _UserMarksAtRisk(Exception):
    """Raised inside the load so that it rolls back."""


def _take_user_marks(con, account_id):
    """What a person recorded on this account's rows: claim tags, manual categories and repayments linked to a deposit.
    The repayment links are lifted out while rows are replaced; _put_back_user_marks restores them."""
    marks = [dict(r) for r in con.execute(
        "SELECT id, txn_date, description_raw, amount_cents, reimbursement_status, claim_label, category, category_source, confidence, beneficiary"
        " FROM transactions WHERE account_id=? AND (reimbursement_status!='none' OR claim_label IS NOT NULL OR category_source='manual'"
        " OR id IN (SELECT deposit_txn_id FROM reimbursements)) ORDER BY txn_date, id", (account_id,))]
    for m in marks:
        m["links"] = [tuple(r) for r in con.execute("SELECT id, claim_label, amount_cents, recorded_at, note FROM reimbursements WHERE deposit_txn_id=?", (m["id"],))]
        con.execute("DELETE FROM reimbursements WHERE deposit_txn_id=?", (m["id"],))
    return marks


def _put_back_user_marks(con, marks, statement_id, force, day_tolerance=2):
    """Move the marks of replaced rows to the same transaction in the new statement: same text and amount, same day first,
    then within a few days. Returns (marks moved, marks dropped). A mark with no counterpart stops the load, unless force
    is set; a repayment whose deposit is missing always stops it."""
    def key(r):
        return _norm(r["description_raw"]), r["amount_cents"]
    free = collections.defaultdict(list)
    for r in con.execute("SELECT id, txn_date, description_raw, amount_cents FROM transactions WHERE statement_id=? ORDER BY txn_date, id", (statement_id,)):
        free[key(r)].append((dt.date.fromisoformat(r["txn_date"]), r["id"]))
    target, gone = {}, []
    for m in marks:
        if con.execute("SELECT 1 FROM transactions WHERE id=?", (m["id"],)).fetchone():
            target[m["id"]] = m["id"]
        else:
            gone.append(m)
    for tolerance in (0, day_tolerance):
        for m in gone:
            day = dt.date.fromisoformat(m["txn_date"])
            near = [c for c in free[key(m)] if abs((c[0] - day).days) <= tolerance]
            if m["id"] not in target and near:
                best = min(near, key=lambda c: (abs((c[0] - day).days), c))
                free[key(m)].remove(best)
                target[m["id"]] = best[1]
    lost = [m for m in gone if m["id"] not in target]
    if any(m["links"] for m in lost) or (lost and not force):
        raise _UserMarksAtRisk([{"date": m["txn_date"], "claim_label": m["claim_label"], "repayment_linked": bool(m["links"])} for m in lost])
    for m in marks:
        new_id = target.get(m["id"])
        if new_id is not None and new_id != m["id"]:
            con.execute("UPDATE transactions SET reimbursement_status=?, claim_label=? WHERE id=?", (m["reimbursement_status"], m["claim_label"], new_id))
            if m["category_source"] == "manual":
                con.execute("UPDATE transactions SET category=?, category_source='manual', confidence=?, beneficiary=? WHERE id=?",
                            (m["category"], m["confidence"], m["beneficiary"], new_id))
        for link_id, label, amount, recorded_at, note in m["links"]:
            con.execute("INSERT INTO reimbursements(id, claim_label, deposit_txn_id, amount_cents, recorded_at, note) VALUES (?,?,?,?,?,?)",
                        (link_id, label, new_id, amount, recorded_at, note))
    return len(gone) - len(lost), len(lost)


def ingest(con, parsed, sha, filename, owners, categories, today, force=False, settings=None):
    """Load one parsed statement in a single transaction. Tags on rows it replaces move to the new rows."""
    try:
        return _load(con, parsed, sha, filename, owners, categories, today, force, settings)
    except _UserMarksAtRisk as e:
        return {"outcome": "would_lose_tags", "rows_at_risk": e.args[0],
                "reason": "this file replaces rows that carry a claim tag, manual category or linked repayment, and does not contain those transactions; nothing was loaded"}


def _load(con, parsed, sha, filename, owners, categories, today, force, settings):
    existing = con.execute("SELECT id FROM statements WHERE sha256=?", (sha,)).fetchone()
    if existing and not force:
        return {"outcome": "skipped", "reason": "already ingested", "statement_id": existing["id"]}
    bad = [c for c in parsed["checks"] if not c.ok]
    checks = [{"name": c.name, "expected": str(c.expected), "actual": str(c.actual), "ok": c.ok} for c in parsed["checks"]]
    if bad:
        return {"outcome": "failed_reconciliation", "checks": checks,
                "reason": "parsed rows do not reconcile to the statement's own totals; nothing was loaded"}
    fmt, acct = parsed["format"], parsed["account"]
    source = "csv" if fmt == "td_bank_csv" else "pdf"
    start, end = parsed["period"]
    cover = _cover_start(fmt, start)
    hh_cats = {c["name"] for c in categories if c.get("household_default")}
    with con:
        marks = _take_user_marks(con, acct)
        if existing:
            con.execute("DELETE FROM statements WHERE id=?", (existing["id"],))
        _ensure_account(con, parsed, owners)
        txns = parsed["txns"]
        replaced = skipped_newer = 0
        if source == "csv":
            replaced, newer = _make_room_for_csv(con, acct, start, end)
            ranges = _pdf_cover_ranges(con, acct)
            not_in_pdf = [t for t in txns if not any(a <= t.txn_date <= b for a, b in ranges)]
            keep = [t for t in not_in_pdf if not any(a <= t.txn_date <= b for a, b in newer)]
            pdf_rows = []
            for a, b in ranges:
                pdf_rows += [(r["txn_date"], r["description_raw"], r["amount_cents"]) for r in con.execute(
                    "SELECT t.txn_date, t.description_raw, t.amount_cents FROM transactions t JOIN statements s ON s.id=t.statement_id "
                    "WHERE t.account_id=? AND s.source='pdf' AND t.txn_date BETWEEN ? AND ?", (acct, _iso(a), _iso(b)))]
            csv_in_ranges = [t for t in txns if any(a <= t.txn_date <= b for a, b in ranges)]
            overlap = compare_rows([(_iso(t.txn_date), t.description, cents(t.amount)) for t in csv_in_ranges], pdf_rows) if csv_in_ranges else None
            skipped, skipped_newer = len(txns) - len(not_in_pdf), len(not_in_pdf) - len(keep)
        else:
            old = [r["id"] for r in con.execute(
                "SELECT t.id FROM transactions t JOIN statements s ON s.id=t.statement_id "
                "WHERE t.account_id=? AND s.source='csv' AND t.txn_date BETWEEN ? AND ?", (acct, _iso(cover), _iso(end)))]
            old_rows = []
            for i in range(0, len(old), 500):
                chunk = old[i:i + 500]
                old_rows += [(r["txn_date"], r["description_raw"], r["amount_cents"]) for r in con.execute(
                    "SELECT txn_date, description_raw, amount_cents FROM transactions WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk)]
            overlap = compare_rows([(_iso(t.txn_date), t.description, cents(t.amount)) for t in txns], old_rows) if old_rows else None
            for i in range(0, len(old), 500):
                chunk = old[i:i + 500]
                con.execute("DELETE FROM transactions WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk)
            keep, skipped = txns, 0
        notes = {"checks": checks, "overlap_with_other_source": overlap, "rows_in_file": len(txns), "rows_skipped_covered_by_pdf": skipped,
                 "rows_skipped_covered_by_newer_csv": skipped_newer, "older_csv_rows_replaced": replaced}
        cur = con.execute(
            "INSERT INTO statements(account_id, source, format, filename, sha256, period_start, period_end, cover_start,"
            " opening_cents, closing_cents, row_count, ingested_at, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (acct, source, fmt, filename, sha, _iso(start), _iso(end), _iso(cover), cents(parsed["opening"]),
             cents(parsed["closing"]), len(keep), dt.datetime.now().isoformat(timespec="seconds"), json.dumps(notes)))
        sid = cur.lastrowid
        by_type = collections.Counter()
        for n, t in enumerate(keep):
            ttype, info = classify(parsed["kind"], t.description, t.amount, (settings or {}).get("payroll_regex"))
            preset = info.get("preset_category")
            reason = info.get("review_reason")
            if t.txn_date > today and not reason:
                reason = "future-dated row (after the import date): pending or suspect"
            paid_by = owners.get("card_last4", {}).get(t.card_last4) or owners.get("account_default", {}).get(acct, "me")
            con.execute(
                "INSERT INTO transactions(statement_id, account_id, seq, txn_date, post_date, description_raw, merchant_norm,"
                " amount_cents, fx_currency, fx_amount_cents, fx_rate, cardholder, card_last4, paid_by, beneficiary, txn_type,"
                " category, category_source, needs_review, review_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, acct, n, _iso(t.txn_date), _iso(t.post_date), t.description, normalize_merchant(t.description),
                 cents(t.amount), t.fx_currency, cents(t.fx_amount) if t.fx_amount is not None else None,
                 str(t.fx_rate) if t.fx_rate is not None else None, t.cardholder, t.card_last4, paid_by,
                 "household" if preset in hh_cats else "personal", ttype, preset, "rule" if preset else None,
                 1 if reason else 0, reason))
            by_type[ttype] += 1
        tags_moved, tags_dropped = _put_back_user_marks(con, marks, sid, force)
    return {"outcome": "ingested", "statement_id": sid, "account": acct, "format": fmt, "source": source,
            "period": [_iso(start), _iso(end)], "covers": [_iso(cover), _iso(end)], "rows_in_file": len(txns), "rows_inserted": len(keep),
            "rows_skipped_covered_by_pdf": skipped, "rows_skipped_covered_by_newer_csv": skipped_newer,
            "older_csv_rows_replaced": replaced, "tags_carried_over": tags_moved, "tags_dropped": tags_dropped, "overlap_with_other_source": overlap,
            "by_type": dict(by_type), "checks": checks}


def match_transfers(con):
    """Pair each bank transfer-to-card with the card-side payment (same amount, within 3 days)."""
    with con:
        con.execute("DELETE FROM transfer_links")
        con.execute("UPDATE transactions SET needs_review=0, review_reason=NULL WHERE review_reason IN (?,?)", LINK_REASONS)
        banks = [r for r in con.execute(
            "SELECT t.id, t.txn_date, t.amount_cents, t.description_raw FROM transactions t JOIN accounts a ON a.id=t.account_id "
            "WHERE a.kind='chequing' AND t.txn_type='transfer' AND t.amount_cents>0 ORDER BY t.txn_date, t.id")
            if BANK_TO_CARD.search(r["description_raw"])]
        cards = list(con.execute("SELECT id, txn_date, amount_cents FROM transactions WHERE txn_type='card_payment' ORDER BY txn_date, id"))
        used, links = set(), []
        for b in banks:
            best = None
            for c in cards:
                if c["id"] in used or c["amount_cents"] != -b["amount_cents"]:
                    continue
                dd = abs((dt.date.fromisoformat(c["txn_date"]) - dt.date.fromisoformat(b["txn_date"])).days)
                if dd <= 3 and (best is None or dd < best[0]):
                    best = (dd, c["id"])
            if best:
                used.add(best[1]); links.append((b["id"], best[1]))
        con.executemany("INSERT INTO transfer_links(bank_txn_id, card_txn_id) VALUES (?,?)", links)
        def covered(kind, iso):
            return con.execute(
                "SELECT 1 FROM statements s JOIN accounts a ON a.id=s.account_id WHERE a.kind=? AND ? BETWEEN s.cover_start AND s.period_end LIMIT 1",
                (kind, iso)).fetchone() is not None
        linked_b = {x for x, _ in links}
        pending = 0
        for b in banks:
            if b["id"] in linked_b:
                continue
            if covered("credit_card", b["txn_date"]):   # a card statement spans this date, yet no payment appears on it
                con.execute("UPDATE transactions SET needs_review=1, review_reason=? WHERE id=?", (LINK_REASONS[0], b["id"]))
            else:                                       # no card statement loaded for this date yet: nothing to match against
                pending += 1
        for c in cards:
            if c["id"] not in used and covered("chequing", c["txn_date"]):
                con.execute("UPDATE transactions SET needs_review=1, review_reason=? WHERE id=?", (LINK_REASONS[1], c["id"]))
    return {"bank_transfers": len(banks), "card_payments": len(cards), "linked": len(links),
            "pending_no_card_statement_loaded": pending,
            "unmatched_bank_transfers": len(banks) - len(links) - pending,
            "unmatched_card_payments": len(cards) - len(used)}


def _month_bounds(month):
    y, m = int(month[:4]), int(month[5:7])
    first = dt.date(y, m, 1)
    last = (dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1))
    return first, last


def statement_month(start, end):
    """The month a statement is mainly about: the latest month it covers at least half of, else the one it covers most."""
    days = collections.Counter((start + dt.timedelta(days=i)).strftime("%Y-%m") for i in range((end - start).days + 1))
    def length(m):
        return (_month_bounds(m)[1] - _month_bounds(m)[0]).days + 1
    half = [m for m, n in days.items() if 2 * n >= length(m)]
    return max(half) if half else max(days, key=lambda m: (days[m], m))


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def start_run(con, still_refused=()):
    """Open the record of one run. A run that was never finalized is marked interrupted."""
    with con:
        con.execute("UPDATE runs SET status='interrupted' WHERE finished_at IS NULL")
        return con.execute("INSERT INTO runs(started_at, still_refused) VALUES (?,?)", (_now(), json.dumps(list(still_refused)))).lastrowid


def open_run(con):
    """Id of the run in progress, or None."""
    r = con.execute("SELECT id, finished_at FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return r["id"] if r and not r["finished_at"] else None


def record_file(con, filename, sha, outcome, reason=None, month=None):
    run_id = open_run(con) or start_run(con)
    with con:
        con.execute("INSERT INTO run_files(run_id, filename, sha256, outcome, reason, month, recorded_at) VALUES (?,?,?,?,?,?,?)",
                    (run_id, filename, sha, outcome, reason, month, _now()))


def last_outcomes(con):
    """{sha256: latest recorded outcome} for every file a run has dealt with."""
    return {r["sha256"]: r["outcome"] for r in con.execute("SELECT sha256, outcome FROM run_files WHERE sha256 IS NOT NULL ORDER BY id")}


def run_record(con, run_id):
    r = dict(con.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone())
    r["still_refused"] = json.loads(r["still_refused"])
    r["files"] = [dict(f) for f in con.execute("SELECT filename, outcome, reason, month FROM run_files WHERE run_id=? ORDER BY id", (run_id,))]
    return r


def finish_run(con):
    """Close the run in progress and return its record, or None when no run is open."""
    run_id = open_run(con)
    if run_id is None:
        return None
    outcomes = [r["outcome"] for r in con.execute("SELECT outcome FROM run_files WHERE run_id=?", (run_id,))]
    if any(o not in ("ingested", "skipped") for o in outcomes):
        status = "needs_attention"
    else:
        status = "loaded" if "ingested" in outcomes else "nothing_new"
    with con:
        con.execute("UPDATE runs SET finished_at=?, status=? WHERE id=?", (_now(), status, run_id))
    return run_record(con, run_id)


def loaded_month(con):
    """Latest month among files loaded by the latest run, or None if it loaded nothing. Files of earlier runs that
    stopped before their monthly report was built count too, so a crash does not lose their report."""
    return con.execute(
        "SELECT MAX(month) FROM run_files WHERE outcome='ingested' AND run_id > COALESCE((SELECT MAX(id) FROM runs "
        "WHERE report_month IS NOT NULL AND id < (SELECT MAX(id) FROM runs)), 0)").fetchone()[0]


def record_report(con, month):
    """Note the first monthly report built after the latest run; later ad hoc reports do not change the record."""
    with con:
        con.execute("UPDATE runs SET report_month=? WHERE id=(SELECT MAX(id) FROM runs) AND report_month IS NULL", (month,))


def coverage(con, month, today):
    """Which days of `month` does each account have statement data for?"""
    first, last = _month_bounds(month)
    need_end = min(last, today)
    out = []
    for acc in con.execute("SELECT id, kind FROM accounts ORDER BY id"):
        ranges = sorted((dt.date.fromisoformat(r["cover_start"]), dt.date.fromisoformat(r["period_end"]))
                        for r in con.execute("SELECT cover_start, period_end FROM statements WHERE account_id=?", (acc["id"],)))
        days = set()
        for a, b in ranges:
            d = max(a, first)
            while d <= min(b, last):
                days.add(d); d += dt.timedelta(days=1)
        gaps, d, gap_start = [], first, None
        while d <= need_end:
            if d not in days and gap_start is None:
                gap_start = d
            if d in days and gap_start is not None:
                gaps.append([_iso(gap_start), _iso(d - dt.timedelta(days=1))]); gap_start = None
            d += dt.timedelta(days=1)
        if gap_start is not None:
            gaps.append([_iso(gap_start), _iso(need_end)])
        out.append({"account": acc["id"], "kind": acc["kind"], "days_covered": len(days),
                    "days_in_month": (last - first).days + 1, "complete_so_far": not gaps,
                    "data_through": _iso(max((b for _, b in ranges), default=None)), "gaps": gaps})
    return {"month": month, "month_over": last <= today, "complete": all(a["complete_so_far"] for a in out) and bool(out), "accounts": out}


def summary(con):
    q = lambda s, *a: [dict(r) for r in con.execute(s, a)]
    return {
        "statements": q("SELECT id, account_id, source, format, filename, period_start, period_end, row_count FROM statements ORDER BY account_id, period_start"),
        "rows_by_account_type": q("SELECT account_id, txn_type, COUNT(*) n, SUM(amount_cents) cents FROM transactions GROUP BY account_id, txn_type ORDER BY account_id, txn_type"),
        "date_range": q("SELECT MIN(txn_date) first, MAX(txn_date) last, COUNT(*) rows FROM transactions")[0],
        "needs_review": q("SELECT review_reason, COUNT(*) n FROM transactions WHERE needs_review=1 GROUP BY review_reason"),
        "transfer_links": con.execute("SELECT COUNT(*) FROM transfer_links").fetchone()[0],
    }
