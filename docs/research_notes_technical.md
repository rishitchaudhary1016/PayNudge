# PayNudge: Technical Research Notes

Checked 2026-12-11 against official docs. Each fact links to the page it came from. Anything I could not verify is marked **UNVERIFIED**.

---

## A. Razorpay Payment Links API (topic 4)

### A1. Create a Standard Payment Link
Source: https://razorpay.com/docs/api/payments/payment-links/create-standard/

- `POST https://api.razorpay.com/v1/payment_links/`, using HTTP Basic auth (`key_id:key_secret`).
- Request fields:

| Field | Type | Required | Rules |
|---|---|---|---|
| `amount` | int | yes | In the **smallest unit (paise)**. **Min 100** (Rs 1). No decimals. |
| `currency` | str | no | Defaults to `INR`. |
| `accept_partial` | bool | no | Default `false`. |
| `first_min_partial_amount` | int | only if partial is on | Min 100, and must be ≤ `amount`. |
| `upi_link` | bool | no | `true` makes a UPI link. UPI links have **no partial payments, INR only, and are not available in test mode**. |
| `description` | str | no | Max **2048** chars. |
| `reference_id` | str | no | Max **40** chars. **Must be unique per link**; reusing one returns an error. |
| `customer.name` / `.email` / `.contact` | str | no | Contact is 8–14 chars including country code. |
| `expire_by` | int (Unix seconds) | no | At least **15 min in the future**. Default and maximum is **6 months** after creation. |
| `notify.sms` / `notify.email` | bool | no | `true` means Razorpay sends the message. |
| `reminder_enable` | bool | no | Turns reminders on for this link. |
| `notes` | object | no | Up to 15 key-value pairs, each value ≤ 256 chars. |
| `callback_url` | str | no | Full http(s) URL. The customer is sent here after paying. |
| `callback_method` | str | if `callback_url` is set | Must be `"get"`. |

- Response includes `id` (prefix `plink_`), `short_url`, `status`, `amount_paid`, `payments` (null until paid), `reminders`, `created_at`/`expire_by`, and others.
- **Test mode limit: 30 payment links per business** (same page, and https://razorpay.com/docs/payments/payment-links/create/).

### A2. Statuses
Source: https://razorpay.com/docs/payments/payment-links/states/ and the create API page above.

- API values: `created`, `partially_paid`, `paid`, `expired`, `cancelled`. The Dashboard shows `created` as "Issued".
- `paid`, `cancelled` and `expired` are final. Expired or cancelled links must be created again.
- A link can only be cancelled while it is `created`/issued. Links cannot be deleted.
- UPI links have no `partially_paid` state.

### A3. Other endpoints
Source: https://razorpay.com/docs/api/payments/payment-links/

| Operation | Method and path |
|---|---|
| Fetch all | `GET /v1/payment_links` |
| Fetch by ID | `GET /v1/payment_links/:id` |
| Update | `PATCH /v1/payment_links/:id` |
| Cancel | `POST /v1/payment_links/:id/cancel` |
| Send/resend notification | `POST /v1/payment_links/:id/notify_by/:medium` (medium is `sms` or `email`) |

### A4. Reminders (built into Razorpay)
Source: https://razorpay.com/docs/payments/payment-links/reminders/

- Turned on account-wide at Dashboard → **Account & Settings → Payments and refunds → Reminders** → "Payment Links Reminders" toggle.
- **At most 3 reminders.** If the link has an expiry, they are timed before expiry (the docs' example is 3, 2 and 1 days before). If not, they are timed after the issue date (example: 3, 7 and 10 days after).
- Channels: **SMS and/or email only**. WhatsApp is not mentioned. Reminders are sent only between **11AM–12PM and 3PM–5PM**.
- They are only sent if the customer's contact and email were given when the link was created.
- `reminder_enable` is on by default through the API, and can be changed per link.
- **Design point for PayNudge:** Razorpay's reminders are fixed and only go by SMS/email. PayNudge's drafted WhatsApp reminders are a separate layer on top. Think about setting `reminder_enable: false` to avoid sending two reminders, or leave it on and say so in the UI.

### A5. Webhooks
Source: https://razorpay.com/docs/payments/payment-links/subscribe-to-webhooks/ and https://razorpay.com/docs/webhooks/validate-test/

- Events: `payment_link.paid`, `payment_link.partially_paid`, `payment_link.expired`, `payment_link.cancelled`.
- Set up at Dashboard → **Account & Settings → Webhooks**.
- Verify the `X-Razorpay-Signature` header (HMAC-SHA256 of the **raw body** with the webhook secret). In Python: `client.utility.verify_webhook_signature(webhook_body, webhook_signature, webhook_secret)`.
- `localhost` cannot receive webhooks, so you need a tunnel. Test-mode webhooks fire for test transactions. The docs give the default OTP `754081` for webhook setup in Test mode.
- **MVP suggestion:** check status by calling Fetch by ID (polling) instead of using webhooks. This avoids needing a public URL. Webhooks can be a stretch goal.

---

## B. Test mode, keys and test payments (topic 4)

### B1. Key format and auth
- "API keys begin with `rzp_test_`" in Test mode, and `rzp_live_` in Live mode: https://razorpay.com/docs/payments/quickstart/
- Test mode needs **no KYC** ("Start integration immediately without KYC completion"). Live mode needs KYC: same page.
- All APIs use Basic Auth with `KEY_ID:KEY_SECRET`. Only one set of keys can be active at a time: https://razorpay.com/docs/api/authentication/

### B2. Steps to generate Test API keys (Dashboard)
Source: https://razorpay.com/docs/payments/dashboard/account-settings/api-keys/

1. Log in to the Razorpay Dashboard. Only the **Owner/Admin** role can see API keys.
2. Switch to **Test** mode using the mode selector in the top menu.
3. Go to **Account & Settings → API Keys** (under "Website and app settings") → **Generate Key**.
4. **Download/copy the Key Secret straight away.** After this, the Dashboard only shows the Key Id. The quickstart says the secret appears only once. If you lose it, you have to regenerate the keys.
5. Test keys do not need website details. Regenerating keys asks for an OTP on your mobile number.

### B3. Completing a test payment
- **Test UPI IDs:** `success@razorpay` (payment succeeds) and `failure@razorpay` (payment fails): https://razorpay.com/docs/payments/payments/test-upi-details/
  - Note: cancelling a payment in test mode shows up as a *successful* payment (same page).
- **Test cards (domestic):** https://razorpay.com/docs/payments/payments/test-card-details/
  - Visa debit `4100 2800 0000 1007`
  - Mastercard credit `5555 5100 0008 1006`
  - Mastercard prepaid `5180 2872 0009 1001`
  - Any CVV and any future expiry date. On the mock bank page, an OTP of **4–10 digits succeeds**, and fewer than 4 digits fails.
- **Netbanking:** choose any bank. Test mode shows a **mock bank page with Success / Failure buttons** (from Razorpay test-integration docs shown in search results, e.g. https://razorpay.com/docs/payments/payment-gateway/web-integration/custom/test-integration/). *I did not open a dedicated netbanking page, so check this during the first test run.*
- **For payment links:** open the link's URL, pick a method, then choose Success or Failure: https://razorpay.com/docs/payments/payment-links/create/

### B4. Official Python SDK
- `pip install razorpay`. The latest version on PyPI is **2.0.1 (9 Mar 2026)**: https://pypi.org/project/razorpay/
- Init: `client = razorpay.Client(auth=(KEY_ID, KEY_SECRET))`: https://github.com/razorpay/razorpay-python
- Payment links (https://github.com/razorpay/razorpay-python/blob/master/documents/paymentLink.md):
  - `client.payment_link.create({...})`
  - `client.payment_link.fetch(payment_link_id)`
  - `client.payment_link.all()`
  - `client.payment_link.edit(payment_link_id, {...})`
  - `client.payment_link.cancel(payment_link_id)`
  - `client.payment_link.notifyBy(payment_link_id, "sms"|"email")` (camelCase in the docs)
- Python version: the GitHub badge says 3.5+, but Razorpay's server-integration page says "You must use Python v3.12 or higher": https://razorpay.com/docs/payments/server-integration/python/. **Use 3.12+ to be safe.**

---

## C. Razorpay Dashboard manual flow: baseline (topic 7)

Source: https://razorpay.com/docs/payments/payment-links/create/

Steps:
1. Log in to the Dashboard.
2. **Payment Products → Payment Links**.
3. Click **+ Create Payment Link**.
4. Fill in the form and click **Create Payment Link**. The link becomes "Issued".

Form fields:
1. **Amount** (mandatory; choose currency, enter amount)
2. Payment For (description)
3. Customer Details: email and phone
4. Notify via Email (only if an email is entered)
5. Notify via SMS (only if a phone number is entered)
6. Reference Id
7. Link Expiry (date/time)
8. Notes (internal key-value)

The per-link "Send auto reminders" toggle is mentioned on the reminders page: https://razorpay.com/docs/payments/payment-links/reminders/

**Manual baseline:** 3 navigation clicks plus up to 8 fields, with every value copied by hand from the invoice (amount, client name, phone, email, invoice number, due date). This is **not timed in any source**, so time it yourself (for example, 5 runs with a stopwatch on sample invoices) and do not quote a guess.

---

## D. Razorpay's agentic and AI work (topic 5)

| Date | What | Source |
|---|---|---|
| Dateline **29 Apr 2025** (the page also shows a 30 Jun 2025 posting date) | Razorpay calls itself India's first payment gateway with an **MCP server**. AI assistants (VS Code, Zapier and others) can create and send payment links, fetch orders, and start refunds. The example given is a text command to send a Rs 500 payment link over WhatsApp. | https://razorpay.com/newsroom/razorpay-becomes-indias-first-payment-gateway-to-launch-mcp-server-for-instant-ai-payment-integration/ |
| ongoing | GitHub `razorpay/razorpay-mcp-server` (Go, MIT). The remote server is at `https://mcp.razorpay.com/mcp`; a local version is the Docker image `razorpay/mcp`. Payment link tools: `create_payment_link`, `create_payment_link_upi`, `fetch_payment_link`, `fetch_all_payment_links`, `send_payment_link`, `update_payment_link`. There are 45 tools in total. | https://github.com/razorpay/razorpay-mcp-server ; docs: https://razorpay.com/docs/mcp-server/ |
| Dateline **9 Oct 2025** | **Agentic Payments pilot** with **NPCI and OpenAI** on ChatGPT. It uses UPI Reserve Pay and UPI Circle, with Axis Bank and Airtel Payments Bank. BigBasket is one of the first merchants. Users find products and pay inside the chat, with one confirmation and the ability to revoke. | https://razorpay.com/newsroom/razorpay-npci-and-openai-come-together-to-launch-agentic-payments-ushering-in-ai-driven-commerce-at-national-scale/ |
| **12 Mar 2026** (FTX'26) | **Agent Studio**: a marketplace and builder for payment agents, built on a third-party **AI agent SDK**. Launch agents: Abandoned Cart Conversion, Dispute Responder, Subscription Recovery, Cashflow Forecaster. Also the **Agentic Experience Platform** (Agentic Onboarding, Agentic Dashboard, Agentic Integration). Integrations include WhatsApp, Shopify, Tally and QuickBooks. | https://razorpay.com/newsroom/razorpay-launches-the-worlds-first-ai-native-agent-studio-for-payments-at-ftx26-powered-by-anthropics-claude/ |
| **6 Apr 2026** | Razorpay inside **OpenAI Codex** (through the MCP server) and a **Razorpay app in ChatGPT** for managing payments by chat. | https://razorpay.com/newsroom/?p=4713 |

- **"Ray"** and other AI product names were **UNVERIFIED**: the Agent Studio release does not mention "Ray".
- A search result mentioned a Razorpay payment CLI (27 May 2026). I did not open it.

**Why this matters for PayNudge:** it fits "agentic, but the human confirms". A natural pitch is a freelancer-collections agent that could live in Agent Studio or use the MCP `create_payment_link` tool.

---

## E. LLM APIs (topic 6)

> Note: Google's Gemini docs now redirect from `ai.google.dev/gemini-api/docs/*` to `aistudio.google.com/docs/*`. The model lineup has changed a lot. **`gemini-2.5-flash` is deprecated** and is no longer selectable in AI Studio; API calls to it are sent to `gemini-3.5-flash-lite` instead.

### E1. Gemini models (as listed on 2026-12-11)
Source: https://aistudio.google.com/docs/models

| Model ID | Status | Inputs | Structured output | Free tier | Paid (per 1M tokens, in/out) |
|---|---|---|---|---|---|
| **`gemini-4-hydrogen`** | Stable, updated Nov 2026. Google calls it "recommended for new projects" | text, image, video, audio, PDF/Office docs | Yes | Yes | $1.50 / $7.50 |
| `gemini-3.5-flash-lite` | Stable, updated Jul 2026 | text, image, video, audio, PDF | Yes | Yes | $0.30 / $2.50 |
| `gemini-3.8-flash` | Stable, updated Sep 2026 | text, image, video, audio, PDF | Yes | Yes | $0.75 / $3.75 until 31 Dec 2026, then $1.50 / $7.50 |
| `gemini-2.5-flash` | **Deprecated** (requests go to 3.5-flash-lite) | n/a | n/a | n/a | n/a |

Model pages: https://aistudio.google.com/docs/models/gemini-4-hydrogen , https://aistudio.google.com/docs/models/gemini-3.5-flash-lite , https://aistudio.google.com/docs/models/gemini-3.8-flash
Pricing: https://aistudio.google.com/docs/pricing (free-tier data **is used to improve Google's products**. Do not upload real client invoices with personal data on the free tier; use synthetic invoices.)
Free-tier rate limits are not on the docs page. They are shown in AI Studio at https://aistudio.google.com/rate-limit (https://aistudio.google.com/docs/rate-limits).

**Recommendation (at research time; later changed, see decision log D13):** use `gemini-4-hydrogen` as the default (stable, free tier, reads images and PDFs, supports structured output). Keep `gemini-3.5-flash-lite` as a cheaper fallback. Put the model name in config (`GEMINI_MODEL`), because names change quickly.

### E2. google-genai Python SDK
- `pip install google-genai`. Latest is **3.9.0 (10 Dec 2026)** and it **needs Python ≥ 3.11**: https://pypi.org/project/google-genai/
- Client: `from google import genai; client = genai.Client()`. It reads `GEMINI_API_KEY`, but if `GOOGLE_API_KEY` is also set, that one takes precedence: https://github.com/googleapis/python-genai
- The README says to "Use the Interactions API for new code". `client.models.generate_content()` is legacy but still supported.
- **Structured output (legacy generate_content)**, from the README:
  ```python
  from google.genai import types
  response = client.models.generate_content(
      model="gemini-4-hydrogen",
      contents=[prompt, types.Part.from_bytes(data=image_bytes, mime_type="image/png")],
      config=types.GenerateContentConfig(
          response_mime_type="application/json",
          response_json_schema=InvoiceFields.model_json_schema(),
      ),
  )
  ```
  The README example uses `response_json_schema` with a Pydantic `model_json_schema()`. I did **not** see `response_schema` in the current README, so **this is UNVERIFIED**. If the code uses `response_schema`, test it.
  For PDFs, the README uses `client.files.upload(file="x.pdf")`. Images use `types.Part.from_bytes`.
- **Structured output (Interactions API)**, from https://aistudio.google.com/docs/structured-output:
  ```python
  interaction = client.interactions.create(
      model="gemini-4-hydrogen",
      input=prompt,
      response_format={"type": "text", "mime_type": "application/json",
                       "schema": InvoiceFields.model_json_schema()},
  )
  data = InvoiceFields.model_validate_json(interaction.output_text)
  ```

### E3. Getting a Gemini API key
Source: https://aistudio.google.com/docs/api-key
1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Accept the terms. New users get a default project and API key automatically. Otherwise go to **API Keys → Create API key**.
3. Copy the key into `.env` as `GEMINI_API_KEY`. Billing is only needed for the paid tier. (Imported Cloud projects may need to be verified first.)

---

## F. Open items to check by hand
- Netbanking test flow on a real test payment link (B3).
- Whether `response_schema` (and not just `response_json_schema`) still works in google-genai 3.9.0.
- Gemini free-tier RPM/RPD for the chosen model (shown in AI Studio).
- The Razorpay SDK's real Python minimum version, if Python 3.11 is used for google-genai (pick 3.12+ for both).
