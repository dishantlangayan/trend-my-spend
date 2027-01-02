"""Everything the page shows, in one answer. The browser filters and adds up, like the HTML reports do."""
import datetime as dt
import fcntl
import glob
import hashlib
import os
import re

from core import categorize, config, db, report

MAX_STATEMENT_BYTES = 50 * 1024 * 1024


def account_name(account):
    """Same names as the reports (acctName in report_html.py)."""
    for prefix, name in (("td_visa", "TD Aeroplan Visa"), ("walmart_mc", "Walmart Mastercard"), ("homedepot", "Home Depot Card"), ("td_chequing", "TD Chequing")):
        if account.startswith(prefix):
            return name
    return account.replace("_", " ").capitalize()


def title(merchant):
    return re.sub(r"(^|[\s\-/.(&])([a-z])", lambda m: m.group(1) + m.group(2).upper(), merchant.lower())


def version(project):
    """Changes whenever the database or a config file does, so the page knows when to load again."""
    paths = [config.db_path(project)] + sorted(glob.glob(os.path.join(project, "config", "*.json")))
    stamp = []
    for p in paths:
        try:
            stamp.append((os.path.basename(p), os.stat(p).st_mtime_ns))
        except FileNotFoundError:
            continue
    return hashlib.sha256(repr(stamp).encode()).hexdigest()[:16]


def _months(con, today):
    """Statement coverage for every month from the first transaction to the last one."""
    lo, hi = con.execute("SELECT MIN(txn_date), MAX(txn_date) FROM transactions").fetchone()
    if not lo:
        return {}
    begins = dict(con.execute("SELECT account_id, MIN(cover_start) FROM statements GROUP BY account_id").fetchall())
    first, out = dt.date.fromisoformat(lo).replace(day=1), {}
    while first <= min(dt.date.fromisoformat(hi), today):
        key = first.strftime("%Y-%m")
        cov = db.coverage(con, key, today)
        last = db._month_bounds(key)[1]
        through = 0
        for a in cov["accounts"]:
            days = set(range(1, last.day + 1))
            for start, end in a["gaps"]:
                days -= set(range(int(start[8:]), int(end[8:]) + 1))
            if a["days_covered"]:
                through = max([through] + [d for d in days if dt.date(first.year, first.month, d) <= dt.date.fromisoformat(a["data_through"])])
        # A month counts as full when no account that was already in use has a gap. An account that starts later is not a gap.
        in_use = [a for a in cov["accounts"] if begins.get(a["account"], "9999") <= last.isoformat()]
        out[key] = {"over": cov["month_over"], "full": cov["month_over"] and bool(in_use) and not any(a["gaps"] for a in in_use), "through": through,
                    "accounts": {a["account"]: a["gaps"] for a in cov["accounts"]}}
        first = report._month_add(first, 1)
    return out


def watcher_running(project):
    """The folder watcher holds a lock on this file while it runs."""
    try:
        with open(os.path.join(project, "data", "watcher.lock")) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def _last_run(con):
    r = con.execute("SELECT id FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return None
    run = db.run_record(con, r["id"])
    return {k: run[k] for k in ("started_at", "finished_at", "status", "still_refused", "files")}


def state(project, today=None):
    today = today or dt.date.today()
    stamp = version(project)
    con = db.connect(config.db_path(project))
    con.execute("PRAGMA query_only=ON")
    try:
        brand = report._brand_fn(project)
        names = {}
        def name(m):
            if m not in names:
                names[m] = brand(m) or title(m)
            return names[m]
        rows = [{"id": r["id"], "d": r["txn_date"], "m": r["merchant_norm"], "n": name(r["merchant_norm"]), "c": r["category"], "s": r["category_source"],
                 "a": r["amount_cents"], "p": r["paid_by"], "b": r["beneficiary"], "t": r["txn_type"], "acct": r["account_id"],
                 "z": r["reimbursement_status"] in ("claimable", "claimed", "reimbursed")}
                for r in con.execute("SELECT * FROM transactions WHERE txn_type IN (%s) AND txn_date <= ? ORDER BY txn_date, id" % ",".join("?" * len(report.SPEND_TYPES)),
                                     report.SPEND_TYPES + (today.isoformat(),))]
        future = con.execute("SELECT COUNT(*) FROM transactions WHERE txn_date > ?", (today.isoformat(),)).fetchone()[0]
        saved = {r["merchant_norm"]: r["origin"] for r in con.execute("SELECT merchant_norm, origin FROM merchant_map")}
        guesses = {r["merchant_norm"]: [r["suggested"], r["confidence"]] for r in con.execute(
            "SELECT merchant_norm, suggested, confidence FROM merchant_suggestions WHERE suggested IS NOT NULL")}
        owners = config.load(project, "owners")
        cards = [{"account": r[0], "last4": r[1], "person": r[2]} for r in con.execute(
            "SELECT account_id, card_last4, MAX(paid_by) FROM transactions GROUP BY 1, 2 ORDER BY 1, 2")]
        return {
            "version": stamp, "today": today.isoformat(), "rows": rows, "future_rows": future, "months": _months(con, today),
            "accounts": [{"id": r["id"], "name": account_name(r["id"]), "through": r["through"]} for r in con.execute(
                "SELECT a.id, MAX(s.period_end) through FROM accounts a LEFT JOIN statements s ON s.account_id=a.id GROUP BY a.id ORDER BY a.id")],
            "categories": [{"name": c["name"], "household": bool(c.get("household_default")), "bill": config.is_bill(c)}
                           for c in categorize.categories(project).values() if c["group"] == "spend"],
            "labels": dict({"me": "Me", "partner": "Partner"}, **owners.get("labels", {})), "cards": cards,
            "saved": saved, "guesses": guesses, "rules": categorize.load_rules(project),
            "last_run": _last_run(con), "watcher": watcher_running(project)}
    finally:
        con.close()


def save_statement(project, filename, content):
    """Put a dropped file into the statements folder. The folder watcher takes it from there. Nothing is ever replaced."""
    name = re.sub(r"[\x00-\x1f/\\:]", " ", os.path.basename(filename.replace("\\", "/"))).strip().lstrip(".")
    if not name.lower().endswith((".pdf", ".csv")):
        raise ValueError("only PDF and CSV statements can be added")
    if not content or (name.lower().endswith(".pdf") and b"%PDF" not in content[:1024]):
        raise ValueError("the file is empty or is not a PDF")
    sha = hashlib.sha256(content).hexdigest()
    con = db.connect(config.db_path(project))
    try:
        if con.execute("SELECT 1 FROM statements WHERE sha256=?", (sha,)).fetchone():
            return {"outcome": "already_loaded", "name": name}
    finally:
        con.close()
    folder = config.statements_dir(project)
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    target, n = os.path.join(folder, name), 2
    while os.path.exists(target):
        with open(target, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() == sha:
                return {"outcome": "already_there", "name": os.path.basename(target)}
        target, n = os.path.join(folder, "%s (%d)%s" % (stem, n, ext)), n + 1
    part = os.path.join(folder, ".%s.part" % sha[:16])  # hidden from the watcher until it is complete
    with open(part, "wb") as f:
        f.write(content)
    os.rename(part, target)
    return {"outcome": "saved", "name": os.path.basename(target)}

