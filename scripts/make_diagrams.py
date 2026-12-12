"""Draw the explanatory diagrams in docs/images/ (flow of one invoice, code architecture)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IMG = ROOT / "docs" / "images"
INK, INK2 = "#191919", "#666666"
KIND = {  # fill, edge  (categorical slots: blue = AI, orange = Razorpay, aqua = you; grey = plain rules)
    "ai": ("#dbeafc", "#257de0"), "rules": ("#efefef", "#8a8a8a"),
    "razorpay": ("#fde3d6", "#f47230"), "you": ("#d3f3eb", "#00a888"),
}
plt.rcParams.update({"font.family": "Arial"})


def box(ax, x, y, w, h, title, sub, kind):
    fill, edge = KIND[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fill, ec=edge, lw=1.6))
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=10.5, color=INK, fontweight="bold")
    ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=8, color=INK2, linespacing=1.2)


def arrow(ax, a, b):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, color="#555555", lw=1.3))


def legend(ax, x, y):
    for i, (k, label) in enumerate((("ai", "AI (LLM)"), ("rules", "Plain rules / code"),
                                     ("razorpay", "Razorpay API"), ("you", "You (human)"))):
        fill, edge = KIND[k]
        ax.add_patch(FancyBboxPatch((x + i * 2.6, y), 0.35, 0.3, boxstyle="round,pad=0.01", fc=fill, ec=edge, lw=1.4))
        ax.text(x + i * 2.6 + 0.5, y + 0.15, label, va="center", fontsize=9, color=INK)


def flow():
    fig, ax = plt.subplots(figsize=(11, 7.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 7.6)
    ax.axis("off")
    W, H = 2.3, 1.0
    rows = [
        [("1. Upload", "PDF, photo or\npasted text", "you"), ("2. Read the file", "pdfplumber for text PDFs;\nimage for photos/scans", "rules"),
         ("3. Extract fields", "Gemini returns\nJSON (vision for images)", "ai"), ("4. Clean up", "dates -> ISO, Net 15 ->\ndue date, amounts", "rules")],
        [("8. Confirm", "you fix fields and tick\n'create link for ₹X'", "you"), ("7. Review screen", "fields next to the\noriginal invoice", "you"),
         ("6. Stop and ask?", "block: missing / totals\nconfirm: >₹50k, duplicate,\npast due, low confidence", "rules"), ("5. Safety checks", "totals add up? required\nfields? grounding check", "rules")],
        [("9. Payment link", "Razorpay test mode,\namount in paise,\nre-checked after", "razorpay"), ("10. Draft message", "polite request,\nEnglish / Hinglish", "ai"),
         ("11. Message check", "exact link + amount,\nelse template", "rules"), ("12. You send it", "wa.me opens WhatsApp;\nyou press Send", "you")],
        [("16. You send it", "WhatsApp, as before", "you"), ("15. Draft reminder", "AI writes in the tone\nthe schedule chose", "ai"),
         ("14. Reminder stage", "due date: friendly\n+3 days: gentle\n+7 days: firm", "rules"), ("13. Status check", "Refresh asks Razorpay:\ncreated / paid / expired", "razorpay")],
    ]
    xs = [0.3, 3.0, 5.7, 8.4]
    ys = [6.0, 4.4, 2.8, 1.2]
    for r, (row, y) in enumerate(zip(rows, ys)):
        for c, (t, s, k) in enumerate(row):
            box(ax, xs[c], y, W, H, t, s, k)
        for c in range(3):  # arrows along the row (snake: left->right on even rows, right->left on odd)
            if r % 2 == 0:
                arrow(ax, (xs[c] + W, y + H / 2), (xs[c + 1], y + H / 2))
            else:
                arrow(ax, (xs[c + 1], y + H / 2), (xs[c] + W, y + H / 2))
        if r < 3:
            col = 3 if r % 2 == 0 else 0
            arrow(ax, (xs[col] + W / 2, y), (xs[col] + W / 2, ys[r + 1] + H))
    ax.text(0.3, 7.35, "What happens to one invoice in PayNudge", fontsize=14, fontweight="bold", color=INK)
    legend(ax, 0.3, 0.35)
    fig.savefig(IMG / "diagram_invoice_flow.png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def architecture():
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    ax.text(0.3, 5.9, "How the code is organised", fontsize=14, fontweight="bold", color=INK)
    box(ax, 0.3, 4.4, 10.4, 1.0, "app/  (Streamlit user interface)",
        "streamlit_app.py · views/new_invoice.py · views/invoices.py · views/ask.py · views/setup.py · views/demo_checkout.py", "you")
    mods = [("readers.py", "file -> text\nor image", "rules"), ("pipeline.py", "glues the\nsteps", "rules"),
            ("rules.py", "stop-and-ask\nchecks", "rules"), ("money.py · dates.py", "paise, ₹ format,\ndue dates", "rules"),
            ("llm.py", "Gemini /\ndemo stand-in", "ai"), ("messages.py · qa.py", "drafts, checks, wa.me,\nquestions", "ai"),
            ("payments.py", "Razorpay test /\nmock client", "razorpay"), ("db.py · reminders.py", "storage,\nschedule", "rules")]
    for i, (t, s, k) in enumerate(mods):
        x = 0.3 + (i % 4) * 2.65
        y = 2.95 - (i // 4) * 1.25
        box(ax, x, y, 2.4, 1.0, t, s, k)
    ax.text(0.3, 4.12, "src/paynudge/  (the logic - no user interface code)", fontsize=9, color=INK2)
    ext = [("Gemini API", "AI provider (internet)", "ai"), ("Razorpay API", "Payment Links, test mode", "razorpay"),
           ("SQLite file", "data/paynudge.db", "rules")]
    for i, (t, s, k) in enumerate(ext):
        box(ax, 0.3 + i * 3.55, 0.2, 3.2, 0.95, t, s, k)
    arrow(ax, (5.5, 4.4), (5.5, 3.98))
    arrow(ax, (1.5, 1.7), (1.5, 1.17))
    arrow(ax, (6.8, 1.7), (6.2, 1.17))
    arrow(ax, (9.45, 1.7), (9.45, 1.17))
    fig.savefig(IMG / "diagram_architecture.png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    IMG.mkdir(parents=True, exist_ok=True)
    flow()
    architecture()
    print("diagrams written")
