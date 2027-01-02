"""Changes a person makes in the app: saved merchants, one-off categories, rules, names, categories and people.

Each function changes one thing, re-applies the categories where that matters, and returns what `undo` needs to put the
previous state back."""
import datetime as dt
import re

from . import categorize, config

SORTABLE_TYPES = ("purchase", "refund")
PEOPLE = ("me", "partner")


def _spend_category(project_dir, name):
    cats = categorize.categories(project_dir)
    if name not in cats or cats[name]["group"] != "spend":
        raise ValueError("unknown spending category %r" % name)
    return cats


def _known(con, merchants):
    if not merchants or not all(isinstance(m, str) for m in merchants):
        raise ValueError("name at least one merchant")
    for m in merchants:
        if not con.execute("SELECT 1 FROM transactions WHERE merchant_norm=? LIMIT 1", (m,)).fetchone():
            raise ValueError("no transactions have the merchant %r" % m)


def _saved(con, merchants):
    saved = {}
    for m in merchants:
        r = con.execute("SELECT category, origin, created_at FROM merchant_map WHERE merchant_norm=?", (m,)).fetchone()
        saved[m] = list(r) if r else None
    return saved


def set_merchants(con, project_dir, merchants, category):
    """Remember a category for these merchants: all their past and future purchases."""
    _spend_category(project_dir, category)
    _known(con, merchants)
    before = _saved(con, merchants)
    now = dt.datetime.now().isoformat(timespec="seconds")
    with con:
        con.executemany("INSERT OR REPLACE INTO merchant_map(merchant_norm, category, origin, created_at) VALUES (?,?,'user',?)",
                        [(m, category, now) for m in merchants])
    categorize.apply(con, project_dir)
    return {"undo": {"merchants": before}}


def forget_merchants(con, project_dir, merchants):
    """Remove the saved answer, so that the rules decide again."""
    _known(con, merchants)
    before = _saved(con, merchants)
    with con:
        con.executemany("DELETE FROM merchant_map WHERE merchant_norm=?", [(m,) for m in merchants])
    categorize.apply(con, project_dir)
    return {"undo": {"merchants": before}}


def _rows(con, ids):
    ids = sorted({int(i) for i in ids})
    if not ids:
        raise ValueError("name at least one transaction")
    rows = [con.execute("SELECT id, txn_type, category, category_source, confidence, beneficiary FROM transactions WHERE id=?", (i,)).fetchone() for i in ids]
    if None in rows:
        raise ValueError("a transaction no longer exists; reload the page")
    if any(r["txn_type"] not in SORTABLE_TYPES for r in rows):
        raise ValueError("only purchases and refunds can be sorted")
    return rows


def set_transactions(con, project_dir, ids, category):
    """Set the category of single transactions, which nothing overwrites later. An empty category hands them back to the
    saved merchants and rules."""
    cats = _spend_category(project_dir, category) if category else None
    before = [[r["id"], r["category"], r["category_source"], r["confidence"], r["beneficiary"]] for r in _rows(con, ids)]
    with con:
        for r in before:
            if category:
                con.execute("UPDATE transactions SET category=?, category_source='manual', confidence=1.0, beneficiary=? WHERE id=?",
                            (category, categorize._beneficiary(cats, category), r[0]))
            else:
                con.execute("UPDATE transactions SET category=NULL, category_source=NULL, confidence=NULL, beneficiary='personal' WHERE id=?", (r[0],))
    if not category:
        categorize.apply(con, project_dir)
    return {"undo": {"transactions": before}}


def set_unsorted_once(con, project_dir, merchant, category):
    """Sort what is waiting from this merchant without remembering the merchant."""
    ids = [r["id"] for r in con.execute("SELECT id FROM transactions WHERE merchant_norm=? AND category IS NULL AND txn_type IN ('purchase','refund')", (merchant,))]
    return set_transactions(con, project_dir, ids, category)


def undo(con, project_dir, state):
    """Put back what one of the functions above changed."""
    merchants, rows, rule = state.get("merchants") or {}, state.get("transactions") or [], state.get("rule")
    cats = categorize.categories(project_dir)
    if any(v and v[0] not in cats for v in merchants.values()) or any(r[1] and r[1] not in cats for r in rows):
        raise ValueError("that category no longer exists")
    with con:
        for m, v in merchants.items():
            con.execute("DELETE FROM merchant_map WHERE merchant_norm=?", (m,))
            if v:
                con.execute("INSERT INTO merchant_map(merchant_norm, category, origin, created_at) VALUES (?,?,?,?)", [m] + list(v))
        for i, category, source, confidence, beneficiary in rows:
            con.execute("UPDATE transactions SET category=?, category_source=?, confidence=?, beneficiary=? WHERE id=?",
                        (category, source, confidence, beneficiary, i))
    if rule:
        cfg = _rules(project_dir)
        cfg["rules"].insert(int(rule["index"]), dict(rule["entry"]))
        config.save(project_dir, "rules", cfg)
    categorize.apply(con, project_dir)
    return {}


def _rules(project_dir):
    cfg = dict(config.load(project_dir, "rules"))
    cfg["rules"] = [dict(r) for r in cfg.get("rules", [])]
    return cfg


def add_contains_rule(con, project_dir, text, category):
    """A rule for every merchant whose name contains this text, ahead of the existing rules."""
    _spend_category(project_dir, category)
    text = " ".join(str(text).upper().split())
    if len(text) < 2:
        raise ValueError("type at least two characters")
    categorize.add_rule(con, project_dir, re.escape(text).replace(r"\ ", " "), category)
    return {}


def change_rule(con, project_dir, action, index, match):
    """Move a rule up one place or to the top, or remove it. `match` guards against a list that changed meanwhile."""
    cfg = _rules(project_dir)
    rules = cfg["rules"]
    if not 0 <= index < len(rules) or rules[index].get("match") != match:
        raise ValueError("the rules changed meanwhile; reload the page")
    entry = rules.pop(index)
    if action in ("up", "top"):
        rules.insert(max(0, index - 1) if action == "up" else 0, entry)
    elif action != "remove":
        raise ValueError("unknown action %r" % action)
    config.save(project_dir, "rules", cfg)
    categorize.apply(con, project_dir)
    return {"undo": {"rule": {"index": index, "entry": entry}}} if action == "remove" else {}


def rename_merchants(project_dir, merchants, name):
    """Show these exact merchants under another name, here and in the reports. An empty name goes back to the usual one."""
    if not merchants or not all(isinstance(m, str) for m in merchants):
        raise ValueError("name at least one merchant")
    name = " ".join(str(name).split())[:60]
    exact = ["^%s$" % re.escape(m) for m in merchants]
    cfg = dict(config.load(project_dir, "brands"))
    brands = [b for b in cfg.get("brands", []) if b.get("match") not in exact]
    cfg["brands"] = ([{"match": x, "name": name} for x in exact] if name else []) + brands
    config.save(project_dir, "brands", cfg)
    return {}


def set_bill(project_dir, category, bill):
    cats = [dict(c) for c in config.load(project_dir, "categories")]
    for c in cats:
        if c["name"] == category and c["group"] == "spend":
            c["bill"] = bool(bill)
            config.save(project_dir, "categories", cats)
            return {}
    raise ValueError("unknown spending category %r" % category)


def set_label(project_dir, person, label):
    label = " ".join(str(label).split())[:30]
    if person not in PEOPLE or not label:
        raise ValueError("type a name")
    cfg = dict(config.load(project_dir, "owners"))
    cfg["labels"] = dict(cfg.get("labels", {}), **{person: label})
    config.save(project_dir, "owners", cfg)
    return {}


def set_owner(con, project_dir, account, last4, person):
    """Who uses an account, or one card on it. Applies to what is loaded and to later statements."""
    if person not in PEOPLE:
        raise ValueError("person must be me or partner")
    if not con.execute("SELECT 1 FROM transactions WHERE account_id=? AND card_last4 IS ?", (account, last4 or None)).fetchone():
        raise ValueError("no transactions on that card or account")
    cfg = dict(config.load(project_dir, "owners"))
    key, value = ("card_last4", last4) if last4 else ("account_default", account)
    cfg[key] = dict(cfg.get(key, {}), **{value: person})
    config.save(project_dir, "owners", cfg)
    cards = cfg.get("card_last4", {})
    with con:
        for r in con.execute("SELECT DISTINCT card_last4 FROM transactions WHERE account_id=?", (account,)).fetchall():
            if r[0] == (last4 or None) or (not last4 and r[0] not in cards):
                con.execute("UPDATE transactions SET paid_by=? WHERE account_id=? AND card_last4 IS ?", (person, account, r[0]))
    return {}
