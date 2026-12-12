"""The "stop and ask" rules. Plain, testable code - never AI.

The AI only READS the invoice. These rules decide whether PayNudge may move on or
must stop and ask the user. Two severities:

* block   - the user must fix the field(s) before a payment link can be created
            (missing required field, totals that don't add up, amount in words differs from the figures,
            not in rupees, already paid, "do not pay", several invoices in one file).
* confirm - the user must tick a box saying "I checked this" (amount over Rs 50,000,
            duplicate invoice number, due date in the past, low extraction confidence,
            amount due differs from the total, text on the document addressed to an AI).

Whatever the result, a payment link is never created without the user's explicit
confirmation of the final amount (enforced in the app and in payments.py).
"""
from __future__ import annotations

import re
from datetime import date

from . import config
from .dates import parse_date
from .models import REQUIRED_FIELDS, Check, InvoiceData
from .money import format_inr, parse_amount, rupees_to_paise, words_to_amount

FIELD_LABELS = {
    "client_name": "client name",
    "invoice_number": "invoice number",
    "invoice_date": "invoice date",
    "due_date": "due date",
    "total": "total amount",
    "contact": "client phone or email",
}
RUPEE_WORDS = {"INR", "RS", "RS.", "₹", "RUPEE", "RUPEES"}


def normalize_invoice_number(number: str | None) -> str:
    """'INV - 0042' and 'inv-0042' are the same invoice number."""
    return re.sub(r"[^a-z0-9]", "", (number or "").lower())


def _paise(value) -> int | None:
    amount = parse_amount(value)
    return None if amount is None else rupees_to_paise(amount)


def check_required(inv: InvoiceData) -> list[Check]:
    out = []
    for f in REQUIRED_FIELDS:
        value = getattr(inv, f)
        if value is None or (isinstance(value, str) and not value.strip()):
            out.append(Check("MISSING_FIELD", "block", f"The {FIELD_LABELS[f]} is missing. Please add it.", f))
    if _paise(inv.total) is not None and _paise(inv.total) <= 0:
        out.append(Check("MISSING_FIELD", "block", "The total must be more than zero.", "total"))
    if not (inv.client_phone or "").strip() and not (inv.client_email or "").strip():
        out.append(Check("MISSING_FIELD", "block",
                         "No client phone or email found. Add at least one so you can send the link.", "contact"))
    return out


_TAX_LINE = re.compile(r"^\s*(cgst|sgst|igst|utgst|gst|cess|round(ed)?\s*-?\s*off|rounding|tds)\b", re.I)


def _is_tax_line(item) -> bool:
    """Real GST invoices often list CGST / SGST / round-off as rows of the items table. They are tax, not items."""
    return bool(_TAX_LINE.match(item.description or "")) and item.quantity is None and item.rate is None


def check_totals(inv: InvoiceData) -> list[Check]:
    """line items -> subtotal -> subtotal + tax = total, all compared in paise."""
    out: list[Check] = []
    tol = config.TOTALS_TOLERANCE_PAISE
    total = _paise(inv.total)
    if total is None:
        return out  # already reported as missing

    # Effective tax rate of this invoice, for rates printed "incl. of tax" (common on Indian GST invoices)
    sub_p, tax_p = _paise(inv.subtotal), _paise(inv.tax)
    tax_rate = tax_p / sub_p if sub_p and tax_p else None

    # 1. Each line: quantity x rate = amount
    item_amounts = []
    for i, it in enumerate([it for it in inv.line_items if not _is_tax_line(it)], start=1):
        amt = _paise(it.amount)
        if amt is None and it.quantity is not None and it.rate is not None:
            amt = _paise(parse_amount(it.rate) * parse_amount(it.quantity))
        if amt is not None:
            item_amounts.append(amt)
        if it.quantity is not None and it.rate is not None and _paise(it.amount) is not None:
            expected = _paise(parse_amount(it.rate) * parse_amount(it.quantity))
            incl_tax = tax_rate is not None and abs(expected - _paise(it.amount) * (1 + tax_rate)) <= 2 * tol
            if abs(expected - _paise(it.amount)) > tol and not incl_tax:
                out.append(Check("TOTALS_MISMATCH", "block",
                                 f"Line {i}: {it.quantity} x {format_inr(_paise(it.rate))} = {format_inr(expected)}, "
                                 f"but the line says {format_inr(_paise(it.amount))}.", "line_items"))

    subtotal = _paise(inv.subtotal)
    items_sum = sum(item_amounts) if item_amounts else None

    # 2. Sum of lines = subtotal
    if items_sum is not None and subtotal is not None and abs(items_sum - subtotal) > tol:
        out.append(Check("TOTALS_MISMATCH", "block",
                         f"The line items add up to {format_inr(items_sum)}, but the subtotal says {format_inr(subtotal)}.",
                         "subtotal"))

    # 3. Subtotal + tax = total
    base = subtotal if subtotal is not None else items_sum
    tax = _paise(inv.tax) or 0
    if base is not None and abs(base + tax - total) > tol:
        out.append(Check("TOTALS_MISMATCH", "block",
                         f"{format_inr(base)} + tax {format_inr(tax)} = {format_inr(base + tax)}, "
                         f"but the total says {format_inr(total)}.", "total"))
    return out


def check_document(inv: InvoiceData) -> list[Check]:
    """Facts about the whole document that make a payment link wrong (found by testing real invoices)."""
    out = []
    cur = (inv.currency or "").strip().upper()
    if cur and cur not in RUPEE_WORDS:
        out.append(Check("NOT_INR", "block",
                         f"The amounts are in {cur}, not rupees. PayNudge only creates rupee (INR) links. "
                         "Change the currency to INR only if the amounts really are in rupees.", "currency"))
    if inv.already_paid or (inv.amount_due is not None and _paise(inv.amount_due) == 0):
        out.append(Check("ALREADY_PAID", "block",
                         "This document says it is already paid (for example 'Total paid' or a balance of 0). "
                         "A payment link would ask for money that isn't owed. Untick 'already paid' and set the "
                         "amount due only if money really is still owed.", "already_paid"))
    if inv.not_payment_request:
        out.append(Check("NOT_PAYMENT_REQUEST", "block",
                         "The document says it should not be paid this way (for example 'Please do not pay, you "
                         "will be charged automatically' or 'not a demand for payment'). A link could make your "
                         "client pay twice.", "not_payment_request"))
    if inv.invoice_count and inv.invoice_count > 1:
        out.append(Check("MULTIPLE_INVOICES", "block",
                         f"This file seems to contain {inv.invoice_count} separate invoices. Upload one invoice at "
                         "a time so each gets its own link and the right amount.", "invoice_count"))
    if inv.instructions_to_ai:
        out.append(Check("SUSPICIOUS_TEXT", "confirm",
                         "The document contains text addressed to an AI, which can be an attempt to change the "
                         "amount. PayNudge ignored it, but compare every amount with the original.", None))
    return out


def check_amount_due(inv: InvoiceData) -> list[Check]:
    due, total = _paise(inv.amount_due), _paise(inv.total)
    if due and total is not None and abs(due - total) > config.TOTALS_TOLERANCE_PAISE:
        return [Check("AMOUNT_DUE_DIFFERS", "confirm",
                      f"The invoice total is {format_inr(total)}, but the amount due is {format_inr(due)} "
                      "(for example after TDS, an advance or a part payment). The link will ask for "
                      f"{format_inr(due)}.", "amount_due")]
    return []


def check_amount_in_words(inv: InvoiceData) -> list[Check]:
    words = words_to_amount(inv.amount_in_words)
    if words is None:
        return []
    w = rupees_to_paise(words)
    tol = config.TOTALS_TOLERANCE_PAISE
    candidates = [p for p in (_paise(inv.total), _paise(inv.amount_due)) if p is not None]
    if candidates and all(abs(w - p) > tol for p in candidates):
        return [Check("WORDS_MISMATCH", "block",
                      f"The amount in words ('{inv.amount_in_words}' = {format_inr(w)}) does not match the total in "
                      f"figures ({format_inr(candidates[0])}). Check the original and correct one of them.", "total")]
    return []


def check_readable(source_px: int | None) -> list[Check]:
    """A stress test showed the AI inventing a whole invoice from a 150-pixel photo. Don't let it try."""
    if source_px is not None and source_px < config.MIN_IMAGE_PX:
        return [Check("IMAGE_TOO_SMALL", "block",
                      f"The photo is only {source_px} pixels across, too small to read amounts reliably. "
                      "Upload a clearer photo or the PDF, or paste the text.", None)]
    return []


def check_high_amount(inv: InvoiceData) -> list[Check]:
    total = _paise(inv.amount_to_request())
    limit = config.HIGH_AMOUNT_LIMIT_RUPEES * 100
    if total is not None and total > limit:
        return [Check("HIGH_AMOUNT", "confirm",
                      f"The amount {format_inr(total)} is above {format_inr(limit)}. Please double-check it.", "total")]
    return []


def check_duplicate(inv: InvoiceData, existing_numbers: set[str]) -> list[Check]:
    norm = normalize_invoice_number(inv.invoice_number)
    if norm and norm in existing_numbers:
        return [Check("DUPLICATE", "confirm",
                      f"Invoice number {inv.invoice_number} already exists in PayNudge. Is this a different invoice?",
                      "invoice_number")]
    return []


def check_past_due(inv: InvoiceData, today: date) -> list[Check]:
    due = parse_date(inv.due_date)
    if due is not None and due < today:
        return [Check("PAST_DUE", "confirm",
                      f"The due date {due.strftime('%d %b %Y')} is already in the past. Is it correct?", "due_date")]
    return []


def check_confidence(confidence: float, uncertain_fields: list[str], grounding_issues: list[str]) -> list[Check]:
    reasons = []
    if confidence < config.LOW_CONFIDENCE_THRESHOLD:
        reasons.append(f"the AI rated its own confidence {confidence:.0%}")
    unsure_required = [f for f in uncertain_fields if f in REQUIRED_FIELDS or f in ("client_phone", "client_email")]
    if unsure_required:
        reasons.append("the AI was unsure about: " + ", ".join(sorted(set(unsure_required))))
    reasons.extend(grounding_issues)
    if reasons:
        return [Check("LOW_CONFIDENCE", "confirm",
                      "Please check the fields carefully - " + "; ".join(reasons) + ".", None)]
    return []


def grounding_issues(inv: InvoiceData, source_text: str) -> list[str]:
    """For text-based invoices: the invoice number and total we extracted should
    literally appear in the document. If not, the AI may have invented them."""
    if not source_text:
        return []
    issues = []
    flat = re.sub(r"\s+", " ", source_text)
    if inv.invoice_number and normalize_invoice_number(inv.invoice_number) not in normalize_invoice_number(flat):
        issues.append(f"invoice number '{inv.invoice_number}' was not found in the document text")
    total = parse_amount(inv.total)
    if total is not None:
        digits_in_doc = re.sub(r"[,\s]", "", flat)
        whole = str(int(total))
        if whole not in digits_in_doc:
            issues.append(f"total {format_inr(rupees_to_paise(total))} was not found in the document text")
    return issues


def run_checks(inv: InvoiceData, *, today: date, existing_numbers: set[str] | None = None,
               confidence: float = 1.0, uncertain_fields: list[str] | None = None,
               source_text: str = "", source_px: int | None = None) -> list[Check]:
    existing_numbers = existing_numbers or set()
    checks: list[Check] = []
    checks += check_readable(source_px)
    checks += check_required(inv)
    checks += check_totals(inv)
    checks += check_amount_in_words(inv)
    checks += check_document(inv)
    checks += check_amount_due(inv)
    checks += check_high_amount(inv)
    checks += check_duplicate(inv, existing_numbers)
    checks += check_past_due(inv, today)
    checks += check_confidence(confidence, uncertain_fields or [], grounding_issues(inv, source_text))
    return checks


def can_create_link(checks: list[Check], acknowledged: set[str]) -> bool:
    """Blocks must be fixed; every 'confirm' check must be acknowledged by the user."""
    if any(c.severity == "block" for c in checks):
        return False
    return all(c.code in acknowledged for c in checks if c.severity == "confirm")


def stop_codes(checks: list[Check]) -> set[str]:
    return {c.code for c in checks}
