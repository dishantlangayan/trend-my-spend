import re
import datetime as dt
from dataclasses import dataclass, asdict
from decimal import Decimal
from typing import Optional

MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
MONEY_RE = re.compile(r"^-?\$?[\d,]+\.\d{2}$")


def money(s: str) -> Decimal:
    return Decimal(s.replace("$", "").replace(",", ""))


def norm_desc(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().upper()


def resolve_date(month: int, day: int, start: dt.date, end: dt.date) -> dt.date:
    """Statement dates carry no year; pick the year that lands the date in/near the period."""
    cands = []
    for y in sorted({start.year, end.year}):
        try:
            cands.append(dt.date(y, month, day))
        except ValueError:
            pass
    ok = [c for c in cands if start - dt.timedelta(days=10) <= c <= end + dt.timedelta(days=3)]
    if not ok:
        raise ValueError(f"cannot place {month}/{day} in {start}..{end}")
    return max(ok)


@dataclass
class Txn:
    source: str                 # 'td_visa_pdf' | 'walmart_mc_pdf' | 'td_bank_pdf' | 'td_bank_csv'
    account: str                # e.g. td_visa_1111
    txn_date: dt.date
    post_date: Optional[dt.date]
    description: str
    amount: Decimal             # debit-positive
    cardholder: Optional[str] = None
    card_last4: Optional[str] = None
    fx_currency: Optional[str] = None
    fx_amount: Optional[Decimal] = None
    fx_rate: Optional[Decimal] = None
    seq: int = 0                # row order inside the statement

    def asdict(self):
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, (dt.date, Decimal)):
                d[k] = str(v)
        return d


@dataclass
class Check:
    name: str
    expected: Decimal
    actual: Decimal

    @property
    def ok(self) -> bool:
        return abs(self.expected - self.actual) < Decimal("0.005")
