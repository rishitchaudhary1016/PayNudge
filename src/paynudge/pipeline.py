"""Glue: file -> AI extraction -> clean-up -> stop-and-ask rules -> (user confirms) -> save."""
from __future__ import annotations

from datetime import date

from . import db
from .dates import due_from_terms, iso, parse_date
from .llm import BaseAI, cache_key
from .models import Check, ExtractionResult, InvoiceData
from .money import parse_amount, rupees_to_paise
from .readers import ReadInput
from .rules import normalize_invoice_number, run_checks


def _clean_str(v):
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def normalize(data: InvoiceData) -> tuple[InvoiceData, list[str]]:
    """Plain-code clean-up of what the AI returned. Returns notes about anything derived."""
    notes = []
    for f in ("client_name", "client_phone", "client_email", "invoice_number"):
        setattr(data, f, _clean_str(getattr(data, f)))
    if data.client_email:
        data.client_email = data.client_email.lower()
    inv_date = parse_date(data.invoice_date)
    due = parse_date(data.due_date)
    data.invoice_date = iso(inv_date) if inv_date else _clean_str(data.invoice_date)
    data.due_date = iso(due) if due else _clean_str(data.due_date)
    if not data.due_date and data.payment_terms_days and inv_date:
        data.due_date = iso(due_from_terms(inv_date, data.payment_terms_days))
        notes.append(f"Due date calculated from the payment terms (invoice date + {data.payment_terms_days} days).")
    cur = _clean_str(data.currency)
    if cur and cur.upper() in ("₹", "RS", "RS.", "RUPEE", "RUPEES"):
        cur = "INR"
    data.currency = cur.upper() if cur else None
    data.amount_in_words = _clean_str(data.amount_in_words)
    try:
        data.invoice_count = int(data.invoice_count) if data.invoice_count not in (None, "") else None
    except (TypeError, ValueError):
        data.invoice_count = None
    for f in ("subtotal", "tax", "total", "amount_due"):
        amt = parse_amount(getattr(data, f))
        setattr(data, f, float(amt) if amt is not None else None)
    if data.amount_due is not None and data.total is not None and abs(data.amount_due - data.total) < 0.005:
        data.amount_due = None   # "amount due" is only for a different amount (TDS, advance); same as total = not needed
    for it in data.line_items:
        for f in ("quantity", "rate", "amount"):
            amt = parse_amount(getattr(it, f))
            setattr(it, f, float(amt) if amt is not None else None)
    return data, notes


def extract_and_check(ai: BaseAI, inp: ReadInput, *, original: bytes | str, conn, today: date,
                      existing: set[str] | None = None) -> tuple[ExtractionResult, list[Check]]:
    result = ai.extract(inp, key=cache_key(original))
    result.source_px = inp.pixels
    result.data, notes = normalize(result.data)
    result.notes.extend(notes)
    existing = db.existing_numbers(conn) if existing is None else existing
    checks = run_checks(result.data, today=today, existing_numbers=existing, confidence=result.confidence,
                        uncertain_fields=result.uncertain_fields,
                        source_text=inp.text if inp.kind in ("pdf_text", "text") else "", source_px=inp.pixels)
    return result, checks


def recheck(data: InvoiceData, result: ExtractionResult, conn, today: date) -> list[Check]:
    """Run the rules again after the user edits fields. Confidence checks stay, because
    the user has to acknowledge them, but grounding is re-run on the edited values."""
    return run_checks(data, today=today, existing_numbers=db.existing_numbers(conn),
                      confidence=result.confidence, uncertain_fields=result.uncertain_fields,
                      source_text=result.raw_text if result.source_kind in ("pdf_text", "text") else "",
                      source_px=result.source_px)


def save_confirmed(conn, data: InvoiceData, result: ExtractionResult, checks: list[Check],
                   acknowledged: set[str], source_name: str, is_demo: bool = False) -> int:
    total_paise = rupees_to_paise(data.amount_to_request())   # the amount due if printed, else the total
    row = {
        "invoice_number": data.invoice_number,
        "invoice_number_norm": normalize_invoice_number(data.invoice_number),
        "client_name": data.client_name, "client_phone": data.client_phone, "client_email": data.client_email,
        "invoice_date": data.invoice_date, "due_date": data.due_date,
        "line_items_json": [vars(i) for i in data.line_items],
        "subtotal_paise": rupees_to_paise(data.subtotal) if data.subtotal is not None else None,
        "tax_paise": rupees_to_paise(data.tax) if data.tax is not None else None,
        "total_paise": total_paise,
        "source_name": source_name, "extraction_method": result.method,
        "extraction_json": {"confidence": result.confidence, "uncertain_fields": result.uncertain_fields,
                            "printed_total": data.total, "amount_due": data.amount_due, "currency": data.currency},
        "checks_json": [vars(c) for c in checks], "acknowledged_json": sorted(acknowledged),
        "is_demo_data": int(is_demo),
    }
    invoice_id = db.insert_invoice(conn, row)
    db.log_event(conn, invoice_id, "confirmed", f"User confirmed fields; acknowledged: {sorted(acknowledged) or 'none'}")
    return invoice_id
