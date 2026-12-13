"""Daily caps for a public deployment.

When the app is hosted for anyone to try, these stop strangers from using up the
free Gemini quota or filling the Razorpay test account with links. They are off
unless the setting is present, so a local run is never limited:

    PAYNUDGE_DAILY_AI_LIMIT=100     # Gemini requests per day, for all visitors together
    PAYNUDGE_DAILY_LINK_LIMIT=25    # payment links created per day

When a cap is reached, invoices are read by the rule-based reader, messages use
templates, and no new payment link is created until the next day.
"""
from __future__ import annotations

import os
import threading
from datetime import date

_lock = threading.Lock()
_ai_calls = {"day": "", "count": 0}


class DailyLimitReached(RuntimeError):
    """A daily cap for the public demo was reached."""


def _limit(name: str) -> int | None:
    value = (os.getenv(name) or "").strip().strip('"')
    return int(value) if value.isdigit() and int(value) > 0 else None


def take_ai_call() -> None:
    """Count one Gemini request, or raise DailyLimitReached if today's cap is used up."""
    limit = _limit("PAYNUDGE_DAILY_AI_LIMIT")
    if limit is None:
        return
    with _lock:
        today = date.today().isoformat()
        if _ai_calls["day"] != today:
            _ai_calls.update(day=today, count=0)
        if _ai_calls["count"] >= limit:
            raise DailyLimitReached(
                f"This public demo has used its {limit} AI requests for today, so the rule-based reader "
                "and message templates are used instead. The limit resets tomorrow.")
        _ai_calls["count"] += 1


def check_link_quota(conn) -> None:
    """Raise DailyLimitReached if today's payment-link cap is used up."""
    limit = _limit("PAYNUDGE_DAILY_LINK_LIMIT")
    if limit is None:
        return
    made = conn.execute("SELECT COUNT(*) FROM events WHERE kind='link_created' AND at LIKE ?",
                        (date.today().isoformat() + "%",)).fetchone()[0]
    if made >= limit:
        raise DailyLimitReached(
            f"This public demo has created its {limit} payment links for today. "
            "The invoice is saved; please try again tomorrow.")
