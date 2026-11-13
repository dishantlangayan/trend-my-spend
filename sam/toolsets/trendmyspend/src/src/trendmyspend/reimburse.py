"""Reimbursable business expenses. Nothing is tagged silently: the person picks the rows, this module records them.

Per transaction: reimbursement_status (none | claimable | claimed | reimbursed | written_off) and a claim_label (the trip).
Reimbursements arrive inside the payroll deposit, so a reimbursement is recorded as an amount linked to that deposit
and to the claim. Income reports show the deposit minus what is linked to it. A written-off remainder counts as
personal spend. Amounts are integer cents, debit-positive (a refund inside a claim is negative)."""
import datetime as dt

TAGGABLE_TYPES = ("purchase", "refund", "fee")
TAG_STATUSES = ("claimable", "claimed", "written_off", "none")
AGING_DAYS = 60


def _date(value, name):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("%s must be a date formatted YYYY-MM-DD, got %r" % (name, value))


def _dollars(cents):
    return round(cents / 100.0, 2)


def _claim_rows(con, label):
    return con.execute("SELECT id, txn_date, amount_cents, reimbursement_status FROM transactions WHERE claim_label=? ORDER BY txn_date, id", (label,)).fetchall()


def claim_summary(con, label):
    rows = _claim_rows(con, label)
    if not rows:
        raise ValueError("no transactions carry the claim label %r" % label)
    live = [r for r in rows if r["reimbursement_status"] != "written_off"]
    net = sum(r["amount_cents"] for r in live)
    written_off = sum(r["amount_cents"] for r in rows if r["reimbursement_status"] == "written_off")
    reimbursed = con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM reimbursements WHERE claim_label=?", (label,)).fetchone()[0]
    statuses = {}
    for r in rows:
        statuses[r["reimbursement_status"]] = statuses.get(r["reimbursement_status"], 0) + 1
    outstanding = max(net - reimbursed, 0)
    return {"claim_label": label, "transactions": len(rows), "status_counts": statuses,
            "claim_net_cents": net, "claim_net_dollars": _dollars(net),
            "reimbursed_cents": reimbursed, "reimbursed_dollars": _dollars(reimbursed),
            "outstanding_cents": outstanding, "outstanding_dollars": _dollars(outstanding),
            "written_off_cents": written_off, "written_off_dollars": _dollars(written_off),
            "first_date": rows[0]["txn_date"], "last_date": rows[-1]["txn_date"]}


def candidates(con, start, end, categories=None, min_dollars=0.0, include_tagged=False):
    s, e = _date(start, "start_date"), _date(end, "end_date")
    if e < s:
        raise ValueError("end_date is before start_date")
    sql = ("SELECT id, txn_date, account_id, card_last4, paid_by, merchant_norm, description_raw, amount_cents, category,"
           " reimbursement_status, claim_label FROM transactions WHERE txn_type IN ('purchase','refund') AND txn_date BETWEEN ? AND ?"
           " AND ABS(amount_cents) >= ?")
    args = [s.isoformat(), e.isoformat(), int(round(float(min_dollars) * 100))]
    if categories:
        sql += " AND category IN (%s)" % ",".join("?" * len(categories))
        args += list(categories)
    if not include_tagged:
        sql += " AND reimbursement_status='none'"
    rows = [dict(r) for r in con.execute(sql + " ORDER BY txn_date, id", args)]
    for r in rows:
        r["amount_dollars"] = _dollars(r["amount_cents"])
    def cell(v):
        return str(v if v is not None else "").replace("|", "/").replace("\n", " ").strip()
    lines = ["| id | Date | Merchant | $ | Category | Who | Account |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %d | %s | %s | %s | %s | %s | %s |" % (r["id"], r["txn_date"], cell(r["merchant_norm"]), "{:,.2f}".format(r["amount_dollars"]),
                                                             cell(r["category"]), cell(r["paid_by"]), cell(r["account_id"])))
    net = _dollars(sum(r["amount_cents"] for r in rows))
    lines.append("| | | **Total** | **%s** | | | |" % "{:,.2f}".format(net))
    slim = [{"id": r["id"], "date": r["txn_date"], "merchant": r["merchant_norm"], "amount_dollars": r["amount_dollars"],
             "category": r["category"], "who": r["paid_by"], "account": r["account_id"], "status": r["reimbursement_status"],
             "claim_label": r["claim_label"]} for r in rows]
    return {"start_date": s.isoformat(), "end_date": e.isoformat(), "count": len(rows), "net_dollars": net, "transactions": slim,
            "markdown_table": "\n".join(lines),
            "note": "Nothing is tagged yet. Show markdown_table to the person exactly as it is, say which rows look personal, and tag only the ids they confirm."}


def tag(con, ids, label, status="claimable"):
    if status not in TAG_STATUSES:
        raise ValueError("status must be one of: %s" % ", ".join(TAG_STATUSES))
    if status != "none" and not (label or "").strip():
        raise ValueError("a claim label is required (for example '2026-10 Toronto trip')")
    ids = sorted({int(i) for i in ids})
    if not ids or len(ids) > 500:
        raise ValueError("give between 1 and 500 transaction ids")
    label = (label or "").strip()
    found = {r["id"]: r for r in con.execute(
        "SELECT id, txn_type, reimbursement_status, claim_label FROM transactions WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)}
    ok_ids, rejected = [], []
    for i in ids:
        r = found.get(i)
        if r is None:
            rejected.append({"id": i, "why": "no such transaction"})
        elif r["txn_type"] not in TAGGABLE_TYPES:
            rejected.append({"id": i, "why": "type %s is not spending (only purchases, refunds and fees can be reimbursable)" % r["txn_type"]})
        elif r["reimbursement_status"] == "reimbursed":
            rejected.append({"id": i, "why": "already reimbursed; it cannot be changed"})
        else:
            ok_ids.append(i)
    with con:
        for i in ok_ids:
            if status == "none":
                con.execute("UPDATE transactions SET reimbursement_status='none', claim_label=NULL WHERE id=?", (i,))
            else:
                con.execute("UPDATE transactions SET reimbursement_status=?, claim_label=? WHERE id=?", (status, label, i))
    out = {"status": status, "changed": len(ok_ids), "rejected": rejected}
    if status != "none" and ok_ids:
        out["claim"] = claim_summary(con, label)
    return out


def update_claim_status(con, label, status):
    if status not in ("claimable", "claimed", "written_off"):
        raise ValueError("status must be claimable, claimed or written_off (reimbursed is set by recording a reimbursement)")
    rows = _claim_rows(con, label)
    if not rows:
        raise ValueError("no transactions carry the claim label %r" % label)
    with con:
        n = con.execute("UPDATE transactions SET reimbursement_status=? WHERE claim_label=? AND reimbursement_status!='reimbursed'", (status, label)).rowcount
    return {"changed": n, "left_alone_already_reimbursed": len(rows) - n, "claim": claim_summary(con, label)}


def deposits(con, start, end):
    s, e = _date(start, "start_date"), _date(end, "end_date")
    out = []
    for r in con.execute("SELECT id, txn_date, account_id, merchant_norm, amount_cents FROM transactions WHERE txn_type='income' AND amount_cents<0"
                         " AND txn_date BETWEEN ? AND ? ORDER BY txn_date, id", (s.isoformat(), e.isoformat())):
        linked = con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM reimbursements WHERE deposit_txn_id=?", (r["id"],)).fetchone()[0]
        dep = -r["amount_cents"]
        out.append({"deposit_id": r["id"], "date": r["txn_date"], "account": r["account_id"], "merchant": r["merchant_norm"],
                    "deposit_dollars": _dollars(dep), "reimbursement_linked_dollars": _dollars(linked),
                    "income_after_reimbursement_dollars": _dollars(dep - linked), "linkable_dollars": _dollars(dep - linked)})
    return {"count": len(out), "deposits": out}


def record(con, label, deposit_id, amount_cents=None, note=""):
    summ = claim_summary(con, label)
    dep = con.execute("SELECT id, txn_type, amount_cents, txn_date FROM transactions WHERE id=?", (int(deposit_id),)).fetchone()
    if dep is None or dep["txn_type"] != "income" or dep["amount_cents"] >= 0:
        raise ValueError("transaction %s is not an income deposit; use list_deposits to find the payroll deposit" % deposit_id)
    if summ["claim_net_cents"] <= 0:
        raise ValueError("claim %r has no net spending to reimburse" % label)
    amount = summ["outstanding_cents"] if amount_cents is None else int(amount_cents)
    if amount <= 0:
        raise ValueError("nothing outstanding on claim %r (or the amount is not positive)" % label)
    linked = con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM reimbursements WHERE deposit_txn_id=?", (dep["id"],)).fetchone()[0]
    if amount > -dep["amount_cents"] - linked:
        raise ValueError("deposit %s only has $%.2f left to link (deposit $%.2f, already linked $%.2f)" % (
            dep["id"], (-dep["amount_cents"] - linked) / 100.0, -dep["amount_cents"] / 100.0, linked / 100.0))
    with con:
        con.execute("INSERT INTO reimbursements(claim_label, deposit_txn_id, amount_cents, recorded_at, note) VALUES (?,?,?,?,?)",
                    (label, dep["id"], amount, dt.datetime.now().isoformat(timespec="seconds"), note))
        total = con.execute("SELECT SUM(amount_cents) FROM reimbursements WHERE claim_label=?", (label,)).fetchone()[0]
        full = total >= summ["claim_net_cents"]
        if full:
            con.execute("UPDATE transactions SET reimbursement_status='reimbursed' WHERE claim_label=? AND reimbursement_status IN ('claimable','claimed')", (label,))
    out = {"recorded_dollars": _dollars(amount), "deposit_id": dep["id"], "claim_fully_reimbursed": full, "claim": claim_summary(con, label)}
    if total > summ["claim_net_cents"]:
        out["warning"] = "reimbursed $%.2f more than the claim's net spending" % ((total - summ["claim_net_cents"]) / 100.0)
    return out


def report(con, as_of=None):
    today = _date(as_of, "as_of") if as_of else dt.date.today()
    labels = [r[0] for r in con.execute("SELECT DISTINCT claim_label FROM transactions WHERE claim_label IS NOT NULL ORDER BY 1")]
    claims, awaiting, overdue = [], 0, 0
    for lb in labels:
        c = claim_summary(con, lb)
        open_dates = [r["txn_date"] for r in _claim_rows(con, lb) if r["reimbursement_status"] in ("claimable", "claimed")]
        c["age_days"] = (today - dt.date.fromisoformat(min(open_dates))).days if open_dates and c["outstanding_cents"] > 0 else None
        c["overdue"] = bool(c["age_days"] is not None and c["age_days"] > AGING_DAYS)
        awaiting += c["outstanding_cents"] if open_dates else 0
        overdue += c["overdue"]
        claims.append(c)
    tot = lambda k: sum(c[k] for c in claims)
    return {"as_of": today.isoformat(), "claims": claims,
            "totals": {"claim_net_dollars": _dollars(tot("claim_net_cents")), "reimbursed_dollars": _dollars(tot("reimbursed_cents")),
                       "awaiting_dollars": _dollars(awaiting), "written_off_dollars": _dollars(tot("written_off_cents")),
                       "claims_overdue": overdue, "overdue_after_days": AGING_DAYS},
            "note": "Awaiting = tagged spending not yet reimbursed. Written-off amounts count as personal spend. Overdue is measured from the oldest open transaction date."}
