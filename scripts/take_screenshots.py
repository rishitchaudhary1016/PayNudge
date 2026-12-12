"""Take screenshots of the running app (demo mode) for HOW_TO_RUN.md, README and the PDF guide.

Starts its own Streamlit server on port 8502 with a fresh demo database and a fixed date,
then drives Microsoft Edge with Playwright.   Run: .venv/Scripts/python scripts/take_screenshots.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
PORT = 8502
URL = f"http://localhost:{PORT}"
DB = ROOT / "data" / "screenshots.db"


def wait_idle(page, extra=1.0):
    page.wait_for_timeout(600)
    try:
        page.wait_for_selector("[data-testid='stStatusWidget']", state="detached", timeout=60000)
    except Exception:
        pass
    page.wait_for_timeout(int(extra * 1000))


def shot(page, name, full=True):
    """Streamlit scrolls inside its main panel, so for a full shot make the window as tall as the content."""
    if full:
        h = page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]');"
                          " return m ? m.scrollHeight : document.body.scrollHeight; }")
        page.set_viewport_size({"width": 1400, "height": min(max(900, h + 20), 3200)})
        page.wait_for_timeout(800)
    page.screenshot(path=str(OUT / name))
    page.set_viewport_size({"width": 1400, "height": 900})
    print("saved", name)


def remove_dbs():
    for p in DB.parent.glob("screenshots*.db"):
        for _ in range(10):                       # Windows keeps the file locked briefly after the server stops
            try:
                p.unlink()
                break
            except PermissionError:
                time.sleep(1)


def main(second_pass_only=False):
    OUT.mkdir(parents=True, exist_ok=True)
    remove_dbs()
    env = {**os.environ, "PAYNUDGE_FORCE_DEMO": "true", "PAYNUDGE_DB": str(DB), "PAYNUDGE_TODAY": "2026-12-11"}
    if not second_pass_only:
        first_pass(env)
    second_pass({**env, "PAYNUDGE_DB": str(DB.with_name("screenshots2.db"))})
    remove_dbs()


def first_pass(env):
    server = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "streamlit", "run",
                               "app/streamlit_app.py", "--server.port", str(PORT), "--server.headless", "true"],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(6)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1)
            # The mock links point at port 8501; rewrite them for this server
            page.goto(URL)
            wait_idle(page, 2)
            page.get_by_role("textbox", name="Your name (used to sign messages)").fill("Priya Sharma")
            page.keyboard.press("Enter")
            wait_idle(page)
            shot(page, "shot_01_home.png", full=False)

            def read_sample(name):
                page.goto(URL)
                wait_idle(page)
                page.get_by_role("tab", name="Try a sample invoice").click()
                page.locator("[data-testid='stSelectbox']").click()
                page.get_by_role("option", name=name).click()
                wait_idle(page, 0.5)
                page.get_by_role("button", name="Read this sample").click()
                wait_idle(page, 2)

            read_sample("sample_1_clean_invoice.pdf")
            shot(page, "shot_02_review_clean.png")
            page.get_by_text("I confirm these details").click()
            wait_idle(page)
            page.get_by_role("button", name="Save invoice and create payment link").click()
            wait_idle(page, 2)
            shot(page, "shot_03_link_and_message.png")
            link = page.get_by_role("link", name="Open the payment link ↗").get_attribute("href")

            page.goto(link.replace(":8501", f":{PORT}"))
            wait_idle(page, 1.5)
            shot(page, "shot_04_demo_checkout.png", full=False)
            page.get_by_role("button", name="Simulate a successful payment").click()
            wait_idle(page)

            read_sample("sample_4_totals_dont_add_up.pdf")
            shot(page, "shot_05_totals_mismatch.png")
            read_sample("sample_5_large_amount.png")
            shot(page, "shot_06_large_amount.png")
            read_sample("sample_2_phone_photo.jpg")
            shot(page, "shot_07_phone_photo.png")

            page.goto(f"{URL}/invoices")
            wait_idle(page, 1.5)
            page.get_by_role("button", name="🔄 Refresh payment status").click()
            wait_idle(page, 1.5)
            shot(page, "shot_08_tracker_paid.png")

            # seed demo invoices in a second, empty database to show reminders
            browser.close()
    finally:
        server.terminate()
        server.wait()



def second_pass(env):
    """Empty database -> load 5 demo invoices -> reminders and Q&A."""
    server = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "streamlit", "run",
                               "app/streamlit_app.py", "--server.port", str(PORT), "--server.headless", "true"],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(6)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.goto(f"{URL}/invoices")
            wait_idle(page, 1.5)
            page.get_by_role("textbox", name="Your name (used to sign messages)").fill("Priya Sharma")
            page.keyboard.press("Enter")
            wait_idle(page)
            page.get_by_role("button", name="Load 5 demo invoices").click()
            wait_idle(page, 2)
            page.locator("[data-testid='stExpander'] summary", has_text="DEMO-102").first.click()
            wait_idle(page)
            page.get_by_role("button", name="Draft firm reminder").click()
            wait_idle(page, 1.5)
            shot(page, "shot_09_tracker_reminder.png")
            page.goto(f"{URL}/ask")
            wait_idle(page)
            page.get_by_role("button", name="Who still owes me money?").click()
            wait_idle(page, 1.5)
            shot(page, "shot_10_ask.png", full=False)
            page.goto(f"{URL}/setup")
            wait_idle(page, 1)
            shot(page, "shot_11_setup.png", full=False)
            browser.close()
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    sys.exit(main(second_pass_only="--second-pass-only" in sys.argv))
