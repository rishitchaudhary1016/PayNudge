"""Shared helpers for all Streamlit pages: settings, database, AI and payment clients, sidebar."""
from __future__ import annotations

import hashlib
import sys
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
