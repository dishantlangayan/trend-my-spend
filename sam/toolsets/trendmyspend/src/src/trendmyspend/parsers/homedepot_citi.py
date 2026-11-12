"""Home Depot Canada credit card statement (issued by Citi Cards Canada). Dates carry a two-digit year, an amount
sits on the line after the merchant line, and credits may be shown with a leading minus or a trailing CR.
Only purchases have been seen on a real statement so far; payment, credit, fee and interest rows are handled from the
statement's own summary box and are reconciled against it, so a layout surprise fails the checks instead of loading wrong."""
import re
import datetime as dt
from decimal import Decimal
from .common import Txn, Check, MONTHS, money, resolve_date
from .pdftext import page_texts

FORMAT = "homedepot_citi_pdf"
KIND = "credit_card"
PERIOD = re.compile(r"Statement Period from (\d{2}) ([A-Za-z]{3}) (\d{4})[\s\S]{0,80}?to (\d{2}) ([A-Za-z]{3}) (\d{4})")
CARD = re.compile(r"^CARD ENDING (\d{4}) (.+)$")
ROW = re.compile(r"^(\d{2}) ([A-Za-z]{3}) (\d{2}) (\d{2}) ([A-Za-z]{3}) (\d{2}) (.+)$")
AMOUNT = re.compile(r"^(.*?)\s*(-)?\s*\$\s*(-)?\s*([\d,]+\.\d{2})\s*(CR)?$")
REF = re.compile(r"\s+\d{5,}$")


def matches(first_page):
    return "HOME DEPOT CREDIT SERVICES" in first_page and "Citi Cards Canada" in first_page


def find_period(text):
    m = PERIOD.search(text)
    if not m:
        return None
    return (dt.date(int(m.group(3)), MONTHS[m.group(2).upper()], int(m.group(1))),
            dt.date(int(m.group(6)), MONTHS[m.group(5).upper()], int(m.group(4))))


def _grab(label, text):
    m = re.search(label + r"\s*[+-]?\s*\$\s*([\d,]+\.\d{2})", text)
    return money(m.group(1)) if m else None


def _signed(m):
    amt = money(m.group(4))
    return -amt if (m.group(2) or m.group(3) or m.group(5)) else amt


def parse(path):
    text = "\n".join(page_texts(path))
    start, end = find_period(text)
    holder = last4 = primary = None
    in_rows, pending, txns = False, None, []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Trans Date Posting Date"):
            in_rows = True
            continue
        if not in_rows:
            continue
        c = CARD.match(line)
        if c:
            last4, holder = c.group(1), c.group(2).title()
            primary = primary or last4
            pending = None
            continue
        if line.startswith("TOTAL CARD ENDING"):
            pending = None
            continue
        r = ROW.match(line)
        if r and holder:
            td, tm, ty, pd_, pm, py, rest = r.groups()
            a = AMOUNT.match(rest)
            if a and a.group(1).strip():  # amount on the same line
                desc, amount = a.group(1).strip(), _signed(a)
                txns.append(_txn(desc, amount, tm, td, pm, pd_, start, end, holder, last4, len(txns)))
                pending = None
            else:
                pending = (REF.sub("", rest).strip(), tm, td, pm, pd_)
            continue
        if pending:
            a = AMOUNT.match(line)
            if a:
                desc, tm, td, pm, pd_ = pending
                txns.append(_txn(desc, _signed(a), tm, td, pm, pd_, start, end, holder, last4, len(txns)))
                pending = None
    account = "homedepot_%s" % primary
    for t in txns:
        t.account = account
    prev = _grab(r"Previous Balance", text)
    newbal = _grab(r"New Balance", text)
    payments = _grab(r"Payments", text)
    credits = _grab(r"Other Credits", text)
    purchases = _grab(r"Purchases/Other Debits", text)
    fees = _grab(r"Fees Charged", text)
    interest = _grab(r"INTEREST CHARGES", text)
    total = sum((t.amount for t in txns), Decimal(0))
    checks = [Check("previous + rows = new balance", newbal, prev + total)]
    neg = -sum((t.amount for t in txns if t.amount < 0), Decimal(0))
    if payments is not None and credits is not None:
        checks.append(Check("credit rows = payments + other credits", payments + credits, neg))
    f_rows = sum((t.amount for t in txns if t.amount > 0 and re.search(r"\bFEE\b", t.description, re.I)), Decimal(0))
    i_rows = sum((t.amount for t in txns if t.amount > 0 and re.search(r"\bINTEREST\b", t.description, re.I)), Decimal(0))
    if fees is not None:
        checks.append(Check("fee rows = fees charged", fees, f_rows))
    if interest is not None:
        checks.append(Check("interest rows = interest charges", interest, i_rows))
    if purchases is not None:
        pos = sum((t.amount for t in txns if t.amount > 0), Decimal(0)) - f_rows - i_rows
        checks.append(Check("purchase rows = purchases/other debits", purchases, pos))
    return dict(format=FORMAT, kind=KIND, account=account, period=(start, end),
                opening=prev, closing=newbal, txns=txns, checks=checks)


def _txn(desc, amount, tm, td, pm, pd_, start, end, holder, last4, seq):
    if amount < 0 and re.search(r"PAYMENT", desc, re.I):
        desc = "PAYMENT - THANK YOU"  # so the shared classifier recognizes a card payment
    return Txn(FORMAT, None, resolve_date(MONTHS[tm.upper()], int(td), start, end),
               resolve_date(MONTHS[pm.upper()], int(pd_), start, end), desc, amount,
               cardholder=holder, card_last4=last4, seq=seq)
