#!/usr/bin/env python3
"""Write a fictional bank CSV (in the TD web-export layout) so you can try the whole pipeline without real data.

    python3 scripts/make_demo_data.py [folder]      # default: ./statements

The merchants and amounts are invented. The file includes pay, a mortgage, groceries, dining, utilities,
subscriptions, a store purchase with a refund booked under a different store name, and an insurance payout, so the
reports, the refund netting and the income switch all have something to show. It is deterministic.
"""
import calendar
import datetime as dt
import os
import random
import sys

FOLDER = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(os.getcwd(), "statements")
NAME = "Demo Bank Activity - 2026.csv"
rng = random.Random(42)
rows = []  # (date, description, withdrawal_cents, deposit_cents)


def add(d, desc, wd=0, dp=0):
    rows.append((d, desc, wd, dp))


for m in range(1, 11):
    last = calendar.monthrange(2026, m)[1]
    add(dt.date(2026, m, 1), "TD MORTGAGE   *118273", 150000)
    add(dt.date(2026, m, 15), "ACME CORP PAYROLL   *AB12", 0, 210000)
    add(dt.date(2026, m, last), "ACME CORP PAYROLL   *AB12", 0, 210000)
    add(dt.date(2026, m, 5), "HYDRO OTTAWA   *55102", 8000 + rng.randrange(3000))
    add(dt.date(2026, m, 12), "BELL CANADA BPY   *99120", 8500)
    add(dt.date(2026, m, 8), "NETFLIX.COM   _V", 1699)
    add(dt.date(2026, m, 9), "SPOTIFY   _V", 1199)
    add(dt.date(2026, m, 20), "MONTHLY ACCOUNT FEE", 1095)
    for d in (3, 10, 17, 24):
        if d <= last:
            add(dt.date(2026, m, d), "FOOD BASICS #123   _F", 6000 + rng.randrange(9000))
    for d in (6, 14, 22):
        add(dt.date(2026, m, d), rng.choice(["THE LOCAL PUB   _F", "TIM HORTONS #4451   _F", "GOLDEN DRAGON   _F"]), 1500 + rng.randrange(6000))
    add(dt.date(2026, m, 18), "ESSO 7700   _F", 5000 + rng.randrange(3000))
add(dt.date(2026, 10, 1), "ZARA.COM CANADA MONTREAL QC   _V", 12000)
add(dt.date(2026, 10, 10), "ZARA RIDEAU   _V", 0, 8000)
add(dt.date(2026, 10, 7), "CANADA LIFE INS   *7781", 0, 12000)
rows.sort(key=lambda r: (r[0], r[1]))

bal = 500000
out = []
for d, desc, wd, dp in rows:
    bal += dp - wd
    out.append('"%s","%s","%s","%s","%.2f"' % (d.isoformat(), desc, ("%.2f" % (wd / 100)).rstrip("0").rstrip(".") if wd else "",
                                                 ("%.2f" % (dp / 100)).rstrip("0").rstrip(".") if dp else "", bal / 100))
os.makedirs(FOLDER, exist_ok=True)
text = "\n".join(out) + "\n"
text = text.replace('"",', ",").replace(',""', ",")  # TD leaves the unused column empty and unquoted
with open(os.path.join(FOLDER, NAME), "w", encoding="utf-8", newline="") as f:
    f.write(text)
print("wrote %s (%d rows)" % (os.path.join(FOLDER, NAME), len(rows)))
print('Next: add {"csv_sources": [{"filename_regex": "Demo Bank Activity", "account": "demo_chequing_0001"}]} to config/accounts.json')
print('and "payroll_regex": "ACME CORP" to config/settings.json, then ask tms-steward to analyze the statements.')
