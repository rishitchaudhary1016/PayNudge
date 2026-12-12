# PayNudge - Decision log

Every major product and technical decision, the options considered, the reasoning, and the trade-off accepted.
Format per decision: **Decision · Alternatives considered · Why · Trade-off accepted.**

## The decisions that matter most

1. **D3 - What AI does vs what plain rules do** (the heart of the project)
2. **D5 - Human-in-the-loop: never create a link or send a message without the user**
3. **D4 - The "stop and ask" conditions, and which ones block vs need a tick** (six at first; eight more were added
   after testing on real documents, D22)
4. **D11 - North-star metric: % of invoices paid within 7 days of the due date**
5. **D14 / D15 - How extraction works and how "low confidence" is detected** (evaluation finding: the AI's self-rated
   confidence was 0.95-1.0 on every invoice, including its one real error, so rules and human review carry the safety load)
6. **D13 - Which AI model** (free-tier limits drove the choice)
7. **D22 - Testing on real documents, and what changed because of it** (the biggest finding: risk was judgement, not reading)

---

## Product decisions

### D1 · Target user: Indian freelancers and solo service providers (context for D3-D5)
- **Alternatives:** (a) all MSMEs; (b) small shops/kirana (Khatabook's users); (c) agencies with finance staff.
- **Why:** The research shows the pain is sharpest for one-person businesses: no finance team, small amounts not worth
  legal action, and a personal relationship with the client that makes chasing awkward (research.md §3).
  Shops are already served by credit-ledger apps (Khatabook, OkCredit); agencies already use Zoho/Tally.
- **Trade-off:** a smaller, price-sensitive segment; government MSME data only partly covers freelancers.

### D2 · Start from the invoice the user already made (don't build an invoice creator)
- **Alternatives:** (a) an invoice builder like Zoho/Refrens; (b) a plain "create payment link" form; (c) reminders only.
- **Why:** Freelancers already make invoices in Canva/Word/Docs. Every incumbent makes them re-create or re-type it
  (research.md §5-6). Reading the existing invoice removes the re-typing step, and that is the one step where AI genuinely helps.
- **Trade-off:** we depend on extraction accuracy, which is why D4/D5 exist.

### D3 · AI vs plain rules
| Job | Who does it | Why |
|---|---|---|
| Reading a messy invoice (PDF, photo, pasted text) into fields | **AI** (LLM with JSON output; vision model for images) | Layouts vary endlessly; rules can't read photos at all. Our evaluation shows the rule-based reader failing on most invoices (eval_report.md). |
| Writing payment requests and reminders in the right tone, English or Hinglish | **AI** | Tone and language are what LLMs are good at; templates sound robotic. |
| Understanding a free-text question ("who still owes me?") and writing short summaries | **AI** (intent only) | Natural language in, but the answer's numbers come from code. |
| Line items + tax = total | **Rules** | Arithmetic must be exact and explainable. |
| Rupees -> paise conversion | **Rules** (Decimal, half-up rounding) | A float error here means a link for the wrong amount. |
| Due-date maths ("Net 15"), reminder schedule (0 / +3 / +7 days) | **Rules** | Deterministic, testable, same answer every time. |
| Payment status | **Razorpay API only** | Status is a fact owned by the payment system; an AI must never guess "paid". |
| Duplicate detection | **Rules** | A lookup in our database, not a judgement. |
- **Alternatives:** (a) "AI does everything" (one agent that reads, checks, creates and sends); (b) "no AI" (forms + regex).
- **Why:** Use AI only where the input is unstructured language or images, and rules wherever the answer must be exactly
  right, auditable or repeatable. Money, dates and status are all in the second group.
- **Trade-off:** more code to maintain than a single agent prompt; the AI can't "fix" a wrong total for you, it can only flag it.

### D4 · The "stop and ask" rules
PayNudge stops and asks instead of acting when any of these is true:

| Condition | Severity | Why this severity |
|---|---|---|
| A required field is missing (client name, invoice number, invoice date, due date, total, and at least one of phone/email) | **Block** - must fix | Can't create or send a correct link without it. |
| Totals don't add up (qty x rate, items -> subtotal, subtotal + tax -> total; ₹1 tolerance) | **Block** - must fix | Either the invoice or the extraction is wrong; we don't know which amount to charge. |
| Amount over ₹50,000 | **Confirm** - tick to proceed | Large amounts are legitimate but a mistake is costly. |
| Invoice number already exists | **Confirm** | Could be a resend; could be a double charge. |
| Due date in the past | **Confirm** | Could be a late invoice; could be a misread date. |
| Low extraction confidence | **Confirm** | AI self-rated confidence < 0.6, or AI marked a key field as unsure, or the invoice number / total was not found in the document text. |
| *Added after real-document testing (D22):* already paid / balance ₹0; "do not pay" or "not a demand for payment"; several invoices in one file; not in rupees; amount in words ≠ figures; photo under 600 px | **Block** | Each produced (or would produce) a link for money not owed or the wrong amount on real documents. |
| *Added (D22):* amount due differs from the total (TDS, advance); text addressed to the AI | **Confirm** | Legitimate but worth a look; the link asks for the amount due. |
- **Alternatives:** (a) everything blocks (safer but annoying: a ₹60,000 invoice would be impossible); (b) everything is
  a warning (faster but a wrong total could slip through with one click); (c) a single overall "risk score".
- **Why:** Separate "we can't know the right answer" (block) from "this is unusual, please look" (confirm). A single
  score hides *why* we stopped; named reasons teach the user what to check.
- **Numbers to sanity-check:** the ₹50,000 limit and the ₹1 rounding tolerance (Indian
  invoices often round the total to the nearest rupee). The 0.6 confidence threshold is a guess (see D15).

### D5 · Human-in-the-loop: nothing happens without the user
- **Decision:** a payment link is created only after the user ticks "I confirm these details. Create a payment link for
  ₹X" and clicks the button. Messages are never sent by PayNudge: it opens WhatsApp with the text typed in and the user presses Send.
- **Alternatives:** (a) auto-create links when confidence is high; (b) auto-send via WhatsApp Business API or Razorpay's SMS/email notify.
- **Why:** The cost of a wrong link (embarrassment, wrong charge, lost client) is much higher than the cost of one click.
  Sending from the user's own WhatsApp keeps the relationship personal, which is the whole point for a freelancer.
  The code enforces it too: `create_payment_link` refuses if the confirmed amount differs from the saved invoice.
- **Trade-off:** not fully "agentic"; the user still does two clicks. We think that is the right level of autonomy for money.

### D6 · Delivery channel: WhatsApp click-to-chat (wa.me), Razorpay notifications off
- **Alternatives:** (a) WhatsApp Business API (automated, costs per message, needs business verification);
  (b) Razorpay's own SMS/email notify and its built-in reminders.
- **Why:** Freelancers already chase on WhatsApp (research.md §3). wa.me needs no approval or cost and fits D5.
  Razorpay's reminders are SMS/email only, max 3, sent at fixed times (research_notes_technical.md A4), so we set
  `notify: {sms: false, email: false}` and `reminder_enable: false` to avoid double reminders and anything sent without the user.
- **Trade-off:** no delivery or read tracking.

### D7 · Reminder schedule: friendly on the due date, gentle at +3 days, firm at +7 days
- **Alternatives:** reminders before the due date; daily reminders; user-defined schedules.
- **Why:** Simple, predictable, and gets firmer gradually so the user never has to decide "is it rude to ask now?".
  The schedule (code) picks the tone; the AI only writes the words.
- **Trade-off:** one schedule for all clients; no reminder before the due date in v1.

### D8 · Payment status: fetched from Razorpay on demand (polling), no webhooks in v1
- **Alternatives:** (a) webhooks (`payment_link.paid`); (b) AI reading bank SMS; (c) user marks paid manually.
- **Why:** Webhooks need a public URL, which a laptop prototype doesn't have. A "Refresh payment status" button calls
  `payment_link.fetch` for every unpaid link. Status is never guessed or typed by the AI.
- **Trade-off:** status is only as fresh as the last refresh. A real launch should add webhooks.

### D9 · Test mode only; live keys are refused
- **Why:** No real money in a prototype. The app, `check_setup.py` and the payment client all refuse `rzp_live_` keys.

### D10 · Scope (v1 non-goals)
Out of scope: live mode/real money, automatic WhatsApp/SMS/email sending, GST calculation or filing, multiple currencies,
partial payments (so `accept_partial: false`), accounting integrations, multi-user accounts, a mobile app, creating invoices from scratch.
- **Why:** each one adds risk or build time without testing the core bet: "can AI turn an existing invoice into a
  correct, sent payment link faster, safely?"

### D11 · North-star metric: share of invoices paid within 7 days of the due date
- **Alternatives:** (a) number of payment links created; (b) total payment volume (₹ collected); (c) time to create a
  link; (d) number of reminders sent; (e) average days to get paid.
- **Why:** It measures the outcome the freelancer actually wants (getting paid on time), not activity. (a) and (d) can go
  up while users are still unpaid; (b) mostly measures invoice sizes; (c) is an input metric; (e) is skewed by a few very
  late invoices, while a share is robust and easy to explain. The 7-day window matches the firm reminder at +7 days.
- **How it would be measured after launch:** for every invoice whose due date + 7 days has passed in the period,
  numerator = invoices whose Razorpay link reached `paid` with `paid_at <= due_date + 7 days`; denominator = all those
  invoices (paid or not). Report weekly by cohort of due week. Compare against a holdout (users who get links but no reminder
  drafts) to see the effect of reminders.
- **Trade-off:** it only counts payments through PayNudge links; a client who pays by direct UPI looks unpaid unless the
  user marks it. It also lags by 7+ days.

### D12 · Prototype metrics and guardrail
- Field-level extraction accuracy; time from invoice to sent link (PayNudge vs manual Razorpay Dashboard); stop-and-ask
  precision/recall on seeded problems. **Guardrail: zero payment links with a wrong amount.**
- **Why these:** they test the three risks before launch: can AI read invoices (accuracy), is it worth it (time), is it safe (stop-and-ask, guardrail).

---

## Technical decisions

### D13 · LLM provider: Google Gemini
- **Why Gemini:** it has a free tier (good for a student demo) and supports JSON-schema output and image input.
  The evaluation was run with **Gemini (`gemini-3.5-flash-lite`)**.
- **Model choice:** Gemini `gemini-3.5-flash-lite` (stable; `gemini-2.5-flash` is deprecated). This was the third choice:
  - `gemini-4-hydrogen` was first. Its free tier allows only **20 requests per day per model**, and the first full evaluation
    run failed from invoice 16 with `429 RESOURCE_EXHAUSTED`.
  - `gemini-3.8-flash` was second. Same 20-a-day limit (shared with recording the demo samples); that run failed
    after 13 invoices. It was also slow on the free tier
    (a two-word test prompt took 42.5 s).
  - `gemini-3.5-flash-lite` allowed the full 40-invoice run in one day and answers in a few seconds.
  A freelancer trying the app on a free key would hit the same 20-a-day wall, so the cheaper model with the higher limit is
  the default. Each evaluation run used a single model for all 40 invoices: results from different models were never mixed.
  Thinking is set to "low" (reading an invoice needs little reasoning; on `gemini-4-hydrogen` it cut one test from ~37 s to
  ~10 s). **Open question:** a paid key would allow a stronger model; the trade-off is cost vs accuracy on messy photos.
- **Structured output:** the model is given a JSON Schema, so the answer is always valid JSON with the exact fields.

### D14 · How invoices are read
- **Text PDFs:** text extracted with pdfplumber (free, exact), then sent to the LLM as text.
- **Images and scanned PDFs:** sent to the LLM's vision input. **Pasted text:** sent as text.
- **Alternatives:** (a) render everything to an image for the vision model (simpler, but loses exact text and costs more);
  (b) OCR (Tesseract) + LLM (one more dependency to install on Windows; OCR errors on photos); (c) regex only (tested as our baseline).
- **Why:** use the cheapest exact method when text exists; vision only when it doesn't. Keeping the text also enables the grounding check (D15).

### D15 · Detecting "low confidence"
- **Decision:** three signals, any one triggers a "please check" warning: (1) the AI's own confidence < 0.6;
  (2) the AI lists a key field as uncertain; (3) **grounding check** - for text inputs, the extracted invoice number and
  total must literally appear in the document text.
- **Alternatives:** token log-probabilities (not available the same way for both providers); a second AI call to verify (doubles cost).
- **Why:** self-reported confidence alone is unreliable (LLMs tend to be over-confident); the grounding check is a cheap,
  deterministic backstop for text inputs. **Weakness:** no grounding check is possible for images, so photo errors rely on
  the totals rule and the user's review. See eval_report.md for how often this fired.

### D16 · Messages: AI writes, code checks, template fallback
- The AI draft must contain the exact payment link and exact amount, and no other rupee amount; otherwise PayNudge uses a
  fixed template and says so. Hinglish is offered because many Indian freelancers text clients that way.
- **Alternative:** templates only (safe but stiff), AI only (risk of changed amounts or invented penalties).

### D17 · Questions ("who owes me?"): AI understands the question, code computes the answer
- **Alternatives:** (a) text-to-SQL (the AI writes database queries: powerful but risky and hard to test);
  (b) give all invoice data to the AI and let it answer (it may add numbers wrongly).
- **Why:** the AI maps the question to one of 8 fixed intents; plain code computes the numbers. Answers are always exact.
  The AI-written dashboard summary is rejected if it contains any number not in the computed facts.

### D18 · Stack: Python + Streamlit + SQLite + official `razorpay` SDK
- **Alternatives:** React + FastAPI + Postgres (production-like but 3-4x the build time); no-code tools (can't show the rules and tests).
- **Why:** fastest path to a working, demo-able prototype on one laptop with nothing to install except Python. SQLite is one file.

### D19 · Demo mode
- If keys are missing, the app still runs: a mock Razorpay client (with a fake checkout page to "pay"), pre-recorded AI
  results for the 5 sample invoices (saved from the real Gemini run), and the rule-based reader for any other file.
  It is labelled "Demo mode" on every page. Demo and test-mode data live in separate database files so fake links are
  never sent to the real API.

### D20 · Evaluation design
- 40 synthetic invoices (14 text PDFs, 6 pasted texts, 8 clean images, 4 scanned PDFs, 8 phone-style photos incl. 3
  handwritten), 11 seeded problems, ground truth generated together with each invoice, a fixed "today" (2026-12-11),
  and a simulated user who confirms every invoice without warnings (to test the wrong-amount guardrail).
- **Why synthetic:** no real invoices at the time (privacy) and ground truth must be exact. (Real documents were tested later: D22.) **Limitation:** synthetic invoices are
  cleaner and more regular than real ones; results will likely be optimistic. See eval_report.md.
- Time-to-link uses the Keystroke-Level Model (a standard estimation method), because no users were timed.

### D21 · Smaller rules worth knowing
- Duplicate = same invoice number after removing spaces, dashes and case ("INV-0042" = "inv 0042"). Same client + amount on a
  new number is **not** caught (a known gap).
- Dates are read day-first (05/01/2027 = 5 Jan), as on Indian invoices.
- Razorpay `reference_id` = invoice number + database id (unique, max 40 characters).
- Exactly ₹50,000 is not "over ₹50,000" (tested in the test set).

### D22 · Test on real documents, and what changed because of it
- **Why:** the 40 generated invoices only contain the problems planted in them. Public real documents were used instead
  of asking freelancers: 19 Indian GST invoices (Hugging Face `adityaeucloid/test_dataset`, no licence, kept local only)
  and 60 Portuguese receipt photos (`Francisco-Cruz/InvoicesReceiptsPT`, Apache-2.0), plus 12 damaged copies.
- **What it found:** reading was already good (94% of fields). The failures were judgement: 12 of 19 invoices would
  have produced a bad link (already paid, "do not pay", "not a demand for payment", TDS, total on page 2).
- **What changed:** the AI now also reads the amount due, currency, "already paid", "not a payment request", the number
  of invoices in the file and the amount in words. Plain-code rules act on them (D3 still holds). Scanned PDFs send up
  to 4 pages, photos under 600 px are blocked, text addressed to the AI is flagged, and the totals rule understands
  GST rows and GST-inclusive rates. The payment link asks for the **amount due**, not the printed total.
- **Trade-off:** more "must fix" stops on real invoices (most real invoices also lack a client phone and due date), so
  the time to a link is longer than the estimate in D20. The fixes were tuned on the same documents they are scored on.
  See `docs/real_data_report.md`.
