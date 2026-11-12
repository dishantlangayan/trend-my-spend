import re
import datetime as dt
from decimal import Decimal
from .common import Txn, Check, MONTHS, money, resolve_date
from .pdftext import page_texts

FORMAT = "td_visa_pdf"
KIND = "credit_card"
ROW = re.compile(r"^([A-Z]{3}) (\d{1,2}) ([A-Z]{3}) (\d{1,2}) (.+?) (-?\$[\d,]+\.\d{2})(?: .*)?$")
FX1 = re.compile(r"^FOREIGN CURRENCY ([\d.,]+) ([A-Z]{3})")
FX2 = re.compile(r"^@ EXCHANGE RATE ([\d.]+)")
PERIOD = re.compile(r"STATEMENT PERIOD: (\w+ \d+, \d{4}) to (\w+ \d+, \d{4})")


def matches(first_page):
    return "STATEMENT PERIOD:" in first_page and "Visa" in first_page and "TD" in first_page


def find_period(text):
    m = PERIOD.search(text)
    if not m:
        return None
    return (dt.datetime.strptime(m.group(1), "%B %d, %Y").date(),
            dt.datetime.strptime(m.group(2), "%B %d, %Y").date())


def _grab(pat, text):
    m = re.search(pat, text)
    return money(m.group(1)) if m else None


def parse(path):
    text = "\n".join(page_texts(path))
    start, end = find_period(text)
    last4 = re.search(r"\b\d{4} \d{2}XX XXXX (\d{4})", text).group(1)
    account = "td_visa_%s" % last4
    txns, cur = [], None
    for line in text.splitlines():
        line = line.strip()
        r = ROW.match(line)
        if r:
            tm, td, pm, pd_, desc, amt = r.groups()
            cur = Txn(FORMAT, account, resolve_date(MONTHS[tm], int(td), start, end),
                      resolve_date(MONTHS[pm], int(pd_), start, end),
                      desc.strip(), money(amt), seq=len(txns))
            txns.append(cur)
            continue
        if cur is not None:
            f1 = FX1.match(line)
            if f1:
                cur.fx_amount, cur.fx_currency = money(f1.group(1)), f1.group(2)
                continue
            f2 = FX2.match(line)
            if f2:
                cur.fx_rate = Decimal(f2.group(1))
    opening = _grab(r"PREVIOUS STATEMENT BALANCE \$([\d,]+\.\d{2})", text)
    closing = _grab(r"TOTAL NEW BALANCE \$([\d,]+\.\d{2})", text)
    summary = {
        "payments_credits": _grab(r"Payments & Credits \$([\d,]+\.\d{2})", text),
        "purchases_other": _grab(r"Purchases & Other Charges \$([\d,]+\.\d{2})", text),
        "interest": _grab(r"\bInterest \$([\d,]+\.\d{2})", text),
        "fees": _grab(r"\bFees \$([\d,]+\.\d{2})", text),
    }
    total = sum((t.amount for t in txns), Decimal(0))
    checks = [Check("opening + rows = new balance", closing, opening + total)]
    neg = sum((t.amount for t in txns if t.amount < 0), Decimal(0))
    if summary["payments_credits"] is not None:
        checks.append(Check("credit rows = payments & credits", summary["payments_credits"], -neg))
    pos = sum((t.amount for t in txns if t.amount > 0), Decimal(0))
    if summary["purchases_other"] is not None and summary["interest"] is not None:
        checks.append(Check("debit rows = purchases + interest + fees",
                            summary["purchases_other"] + summary["interest"] + (summary["fees"] or Decimal(0)), pos))
    return dict(format=FORMAT, kind=KIND, account=account, period=(start, end),
                opening=opening, closing=closing, txns=txns, checks=checks)
