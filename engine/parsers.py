"""
parsers.py — self-contained CC statement parsers for the PC engine.
===================================================================
Each parse_<bank>(pdf_path) returns a list of dicts:
    {txn_date, description, debit, credit}
Rewritten against current (2026) statement layouts. Verified by tying the
parsed debit/credit totals to each statement's own stated totals.

Note: the Rupee glyph often extracts as "C" (e.g. "C1,234.00") — handled.
"""
import os
import re
import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

# ── card catalogue: filename keywords -> card id ────────────────────────────
CARD_DETECT = [
    (["hdfc", "5449"], "HDFC 5449"), (["hdfc", "2431"], "HDFC 2431"),
    (["amex", "2009"], "Amex 2009"), (["amex", "2007"], "Amex 2007"),
    (["sbi", "1208"], "SBI 1208"),
    (["icici", "5007", "emir"], "ICICI 5007 Emirates"),
    (["icici", "5007", "coral"], "ICICI 5007 CORAL"),
    (["icici", "3001"], "ICICI 3001 CORAL"), (["icici", "8006"], "ICICI 8006"),
    (["axis", "7422"], "AXIS 7422"), (["axis", "3098"], "AXIS 3098"),
    (["axis", "1196"], "AXIS 1196"), (["axis", "5062"], "AXIS 5062"),
    (["axis", "4974"], "AXIS 4974"), (["rbl", "8431"], "RBL 8431"),
]

def detect_card(filename):
    fn = filename.lower()
    for keywords, card_id in CARD_DETECT:
        if all(kw in fn for kw in keywords):
            return card_id
    return None

# ── auto-categorisation (ported) ────────────────────────────────────────────
CATEGORY_RULES = [
    (["PAYMENT RECEIVED", "CREDIT BALANCE", "BBPS PAYMENT", "IMPS PMT",
      "BPPY CC PAYMENT", "DEBIT BALANCE TRANSFER", "PAYMENT - THANK YOU",
      "RECEIVED, THANK YOU"], "Payment", "Credit"),
    (["EMI "], "EMI", ""),
    (["NETFLIX", "SPOTIFY", "YOUTUBE", "HOTSTAR", "PRIME VIDEO",
      "GROK", "LOVABLE", "BOOKMYSHOW"], "Entertainment", "Subscriptions"),
    (["LINKEDIN"], "Professional", "Subscriptions"),
    (["GOOGLE WORKSPACE", "MICROSOFT", "NOTION", "SUPABASE", "HEYGEN",
      "CLAUDE.AI", "ANTHROPIC", "OPENAI", "CHATGPT", "ENVATO", "GODADDY",
      "CANVA", "GOOGLE CLOUD"], "SaaS / Software", "Subscriptions"),
    (["GOOGLE PLAY", "GOOGLE"], "SaaS / Software", "Apps"),
    (["SWIGGY", "ZOMATO", "JUBILANT FOOD", "DOMINO", "PAYU*SWIGGY"], "Food & Dining", "Delivery"),
    (["MACARIO", "CHAI BREAK", "DISTRICT DININ", "ITC SONAR", "COFFE",
      "RAZORPAY*DISTRICT"], "Food & Dining", "Restaurants"),
    (["AMAZON", "ASSPL", "FLIPKART"], "Shopping", "E-commerce"),
    (["AZORTE", "MADRAS TEXTILES", "VISTAPRINT", "X AND Y"], "Shopping", "Retail"),
    (["FRESH AISLE", "CAARA", "APOLLO PHARMAC"], "Shopping", "Grocery / Daily"),
    (["CESC", "BHARTI AIRTEL", "AIRTEL LTD", "MYJIO", "JIO"], "Utilities", "Bills"),
    (["INDIGO", "AIRLINES", "AIR INDIA"], "Travel", "Flights"),
    (["VFS", "UKVI"], "Travel", "Visa"),
    (["CHALLENGER", "POPULAR BOOK", "MOHD MUSTAFA", "SHERATON",
      "INDIAN HOTELS", "TAJ"], "Travel", "Hotels / Shopping"),
    (["FACEBOOK", "WWW FACEBOOK", "META PLAT"], "Marketing", "Ads"),
    (["KMC", "DMC HOLDING", "SOUTH DUM DUM", "ENGINEERS SERVICES",
      "HOLDING TAX"], "Govt / Property", "Tax & Maintenance"),
    (["STANDARD VULCANIZING", "MAPARA", "VULCANIZING"], "Automotive", "Service"),
    (["MEMBERSHIP FEE INSTALLMENT", "ANNUAL FEE", "MEMBERSHIP FEE",
      "JOINING FEE"], "Card Charges", "Membership"),
    (["IGST", "GST/IGST", "LATE PAYMENT FEE", "FINANCE CHARGES", "DCC TRANSACTION",
      "MARKUP FEE", "SURCHARGE", "PETRO SURCHARGE", "INTEREST"], "Card Charges", "Fees & Taxes"),
]

def auto_categorise(description):
    up = description.upper()
    for keywords, c1, c2 in CATEGORY_RULES:
        for kw in keywords:
            if kw.upper() in up:
                return c1, c2
    return "", ""

# ── shared helpers ──────────────────────────────────────────────────────────
MONEY = re.compile(r"[\d,]+\.\d{2}")
# credit/payment keywords (amount goes to the credit column, not debit)
CREDIT_KW = ("PAYMENT RECEIVED", "BBPS PAYMENT", "BPPY CC PAYMENT", "IMPS PMT",
             "RECEIVED, THANK YOU", "PAYMENT - THANK YOU", "CREDIT BALANCE",
             "REVERSAL", "REFUND", "CASHBACK", "NEFT CR", "MEMBERSHIP FEE REVERSAL")

def is_credit(desc, explicit_cr=False):
    if explicit_cr:
        return True
    return any(kw in desc.upper() for kw in CREDIT_KW)

def _open_pdf(pdf_path):
    """Open a PDF, trying no password then any candidates in CC_PDF_PASSWORDS
    (comma-separated env var). Raises a clear error if it stays locked."""
    cands = [""] + [p for p in os.environ.get("CC_PDF_PASSWORDS", "").split(",") if p.strip()]
    for pw in cands:
        try:
            return pdfplumber.open(pdf_path, password=pw)
        except (PDFPasswordIncorrect, PdfminerException) as e:
            # pdfplumber wraps the password error in PdfminerException (empty msg);
            # the original sits in __context__ or __cause__.
            inner = e.__cause__ or e.__context__
            if isinstance(e, PDFPasswordIncorrect) or isinstance(inner, PDFPasswordIncorrect):
                continue
            raise ValueError(f"could not read PDF ({type(inner).__name__ if inner else 'unreadable'})")
    raise ValueError("PDF is password-protected — upload an unlocked copy "
                     "(or add its password to CC_PDF_PASSWORDS in engine/.env)")

def _pages_text(pdf_path):
    with _open_pdf(pdf_path) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)

def _amt(s):
    return float(s.replace(",", "")) if s else 0.0

# ── HDFC (Infinia layout: "DD/MM/YYYY| HH:MM desc [+ pts] C<amount>") ────────
def parse_hdfc(pdf_path):
    txns = []
    line_pat = re.compile(r"^(\d{2}/\d{2}/\d{4})\|\s*\d{2}:\d{2}\s+(.*)$")
    for raw in _pages_text(pdf_path).splitlines():
        m = line_pat.match(raw.strip())
        if not m:
            continue
        date, rest = m.group(1), m.group(2)
        rest = re.sub(r"\s+l\s*$", "", rest)               # drop trailing bullet artifact
        monies = MONEY.findall(rest)                        # amounts have 2 decimals; points don't
        if not monies:
            continue
        amt = monies[-1]                                    # rightmost money = txn amount
        desc = rest[:rest.rfind(amt)].rstrip()
        if desc.endswith("C"):                              # ₹ glyph extracts as a trailing C
            desc = desc[:-1].rstrip()
        desc = re.sub(r"\+\s*\d*$", "", desc).rstrip()      # drop trailing reward points
        desc = re.sub(r"\(Ref#[^)]*\)", "", desc)           # drop ref
        desc = re.sub(r"\s{2,}", " ", desc).strip()
        cr = is_credit(desc)
        txns.append({"txn_date": date, "description": desc,
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns


# ── SBI ("DD Mon YY  desc  amount  D|C") ────────────────────────────────────
def parse_sbi(pdf_path):
    txns = []
    pat = re.compile(r"^(\d{2} [A-Za-z]{3} \d{2})\s+(.+?)\s+([\d,]+\.\d{2})\s+([DC])\b")
    for raw in _pages_text(pdf_path).splitlines():
        m = pat.match(raw.strip())
        if not m:
            continue
        date, desc, amt, dc = m.groups()
        cr = (dc == "C")
        txns.append({"txn_date": date, "description": desc.strip(),
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns

# ── Axis ("DD/MM/YYYY  desc  amount  Dr|Cr") ────────────────────────────────
def parse_axis(pdf_path):
    txns = []
    pat = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+(.+?)\s+([\d,]+\.\d{2})\s+(Dr|Cr)\s*$")
    for raw in _pages_text(pdf_path).splitlines():
        m = pat.match(raw.strip())
        if not m:
            continue
        date, desc, amt, dc = m.groups()
        cr = (dc == "Cr")
        txns.append({"txn_date": date, "description": desc.strip(),
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns

# ── Amex ("Month DD  desc  amount"; no D/C column -> keyword) ────────────────
_MONTHS = ("January February March April May June July August "
           "September October November December").split()
def parse_amex(pdf_path):
    text = _pages_text(pdf_path)
    ym = re.search(r"\b(20\d{2})\b", text)
    year = ym.group(1) if ym else "2026"
    skip = ("new domestic", "total of", "new international", "payment received by",
            "outstanding", "opening", "closing")
    pat = re.compile(r"^(" + "|".join(_MONTHS) + r")\s+(\d{1,2})\s+(.+?)\s+([\d,]+\.\d{2})$")
    txns = []
    for raw in text.splitlines():
        m = pat.match(raw.strip())
        if not m:
            continue
        mon, day, desc, amt = m.groups()
        if desc.strip().lower().startswith(skip):
            continue
        cr = is_credit(desc)
        txns.append({"txn_date": f"{int(day):02d} {mon[:3]} {year}", "description": desc.strip(),
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns

# ── RBL (scanned/image statements -> needs OCR) ─────────────────────────────
def parse_rbl(pdf_path):
    text = _pages_text(pdf_path).strip()
    if not text:
        raise ValueError("RBL statement is image-only (scanned) — needs OCR; parse manually")
    # text-based RBL fallback: "DD/MM/YYYY desc amount (Cr)?"
    txns = []
    pat = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+(.+?)\s+([\d,]+\.\d{2})\s*(Cr|CR|Dr)?\s*$")
    for raw in text.splitlines():
        m = pat.match(raw.strip())
        if not m:
            continue
        date, desc, amt, flag = m.groups()
        cr = is_credit(desc, bool(flag) and flag.lower() == "cr")
        txns.append({"txn_date": date, "description": desc.strip(),
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns

# ── ICICI ("DD/MM/YYYY ref desc amount (CR)?") ──────────────────────────────
def parse_icici(pdf_path):
    txns = []
    pat = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+\S+\s+(.+?)\s+([\d,]+\.\d{2})\s*(CR|Cr)?\s*$")
    for raw in _pages_text(pdf_path).splitlines():
        m = pat.match(raw.strip())
        if not m:
            continue
        date, desc, amt, crf = m.groups()
        cr = is_credit(desc, bool(crf))
        txns.append({"txn_date": date, "description": desc.strip(),
                     "debit": "" if cr else amt.replace(",", ""),
                     "credit": amt.replace(",", "") if cr else ""})
    return txns


if __name__ == "__main__":
    import sys
    fp = sys.argv[1]
    bank = sys.argv[2] if len(sys.argv) > 2 else None
    fn = {"hdfc": parse_hdfc, "sbi": parse_sbi, "rbl": parse_rbl,
          "amex": parse_amex, "axis": parse_axis, "icici": parse_icici}[bank]
    rows = fn(fp)
    deb = sum(_amt(r["debit"]) for r in rows)
    cre = sum(_amt(r["credit"]) for r in rows)
    print(f"{bank}: {len(rows)} rows | debit {deb:,.2f} | credit {cre:,.2f}")
    for r in rows[:6]:
        print("  ", r["txn_date"], f'D{r["debit"] or "-":>12}', f'C{r["credit"] or "-":>12}', "|", r["description"][:46])
