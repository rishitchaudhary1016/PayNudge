"""Record a real end-to-end demo video: invoice -> AI reading -> rule checks -> confirm -> real Razorpay TEST-mode
payment link -> how-to-pay pop-up -> test card payment on Razorpay's checkout -> status refreshed from Razorpay -> Paid.

Needs Razorpay TEST keys and an AI key in .env (no real money moves). Starts its own Streamlit server on port 8503
with a fresh database, drives Microsoft Edge with Playwright and records the browser viewport (no address bar, so no
keys or file paths are shown). Captions are drawn on top of the page during recording.

Run:  .venv/Scripts/python scripts/record_demo_video.py
Output: demo_video/PayNudge_demo.webm  (git-ignored; upload it to YouTube/Drive yourself)
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "demo_video"
PORT = 8503
URL = f"http://localhost:{PORT}"
DB = ROOT / "data" / "video_demo.db"
W, H = 1280, 720

CAPTION_JS = """(text) => {
  let d = document.getElementById('pn-caption');
  if (!d) {
    d = document.createElement('div'); d.id = 'pn-caption';
    d.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:2147483647;' +
      'background:rgba(17,24,39,.92);color:#fff;font:600 20px/1.35 Segoe UI,Arial,sans-serif;padding:12px 22px;' +
      'border-radius:10px;max-width:86%;text-align:center;box-shadow:0 6px 24px rgba(0,0,0,.25);pointer-events:none';
    document.body.appendChild(d);
  }
  d.textContent = text; d.style.display = text ? 'block' : 'none';
}"""

CARD = """<html><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
background:linear-gradient(135deg,#0b1f4d,#1d4ed8);font-family:Segoe UI,Arial,sans-serif;color:#fff">
<div style="max-width:980px;padding:40px">{body}</div></body></html>"""

TITLE = CARD.format(body="""
<div style="font-size:64px;font-weight:800;letter-spacing:-1px">PayNudge</div>
<div style="font-size:30px;margin-top:10px;opacity:.95">From the invoice you already sent to a paid Razorpay payment link</div>
<div style="font-size:22px;margin-top:34px;line-height:1.6;opacity:.9">
AI reads the invoice &middot; plain rules check it &middot; you confirm &middot; Razorpay link &middot; payment &middot; status from Razorpay</div>
<div style="font-size:18px;margin-top:34px;background:rgba(255,255,255,.15);display:inline-block;padding:8px 16px;border-radius:8px">
Real run with Razorpay <b>TEST mode</b> keys and Gemini &middot; no real money</div>""")

END = CARD.format(body="""
<div style="font-size:44px;font-weight:800">What you just saw</div>
<ul style="font-size:24px;line-height:1.7;margin-top:18px">
<li>Gemini read the invoice; plain-code rules checked totals, dates and amount</li>
<li>No link until the user confirmed the exact amount</li>
<li>A real Razorpay test-mode Payment Link, paid on Razorpay's test checkout with its test card</li>
<li>An in-app guide so testers know which test details Razorpay accepts</li>
<li>"Paid" came from the Razorpay API, never from the AI</li></ul>
<div style="font-size:20px;margin-top:26px;opacity:.9">Built as a product prototype for Indian freelancers &middot;
the evaluation and the tests on real invoices are in the repository docs</div>""")


def caption(page, text, hold=0.0):
    try:
        page.evaluate(CAPTION_JS, text)
    except Exception:
        pass
    if hold:
        page.wait_for_timeout(int(hold * 1000))


def hide_local_paths(page):
    """The Setup page shows the project folder (it contains the Windows user name): hide that line in the video."""
    page.evaluate("""() => document.querySelectorAll('li, p, code').forEach(el => {
        if (/[A-Za-z]:\\\\Users\\\\/.test(el.innerText)) el.style.display = 'none'; })""")


def wait_idle(page, extra=0.8):
    page.wait_for_timeout(500)
    try:
        page.wait_for_selector("[data-testid='stStatusWidget']", state="detached", timeout=90000)
    except Exception:
        pass
    page.wait_for_timeout(int(extra * 1000))


def scroll_main(page, y):
    page.evaluate("(y) => { const m = document.querySelector('[data-testid=\"stMain\"]'); "
                  "(m || document.scrollingElement).scrollTo({top: y, behavior: 'smooth'}); }", y)
    page.wait_for_timeout(900)


def in_any_frame(page, make, timeout=30000):
    """Find a locator in the page or any iframe (Razorpay's checkout lives in an iframe)."""
    end = time.time() + timeout / 1000
    while time.time() < end:
        for fr in page.frames:
            try:
                loc = make(fr)
                if loc.count() and loc.first.is_visible():
                    return loc.first
            except Exception:
                continue
        page.wait_for_timeout(400)
    raise TimeoutError("element not found in any frame")


def read_sample(page):
    for attempt in range(4):
        page.get_by_text("Read this sample", exact=True).click()
        wait_idle(page, 1.0)
        if page.get_by_text("could not read this invoice", exact=False).count() == 0:
            return
        caption(page, "The AI service was busy, so PayNudge stopped and asked instead of guessing. Retrying...", 2.5)
    raise RuntimeError("Gemini kept returning errors; try again later")


def record(page):
    # 1. Title card
    page.set_content(TITLE)
    page.wait_for_timeout(5000)

    # 2. Keys are real (test mode)
    page.goto(f"{URL}/setup")
    page.get_by_role("button", name="Check my keys now").wait_for(timeout=60000)
    wait_idle(page, 1.0)
    hide_local_paths(page)
    page.get_by_role("button", name="Check my keys now").click()
    page.get_by_text("Razorpay test keys work", exact=False).wait_for(timeout=60000)
    wait_idle(page, 0.3)
    hide_local_paths(page)
    caption(page, "Running with real keys: Razorpay TEST mode (no real money) and Gemini", 4.5)

    # 3. Give PayNudge an invoice
    page.goto(URL)
    wait_idle(page, 0.5)
    caption(page, "Step 1: give PayNudge the invoice you already sent (PDF, phone photo or pasted text)", 3.0)
    page.get_by_role("tab", name="Try a sample invoice").click()
    page.wait_for_timeout(800)
    page.get_by_role("combobox", name="Sample invoice").click()
    page.get_by_role("option", name="sample_1_clean_invoice.pdf").click()
    page.wait_for_timeout(800)
    caption(page, "AI (Gemini) reads the invoice into fields")
    read_sample(page)

    # 4. Review
    scroll_main(page, 380)
    caption(page, "Step 2: every field shown next to the original invoice, ready to edit", 4.0)
    scroll_main(page, 900)
    caption(page, "Amount due, currency, and what the document says about payment (already paid? 'do not pay'?)", 4.0)
    page.get_by_text("Safety checks", exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(700)
    caption(page, "Plain-code rules, not AI: totals add up, contact present, due date, duplicate, amount limit", 4.5)

    # 5. Confirm and create the real link
    box = page.get_by_text("I confirm these details", exact=False).first
    box.scroll_into_view_if_needed()
    caption(page, "Nothing happens until you confirm the exact amount", 2.5)
    box.click()
    page.wait_for_timeout(1200)
    page.get_by_text("Save invoice and create payment link").click()
    caption(page, "Creating a real Razorpay Payment Link (test mode)...")
    dialog = page.get_by_role("dialog")
    dialog.wait_for(timeout=90000)
    wait_idle(page, 0.8)

    # 5b. The pop-up: how to pay a TEST link (Razorpay accepts only its own test details)
    caption(page, "Link created. A pop-up explains how to pay a TEST link: Razorpay accepts only its test details", 4.5)
    caption(page, "Card: random card numbers won't work, so Razorpay's test card is right here, with a copy button", 4.5)
    dialog.get_by_role("tab", name="UPI").click()
    page.wait_for_timeout(600)
    caption(page, "UPI: don't scan the QR with a real UPI app; a test-mode QR can't take real money", 4.0)
    dialog.get_by_role("tab", name="Pay Later").click()
    page.wait_for_timeout(600)
    caption(page, "Pay Later needs a real OTP, so the guide says so instead of letting testers get stuck", 3.5)
    dialog.get_by_role("tab", name="Card (credit / debit)").click()
    page.wait_for_timeout(600)
    caption(page, "")
    dialog.get_by_role("button", name="Got it - proceed").click()
    wait_idle(page, 1.0)
    link = page.locator("a[href^='https://rzp.io/']").first.get_attribute("href")
    caption(page, "Step 3: the page starts at the top: the real Razorpay link and a WhatsApp message. You press Send", 5.0)
    page.get_by_text("Hinglish", exact=True).first.click()
    wait_idle(page, 0.5)
    caption(page, "Same message in Hinglish, checked by code to contain the exact link and amount", 4.0)

    # 6. The client pays on Razorpay's checkout (test mode)
    page.goto(link)
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(3500)
    caption(page, "The client opens the link: Razorpay's checkout, clearly marked Test Mode", 3.5)
    phone = in_any_frame(page, lambda f: f.get_by_placeholder("Mobile number"))
    phone.click()
    phone.type("9000090000", delay=90)
    caption(page, "Paying with Razorpay's test details from the pop-up (no real money)")
    in_any_frame(page, lambda f: f.get_by_role("button", name="Continue")).click()
    page.wait_for_timeout(3000)
    in_any_frame(page, lambda f: f.get_by_text("Cards", exact=True)).click()
    page.wait_for_timeout(1500)
    caption(page, "Card: Razorpay's test Visa card, any future expiry, any CVV")
    num = in_any_frame(page, lambda f: f.get_by_placeholder("Card Number"))
    num.click()
    num.type("4100280000001007", delay=70)
    exp = in_any_frame(page, lambda f: f.get_by_placeholder("MM / YY"))
    exp.click()
    exp.type("1230", delay=90)
    cvv = in_any_frame(page, lambda f: f.get_by_placeholder("CVV"))
    cvv.click()
    cvv.type("123", delay=90)
    page.wait_for_timeout(800)
    in_any_frame(page, lambda f: f.get_by_role("button", name="Continue")).click()
    try:   # Razorpay may offer to save the card (RBI tokenisation): decline it
        in_any_frame(page, lambda f: f.get_by_text("Maybe later", exact=True), timeout=8000).click()
    except (TimeoutError, Exception):
        pass
    success = in_any_frame(page, lambda f: f.get_by_text("Success", exact=True), timeout=45000)
    caption(page, "Razorpay's demo bank page in test mode: choose Success", 2.5)
    success.click()
    try:
        in_any_frame(page, lambda f: f.get_by_text("Payment successful", exact=False), timeout=30000)
        caption(page, "Payment successful", 4.0)
    except TimeoutError:
        page.wait_for_timeout(4000)

    # 7. Back in PayNudge: status from Razorpay
    page.goto(f"{URL}/invoices")
    wait_idle(page, 0.8)
    caption(page, "Back in PayNudge: the invoice still shows unpaid until we ask Razorpay", 3.5)
    page.get_by_role("button", name="Refresh payment status").click()
    caption(page, "Refresh asks the Razorpay API for the real status")
    page.mouse.move(W - 20, H // 2)      # move away so the button's tooltip does not cover the page
    wait_idle(page, 1.0)
    caption(page, "Paid. The status came from Razorpay, never guessed by the AI", 5.5)

    # 8. End card
    page.set_content(END)
    page.wait_for_timeout(7000)


def wait_for_server():
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(URL, timeout=2)
            time.sleep(2)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError("Streamlit did not start")


def main():
    OUT_DIR.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    raw = OUT_DIR / "_raw"
    shutil.rmtree(raw, ignore_errors=True)
    env = {**os.environ, "PAYNUDGE_DB": "data/video_demo.db"}   # relative, so no personal folder path is shown
    env.pop("PAYNUDGE_FORCE_DEMO", None)
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py",
                               "--server.port", str(PORT), "--server.headless", "true"],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_server()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge")
            ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                                      record_video_dir=str(raw), record_video_size={"width": W, "height": H})
            # Razorpay opens the bank page in a popup if it can; without one it continues in the same tab,
            # which keeps the whole flow in one recording.
            ctx.add_init_script("window.open = function () { return null; };")
            page = ctx.new_page()
            try:
                record(page)
            except Exception:
                page.screenshot(path=str(OUT_DIR / "_failed.png"))
                raise
            finally:
                video = page.video
                ctx.close()
                browser.close()
            src = Path(video.path())
            dest = OUT_DIR / "PayNudge_demo.webm"
            shutil.move(str(src), dest)
            print("video:", dest, f"({dest.stat().st_size / 1e6:.1f} MB)")
    finally:
        server.terminate()
        server.wait(timeout=20)
        shutil.rmtree(raw, ignore_errors=True)
        for _ in range(10):
            try:
                DB.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(1)


if __name__ == "__main__":
    main()
