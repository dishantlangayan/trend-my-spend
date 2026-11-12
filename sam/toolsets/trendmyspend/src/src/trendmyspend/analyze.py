"""Read-only questions about spending, for the analyst agent. Everything here only reads the database.
Amounts come back in dollars (net of refunds unless a field says otherwise); months are by transaction date."""
import datetime as dt

from . import db
from .report import SPEND_TYPES, _brand_fn

GROUPS = ("category", "month", "merchant", "brand", "who", "account", "type", "none")


def _bounds(start, end):
    """Accept YYYY-MM-DD or YYYY-MM (a whole month) for either end. Returns ISO dates or None."""
    def one(v, is_end):
        if not v:
            return None
        v = v.strip()
        if len(v) == 7:
            first, last = db._month_bounds(v)
            return (last if is_end else first).isoformat()
        return dt.date.fromisoformat(v).isoformat()
    try:
        a, b = one(start, False), one(end, True)
    except ValueError:
        raise ValueError("dates must be YYYY-MM-DD or YYYY-MM, got start=%r end=%r" % (start, end))
    if a and b and a > b:
        raise ValueError("start %s is after end %s" % (a, b))
    return a, b


def _where(start, end, who, costs, category, merchant_contains, include_reimbursable, kind):
    types = ("income",) if kind == "income" else SPEND_TYPES
    sql, args = ["t.txn_type IN (%s)" % ",".join("?" * len(types))], list(types)
    a, b = _bounds(start, end)
    if a:
        sql.append("t.txn_date >= ?"); args.append(a)
    if b:
        sql.append("t.txn_date <= ?"); args.append(b)
    if who in ("me", "partner"):
        sql.append("t.paid_by = ?"); args.append(who)
    elif who not in ("", "both", None):
        raise ValueError("who must be me, partner or both")
    if kind != "income":
        if costs in ("personal", "household"):
            sql.append("t.beneficiary = ?"); args.append(costs)
        elif costs not in ("", "both", None):
            raise ValueError("costs must be personal, household or both")
        if not include_reimbursable:  # same default as the reports: business-trip claims are left out
            sql.append("COALESCE(t.reimbursement_status,'none') NOT IN ('claimable','claimed','reimbursed')")
    if category:
        sql.append("LOWER(t.category) = LOWER(?)"); args.append(category)
    if merchant_contains:
        sql.append("LOWER(t.merchant_norm) LIKE ?"); args.append("%" + merchant_contains.lower() + "%")
    return " AND ".join(sql), args, (a, b)


def _warnings(con, a, b, today):
    """Statement gaps inside the asked period, so an answer never hides that its data is partial."""
    rng = con.execute("SELECT MIN(txn_date), MAX(txn_date) FROM transactions").fetchone()
    if not rng[0]:
        return ["No transactions are loaded yet."]
    lo, hi = a or rng[0], min(b or today.isoformat(), today.isoformat())
    out, y, m = [], int(lo[:4]), int(lo[5:7])
    while (y, m) <= (int(hi[:4]), int(hi[5:7])):
        ym = "%04d-%02d" % (y, m)
        bad = [x["account"] + " (missing " + ", ".join(g[0] if g[0] == g[1] else "%s to %s" % (g[0], g[1]) for g in x["gaps"]) + ")"
               for x in db.coverage(con, ym, today)["accounts"] if x["gaps"]]
        if bad:
            out.append("%s: %s" % (ym, "; ".join(bad)))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if out:
        out.insert(0, "Some statements are missing in this period, so totals below are understated for the accounts listed.")
    return out


def _dollars(c):
    return round(c / 100.0, 2)


def spend_query(con, project_dir, group_by="category", start="", end="", who="both", costs="both", category="",
                merchant_contains="", include_reimbursable=False, kind="spend", limit=25, today=None):
    if group_by not in GROUPS:
        raise ValueError("group_by must be one of %s" % ", ".join(GROUPS))
    if kind not in ("spend", "income"):
        raise ValueError("kind must be spend or income")
    today = today or dt.date.today()
    limit = max(1, min(int(limit), 200))
    where, args, (a, b) = _where(start, end, who, costs, category, merchant_contains, include_reimbursable, kind)
    rows = con.execute("SELECT t.txn_date d, t.merchant_norm m, t.category c, t.amount_cents a, t.paid_by p, t.txn_type t, t.account_id acct"
                       " FROM transactions t WHERE " + where, args).fetchall()
    brand = _brand_fn(project_dir)
    sign = -1 if kind == "income" else 1  # income deposits are stored negative (debit-positive)

    def key(r):
        if group_by == "category": return r["c"] or "Uncategorized"
        if group_by == "month": return r["d"][:7]
        if group_by == "merchant": return r["m"]
        if group_by == "brand": return brand(r["m"]) or r["m"]
        if group_by == "who": return r["p"]
        if group_by == "account": return r["acct"]
        if group_by == "type": return r["t"]
        return "all"
    groups = {}
    for r in rows:
        g = groups.setdefault(key(r), {"net": 0, "buy": 0, "ref": 0, "n": 0})
        v = sign * r["a"]
        g["net"] += v; g["n"] += 1
        if v >= 0: g["buy"] += v
        else: g["ref"] += -v
    ordered = sorted(groups.items(), key=(lambda kv: kv[0]) if group_by == "month" else (lambda kv: -kv[1]["net"]))
    total = sum(g["net"] for g in groups.values())
    shown = [{"key": k, "net_dollars": _dollars(g["net"]), "purchases_dollars": _dollars(g["buy"]), "refunds_dollars": _dollars(g["ref"]),
              "transactions": g["n"], "share_pct": round(100.0 * g["net"] / total, 1) if total > 0 and g["net"] > 0 else None}
             for k, g in ordered[:limit]]
    return {"kind": kind, "group_by": group_by, "period": {"start": a, "end": b},
            "filters": {"who": who or "both", "costs": costs or "both", "category": category or None, "merchant_contains": merchant_contains or None,
                        "reimbursable_business_expenses": "included" if include_reimbursable else "left out"},
            "total_net_dollars": _dollars(total), "transactions": len(rows), "groups_total": len(groups), "groups": shown,
            "note": "Refunds are netted against purchases; amounts are Canadian dollars." if kind == "spend" else "Income is deposits as received.",
            "data_warnings": _warnings(con, a, b, today)}


def find_transactions(con, start="", end="", who="both", costs="both", category="", merchant_contains="", include_reimbursable=True,
                      kind="spend", sort="date", limit=25):
    if sort not in ("date", "amount"):
        raise ValueError("sort must be date or amount")
    limit = max(1, min(int(limit), 100))
    where, args, (a, b) = _where(start, end, who, costs, category, merchant_contains, include_reimbursable, kind)
    order = "ABS(t.amount_cents) DESC" if sort == "amount" else "t.txn_date DESC, t.id DESC"
    n = con.execute("SELECT COUNT(*) FROM transactions t WHERE " + where, args).fetchone()[0]
    rows = con.execute("SELECT t.txn_date, t.merchant_norm, t.amount_cents, t.category, t.txn_type, t.paid_by, t.beneficiary, t.account_id,"
                       " t.reimbursement_status, t.claim_label FROM transactions t WHERE " + where + " ORDER BY " + order + " LIMIT ?", args + [limit]).fetchall()
    return {"matched": n, "shown": len(rows), "sort": sort,
            "transactions": [{"date": r["txn_date"], "merchant": r["merchant_norm"], "amount_dollars": _dollars(r["amount_cents"]),
                              "category": r["category"], "type": r["txn_type"], "who": r["paid_by"], "costs": r["beneficiary"],
                              "account": r["account_id"], "reimbursement": r["reimbursement_status"], "claim": r["claim_label"]} for r in rows],
            "note": "Debits are positive; refunds and deposits are negative."}
