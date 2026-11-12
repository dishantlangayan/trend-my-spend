"""Tier-1 categorization: ordered regex rules plus a learned merchant map. Deterministic, no LLM.

Precedence for a spend row: merchant map (your answers and model answers) > rules > left uncategorized.
category_source is 'memory' (merchant map) or 'rule'. Both are re-evaluated on every run so edits take effect.
'manual' (a per-transaction override) is never overwritten. Rows that arrive with a preset category
(loan payments, fees, interest, income) are left alone."""
import collections
import datetime as dt
import json
import os
import re

from . import config, db
from .classify import normalize_merchant

NEEDS_CATEGORY = ("purchase", "refund")
TRANSFER_TYPES = ("transfer", "card_payment")
REDO_SOURCES = ("rule", "memory")
SETTABLE_TYPES = ("income", "transfer", "loan_payment", "fee", "interest", "purchase", "refund")


def categories(project_dir):
    return {c["name"]: c for c in config.load(project_dir, "categories")}


def load_rules(project_dir):
    return list(config.load(project_dir, "rules").get("rules", []))


def compile_rules(rules, cats):
    compiled, errors = [], []
    for i, r in enumerate(rules):
        try:
            if r["category"] not in cats:
                raise ValueError("unknown category %r" % r["category"])
            if r.get("type") and r["type"] not in SETTABLE_TYPES:
                raise ValueError("unknown type %r" % r["type"])
            compiled.append((re.compile(r["match"], re.I), r["category"], r.get("on", "merchant"), r.get("type")))
        except Exception as e:
            errors.append({"rule_index": i, "match": r.get("match"), "error": "%s: %s" % (type(e).__name__, e)})
    return compiled, errors


def _beneficiary(cats, cat):
    return "household" if cat and cats[cat]["household_default"] else "personal"


def _coverage(con):
    r = con.execute(
        "SELECT COUNT(*) n, COALESCE(SUM(category IS NOT NULL),0) done, COALESCE(SUM(ABS(amount_cents)),0) cents,"
        " COALESCE(SUM(CASE WHEN category IS NOT NULL THEN ABS(amount_cents) ELSE 0 END),0) done_cents"
        " FROM transactions WHERE txn_type IN ('purchase','refund')").fetchone()
    pct = lambda a, b: round(100.0 * a / b, 1) if b else 100.0
    return {"spend_rows": r["n"], "categorized_rows": r["done"], "rows_pct": pct(r["done"], r["n"]),
            "amount_pct": pct(r["done_cents"], r["cents"])}


def apply(con, project_dir):
    cats = categories(project_dir)
    rules, errors = compile_rules(load_rules(project_dir), cats)
    mmap = {r["merchant_norm"]: r["category"] for r in con.execute("SELECT merchant_norm, category FROM merchant_map")}
    rows = con.execute(
        "SELECT id, merchant_norm, description_raw, category, category_source FROM transactions"
        " WHERE txn_type IN ('purchase','refund') AND (category IS NULL OR category_source IN ('rule','memory'))").fetchall()
    changed = collections.Counter()
    with con:
        for r in rows:
            cat = src = new_type = None
            m = r["merchant_norm"]
            if m in mmap and mmap[m] in cats:
                cat, src = mmap[m], "memory"
            else:
                for rx, c, on, t in rules:
                    if rx.search(r["description_raw"].upper() if on == "description" else m):
                        cat, src, new_type = c, "rule", t
                        break
            if (cat, src) != (r["category"], r["category_source"]):
                con.execute("UPDATE transactions SET category=?, category_source=?, confidence=?, beneficiary=? WHERE id=?",
                            (cat, src, 1.0 if cat else None, _beneficiary(cats, cat), r["id"]))
                changed[src or "cleared"] += 1
            if new_type:
                # one-way: once retyped (say refund -> income) the row is no longer re-evaluated by later runs
                con.execute("UPDATE transactions SET txn_type=? WHERE id=?", (new_type, r["id"]))
                changed["retyped"] += 1
        labeled = con.execute(
            "UPDATE transactions SET category='Transfers', category_source='rule', confidence=1.0"
            " WHERE txn_type IN ('transfer','card_payment') AND category IS NULL").rowcount
    return {"rows_evaluated": len(rows), "changed_by_rule": changed["rule"], "changed_by_merchant_map": changed["memory"],
            "cleared": changed["cleared"], "rows_retyped": changed["retyped"], "transfer_rows_labeled": labeled, "rule_count": len(rules),
            "rule_errors": errors, "coverage": _coverage(con)}


def _md(text):
    return str(text).replace("|", "/").replace("\n", " ").strip()


def unclassified(con, limit=50, offset=0):
    """Merchants no rule or answer could categorize, largest amount first. Includes the decision model's last low-confidence
    suggestion when there is one, and a ready-made markdown table the agent can paste as is."""
    limit, offset = max(1, int(limit)), max(0, int(offset))
    rows = con.execute(
        "SELECT t.merchant_norm, COUNT(*) n, SUM(t.amount_cents) net_cents, MIN(t.txn_date) first_seen, MAX(t.txn_date) last_seen,"
        " MIN(t.description_raw) sample, s.suggested, s.confidence FROM transactions t"
        " LEFT JOIN merchant_suggestions s ON s.merchant_norm = t.merchant_norm"
        " WHERE t.txn_type IN ('purchase','refund') AND t.category IS NULL"
        " GROUP BY t.merchant_norm ORDER BY ABS(SUM(t.amount_cents)) DESC, n DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
    total = con.execute("SELECT COUNT(DISTINCT merchant_norm) FROM transactions WHERE txn_type IN ('purchase','refund') AND category IS NULL").fetchone()[0]
    lines = ["| # | Merchant | Txns | Net $ | Dates | Sample | Model suggests |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, offset + 1):
        sug = "%s (%.2f)" % (_md(r["suggested"]), r["confidence"]) if r["suggested"] and r["confidence"] is not None else (_md(r["suggested"]) if r["suggested"] else "")
        dates = r["first_seen"][5:] if r["first_seen"] == r["last_seen"] else "%s to %s" % (r["first_seen"][5:], r["last_seen"][5:])
        lines.append("| %d | %s | %d | %s | %s | %s | %s |" % (i, _md(r["merchant_norm"]), r["n"], "{:,.2f}".format(r["net_cents"] / 100.0), dates, _md(r["sample"])[:40], sug))
    return {"distinct_merchants_unclassified": total, "shown": len(rows), "offset": offset, "remaining_after_this_batch": max(0, total - offset - len(rows)),
            "merchant_names": [r["merchant_norm"] for r in rows],
            "merchants": [{k: r[k] for k in r.keys()} for r in rows],
            "markdown_table": "\n".join(lines)}


def _save_suggestion(con, key, choice, conf):
    """Remember the model's low-confidence guess so the review list can show it later. Never used to categorize."""
    con.execute("INSERT INTO merchant_suggestions(merchant_norm, suggested, confidence, updated_at) VALUES(?,?,?,?)"
                " ON CONFLICT(merchant_norm) DO UPDATE SET suggested=excluded.suggested, confidence=excluded.confidence, updated_at=excluded.updated_at",
                (key, None if choice is None else str(choice), None if conf is None else float(conf), dt.datetime.now().isoformat(timespec="seconds")))
    con.commit()


def _merchant_key(con, merchant):
    key = " ".join(merchant.upper().split())
    if con.execute("SELECT 1 FROM transactions WHERE merchant_norm=? LIMIT 1", (key,)).fetchone():
        return key
    alt = normalize_merchant(merchant)
    if con.execute("SELECT 1 FROM transactions WHERE merchant_norm=? LIMIT 1", (alt,)).fetchone():
        return alt
    return None


def _save_map(con, key, category, origin):
    with con:
        con.execute("INSERT OR REPLACE INTO merchant_map(merchant_norm, category, origin, created_at) VALUES (?,?,?,?)",
                    (key, category, origin, dt.datetime.now().isoformat(timespec="seconds")))


def set_merchant(con, project_dir, merchant, category, origin="user"):
    cats = categories(project_dir)
    if category not in cats:
        raise ValueError("unknown category %r. Valid: %s" % (category, ", ".join(cats)))
    if origin not in ("user", "llm"):
        raise ValueError("origin must be 'user' or 'llm'")
    key = _merchant_key(con, merchant)
    if key is None:
        raise ValueError("no transactions have the merchant %r (use the merchant_norm value from list_unclassified_merchants)" % merchant)
    _save_map(con, key, category, origin)
    res = apply(con, project_dir)
    n = con.execute("SELECT COUNT(*) FROM transactions WHERE merchant_norm=?", (key,)).fetchone()[0]
    return {"merchant": key, "category": category, "origin": origin, "transactions_for_merchant": n, "apply": res}


def add_rule(con, project_dir, match, category, note="", position="first", txn_type=""):
    cats = categories(project_dir)
    if txn_type and txn_type not in SETTABLE_TYPES:
        raise ValueError("txn_type must be one of: %s" % ", ".join(SETTABLE_TYPES))
    if category not in cats:
        raise ValueError("unknown category %r. Valid: %s" % (category, ", ".join(cats)))
    re.compile(match, re.I)
    config.write_defaults(project_dir)
    path = os.path.join(project_dir, "config", "rules.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    rules = cfg.setdefault("rules", [])
    entry = {"match": match, "category": category}
    if txn_type:
        entry["type"] = txn_type
    if note:
        entry["note"] = note
    if any(r.get("match") == match and r.get("category") == category and r.get("type", "") == txn_type for r in rules):
        added = False
    else:
        rules.insert(0 if position != "last" else len(rules), entry)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.write("\n")
        added = True
    res = apply(con, project_dir)
    return {"rule_added": added, "position": "first" if position != "last" else "last", "rule_count": len(rules), "apply": res}


def summary(con, month=""):
    spend = "('purchase','refund','loan_payment','fee','interest')"
    where, args = "txn_type IN " + spend, []
    if month:
        first, last = db._month_bounds(month)
        where += " AND txn_date BETWEEN ? AND ?"
        args += [first.isoformat(), last.isoformat()]
    rows = con.execute(
        "SELECT COALESCE(category,'(uncategorized)') category, beneficiary, COUNT(*) n, SUM(amount_cents) cents"
        " FROM transactions WHERE %s GROUP BY 1,2 ORDER BY cents DESC" % where, args).fetchall()
    by_cat = collections.OrderedDict()
    for r in rows:
        c = by_cat.setdefault(r["category"], {"category": r["category"], "rows": 0, "net_cents": 0})
        c["rows"] += r["n"]
        c["net_cents"] += r["cents"]
    reimb = con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE %s AND reimbursement_status IN ('claimable','claimed','reimbursed')" % where, args).fetchone()[0]
    out = sorted(by_cat.values(), key=lambda c: -c["net_cents"])
    for c in out:
        c["net_dollars"] = round(c["net_cents"] / 100.0, 2)
    total = sum(c["net_cents"] for c in out)
    return {"month": month or "all", "total_net_dollars": round(total / 100.0, 2),
            "reimbursable_dollars": round(reimb / 100.0, 2), "personal_net_dollars": round((total - reimb) / 100.0, 2),
            "categories": out,
            "note": "net = purchases minus refunds, plus loan payments, fees and interest; transfers and card payments excluded"}


def _find_answer(obj, depth=0):
    """Find (choice, confidence) inside whatever shape a workflow map hands back for one decision node."""
    if depth > 6:
        return None
    if isinstance(obj, str):
        try:
            return _find_answer(json.loads(obj), depth + 1)
        except ValueError:
            return None
    if isinstance(obj, dict):
        cat = obj.get("category")
        if isinstance(cat, dict) and "choice" in cat:
            return cat.get("choice"), cat.get("confidence")
        if "choice" in obj and ("confidence" in obj or len(obj) <= 3):
            return obj.get("choice"), obj.get("confidence")
        for v in obj.values():
            found = _find_answer(v, depth + 1)
            if found:
                return found
    if isinstance(obj, list) and len(obj) == 1:
        return _find_answer(obj[0], depth + 1)
    return None


def _unwrap_list(decisions, n=None):
    """A workflow map hands back an object; find the per-item list inside it (known keys, any list of the
    expected length, or items keyed '0', '1', ...)."""
    if isinstance(decisions, str):
        decisions = json.loads(decisions)
    if isinstance(decisions, dict):
        for k in ("results", "items", "output", "outputs", "iterations", "values"):
            if isinstance(decisions.get(k), list):
                return decisions[k]
        lists = [v for v in decisions.values() if isinstance(v, list)]
        if n is not None:
            lists = [v for v in lists if len(v) == n] or lists
        if len(lists) == 1:
            return lists[0]
        if decisions and all(str(k).isdigit() for k in decisions):
            return [decisions[k] for k in sorted(decisions, key=int)]
        if not decisions:
            return []
    return decisions


def apply_decisions(con, project_dir, merchants, decisions, min_confidence=0.8):
    """Save decision-model answers for merchants. Position i of decisions answers merchants[i]. Answers below
    min_confidence, outside the category list, or 'Unsure' are NOT saved and come back for review."""
    cats = categories(project_dir)
    if isinstance(merchants, str):
        merchants = json.loads(merchants)
    decisions = _unwrap_list(decisions, len(merchants))
    if not merchants:  # nothing was unclassified, so the map step may hand back nothing at all
        return {"merchants_in": 0, "saved": 0, "saved_examples": [], "needs_review": [], "skipped_unknown_merchant": [],
                "answers_without_confidence": 0, "min_confidence": min_confidence, "coverage": _coverage(con)}
    if not isinstance(decisions, list) or len(decisions) != len(merchants):
        raise ValueError("expected one decision per merchant (merchants=%d, decisions=%s). First decision shape: %s" % (
            len(merchants), len(decisions) if isinstance(decisions, list) else type(decisions).__name__,
            json.dumps(decisions[0] if isinstance(decisions, list) and decisions else decisions, default=str)[:600]))
    saved, review, skipped, no_conf = [], [], [], 0
    for m, d in zip(merchants, decisions):
        ans = _find_answer(d)
        if not ans:
            review.append({"merchant": m, "suggested": None, "confidence": None, "why": "could not read the model's answer"})
            continue
        choice, conf = ans
        if conf is None:
            no_conf += 1
        key = _merchant_key(con, m)
        if key is None:
            skipped.append(m)
        elif choice not in cats or cats[choice]["group"] != "spend":
            review.append({"merchant": key, "suggested": choice, "confidence": conf, "why": "model unsure or answer not a spend category"})
            _save_suggestion(con, key, choice, conf)
        elif conf is not None and float(conf) < min_confidence:
            review.append({"merchant": key, "suggested": choice, "confidence": conf, "why": "below confidence %.2f" % min_confidence})
            _save_suggestion(con, key, choice, conf)
        else:
            _save_map(con, key, choice, "llm")
            saved.append({"merchant": key, "category": choice, "confidence": conf})
    res = apply(con, project_dir)
    return {"merchants_in": len(merchants), "saved": len(saved), "saved_examples": saved[:15], "needs_review": review,
            "skipped_unknown_merchant": skipped, "answers_without_confidence": no_conf, "min_confidence": min_confidence,
            "coverage": res["coverage"]}
