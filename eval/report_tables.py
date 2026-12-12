"""Fill the auto-generated tables in docs/eval_report.md from eval/results/*.json.

Every table between <!-- AUTO:name --> and <!-- /AUTO:name --> is rewritten from the result files, so the
numbers in the report always match the latest run.   Run: .venv/Scripts/python eval/report_tables.py
"""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
REPORT = ROOT / "docs" / "eval_report.md"
FIELDS = ["client_name", "client_phone", "client_email", "invoice_number", "invoice_date", "due_date",
          "line_items", "subtotal", "tax", "total"]


import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fmt import pct  # noqa: E402


def load(tag):
    return json.loads((RES / f"{tag}_results.json").read_text(encoding="utf-8"))


def t_fields(ai, base):
    n = ai["summary"]["n_invoices"]
    lines = ["| Field | AI (Gemini) | Rule-based baseline |", "|---|---|---|"]
    for f in FIELDS:
        a, b = ai["summary"]["field_accuracy"][f], base["summary"]["field_accuracy"][f]
        lines.append(f"| {f} | {round(a * n)}/{n} ({pct(a)}) | {round(b * n)}/{n} ({pct(b)}) |")
    lines.append(f"| **All fields (overall)** | **{pct(ai['summary']['overall_field_accuracy'])}** | "
                 f"**{pct(base['summary']['overall_field_accuracy'])}** |")
    lines.append(f"| Invoices with all 10 fields right | {ai['summary']['invoices_all_fields_correct']}/{n} | "
                 f"{base['summary']['invoices_all_fields_correct']}/{n} |")
    return "\n".join(lines)


def t_groups(ai, base):
    lines = ["| Input type | Invoices | AI field accuracy | AI: all fields right | Baseline field accuracy |",
             "|---|---|---|---|---|"]
    for key in ("format:pdf", "format:txt", "format:png", "format:scan", "format:photo",
                "quality:clean", "quality:medium", "quality:low"):
        g, b = ai["summary"]["per_group"].get(key), base["summary"]["per_group"].get(key)
        if g:
            lines.append(f"| {key.replace('format:', 'format = ').replace('quality:', 'quality = ')} | {g['n']} | "
                         f"{pct(g['field_accuracy'])} | {g['all_fields_correct']}/{g['n']} | {pct(b['field_accuracy'])} |")
    return "\n".join(lines)


def t_stop(ai, base):
    lines = ["| | AI (Gemini) + rules | Rule-based reader + rules |", "|---|---|---|"]
    for k, label in (("tp", "Risky invoices stopped (true positives)"), ("fn", "Risky invoices let through (false negatives)"),
                     ("fp", "Clean invoices stopped anyway (false positives)"), ("tn", "Clean invoices let through (true negatives)")):
        lines.append(f"| {label} | {ai['summary']['stop_and_ask'][k]} | {base['summary']['stop_and_ask'][k]} |")
    for k, label in (("precision", "**Precision**"), ("recall", "**Recall**")):
        lines.append(f"| {label} | **{pct(ai['summary']['stop_and_ask'][k])}** | {pct(base['summary']['stop_and_ask'][k])} |")
    sa, sb = ai["summary"]["stop_and_ask"], base["summary"]["stop_and_ask"]
    lines.append(f"| Seeded invoices where the *right* rule fired | {sa['seeded_with_right_rule']}/{sa['seeded_total']} | "
                 f"{sb['seeded_with_right_rule']}/{sb['seeded_total']} |")
    lines.append(f"| False positives where the extraction really was wrong | "
                 f"{sa['false_positives_with_real_extraction_errors']}/{sa['fp']} | "
                 f"{sb['false_positives_with_real_extraction_errors']}/{sb['fp']} |")
    lines.append(f"| LOW_CONFIDENCE warnings raised (all 40) | {sa['low_confidence_fired']} | {sb['low_confidence_fired']} |")
    return "\n".join(lines)


def t_rules(ai):
    lines = ["| Rule | Seeded cases | Caught (TP) | Missed (FN) | Fired on other invoices (FP) |", "|---|---|---|---|---|"]
    for code, r in ai["summary"]["stop_and_ask"]["per_rule"].items():
        lines.append(f"| {code} | {r['tp'] + r['fn']} | {r['tp']} | {r['fn']} | {r['fp']} |")
    return "\n".join(lines)


def t_guard(ai, base):
    ga, gb = ai["summary"]["guardrail"], base["summary"]["guardrail"]
    ca, cb = ai["summary"]["critical_field_errors"], base["summary"]["critical_field_errors"]
    return "\n".join([
        "| | AI (Gemini) + rules | Rule-based reader + rules |", "|---|---|---|",
        f"| Invoices with no warning (link created in one click by the simulated user) | {ga['links_created_without_warnings']} | {gb['links_created_without_warnings']} |",
        f"| **Links created with a wrong amount** | **{ga['wrong_amount_links']}** | **{gb['wrong_amount_links']}** |",
        f"| Invoices with an error in a critical field (number, due date, total, phone, email) | {ca['invoices_with_critical_error']} | {cb['invoices_with_critical_error']} |",
        f"| ...of which PayNudge stopped and asked | {ca['of_which_stopped']} | {cb['of_which_stopped']} |"])


def t_invoices(ai):
    lines = ["| File | Type | Seeded problem | Expected flags | PayNudge flags | Fields right | Wrong fields | AI time (s) |",
             "|---|---|---|---|---|---|---|---|"]
    for r in ai["invoices"]:
        wrong = ", ".join(f for f, ok in r["correct"].items() if not ok) or "-"
        lines.append(f"| {r['file']} | {r['format']} | {r['seeded_problem'] or '-'} | {', '.join(r['expected_flags']) or '-'} | "
                     f"{', '.join(r['predicted_flags']) or '-'} | {r['n_correct']}/10 | {wrong} | {r['latency_s']} |")
    return "\n".join(lines)


def t_time():
    t = json.loads((RES / "time_estimate.json").read_text(encoding="utf-8"))
    def table(steps):
        rows = ["| Step | KLM operators | Seconds |", "|---|---|---|"]
        rows += [f"| {s} | {ops} | {math.floor(sec * 100 + 1e-9) / 100:g} |" for s, ops, sec in steps]
        return "\n".join(rows)
    return (f"**Manual (Razorpay Dashboard + typing on WhatsApp): {t['manual_total_s']} s**\n\n{table(t['manual_steps'])}\n\n"
            f"**PayNudge: {t['paynudge_total_s']} s** (of which your own clicks and checking: {t['paynudge_human_s']} s; "
            f"the rest is waiting for the AI, Razorpay and WhatsApp)\n\n{table(t['paynudge_steps'])}\n\n"
            f"Operator times used: K (keystroke) = {t['operators_s']['K']} s, P (point with mouse) = {t['operators_s']['P']} s, "
            f"BB (click) = {t['operators_s']['BB']} s, H (hand between mouse and keyboard) = {t['operators_s']['H']} s, "
            f"M (think/look up) = {t['operators_s']['M']} s. Average lengths typed, from the 40 test invoices: "
            f"{json.dumps(t['avg_lengths'])}. Estimated saving: **{t['saving_pct']}%**.")


def main():
    ai, base = load("ai"), load("baseline")
    blocks = {"fields": t_fields(ai, base), "groups": t_groups(ai, base), "stop": t_stop(ai, base),
              "rules": t_rules(ai), "guard": t_guard(ai, base), "invoices": t_invoices(ai), "time": t_time(),
              "meta": (f"AI model: `{ai['summary']['extractor']}` (answers saved in eval/results/ai_cache/; scored {ai['summary']['run_at']}); baseline scored "
                       f"{base['summary']['run_at']}; evaluation date fixed at {ai['summary']['eval_today']}; "
                       f"{ai['summary']['n_invoices']} invoices; API errors: {ai['summary']['errors']}; AI time per invoice: "
                       f"median {ai['summary']['latency_s']['median']} s, max {ai['summary']['latency_s']['max']} s.")}
    text = REPORT.read_text(encoding="utf-8")
    for name, content in blocks.items():
        text, n = re.subn(rf"<!-- AUTO:{name} -->.*?<!-- /AUTO:{name} -->",
                          f"<!-- AUTO:{name} -->\n{content}\n<!-- /AUTO:{name} -->", text, flags=re.S)
        if n == 0:
            print("marker not found:", name)
    REPORT.write_text(text, encoding="utf-8")
    print("tables updated in", REPORT)


if __name__ == "__main__":
    main()
