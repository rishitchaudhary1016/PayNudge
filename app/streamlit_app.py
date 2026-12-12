"""PayNudge - Streamlit entry point.  Run:  streamlit run app/streamlit_app.py"""
import streamlit as st

st.set_page_config(page_title="PayNudge", page_icon="💸", layout="wide")

import common  # noqa: E402  (needs set_page_config first)

common.guard_live_key()

pages = [
    st.Page("views/new_invoice.py", title="New invoice", icon="📄", default=True),
    st.Page("views/invoices.py", title="Invoices & reminders", icon="📋", url_path="invoices"),
    st.Page("views/ask.py", title="Ask PayNudge", icon="💬", url_path="ask"),
    st.Page("views/setup.py", title="Setup & keys", icon="🔑", url_path="setup"),
]
if common.settings().payments_mode == "demo":
    pages.append(st.Page("views/demo_checkout.py", title="Demo checkout", icon="🧪", url_path="demo_checkout"))

nav = st.navigation(pages)
common.sidebar()
nav.run()
