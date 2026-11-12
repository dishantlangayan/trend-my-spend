"""Self-contained HTML reports. Python gathers the facts; the page itself draws the charts in the browser, so the
Me / Partner / Both filter recalculates everything in place without any server. No external scripts, fonts or images."""
import datetime as dt
import json
import os
import re

from . import config, db, reimburse
from .report_html import MONTHLY_TEMPLATE
from .report_year_html import YEARLY_TEMPLATE

SPEND_TYPES = ("purchase", "refund", "loan_payment", "fee", "interest")


def _month_add(first, delta):
    y, m = first.year, first.month + delta
    while m < 1:
        y, m = y - 1, m + 12
    while m > 12:
        y, m = y + 1, m - 12
    return dt.date(y, m, 1)


def _check_month(month):
    try:
        dt.datetime.strptime(month, "%Y-%m")
    except (TypeError, ValueError):
        raise ValueError("month must be formatted YYYY-MM, got %r" % (month,))


def latest_month(con, today):
    """The month to report on when none is named: the latest finished month that has transactions, else the latest month with any."""
    rows = [r[0] for r in con.execute("SELECT DISTINCT substr(txn_date,1,7) FROM transactions WHERE txn_type IN (%s) ORDER BY 1 DESC" % ",".join("?" * (len(SPEND_TYPES) + 1)),
                                      SPEND_TYPES + ("income",))]
    if not rows:
        raise ValueError("no transactions are loaded yet, so there is no month to report on")
    for m in rows:
        if db._month_bounds(m)[1] <= today:
            return m
    return rows[0]


def _brand_fn(project_dir):
    rules = []
    for b in config.load(project_dir, "brands").get("brands", []):
        try:
            rules.append((re.compile(b["match"], re.I), b["name"]))
        except (re.error, KeyError):
            continue

    def brand(merchant):
        for rx, name in rules:
            if rx.search(merchant):
                return name
        return None
    return brand


def monthly_data(con, project_dir, month, today):
    first, last = db._month_bounds(month)
    months = [_month_add(first, d).strftime("%Y-%m") for d in (-3, -2, -1, 0)]
    start = _month_add(first, -3)
    types = SPEND_TYPES + ("income",)
    rows = [dict(r) for r in con.execute(
        "SELECT t.txn_date d, t.merchant_norm m, t.category c, t.amount_cents a, t.paid_by p, t.beneficiary b, t.txn_type t,"
        " t.reimbursement_status r, t.claim_label l, t.account_id acct,"
        " COALESCE((SELECT SUM(amount_cents) FROM reimbursements WHERE deposit_txn_id=t.id),0) lk"
        " FROM transactions t WHERE t.txn_date BETWEEN ? AND ? AND t.txn_type IN (%s) ORDER BY t.txn_date, t.id" % ",".join("?" * len(types)),
        [start.isoformat(), last.isoformat()] + list(types))]
    brand = _brand_fn(project_dir)
    for r in rows:
        r["g"] = brand(r["m"])
    coverage = {m: db.coverage(con, m, today) for m in months}
    rep = reimburse.report(con, min(today, last).isoformat())
    claims = [c for c in rep["claims"] if c["outstanding_cents"] > 0 or (c["first_date"] <= last.isoformat() and c["last_date"] >= first.isoformat())]
    uncategorized = con.execute("SELECT COUNT(*) FROM transactions WHERE txn_type IN ('purchase','refund') AND category IS NULL AND txn_date BETWEEN ? AND ?",
                                (first.isoformat(), last.isoformat())).fetchone()[0]
    future = con.execute("SELECT COUNT(*) FROM transactions WHERE txn_date > ? AND txn_date BETWEEN ? AND ?", (today.isoformat(), first.isoformat(), last.isoformat())).fetchone()[0]
    review = [dict(r) for r in con.execute(
        "SELECT review_reason reason, COUNT(*) n FROM transactions WHERE needs_review=1 AND txn_date BETWEEN ? AND ? GROUP BY 1 ORDER BY n DESC",
        (first.isoformat(), last.isoformat()))]
    labels = {"me": "Me", "partner": "Partner"}
    labels.update(config.load(project_dir, "owners").get("labels", {}))
    return {"kind": "monthly", "month": month, "months": months, "month_over": last <= today, "today": today.isoformat(),
            "generated_at": dt.datetime.now().isoformat(timespec="minutes"), "owners": labels, "rows": rows,
            "coverage": coverage, "claims": claims, "claims_totals": rep["totals"], "claims_as_of": rep["as_of"],
            "quality": {"uncategorized": uncategorized, "future_dated": future, "needs_review": review}}


def _embed(data):
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return blob


def write_monthly(con, project_dir, month="", today=None, out_dir=""):
    today = today or dt.date.today()
    month = month or latest_month(con, today)
    _check_month(month)
    data = monthly_data(con, project_dir, month, today)
    html = MONTHLY_TEMPLATE.replace("/*__DATA__*/null", _embed(data), 1).replace("__TITLE__", "Spend report " + month)
    folder = out_dir or os.path.join(project_dir, "reports")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "monthly-%s.html" % month)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    gaps = [{"account": a["account"], "gaps": a["gaps"]} for a in data["coverage"][month]["accounts"] if a["gaps"]]
    return {"path": path, "month": month, "bytes": len(html.encode("utf-8")), "transactions_embedded": len(data["rows"]),
            "month_complete": data["coverage"][month]["complete"] and data["month_over"], "accounts_with_gaps": gaps,
            "uncategorized_rows": data["quality"]["uncategorized"], "future_dated_rows": data["quality"]["future_dated"],
            "open_in_browser": "file://" + path}


def yearly_data(con, project_dir, year, today):
    last_m = 12 if year < today.year else today.month
    months = ["%04d-%02d" % (year, m) for m in range(1, last_m + 1)]
    first = dt.date(year, 1, 1)
    last = db._month_bounds(months[-1])[1]
    types = SPEND_TYPES + ("income",)
    rows = [dict(r) for r in con.execute(
        "SELECT t.txn_date d, t.merchant_norm m, t.category c, t.amount_cents a, t.paid_by p, t.beneficiary b, t.txn_type t,"
        " t.reimbursement_status r, t.claim_label l, t.account_id acct,"
        " COALESCE((SELECT SUM(amount_cents) FROM reimbursements WHERE deposit_txn_id=t.id),0) lk"
        " FROM transactions t WHERE t.txn_date BETWEEN ? AND ? AND t.txn_type IN (%s) ORDER BY t.txn_date, t.id" % ",".join("?" * len(types)),
        [first.isoformat(), last.isoformat()] + list(types))]
    brand = _brand_fn(project_dir)
    for r in rows:
        r["g"] = brand(r["m"])
    coverage = {m: db.coverage(con, m, today) for m in months}
    rep = reimburse.report(con, min(today, last).isoformat())
    claims = [c for c in rep["claims"] if c["outstanding_cents"] > 0 or (c["first_date"] <= last.isoformat() and c["last_date"] >= first.isoformat())]
    rng = (first.isoformat(), last.isoformat())
    uncategorized = con.execute("SELECT COUNT(*) FROM transactions WHERE txn_type IN ('purchase','refund') AND category IS NULL AND txn_date BETWEEN ? AND ?", rng).fetchone()[0]
    future = con.execute("SELECT COUNT(*) FROM transactions WHERE txn_date > ? AND txn_date BETWEEN ? AND ?", (today.isoformat(),) + rng).fetchone()[0]
    review = [dict(r) for r in con.execute(
        "SELECT review_reason reason, COUNT(*) n FROM transactions WHERE needs_review=1 AND txn_date BETWEEN ? AND ? GROUP BY 1 ORDER BY n DESC", rng)]
    labels = {"me": "Me", "partner": "Partner"}
    labels.update(config.load(project_dir, "owners").get("labels", {}))
    return {"kind": "yearly", "year": year, "month": months[-1], "months": months, "month_over": last <= today, "today": today.isoformat(),
            "generated_at": dt.datetime.now().isoformat(timespec="minutes"), "owners": labels, "rows": rows,
            "coverage": coverage, "claims": claims, "claims_totals": rep["totals"], "claims_as_of": rep["as_of"],
            "quality": {"uncategorized": uncategorized, "future_dated": future, "needs_review": review}}


def write_yearly(con, project_dir, year=0, today=None, out_dir=""):
    today = today or dt.date.today()
    year = year or int(latest_month(con, today)[:4])
    try:
        year = int(year)
    except (TypeError, ValueError):
        raise ValueError("year must be a four-digit year such as 2026, got %r" % (year,))
    if year < 2000 or year > today.year:
        raise ValueError("year %s is outside the supported range 2000-%s" % (year, today.year))
    data = yearly_data(con, project_dir, year, today)
    html = YEARLY_TEMPLATE.replace("/*__DATA__*/null", _embed(data), 1).replace("__TITLE__", "Spend report %d" % year)
    folder = out_dir or os.path.join(project_dir, "reports")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "yearly-%d.html" % year)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    months_done = len(data["months"]) == 12
    gaps = {}
    for m in data["months"]:
        for a in data["coverage"][m]["accounts"]:
            if a["gaps"]:
                gaps.setdefault(a["account"], []).append(m)
    return {"path": path, "year": year, "months_covered": data["months"], "bytes": len(html.encode("utf-8")),
            "transactions_embedded": len(data["rows"]), "year_complete": bool(data["month_over"] and months_done and not gaps),
            "months_with_gaps_by_account": gaps, "uncategorized_rows": data["quality"]["uncategorized"],
            "future_dated_rows": data["quality"]["future_dated"], "open_in_browser": "file://" + path}
