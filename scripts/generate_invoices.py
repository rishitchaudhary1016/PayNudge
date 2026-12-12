"""Generate the synthetic test set: 40 invoices (PDF, PNG, phone-photo JPG, scanned PDF, pasted text)
with ground-truth JSON, plus 5 demo sample invoices for the app.

All people and businesses are fictional. Emails use the reserved .example domain.
Run:  .venv/Scripts/python scripts/generate_invoices.py
Needs reportlab + Windows fonts (Arial, Inkfree). Output is committed, so you don't need to re-run it.
"""
from __future__ import annotations

import io
import json
import random
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import pdfplumber
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from paynudge.models import InvoiceData, LineItem  # noqa: E402
from paynudge.rules import normalize_invoice_number, run_checks  # noqa: E402

EVAL_TODAY = date(2026, 12, 11)  # the fixed "today" used for the evaluation
OUT_INV = ROOT / "data" / "invoices"
OUT_GT = ROOT / "data" / "ground_truth"
OUT_SAMPLES = ROOT / "data" / "samples"
FONT_DIR = Path("C:/Windows/Fonts")

pdfmetrics.registerFont(TTFont("Body", str(FONT_DIR / "arial.ttf")))
pdfmetrics.registerFont(TTFont("Bold", str(FONT_DIR / "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Serif", str(FONT_DIR / "georgia.ttf")))
pdfmetrics.registerFont(TTFont("Mono", str(FONT_DIR / "consola.ttf")))

# ------------------------------------------------------------------ fictional people
ISSUERS = {
    "design": [("Priya Sharma", "Pixel Chai Design Studio", "Pune", "+91 98220 11223", "priya@pixelchai.example", "pixelchai@okaxis", "27ABCPS1234K1Z5"),
               ("Ananya Das", "Ananya Das Illustration", "Kolkata", "98300 45612", "hello@ananyadas.example", "ananyadas@ybl", None)],
    "dev": [("Arjun Mehta", "Arjun Mehta - Web & App Development", "Bengaluru", "+91 99860 77881", "arjun@buildwitharjun.example", "arjun.m@okhdfcbank", "29AKLPM5521Q1Z2"),
            ("Imran Shaikh", "Shaikh Tech Consulting", "Hyderabad", "90000 23456", "imran@shaikhtech.example", "imranshaikh@okicici", None)],
    "consult": [("Vikram Rao", "Rao Advisory", "Mumbai", "+91 98190 55667", "vikram@raoadvisory.example", "raoadvisory@okaxis", "27AAGFR8812L1ZX"),
                ("Sneha Kulkarni", "Sneha Kulkarni Content Studio", "Nashik", "97640 11290", "sneha@wordsbysneha.example", "sneha.k@ybl", None)],
    "tutor": [("Neha Gupta", "Neha's Maths Classes", "Jaipur", "94140 33221", "neha.tutor@gmail.example", "nehagupta@paytm", None),
              ("Rahul Verma", "Verma Science Tuitions", "Lucknow", "+91 94150 88776", "rahulverma.classes@example.com", "rahulv@okicici", None)],
    "media": [("Rahul Verma", "RV Edits", "Delhi", "+91 98110 22334", "rv@rvedits.example", "rvedits@okaxis", None),
              ("Ananya Das", "Frames by Ananya", "Kolkata", "98300 45612", "frames@ananyadas.example", "ananyadas@ybl", None)],
}
BUSINESS_CLIENTS = [
    ("Zestly Foods Pvt Ltd", "+91 98123 45670", "finance@zestly.example", "27AABCZ1234F1Z9"),
    ("Bright Minds Coaching", "91234 56780", "accounts@brightminds.example", None),
    ("Nimbus Realty LLP", None, "payables@nimbusrealty.example", "29AAKFN6612C1ZQ"),
    ("Chaiwala Cafe", "98450 12398", None, None),
    ("GreenLeaf Organics", "+91 99001 22113", "ops@greenleaf.example", "33AAFCG4411M1Z7"),
    ("Saffron Tours & Travels", "98765 43210", "billing@saffrontours.example", None),
    ("Kriti Fashion House", "+91 90040 66778", "kriti@kritifashion.example", "07AAPFK9921B1Z3"),
    ("UrbanNest Interiors", "99200 31415", "accounts@urbannest.example", None),
    ("Medha EdTech Pvt Ltd", "+91 80950 27182", "finance@medhaedtech.example", "29AAICM7744D1Z1"),
    ("Pinewood Public School", "94141 77665", "office@pinewoodschool.example", None),
]
PERSON_CLIENTS = [
    ("Rohan Kapoor", "99887 76655", "rohan.kapoor@example.com"),
    ("Kavya Iyer", "+91 98765 01234", None),
    ("Aditya Bansal", None, "aditya.bansal@example.com"),
    ("Meera Nair", "90000 12345", "meera.nair@example.com"),
    ("Farhan Qureshi", "+91 97111 23344", None),
]
PARENTS = [("Sunita Joshi", "Aarav Joshi (Class 9)", "98290 11122"), ("Deepak Malhotra", "Ishita Malhotra (Class 11)", "+91 94130 55443"),
           ("Lakshmi Menon", "Karthik Menon (Class 10)", "99470 66789"), ("Harpreet Kaur", "Simran Kaur (Class 12)", "98140 22331")]

ITEMS = {
    "design": [("Logo design (3 concepts)", 8000, 18000, 1), ("Social media post designs", 600, 1200, 10),
               ("Brand style guide", 6000, 12000, 1), ("Packaging label design", 3500, 7000, 2), ("Revisions (per round)", 1000, 2000, 2)],
    "dev": [("Website development - 5 pages", 25000, 45000, 1), ("Bug fixes and maintenance (hours)", 800, 1500, 12),
            ("Payment gateway integration", 8000, 15000, 1), ("Hosting setup and deployment", 2500, 5000, 1), ("Landing page", 6000, 12000, 1)],
    "consult": [("Strategy consulting (hours)", 2500, 5000, 6), ("Market research report", 15000, 30000, 1),
                ("Blog articles (1,000 words)", 1500, 3000, 6), ("Workshop facilitation (half day)", 10000, 20000, 1), ("SEO audit", 7000, 12000, 1)],
    "tutor": [("Mathematics tuition - classes", 500, 900, 12), ("Physics tuition - classes", 600, 1000, 8),
              ("Chemistry doubt sessions", 500, 800, 6), ("Mock test and evaluation", 800, 1500, 2), ("Study material", 500, 1500, 1)],
    "media": [("Video editing - YouTube videos", 2500, 5000, 4), ("Thumbnail design", 300, 700, 4),
              ("Product photography (half day)", 8000, 15000, 1), ("Reel editing", 1200, 2500, 6), ("Colour grading", 3000, 6000, 1)],
}
NUMBER_STYLES = ["INV-{y}-{n:03d}", "{ini}/{fy}/{n:03d}", "#{n:04d}", "{ini}-{n}", "INV{n:05d}", "{ini}-{mon}-{n:02d}"]
DATE_STYLES = ["%d/%m/%Y", "%d %b %Y", "%Y-%m-%d", "%d-%b-%y", "%B %d, %Y", "%d.%m.%Y"]
AMOUNT_STYLES = ["rupee", "rs", "inr", "plain"]


def inr(x: float, style: str = "rupee", decimals: bool = True) -> str:
    whole = int(round(x * 100)) // 100
    paise = int(round(x * 100)) % 100
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        parts.insert(0, head) if head else None
        s = ",".join(parts + [tail])
    body = s + (f".{paise:02d}" if decimals else "")
    return {"rupee": f"₹{body}", "rs": f"Rs. {body}" + ("" if decimals else "/-"), "inr": f"INR {body}", "plain": body}[style]


@dataclass
class Spec:
    idx: int
    layout: str
    fmt: str
    problem: str | None = None
    issuer: tuple = ()
    client: dict = field(default_factory=dict)
    number: str = ""
    inv_date: date = None
    due: date | None = None
    terms: int | None = None
    items: list = field(default_factory=list)   # (desc, qty, rate, printed_amount)
    subtotal: float = 0
    tax_lines: list = field(default_factory=list)  # (label, amount)
    total: float = 0
    date_style: str = "%d/%m/%Y"
    amount_style: str = "rupee"
    extra: dict = field(default_factory=dict)

    @property
    def tax(self):
        return round(sum(a for _, a in self.tax_lines), 2) if self.tax_lines else None

    def d(self, x: date) -> str:
        return x.strftime(self.date_style)

    def a(self, x: float) -> str:
        return inr(x, self.amount_style)


# ------------------------------------------------------------------ building specs
ROLE_FOR_LAYOUT = {"classic": ["design", "dev", "consult", "media"], "minimal": ["design", "media", "consult"],
                   "gst": ["dev", "consult", "design"], "tutor": ["tutor"], "letter": ["consult", "dev"],
                   "handwritten": ["tutor", "media"], "whatsapp": ["media", "design", "tutor"], "email": ["dev", "consult"]}


def build_spec(rng: random.Random, idx: int, layout: str, fmt: str, problem: str | None,
               today: date, due_window=(4, 40)) -> Spec:
    s = Spec(idx, layout, fmt, problem)
    role = rng.choice(ROLE_FOR_LAYOUT[layout])
    s.issuer = rng.choice(ISSUERS[role])
    s.extra["role"] = role
    if layout in ("tutor", "handwritten") and role == "tutor":
        parent, student, phone = rng.choice(PARENTS)
        s.client = {"name": parent, "phone": phone, "email": None, "student": student, "gstin": None}
    elif rng.random() < 0.6 or layout == "gst":
        n, p, e, g = rng.choice(BUSINESS_CLIENTS)
        s.client = {"name": n, "phone": p, "email": e, "gstin": g}
    else:
        n, p, e = rng.choice(PERSON_CLIENTS)
        s.client = {"name": n, "phone": p, "email": e, "gstin": None}
    ini = "".join(w[0] for w in s.issuer[0].split()).upper()
    n = rng.randint(7, 240)
    s.inv_date = today - timedelta(days=rng.randint(1, 25))
    s.number = rng.choice(NUMBER_STYLES).format(y=s.inv_date.year, n=n, ini=ini, fy="26-27",
                                                mon=s.inv_date.strftime("%b").upper())
    s.date_style = rng.choice(DATE_STYLES)
    s.amount_style = rng.choice(AMOUNT_STYLES)

    # dates
    if problem == "past_due":
        s.due = today - timedelta(days=rng.randint(3, 10))
        s.inv_date = s.due - timedelta(days=rng.choice([7, 10, 15]))
    elif problem == "net_terms":
        s.terms = rng.choice([15, 30])
        s.due = None
        while s.inv_date + timedelta(days=s.terms) <= today:
            s.inv_date += timedelta(days=5)
    elif problem == "missing_due":
        s.due = None
    else:
        s.due = today + timedelta(days=rng.randint(*due_window))

    # items
    k = rng.randint(1, 3) if layout != "handwritten" else rng.randint(1, 2)
    picks = rng.sample(ITEMS[role], k)
    for desc, lo, hi, q in picks:
        qty = q if q == 1 else rng.choice([q, q - 1, q + 2, max(1, q // 2)])
        rate = rng.randrange(lo, hi + 1, 100 if hi > 2000 else 50)
        s.items.append([desc, qty, rate, qty * rate])
    if problem == "high_amount":
        s.items[0][2] = rng.randrange(55000, 95000, 500)
        s.items[0][1] = 1
        s.items[0][3] = s.items[0][2]
    if problem == "boundary_50k":
        s.items = [["Website redesign - fixed fee", 1, 50000, 50000]]
    if problem != "high_amount":  # keep ordinary invoices below the limit
        while sum(i[3] for i in s.items) * 1.18 > 48000 and len(s.items) > 1:
            s.items.pop()
        if sum(i[3] for i in s.items) * 1.18 > 48000 and problem != "boundary_50k":
            s.items[0][2] = rng.randrange(9000, 30000, 500)
            s.items[0][3] = s.items[0][1] * s.items[0][2]
    if problem == "line_mismatch":
        it = s.items[0]
        if it[1] == 1:
            it[1] = 2
        it[3] = it[1] * it[2] - rng.choice([500, 1000, 1500])  # printed amount is wrong
    s.subtotal = sum(i[3] for i in s.items)

    # tax
    with_gst = layout == "gst" or (layout in ("classic", "letter", "email") and rng.random() < 0.5)
    if problem == "boundary_50k":
        with_gst = False
    if with_gst:
        if layout == "gst" and rng.random() < 0.7:
            half = round(s.subtotal * 0.09, 2)
            s.tax_lines = [("CGST @ 9%", half), ("SGST @ 9%", half)]
        else:
            s.tax_lines = [("GST @ 18%", round(s.subtotal * 0.18, 2))]
    elif layout in ("minimal",) and rng.random() < 0.4:
        s.tax_lines = [("GST (not registered)", 0.0)]
    s.total = round(s.subtotal + (s.tax or 0), 2)
    if problem == "total_mismatch":
        s.total = s.total + rng.choice([1000, -500, 900, 2000])
    return s


def ground_truth(s: Spec) -> dict:
    due = s.due if s.due else (s.inv_date + timedelta(days=s.terms) if s.terms else None)
    return {
        "client_name": s.client["name"], "client_phone": s.client.get("phone"), "client_email": s.client.get("email"),
        "invoice_number": s.number, "invoice_date": s.inv_date.isoformat(),
        "due_date": due.isoformat() if due else None,
        "line_items": [{"description": d, "quantity": q, "rate": r, "amount": a} for d, q, r, a in s.items],
        "subtotal": s.subtotal, "tax": s.tax, "total": s.total,
    }


# ------------------------------------------------------------------ PDF layouts
class Pen:
    def __init__(self, c: canvas.Canvas):
        self.c = c

    def t(self, x, y, text, size=10, font="Body", right=False, center=False):
        self.c.setFont(font, size)
        if right:
            self.c.drawRightString(x, y, text)
        elif center:
            self.c.drawCentredString(x, y, text)
        else:
            self.c.drawString(x, y, text)


def issuer_block(p: Pen, s: Spec, x, y, gst=True):
    name, biz, city, phone, email, upi, gstin = s.issuer
    p.t(x, y, biz, 15, "Bold")
    lines = [name, f"{city}, India", f"Phone: {phone}", f"Email: {email}"]
    if gst and gstin:
        lines.append(f"GSTIN: {gstin}")
    for i, ln in enumerate(lines):
        p.t(x, y - 16 - 13 * i, ln, 9)


def client_lines(s: Spec, gst=True) -> list[str]:
    c = s.client
    out = [c["name"]]
    if c.get("student"):
        out.append(f"Student: {c['student']}")
    if c.get("phone"):
        out.append(f"Mobile: {c['phone']}")
    if c.get("email"):
        out.append(f"Email: {c['email']}")
    if gst and c.get("gstin"):
        out.append(f"GSTIN: {c['gstin']}")
    return out


def due_line(s: Spec) -> str | None:
    if s.due:
        return s.d(s.due)
    if s.terms:
        return None
    return None


def footer(p: Pen, s: Spec, y=95):
    name, biz, city, phone, email, upi, gstin = s.issuer
    p.t(50, y, "Payment details", 9, "Bold")
    p.t(50, y - 13, f"UPI: {upi}   |   Bank: HDFC Bank, A/c 50100{sum(ord(ch) * 7919 for ch in name) % 10**7:07d}, IFSC HDFC0001234", 8)
    if s.terms:
        p.t(50, y - 26, f"Payment terms: Net {s.terms} days from invoice date.", 8)
    p.t(50, y - 45, "Thank you for your business!", 9)


def totals_block(p: Pen, s: Spec, x_label, x_val, y):
    rows = [("Subtotal", s.subtotal)] + list(s.tax_lines)
    for label, val in rows:
        p.t(x_label, y, label, 10)
        p.t(x_val, y, s.a(val), 10, right=True)
        y -= 15
    p.c.line(x_label, y + 9, x_val, y + 9)
    p.t(x_label, y - 4, "Total Amount Due" if s.idx % 2 else "Grand Total", 11, "Bold")
    p.t(x_val, y - 4, s.a(s.total), 11, "Bold", right=True)
    return y - 20


def draw_classic(c, s: Spec, title="INVOICE"):
    W, H = A4
    p = Pen(c)
    issuer_block(p, s, 50, H - 60, gst=bool(s.tax_lines))
    p.t(W - 50, H - 60, title, 22, "Bold", right=True)
    meta = [("Invoice No:", s.number), ("Invoice Date:", s.d(s.inv_date))]
    if s.due:
        meta.append(("Due Date:", s.d(s.due)))
    for i, (k, v) in enumerate(meta):
        p.t(W - 160, H - 90 - 14 * i, k, 9, "Bold")
        p.t(W - 50, H - 90 - 14 * i, v, 9, right=True)
    y = H - 175
    p.t(50, y, "Bill To:", 10, "Bold")
    for i, ln in enumerate(client_lines(s)):
        p.t(50, y - 14 - 13 * i, ln, 10)
    y -= 100
    cols = [50, 330, 390, 470, W - 50]
    c.setFillGray(0.9)
    c.rect(50, y - 5, W - 100, 18, fill=1, stroke=0)
    c.setFillGray(0)
    for x, h in zip(cols, ["Description", "Qty", "Rate", "Amount"]):
        p.t(x + 4 if h == "Description" else x + 50 if h != "Amount" else W - 54, y, h, 10, "Bold",
            right=h != "Description")
    y -= 20
    for d, q, r, a in s.items:
        p.t(54, y, d, 10)
        p.t(cols[1] + 50, y, str(q), 10, right=True)
        p.t(cols[2] + 70, y, s.a(r), 10, right=True)
        p.t(W - 54, y, s.a(a), 10, right=True)
        c.setStrokeGray(0.8)
        c.line(50, y - 6, W - 50, y - 6)
        c.setStrokeGray(0)
        y -= 20
    totals_block(p, s, 340, W - 54, y - 15)
    footer(p, s)


def draw_minimal(c, s: Spec):
    W, H = A4
    p = Pen(c)
    name, biz, city, phone, email, upi, gstin = s.issuer
    p.t(60, H - 70, name, 20, "Serif")
    p.t(60, H - 88, f"{biz} · {city} · {phone} · {email}", 8)
    c.line(60, H - 98, W - 60, H - 98)
    p.t(60, H - 125, f"Invoice {s.number}", 13, "Bold")
    p.t(60, H - 142, f"Issued on {s.d(s.inv_date)}" + (f"   ·   Payment due by {s.d(s.due)}" if s.due else ""), 10)
    p.t(60, H - 175, "BILLED TO", 8, "Bold")
    for i, ln in enumerate(client_lines(s, gst=False)):
        p.t(60, H - 190 - 13 * i, ln, 10)
    y = H - 270
    for d, q, r, a in s.items:
        p.t(60, y, d, 10)
        p.t(60, y - 12, f"{q} × {s.a(r)}", 8)
        p.t(W - 60, y, s.a(a), 10, right=True)
        y -= 34
    c.line(300, y + 10, W - 60, y + 10)
    y -= 6
    p.t(300, y, "Subtotal", 10)
    p.t(W - 60, y, s.a(s.subtotal), 10, right=True)
    for label, v in s.tax_lines:
        y -= 15
        p.t(300, y, label, 10)
        p.t(W - 60, y, s.a(v), 10, right=True)
    y -= 22
    p.t(300, y, "Total due", 13, "Bold")
    p.t(W - 60, y, s.a(s.total), 13, "Bold", right=True)
    p.t(60, 120, f"Pay via UPI to {upi}", 9)
    if s.terms:
        p.t(60, 106, f"Terms: payable within {s.terms} days of the invoice date.", 9)


def draw_gst(c, s: Spec):
    W, H = A4
    p = Pen(c)
    p.t(W / 2, H - 45, "TAX INVOICE", 16, "Bold", center=True)
    c.rect(40, 60, W - 80, H - 120)
    issuer_block(p, s, 50, H - 80)
    meta = [("Invoice No.", s.number), ("Date", s.d(s.inv_date)), ("Place of supply", s.issuer[2])]
    if s.due:
        meta.insert(2, ("Due date", s.d(s.due)))
    for i, (k, v) in enumerate(meta):
        p.t(W - 220, H - 80 - 14 * i, f"{k}: {v}", 9)
    c.line(40, H - 160, W - 40, H - 160)
    p.t(50, H - 177, "Details of Recipient (Billed to)", 9, "Bold")
    for i, ln in enumerate(client_lines(s)):
        p.t(50, H - 192 - 12 * i, ln, 9)
    y = H - 270
    heads = [("Sr", 50), ("Description of Service", 75), ("SAC", 300), ("Qty", 360), ("Rate", 430), ("Taxable Value", W - 50)]
    c.line(40, y + 14, W - 40, y + 14)
    for h, x in heads:
        p.t(x, y, h, 9, "Bold", right=h in ("Qty", "Rate", "Taxable Value"))
    c.line(40, y - 6, W - 40, y - 6)
    y -= 22
    for i, (d, q, r, a) in enumerate(s.items, 1):
        for val, x, right in ((str(i), 50, False), (d, 75, False), ("998314" if "dev" in s.extra["role"] else "998399", 300, False),
                              (str(q), 360, True), (s.a(r), 430, True), (s.a(a), W - 50, True)):
            p.t(x, y, val, 9, right=right)
        y -= 18
    c.line(40, y + 6, W - 40, y + 6)
    y = totals_block(p, s, 330, W - 50, y - 12)
    words = f"Amount in words: Rupees {int(s.total):,} only".replace(",", " ")
    p.t(50, y - 10, words, 8)
    footer(p, s, y=130)
    p.t(W - 50, 75, f"For {s.issuer[1]} - Authorised Signatory", 8, right=True)


def draw_tutor(c, s: Spec):
    W, H = A4
    p = Pen(c)
    name, biz, city, phone, email, upi, gstin = s.issuer
    p.t(W / 2, H - 60, biz, 18, "Bold", center=True)
    p.t(W / 2, H - 76, f"{city} · {phone} · {email}", 9, center=True)
    p.t(W / 2, H - 105, "TUITION FEE INVOICE", 12, "Bold", center=True)
    rows = [("Invoice number", s.number), ("Date", s.d(s.inv_date)), ("Parent / Guardian", s.client["name"]),
            ("Student", s.client.get("student") or "-"), ("Contact", s.client.get("phone") or s.client.get("email") or "-"),
            ("Fee period", (s.inv_date.replace(day=1) - timedelta(days=1)).strftime("%B %Y"))]
    if s.due:
        rows.append(("Please pay by", s.d(s.due)))
    y = H - 140
    for k, v in rows:
        p.t(90, y, k, 10, "Bold")
        p.t(240, y, v, 10)
        y -= 17
    y -= 15
    p.t(90, y, "Particulars", 10, "Bold")
    p.t(W - 90, y, "Amount", 10, "Bold", right=True)
    y -= 18
    for d, q, r, a in s.items:
        p.t(90, y, f"{d} ({q} @ {s.a(r)})", 10)
        p.t(W - 90, y, s.a(a), 10, right=True)
        y -= 16
    c.line(90, y + 6, W - 90, y + 6)
    y -= 10
    if len(s.items) > 1 or s.tax_lines:
        p.t(90, y, "Subtotal", 10)
        p.t(W - 90, y, s.a(s.subtotal), 10, right=True)
        y -= 16
    p.t(90, y, "Total fee payable", 12, "Bold")
    p.t(W - 90, y, s.a(s.total), 12, "Bold", right=True)
    p.t(90, y - 40, f"UPI: {upi}. Kindly share a screenshot after payment.", 9)
    p.t(90, y - 54, f"- {name}", 9)


def draw_letter(c, s: Spec):
    W, H = A4
    p = Pen(c)
    name, biz, city, phone, email, upi, gstin = s.issuer
    p.t(60, H - 60, biz, 14, "Serif")
    p.t(60, H - 76, f"{city} | {phone} | {email}", 8)
    p.t(60, H - 110, s.d(s.inv_date), 10)
    p.t(60, H - 135, "To,", 10)
    for i, ln in enumerate(client_lines(s, gst=False)):
        p.t(60, H - 150 - 13 * i, ln, 10)
    y = H - 225
    p.t(60, y, f"Subject: Invoice no. {s.number} for professional services", 10, "Bold")
    para = [f"Dear {s.client['name'].split()[0]},", "",
            "Thank you for the opportunity to work with you. Please find the details of my fees below:"]
    for ln in para:
        y -= 16
        p.t(60, y, ln, 10)
    y -= 8
    for d, q, r, a in s.items:
        y -= 16
        p.t(80, y, f"•  {d}: {q} x {s.a(r)} = {s.a(a)}", 10)
    y -= 24
    tax_text = "".join(f", plus {lbl} of {s.a(v)}" for lbl, v in s.tax_lines)
    p.t(60, y, f"The fees come to {s.a(s.subtotal)}{tax_text}, making a total of {s.a(s.total)}.", 10)
    y -= 16
    if s.due:
        p.t(60, y, f"I would be grateful if the payment could be made on or before {s.d(s.due)}.", 10)
    elif s.terms:
        p.t(60, y, f"Payment is due within {s.terms} days of the date of this invoice.", 10)
    y -= 16
    p.t(60, y, f"You can pay by UPI ({upi}) or bank transfer.", 10)
    p.t(60, y - 40, "Warm regards,", 10)
    p.t(60, y - 56, name, 10)


LAYOUTS = {"classic": draw_classic, "minimal": draw_minimal, "gst": draw_gst, "tutor": draw_tutor, "letter": draw_letter}


def render_pdf(s: Spec) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)
    c.setTitle("Invoice")
    LAYOUTS[s.layout](c, s)
    c.showPage()
    c.save()
    return buf.getvalue()


def pdf_to_image(pdf: bytes, dpi: int) -> Image.Image:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return doc.pages[0].to_image(resolution=dpi).original.convert("RGB")


# ------------------------------------------------------------------ images
def handwritten_image(s: Spec, rng: random.Random) -> Image.Image:
    W, H = 1100, 1450
    img = Image.new("RGB", (W, H), (250, 246, 232))
    d = ImageDraw.Draw(img)
    for y in range(150, H, 52):
        d.line([(40, y), (W - 40, y)], fill=(170, 195, 225), width=2)
    d.line([(110, 0), (110, H)], fill=(230, 150, 150), width=2)
    f_big = ImageFont.truetype(str(FONT_DIR / "Inkfree.ttf"), 54)
    f = ImageFont.truetype(str(FONT_DIR / "Inkfree.ttf"), 38)
    ink = (25, 35, 110)
    name, biz, city, phone, email, upi, gstin = s.issuer
    lines = [(f_big, f"{biz}"), (f, f"{name}  Ph {phone}"), (f, ""),
             (f, f"BILL No. {s.number}        Date: {s.d(s.inv_date)}"),
             (f, f"To: {s.client['name']}")]
    if s.client.get("student"):
        lines.append((f, f"(for {s.client['student']})"))
    if s.client.get("phone"):
        lines.append((f, f"Mob: {s.client['phone']}"))
    if s.client.get("email"):
        lines.append((f, f"Email: {s.client['email']}"))
    lines.append((f, ""))
    for dsc, q, r, a in s.items:
        lines.append((f, f"{dsc}"))
        lines.append((f, f"      {q} x {inr(r, 'plain', False)} = {inr(a, 'plain', False)}"))
    lines.append((f, ""))
    lines.append((f_big, f"TOTAL = Rs {inr(s.total, 'plain', False)}/-"))
    if s.due:
        lines.append((f, f"Please pay by {s.d(s.due)}"))
    elif s.terms:
        lines.append((f, f"Pay within {s.terms} days pls"))
    lines.append((f, f"GPay / UPI: {upi}"))
    y = 95
    for font, text in lines:
        x = 130 + rng.randint(-6, 6)
        d.text((x, y + rng.randint(-3, 3)), text, font=font, fill=ink)
        y += 52
    return img


def degrade_photo(img: Image.Image, rng: random.Random) -> Image.Image:
    img = img.convert("RGB")
    w, h = img.size
    # table background + slight rotation, like a photo taken on a desk
    img = img.rotate(rng.uniform(-3.5, 3.5), expand=True, fillcolor=(120, 105, 90), resample=Image.BICUBIC)
    w, h = img.size
    dx, dy = int(w * 0.03), int(h * 0.03)
    quad = (rng.randint(0, dx), rng.randint(0, dy), rng.randint(0, dx), h - rng.randint(0, dy),
            w - rng.randint(0, dx), h - rng.randint(0, dy), w - rng.randint(0, dx), rng.randint(0, dy))
    img = img.transform((w, h), Image.QUAD, quad, resample=Image.BICUBIC)
    # uneven lighting
    shade = Image.linear_gradient("L").resize((w, h)).rotate(rng.choice([0, 90, 180, 270]))
    shade = shade.point(lambda v: 150 + v * 105 // 255)
    img = Image.composite(img, Image.new("RGB", (w, h), (60, 55, 50)), shade)
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.7, 0.9))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.6, 1.3)))
    noise = Image.effect_noise((w, h), rng.uniform(12, 22)).convert("RGB")
    img = Image.blend(img, noise, 0.08)
    scale = rng.uniform(0.55, 0.7)
    return img.resize((int(w * scale), int(h * scale)))


def scan_effect(img: Image.Image, rng: random.Random) -> Image.Image:
    img = img.convert("L").rotate(rng.uniform(-1.2, 1.2), expand=False, fillcolor=255)
    noise = Image.effect_noise(img.size, 30)
    img = Image.blend(img, noise, 0.06)
    img = ImageEnhance.Contrast(img).enhance(1.4)
    return img.point(lambda v: 255 if v > 200 else v)


def save_jpg(img, path, rng):
    img.save(path, "JPEG", quality=rng.randint(30, 50))


# ------------------------------------------------------------------ text formats
def whatsapp_text(s: Spec) -> str:
    name, biz, city, phone, email, upi, gstin = s.issuer
    first = s.client["name"].split()[0]
    lines = [f"Hi {first}! Sharing the invoice for this month's work 🙂", "",
             f"*Invoice no:* {s.number}", f"Date: {s.d(s.inv_date)}",
             f"Bill to: {s.client['name']}" + (f" ({s.client['phone']})" if s.client.get("phone") else ""), ""]
    if s.client.get("email"):
        lines.insert(5, f"Email: {s.client['email']}")
    for d, q, r, a in s.items:
        lines.append(f"- {d}: {q} x {inr(r, 'rs', False)} = {inr(a, 'rs', False)}")
    if s.tax_lines:
        lines.append(f"Subtotal: {inr(s.subtotal, 'rs', False)}")
        for lbl, v in s.tax_lines:
            lines.append(f"{lbl}: {inr(v, 'rs', False)}")
    lines.append(f"*Total: {inr(s.total, 'rs', False)}*")
    if s.due:
        lines.append(f"Please pay by {s.d(s.due)} 🙏")
    lines += [f"UPI: {upi}", "", f"Thanks, {name.split()[0]}"]
    return "\n".join(lines)


def email_text(s: Spec) -> str:
    name, biz, city, phone, email, upi, gstin = s.issuer
    c = s.client
    lines = [f"From: {name} <{email}>", f"To: {c.get('email') or 'client'}",
             f"Subject: Invoice {s.number} - {biz}", "",
             f"Dear {c['name']},", "", "Please find my invoice below.", "",
             f"Invoice number : {s.number}", f"Invoice date   : {s.d(s.inv_date)}"]
    if s.due:
        lines.append(f"Due date       : {s.d(s.due)}")
    lines += ["", "Bill to:", c["name"]]
    if c.get("phone"):
        lines.append(f"Phone: {c['phone']}")
    if c.get("email"):
        lines.append(f"Email: {c['email']}")
    lines += ["", f"{'Item':<40}{'Qty':>5}{'Rate':>14}{'Amount':>14}"]
    for d, q, r, a in s.items:
        lines.append(f"{d:<40}{q:>5}{s.a(r):>14}{s.a(a):>14}")
    lines += ["", f"Subtotal: {s.a(s.subtotal)}"]
    for lbl, v in s.tax_lines:
        lines.append(f"{lbl}: {s.a(v)}")
    lines += [f"Total payable: {s.a(s.total)}", ""]
    if s.terms:
        lines.append(f"Payment terms: Net {s.terms}.")
    lines += [f"UPI: {upi}", "", "Regards,", name, f"{biz} | {phone}"]
    return "\n".join(lines)


# ------------------------------------------------------------------ the test set
SPECS = [
    (1, "classic", "pdf", None), (2, "minimal", "pdf", None), (3, "gst", "pdf", None), (4, "tutor", "pdf", None),
    (5, "letter", "pdf", "net_terms"), (6, "classic", "pdf", "total_mismatch"), (7, "minimal", "pdf", "missing_due"),
    (8, "gst", "pdf", "high_amount"), (9, "classic", "pdf", "past_due"), (10, "classic", "pdf", "duplicate"),
    (11, "tutor", "pdf", None), (12, "gst", "pdf", "boundary_50k"), (13, "minimal", "pdf", None), (14, "letter", "pdf", None),
    (15, "classic", "png", None), (16, "gst", "png", None), (17, "minimal", "png", None), (18, "tutor", "png", None),
    (19, "classic", "png", "line_mismatch"), (20, "minimal", "png", "duplicate"), (21, "letter", "png", None),
    (22, "gst", "png", None),
    (23, "classic", "photo", None), (24, "minimal", "photo", None), (25, "gst", "photo", "total_mismatch"),
    (26, "tutor", "photo", "past_due"), (27, "handwritten", "photo", None), (28, "handwritten", "photo", None),
    (29, "handwritten", "photo", "net_terms"), (30, "classic", "photo", None),
    (31, "classic", "scan", None), (32, "gst", "scan", "high_amount"), (33, "tutor", "scan", None), (34, "minimal", "scan", None),
    (35, "whatsapp", "txt", None), (36, "whatsapp", "txt", "missing_due"), (37, "email", "txt", None),
    (38, "whatsapp", "txt", None), (39, "email", "txt", None), (40, "whatsapp", "txt", None),
]
QUALITY = {"pdf": "clean", "txt": "clean", "png": "clean", "scan": "medium", "photo": "low"}
DUPLICATE_OF = {10: 1, 20: 13}
EXT = {"pdf": ".pdf", "scan": ".pdf", "png": ".png", "photo": ".jpg", "txt": ".txt"}


def write_invoice(s: Spec, path: Path, rng: random.Random) -> None:
    if s.fmt == "txt":
        path.write_text(whatsapp_text(s) if s.layout == "whatsapp" else email_text(s), encoding="utf-8")
        return
    if s.layout == "handwritten":
        save_jpg(degrade_photo(handwritten_image(s, rng), rng), path, rng)
        return
    pdf = render_pdf(s)
    if s.fmt == "pdf":
        path.write_bytes(pdf)
    elif s.fmt == "png":
        pdf_to_image(pdf, 130).save(path, "PNG")
    elif s.fmt == "photo":
        save_jpg(degrade_photo(pdf_to_image(pdf, 150), rng), path, rng)
    elif s.fmt == "scan":
        scan_effect(pdf_to_image(pdf, 150), rng).convert("RGB").save(path, "PDF", resolution=150)


def build_test_set():
    rng = random.Random(20261211)
    OUT_INV.mkdir(parents=True, exist_ok=True)
    OUT_GT.mkdir(parents=True, exist_ok=True)
    specs: dict[int, Spec] = {}
    existing: set[str] = set()
    manifest = []
    for idx, layout, fmt, problem in SPECS:
        s = build_spec(rng, idx, layout, fmt, problem, EVAL_TODAY)
        if problem == "duplicate":
            s.number = specs[DUPLICATE_OF[idx]].number
        specs[idx] = s
        fname = f"inv_{idx:02d}{EXT[fmt]}"
        write_invoice(s, OUT_INV / fname, rng)
        gt = ground_truth(s)
        flags = sorted({c.code for c in run_checks(InvoiceData.from_dict(gt), today=EVAL_TODAY, existing_numbers=existing)})
        existing.add(normalize_invoice_number(s.number))
        record = {"file": fname, "layout": layout, "format": fmt, "quality": QUALITY[fmt],
                  "seeded_problem": problem if problem not in ("net_terms", "boundary_50k") else None,
                  "note": {"net_terms": "no due date printed; due date = invoice date + payment terms",
                           "boundary_50k": "exactly Rs 50,000: must NOT be flagged as high amount"}.get(problem),
                  "expected_flags": flags, "fields": gt}
        (OUT_GT / f"inv_{idx:02d}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        manifest.append({k: record[k] for k in ("file", "layout", "format", "quality", "seeded_problem", "expected_flags")})
    (OUT_GT / "manifest.json").write_text(json.dumps({"eval_today": EVAL_TODAY.isoformat(), "invoices": manifest},
                                                     indent=1), encoding="utf-8")
    return manifest


def build_samples():
    """Demo samples for the app. Due dates far enough ahead that 'past due' won't trigger during a demo."""
    rng = random.Random(7)
    OUT_SAMPLES.mkdir(parents=True, exist_ok=True)
    sample_today = date(2026, 12, 10)
    plan = [("sample_1_clean_invoice.pdf", "classic", "pdf", None),
            ("sample_2_phone_photo.jpg", "minimal", "photo", None),
            ("sample_3_whatsapp_text.txt", "whatsapp", "txt", None),
            ("sample_4_totals_dont_add_up.pdf", "gst", "pdf", "total_mismatch"),
            ("sample_5_large_amount.png", "gst", "png", "high_amount")]
    truths = {}
    for i, (fname, layout, fmt, problem) in enumerate(plan, 1):
        s = build_spec(rng, 100 + i, layout, fmt, problem, sample_today, due_window=(100, 115))
        s.number = f"PN-DEMO-{i:03d}" if i != 3 else f"WA-{i:03d}"
        write_invoice(s, OUT_SAMPLES / fname, rng)
        truths[fname] = ground_truth(s)
    (ROOT / "data" / "samples_ground_truth.json").write_text(json.dumps(truths, indent=2, ensure_ascii=False),
                                                             encoding="utf-8")


if __name__ == "__main__":
    m = build_test_set()
    build_samples()
    from collections import Counter
    print("test set:", len(m), Counter(r["format"] for r in m))
    print("seeded problems:", sum(1 for r in m if r["seeded_problem"]))
    print("invoices with expected flags:", sum(1 for r in m if r["expected_flags"]),
          Counter(f for r in m for f in r["expected_flags"]))
