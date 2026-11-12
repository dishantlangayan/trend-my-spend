"""Identify a statement file by its content (not its file name) and parse it."""
import hashlib
from pathlib import Path
from . import td_visa, walmart_mc, td_bank_pdf, td_bank_csv, homedepot_citi
from .pdftext import first_page_text, page_texts

PDF_FORMATS = [td_bank_pdf, walmart_mc, homedepot_citi, td_visa]  # checked in this order


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect(path):
    """Return {format, kind, period} or {format: None, reason} without a full parse."""
    p = Path(path)
    suffix = p.suffix.lower()
    try:
        if suffix == ".pdf":
            first = first_page_text(path)
            for mod in PDF_FORMATS:
                if mod.matches(first):
                    period = mod.find_period("\n".join(page_texts(path)[:1]))
                    return {"format": mod.FORMAT, "kind": mod.KIND, "period": period}
            return {"format": None, "reason": "no known issuer layout matched this PDF"}
        if suffix == ".csv":
            if td_bank_csv.matches_file(path):
                return {"format": td_bank_csv.FORMAT, "kind": td_bank_csv.KIND, "period": td_bank_csv.find_period(path)}
            return {"format": None, "reason": "CSV does not match the TD bank export layout"}
    except Exception as e:  # report, never crash a scan
        return {"format": None, "reason": "%s: %s" % (type(e).__name__, e)}
    return {"format": None, "reason": "unsupported file type"}


def parse(path, fmt, csv_account=None):
    if fmt == td_visa.FORMAT:
        return td_visa.parse(path)
    if fmt == walmart_mc.FORMAT:
        return walmart_mc.parse(path)
    if fmt == homedepot_citi.FORMAT:
        return homedepot_citi.parse(path)
    if fmt == td_bank_pdf.FORMAT:
        return td_bank_pdf.parse(path)
    if fmt == td_bank_csv.FORMAT:
        return td_bank_csv.parse(path, csv_account)
    raise ValueError("unknown format %r" % fmt)
