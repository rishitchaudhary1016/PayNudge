"""Page 1: upload an invoice -> AI reads it -> rules check it -> you confirm -> payment link -> message."""
import io
import math

import pandas as pd
import pdfplumber
import streamlit as st

import common
from paynudge import db
from paynudge.dates import iso, parse_date
from paynudge.messages import build_facts, draft_message, whatsapp_link
from paynudge.models import InvoiceData, LineItem
from paynudge.money import format_inr, rupees_to_paise
from paynudge.limits import DailyLimitReached
from paynudge.payments import AmountMismatchError, create_payment_link
from paynudge.pipeline import extract_and_check, recheck, save_confirmed
from paynudge.readers import IMAGE_TYPES, read_bytes, read_text
from paynudge.rules import can_create_link

conn = common.conn()
today = common.today()
ss = st.session_state

st.title("📄 New invoice → payment link")
common.demo_banner()


def reset():
    for k in ("draft", "created_id", "msg"):
        ss.pop(k, None)


def preview_image(data: bytes, name: str):
    """A picture of the original invoice, shown next to the fields so you can compare."""
    suffix = name.lower().rsplit(".", 1)[-1]
    if suffix == "pdf":
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            img = pdf.pages[0].to_image(resolution=110).original
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
    if "." + suffix in IMAGE_TYPES:
        return data
    return None


def run_extraction(data: bytes | None, text: str | None, name: str):
    with st.spinner("Reading the invoice..."):
        inp = read_bytes(data, name) if data is not None else read_text(text)
        result, checks = extract_and_check(common.ai(), inp, original=data if data is not None else text,
                                           conn=conn, today=today)
    ss.draft = {"result": result, "source_name": name, "id": ss.get("draft_counter", 0) + 1,
                "preview": preview_image(data, name) if data is not None else None,
                "text": inp.text}
    ss.draft_counter = ss.draft["id"]
    ss.pop("created_id", None)


# ------------------------------------------------------------------ step 3: send
if ss.get("created_id"):
    inv = db.get_invoice(conn, ss.created_id)
    if ss.get("scrolled_for") != ss.created_id or ss.pop("scroll_top", False):
        ss.scrolled_for = ss.created_id  # start step 3 at the top: link and message first, not the old scroll spot
        common.scroll_to_top()
    st.success(f"Payment link created for **{format_inr(inv['total_paise'])}** "
               f"({'Razorpay test mode' if common.settings().payments_mode == 'test' else 'demo link'}).")
    st.markdown(f"**Step 3 of 3 - Send it yourself.** Link: [{inv['plink_url']}]({inv['plink_url']})")
    common.test_payment_guide(popup_key=f"created_{ss.created_id}")
    lang = st.radio("Message language", ["English", "Hinglish"], horizontal=True, key="lang_new")
    lang_code = "en" if lang == "English" else "hinglish"
    msg_key = (ss.created_id, lang_code)
    if ss.get("msg", {}).get("key") != msg_key:
        facts = build_facts(inv, inv["plink_url"], db.get_setting(conn, "sender_name", ""), today)
        with st.spinner("Writing the message..."):
            text, how = draft_message(common.ai(), facts, "request", lang_code)
        ss.msg = {"key": msg_key, "text": text, "how": how}
        db.log_event(conn, inv["id"], "message_drafted", f"request/{lang_code} via {how}")
    text = st.text_area("Message (you can edit it)", ss.msg["text"], height=160, key=f"msgbox_{msg_key}")
    st.caption(f"Written by: {ss.msg['how']}")
    c1, c2 = st.columns(2)
    c1.link_button("Open WhatsApp with this message ↗", whatsapp_link(inv["client_phone"], text),
                   type="primary", use_container_width=True)
    c2.link_button("Open the payment link ↗", inv["plink_url"], use_container_width=True)
    st.info("PayNudge never sends messages for you. WhatsApp opens with the text typed in; you check it and press Send.")
    if st.button("Start a new invoice"):
        reset()
        st.rerun()
    st.stop()

# ------------------------------------------------------------------ step 1: input
st.markdown("**Step 1 of 3 - Give PayNudge an invoice.** PDF, photo or pasted text.")
t_up, t_paste, t_sample = st.tabs(["Upload a file", "Paste text", "Try a sample invoice"])
with t_up:
    up = st.file_uploader("Invoice file", type=["pdf", "png", "jpg", "jpeg", "webp", "txt"])
    if up is not None and st.button("Read this invoice", type="primary", key="read_up"):
        run_extraction(up.getvalue(), None, up.name)
with t_paste:
    pasted = st.text_area("Paste the invoice text (for example from WhatsApp or email)", height=160)
    if st.button("Read this text", type="primary", key="read_paste", disabled=not pasted.strip()):
        run_extraction(None, pasted, "pasted text")
with t_sample:
    samples = sorted(p for p in common.SAMPLES_DIR.glob("*") if p.is_file()) if common.SAMPLES_DIR.exists() else []
    if samples:
        pick = st.selectbox("Sample invoice", samples, format_func=lambda p: p.name)
        if st.button("Read this sample", type="primary", key="read_sample"):
            run_extraction(pick.read_bytes(), None, pick.name)
    else:
        st.caption("No sample invoices found in data/samples.")

draft = ss.get("draft")
if not draft:
    st.stop()

# ------------------------------------------------------------------ step 2: review
result = draft["result"]
d: InvoiceData = result.data
k = f"_{draft['id']}"
st.divider()
st.markdown(f"**Step 2 of 3 - Check what was read from _{draft['source_name']}_.** "
            "Fix anything that's wrong. Nothing happens until you confirm.")
if result.error:
    st.error(f"The AI could not read this invoice ({result.error}). You can type the fields in yourself.")
_conf_label = "AI self-rated confidence" if result.method.startswith(("gemini", "demo")) \
    else "reader confidence (share of fields found)"
st.caption(f"Read by: {result.method} · source: {result.source_kind} · {_conf_label}: "
           f"{result.confidence:.0%} · {result.latency_s}s")
for note in result.notes:
    st.caption("ℹ️ " + note)

left, right = st.columns([3, 2])
with left:
    c1, c2 = st.columns(2)
    client_name = c1.text_input("Client name", d.client_name or "", key="cn" + k)
    invoice_number = c2.text_input("Invoice number", d.invoice_number or "", key="in" + k)
    client_phone = c1.text_input("Client phone (for WhatsApp)", d.client_phone or "", key="cp" + k)
    client_email = c2.text_input("Client email", d.client_email or "", key="ce" + k)
    invoice_date = c1.date_input("Invoice date", parse_date(d.invoice_date), format="DD/MM/YYYY", key="id" + k)
    due_date = c2.date_input("Due date", parse_date(d.due_date), format="DD/MM/YYYY", key="dd" + k)
    items_df = pd.DataFrame([vars(i) for i in d.line_items] or [{"description": "", "quantity": None,
                                                                   "rate": None, "amount": None}],
                            columns=["description", "quantity", "rate", "amount"])
    edited = st.data_editor(items_df, num_rows="dynamic", use_container_width=True, key="li" + k,
                            column_config={"description": "Line item", "quantity": "Qty",
                                           "rate": st.column_config.NumberColumn("Rate (₹)", format="%.2f"),
                                           "amount": st.column_config.NumberColumn("Amount (₹)", format="%.2f")})
    c3, c4, c5 = st.columns(3)
    subtotal = c3.number_input("Subtotal (₹)", value=d.subtotal, min_value=0.0, step=100.0, format="%.2f", key="st" + k)
    tax = c4.number_input("Tax (₹)", value=d.tax, min_value=0.0, step=10.0, format="%.2f", key="tx" + k)
    total = c5.number_input("Total (₹)", value=d.total, min_value=0.0, step=100.0, format="%.2f", key="tt" + k)
    c6, c7 = st.columns([2, 1])
    amount_due = c6.number_input("Amount due (₹), only if different from the total (after TDS, an advance...)",
                                 value=d.amount_due, min_value=0.0, step=100.0, format="%.2f", key="ad" + k)
    currency = c7.text_input("Currency", d.currency or "INR", key="cu" + k)
    flagged = bool(d.already_paid or d.not_payment_request or (d.invoice_count or 1) > 1 or d.instructions_to_ai)
    with st.expander("What the document says about payment", expanded=flagged):
        already_paid = st.checkbox("Already paid (e.g. 'Total paid', balance 0)", value=bool(d.already_paid),
                                   key="ap" + k)
        not_request = st.checkbox("Says not to pay with it ('do not pay', auto-debit, 'not a demand for payment')",
                                  value=bool(d.not_payment_request), key="np" + k)
        invoice_count = st.number_input("Separate invoices in this file", value=int(d.invoice_count or 1),
                                        min_value=1, step=1, key="ic" + k)
        amount_in_words = st.text_input("Total in words, as printed", d.amount_in_words or "", key="aw" + k)
with right:
    if draft["preview"]:
        st.image(draft["preview"], caption="Original invoice", use_container_width=True)
    elif draft["text"]:
        st.text_area("Original text", draft["text"], height=380, disabled=True)


def _num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


items = [LineItem(str(r["description"] or ""), _num(r["quantity"]), _num(r["rate"]), _num(r["amount"]))
         for _, r in edited.iterrows() if str(r["description"] or "").strip() or _num(r["amount"]) is not None]
current = InvoiceData(client_name=client_name.strip() or None, client_phone=client_phone.strip() or None,
                      client_email=client_email.strip() or None, invoice_number=invoice_number.strip() or None,
                      invoice_date=iso(invoice_date), due_date=iso(due_date), line_items=items,
                      subtotal=subtotal, tax=tax, total=total, amount_due=amount_due,
                      currency=currency.strip() or None, already_paid=already_paid, not_payment_request=not_request,
                      invoice_count=int(invoice_count), amount_in_words=amount_in_words.strip() or None,
                      instructions_to_ai=d.instructions_to_ai)
request = current.amount_to_request()
checks = recheck(current, result, conn, today)

st.markdown("#### Safety checks")
acknowledged = set()
if not checks:
    st.success("All checks passed: required fields present, totals add up, amount within limit, "
               "new invoice number, due date not in the past, rupees, not already paid.")
for c in checks:
    if c.severity == "block":
        st.error(f"**Must fix - {c.code.replace('_', ' ').title()}:** {c.message}")
    else:
        st.warning(f"**Please confirm - {c.code.replace('_', ' ').title()}:** {c.message}")
        if st.checkbox("I've checked this and it's correct", key=f"ack_{c.code}{k}"):
            acknowledged.add(c.code)

ready = can_create_link(checks, acknowledged)
amount_text = format_inr(rupees_to_paise(request)) if request else "-"
confirm = st.checkbox(f"I confirm these details. Create a payment link for **{amount_text}**.",
                      disabled=not ready, key="confirm" + k)
if not ready:
    st.caption("Fix the red items and tick every yellow item to continue.")
if st.button("Save invoice and create payment link", type="primary", disabled=not (ready and confirm)):
    inv_id = save_confirmed(conn, current, result, checks, acknowledged, draft["source_name"],
                            is_demo=common.settings().payments_mode == "demo")
    inv = db.get_invoice(conn, inv_id)
    try:
        create_payment_link(common.payments(), conn, inv, confirmed_total_paise=rupees_to_paise(request))
    except (AmountMismatchError, DailyLimitReached) as exc:
        st.error(str(exc))
        st.stop()
    except Exception as exc:  # e.g. wrong keys or no internet
        db.log_event(conn, inv_id, "link_error", f"{type(exc).__name__}: {exc}")
        st.error(f"The invoice was saved, but Razorpay returned an error: {exc}. "
                 "Check your keys on the Setup page, then create the link from the Invoices page.")
        st.stop()
    ss.created_id = inv_id
    ss.pop("draft", None)
    st.rerun()
