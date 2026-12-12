"""PayNudge: AI-assisted payment collection for Indian freelancers (prototype).

Package layout (each module is small and does one job):
    config      - reads settings and keys from .env, decides demo vs test mode
    money       - rupees <-> paise conversion and Indian number formatting (rules, not AI)
    dates       - date parsing and due-date maths (rules, not AI)
    models      - the data shapes (invoice, line item, extraction result)
    rules       - the "stop and ask" safety checks (rules, not AI)
    reminders   - the reminder schedule: due date, +3 days, +7 days (rules, not AI)
    readers     - turns an uploaded file into text or an image for the AI
    llm         - talks to Gemini (AI) and the demo stand-in
    baseline    - a simple regex reader used in demo mode and as an evaluation baseline
    messages    - payment request / reminder text and WhatsApp links
    payments    - Razorpay Payment Links (real test mode or a mock for demo mode)
    db          - SQLite storage
    qa          - answers simple questions about your invoices
    pipeline    - glues the steps together
"""

__version__ = "1.0.0"
