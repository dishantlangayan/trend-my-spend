"""Rule-based transaction typing and merchant cleanup (no LLM). Categories come later, in a separate step."""
import re

CARD_PAYMENT = re.compile(r"PAYMENT\s*-\s*THANK YOU", re.I)
INTEREST = re.compile(r"\bINTEREST\b", re.I)
FEE = re.compile(r"\bFEE\b|ACCT BAL REBATE|SERVICE CHARGE", re.I)
BANK_TO_CARD = re.compile(r"TFR-TO C/C|WALMART MC|\bTD VISA\b|\bVISA PMT\b|\bMASTERCARD\b", re.I)
ETRANSFER = re.compile(r"E-TFR", re.I)
BANK_TRANSFER_IN = re.compile(r"TFR-FR", re.I)
LOAN = re.compile(r"TD MORTGAGE|\bLN PYMT\b|\bMORTGAGE\b|PYT\+INS", re.I)
PAYROLL = re.compile(r"\bPAYROLL\b|DIRECT DEP|PAY ?CHEQUE|PAY ?CHECK", re.I)  # add your employer with "payroll_regex" in config/settings.json

# types that are real spending (or reduce it); everything else is money moving between your own accounts or income
SPEND_TYPES = ("purchase", "refund", "loan_payment", "fee", "interest")


def classify(kind, description, amount, payroll=None):
    """Return (txn_type, info). amount is debit-positive. info may hold preset_category / review_reason."""
    d = description
    if kind == "credit_card":
        if amount < 0 and CARD_PAYMENT.search(d):
            return "card_payment", {}
        if amount > 0 and INTEREST.search(d):
            return "interest", {"preset_category": "Fees & Interest"}
        if FEE.search(d):
            return "fee", {"preset_category": "Fees & Interest"}
        if amount < 0:
            return "refund", {}
        return "purchase", {}
    # chequing
    if amount > 0:
        if BANK_TO_CARD.search(d):
            return "transfer", {}
        if ETRANSFER.search(d):
            return "transfer", {"review_reason": "e-transfer out: confirm who it went to and what it was for"}
        if LOAN.search(d):
            return "loan_payment", {"preset_category": "Mortgage & Loans"}
        if INTEREST.search(d):
            return "interest", {"preset_category": "Fees & Interest"}
        if FEE.search(d):
            return "fee", {"preset_category": "Fees & Interest"}
        return "purchase", {}
    if PAYROLL.search(d) or (payroll and re.search(payroll, d, re.I)):
        return "income", {"preset_category": "Income"}
    if FEE.search(d):
        return "fee", {"preset_category": "Fees & Interest"}
    if BANK_TRANSFER_IN.search(d):
        return "transfer", {}
    return "refund", {}


_TAIL = re.compile(r"\s+_[A-Z]$")
_STORE = re.compile(r"#\s*\d+")
_PAYPAL = re.compile(r"^PAYPAL\s*_?\*\s*")
_LONGNUM = re.compile(r"\b\d{5,}\b")
_CODE = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6,}\b")


def normalize_merchant(description):
    """Cheap, deterministic cleanup: drop bank markers, store numbers and reference codes."""
    s = " ".join(description.upper().split())
    s = _TAIL.sub("", s)
    m = _PAYPAL.match(s)
    if m:
        rest = s[m.end():]
        s = rest.split("*")[0]
    s = _STORE.sub(" ", s)
    s = _LONGNUM.sub(" ", s)
    s = _CODE.sub(" ", s)
    s = re.sub(r"[*_]+", " ", s)
    return " ".join(s.split()) or " ".join(description.upper().split())
