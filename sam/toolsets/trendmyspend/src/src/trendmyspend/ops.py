"""Business operations behind the SAM tools. Plain Python so they can be tested without the SDK."""
import datetime as dt
import os
import re

from . import analyze, categorize, config, db, reimburse, report
from .parsers import registry


def _month_range(month):
    first, last = db._month_bounds(month)
    return first, last


def init_project(project_dir):
    created = config.write_defaults(project_dir)
    con = db.connect(config.db_path(project_dir))
    con.close()
    return {"project_dir": project_dir, "db_path": config.db_path(project_dir), "config_files_created": created,
            "statements_dir": config.statements_dir(project_dir)}


def scan(project_dir, statements_dir="", month="", match=""):
    """List statement files (in the statements folder and any sub-folders) with detected format, period, and whether each
    still needs ingesting. `match` keeps only files whose relative path or detected format contains that text."""
    folder = config.statements_dir(project_dir, statements_dir)
    if not os.path.isdir(folder):
        raise FileNotFoundError("statements folder not found: %s" % folder)
    con = db.connect(config.db_path(project_dir))
    known = {r["sha256"]: r["id"] for r in con.execute("SELECT sha256, id FROM statements")}
    con.close()
    window = _month_range(month) if month else None
    needle = (match or "").strip().lower()
    files, unrecognized, seen_sha = [], [], {}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, folder)
            if name.startswith(".") or not name.lower().endswith((".pdf", ".csv")):
                continue
            info = registry.detect(path)
            if not info.get("format"):
                if not needle or needle in rel.lower():
                    unrecognized.append({"file": rel, "path": path, "reason": info.get("reason")})
                continue
            if needle and needle not in rel.lower() and needle not in info["format"].lower():
                continue
            s, e = info["period"]
            if window and (e < window[0] or s > window[1]):
                continue
            sha = registry.sha256_file(path)
            status = "ingested" if sha in known else ("duplicate_file" if sha in seen_sha else "new")
            seen_sha.setdefault(sha, rel)
            files.append({"file": rel, "path": path, "format": info["format"], "period": [s.isoformat(), e.isoformat()],
                          "sha256": sha, "status": status})
    return {"statements_dir": folder, "month": month or None, "match": match or None, "files": files,
            "paths_to_ingest": [f["path"] for f in files if f["status"] == "new"],
            "already_ingested": sum(1 for f in files if f["status"] == "ingested"),
            "duplicate_files": [f["file"] for f in files if f["status"] == "duplicate_file"], "unrecognized": unrecognized}


def _csv_account(project_dir, filename):
    for src in config.load(project_dir, "accounts").get("csv_sources", []):
        if re.search(src["filename_regex"], filename):
            return src["account"]
    raise ValueError("no account mapped for CSV %r: add it to config/accounts.json (csv_sources)" % filename)


def ingest_one(project_dir, path, force=False, today=None):
    today = today or dt.date.today()
    if not os.path.isfile(path):
        raise FileNotFoundError("statement file not found: %s" % path)
    name = os.path.basename(path)
    info = registry.detect(path)
    if not info.get("format"):
        return {"outcome": "unrecognized", "file": name, "reason": info.get("reason")}
    csv_account = _csv_account(project_dir, name) if info["format"] == "td_bank_csv" else None
    parsed = registry.parse(path, info["format"], csv_account)
    con = db.connect(config.db_path(project_dir))
    try:
        res = db.ingest(con, parsed, registry.sha256_file(path), name, config.load(project_dir, "owners"),
                        config.load(project_dir, "categories"), today, force,
                        config.load(project_dir, "settings"))
    finally:
        con.close()
    res["file"] = name
    return res


def finalize(project_dir, month="", today=None):
    today = today or dt.date.today()
    con = db.connect(config.db_path(project_dir))
    try:
        out = {"transfer_matching": db.match_transfers(con), "summary": db.summary(con)}
        if month:
            out["coverage"] = db.coverage(con, month, today)
        return out
    finally:
        con.close()


def coverage_report(project_dir, month, today=None):
    con = db.connect(config.db_path(project_dir))
    try:
        return db.coverage(con, month, today or dt.date.today())
    finally:
        con.close()


def environment():
    import sqlite3, sys
    try:
        import pdfplumber
        plumber = pdfplumber.__version__
    except Exception as e:
        plumber = "MISSING: %s" % e
    return {"python": sys.version.split()[0], "pdfplumber": plumber, "sqlite": sqlite3.sqlite_version}


def _with_db(project_dir, fn):
    con = db.connect(config.db_path(project_dir))
    try:
        return fn(con)
    finally:
        con.close()


def categorize_all(project_dir):
    config.write_defaults(project_dir)
    return _with_db(project_dir, lambda con: categorize.apply(con, project_dir))


def list_unclassified(project_dir, limit=50, offset=0):
    return _with_db(project_dir, lambda con: categorize.unclassified(con, limit, offset))


def set_merchant_category(project_dir, merchant, category, origin="user"):
    return _with_db(project_dir, lambda con: categorize.set_merchant(con, project_dir, merchant, category, origin))


def add_category_rule(project_dir, match, category, note="", position="first", txn_type=""):
    return _with_db(project_dir, lambda con: categorize.add_rule(con, project_dir, match, category, note, position, txn_type))


def category_summary(project_dir, month=""):
    return _with_db(project_dir, lambda con: categorize.summary(con, month))


def apply_merchant_decisions(project_dir, merchants, decisions, min_confidence=0.8):
    return _with_db(project_dir, lambda con: categorize.apply_decisions(con, project_dir, merchants, decisions, min_confidence))


def find_reimbursable_candidates(project_dir, start_date, end_date, categories=None, min_dollars=0.0, include_tagged=False):
    return _with_db(project_dir, lambda con: reimburse.candidates(con, start_date, end_date, categories, min_dollars, include_tagged))


def tag_reimbursable(project_dir, transaction_ids, claim_label, status="claimable"):
    return _with_db(project_dir, lambda con: reimburse.tag(con, transaction_ids, claim_label, status))


def update_claim_status(project_dir, claim_label, status):
    return _with_db(project_dir, lambda con: reimburse.update_claim_status(con, claim_label, status))


def list_deposits(project_dir, start_date, end_date):
    return _with_db(project_dir, lambda con: reimburse.deposits(con, start_date, end_date))


def record_reimbursement(project_dir, claim_label, deposit_id, amount_dollars=0.0, note=""):
    cents = int(round(float(amount_dollars) * 100)) if amount_dollars else None
    return _with_db(project_dir, lambda con: reimburse.record(con, claim_label, deposit_id, cents, note))


def reimbursement_report(project_dir, as_of=""):
    return _with_db(project_dir, lambda con: reimburse.report(con, as_of or None))


def generate_monthly_report(project_dir, month="", today=None):
    return _with_db(project_dir, lambda con: report.write_monthly(con, project_dir, month, today))


def generate_yearly_report(project_dir, year=0, today=None):
    return _with_db(project_dir, lambda con: report.write_yearly(con, project_dir, year, today))


def spend_query(project_dir, **kw):
    return _with_db(project_dir, lambda con: analyze.spend_query(con, project_dir, **kw))


def find_transactions(project_dir, **kw):
    return _with_db(project_dir, lambda con: analyze.find_transactions(con, **kw))
