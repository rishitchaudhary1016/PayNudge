"""Page 4: which mode is running, and whether your keys work (keys are never displayed)."""
import streamlit as st

import common
from paynudge.config import ROOT, db_path_for
from paynudge.setup_check import check_ai, check_razorpay

st.title("🔑 Setup & keys")
s = common.settings()
pay, ai_label = common.mode_labels()
c1, c2 = st.columns(2)
c1.metric("Payments", "Test mode" if s.payments_mode == "test" else "Demo (simulated)")
c2.metric("AI", {"gemini": "Gemini"}.get(s.ai_mode, "Demo"))
_db = db_path_for(s)
st.caption(f"Database file: {_db.relative_to(ROOT) if _db.is_relative_to(ROOT) else _db.name}")   # never a personal folder path

if st.button("Check my keys now", type="primary"):
    with st.spinner("Checking (your keys are never shown)..."):
        for label, (status, msg) in (("Razorpay", check_razorpay(s)), ("AI", check_ai(s))):
            (st.success if status == "OK" else st.warning)(f"**{label}: {status}** - {msg}")

st.markdown(f"""
### How to add your keys
1. Open the file **`.env`** in the PayNudge folder (the folder that has `run.bat`) with Notepad.
   If there is no `.env`, copy `.env.example` and rename the copy to `.env` (run.bat does this for you).
2. Paste your **Razorpay test** Key Id and Key Secret after `RAZORPAY_KEY_ID=` and `RAZORPAY_KEY_SECRET=`.
3. Paste your Gemini key after `GEMINI_API_KEY=` (free tier).
4. Save, close this browser tab and the black window, then double-click **run.bat** again.

Full step-by-step instructions with screenshots: **HOW_TO_RUN.md**.

**Safety:** only `rzp_test_` keys are accepted. If a live key (`rzp_live_`) is found, the app refuses to start.
Keys are read only from `.env`, which is excluded from git and from the project zip.
""")
