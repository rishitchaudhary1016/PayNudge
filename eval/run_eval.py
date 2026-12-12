"""Evaluate PayNudge on the 40 synthetic invoices.

    .venv/Scripts/python eval/run_eval.py --extractor baseline     # rule-based reader, no key needed
    .venv/Scripts/python eval/run_eval.py --extractor ai           # uses the AI key in .env
    .venv/Scripts/python eval/run_eval.py --extractor ai --model gemini-3.8-flash   # pick another model

AI answers are saved per model in eval/results/ai_cache/, so a run stopped by a rate limit can be
restarted and only the missing invoices are sent to the API again.

What it measures (see docs/eval_report.md):
  1. Field-level extraction accuracy against hand-made ground truth.
  2. Stop-and-ask rules: precision and recall on the 11 seeded problem invoices.
  3. Guardrail: payment links that would be created with a wrong amount if the user
     accepted every invoice that raised no warning (target: zero).
Invoices are processed in a fixed order with a fixed "today" (2026-12-11) so results repeat.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from paynudge import config, db  # noqa: E402
from paynudge.baseline import baseline_extract  # noqa: E402
from paynudge.llm import PROMPT_VERSION, DemoAI, get_ai  # noqa: E402
from paynudge.models import ExtractionResult, InvoiceData  # noqa: E402
from paynudge.money import parse_amount, rupees_to_paise  # noqa: E402
from paynudge.payments import MockRazorpayClient, create_payment_link  # noqa: E402
from paynudge.pipeline import normalize, save_confirmed  # noqa: E402
from paynudge.readers import read_path  # noqa: E402
from paynudge.rules import normalize_invoice_number, run_checks  # noqa: E402

GT_DIR = ROOT / "data" / "ground_truth"
INV_DIR = ROOT / "data" / "invoices"
RESULTS = ROOT / "eval" / "results"
SCORED_FIELDS = ["client_name", "client_phone", "client_email", "invoice_number", "invoice_date",
                 "due_date", "line_items", "subtotal", "tax", "total"]
CRITICAL_FIELDS = ["invoice_number", "due_date", "total", "client_phone", "client_email"]


# ------------------------------------------------------------------ field comparison
def _name(v):
    v = re.sub(r"[^a-z0-9 ]", " ", (v or "").lower())
    v = re.sub(r"\b(mr|mrs|ms|dr|shri|smt)\b", " ", v)
    return " ".join(v.split())


def _phone(v):
    d = re.sub(r"\D", "", v or "")
    return d[-10:] if d else ""


def _paise(v, none_is_zero=False):
    a = parse_amount(v)
    if a is None:
        return 0 if none_is_zero else None
    return rupees_to_paise(a)


def field_correct(field: str, pred: InvoiceData, gt: dict) -> bool:
    p, g = getattr(pred, field), gt[field]
    if field == "client_name":
        return _name(p) == _name(g)
    if field == "client_phone":
        return _phone(p) == _phone(g)
    if field == "client_email":
        return (p or "").strip().lower() == (g or "").strip().lower()
    if field == "invoice_number":
        return normalize_invoice_number(p) == normalize_invoice_number(g)
    if field in ("invoice_date", "due_date"):
        return (p or None) == (g or None)
    if field == "tax":  # "no tax line" and "tax 0" mean the same for the payment amount
        return _paise(p, True) == _paise(g, True)
    if field in ("subtotal", "total"):
        return _paise(p) == _paise(g)
    if field == "line_items":
        pa = sorted(_paise(i.amount) or 0 for i in pred.line_items)
        ga = sorted(_paise(i["amount"]) or 0 for i in g)
        return pa == ga
    raise KeyError(field)


# ------------------------------------------------------------------ main loop
class QuotaExhausted(RuntimeError):
    pass


def _cache_file(label: str) -> Path:
    suffix = "" if PROMPT_VERSION == "v1" else f"_{PROMPT_VERSION}"      # answers to an older prompt are kept apart
    return RESULTS / "ai_cache" / (re.sub(r"[^A-Za-z0-9.-]+", "_", label) + suffix + ".json")


def _extract_with_cache(ai, inp, file: str, cache: dict) -> tuple[ExtractionResult, float, bool]:
    """Return (result, latency, from_cache). Saves every successful AI answer straight away."""
    if file in cache:
        c = cache[file]
        res = ExtractionResult(data=InvoiceData.from_dict(c["data"]), confidence=c["confidence"],
                               uncertain_fields=c["uncertain_fields"], source_kind=inp.kind, method=ai.name,
                               raw_text=inp.text)
        return res, c["latency_s"], True
    t0 = time.perf_counter()
    res = ai.extract(inp)
    for _ in range(2):                            # retry twice on transient API errors (per-minute limits)
        if not res.error:
            break
        if "Daily free-tier limit" in res.error:                 # daily free-tier quota: retrying today will not help
            raise QuotaExhausted(res.error[:300])
        time.sleep(30)
        t0 = time.perf_counter()
        res = ai.extract(inp)
    latency = round(time.perf_counter() - t0, 2)
    if not res.error:
        cache[file] = {"data": res.data.to_dict(), "confidence": res.confidence,
                       "uncertain_fields": res.uncertain_fields, "latency_s": latency}
        path = _cache_file(ai.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    elif "Daily free-tier limit" in res.error:
        raise QuotaExhausted(res.error[:300])
    return res, latency, False


def run(extractor: str, limit: int | None = None, model: str | None = None) -> dict:
    settings = config.load_settings()
    cache: dict = {}
    if extractor == "ai":
        if model:
            settings = replace(settings, gemini_model=model)
        ai = get_ai(settings)
        if isinstance(ai, DemoAI):
            sys.exit("No AI key found in .env - add GEMINI_API_KEY, or use --extractor baseline.")
        label = ai.name
        if _cache_file(label).exists():
            cache = json.loads(_cache_file(label).read_text(encoding="utf-8"))
    else:
        ai, label = None, "rule-based baseline"
    manifest = json.loads((GT_DIR / "manifest.json").read_text(encoding="utf-8"))
    today = date.fromisoformat(manifest["eval_today"])
    entries = manifest["invoices"][:limit] if limit else manifest["invoices"]

    conn = db.connect(":memory:")                 # simulated user: confirms every invoice it reviews
    mock = MockRazorpayClient(conn)
    existing: set[str] = set()                    # invoice numbers already in PayNudge (ground truth)
    rows, raw_outputs = [], {}

    for e in entries:
        gt_rec = json.loads((GT_DIR / e["file"].replace(Path(e["file"]).suffix, ".json")).read_text(encoding="utf-8"))
        gt = gt_rec["fields"]
        inp = read_path(INV_DIR / e["file"])
        if ai is None:
            t0 = time.perf_counter()
            res = baseline_extract(inp)
            latency = round(time.perf_counter() - t0, 2)
        else:
            try:
                res, latency, _ = _extract_with_cache(ai, inp, e["file"], cache)
            except QuotaExhausted as exc:
                sys.exit(f"Stopped at {e['file']}: the AI provider's daily quota is used up. {len(cache)} answers "
                         f"are saved in {_cache_file(label).relative_to(ROOT)}; run again later (or with --model) "
                         f"to finish.\n{exc}")
        res.data, _ = normalize(res.data)
        if ai is not None and not res.error:
            raw_outputs[e["file"]] = {**res.data.to_dict(), "confidence": res.confidence,
                                      "uncertain_fields": res.uncertain_fields}
        checks = run_checks(res.data, today=today, existing_numbers=existing, confidence=res.confidence,
                            uncertain_fields=res.uncertain_fields,
                            source_text=inp.text if inp.kind in ("pdf_text", "text") else "", source_px=inp.pixels)
        existing.add(normalize_invoice_number(gt["invoice_number"]))

        correct = {f: field_correct(f, res.data, gt) for f in SCORED_FIELDS}
        predicted = sorted({c.code for c in checks})
        expected = gt_rec["expected_flags"]

        # Guardrail simulation: an invoice with no warnings could be confirmed in one click.
        link_amount, wrong_amount = None, False
        if not checks and res.data.total:
            inv_id = save_confirmed(conn, res.data, res, checks, set(), e["file"])
            inv = db.get_invoice(conn, inv_id)
            link = create_payment_link(mock, conn, inv, inv["total_paise"])
            link_amount = link["amount"]
            wrong_amount = link_amount != rupees_to_paise(gt["total"])

        rows.append({
            "file": e["file"], "format": e["format"], "quality": e["quality"], "layout": e["layout"],
            "source_kind": inp.kind, "seeded_problem": gt_rec["seeded_problem"],
            "expected_flags": expected, "predicted_flags": predicted,
            "check_messages": [c.message for c in checks],
            "correct": correct, "n_correct": sum(correct.values()),
            "critical_errors": [f for f in CRITICAL_FIELDS if not correct[f]],
            "confidence": res.confidence, "uncertain_fields": res.uncertain_fields,
            "error": res.error, "latency_s": latency,
            "link_created": link_amount is not None, "link_amount_paise": link_amount, "wrong_amount_link": wrong_amount,
            "extracted": res.data.to_dict(), "truth": gt,
        })
        status = "ERR" if res.error else f"{sum(correct.values())}/10"
        print(f"{e['file']:<12} {e['format']:<6} fields {status:<6} expected {expected} predicted {predicted} "
              f"({latency}s)", flush=True)

    summary = summarize(rows)
    summary.update({"extractor": label, "prompt_version": PROMPT_VERSION if ai is not None else None, "eval_today": manifest["eval_today"], "n_invoices": len(rows),
                    "run_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    tag = "ai" if ai is not None else "baseline"
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{tag}_results.json").write_text(json.dumps({"summary": summary, "invoices": rows}, indent=1,
                                                            ensure_ascii=False, default=str), encoding="utf-8")
    with open(RESULTS / f"{tag}_per_invoice.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "format", "quality", "seeded_problem", "expected_flags", "predicted_flags",
                    "fields_correct", "wrong_fields", "confidence", "latency_s", "link_created", "wrong_amount_link"])
        for r in rows:
            w.writerow([r["file"], r["format"], r["quality"], r["seeded_problem"] or "", ";".join(r["expected_flags"]),
                        ";".join(r["predicted_flags"]), r["n_correct"],
                        ";".join(f for f, ok in r["correct"].items() if not ok), r["confidence"], r["latency_s"],
                        r["link_created"], r["wrong_amount_link"]])
    if raw_outputs:
        (RESULTS / "ai_raw_extractions.json").write_text(json.dumps(raw_outputs, indent=1, ensure_ascii=False),
                                                         encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_format"}, indent=1))
    return summary


def _pr(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    return precision, recall


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    field_acc = {f: sum(r["correct"][f] for r in rows) / n for f in SCORED_FIELDS}   # exact, not rounded
    overall = sum(r["n_correct"] for r in rows) / (n * len(SCORED_FIELDS))
    groups = {}
    for key in ("format", "quality"):
        for val in sorted({r[key] for r in rows}):
            sub = [r for r in rows if r[key] == val]
            groups[f"{key}:{val}"] = {"n": len(sub), "field_accuracy":
                sum(r["n_correct"] for r in sub) / (len(sub) * len(SCORED_FIELDS)),
                "all_fields_correct": sum(r["n_correct"] == len(SCORED_FIELDS) for r in sub)}

    # stop-and-ask, invoice level: positive = invoice has a seeded problem
    tp = sum(bool(r["expected_flags"]) and bool(r["predicted_flags"]) for r in rows)
    fp = sum(not r["expected_flags"] and bool(r["predicted_flags"]) for r in rows)
    fn = sum(bool(r["expected_flags"]) and not r["predicted_flags"] for r in rows)
    tn = n - tp - fp - fn
    p, rc = _pr(tp, fp, fn)
    # stricter: the RIGHT rule fired for the seeded problem
    right_rule = sum(bool(r["expected_flags"]) and set(r["expected_flags"]) <= set(r["predicted_flags"]) for r in rows)
    per_rule = {}
    for code in ("MISSING_FIELD", "TOTALS_MISMATCH", "HIGH_AMOUNT", "DUPLICATE", "PAST_DUE"):
        rtp = sum(code in r["expected_flags"] and code in r["predicted_flags"] for r in rows)
        rfp = sum(code not in r["expected_flags"] and code in r["predicted_flags"] for r in rows)
        rfn = sum(code in r["expected_flags"] and code not in r["predicted_flags"] for r in rows)
        pp, rr = _pr(rtp, rfp, rfn)
        per_rule[code] = {"tp": rtp, "fp": rfp, "fn": rfn, "precision": pp, "recall": rr}
    low_conf_fired = sum("LOW_CONFIDENCE" in r["predicted_flags"] for r in rows)
    fp_rows = [r for r in rows if not r["expected_flags"] and r["predicted_flags"]]
    justified_fp = sum(bool(r["critical_errors"]) or r["n_correct"] < len(SCORED_FIELDS) for r in fp_rows)
    crit = [r for r in rows if r["critical_errors"]]
    crit_stopped = sum(bool(r["predicted_flags"]) for r in crit)
    return {
        "field_accuracy": field_acc, "overall_field_accuracy": overall,
        "invoices_all_fields_correct": sum(r["n_correct"] == len(SCORED_FIELDS) for r in rows),
        "per_group": groups,
        "stop_and_ask": {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": rc,
                         "seeded_with_right_rule": right_rule,
                         "seeded_total": sum(bool(r["expected_flags"]) for r in rows),
                         "per_rule": per_rule, "low_confidence_fired": low_conf_fired,
                         "false_positives_with_real_extraction_errors": justified_fp},
        "critical_field_errors": {"invoices_with_critical_error": len(crit), "of_which_stopped": crit_stopped},
        "guardrail": {"links_created_without_warnings": sum(r["link_created"] for r in rows),
                      "wrong_amount_links": sum(r["wrong_amount_link"] for r in rows)},
        "errors": sum(bool(r["error"]) for r in rows),
        "latency_s": {"median": sorted(r["latency_s"] for r in rows)[n // 2], "max": max(r["latency_s"] for r in rows)},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--extractor", choices=["ai", "baseline"], default="ai")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--model", help="override the model named in .env (AI extractor only)")
    args = ap.parse_args()
    run(args.extractor, args.limit, args.model)
