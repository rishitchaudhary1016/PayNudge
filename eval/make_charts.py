"""Draw the evaluation charts into docs/images/ from eval/results/*.json.  Run after run_eval.py."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from fmt import pct  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
IMG = ROOT / "docs" / "images"
AI_C, BASE_C = "#257de0", "#f47230"          # validated categorical slots 1 and 2
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Arial", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 150})

FIELD_LABELS = {"client_name": "Client name", "client_phone": "Client phone", "client_email": "Client email",
                "invoice_number": "Invoice number", "invoice_date": "Invoice date", "due_date": "Due date",
                "line_items": "Line items", "subtotal": "Subtotal", "tax": "Tax", "total": "Total"}
FORMAT_LABELS = {"pdf": "Text PDF (14)", "txt": "Pasted text (6)", "png": "Clean image (8)",
                 "scan": "Scanned PDF (4)", "photo": "Phone photo (8)"}


def load(tag):
    p = RES / f"{tag}_results.json"
    return json.loads(p.read_text(encoding="utf-8"))["summary"] if p.exists() else None


def finish(fig, ax, name, title, note):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=26, fontweight="bold")
    fig.text(0.01, 0.01, note, fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(IMG / name, facecolor="white")
    plt.close(fig)


def bars_pair(ax, labels, ai_vals, base_vals):
    y = range(len(labels))
    h = 0.38
    ax.barh([i - h / 2 - 0.01 for i in y], ai_vals, height=h, color=AI_C, label="AI (Gemini)")
    ax.barh([i + h / 2 + 0.01 for i in y], base_vals, height=h, color=BASE_C, label="Rule-based baseline")
    for i, v in zip(y, ai_vals):          # one decimal: never round 97.5% up to "98%"
        ax.text(v + 1, i - h / 2 - 0.01, pct(v / 100), va="center", fontsize=7.5, color=INK)
    for i, v in zip(y, base_vals):
        ax.text(v + 1, i + h / 2 + 0.01, pct(v / 100), va="center", fontsize=7.5, color=INK2)
    ax.set_yticks(list(y), labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=8, borderaxespad=0.2)


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    ai, base = load("ai"), load("baseline")
    fields = list(FIELD_LABELS)
    fig, ax = plt.subplots(figsize=(7, 4.6))
    bars_pair(ax, [FIELD_LABELS[f] for f in fields], [100 * ai["field_accuracy"][f] for f in fields],
              [100 * base["field_accuracy"][f] for f in fields])
    finish(fig, ax, "chart_field_accuracy.png", "Share of the 40 test invoices with each field read correctly",
           "40 synthetic invoices; the generator script also writes the correct answers.")

    fmts = list(FORMAT_LABELS)
    fig, ax = plt.subplots(figsize=(7, 3.4))
    bars_pair(ax, [FORMAT_LABELS[f] for f in fmts],
              [100 * ai["per_group"][f"format:{f}"]["field_accuracy"] for f in fmts],
              [100 * base["per_group"][f"format:{f}"]["field_accuracy"] for f in fmts])
    finish(fig, ax, "chart_accuracy_by_format.png", "Field accuracy by type of input (number of invoices)",
           "Field accuracy = correct fields / (10 fields x invoices of that type). The rule-based reader cannot read images at all.")

    # confusion matrices for stop-and-ask
    fig, axes = plt.subplots(1, 2, figsize=(7, 3.2))
    for ax, s, name in ((axes[0], ai, "AI (Gemini) + rules"), (axes[1], base, "Rule-based reader + rules")):
        sa = s["stop_and_ask"]
        cells = [[sa["tp"], sa["fn"]], [sa["fp"], sa["tn"]]]
        vmax = max(max(r) for r in cells)
        for i in range(2):
            for j in range(2):
                v = cells[i][j]
                shade = 0.12 + 0.75 * v / vmax if vmax else 0.1
                ax.add_patch(plt.Rectangle((j + 0.02, 1 - i + 0.02), 0.96, 0.96, color=AI_C, alpha=shade, lw=0))
                ax.text(j + 0.5, 1.5 - i, str(v), ha="center", va="center", fontsize=16,
                        color="white" if shade > 0.55 else INK, fontweight="bold")
        ax.set_xlim(0, 2)
        ax.set_ylim(0, 2)
        ax.set_xticks([0.5, 1.5], ["Stopped & asked", "Let through"])
        ax.set_yticks([1.5, 0.5], ["Seeded problem\n(11)", "Clean invoice\n(29)"])
        ax.tick_params(length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
        p, r = sa["precision"], sa["recall"]
        ax.set_title(f"{name}\nprecision {pct(p)} · recall {pct(r)}", fontsize=9, color=INK)
    fig.suptitle("Did PayNudge stop and ask on the 11 risky invoices?", x=0.01, ha="left", fontsize=12,
                 fontweight="bold", color=INK)
    fig.text(0.01, 0.01, "Top-left = risky invoice correctly stopped. Bottom-left = clean invoice stopped anyway (false alarm).",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    fig.savefig(IMG / "chart_stop_and_ask.png", facecolor="white")
    plt.close(fig)

    t = json.loads((RES / "time_estimate.json").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(7, 2.4))
    vals = [t["manual_total_s"], t["paynudge_total_s"]]
    ax.barh([0, 1], vals, height=0.5, color=[BASE_C, AI_C])
    for i, v in enumerate(vals):
        ax.text(v + 2, i, f"{v:g} s", va="center", fontsize=9, color=INK)
    ax.set_yticks([0, 1], ["Manual: Razorpay Dashboard\n+ typing on WhatsApp", "PayNudge"])
    ax.invert_yaxis()
    ax.set_xlim(0, max(vals) * 1.2)
    ax.set_xlabel("seconds per invoice (estimate)")
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    finish(fig, ax, "chart_time_to_link.png", "Estimated time from invoice to payment link sent",
           f"Keystroke-Level Model estimate, not timed with real users. PayNudge includes the measured median AI time ({t['ai_latency_median_s']} s).")
    print("charts written to", IMG)


if __name__ == "__main__":
    main()
