"""A simple rule-based (regex) invoice reader. No AI.

Two uses:
  1. Demo mode: when there is no AI key and no pre-recorded result, the app still works.
  2. Evaluation baseline: it answers "do we even need AI for extraction?" by showing how far
     plain rules get on the same test set.

It can only read text (text PDFs and pasted text). It cannot read images at all, because
that needs OCR or a vision model.
"""
from __future__ import annotations

import re
import time

from .dates import iso, parse_date
from .models import REQUIRED_FIELDS, ExtractionResult, InvoiceData, LineItem
from .money import parse_amount
from .readers import ReadInput

_AMT = r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)"
_PHONE = re.compile(r"(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_CLIENT_MARKER = re.compile(r"(?im)^\s*(?:bill(?:ed)?\s*to|invoice\s*to|client(?:\s*name)?|to)\s*[:\-]?\s*(.*)$")


def _first(pattern: str, text: str, flags=re.I | re.M):
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _amount_line(label: str, text: str):
    """Last amount on a line that starts with the label (e.g. 'Total')."""
    value = None
    for m in re.finditer(rf"(?im)^\s*{label}\b[^\n\d₹]*{_AMT}\s*(?:/-)?\s*$", text):
        value = parse_amount(m.group(1))
    return value


def _date_after(label: str, text: str) -> str | None:
    m = re.search(rf"(?im){label}\s*[:\-]?\s*([0-3]?\d[\s/.\-][A-Za-z0-9]+[\s/.\-,]+\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}})", text)
    return iso(parse_date(m.group(1))) if m else None


def baseline_extract(inp: ReadInput) -> ExtractionResult:
    start = time.perf_counter()
    text = inp.text or ""
    data = InvoiceData()
    if not text:
        res = ExtractionResult(data=data, confidence=0.0, source_kind=inp.kind, method="rule-based",
                               latency_s=round(time.perf_counter() - start, 3),
                               uncertain_fields=list(REQUIRED_FIELDS))
        res.notes.append("The rule-based reader cannot read images (no OCR).")
        return res

    data.invoice_number = _first(r"(?:invoice|inv|bill|receipt)\s*(?:no\.?|number|num|#)\s*[:\-#]?\s*([A-Z0-9][A-Z0-9\-/_]*\d[A-Z0-9\-/_]*)", text)
    data.invoice_date = _date_after(r"(?:invoice\s*date|date\s*of\s*issue|issue\s*date|bill\s*date|^\s*date)", text)
    data.due_date = _date_after(r"(?:due\s*date|payment\s*due(?:\s*date)?|due\s*by|pay(?:able)?\s*by|due\s*on)", text)
    m = re.search(r"(?i)net\s*(\d{1,3})\b|within\s*(\d{1,3})\s*days", text)
    terms = (m.group(1) or m.group(2)) if m else None
    data.payment_terms_days = int(terms) if terms and terms.isdigit() else None

    # client block: text after "Bill To" etc.
    client_block = text
    m = _CLIENT_MARKER.search(text)
    if m:
        name = m.group(1).strip()
        after = text[m.end():]
        if not name:
            nxt = [ln.strip() for ln in after.splitlines() if ln.strip()]
            name = nxt[0] if nxt else None
        data.client_name = name or None
        client_block = after
    phone = _PHONE.search(client_block)
    data.client_phone = phone.group(0) if phone else None
    email = _EMAIL.search(client_block)
    data.client_email = email.group(0) if email else None

    data.subtotal = _amount_line(r"sub\s*-?\s*total", text)
    tax_total = None
    for m in re.finditer(rf"(?im)^\s*(?:c?gst|sgst|igst|gst|tax)\b[^\n]*?{_AMT}\s*$", text):
        tax_total = (tax_total or 0) + (parse_amount(m.group(1)) or 0)
    data.tax = tax_total
    data.total = (_amount_line(r"(?:grand\s*total|total\s*(?:amount)?\s*(?:payable|due)?|amount\s*(?:payable|due)|balance\s*due)", text))

    for m in re.finditer(rf"(?im)^\s*(\d+\.?\s+)?([A-Za-z][^\n]*?)\s+(\d+(?:\.\d+)?)\s+{_AMT}\s+{_AMT}\s*$", text):
        desc = m.group(2).strip()
        if re.match(r"(?i)(sub\s*total|total|gst|cgst|sgst|igst|tax)", desc):
            continue
        data.line_items.append(LineItem(desc, float(m.group(3)), float(parse_amount(m.group(4))),
                                        float(parse_amount(m.group(5)))))

    for f in ("subtotal", "tax", "total"):
        v = getattr(data, f)
        setattr(data, f, float(v) if v is not None else None)

    found = sum(1 for f in REQUIRED_FIELDS if getattr(data, f))
    missing = [f for f in REQUIRED_FIELDS if not getattr(data, f)]
    return ExtractionResult(data=data, confidence=round(found / len(REQUIRED_FIELDS), 2),
                            uncertain_fields=missing, source_kind=inp.kind, method="rule-based",
                            raw_text=text, latency_s=round(time.perf_counter() - start, 3))
