"""Payment-request and reminder messages, plus WhatsApp click-to-chat links.

The AI writes the words. Plain code then checks the draft: it must contain the exact
payment link and the exact amount, and must not mention any other rupee amount. If the
AI draft fails the check (or there is no AI), a fixed template is used instead.
PayNudge never sends a message itself: the user taps the wa.me link and presses Send.
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote

from .dates import parse_date
from .money import format_inr, parse_amount

TEMPLATES = {
    ("request", "en"): "Hi {client_first}, hope you're doing well! Sharing the payment link for invoice {invoice_number} "
                       "for {amount}, due on {due_date}: {payment_link}\nYou can pay by UPI, card or netbanking. "
                       "Thank you!\n- {sender}",
    ("friendly", "en"): "Hi {client_first}, a quick reminder that invoice {invoice_number} for {amount} is due today "
                        "({due_date}). Here's the link if it's handy: {payment_link}\nThanks so much!\n- {sender}",
    ("gentle", "en"): "Hi {client_first}, just following up on invoice {invoice_number} for {amount}, which was due on "
                      "{due_date}. Could you please take a look when you get a moment? Link: {payment_link}\n"
                      "Thank you!\n- {sender}",
    ("firm", "en"): "Hi {client_first}, invoice {invoice_number} for {amount} was due on {due_date} and is now "
                    "{days_overdue} days overdue. Please complete the payment using this link: {payment_link}, or let "
                    "me know a date by which it will be paid. Thank you.\n- {sender}",
    ("request", "hinglish"): "Hi {client_first}, umeed hai sab badhiya hai! Invoice {invoice_number} ka payment link "
                             "share kar raha/rahi hoon - {amount}, due date {due_date}: {payment_link}\nUPI, card ya "
                             "netbanking se pay kar sakte hain. Thank you!\n- {sender}",
    ("friendly", "hinglish"): "Hi {client_first}, bas ek chhota sa reminder - invoice {invoice_number} ({amount}) aaj "
                              "due hai ({due_date}). Link yeh raha: {payment_link}\nThanks!\n- {sender}",
    ("gentle", "hinglish"): "Hi {client_first}, invoice {invoice_number} ({amount}) ki due date {due_date} thi. "
                            "Jab time mile, please ek baar dekh lijiye. Link: {payment_link}\nThank you!\n- {sender}",
    ("firm", "hinglish"): "Hi {client_first}, invoice {invoice_number} ({amount}) ki due date {due_date} thi, ab "
                          "{days_overdue} din ho gaye hain. Please is link se payment complete kar dijiye: "
                          "{payment_link}, ya bata dijiye kab tak ho jayega. Thank you.\n- {sender}",
}


ORG_WORDS = {"pvt", "ltd", "llp", "limited", "inc", "co", "company", "school", "college", "coaching", "academy",
             "studio", "studios", "foods", "solutions", "technologies", "tech", "services", "agency", "enterprises",
             "traders", "clinic", "hospital", "trust", "foundation", "labs", "media", "consulting", "india"}


def greeting_name(client: str | None) -> str:
    """'Meera Nair' -> 'Meera'; 'Zestly Foods Pvt Ltd' -> 'Zestly Foods team' (rule, not AI)."""
    words = (client or "").replace(".", " ").split()
    if not words:
        return "there"
    if any(w.lower() in ORG_WORDS for w in words):
        core = [w for w in words if w.lower() not in {"pvt", "ltd", "llp", "limited", "inc", "co"}]
        return " ".join(core[:3]) + " team"
    if words[0].lower() in {"mr", "mrs", "ms", "dr", "prof", "shri", "smt"} and len(words) > 1:
        return f"{words[0]} {words[-1]}"          # 'Dr. Anil Rao' -> 'Dr Rao'
    return words[0]


def build_facts(inv: dict, payment_link: str, sender: str, today: date) -> dict:
    due = parse_date(inv.get("due_date"))
    client = (inv.get("client_name") or "there").strip()
    return {
        "client_name": client,
        "client_first": greeting_name(client),
        "invoice_number": inv.get("invoice_number") or "",
        "amount": format_inr(inv.get("total_paise")),
        "due_date": due.strftime("%d %b %Y") if due else "the agreed date",
        "days_overdue": max((today - due).days, 0) if due else 0,
        "payment_link": payment_link,
        "sender": sender or "Your name",
    }


def template_message(facts: dict, tone: str, language: str) -> str:
    return TEMPLATES[(tone, language)].format(**facts)


def validate_message(text: str, facts: dict) -> list[str]:
    problems = []
    if facts["payment_link"] not in text:
        problems.append("the payment link is missing or changed")
    if facts["amount"] not in text:
        problems.append(f"the amount {facts['amount']} is missing or changed")
    # Compare by value, so "₹13,452," at the end of a sentence or "Rs. 13,452" counts as the same amount.
    expected = parse_amount(facts["amount"])
    other_amounts = {a for a in re.findall(r"(?:₹|Rs\.?|INR)\s?\d+(?:,\d+)*(?:\.\d+)?", text)
                     if parse_amount(a) != expected}
    if other_amounts:
        problems.append("it mentions another amount: " + ", ".join(sorted(other_amounts)))
    if len(text) > 900:
        problems.append("it is too long")
    return problems


def draft_message(ai, facts: dict, tone: str, language: str = "en") -> tuple[str, str]:
    """Returns (message, how_it_was_made)."""
    from .llm import message_prompt
    if ai is None or getattr(ai, "is_demo", True):
        return template_message(facts, tone, language), "template (demo mode)"
    try:
        text = ai.complete_text(message_prompt(facts, tone, language))
    except Exception as exc:  # AI unavailable: never block the user
        return template_message(facts, tone, language), f"template (AI error: {type(exc).__name__})"
    problems = validate_message(text, facts)
    if problems:
        return template_message(facts, tone, language), "template (AI draft rejected: " + "; ".join(problems) + ")"
    return text, f"AI ({ai.name})"


def normalize_phone(phone: str | None) -> str | None:
    """Indian mobile -> '91XXXXXXXXXX' for wa.me, or None if it doesn't look like one."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return "91" + digits
    return None


def whatsapp_link(phone: str | None, text: str) -> str:
    """wa.me click-to-chat. Opens WhatsApp with the text typed in; the user presses Send."""
    number = normalize_phone(phone)
    return f"https://wa.me/{number or ''}?text={quote(text)}"
