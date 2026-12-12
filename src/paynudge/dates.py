"""Date parsing and due-date maths. Plain rules, never AI."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

_FORMATS = [
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%b-%y", "%b %d, %Y", "%B %d, %Y",
    "%d %b, %Y", "%d %B, %Y", "%d %b %y",
]


def parse_date(value) -> date | None:
    """Parse common Indian invoice date formats. Day comes before month (dd/mm/yyyy)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text)  # 5th Jan -> 5 Jan
    text = re.sub(r"\s+", " ", text).replace("Sept", "Sep")
    for fmt in _FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def due_from_terms(invoice_date: date | None, terms_days: int | None) -> date | None:
    """'Net 15' terms: due date = invoice date + 15 days."""
    if invoice_date is None or terms_days is None:
        return None
    return invoice_date + timedelta(days=int(terms_days))


def days_past_due(due: date | None, today: date) -> int | None:
    """Positive = overdue by N days, 0 = due today, negative = due in N days."""
    if due is None:
        return None
    return (today - due).days


def human_due(due: date | None, today: date) -> str:
    n = days_past_due(due, today)
    if n is None:
        return "no due date"
    if n == 0:
        return "due today"
    if n < 0:
        return f"due in {-n} day{'s' if n != -1 else ''}"
    return f"{n} day{'s' if n != 1 else ''} overdue"
