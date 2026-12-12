"""Settings and secrets.

Keys are read ONLY from the .env file (or the environment). This module never
prints or logs a key. It decides which "mode" each part of the app runs in:

* Payments: "test" (real Razorpay test-mode API) or "demo" (mock client).
* AI:       "gemini" (real LLM) or "demo" (pre-recorded + rule-based reader).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH_DEFAULT = DATA_DIR / "paynudge.db"

# Business constants (product decisions, see docs/decision_log.md)
HIGH_AMOUNT_LIMIT_RUPEES = 50_000          # stop and ask above this amount
TOTALS_TOLERANCE_PAISE = 100               # allow up to Rs 1 of rounding difference
MIN_IMAGE_PX = 600   # a photo smaller than this on its longer side is too small to read amounts
LOW_CONFIDENCE_THRESHOLD = 0.6             # model's own confidence below this -> ask
REMINDER_OFFSETS = {"friendly": 0, "gentle": 3, "firm": 7}  # days after due date

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"   # higher free daily limit than 3.8-flash / 4-hydrogen (20 a day each)


class LiveKeyError(RuntimeError):
    """Raised when a live (real money) Razorpay key is configured."""


@dataclass
class Settings:
    razorpay_key_id: str
    razorpay_key_secret: str
    gemini_api_key: str
    gemini_model: str
    db_path: Path
    force_demo: bool

    # ---- payment mode -------------------------------------------------
    @property
    def razorpay_is_live_key(self) -> bool:
        return self.razorpay_key_id.strip().startswith("rzp_live_")

    @property
    def payments_mode(self) -> str:
        if self.force_demo:
            return "demo"
        if self.razorpay_is_live_key:
            raise LiveKeyError(
                "A LIVE Razorpay key (rzp_live_...) was found in .env. PayNudge only "
                "works with TEST keys (rzp_test_...). Replace it with your test key."
            )
        if self.razorpay_key_id.startswith("rzp_test_") and self.razorpay_key_secret:
            return "test"
        return "demo"

    # ---- AI mode ------------------------------------------------------
    @property
    def ai_mode(self) -> str:
        if self.force_demo:
            return "demo"
        return "gemini" if self.gemini_api_key else "demo"

    @property
    def is_full_demo(self) -> bool:
        return self.payments_mode == "demo" and self.ai_mode == "demo"


def _clean(value: str | None) -> str:
    """Strip spaces/quotes people often paste by accident; treat placeholders as empty."""
    if not value:
        return ""
    value = value.strip().strip('"').strip("'").strip()
    if value.lower().startswith("paste") or value in {"...", "xxx", "your_key_here"}:
        return ""
    return value


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    return Settings(
        razorpay_key_id=_clean(os.getenv("RAZORPAY_KEY_ID")),
        razorpay_key_secret=_clean(os.getenv("RAZORPAY_KEY_SECRET")),
        gemini_api_key=_clean(os.getenv("GEMINI_API_KEY")),
        gemini_model=_clean(os.getenv("GEMINI_MODEL")) or DEFAULT_GEMINI_MODEL,
        db_path=_project_path(_clean(os.getenv("PAYNUDGE_DB"))) or DB_PATH_DEFAULT,
        force_demo=_clean(os.getenv("PAYNUDGE_FORCE_DEMO")).lower() in {"1", "true", "yes"},
    )


def today():
    """Today's date. PAYNUDGE_TODAY=YYYY-MM-DD can pin it (used for repeatable demos and screenshots)."""
    from datetime import date
    pinned = _clean(os.getenv("PAYNUDGE_TODAY"))
    return date.fromisoformat(pinned) if pinned else date.today()


def _project_path(value: str) -> Path | None:
    """A relative PAYNUDGE_DB is taken relative to the project folder, not to wherever the app was started."""
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def db_path_for(settings: "Settings") -> Path:
    """Demo payments and real test-mode payments are kept in separate database files,
    so fake demo links never get sent to the real Razorpay API."""
    if settings.payments_mode == "demo":
        return settings.db_path.with_name(settings.db_path.stem + "_demo.db")
    return settings.db_path


def mask(secret: str) -> str:
    """Never show a key. Only say whether one is present."""
    return "present" if secret else "missing"
