import re
import datetime as dt
from decimal import Decimal
from collections import defaultdict
import pdfplumber
from .common import Txn, Check, MONTHS, MONEY_RE, money, resolve_date
from .pdftext import X_TOL

FORMAT = "td_bank_pdf"
KIND = "chequing"
DATE_TOK = re.compile(r"^([A-Z]{3})(\d{2})$")
PERIOD = re.compile(r"([A-Z]{3}) (\d{2})/(\d{2}) - ([A-Z]{3}) (\d{2})/(\d{2})")


def matches(first_page):
    return "Statement of Account" in first_page and "Withdrawals" in first_page and "Deposits" in first_page


def find_period(text):
    m = PERIOD.search(text)
    if not m:
        return None
    return (dt.date(2000 + int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))),
            dt.date(2000 + int(m.group(6)), MONTHS[m.group(4)], int(m.group(5))))


def _lines(page):
    rows = defaultdict(list)
    for w in page.extract_words(x_tolerance=X_TOL, use_text_flow=False, keep_blank_chars=False):
        rows[round(w["top"] / 3)].append(w)
    return [sorted(v, key=lambda w: w["x0"]) for _, v in sorted(rows.items())]


def parse(path):
    with pdfplumber.open(path) as pdf:
        text = "\n".join(p.extract_text(x_tolerance=X_TOL) or "" for p in pdf.pages)
        start, end = find_period(text)
        acct = re.search(r"\b\d{4}\s+\d{4}-\d{3}(\d{4})\b", text).group(1)
        account = "td_chequing_%s" % acct
        txns, page_totals = [], []
        opening = closing = None
        for page in pdf.pages:
            dep_x0 = None
            started = False
            for ln in _lines(page):
                toks = [w["text"] for w in ln]
                if "Withdrawals" in toks and "Deposits" in toks:
                    dep_x0 = next(w["x0"] for w in ln if w["text"] == "Deposits")
                    started = True
                    continue
                if not started:
                    continue
                if toks[0] == "STARTING":
                    opening = money(toks[-1]); continue
                if toks[0] == "CLOSING":
                    closing = money(toks[-1]); continue
                if toks[0] == "Total":
                    wd = sum((money(w["text"]) for w in ln[1:] if MONEY_RE.match(w["text"]) and w["x0"] < dep_x0), Decimal(0))
                    dp = sum((money(w["text"]) for w in ln[1:] if MONEY_RE.match(w["text"]) and w["x0"] >= dep_x0), Decimal(0))
                    page_totals.append((wd, dp)); break
                di = next((i for i, w in enumerate(ln) if DATE_TOK.match(w["text"])), None)
                if di is None or toks[0] == "BALANCE":
                    continue
                before = ln[:di]
                k = len(before)
                while k > 0 and MONEY_RE.match(before[k - 1]["text"]):
                    k -= 1
                if k == len(before) or k == 0:
                    continue
                aw = before[k]
                amt = money(aw["text"])
                dm = DATE_TOK.match(ln[di]["text"])
                txns.append(Txn(FORMAT, account,
                                resolve_date(MONTHS[dm.group(1)], int(dm.group(2)), start, end), None,
                                " ".join(w["text"] for w in before[:k]),
                                amt if aw["x0"] < dep_x0 else -amt, seq=len(txns)))
    wd_all = sum((p[0] for p in page_totals), Decimal(0))
    dp_all = sum((p[1] for p in page_totals), Decimal(0))
    wd_rows = sum((t.amount for t in txns if t.amount > 0), Decimal(0))
    dp_rows = -sum((t.amount for t in txns if t.amount < 0), Decimal(0))
    checks = [Check("withdrawal rows = page totals", wd_all, wd_rows),
              Check("deposit rows = page totals", dp_all, dp_rows),
              Check("opening - withdrawals + deposits = closing", closing, opening - wd_rows + dp_rows)]
    return dict(format=FORMAT, kind=KIND, account=account, period=(start, end),
                opening=opening, closing=closing, txns=txns, checks=checks)
