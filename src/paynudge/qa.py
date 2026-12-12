"""Answer simple questions about your invoices, e.g. "who still owes me money?".

Split of work:
  * AI (or keyword rules in demo mode) only works out WHAT is being asked (the intent).
  * Plain code computes the answer from the database, so the numbers are always exact.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from . import db
from .dates import human_due, parse_date
from .llm import INTENT_PROMPT, INTENT_SCHEMA, summary_prompt
from .money import format_inr
from .reminders import CLOSED_STATUSES, is_overdue
from .rules import normalize_invoice_number

KEYWORDS = [
    ("overdue", r"overdue|late|past due|delayed|not paid on time"),
    ("due_soon", r"due (this|next) week|due soon|coming up|upcoming"),
    ("paid_recently", r"\bpaid\b|received|got paid|cleared"),
    ("total_outstanding", r"how much|total|pending amount|outstanding"),
    ("who_owes", r"who|owe|pending|unpaid|baaki|dena"),
]


def classify_keywords(question: str) -> dict:
    q = question.lower()
    m = re.search(r"\b([a-z]{0,6}[-/]?\d[\w\-/]*)\b", q)
    if m and re.search(r"invoice|inv|status|bill", q) and any(ch.isdigit() for ch in m.group(1)):
        return {"intent": "invoice_status", "client_name": None, "invoice_number": m.group(1)}
    for intent, pattern in KEYWORDS:
        if re.search(pattern, q):
            return {"intent": intent, "client_name": None, "invoice_number": None}
    return {"intent": "unknown", "client_name": None, "invoice_number": None}


def classify(ai, question: str) -> tuple[dict, str]:
    if ai is None or getattr(ai, "is_demo", True):
        return classify_keywords(question), "keyword rules (demo mode)"
    try:
        return ai.complete_json(INTENT_PROMPT + question, INTENT_SCHEMA), f"AI ({ai.name})"
    except Exception as exc:
        return classify_keywords(question), f"keyword rules (AI error: {type(exc).__name__})"


def _open(invs):
    return [i for i in invs if (i.get("plink_status") or "") not in CLOSED_STATUSES]


def answer(conn, intent: dict, today: date) -> str:
    invs = db.list_invoices(conn)
    kind = intent.get("intent", "unknown")
    open_invs = _open(invs)

    if kind in ("who_owes", "total_outstanding"):
        if not open_invs:
            return "Nobody owes you money right now - every invoice is paid."
        by_client = defaultdict(list)
        for i in open_invs:
            by_client[i["client_name"] or "Unknown client"].append(i)
        total = sum(i["total_paise"] for i in open_invs)
        lines = [f"{len(by_client)} client(s) owe you {format_inr(total)} across {len(open_invs)} unpaid invoice(s):"]
        for client, items in sorted(by_client.items(), key=lambda kv: -sum(x["total_paise"] for x in kv[1])):
            amt = sum(x["total_paise"] for x in items)
            nums = ", ".join(f"{x['invoice_number']} ({human_due(parse_date(x['due_date']), today)})" for x in items)
            lines.append(f"- {client}: {format_inr(amt)} - {nums}")
        return "\n".join(lines)

    if kind == "overdue":
        late = [i for i in invs if is_overdue(i["due_date"], i.get("plink_status"), today)]
        if not late:
            return "No invoices are overdue."
        total = sum(i["total_paise"] for i in late)
        lines = [f"{len(late)} invoice(s) are overdue, worth {format_inr(total)}:"]
        lines += [f"- {i['invoice_number']} - {i['client_name']} - {format_inr(i['total_paise'])} - "
                  f"{human_due(parse_date(i['due_date']), today)}" for i in late]
        return "\n".join(lines)

    if kind == "due_soon":
        soon = [i for i in open_invs if (d := parse_date(i["due_date"])) and today <= d <= today + timedelta(days=7)]
        if not soon:
            return "Nothing is due in the next 7 days."
        return "\n".join([f"{len(soon)} invoice(s) due in the next 7 days:"] +
                         [f"- {i['invoice_number']} - {i['client_name']} - {format_inr(i['total_paise'])} - "
                          f"{human_due(parse_date(i['due_date']), today)}" for i in soon])

    if kind == "paid_recently":
        paid = [i for i in invs if i.get("plink_status") == "paid"]
        if not paid:
            return "No invoices have been paid yet (status is checked with Razorpay)."
        return "\n".join([f"{len(paid)} invoice(s) paid, total {format_inr(sum(i['total_paise'] for i in paid))}:"] +
                         [f"- {i['invoice_number']} - {i['client_name']} - {format_inr(i['total_paise'])}"
                          for i in paid])

    if kind == "invoice_status":
        norm = normalize_invoice_number(intent.get("invoice_number"))
        match = [i for i in invs if norm and (i["invoice_number_norm"] == norm or i["invoice_number_norm"].endswith(norm))]
        if not match:
            return f"I couldn't find invoice {intent.get('invoice_number')}."
        i = match[0]
        return (f"Invoice {i['invoice_number']} for {i['client_name']}: {format_inr(i['total_paise'])}, "
                f"payment status '{i.get('plink_status')}' (from Razorpay), {human_due(parse_date(i['due_date']), today)}.")

    if kind == "client_summary" and intent.get("client_name"):
        name = intent["client_name"].lower()
        mine = [i for i in invs if name in (i["client_name"] or "").lower()]
        if not mine:
            return f"No invoices found for {intent['client_name']}."
        unpaid = _open(mine)
        return (f"{mine[0]['client_name']}: {len(mine)} invoice(s), {len(unpaid)} unpaid "
                f"({format_inr(sum(i['total_paise'] for i in unpaid))} outstanding).")

    return ("Sorry, I can answer: who owes me money, what's overdue, how much is pending in total, "
            "what's due this week, what has been paid, or the status of an invoice number.")


def summary_facts(conn, today: date) -> dict:
    invs = db.list_invoices(conn)
    open_invs = _open(invs)
    late = [i for i in invs if is_overdue(i["due_date"], i.get("plink_status"), today)]
    paid = [i for i in invs if i.get("plink_status") == "paid"]
    return {
        "invoices_total": len(invs), "unpaid_count": len(open_invs),
        "unpaid_amount": format_inr(sum(i["total_paise"] for i in open_invs)),
        "overdue_count": len(late), "overdue_amount": format_inr(sum(i["total_paise"] for i in late)),
        "paid_count": len(paid), "paid_amount": format_inr(sum(i["total_paise"] for i in paid)),
        "most_overdue_client": max(late, key=lambda i: (today - parse_date(i["due_date"])).days)["client_name"]
        if late else None,
    }


def template_summary(f: dict) -> str:
    text = f"You have {f['unpaid_count']} unpaid invoice(s) worth {f['unpaid_amount']}."
    if f["overdue_count"]:
        text += (f" {f['overdue_count']} of them are overdue ({f['overdue_amount']}); "
                 f"{f['most_overdue_client']} is the most overdue.")
    text += f" {f['paid_count']} invoice(s) have been paid ({f['paid_amount']})."
    return text


def summarize(ai, facts: dict) -> tuple[str, str]:
    """AI-written summary, rejected if it contains any number that is not in the facts."""
    if ai is None or getattr(ai, "is_demo", True):
        return template_summary(facts), "template (demo mode)"
    try:
        text = ai.complete_text(summary_prompt(facts))
    except Exception as exc:
        return template_summary(facts), f"template (AI error: {type(exc).__name__})"
    allowed = " ".join(str(v) for v in facts.values())
    numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    if any(n not in allowed for n in numbers):
        return template_summary(facts), "template (AI summary had a number not in the data)"
    return text, f"AI ({ai.name})"
