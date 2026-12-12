"""Checks your .env keys in plain words. Never prints the keys themselves.

Run automatically by run.bat / run.sh, or by hand:
    .venv\\Scripts\\python check_setup.py            (Windows)
    .venv/bin/python check_setup.py                 (Mac/Linux)
Exit code 2 means a LIVE Razorpay key was found and the app must not start.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from paynudge.config import load_settings  # noqa: E402
from paynudge.setup_check import check_ai, check_razorpay  # noqa: E402


def main() -> int:
    env = ROOT / ".env"
    print("\n=== PayNudge setup check ===")
    if not env.exists():
        print("No .env file found. Copy .env.example to .env and paste your keys (run.bat does this for you).")
    s = load_settings()
    online = "--offline" not in sys.argv
    rz_status, rz_msg = check_razorpay(s, online)
    ai_status, ai_msg = check_ai(s, online)
    print(f"Razorpay test key : {rz_status:<16} {rz_msg}")
    print(f"AI key            : {ai_status:<16} {ai_msg}")
    if rz_status == "LIVE KEY REJECTED":
        print("\nSTOP: PayNudge only runs with Razorpay TEST keys. Fix .env and try again.")
        return 2
    demo_parts = []
    if rz_status != "OK":
        demo_parts.append("payments are simulated")
    if ai_status != "OK":
        demo_parts.append("AI uses pre-recorded results")
    if demo_parts:
        print(f"\nThe app will start in DEMO MODE ({'; '.join(demo_parts)}). Everything still works.")
        if rz_status not in ("OK", "MISSING") or ai_status not in ("OK", "MISSING"):
            print("A key is present but not working - see the message above. Until it is fixed, demo mode is used.")
    else:
        print("\nAll keys work. The app will use Razorpay TEST mode and the real AI.")
    print("Your keys were not displayed. Never share your .env file.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
