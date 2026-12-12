"""Demo mode only: a stand-in for Razorpay's hosted checkout page. No real payment happens here."""
import streamlit as st

import common
from paynudge.money import format_inr

st.title("🧪 Demo checkout")
st.error("This is a **simulated** checkout page for demo mode. It is not Razorpay and no money moves. "
         "With real test keys, the link opens Razorpay's own test checkout instead.")
client = common.payments()
link_id = st.query_params.get("link", "")
if not link_id or not hasattr(client, "simulate_payment"):
    st.info("Open this page from a demo payment link.")
    st.stop()
try:
    link = client.fetch_link(link_id)
except KeyError:
    st.warning("Unknown demo link.")
    st.stop()
st.metric(link.get("description") or "Payment", format_inr(link["amount"]))
st.caption(f"Billed to {link.get('customer', {}).get('name', '')} · link {link['id']} · status {link['status']}")
if link["status"] == "paid":
    st.success("Already paid.")
elif st.button("Simulate a successful payment", type="primary"):
    client.simulate_payment(link_id)
    st.success("Payment simulated. Go to **Invoices & reminders** and press **Refresh payment status**.")
st.page_link("views/invoices.py", label="Go to Invoices & reminders", icon="📋")
