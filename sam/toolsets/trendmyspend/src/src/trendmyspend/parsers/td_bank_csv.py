import csv
import re
import datetime as dt
from decimal import Decimal
from .common import Txn, Check, money

FORMAT = "td_bank_csv"
KIND = "chequing"
_ROW = re.compile(r'^"\d{4}-\d{2}-\d{2}","')


def matches_file(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            first = f.readline()
    except Exception:
        return False
    return bool(_ROW.match(first)) and len(next(csv.reader([first]))) == 5


def find_period(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    return dt.date.fromisoformat(rows[0][0]), dt.date.fromisoformat(rows[-1][0])


def parse(path, account):
    """TD web export: no header; columns = date, description, withdrawal, deposit, running balance."""
    txns, balances = [], []
    with open(path, encoding="utf-8", newline="") as f:
        for i, (d, desc, wd, dp, bal) in enumerate(csv.reader(f)):
            amt = money(wd) if wd else -money(dp)
            txns.append(Txn(FORMAT, account, dt.date.fromisoformat(d), None, " ".join(desc.split()), amt, seq=i))
            balances.append(money(bal))
    breaks = sum(1 for i in range(1, len(txns)) if abs(balances[i - 1] - txns[i].amount - balances[i]) > Decimal("0.005"))
    checks = [Check("running-balance chain breaks (expect 0)", Decimal(0), Decimal(breaks))]
    return dict(format=FORMAT, kind=KIND, account=account, period=(txns[0].txn_date, txns[-1].txn_date),
                opening=balances[0] + txns[0].amount, closing=balances[-1], txns=txns, checks=checks)
