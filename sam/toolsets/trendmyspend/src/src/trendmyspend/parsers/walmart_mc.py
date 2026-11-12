import re
import datetime as dt
from decimal import Decimal
from .common import Txn, Check, MONTHS, money, resolve_date
from .pdftext import page_texts

FORMAT = "walmart_mc_pdf"
KIND = "credit_card"
HOLDER = re.compile(r"^([A-Z][A-Z .'\-]+?) — \*{4} \*{4} \*{4} (\d{4})")
ROW = re.compile(r"^(\d+) ([A-Z][a-z]{2}) (\d{2}) ([A-Z][a-z]{2}) (\d{2}) (.+?) (-?\$[\d,]+\.\d{2})(?: .*)?$")
FX = re.compile(r"^([\d.,]+) ([A-Z]{3}) @ ([\d.]+) incl")
PERIOD = re.compile(r"STATEMENT PERIOD ([A-Z]{3}) (\d{2}), (\d{4}) [–—-] ([A-Z]{3}) (\d{2}), (\d{4})")


def matches(first_page):
    return "Walmart Rewards" in first_page and "Details of your transactions" in first_page


def find_period(text):
    m = PERIOD.search(text)
    if not m:
        return None
    return (dt.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))),
            dt.date(int(m.group(6)), MONTHS[m.group(4)], int(m.group(5))))


def _grab(pat, text):
    m = re.search(pat, text)
    return money(m.group(1)) if m else None


def parse(path):
    text = "\n".join(page_texts(path))
    start, end = find_period(text)
    holder = last4 = primary = None
    txns, cur = [], None
    for line in text.splitlines():
        line = line.strip()
        h = HOLDER.match(line)
        if h:
            holder, last4 = h.group(1).title(), h.group(2)
            primary = primary or last4
            cur = None
            continue
        r = ROW.match(line)
        if r and holder:
            _, tm, td, pm, pd_, desc, amt = r.groups()
            cur = Txn(FORMAT, None, resolve_date(MONTHS[tm.upper()], int(td), start, end),
                      resolve_date(MONTHS[pm.upper()], int(pd_), start, end),
                      desc.strip(), money(amt), cardholder=holder, card_last4=last4, seq=len(txns))
            txns.append(cur)
            continue
        if cur is not None:
            f = FX.match(line)
            if f:
                cur.fx_amount, cur.fx_currency, cur.fx_rate = money(f.group(1)), f.group(2), Decimal(f.group(3))
    account = "walmart_mc_%s" % primary
    for t in txns:
        t.account = account
    prev = _grab(r"Previous balance \$([\d,]+\.\d{2})", text)
    newbal = _grab(r"Total new balance \$([\d,]+\.\d{2})", text)
    pay_cred = _grab(r"Payment & credits -\$([\d,]+\.\d{2})", text)
    new_purch = _grab(r"New purchases & debits \$([\d,]+\.\d{2})", text)
    total = sum((t.amount for t in txns), Decimal(0))
    checks = [Check("previous + rows = new balance", newbal, prev + total)]
    neg = sum((t.amount for t in txns if t.amount < 0), Decimal(0))
    if pay_cred is not None:
        checks.append(Check("credit rows = payment & credits", pay_cred, -neg))
    # whole words only, the same rule the importer uses to type a row as interest or fee: a substring test
    # wrongly treated "PAYPAL *MCAFEECONSU" (McAfee) as a fee and failed the check
    special = sum((t.amount for t in txns if t.amount > 0 and re.search(r"\bINTEREST\b|\bFEE\b", t.description, re.I)), Decimal(0))
    if new_purch is not None:
        pos = sum((t.amount for t in txns if t.amount > 0), Decimal(0)) - special
        checks.append(Check("purchase rows = new purchases & debits", new_purch, pos))
    return dict(format=FORMAT, kind=KIND, account=account, period=(start, end),
                opening=prev, closing=newbal, txns=txns, checks=checks)
