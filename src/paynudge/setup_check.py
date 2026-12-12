"""Checks whether the keys in .env are present and working - without ever showing them.

Used by check_setup.py (run automatically by run.bat / run.sh) and by the Setup page.
Each check returns (status, plain-English explanation).
"""
from __future__ import annotations

from .config import Settings


def check_razorpay(s: Settings, online: bool = True) -> tuple[str, str]:
    key_id, secret = s.razorpay_key_id, s.razorpay_key_secret
    if key_id.startswith("rzp_live_"):
        return "LIVE KEY REJECTED", ("RAZORPAY_KEY_ID is a LIVE key (rzp_live_...). PayNudge refuses live keys. "
                                     "Switch the Razorpay dashboard to Test Mode and generate a test key.")
    if not key_id and not secret:
        return "MISSING", "No Razorpay keys in .env. Payment links will be simulated (demo mode)."
    if not key_id or not secret:
        return "MISSING", "Only one of RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET is filled in. Add both."
    if not key_id.startswith("rzp_test_"):
        return "INVALID", "RAZORPAY_KEY_ID should start with rzp_test_. Check you copied the Key Id, not the secret."
    if not online:
        return "OK", "Test keys present (not checked online)."
    try:
        from .payments import RazorpayTestClient
        RazorpayTestClient(key_id, secret).check_keys()
        return "OK", "Razorpay test keys work."
    except Exception as exc:
        text = str(exc).lower()
        if "authentication" in text or "401" in text or "unauthorized" in text:
            return "INVALID", "Razorpay rejected the keys. Re-copy both values, or generate a new test key."
        return "NETWORK ERROR", f"Could not reach Razorpay ({type(exc).__name__}). Check your internet connection."


def check_ai(s: Settings, online: bool = True) -> tuple[str, str]:
    mode = s.ai_mode if not s.force_demo else "demo"
    if mode == "demo":
        return "MISSING", "No AI key in .env. Demo AI will be used (pre-recorded results + simple rule-based reader)."
    if not online:
        return "OK", f"{mode} key present (not checked online)."
    try:
        from google import genai
        client = genai.Client(api_key=s.gemini_api_key)
        client.models.get(model=s.gemini_model)
        return "OK", f"Gemini key works (model {s.gemini_model})."
    except Exception as exc:
        name, text = type(exc).__name__, str(exc).lower()
        if "notfound" in name.lower() or "404" in text or "not found" in text:
            return "INVALID", "The key works but the model name was not found. Clear GEMINI_MODEL in .env."
        if any(w in text for w in ("api key", "api_key", "401", "403", "authentication", "permission", "invalid")):
            return "INVALID", f"The {mode} API rejected the key. Re-copy it from the provider's website."
        return "NETWORK ERROR", f"Could not reach the {mode} API ({name}). Check your internet connection."
