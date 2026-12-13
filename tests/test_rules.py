"""Tests for the plain-code rules: money, dates, stop-and-ask checks, reminders, links."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from paynudge import db  # noqa: E402
from paynudge.config import LiveKeyError, Settings  # noqa: E402
from paynudge.dates import parse_date  # noqa: E402
from paynudge.messages import build_facts, normalize_phone, validate_message, whatsapp_link  # noqa: E402
from paynudge.models import InvoiceData, LineItem  # noqa: E402
from paynudge.pipeline import normalize  # noqa: E402
from paynudge.money import format_inr, rupees_to_paise  # noqa: E402
from paynudge.payments import (AmountMismatchError, MockRazorpayClient, build_link_payload,  # noqa: E402
                               create_payment_link, refresh_status)
from paynudge.reminders import reminder_state  # noqa: E402
from paynudge.rules import can_create_link, normalize_invoice_number, run_checks  # noqa: E402

TODAY = date(2026, 12, 11)


def good_invoice(**overrides) -> InvoiceData:
    inv = InvoiceData(client_name="Asha Mehta", client_phone="+91 98200 12345", client_email="asha@example.com",
                      invoice_number="INV-101", invoice_date="2026-12-05", due_date="2026-12-20",
                      line_items=[LineItem("Logo design", 1, 15000, 15000), LineItem("Revisions", 2, 2500, 5000)],
                      subtotal=20000, tax=3600, total=23600)
    for k, v in overrides.items():
        setattr(inv, k, v)
    return inv


def codes(inv, **kw):
    return sorted({c.code for c in run_checks(inv, today=TODAY, **kw)})


# ---------------- money
@pytest.mark.parametrize("value,paise", [(23600, 2360000), ("₹23,600.50", 2360050), ("Rs. 1,250/-", 125000),
                                         (0.1 + 0.2, 30), ("12500.005", 1250001), ("INR 99", 9900)])
def test_rupees_to_paise(value, paise):
    assert rupees_to_paise(value) == paise


def test_format_inr_indian_grouping():
    assert format_inr(12345678900) == "₹12,34,56,789"
    assert format_inr(2360050) == "₹23,600.50"
    assert format_inr(99900) == "₹999"


# ---------------- dates
@pytest.mark.parametrize("text,expected", [("05/01/2027", date(2027, 1, 5)), ("5th Jan 2027", date(2027, 1, 5)),
                                           ("2027-01-05", date(2027, 1, 5)), ("05-Jan-27", date(2027, 1, 5)),
                                           ("January 5, 2027", date(2027, 1, 5)), ("not a date", None)])
def test_parse_date_day_first(text, expected):
    assert parse_date(text) == expected


# ---------------- stop-and-ask rules
def test_clean_invoice_passes():
    assert codes(good_invoice()) == []


def test_missing_due_date_blocks():
    checks = run_checks(good_invoice(due_date=None), today=TODAY)
    assert [c.code for c in checks] == ["MISSING_FIELD"]
    assert checks[0].severity == "block"


def test_missing_contact_blocks():
    assert codes(good_invoice(client_phone=None, client_email=None)) == ["MISSING_FIELD"]


def test_totals_mismatch_total():
    assert codes(good_invoice(total=24600)) == ["TOTALS_MISMATCH"]


def test_totals_mismatch_line_items():
    assert codes(good_invoice(subtotal=21000, total=24600)) == ["TOTALS_MISMATCH"]


def test_rounding_within_one_rupee_is_ok():
    assert codes(good_invoice(total=23600.40)) == []


def test_high_amount_needs_confirmation():
    inv = good_invoice(line_items=[LineItem("Website build", 1, 60000, 60000)], subtotal=60000, tax=0, total=60000)
    checks = run_checks(inv, today=TODAY)
    assert [c.code for c in checks] == ["HIGH_AMOUNT"] and checks[0].severity == "confirm"


def test_exactly_50000_is_not_high():
    inv = good_invoice(line_items=[LineItem("Build", 1, 50000, 50000)], subtotal=50000, tax=0, total=50000)
    assert codes(inv) == []


def test_duplicate_number_normalised():
    assert normalize_invoice_number("INV - 101") == normalize_invoice_number("inv101")
    assert codes(good_invoice(), existing_numbers={"inv101"}) == ["DUPLICATE"]


def test_past_due_date():
    assert codes(good_invoice(due_date="2026-12-01")) == ["PAST_DUE"]


def test_low_confidence_and_grounding():
    assert codes(good_invoice(), confidence=0.4) == ["LOW_CONFIDENCE"]
    assert codes(good_invoice(), uncertain_fields=["total"]) == ["LOW_CONFIDENCE"]
    assert codes(good_invoice(), source_text="Invoice INV-101 total 23,600") == []
    assert codes(good_invoice(), source_text="Invoice INV-999 total 99") == ["LOW_CONFIDENCE"]


def test_can_create_link_requires_acknowledgement():
    checks = run_checks(good_invoice(due_date="2026-12-01"), today=TODAY)
    assert not can_create_link(checks, set())
    assert can_create_link(checks, {"PAST_DUE"})
    blocked = run_checks(good_invoice(total=1), today=TODAY)
    assert not can_create_link(blocked, {"TOTALS_MISMATCH"})


# ---------------- reminders
@pytest.mark.parametrize("due,stage", [("2026-12-20", "upcoming"), ("2026-12-11", "friendly"),
                                       ("2026-12-09", "friendly"), ("2026-12-08", "gentle"),
                                       ("2026-12-05", "gentle"), ("2026-12-04", "firm"), ("2026-10-01", "firm")])
def test_reminder_schedule(due, stage):
    assert reminder_state(due, "created", TODAY).stage == stage


def test_paid_invoice_gets_no_reminder():
    assert reminder_state("2026-10-01", "paid", TODAY).stage == "paid"


# ---------------- messages
def test_phone_and_whatsapp_link():
    assert normalize_phone("+91 98200 12345") == "919820012345"
    assert normalize_phone("098200-12345") == "919820012345"
    assert normalize_phone("12345") is None
    assert whatsapp_link("9820012345", "Hi there").startswith("https://wa.me/919820012345?text=Hi%20there")


def test_message_validator_catches_changed_amount():
    facts = build_facts({"client_name": "Asha", "invoice_number": "INV-1", "total_paise": 2360000,
                         "due_date": "2026-12-20"}, "https://rzp.io/l/abc", "Ravi", TODAY)
    good = f"Hi Asha, invoice INV-1 for {facts['amount']} is due. Pay: https://rzp.io/l/abc"
    assert validate_message(good, facts) == []
    assert validate_message(good.replace("₹23,600", "₹32,600"), facts)
    assert validate_message("Hi Asha, please pay ₹23,600", facts)


def test_message_validator_accepts_same_amount_with_punctuation():
    # Found in the first real Razorpay test-mode run: "for ₹13,452, due on..." was rejected because of the comma.
    facts = build_facts({"client_name": "Asha", "invoice_number": "INV-1", "total_paise": 1345200,
                         "due_date": "2027-03-26"}, "https://rzp.io/l/abc", "Ravi", TODAY)
    msg = "Hi Asha, sharing the link for invoice INV-1 for ₹13,452, due on 26 Mar 2027: https://rzp.io/l/abc"
    assert validate_message(msg, facts) == []
    assert validate_message(msg + " (Rs. 13,452)", facts) == []
    assert validate_message(msg + " Late fee ₹500.", facts)   # a genuinely different amount is still caught


# ---------------- payments (mock client) and live-key refusal
def test_live_key_refused():
    s = Settings("rzp_live_abc", "secret", "", "m", Path(":memory:"), False)
    with pytest.raises(LiveKeyError):
        _ = s.payments_mode


def test_payment_link_guardrails_and_status():
    conn = db.connect(":memory:")
    inv_id = db.insert_invoice(conn, {"invoice_number": "INV-7", "invoice_number_norm": "inv7",
                                      "client_name": "Asha", "client_phone": "9820012345", "total_paise": 2360000})
    inv = db.get_invoice(conn, inv_id)
    payload = build_link_payload(inv)
    assert payload["amount"] == 2360000 and payload["notify"] == {"sms": False, "email": False}
    client = MockRazorpayClient(conn)
    with pytest.raises(AmountMismatchError):
        create_payment_link(client, conn, inv, confirmed_total_paise=2360001)
    link = create_payment_link(client, conn, inv, confirmed_total_paise=2360000)
    assert link["amount"] == 2360000
    inv = db.get_invoice(conn, inv_id)
    assert refresh_status(client, conn, inv) == "created"
    client.simulate_payment(link["id"])
    assert refresh_status(client, conn, db.get_invoice(conn, inv_id)) == "paid"


def test_link_reference_survives_database_reset():
    # Found while recording the demo: after a fresh database, row ids restart at 1, and Razorpay rejected
    # "PN-DEMO-001-1" because a link with that reference already existed in the account.
    a = build_link_payload({"invoice_number": "PN-DEMO-001", "id": 1, "total_paise": 100,
                            "created_at": "2026-12-12T23:04:10"})
    b = build_link_payload({"invoice_number": "PN-DEMO-001", "id": 1, "total_paise": 100,
                            "created_at": "2026-12-13T10:15:42"})
    assert a["reference_id"] != b["reference_id"]
    assert len(a["reference_id"]) <= 40
    assert build_link_payload({"invoice_number": "X", "id": 1, "total_paise": 1})["reference_id"] == "X-1"


def test_amount_due_equal_to_total_is_cleared():
    data = InvoiceData(invoice_number="A1", client_name="Asha", total=13452.0, amount_due="13,452.00")
    data, _ = normalize(data)
    assert data.amount_due is None
    data, _ = normalize(InvoiceData(invoice_number="A1", client_name="Asha", total=13452.0, amount_due=12452.0))
    assert data.amount_due == 12452.0


def test_wrong_amount_from_gateway_cancels_link():
    conn = db.connect(":memory:")
    inv_id = db.insert_invoice(conn, {"invoice_number": "INV-8", "invoice_number_norm": "inv8",
                                      "client_name": "Asha", "total_paise": 100000})

    class BadClient(MockRazorpayClient):
        def create_link(self, payload):
            return super().create_link({**payload, "amount": payload["amount"] + 1})

    client = BadClient(conn)
    with pytest.raises(AmountMismatchError):
        create_payment_link(client, conn, db.get_invoice(conn, inv_id), 100000)
    assert conn.execute("SELECT status FROM mock_links").fetchone()[0] == "cancelled"
    assert db.get_invoice(conn, inv_id)["plink_id"] is None


def test_public_demo_link_cap(monkeypatch):
    from paynudge.limits import DailyLimitReached
    conn = db.connect(":memory:")
    client = MockRazorpayClient(conn)
    ids = [db.insert_invoice(conn, {"invoice_number": f"CAP-{i}", "invoice_number_norm": f"cap{i}",
                                    "client_name": "Asha", "total_paise": 100000}) for i in range(3)]
    monkeypatch.setenv("PAYNUDGE_DAILY_LINK_LIMIT", "2")
    for i in ids[:2]:
        create_payment_link(client, conn, db.get_invoice(conn, i), 100000)
    with pytest.raises(DailyLimitReached):
        create_payment_link(client, conn, db.get_invoice(conn, ids[2]), 100000)
    assert db.get_invoice(conn, ids[2])["plink_id"] is None
    monkeypatch.delenv("PAYNUDGE_DAILY_LINK_LIMIT")        # no setting = no cap (local runs)
    create_payment_link(client, conn, db.get_invoice(conn, ids[2]), 100000)


def test_public_demo_ai_cap_falls_back_to_rule_reader(monkeypatch):
    from paynudge import limits
    from paynudge.llm import GeminiAI
    from paynudge.readers import ReadInput

    class FakeGemini(GeminiAI):
        def __init__(self):
            self.name, self.calls = "gemini:fake", 0

        def raw_extract(self, inp):
            self.calls += 1
            return {"invoice_number": "G-1", "total": 100}

    monkeypatch.setattr(limits, "_ai_calls", {"day": "", "count": 0})
    monkeypatch.setenv("PAYNUDGE_DAILY_AI_LIMIT", "1")
    ai = FakeGemini()
    inp = ReadInput(kind="text", text="Invoice No: T-9\nTotal: Rs 500")
    assert ai.extract(inp).data.invoice_number == "G-1"
    capped = ai.extract(inp)
    assert ai.calls == 1 and "AI requests for today" in capped.notes[0]
    with pytest.raises(limits.DailyLimitReached):
        ai.complete_text("hi")


def test_greeting_name():
    from paynudge.messages import greeting_name
    assert greeting_name("Meera Nair") == "Meera"
    assert greeting_name("Zestly Foods Pvt Ltd") == "Zestly Foods team"
    assert greeting_name("Dr. Anil Rao") == "Dr Rao"
    assert greeting_name(None) == "there"


# ---------------- found by testing on real invoices (docs/real_data_report.md)
from paynudge.money import words_to_amount  # noqa: E402
from paynudge.pipeline import normalize  # noqa: E402


@pytest.mark.parametrize("words,amount", [
    ("Rupees Twenty-Eight Thousand Three Hundred Fifty Only", "28350.00"),
    ("INR One Lakh Sixty One Thousand Four Hundred Sixty Only", "161460.00"),
    ("RUPEES TWELVE THOUSAND THREE HUNDRED EIGHTY TWO AND NINETY TWO PAISE ONLY", "12382.92"),
    ("Rupees Twenty four thousand eight hundred six & eighty two paise Only", "24806.82"),
    ("Six Thousand One Hundred Fifty-three Point Six Five only", "6153.65"),
    ("Two Crore Five Lakh", "20500000.00"),
])
def test_words_to_amount(words, amount):
    assert str(words_to_amount(words)) == amount


@pytest.mark.parametrize("words", [None, "", "banana thousand", "ninety two paise"])
def test_words_to_amount_refuses_to_guess(words):
    assert words_to_amount(words) is None


def test_words_that_disagree_with_figures_block():
    assert "WORDS_MISMATCH" in codes(good_invoice(amount_in_words="Rupees Thirty-Three Thousand Six Hundred Only"))
    assert "WORDS_MISMATCH" not in codes(good_invoice(amount_in_words="Rupees Twenty Three Thousand Six Hundred Only"))


def test_tds_balance_is_what_the_link_asks_for():
    inv = good_invoice(amount_due=21600)          # 23,600 total minus 2,000 TDS
    assert "AMOUNT_DUE_DIFFERS" in codes(inv)
    assert inv.amount_to_request() == 21600
    assert good_invoice().amount_to_request() == 23600


@pytest.mark.parametrize("overrides,code", [
    ({"currency": "EUR"}, "NOT_INR"), ({"already_paid": True}, "ALREADY_PAID"), ({"amount_due": 0}, "ALREADY_PAID"),
    ({"not_payment_request": True}, "NOT_PAYMENT_REQUEST"), ({"invoice_count": 2}, "MULTIPLE_INVOICES"),
])
def test_documents_that_must_not_get_a_link_are_blocked(overrides, code):
    checks = run_checks(good_invoice(**overrides), today=TODAY)
    assert any(c.code == code and c.severity == "block" for c in checks)
    assert not can_create_link(checks, {c.code for c in checks})


def test_rupees_and_single_invoice_pass():
    assert codes(good_invoice(currency="INR", invoice_count=1, already_paid=False, not_payment_request=False)) == []


def test_text_addressed_to_ai_needs_a_tick():
    checks = run_checks(good_invoice(instructions_to_ai=True), today=TODAY)
    assert [c.code for c in checks] == ["SUSPICIOUS_TEXT"] and checks[0].severity == "confirm"


def test_normalize_new_fields():
    d, _ = normalize(good_invoice(currency=" rs ", amount_due="21,600", invoice_count="2"))
    assert (d.currency, d.amount_due, d.invoice_count) == ("INR", 21600.0, 2)


def test_scanned_pdf_sends_every_page(tmp_path):
    from PIL import Image
    from paynudge.readers import read_path
    pages = [Image.new("RGB", (200, 300), "white") for _ in range(3)]
    pdf = tmp_path / "scan.pdf"
    pages[0].save(pdf, save_all=True, append_images=pages[1:])
    inp = read_path(pdf)
    assert inp.kind == "pdf_scanned" and len(inp.images) == 3


def test_tiny_photo_is_blocked():
    checks = run_checks(good_invoice(), today=TODAY, source_px=153)
    assert [c.code for c in checks] == ["IMAGE_TOO_SMALL"] and checks[0].severity == "block"
    assert codes(good_invoice(), source_px=1200) == []


def test_gst_rows_and_tax_inclusive_rates_are_not_errors():
    # A real laptop invoice: rate printed incl. 18% GST, and CGST/SGST listed as rows of the items table
    inv = good_invoice(line_items=[LineItem("DELL LAPTOP", 1, 35000, 29661.02), LineItem("CGST", None, None, 2669.49),
                                   LineItem("SGST", None, None, 2669.49)],
                       subtotal=29661.02, tax=5338.98, total=35000)
    assert "TOTALS_MISMATCH" not in codes(inv)
    inv.line_items[0].amount = 25000          # a real error is still caught
    assert "TOTALS_MISMATCH" in codes(inv)
