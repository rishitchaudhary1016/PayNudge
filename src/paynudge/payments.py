"""Razorpay Payment Links, TEST MODE ONLY.

* RazorpayTestClient - the official `razorpay` Python SDK with your rzp_test_ keys.
* MockRazorpayClient - demo mode stand-in with the same methods; stores links in SQLite
  and offers a fake checkout page inside the app. No network calls, no money.

Payment status always comes from here (the Razorpay API or the mock), never from the AI.
Guardrails around money:
  1. amounts are converted to paise with Decimal (money.rupees_to_paise);
  2. create_payment_link refuses unless the amount equals the amount the user confirmed;
  3. after creation, the amount Razorpay reports must equal what we asked for, otherwise
     the link is cancelled immediately and an error is raised.
"""
from __future__ import annotations

import re
import json
import secrets
import string

import os

from . import db, limits
from .config import LiveKeyError
from .messages import normalize_phone

# Where demo-mode payment links point. Set PAYNUDGE_APP_URL to your site address when the app is hosted
# (for example on Streamlit Community Cloud); locally the default is right.
DEFAULT_APP_URL = "http://localhost:8501"


def app_url() -> str:
    """Read at call time, after .env has been loaded."""
    return (os.getenv("PAYNUDGE_APP_URL") or "").strip().strip('"').rstrip("/") or DEFAULT_APP_URL


class AmountMismatchError(RuntimeError):
    pass


def build_link_payload(inv: dict) -> dict:
    """The JSON sent to POST /v1/payment_links. Pure function: easy to test."""
    customer = {"name": (inv.get("client_name") or "")[:100]}
    phone = normalize_phone(inv.get("client_phone"))
    if phone:
        customer["contact"] = "+" + phone
    if inv.get("client_email"):
        customer["email"] = inv["client_email"].strip()
    # Invoice number + row id + when the invoice was saved. The time part keeps it unique at Razorpay even after the
    # local database is reset (row ids restart at 1), while staying the same for retries of the same invoice.
    stamp = re.sub(r"\D", "", str(inv.get("created_at") or ""))[-10:]
    reference = f"{inv['invoice_number']}-{inv['id']}" + (f"-{stamp}" if stamp else "")
    return {
        "amount": int(inv["total_paise"]),       # paise, whole number
        "currency": "INR",
        "accept_partial": False,                 # partial payments are out of scope for v1
        "description": f"Invoice {inv['invoice_number']}"[:2048],
        "reference_id": reference[-40:],         # Razorpay limit: 40 characters, must be unique (keeps the unique end)
        "customer": customer,
        "notify": {"sms": False, "email": False},  # PayNudge never sends anything automatically
        "reminder_enable": False,                # reminders are drafted by PayNudge, sent by the user
        "notes": {"invoice_number": str(inv["invoice_number"])[:250], "created_by": "PayNudge prototype"},
    }


class RazorpayTestClient:
    mode = "test"

    def __init__(self, key_id: str, key_secret: str):
        if key_id.startswith("rzp_live_"):
            raise LiveKeyError("Live Razorpay keys are refused. Use rzp_test_ keys.")
        if not key_id.startswith("rzp_test_"):
            raise ValueError("RAZORPAY_KEY_ID must start with rzp_test_")
        import razorpay
        self.client = razorpay.Client(auth=(key_id, key_secret))
        self.client.set_app_details({"title": "PayNudge prototype", "version": "1.0"})

    def create_link(self, payload: dict) -> dict:
        return self.client.payment_link.create(payload)

    def fetch_link(self, link_id: str) -> dict:
        return self.client.payment_link.fetch(link_id)

    def cancel_link(self, link_id: str) -> dict:
        return self.client.payment_link.cancel(link_id)

    def check_keys(self) -> None:
        """A harmless read call: fails with 401 if the keys are wrong."""
        self.client.payment_link.all({"count": 1})


class MockRazorpayClient:
    mode = "demo"

    def __init__(self, conn, base_url: str | None = None):
        self.conn = conn
        self.app_url = base_url or app_url()

    def create_link(self, payload: dict) -> dict:
        ref = payload.get("reference_id")
        if ref and self.conn.execute("SELECT 1 FROM mock_links WHERE reference_id=?", (ref,)).fetchone():
            raise ValueError("reference_id already exists (Razorpay would reject this too)")
        link_id = "plink_demo" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(8))
        url = f"{self.app_url}/demo_checkout?link={link_id}"
        self.conn.execute("INSERT INTO mock_links VALUES (?,?,?,?,?,?,?,NULL)",
                          (link_id, int(payload["amount"]), "created", ref, url,
                           json.dumps(payload, ensure_ascii=False), db.now()))
        self.conn.commit()
        return self.fetch_link(link_id)

    def fetch_link(self, link_id: str) -> dict:
        r = self.conn.execute("SELECT * FROM mock_links WHERE id=?", (link_id,)).fetchone()
        if r is None:
            raise KeyError(link_id)
        payload = json.loads(r["payload_json"])
        return {"id": r["id"], "amount": r["amount"], "amount_paid": r["amount"] if r["status"] == "paid" else 0,
                "currency": "INR", "status": r["status"], "short_url": r["short_url"],
                "reference_id": r["reference_id"], "description": payload.get("description"),
                "customer": payload.get("customer"), "paid_at": r["paid_at"]}

    def cancel_link(self, link_id: str) -> dict:
        self.conn.execute("UPDATE mock_links SET status='cancelled' WHERE id=?", (link_id,))
        self.conn.commit()
        return self.fetch_link(link_id)

    def simulate_payment(self, link_id: str) -> None:
        """Demo only: what happens when a customer pays on Razorpay's checkout page."""
        self.conn.execute("UPDATE mock_links SET status='paid', paid_at=? WHERE id=? AND status='created'",
                          (db.now(), link_id))
        self.conn.commit()

    def check_keys(self) -> None:
        return None


def get_payment_client(settings, conn):
    if settings.payments_mode == "test":
        return RazorpayTestClient(settings.razorpay_key_id, settings.razorpay_key_secret)
    return MockRazorpayClient(conn)


def create_payment_link(client, conn, inv: dict, confirmed_total_paise: int) -> dict:
    """Create the link for a saved, user-confirmed invoice. Raises instead of guessing."""
    if int(confirmed_total_paise) != int(inv["total_paise"]):
        raise AmountMismatchError("The amount you confirmed differs from the saved invoice. Nothing was created.")
    if inv.get("plink_id"):
        raise ValueError("A payment link already exists for this invoice.")
    limits.check_link_quota(conn)
    payload = build_link_payload(inv)
    link = client.create_link(payload)
    if int(link.get("amount", -1)) != payload["amount"]:
        try:
            client.cancel_link(link["id"])
        finally:
            db.log_event(conn, inv["id"], "guardrail", "Link amount mismatch - link cancelled")
        raise AmountMismatchError("Razorpay returned a different amount. The link was cancelled.")
    db.update_invoice(conn, inv["id"], plink_id=link["id"], plink_url=link["short_url"],
                      plink_amount_paise=int(link["amount"]), plink_status=link.get("status", "created"),
                      status_checked_at=db.now())
    db.log_event(conn, inv["id"], "link_created", f"{link['id']} for {payload['amount']} paise ({client.mode} mode)")
    return link


def refresh_status(client, conn, inv: dict) -> str:
    """Ask Razorpay (or the mock) for the real status. Never guessed."""
    if not inv.get("plink_id"):
        return inv.get("plink_status") or "not_created"
    link = client.fetch_link(inv["plink_id"])
    status = link.get("status", "unknown")
    fields = {"plink_status": status, "status_checked_at": db.now()}
    if status == "paid" and not inv.get("paid_at"):
        fields["paid_at"] = db.now()
    db.update_invoice(conn, inv["id"], **fields)
    if status != inv.get("plink_status"):
        db.log_event(conn, inv["id"], "status_changed", f"{inv.get('plink_status')} -> {status}")
    return status
