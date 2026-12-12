# PRD: PayNudge v1 - "invoice in, payment link out, polite follow-ups"

**Status:** prototype (test mode) · **Owner:** Rishit Chaudhary · **Date:** 11 Dec 2026 · Evidence: [research.md](research.md) · Decisions: [decision_log.md](decision_log.md) · Results: [eval_report.md](eval_report.md)

## 1. Problem
Indian freelancers and solo service providers (tutors, designers, developers, consultants) lose time and money chasing
payments. They make invoices by hand, share UPI/bank details on WhatsApp, forget to follow up, and feel awkward
sending reminders. Micro and small enterprises had filed 2,56,892 delayed-payment cases worth ₹55,244 crore on the
government's Samadhaan portal by December 2025 (research.md E1); freelancer forums describe having to "beg" for payment
(research.md §3). Existing tools (Zoho Invoice, Vyapar, Refrens) expect you to re-create the invoice inside them and are
built around GST and inventory; Razorpay Payment Links need every field typed by hand.

## 2. Target user
Solo Indian service providers who already make their own invoices (Canva/Word/Docs/WhatsApp text), bill ₹2,000-₹50,000
per invoice, and collect by UPI. Personas: **Neha**, freelance designer (wants to get paid without sounding rude) and
**Arjun**, freelance developer (wants one view of who owes what and firmer follow-ups). Both are composites from desk research.

## 3. Goals and non-goals
| Goals (v1) | Non-goals (v1) |
|---|---|
| Turn an existing invoice (PDF, photo, text) into a correct Razorpay payment link in under a minute | Live mode / real money |
| Never create a link for a wrong amount | Sending messages automatically (WhatsApp/SMS/email) |
| Make the first request and follow-ups easy and polite to send (English / Hinglish) | GST calculation or filing; multiple currencies; partial payments |
| Show what is due/overdue with status from Razorpay | Accounting integrations; multi-user; mobile app; creating invoices from scratch |

## 4. User stories
1. As a freelancer, I upload my invoice and see the client, amount and due date filled in, so I don't retype anything.
2. As a freelancer, I'm told clearly when something looks wrong (totals, missing due date, duplicate, large amount) before any link exists.
3. As a freelancer, I confirm the amount and get a payment link plus a ready-to-send WhatsApp message I can edit.
4. As a freelancer, I see which invoices are unpaid or overdue, with status checked with Razorpay, not guessed.
5. As a freelancer, on the right day I get a reminder draft in the right tone (friendly → gentle → firm), and I send it myself.
6. As a freelancer, I can ask "who still owes me money?" and get an exact answer.

## 5. Features
| v1 (built, test mode) | Later (v2+) |
|---|---|
| AI extraction from PDF/image/text (Gemini, JSON schema output, vision for images) | Webhooks for instant "paid" status |
| Plain-rule validation + stop-and-ask checks (the six in the brief, plus eight added after real-document testing); editable review screen with the original side by side | Reminder before the due date; per-client schedules |
| Razorpay Payment Link (test mode) after explicit confirmation; amount re-checked before and after | Learn from user corrections to improve extraction prompts |
| Payment request + reminder drafts (English/Hinglish), message validator, wa.me link | WhatsApp Business API with opt-in scheduled sending |
| Tracker with status refresh from Razorpay, due/overdue, reminder stage | UPI-intent/QR links, partial payments, GST invoices |
| Q&A over invoices (AI understands, code answers); demo mode without keys | Escalation helpers: MSME Samadhaan/ODR guidance for 45+ days overdue |

## 6. AI vs rules (summary of decision D3)
**AI:** reading messy invoices into fields; writing messages in the right tone; understanding questions and short summaries.
**Rules:** totals arithmetic, rupees→paise, due-date maths, reminder schedule, duplicate detection. **Razorpay API:** payment status.
**Stop and ask** when: a required field is missing, totals don't add up, amount > ₹50,000, invoice number exists, due date is
past, or extraction confidence is low. Added after testing on real documents: the document says it is already paid or not
to be paid, holds several invoices, isn't in rupees, its amount in words doesn't match, or the photo is too small (block);
the amount due differs from the total, or text is addressed to the AI (confirm). The link asks for the **amount due**
when one is printed (e.g. after TDS). A link is **never** created without explicit confirmation; messages are **never** sent automatically.

## 7. Success metrics and guardrails
| Metric | Type | Definition | Prototype result |
|---|---|---|---|
| **% invoices paid within 7 days of due date** | North star (post-launch) | paid_at ≤ due_date + 7 days ÷ invoices whose due_date + 7 days has passed; weekly cohorts; holdout without reminders | Not measurable in a prototype (no real clients) |
| Field-level extraction accuracy | Prototype | correct fields ÷ (10 fields × invoices) on 40 labelled synthetic invoices | 99.25% (Gemini `gemini-3.5-flash-lite`, original prompt; 98.75% with the current prompt) vs 37.75% rule-based baseline. On 19 real Indian invoices: 96.99% |
| Time from invoice to sent link | Prototype | PayNudge vs manual Razorpay Dashboard + WhatsApp, Keystroke-Level Model estimate | 33.41 s vs 104.16 s (estimate, not a user study) |
| Stop-and-ask precision / recall | Prototype | on 11 seeded risky invoices out of 40 | precision 100%, recall 100% (baseline: 28.94% / 100%) |
| **Links created with a wrong amount** | Guardrail | must be 0 | 0 (simulated user, 29 one-click links; mock Razorpay). Real Razorpay test mode checked end to end once (link created, paid, status read back) |
| Bad payment links on real documents | Guardrail (real data) | simulated user ticks every confirmation; link amount ≠ amount owed, or nothing owed | 19 real invoices: 12 before fixes → 0 after; 60 receipts: 27 → 0; 12 stress tests: 3 → 1 (same documents used to design the fixes) |
| *(synthetic results: `docs/eval_report.md`; real documents: `docs/real_data_report.md`)* | | | |
| Later guardrails | Post-launch | complaint/unsubscribe rate on reminders; % links cancelled after creation; % fields edited by users | - |

## 8. Risks and mitigations
| Risk | Mitigation |
|---|---|
| AI misreads an amount or date | Totals rule, grounding check, side-by-side review, explicit confirmation, amount re-check after link creation |
| Over-confident AI hides errors on photos (no text to ground against) | Totals rule still applies; future: second-pass verification for images |
| Users rubber-stamp the review screen | Named, specific warnings; confirmation states the exact amount; measure % fields edited post-launch |
| Reminders feel spammy and hurt relationships | User sends every message; tone escalates slowly; no auto-send |
| 2% gateway fee vs free direct UPI | Position on tracking + follow-ups; explore UPI-intent links with lower fees |
| Privacy: invoices contain client data sent to an AI provider | Paid API tier with no training on data; show a notice; don't store files; synthetic data in this prototype |
| Razorpay test-mode limits (e.g. 30 links per business in test mode) | Demo mode for repeated demos |

## 9. Launch plan
1. **Now - prototype:** test mode, synthetic evaluation (done), tests on public real documents (done), 5-8 freelancer
   interviews and an unseen set of their real invoices (next).
2. **Alpha (4 weeks):** 20 freelancers from one community (e.g. a designers' WhatsApp group), live mode behind KYC, manual
   onboarding; watch field-edit rate, wrong-amount incidents (must be 0), time to link.
3. **Beta (8 weeks):** webhooks, reminder notifications to the freelancer, Hinglish tuning; start measuring the north star
   with a holdout group that gets links but no reminder drafts.
4. **Go / no-go:** go if paid-within-7-days improves vs holdout, zero wrong-amount links, and ≥40% of alpha users create a second link within 30 days.
