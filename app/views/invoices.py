"""Page 2: every invoice, its payment status (from Razorpay) and the reminder to send today."""
from datetime import timedelta

import pandas as pd
import streamlit as st

import common
from paynudge import db
from paynudge.dates import human_due, parse_date
from paynudge.messages import build_facts, draft_message, whatsapp_link
from paynudge.money import format_inr
from paynudge.payments import create_payment_link, refresh_status
from paynudge.qa import summarize, summary_facts
from paynudge.reminders import reminder_state

conn = common.conn()
today = common.today()
ss = st.session_state

st.title("📋 Invoices & reminders")
common.demo_banner()

STAGE_LABEL = {"upcoming": "Not due yet", "friendly": "Friendly reminder (due date)",
               "gentle": "Gentle reminder (+3 days)", "firm": "Firm reminder (+7 days)", "paid": "Paid ✅",
               "closed": "Closed", "no_due_date": "No due date"}


def seed_demo():
    """Five example invoices at different stages, with simulated links. Demo mode only."""
    from paynudge.models import InvoiceData, LineItem
    from paynudge.models import ExtractionResult
    from paynudge.pipeline import save_confirmed
    examples = [
        ("Kavya Iyer", "9876501234", "kavya@example.com", "DEMO-101", -20, -5, 18000, 0, "paid"),
        ("Bright Minds Coaching", "9123456780", "accounts@brightminds.example", "DEMO-102", -25, -9, 12000, 2160, None),
        ("Rohan Kapoor", "9988776655", None, "DEMO-103", -12, -4, 7500, 0, None),
        ("Zestly Foods Pvt Ltd", "9812345670", "finance@zestly.example", "DEMO-104", -15, 0, 25000, 4500, None),
        ("Meera Nair", "9000012345", "meera@example.com", "DEMO-105", -2, 12, 4000, 0, None),
    ]
    client = common.payments()
    for name, phone, email, num, inv_off, due_off, sub, tax, status in examples:
        data = InvoiceData(client_name=name, client_phone=phone, client_email=email, invoice_number=num,
                           invoice_date=(today + timedelta(days=inv_off)).isoformat(),
                           due_date=(today + timedelta(days=due_off)).isoformat(),
                           line_items=[LineItem("Professional services", 1, sub, sub)],
                           subtotal=sub, tax=tax, total=sub + tax)
        inv_id = save_confirmed(conn, data, ExtractionResult(data=data, method="demo seed"), [], set(),
                                "demo seed", is_demo=True)
        inv = db.get_invoice(conn, inv_id)
        link = create_payment_link(client, conn, inv, inv["total_paise"])
        if status == "paid":
            client.simulate_payment(link["id"])
            refresh_status(client, conn, db.get_invoice(conn, inv_id))


invoices = db.list_invoices(conn)
if not invoices:
    st.info("No invoices yet. Create one on the **New invoice** page.")
    if common.settings().payments_mode == "demo" and st.button("Load 5 demo invoices"):
        seed_demo()
        st.rerun()
    st.stop()

c1, c2 = st.columns([1, 3])
if c1.button("🔄 Refresh payment status", type="primary",
             help="Asks Razorpay for the real status of every unpaid link. Status is never guessed."):
    client, errors = common.payments(), []
    for inv in invoices:
        if inv.get("plink_id") and inv.get("plink_status") not in ("paid", "cancelled", "expired"):
            try:
                refresh_status(client, conn, inv)
            except Exception as exc:
                errors.append(f"{inv['invoice_number']}: {exc}")
    if errors:
        st.error("Could not refresh: " + "; ".join(errors))
    st.rerun()
checked = [i["status_checked_at"] for i in invoices if i.get("status_checked_at")]
c2.caption(f"Status source: {'Razorpay API (test mode)' if common.settings().payments_mode == 'test' else 'mock Razorpay (demo)'}"
           + (f" · last checked {max(checked).replace('T', ' ')}" if checked else ""))

if any(i.get("plink_id") and i.get("plink_status") not in ("paid", "cancelled", "expired") for i in invoices):
    common.test_payment_guide(expanded=False)

facts = summary_facts(conn, today)
m1, m2, m3 = st.columns(3)
m1.metric("Unpaid", facts["unpaid_amount"], f"{facts['unpaid_count']} invoice(s)", delta_color="off")
m2.metric("Overdue", facts["overdue_amount"], f"{facts['overdue_count']} invoice(s)", delta_color="off")
m3.metric("Paid", facts["paid_amount"], f"{facts['paid_count']} invoice(s)", delta_color="off")
if st.button("✍️ Summarise my situation"):
    ss.summary = summarize(common.ai(), facts)
if ss.get("summary"):
    st.info(ss.summary[0])
    st.caption(f"Written by: {ss.summary[1]} · numbers computed by code")

rows = []
for inv in invoices:
    state = reminder_state(inv["due_date"], inv.get("plink_status"), today)
    rows.append({"Invoice": inv["invoice_number"], "Client": inv["client_name"],
                 "Amount": format_inr(inv["total_paise"]),
                 "Due": parse_date(inv["due_date"]).strftime("%d %b %Y") if inv["due_date"] else "-",
                 "When": human_due(parse_date(inv["due_date"]), today) if state.stage not in ("paid", "closed") else "",
                 "Payment status (Razorpay)": inv.get("plink_status"),
                 "Reminder today": STAGE_LABEL[state.stage]})
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

st.markdown("#### Reminders and details")
for inv in invoices:
    state = reminder_state(inv["due_date"], inv.get("plink_status"), today)
    icon = {"paid": "✅", "firm": "🔴", "gentle": "🟠", "friendly": "🟡"}.get(state.stage, "⚪")
    with st.expander(f"{icon} {inv['invoice_number']} · {inv['client_name']} · {format_inr(inv['total_paise'])} · "
                     f"{STAGE_LABEL[state.stage]}"):
        if not inv.get("plink_id"):
            st.warning("No payment link yet.")
            if st.button("Create payment link now", key=f"mk_{inv['id']}"):
                try:
                    create_payment_link(common.payments(), conn, inv, inv["total_paise"])
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
            continue
        st.markdown(f"Payment link: [{inv['plink_url']}]({inv['plink_url']}) · status **{inv['plink_status']}**")
        if state.stage in ("friendly", "gentle", "firm"):
            tone = state.stage
            lang = st.radio("Language", ["English", "Hinglish"], horizontal=True, key=f"lg_{inv['id']}")
            lang_code = "en" if lang == "English" else "hinglish"
            key = f"rem_{inv['id']}_{tone}_{lang_code}"
            if st.button(f"Draft {tone} reminder", key="b" + key):
                f = build_facts(inv, inv["plink_url"], db.get_setting(conn, "sender_name", ""), today)
                ss[key] = draft_message(common.ai(), f, tone, lang_code)
                db.log_event(conn, inv["id"], "reminder_drafted", f"{tone}/{lang_code} via {ss[key][1]}")
            if key in ss:
                text = st.text_area("Reminder (edit if you like)", ss[key][0], height=140, key="t" + key)
                st.caption(f"Written by: {ss[key][1]} · tone chosen by the schedule, not the AI")
                st.link_button("Open WhatsApp with this reminder ↗", whatsapp_link(inv["client_phone"], text))
        elif state.stage == "upcoming":
            st.caption(f"No reminder needed yet. First (friendly) reminder on {state.next_reminder_on.strftime('%d %b %Y')}.")
        events = db.events_for(conn, inv["id"])
        if events:
            st.caption("History: " + " · ".join(f"{e['at'][:16].replace('T', ' ')} {e['kind']}" for e in events))
