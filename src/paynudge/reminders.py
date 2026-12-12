"""Reminder schedule. Plain rules, never AI.

Unpaid invoice timeline (days relative to the due date):

    before due date  -> "upcoming"  (payment request already shared; no reminder yet)
    day 0 .. 2       -> "friendly"  reminder (sent on the due date)
    day 3 .. 6       -> "gentle"    reminder (from 3 days overdue)
    day 7 and later  -> "firm"      reminder (from 7 days overdue)

The AI only writes the words of the reminder, in the tone this schedule picks.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .config import REMINDER_OFFSETS
from .dates import days_past_due, parse_date

PAID_STATUSES = {"paid"}
CLOSED_STATUSES = {"paid", "cancelled"}


@dataclass
class ReminderState:
    stage: str                 # upcoming / friendly / gentle / firm / paid / closed / no_due_date
    days_past_due: int | None
    next_reminder_on: date | None
    next_stage: str | None


def reminder_state(due_date, status: str, today: date) -> ReminderState:
    status = (status or "").lower()
    if status in PAID_STATUSES:
        return ReminderState("paid", None, None, None)
    if status in CLOSED_STATUSES or status == "expired":
        return ReminderState("closed", None, None, None)
    due = parse_date(due_date)
    if due is None:
        return ReminderState("no_due_date", None, None, None)
    n = days_past_due(due, today)
    if n < REMINDER_OFFSETS["friendly"]:
        return ReminderState("upcoming", n, due, "friendly")
    if n < REMINDER_OFFSETS["gentle"]:
        return ReminderState("friendly", n, due + timedelta(days=REMINDER_OFFSETS["gentle"]), "gentle")
    if n < REMINDER_OFFSETS["firm"]:
        return ReminderState("gentle", n, due + timedelta(days=REMINDER_OFFSETS["firm"]), "firm")
    return ReminderState("firm", n, None, None)


def is_overdue(due_date, status: str, today: date) -> bool:
    due = parse_date(due_date)
    return due is not None and (status or "").lower() not in CLOSED_STATUSES and due < today
