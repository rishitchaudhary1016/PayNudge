# PayNudge

**Turn the invoice you already sent into a Razorpay payment link, a polite WhatsApp message, and well-timed reminders.**

**Try it live: https://paynudge.streamlit.app** - runs with real Gemini AI and Razorpay **test mode** (no real money moves).
No invoice needed: open the *Try a sample invoice* tab (or paste a few lines of text). After a payment link is created,
the app shows **How to pay this test link** with Razorpay's test details for each method: test card
`4100 2800 0000 1007` (random card numbers won't work), Netbanking or a wallet (mobile number `9000090000`). Don't scan the UPI QR code with a real UPI app. The public site has daily limits;
after that it uses the rule-based reader. If the site has been idle, click the wake-up button and wait about 30 seconds.

PayNudge is a portfolio prototype for Indian freelancers and solo service providers who spend too much time chasing payments.
You upload an invoice (PDF, phone photo or pasted WhatsApp/email text). AI reads it, plain rules check it, and only after you
confirm does PayNudge create a Razorpay Payment Link (test mode only). It drafts the message in English or Hinglish; you send
it yourself. Then it tracks payment status from Razorpay and drafts reminders that get firmer: friendly on the due date,
gentle at +3 days, firm at +7 days.

**Demo video (2 min):** [`demo/PayNudge_demo.webm`](demo/PayNudge_demo.webm) - a real run with Razorpay test-mode keys:
invoice → AI reading → rule checks → confirm → Razorpay payment link → "How to pay this test link" pop-up →
payment with Razorpay's test card → status "Paid" read from Razorpay.

![Review screen: AI-read fields, rule checks, confirm before creating a link](docs/images/shot_02_review_clean.png)

## Why it's built this way

| AI does | Rules do | Razorpay does |
|---|---|---|
| Read invoices of any layout, photos, handwriting | Totals check, rupees → paise, due dates, reminder schedule, duplicate check | Create the payment link; report payment status |
| Write the message and reminder tone (English / Hinglish) | Stop and ask when something is missing, doesn't add up, is over ₹50,000, already exists, is past due, or the AI is unsure | |
| Report what the document says: already paid, "do not pay", amount due after TDS, currency, total in words | Act on it: block, or ask for the amount due instead of the total; convert the words to a number and compare | |
| Understand a question like "who still owes me?" | Compute the answer from the database | |

A link is **never** created without your explicit confirmation, and messages are **never** sent automatically.

## Key results (40 synthetic invoices, details in `docs/eval_report.md`)

| Metric | Result |
|---|---|
| Field-level extraction accuracy, AI (Gemini `gemini-3.5-flash-lite`) | 99.25% (original prompt); 98.75% (current prompt, after the real-document fixes) |
| Same, rule-based baseline reader | 37.75% |
| Stop-and-ask on 11 seeded problems: recall / precision | 100% / 100% |
| Wrong-amount payment links (guardrail, must be 0) | 0 |
| Time to a sent link, estimated (Keystroke-Level Model): PayNudge vs manual dashboard | 33.41 s vs 104.16 s |

Limits: synthetic invoices, one AI model evaluated, and time is a model-based estimate rather than a user study. The
evaluation used the mock Razorpay client; the real Razorpay test-mode path was checked once end to end on 12 Dec 2026 with real Razorpay test keys: sample 1 was read by Gemini, a real test-mode payment link for ₹13,452 was created, paid on Razorpay's test checkout (demo netbanking), and "Refresh payment status" showed it as paid from the Razorpay API.

## Tested on real documents (details in `docs/real_data_report.md`)

19 real Indian GST invoices and 60 real Portuguese receipt photos from public Hugging Face datasets, plus 12 damaged
copies of real invoices (edited total, hidden instructions to the AI, cropped, rotated, blurred, tiny photo).
Truth values were checked against the images; the dataset labels were wrong in 11 of 19 invoices and 12 of 60 receipts.

| Bad payment links (asks for money not owed, or the wrong amount) | Before fixes | After |
|---|---|---|
| 19 real Indian invoices | 12 | 0 |
| 60 real receipts (euros, already paid) | 27 | 0 |
| 12 stress tests | 3 | 1 (cropped total, still open) |

What real invoices showed that the generated ones did not: receipts already paid, "do not pay, auto-debit" bills,
"not a demand for payment" invoices, TDS deducted from the total, the total on page 2, two invoices in one PDF, and
GST rows inside the items table. Each became a reading field for the AI and a plain-code rule. The "after" numbers
are on the same documents that guided the fixes, so they are not an unseen test.

## Screenshots

| | |
|---|---|
| ![Start](docs/images/shot_01_home.png) | ![Link and message](docs/images/shot_03_link_and_message.png) |
| Upload, paste or try a sample (Demo mode shown) | Payment link plus an English/Hinglish WhatsApp message |
| ![Totals mismatch](docs/images/shot_05_totals_mismatch.png) | ![Tracker](docs/images/shot_09_tracker_reminder.png) |
| Stop and ask: the totals don't add up | Tracker with status from Razorpay and the reminder schedule |

## How to run (Windows)

1. Install Python 3.11+ from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
2. Double-click **`run.bat`**. The first run creates a virtual environment, installs packages, creates `.env` from
   `.env.example`, checks your keys and opens http://localhost:8501.
3. With no keys, PayNudge runs fully in **Demo mode** (mock Razorpay, pre-recorded AI answers), clearly labelled in the app.
4. To use real test mode, put your Razorpay **test** keys and a Gemini key in `.env`. Live keys (`rzp_live_`)
   are refused.

Mac/Linux: `./run.sh`. Full step-by-step guide with screenshots, test payment details and troubleshooting:
**[HOW_TO_RUN.md](HOW_TO_RUN.md)**.

Other commands (from the project folder):

```
.venv\Scripts\python -m pytest                       # 67 rule tests
.venv\Scripts\python eval\run_eval.py --extractor baseline
.venv\Scripts\python eval\run_eval.py --extractor ai  # needs an AI key
```

## Folder structure

```
PayNudge/
├─ run.bat, run.sh            start everything (checks Python, venv, packages, .env, keys)
├─ check_setup.py             reports key status without printing keys
├─ .env.example               where your keys go (copy to .env)
├─ app/                       Streamlit app: streamlit_app.py, common.py, views/ (new invoice, invoices, ask, setup, demo checkout)
├─ src/paynudge/              core logic
│   ├─ config.py              settings, test-mode-only check, demo mode
│   ├─ readers.py             PDF text / scanned PDF / image / text input
│   ├─ llm.py                 Gemini extraction, messages, summaries; demo cache
│   ├─ baseline.py            rule-based reader used as the evaluation baseline
│   ├─ rules.py               stop-and-ask checks
│   ├─ money.py, dates.py     exact rupee/paise and date maths
│   ├─ payments.py            Razorpay test client, mock client, amount re-check
│   ├─ messages.py            message templates, validator, wa.me links
│   ├─ reminders.py           friendly / gentle / firm schedule
│   ├─ qa.py                  "who still owes me?" answered by code
│   ├─ pipeline.py, db.py     glue and SQLite storage
│   └─ models.py, setup_check.py
├─ data/
│   ├─ invoices/              40 synthetic test invoices (PDF, PNG, JPG photos, scans, text)
│   ├─ ground_truth/          correct answers + seeded problems for each
│   ├─ samples/               5 demo samples used in the app
│   └─ demo_cache/            recorded AI answers for demo mode
│   └─ real/pt/               60 public receipt photos + checked answers (real-document test)
├─ eval/                      run_eval.py, time_estimate.py, make_charts.py, report_tables.py, results/
│   └─ real/                  real-document and stress tests: download, build answers, run, tables
├─ tests/                     rule tests (pytest)
├─ scripts/                   test-data generator, diagrams, screenshots, demo-cache and demo-video recorders
└─ docs/                      prd, decision_log, research, eval_report, real_data_report, images/
```

## Documents

- `docs/prd.md`: one-page product spec
- `docs/decision_log.md`: every decision with alternatives (start with the "review first" list)
- `docs/research.md`: desk research with linked sources, personas, competitors
- `docs/eval_report.md`: evaluation method, results, error analysis
- `docs/real_data_report.md`: tests on real invoices and receipts, stress tests, what changed

All people and businesses in the generated test invoices are fictional; the real-document set with personal data is not included in this repository. No real money is involved.
