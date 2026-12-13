# How to run PayNudge (Windows, step by step)

This guide assumes you have never run a Python project before. Every click and command is written out.
Time needed: about 15 minutes the first time (most of it is waiting for downloads).

> **The short version:** unzip → double-click `run.bat` → the app opens in your browser in **demo mode**.
> Add keys to the `.env` file later to use real AI and Razorpay test mode.

---

## Step 0 - What you need

| Thing | Needed? | Cost |
|---|---|---|
| Windows 10 or 11 with internet | Yes | - |
| Python 3.12 or newer | Yes (run.bat tells you if it's missing) | Free |
| Razorpay account in **Test Mode** | Optional (without it, payments are simulated) | Free, no KYC for test mode |
| A Gemini API key | Optional (without it, AI results are pre-recorded) | Gemini has a free tier |

### Install Python (only if you don't have it)
1. Go to <https://www.python.org/downloads/windows/> and click the big **Download Python 3.x** button.
2. Run the installer. **On the first screen tick "Add python.exe to PATH"** (bottom of the window), then click **Install Now**.
3. When it says "Setup was successful", click **Close**.

---

## Step 1 - Unzip the project
1. Right-click `paynudge.zip` → **Extract All...** → choose a folder such as `Desktop\PayNudge` → **Extract**.
2. Open the extracted folder. You should see `run.bat`, `HOW_TO_RUN.md`, `README.md` and folders like `app`, `src`, `data`.

> Avoid running it from inside the zip (double-clicking the zip only *shows* the files; you must extract first).

---

## Step 2 - Start the app (demo mode, no keys needed)
1. Double-click **`run.bat`**. A black window opens.
   - If Windows shows "Windows protected your PC", click **More info** → **Run anyway** (it's your own script).
2. The first time, it creates a private Python environment (`.venv`) and installs packages. This takes 2-5 minutes. You'll see lines like:
   ```
   [OK] Found Python 3.14.x
   [..] Creating the virtual environment in .venv ...
   [..] Installing / checking packages. First time: 2-5 minutes, please wait...
   [OK] Packages ready
   [OK] Created .env from .env.example. Open it in Notepad to add your keys - see HOW_TO_RUN.md.

   === PayNudge setup check ===
   Razorpay test key : MISSING          No Razorpay keys in .env. Payment links will be simulated (demo mode).
   AI key            : MISSING          No AI key in .env. Demo AI will be used (pre-recorded results + simple rule-based reader).

   The app will start in DEMO MODE (payments are simulated; AI uses pre-recorded results). Everything still works.
   ```
3. Your browser opens **http://localhost:8501** with PayNudge. **Keep the black window open** while you use the app. Closing it stops the app.

![PayNudge start page in demo mode](docs/images/shot_01_home.png)

The yellow **Demo mode** banner tells you which parts are simulated.

---

## Step 3 - Get Razorpay TEST keys (optional, ~5 minutes)
Test mode is a sandbox: links look and behave like real ones, but no money moves and no KYC is needed.

1. Go to <https://dashboard.razorpay.com> and sign up / log in (you need the **Owner** or **Admin** role to see keys).
2. At the top of the dashboard, switch the mode toggle to **Test Mode**.
3. In the left menu open **Account & Settings** → **API Keys** (under "Website and app settings").
4. Click **Generate Key** (or **Regenerate Test Key** if one already exists; it may ask for an OTP).
5. A box shows **Key Id** (starts with `rzp_test_`) and **Key Secret**. **The Key Secret is shown only once.**
   Click **Download Key Details** or copy both values into Notepad straight away. If you lose the secret, generate a new key.
6. Never use a key starting with `rzp_live_` - PayNudge refuses it on purpose.

Source: Razorpay docs, *API Keys* (razorpay.com/docs/payments/dashboard/account-settings/api-keys/).

## Step 4 - Get a Gemini AI key (optional)

1. Go to <https://aistudio.google.com/apikey> and sign in with your Google account.
2. Accept the terms. Click **Create API key** (new accounts may already have one listed).
3. Copy the key (starts with `AIza`).
   Note: on the free tier Google may use your inputs to improve its products. Only upload test invoices, not real client data.

## Step 5 - Put the keys in `.env`
`.env` is a small private settings file in the PayNudge folder. run.bat created it for you from `.env.example`.

1. In the PayNudge folder, right-click **`.env`** → **Open with** → **Notepad**.
   (Can't see it? In File Explorer click **View** → **Show** → tick **File name extensions** and **Hidden items**.
   If it really isn't there, copy `.env.example`, paste it in the same folder and rename the copy to `.env`.)
2. Paste each value right after the `=` sign, with **no spaces and no quotes**:
   ```
   RAZORPAY_KEY_ID=rzp_test_xxxxxxxxxxxxxx
   RAZORPAY_KEY_SECRET=xxxxxxxxxxxxxxxxxxxxxxxx
   GEMINI_API_KEY=AIzaxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
3. **File → Save**, close Notepad.
4. Close the black window (this stops the app) and double-click **run.bat** again. The setup check should now say:
   ```
   Razorpay test key : OK               Razorpay test keys work.
   AI key            : OK               Gemini key works (model gemini-3.5-flash-lite).
   ```
5. In the app, the **Setup & keys** page shows the mode and has a **Check my keys now** button. Keys are never displayed anywhere.

> **Never** paste your keys into a chat, email, screenshot or git. `.env` is excluded from git and from the project zip.

---

## Step 6 - The 5-minute guided test

### 6.1 Upload a sample invoice
1. On **New invoice**, open the **Try a sample invoice** tab.
2. Pick `sample_1_clean_invoice.pdf` and click **Read this sample**. (Or use **Upload a file** with any PDF/JPG/PNG from `data\samples` or `data\invoices`.)

### 6.2 Check and confirm the fields
The fields read by the AI appear on the left and the original invoice on the right. Compare them, fix anything wrong.
Under **Safety checks** you'll see either a green "All checks passed" or red/yellow items.

![Review screen with all checks passed](docs/images/shot_02_review_clean.png)

- **Red = must fix** (missing field, totals don't add up). Try `sample_4_totals_dont_add_up.pdf` to see one:

![A red "must fix" warning when totals don't add up](docs/images/shot_05_totals_mismatch.png)

- **Yellow = please confirm** (amount over ₹50,000, duplicate number, past due date, low confidence). Try `sample_5_large_amount.png`:

![A yellow "please confirm" warning for a large amount](docs/images/shot_06_large_amount.png)

### 6.3 Create the payment link
Tick **I confirm these details. Create a payment link for ₹X** and click **Save invoice and create payment link**.

![Payment link and drafted WhatsApp message](docs/images/shot_03_link_and_message.png)

You get the link, a drafted message (switch **English / Hinglish**), and two buttons:
**Open WhatsApp with this message** (opens WhatsApp Web/app with the text typed in; *you* press Send) and **Open the payment link**.

### 6.4 Pay the link with Razorpay's test details
Click **Open the payment link**.

**With Razorpay test keys** you see Razorpay's real checkout in test mode. Pay with any of these test details
(from Razorpay docs: *Test UPI details* and *Test card details*):

| Method | What to enter | Result | Checked 13 Dec 2026 |
|---|---|---|---|
| Card (Visa test card) | `4100 2800 0000 1007` (⚠️ random card numbers are rejected: Razorpay's test checkout accepts only its test cards), any future expiry (e.g. 12/30), any CVV (e.g. 123); click **Maybe later** if asked to save the card | A demo bank page appears; click **Success** (or **Failure**) | Yes, paid |
| Other test cards | Mastercard, RuPay, Amex, Diners: see Razorpay's *Test card details* page | Same as above | Not tried |
| Netbanking | Pick any bank | A demo bank page appears; click **Success** | Yes, paid |
| Wallet | **Mobikwik**; any email (e.g. `test@example.com`); any 6-digit OTP (e.g. `123456`) | Payment succeeds | Yes, paid |
| UPI | The checkout shows UPI only as a **QR code** (no box for a UPI ID). Don't scan it with a real UPI app. If a UPI ID box ever appears, Razorpay's test IDs are `success@razorpay` / `failure@razorpay` | - | QR only |
| Pay Later | LazyPay / Amazon Pay Later ask for a real OTP, so they can't be tested | - | Not possible |

The checkout first asks for a mobile number: Razorpay's test number `9000090000` works (made-up numbers such as
`9999999999` are rejected). The app shows all of this under **How to pay this test link** after a link is created.

No real money moves. (Test mode allows a limited number of payment links per account - about 30 according to Razorpay's docs - so use demo mode for repeated rehearsals.)

**In demo mode** the link opens PayNudge's own **Demo checkout** page instead (clearly marked "simulated").
Click **Simulate a successful payment**.

![Demo checkout page](docs/images/shot_04_demo_checkout.png)

### 6.5 See the status change to "paid"
Go to **Invoices & reminders** and click **🔄 Refresh payment status**. PayNudge asks Razorpay (or the demo mock) for the real
status; the invoice now shows **paid**. Status is never guessed by the AI.

![Tracker showing the invoice as paid](docs/images/shot_08_tracker_paid.png)

### 6.6 View a drafted reminder
To see reminders without waiting days, open **Invoices & reminders** on an empty demo database and click **Load 5 demo invoices**
(demo mode only). They have due dates in the past and future. Open an overdue one (for example `DEMO-102`, 9 days overdue) and click
**Draft firm reminder**. The **schedule** chose "firm" (7+ days overdue); the AI only wrote the words.

![A drafted firm reminder for an overdue invoice](docs/images/shot_09_tracker_reminder.png)

### 6.7 Ask a question
Open **Ask PayNudge** and click **Who still owes me money?**

![Answer to "who still owes me money?"](docs/images/shot_10_ask.png)

---

## Troubleshooting

| Problem | What to do |
|---|---|
| `Python was not found` | Install Python (Step 0) and **tick "Add python.exe to PATH"**. Then open a new window / double-click run.bat again. |
| Typing `python` opens the Microsoft Store | That's a Windows shortcut, not Python. run.bat uses the `py` launcher first, so just install Python from python.org. Optionally turn off the shortcut: Settings → Apps → Advanced app settings → App execution aliases → switch off "python.exe". |
| "Windows protected your PC" | Click **More info → Run anyway**. |
| Package installation failed | Check internet, then run run.bat again. On office/college Wi-Fi a proxy may block pip - try a home or mobile hotspot. |
| Browser didn't open | Open <http://localhost:8501> yourself. |
| `Port 8501 is already in use` | PayNudge is already running in another black window. Close it (or use that one). |
| Setup check says `Razorpay: INVALID` | Re-copy both values with no spaces or quotes. Make sure you're in **Test Mode** and the Key Id starts with `rzp_test_`. If you lost the secret, regenerate the test key and paste both new values. |
| `LIVE KEY REJECTED` | You pasted a live key (`rzp_live_`). Switch the dashboard to Test Mode and generate a test key. |
| `AI: INVALID` | Re-copy the key. For Gemini, make sure the key is from aistudio.google.com/apikey. If it says the model was not found, leave `GEMINI_MODEL=` empty. |
| `AI: NETWORK ERROR` / Razorpay `NETWORK ERROR` | No internet, or a firewall blocks the API. The app still works in demo mode. |
| AI is slow (30-60 s per invoice) | Normal on Gemini's free tier: during the build even a two-word test prompt took about 40 s, so most of the wait is the free service, not your computer. A paid key is usually much faster. |
| `429` / `RESOURCE_EXHAUSTED` / quota errors | Free-tier limit reached. Per-minute limits clear after a minute. A daily limit resets the next day; until then, set another model in `.env` (for example `GEMINI_MODEL=gemini-3.5-flash-lite`) and restart, or use demo mode. |
| Razorpay error when creating a link | Check keys; test mode also has a cap on the number of payment links. The invoice is saved - you can create the link later from **Invoices & reminders**. |
| I changed `.env` but nothing changed | Close the black window and run run.bat again - keys are read at start-up. |
| Start fresh | Close the app, delete `data\paynudge.db` and `data\paynudge_demo.db`, start again. |

### Mac / Linux
Open Terminal in the PayNudge folder and run `bash run.sh`. Everything else is the same (use `nano .env` or any text editor for keys).

### Running the tests and the evaluation (optional)
In the PayNudge folder, click the address bar of File Explorer, type `cmd`, press Enter, then:
```
.venv\Scripts\python -m pytest
.venv\Scripts\python eval\run_eval.py --extractor baseline
.venv\Scripts\python eval\run_eval.py --extractor ai
```
The AI evaluation calls your AI key 40 times. With `gemini-3.5-flash-lite` on the free tier it took about 7 minutes (the free tier limits requests per minute). Each answer is saved in
`eval\results\ai_cache\`, so if a daily limit stops the run, running the same command later only sends the missing invoices.
To try another model: `.venv\Scripts\python eval\run_eval.py --extractor ai --model gemini-3.5-flash-lite`.
