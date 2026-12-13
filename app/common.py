"""Shared helpers for all Streamlit pages: settings, database, AI and payment clients, sidebar."""
from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from paynudge import config, db  # noqa: E402
from paynudge.config import LiveKeyError  # noqa: E402
from paynudge.llm import get_ai  # noqa: E402
from paynudge.payments import get_payment_client  # noqa: E402

SAMPLES_DIR = ROOT / "data" / "samples"


def settings():
    """Read the settings on every run (it is cheap), so keys added later take effect without restarting the app.

    On Streamlit Community Cloud the keys live in the app's Secrets; loading them puts each top-level secret into the
    environment, where config.load_settings() reads it like a line of .env. On a laptop there is no secrets file and
    this does nothing.
    """
    try:
        st.secrets.load_if_toml_exists()
    except Exception:
        pass
    return config.load_settings()


@st.cache_resource
def _conn(path: str):
    return db.connect(path)


def conn():
    return _conn(str(config.db_path_for(settings())))


@st.cache_resource
def _ai(mode: str, model: str, key_id: str):
    return get_ai(settings())


def ai():
    s = settings()
    # A new key or model gets a new client; key_id is a short fingerprint, never the key itself.
    return _ai(s.ai_mode, s.gemini_model, hashlib.sha256(s.gemini_api_key.encode()).hexdigest()[:12])


def payments():
    return get_payment_client(settings(), conn())


def today():
    return config.today()


def guard_live_key() -> None:
    """Stop the whole app if a live Razorpay key is configured."""
    try:
        settings().payments_mode
    except LiveKeyError as exc:
        st.error(f"**PayNudge stopped:** {exc}")
        st.stop()


def mode_labels() -> tuple[str, str]:
    s = settings()
    pay = "Razorpay TEST mode" if s.payments_mode == "test" else "Demo payments (mock Razorpay)"
    ai_mode = s.ai_mode
    ai_label = {"gemini": f"Gemini ({s.gemini_model})"}.get(
        ai_mode, "Demo AI (pre-recorded + rule-based)")
    return pay, ai_label


def demo_banner() -> None:
    s = settings()
    if s.payments_mode == "demo" or s.ai_mode == "demo":
        parts = []
        if s.payments_mode == "demo":
            parts.append("payment links are simulated (no Razorpay keys)")
        if s.ai_mode == "demo":
            parts.append("AI results are pre-recorded or from a simple rule-based reader (no AI key)")
        st.warning("**Demo mode** - " + "; ".join(parts) + ". See the **Setup** page to add keys.", icon="🧪")


def sidebar() -> None:
    pay, ai_label = mode_labels()
    with st.sidebar:
        st.markdown("### PayNudge")
        st.caption("Get paid without the awkward follow-ups. Prototype - test mode only, no real money.")
        st.markdown(f"**Payments:** {pay}  \n**AI:** {ai_label}")
        st.caption(f"Today: {today().strftime('%d %b %Y')}")
        sender = db.get_setting(conn(), "sender_name", "")
        new = st.text_input("Your name (used to sign messages)", value=sender, placeholder="e.g. Priya Sharma")
        if new != sender:
            db.set_setting(conn(), "sender_name", new)


RAZORPAY_TEST_CARDS_URL = "https://razorpay.com/docs/payments/payments/test-card-details/"


GUIDE_TITLE = "How to pay this test link (no real money moves)"


def _guide_body() -> None:
    """How to pay a Razorpay test-mode link, method by method, using Razorpay's published test details.

    Every route marked as working was tried on a real test-mode link on 13 Dec 2026. Nothing here moves real money.
    """
    st.markdown("This link is in Razorpay **test mode**: use the **test details** below, never your real card, "
                "bank, wallet or UPI app. Razorpay first asks for a **mobile number**; this test number works:")
    st.code("9000090000", language=None)
    card, nb, wallet, upi, later = st.tabs(["Card (credit / debit)", "Netbanking", "Wallet", "UPI", "Pay Later"])
    with card:
        st.warning("**Random card numbers won't work.** Razorpay's test checkout accepts only its own test cards. "
                   "Copy this one:", icon="⚠️")
        st.code("4100 2800 0000 1007", language=None)
        st.markdown("- Choose **Cards** on Razorpay's page and paste the number above\n"
                    "- **Expiry:** any future month, e.g. `12/30` · **CVV:** any 3 digits, e.g. `123`\n"
                    "- If it offers to save the card, click **Maybe later**\n"
                    "- On Razorpay's demo bank page, click **Success** (or **Failure** to see a failed payment)")
        st.link_button("More Razorpay test cards (Mastercard, RuPay, Amex, Diners) ↗", RAZORPAY_TEST_CARDS_URL)
    with nb:
        st.markdown("Choose **Netbanking**, pick **any bank**, and on Razorpay's demo bank page click **Success** "
                    "(or **Failure**).")
    with wallet:
        st.markdown("Choose **Wallet** → **Mobikwik**. When it asks for an email, any address works (for example "
                    "`test@example.com`). When it asks for an OTP, type any 6 digits, e.g. `123456`.")
    with upi:
        st.warning("**Don't scan the UPI QR code** with Paytm, GPay, PhonePe or any real UPI app. In test mode "
                   "Razorpay shows UPI only as a QR code (no box to type a UPI ID), and a test-mode QR can't take a "
                   "real payment. Use **Card**, **Netbanking** or **Wallet** instead.", icon="⚠️")
        st.caption("If your checkout does show a box for a UPI ID, Razorpay's test UPI ID is `success@razorpay` "
                   "(or `failure@razorpay` for a failed payment).")
    with later:
        st.warning("**Pay Later won't work in test mode.** LazyPay and Amazon Pay Later ask for a real OTP, and "
                   "random OTPs are rejected. Use **Card**, **Netbanking** or **Wallet** instead.", icon="⚠️")
    st.caption("After paying, open **Invoices & reminders** and click **Refresh payment status**: PayNudge asks "
               "Razorpay and shows **Paid**. In live mode, a real customer would simply pay with any of these "
               "methods, UPI QR included.")


@st.dialog(GUIDE_TITLE, width="large", icon="🧪")
def _guide_dialog() -> None:
    _guide_body()
    if st.button("Got it - proceed", type="primary", use_container_width=True):
        st.session_state["scroll_top"] = True
        st.rerun()


def test_payment_guide(popup_key: str | None = None) -> None:
    """Show the guide, only with real Razorpay test keys (demo mode has its own simulated checkout page).

    With popup_key, it opens by itself once as a pop-up (for example right after a link is created); a button reopens
    it at any time.
    """
    if settings().payments_mode != "test":
        return
    if popup_key is not None and st.session_state.get("guide_popup_shown") != popup_key:
        st.session_state["guide_popup_shown"] = popup_key
        _guide_dialog()
    if st.button("🧪 How to pay this test link", key=f"guide_btn_{popup_key}"):
        _guide_dialog()


def scroll_to_top() -> None:
    """Jump the page back to the top (Streamlit keeps the old scroll position when the content changes)."""
    import streamlit.components.v1 as components
    components.html(
        "<script>/* %s */\n" % time.time()
        + "const go=()=>{const m=window.parent.document.querySelector('[data-testid=\"stMain\"]');"
        + "if(m){m.scrollTo({top:0,behavior:'instant'});}window.parent.scrollTo(0,0);};"
        + "go();setTimeout(go,150);setTimeout(go,600);</script>",
        height=0,
    )

