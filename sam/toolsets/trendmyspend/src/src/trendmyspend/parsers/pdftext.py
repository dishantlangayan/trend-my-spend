import pdfplumber

X_TOL = 1.5  # pdfplumber's default (3) glues words together on the TD Visa PDF


def page_texts(path):
    with pdfplumber.open(path) as pdf:
        return [p.extract_text(x_tolerance=X_TOL) or "" for p in pdf.pages]


def first_page_text(path):
    with pdfplumber.open(path) as pdf:
        return pdf.pages[0].extract_text(x_tolerance=X_TOL) or ""
