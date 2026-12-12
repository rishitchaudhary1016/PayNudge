"""Page 3: ask simple questions about your invoices."""
import streamlit as st

import common
from paynudge.qa import answer, classify

st.title("💬 Ask PayNudge")
common.demo_banner()
st.caption("The AI only works out what you're asking. The numbers come straight from your invoice data, "
           "and payment status comes from Razorpay.")

examples = ["Who still owes me money?", "What's overdue?", "How much is pending in total?",
            "What is due this week?", "What has been paid?"]
cols = st.columns(len(examples))
for col, ex in zip(cols, examples):
    if col.button(ex, use_container_width=True):
        st.session_state.question = ex

q = st.text_input("Your question", key="question", placeholder="e.g. who still owes me money?")
if q:
    intent, how = classify(common.ai(), q)
    st.markdown(answer(common.conn(), intent, common.today()))
    st.caption(f"Understood as '{intent.get('intent')}' by {how}.")
