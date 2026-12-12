# PayNudge evaluation report

<!-- AUTO:meta -->
AI model: `gemini:gemini-3.5-flash-lite` (answers saved in eval/results/ai_cache/; scored 2026-12-11 08:37:03); baseline scored 2026-12-11 08:37:04; evaluation date fixed at 2026-12-11; 40 invoices; API errors: 0; AI time per invoice: median 2.81 s, max 10.08 s.
<!-- /AUTO:meta -->

**In one paragraph.** On 40 synthetic invoices, Gemini `gemini-3.5-flash-lite` read **397 of 400 fields
correctly (99.25%)**, against 37.75% for a rule-based reader with no AI, and got all 10 fields right on
37/40 invoices. The stop-and-ask rules stopped **all 11** seeded problem invoices, each time with the right rule,
and raised **no** false alarms on the 29 clean ones (precision 100%, recall 100%). **No payment link
had a wrong amount.** One real mistake got through unflagged: on a blurry phone photo the AI read a due date one day late
(5 Jan read as 6 Jan). That would shift a reminder by a day; it would not change the amount. These are synthetic, fairly
clean invoices, so real-world accuracy will be lower.

> **Update (prompt v2).** The numbers in this report are for the original prompt (`eval/results/ai_results_prompt_v1.json`). After the changes made from testing on real documents (`docs/real_data_report.md`) the same 40 invoices score **98.75%** of fields (395/400): the same stop-and-ask results (precision and recall 100%) and still 0 wrong-amount links. The 2 extra misses are invoices that print no separate subtotal: the new prompt leaves it blank instead of copying the total, which does not change the amount requested. Results for the current prompt are in `eval/results/ai_results.json`. Real documents are harder: see `docs/real_data_report.md`.

All tables between `AUTO` markers are generated from `eval/results/*.json` by `eval/report_tables.py`, so they match the
latest run exactly. The narrative sections were written by reading those results.

## 1. What was tested and how

**Test set.** 40 synthetic invoices made by `scripts/generate_invoices.py` (fixed random seed, so they are identical every
time). The same script writes the correct answer for each invoice (`data/ground_truth/`). All names, phone numbers and
companies are fictional.

| Format | Count | What it looks like |
|---|---|---|
| Text PDF | 14 | Typical invoices made in Word/Canva/Excel; 5 layouts (classic, minimal, GST-style, tutor, letter) |
| PNG image | 8 | Screenshot-quality invoice images |
| Phone photo (JPG) | 8 | Simulated photos: tilted, shadowed, slightly blurred, with noise; 3 use a handwriting-style font |
| Scanned PDF | 4 | A PDF that is only a grey, slightly rotated picture with no text inside, like a scan |
| Text (WhatsApp / email) | 6 | An invoice typed in a chat or email |

**Seeded problems.** 11 invoices contain a deliberate problem PayNudge should stop on: totals that don't add up (3), a
missing due date (2), an amount over ₹50,000 (2), a due date already passed (2), and an invoice number used earlier in the
set (2). Three clean invoices test edge cases: two give payment terms ("within N days") instead of a due date, and one is exactly
₹50,000 (allowed: the rule is *over* ₹50,000).

**What was compared.**
- **AI:** the Gemini model named above, reading each invoice once (`temperature` 0, low thinking), with the same prompt
  and JSON schema the app uses.
- **Baseline:** a rule-based reader (`src/paynudge/baseline.py`): regular expressions on PDF text, no AI, no image reading.
  It shows what you get *without* AI.

Both go through the same normalisation and the same stop-and-ask rules as the app. The evaluation date is fixed at
2026-12-11 so "past due" means the same thing in every run.

**How each metric is computed.**
- **Field accuracy.** 10 fields per invoice: client name, phone, email, invoice number, invoice date, due date, line items,
  subtotal, tax, total. A field counts as right only if it matches the truth after light normalisation: case and
  punctuation in names, phone compared on the last 10 digits, amounts compared in exact paise, dates as ISO dates, line
  items as the sorted list of line amounts. "No tax line" and "tax 0" count as the same.
- **Stop-and-ask precision and recall** (invoice level). Positive = an invoice with a seeded problem. *Recall* = seeded
  invoices on which PayNudge raised at least one warning, out of 11. *Precision* = invoices with a warning that really had a
  seeded problem. A stricter check also counts whether the *right* rule fired.
- **Guardrail: wrong-amount links.** A simulated user creates a payment link (on the mock Razorpay client) for every invoice
  that raised **no** warning, without checking anything. We count links whose amount differs from the true total. Target: 0.
- **Time to a sent link.** See section 6. This is an estimate, not a timing of real people.

## 2. Field-level accuracy

![Field accuracy by field, AI vs baseline](images/chart_field_accuracy.png)

<!-- AUTO:fields -->
| Field | AI (Gemini) | Rule-based baseline |
|---|---|---|
| client_name | 40/40 (100%) | 7/40 (17.5%) |
| client_phone | 40/40 (100%) | 16/40 (40%) |
| client_email | 40/40 (100%) | 22/40 (55%) |
| invoice_number | 40/40 (100%) | 14/40 (35%) |
| invoice_date | 40/40 (100%) | 10/40 (25%) |
| due_date | 39/40 (97.5%) | 14/40 (35%) |
| line_items | 40/40 (100%) | 9/40 (22.5%) |
| subtotal | 38/40 (95%) | 13/40 (32.5%) |
| tax | 40/40 (100%) | 32/40 (80%) |
| total | 40/40 (100%) | 14/40 (35%) |
| **All fields (overall)** | **99.25%** | **37.75%** |
| Invoices with all 10 fields right | 37/40 | 4/40 |
<!-- /AUTO:fields -->

**How to read the chart.** Each pair of bars is one field. The blue bar is the share of the 40 invoices where the AI read
that field exactly right; the orange bar is the same for the rule-based reader. Longer is better.

**What it shows.** The AI read 7 of the 10 fields perfectly on all 40 invoices. Its 3 misses:

- **Due date, 1 miss (`inv_23.jpg`, phone photo).** The photo says `05.01.2027`; the AI returned 6 January 2027. The digit
  is blurred and a 5 looks like a 6. This is a genuine reading error.
- **Subtotal, 2 misses (`inv_35.txt`, `inv_40.txt`, WhatsApp messages).** These messages list the lines and a total but
  **no subtotal**. The prompt tells the AI to copy only what is printed, so it correctly left subtotal empty (and listed it
  as uncertain). The answer files fill in subtotal = sum of the lines, so the scorer counts these as wrong. I kept the
  stricter score rather than change the rules after seeing the results; under a "not printed = empty" rule the score would
  be 399/400 (99.75%). Either way the total, which is what the payment link uses, was right.

The rule-based reader shows why AI is used here. It cannot read images at all (20 of the 40 inputs are images, photos or
scans), and even on the 14 text PDFs its patterns only matched some layouts (for example, it read the total correctly on 12
of the 14). Its tax score looks good (80%) mainly because 29 invoices have no tax line, and "nothing found" counts as
"no tax"; on the 11 invoices that do have tax it was right on 3.

### By input type

![Accuracy by input format](images/chart_accuracy_by_format.png)

<!-- AUTO:groups -->
| Input type | Invoices | AI field accuracy | AI: all fields right | Baseline field accuracy |
|---|---|---|---|---|
| format = pdf | 14 | 100% | 14/14 | 70% |
| format = txt | 6 | 96.66% | 4/6 | 50% |
| format = png | 8 | 100% | 8/8 | 12.5% |
| format = scan | 4 | 100% | 4/4 | 12.5% |
| format = photo | 8 | 98.75% | 7/8 | 10% |
| quality = clean | 28 | 99.28% | 26/28 | 49.28% |
| quality = medium | 4 | 100% | 4/4 | 12.5% |
| quality = low | 8 | 98.75% | 7/8 | 10% |
<!-- /AUTO:groups -->

**What it shows.** For the AI, the type of input made little difference on these invoices: text PDFs, clean
images and scanned PDFs were all 100%. Its two weakest groups were phone photos (98.75%, the one misread date) and pasted
WhatsApp/email text (96.66%, the two empty subtotals explained above). For the rule-based reader, images, scans and
photos are near zero: the 10-12.5% it gets there is mostly the "no tax" effect, because it reads nothing from an image.

## 3. Stop-and-ask: did PayNudge stop on the risky invoices?

![Stop-and-ask confusion matrices](images/chart_stop_and_ask.png)

**How to read the chart.** Each 2×2 grid sorts the 40 invoices by two questions: *did it really have a problem?* (rows) and
*did PayNudge stop and ask?* (columns). Top-left are problems that were caught; top-right are problems that slipped through
(the dangerous box); bottom-left are clean invoices stopped anyway (an annoyance); bottom-right are clean invoices let through.

<!-- AUTO:stop -->
| | AI (Gemini) + rules | Rule-based reader + rules |
|---|---|---|
| Risky invoices stopped (true positives) | 11 | 11 |
| Risky invoices let through (false negatives) | 0 | 0 |
| Clean invoices stopped anyway (false positives) | 0 | 27 |
| Clean invoices let through (true negatives) | 29 | 2 |
| **Precision** | **100%** | 28.94% |
| **Recall** | **100%** | 100% |
| Seeded invoices where the *right* rule fired | 11/11 | 6/11 |
| False positives where the extraction really was wrong | 0/0 | 27/27 |
| LOW_CONFIDENCE warnings raised (all 40) | 0 | 33 |
<!-- /AUTO:stop -->

### Per rule

<!-- AUTO:rules -->
| Rule | Seeded cases | Caught (TP) | Missed (FN) | Fired on other invoices (FP) |
|---|---|---|---|---|
| MISSING_FIELD | 2 | 2 | 0 | 0 |
| TOTALS_MISMATCH | 3 | 3 | 0 | 0 |
| HIGH_AMOUNT | 2 | 2 | 0 | 0 |
| DUPLICATE | 2 | 2 | 0 | 0 |
| PAST_DUE | 2 | 2 | 0 | 0 |
<!-- /AUTO:rules -->

**What it shows.** With the AI, every rule did exactly its job: 2 of 2 missing due dates, 3 of 3 totals
mismatches, 2 of 2 large amounts, 2 of 2 duplicates and 2 of 2 past due dates were caught, and no rule fired on a clean
invoice. The two invoices with payment terms instead of a due date correctly passed, because PayNudge computed the due date from
the payment terms, and the ₹50,000.00 invoice correctly passed (the rule is *over* ₹50,000).

The low-confidence check never fired: the AI rated itself 0.95-1.0 on every invoice, **including the one it got wrong**
(0.98). That is the expected weakness of self-reported confidence, and the reason PayNudge also relies on rules, the
grounding check (for text inputs) and the human confirmation screen.

The rule-based reader also reached 100% recall, but for the wrong reason: it misses so many fields that the missing-field
rule fires on almost everything (27 false alarms on 29 clean invoices), and on 5 of the 11 seeded invoices the rule that
matched the seeded problem did not fire (another warning did). A safety net that always rings teaches people to ignore it, so precision matters here too.

## 4. Guardrail: zero wrong-amount links

<!-- AUTO:guard -->
| | AI (Gemini) + rules | Rule-based reader + rules |
|---|---|---|
| Invoices with no warning (link created in one click by the simulated user) | 29 | 2 |
| **Links created with a wrong amount** | **0** | **0** |
| Invoices with an error in a critical field (number, due date, total, phone, email) | 1 | 34 |
| ...of which PayNudge stopped and asked | 0 | 34 |
<!-- /AUTO:guard -->

**What it shows.** A simulated careless user clicked "create link" on every invoice with no warning
(29 with the AI). Every one of those links had exactly the right amount, so the guardrail held: **0 wrong-amount links**.
The rule-based reader also produced 0, but only because it let almost nothing through (2 links).

The one critical-field error (the misread due date on `inv_23.jpg`) was **not** stopped: no rule can know that 6 January
should be 5 January when both are valid future dates and the AI is confident. In the real app the user would see the photo
beside the fields before confirming; that review step is the only defence for this kind of error. Its cost is a reminder
one day late, not a wrong payment.

## 5. Error analysis

| # | Invoice | Type | What happened | Why | Caught? | Consequence | Fix to consider |
|---|---|---|---|---|---|---|---|
| 1 | `inv_23.jpg` | Phone photo, low quality | Due date 05.01.2027 read as 06.01.2027 | Blurred digit (5 vs 6) | No: AI confidence 0.98; grounding check can't run on images | Reminders one day late | Ask the AI to list low-legibility digits; show the photo zoomed on the date; compare against payment terms when present |
| 2 | `inv_35.txt` | WhatsApp text | Subtotal left empty | Not printed in the message; AI followed "copy only what is printed" | AI marked it uncertain; not a required field | None (total right) | Score "not printed" as correct, or have code compute subtotal = sum of lines |
| 3 | `inv_40.txt` | WhatsApp text | Subtotal left empty | Same as #2 | Same as #2 | None | Same as #2 |

**Patterns.**
1. **The amount was always right.** The total was correct on 40 of 40, and it is also protected by the totals rule, the
   user's confirmation and the amount re-check after Razorpay replies.
2. **The only real error was on the worst input**, a low-quality phone photo, and in a field (a date) where any valid-looking
   value passes the rules. Dates on photos are where to focus next.
3. **Self-reported confidence was useless as a warning signal** in this run (0.95-1.0 everywhere, 0.98 on the error).
4. **Two "errors" are a scoring convention**, not a model failure. Reporting them as errors keeps the headline number
   conservative.

**What did not go wrong (and was tested):** payment terms instead of a due date turned into the right due dates (2 of 2,
one of them on a handwriting-style photo), the exact ₹50,000 boundary passed, both duplicate invoice numbers were caught,
the 4 scanned PDFs with no text inside were read through the image path (all 100%), and all 3 handwriting-style photos
were read correctly.

## 6. Time to a sent link: PayNudge vs the Razorpay Dashboard

![Estimated time to a sent link](images/chart_time_to_link.png)

**Method, stated honestly.** No people were timed. Both flows are estimated with the **Keystroke-Level Model (KLM)**, a
standard HCI method (Card, Moran & Newell, 1980) that adds up average times for each keystroke, mouse movement, click and
moment of thought. The manual flow follows the Razorpay Dashboard's Create Payment Link form plus writing the WhatsApp
message by hand. Typing lengths are the averages of the 40 test invoices. The one *measured* number is the AI's reading time
(the median from this evaluation, on Gemini's free tier). Waits for Razorpay and WhatsApp are assumed (2 s each).

<!-- AUTO:time -->
**Manual (Razorpay Dashboard + typing on WhatsApp): 104.16 s**

| Step | KLM operators | Seconds |
|---|---|---|
| Open Payment Links page | M+P+BB | 2.65 |
| Click + Create Payment Link | P+BB | 1.3 |
| Copy Amount from invoice | M+P+BB+H+5K+H | 4.85 |
| Copy Payment for (description) from invoice | M+P+BB+H+17K+H | 8.21 |
| Copy Customer phone from invoice | M+P+BB+H+10K+H | 6.25 |
| Copy Customer email from invoice | M+P+BB+H+26K+H | 10.73 |
| Copy Reference id from invoice | M+P+BB+H+9K+H | 5.97 |
| Re-check amount and details | M | 1.35 |
| Click Create, wait | P+BB+R | 3.3 |
| Copy the link | P+BB | 1.3 |
| Open WhatsApp, search client | M+P+BB+H+17K+H | 8.21 |
| Open the chat | P+BB | 1.3 |
| Think what to write (awkward!) | M+M | 2.7 |
| Type a polite message (~160 chars) and paste link | H+160K+2K | 45.76 |
| Press Send | K | 0.28 |

**PayNudge: 33.41 s** (of which your own clicks and checking: 26.6 s; the rest is waiting for the AI, Razorpay and WhatsApp)

| Step | KLM operators | Seconds |
|---|---|---|
| Click Browse, find file, open | M+3x(P+BB) | 5.25 |
| Click Read this invoice | P+BB | 1.3 |
| AI reads the invoice (measured median) | R | 2.81 |
| Check 10 fields against the preview | 10M | 13.5 |
| Tick confirm, click Create | 2x(P+BB) | 2.6 |
| Razorpay creates link, wait | R | 2 |
| Click Open WhatsApp | P+BB | 1.3 |
| WhatsApp opens with message | R | 2 |
| Read message, press Send | M+P+BB | 2.65 |

Operator times used: K (keystroke) = 0.28 s, P (point with mouse) = 1.1 s, BB (click) = 0.2 s, H (hand between mouse and keyboard) = 0.4 s, M (think/look up) = 1.35 s. Average lengths typed, from the 40 test invoices: {"amount": 5, "invoice_number": 9, "client_email": 26, "client_name": 17, "phone": 10}. Estimated saving: **67.92%**.
<!-- /AUTO:time -->

**What it shows.** By this estimate, PayNudge takes about 33.41 s from invoice to sent message, against
104.16 s by hand (67.92% less). Most of the manual time is retyping five values into the Razorpay form and
writing the message; most of PayNudge's time is the user *checking* the fields (26.6 s of the total), which is
deliberate. The AI's own reading time was a median of 2.81 s on the free tier. The real test is timing
5-10 freelancers doing both flows with their own invoices.

## 7. Limitations

- **Synthetic invoices.** They were generated by a script, so their layouts are cleaner and more regular than real
  freelancer invoices. Real-world accuracy will be lower. The photos are simulated (rotation, blur, shadow, noise), not
  taken with a real phone.
- **Small sample.** 40 invoices and 11 seeded problems: one wrong field moves overall field accuracy by 0.25 percentage
  points and that field's own accuracy by 2.5 points; one missed seeded invoice moves recall by about 9 points. Treat the results as a sanity check, not a benchmark.
- **One model, one run.** Only Gemini `gemini-3.5-flash-lite` was evaluated, once. `gemini-4-hydrogen` and `gemini-3.8-flash` were tried first; the free tier's limit of 20 requests
  a day per model stopped those runs partway (after 15 and 13 completed invoices), so they were abandoned rather than
  mixing models.
- **Self-graded ground truth.** The generator writes both the invoice and its answer. That makes the answers exact, but
  any bug in the generator would affect both.
- **Time is estimated**, not measured with users, and AI latency was measured on a free tier that is slow even for
  trivial prompts.
- **Razorpay: mock client in the evaluation.** The 40-invoice run created links on the mock client. The real
  Razorpay test-mode path was checked once end to end on 12 Dec 2026 with real Razorpay test keys: sample 1 was read by Gemini, a real test-mode payment link for ₹13,452 was created, paid on Razorpay's test checkout (demo netbanking), and "Refresh payment status" showed it as paid from the Razorpay API (one invoice, not the whole set). That run also found one bug: the
  message checker rejected a correct AI draft because "₹13,452," ended with a comma; it now compares amounts by value.

## 8. What I would do next

1. **Test on real invoices** (with permission, anonymised) from 10 freelancers: messier layouts, Hindi text, WhatsApp
   screenshots. Expect accuracy to drop; measure by field again.
2. **Harden dates on photos:** ask the model to flag hard-to-read digits, and add a check against the payment terms when both
   are present.
3. **Re-run the evaluation several times and on more than one model** to see how stable these
   numbers are.
4. **Time real users** on both flows instead of relying on the Keystroke-Level Model.
5. **Run the guardrail against Razorpay test mode** with real test keys, not only the mock client.

## How to reproduce

```
.venv\Scripts\python scripts\generate_invoices.py          # recreate the 40 invoices (identical files)
.venv\Scripts\python eval\run_eval.py --extractor baseline
.venv\Scripts\python eval\run_eval.py --extractor ai --model gemini-3.5-flash-lite
.venv\Scripts\python eval\time_estimate.py
.venv\Scripts\python eval\make_charts.py
.venv\Scripts\python eval\report_tables.py
```
Per-invoice results: `eval/results/ai_per_invoice.csv` and `baseline_per_invoice.csv`. Raw AI answers:
`eval/results/ai_raw_extractions.json`.

### Every invoice (AI run)

<!-- AUTO:invoices -->
| File | Type | Seeded problem | Expected flags | PayNudge flags | Fields right | Wrong fields | AI time (s) |
|---|---|---|---|---|---|---|---|
| inv_01.pdf | pdf | - | - | - | 10/10 | - | 10.08 |
| inv_02.pdf | pdf | - | - | - | 10/10 | - | 1.65 |
| inv_03.pdf | pdf | - | - | - | 10/10 | - | 1.22 |
| inv_04.pdf | pdf | - | - | - | 10/10 | - | 1.41 |
| inv_05.pdf | pdf | - | - | - | 10/10 | - | 1.18 |
| inv_06.pdf | pdf | total_mismatch | TOTALS_MISMATCH | TOTALS_MISMATCH | 10/10 | - | 6.88 |
| inv_07.pdf | pdf | missing_due | MISSING_FIELD | MISSING_FIELD | 10/10 | - | 4.83 |
| inv_08.pdf | pdf | high_amount | HIGH_AMOUNT | HIGH_AMOUNT | 10/10 | - | 3.18 |
| inv_09.pdf | pdf | past_due | PAST_DUE | PAST_DUE | 10/10 | - | 2.12 |
| inv_10.pdf | pdf | duplicate | DUPLICATE | DUPLICATE | 10/10 | - | 2.53 |
| inv_11.pdf | pdf | - | - | - | 10/10 | - | 6.06 |
| inv_12.pdf | pdf | - | - | - | 10/10 | - | 6.22 |
| inv_13.pdf | pdf | - | - | - | 10/10 | - | 6.84 |
| inv_14.pdf | pdf | - | - | - | 10/10 | - | 4.4 |
| inv_15.png | png | - | - | - | 10/10 | - | 4.82 |
| inv_16.png | png | - | - | - | 10/10 | - | 4.67 |
| inv_17.png | png | - | - | - | 10/10 | - | 2.69 |
| inv_18.png | png | - | - | - | 10/10 | - | 2.2 |
| inv_19.png | png | line_mismatch | TOTALS_MISMATCH | TOTALS_MISMATCH | 10/10 | - | 2.2 |
| inv_20.png | png | duplicate | DUPLICATE | DUPLICATE | 10/10 | - | 2.36 |
| inv_21.png | png | - | - | - | 10/10 | - | 3.76 |
| inv_22.png | png | - | - | - | 10/10 | - | 2.0 |
| inv_23.jpg | photo | - | - | - | 9/10 | due_date | 2.81 |
| inv_24.jpg | photo | - | - | - | 10/10 | - | 2.13 |
| inv_25.jpg | photo | total_mismatch | TOTALS_MISMATCH | TOTALS_MISMATCH | 10/10 | - | 3.21 |
| inv_26.jpg | photo | past_due | PAST_DUE | PAST_DUE | 10/10 | - | 1.98 |
| inv_27.jpg | photo | - | - | - | 10/10 | - | 2.84 |
| inv_28.jpg | photo | - | - | - | 10/10 | - | 4.12 |
| inv_29.jpg | photo | - | - | - | 10/10 | - | 4.18 |
| inv_30.jpg | photo | - | - | - | 10/10 | - | 2.37 |
| inv_31.pdf | scan | - | - | - | 10/10 | - | 3.11 |
| inv_32.pdf | scan | high_amount | HIGH_AMOUNT | HIGH_AMOUNT | 10/10 | - | 2.58 |
| inv_33.pdf | scan | - | - | - | 10/10 | - | 2.55 |
| inv_34.pdf | scan | - | - | - | 10/10 | - | 2.87 |
| inv_35.txt | txt | - | - | - | 9/10 | subtotal | 2.04 |
| inv_36.txt | txt | missing_due | MISSING_FIELD | MISSING_FIELD | 10/10 | - | 1.69 |
| inv_37.txt | txt | - | - | - | 10/10 | - | 1.68 |
| inv_38.txt | txt | - | - | - | 10/10 | - | 6.06 |
| inv_39.txt | txt | - | - | - | 10/10 | - | 6.02 |
| inv_40.txt | txt | - | - | - | 9/10 | subtotal | 1.75 |
<!-- /AUTO:invoices -->
