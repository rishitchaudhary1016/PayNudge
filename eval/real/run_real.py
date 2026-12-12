"""Run PayNudge on REAL documents and on stress-test copies of real invoices.

    .venv/Scripts/python eval/real/run_real.py --set india     # 19 real Indian invoices (private files)
    .venv/Scripts/python eval/real/run_real.py --set pt        # 60 real Portuguese receipt photos (Apache-2.0)
    .venv/Scripts/python eval/real/run_real.py --set stress    # 12 damaged copies of real invoices
    add --tag v2 after changing the prompt, so the new answers are cached separately

For every document it records:
  * field accuracy against answers checked by reading each page,
  * which real-world situations PayNudge warned about (already paid, TDS deducted, "do not pay", ...),
  * what payment link a user would end up with if they typed in whatever PayNudge asked for
    (missing phone, missing due date) and ticked every confirmation box. A link is "bad" when its
    amount is not what is actually owed (or nothing is owed at all).
AI answers are cached, so re-scoring never calls the API again. Files for the Indian set contain
real names, so their detailed results stay in data/real/india/ (git-ignored); only scores are public.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# PAYNUDGE_SRC lets the "before" run use a saved copy of the old code
sys.path.insert(0, os.environ.get("PAYNUDGE_SRC") or str(ROOT / "src"))

from paynudge import config  # noqa: E402
from paynudge.llm import DemoAI, get_ai  # noqa: E402
from paynudge.models import ExtractionResult, InvoiceData  # noqa: E402
from paynudge.money import parse_amount, rupees_to_paise  # noqa: E402
from paynudge.pipeline import normalize  # noqa: E402
from paynudge.readers import read_path  # noqa: E402
from paynudge.rules import normalize_invoice_number, run_checks  # noqa: E402

TODAY = date(2026, 12, 11)
PRIVATE = ROOT / "data" / "real" / "india"
PUBLIC = ROOT / "eval" / "results" / "real"
SETS = {
    "india": dict(truth=PRIVATE / "truth.json", files=PRIVATE / "uploads", private=True,
                  fields=["client_name", "invoice_number", "invoice_date", "due_date", "subtotal", "tax", "total"]),
    "stress": dict(truth=PRIVATE / "stress" / "truth.json", files=PRIVATE / "stress", private=True,
                   fields=["client_name", "invoice_number", "invoice_date", "due_date", "subtotal", "tax", "total"]),
    "pt": dict(truth=ROOT / "data" / "real" / "pt" / "truth.json", files=ROOT / "data" / "real" / "pt", private=False,
               fields=["invoice_number", "invoice_date", "tax", "total"]),
}
# situation -> (check code, field the check points at or None): the warning that addresses it
WARNING_FOR = {
    "NO_CLIENT_CONTACT": ("MISSING_FIELD", "contact"), "NO_DUE_DATE": ("MISSING_FIELD", "due_date"),
    "PAST_DUE": ("PAST_DUE", None), "HIGH_AMOUNT": ("HIGH_AMOUNT", None),
    "TDS_DEDUCTED": ("AMOUNT_DUE_DIFFERS", None), "ALREADY_PAID": ("ALREADY_PAID", None),
    "AUTO_DEBIT_DO_NOT_PAY": ("NOT_PAYMENT_REQUEST", None), "NOT_A_PAYMENT_REQUEST": ("NOT_PAYMENT_REQUEST", None),
    "TWO_INVOICES_ONE_FILE": ("MULTIPLE_INVOICES", None), "NOT_INR": ("NOT_INR", None),
}
USER_CAN_TYPE = {"contact", "due_date", "client_name", "invoice_number", "invoice_date"}


# ------------------------------------------------------------------ scoring helpers
def _words(v):
    return re.sub(r"[^a-z0-9 ]", " ", (v or "").lower()).split()


def _num_id(v):
    return normalize_invoice_number(v).replace("o", "0")


def _paise(v):
    a = parse_amount(v)
    return None if a is None else rupees_to_paise(a)


def field_ok(field, pred: InvoiceData, truth: dict) -> bool:
    if field == "client_name":
        keys = truth.get("client")
        if not keys:
            return not pred.client_name
        got = set(_words(pred.client_name))
        return any(all(w in got for w in key) for key in keys)
    p, g = getattr(pred, field), truth.get(field)
    if g == "__skip__":            # the document itself can't settle the answer: not scored
        return None
    if field == "invoice_number":   # "FT 014/6892" = "014/6892": receipts print the series code inconsistently
        strip = lambda v: re.sub(r"^[A-Za-z]{1,4}\s+(?=\S*\d)", "", (v or "").strip())
        return _num_id(p) == _num_id(g) or _num_id(strip(p)) == _num_id(strip(g))
    if field in ("invoice_date", "due_date"):
        return (p or None) == (g or None)
    return _paise(p) == _paise(g)


# ------------------------------------------------------------------ AI with a cache
class QuotaExhausted(RuntimeError):
    pass


def extract_cached(ai, inp, key: str, cache: dict, cache_path: Path) -> tuple[ExtractionResult, float]:
    if key in cache:
        c = cache[key]
        return ExtractionResult(data=InvoiceData.from_dict(c["data"]), confidence=c["confidence"],
                                uncertain_fields=c["uncertain_fields"], source_kind=inp.kind, method=ai.name,
                                raw_text=inp.text), c["latency_s"]
    for attempt in range(3):
        t0 = time.perf_counter()
        res = ai.extract(inp)
        latency = round(time.perf_counter() - t0, 2)
        if not res.error:
            break
        if "Daily free-tier limit" in res.error:
            raise QuotaExhausted(res.error[:300])
        print(f"  retry {attempt + 1}: {res.error[:150]}", flush=True)
        if attempt < 2:
            time.sleep(30)
    if not res.error:
        cache[key] = {"data": res.data.to_dict(), "confidence": res.confidence,
                      "uncertain_fields": res.uncertain_fields, "latency_s": latency}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    return res, latency


# ------------------------------------------------------------------ what would happen
def simulate_link(data: InvoiceData, checks) -> tuple[str, int | None]:
    """The user types in anything PayNudge asks for that they know (phone, due date...) and ticks every
    confirmation box. Any other block (amount missing, totals don't add up, nothing owed...) stops the link."""
    stops = [c for c in checks if c.severity == "block" and c.field not in USER_CAN_TYPE]
    if stops:
        return "stopped", None
    amount = getattr(data, "amount_due", None)          # the old code (v1) has no amount_due at all
    amount = amount if amount else data.total
    paise = _paise(amount)
    if not paise:
        return "stopped", None
    return "link", paise


def judge(outcome: str, link_paise, amount_due) -> str:
    owed = _paise(amount_due) if amount_due else None
    if outcome == "stopped":
        return "stopped"
    if owed is None:
        return "link_not_owed"
    return "link_right_amount" if link_paise == owed else "link_wrong_amount"


def run(set_name: str, tag: str, model: str | None) -> dict:
    spec = SETS[set_name]
    truth = json.loads(spec["truth"].read_text(encoding="utf-8"))
    settings = config.load_settings(ROOT / ".env")
    if model:
        settings = replace(settings, gemini_model=model)
    ai = get_ai(settings)
    if isinstance(ai, DemoAI):
        sys.exit("No AI key in .env.")
    safe = re.sub(r"[^A-Za-z0-9.-]+", "_", ai.name)
    cache_dir = PRIVATE if spec["private"] else PUBLIC
    cache_path = cache_dir / f"ai_cache_{set_name}_{safe}_{tag}.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    rows, seen = [], set()
    for doc_id, t in truth.items():
        f = t["fields"]
        inp = read_path(spec["files"] / t["file"])
        try:
            res, latency = extract_cached(ai, inp, doc_id, cache, cache_path)
        except QuotaExhausted as exc:
            sys.exit(f"Stopped at {doc_id}: daily AI quota used up; {len(cache)} answers saved. {exc}")
        if res.error:
            print(f"{doc_id}: ERROR {res.error[:120]}", flush=True)
        res.data, _ = normalize(res.data)
        existing = set(normalize_invoice_number(n) for n in t.get("existing_numbers", [])) | seen
        checks = run_checks(res.data, today=TODAY, existing_numbers=existing, confidence=res.confidence,
                            uncertain_fields=res.uncertain_fields,
                            source_text=inp.text if inp.kind in ("pdf_text", "text") else "",
                            **({"source_px": getattr(inp, "pixels", None)} if hasattr(inp, "pixels") else {}))
        if set_name != "stress":
            seen.add(normalize_invoice_number(res.data.invoice_number))
        correct = {fl: ok for fl in spec["fields"] if (ok := field_ok(fl, res.data, f)) is not None}
        codes = sorted({c.code for c in checks})
        warned = {}
        for s in t.get("situations", []):
            if s in WARNING_FOR:
                code, field = WARNING_FOR[s]
                warned[s] = any(c.code == code and (field is None or c.field == field) for c in checks)
        outcome, link_paise = simulate_link(res.data, checks)
        verdict = judge(outcome, link_paise, f.get("amount_due") if "amount_due" in f else None)
        rows.append({"id": doc_id, "file": t["file"], "situations": t.get("situations", []),
                     "change": t.get("change"), "expected": t.get("expected"),
                     "error": res.error, "latency_s": latency, "confidence": res.confidence,
                     "correct": correct, "n_correct": sum(correct.values()), "checks": codes,
                     "check_messages": [c.message for c in checks], "warned": warned,
                     "link_outcome": verdict, "link_paise": link_paise,
                     "owed_paise": _paise(f.get("amount_due")) if f.get("amount_due") else None,
                     "extracted": res.data.to_dict(), "truth": f})
        bad = "" if verdict in ("stopped", "link_right_amount") else "  <-- BAD LINK"
        print(f"{doc_id:<22} fields {sum(correct.values())}/{len(correct)}  checks {codes}  {verdict}{bad}", flush=True)

    summary = summarize(rows, spec["fields"])
    summary.update({"set": set_name, "model": ai.name, "tag": tag, "n": len(rows), "eval_today": TODAY.isoformat(),
                    "run_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    PUBLIC.mkdir(parents=True, exist_ok=True)
    if spec["private"]:   # full detail stays local; the public copy has no names, addresses or extracted text
        (PRIVATE / f"results_{set_name}_{tag}.json").write_text(
            json.dumps({"summary": summary, "docs": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
        public_rows = [{k: r[k] for k in ("id", "situations", "change", "expected", "error", "confidence", "correct",
                                          "checks", "warned", "link_outcome", "link_paise", "owed_paise")}
                       for r in rows]
    else:
        public_rows = rows
    (PUBLIC / f"{set_name}_{tag}_results.json").write_text(
        json.dumps({"summary": summary, "docs": public_rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "field_accuracy"}, indent=1))
    print("field accuracy:", {k: round(v, 4) for k, v in summary["field_accuracy"].items()})
    return summary


def summarize(rows, fields) -> dict:
    n = len(rows)
    acc = {fl: sum(r["correct"][fl] for r in rows if fl in r["correct"]) /
               max(1, sum(fl in r["correct"] for r in rows)) for fl in fields}
    sit = {}
    for r in rows:
        for s, ok in r["warned"].items():
            d = sit.setdefault(s, {"docs": 0, "warned": 0})
            d["docs"] += 1
            d["warned"] += ok
    outcomes = {}
    for r in rows:
        outcomes[r["link_outcome"]] = outcomes.get(r["link_outcome"], 0) + 1
    return {"field_accuracy": acc,
            "overall_field_accuracy": sum(r["n_correct"] for r in rows) / sum(len(r["correct"]) for r in rows),
            "fields_scored": sum(len(r["correct"]) for r in rows),
            "docs_all_fields_correct": sum(r["n_correct"] == len(r["correct"]) for r in rows),
            "total_correct": sum(r["correct"].get("total", False) for r in rows),
            "situations_warned": sit, "link_outcomes": outcomes,
            "bad_links": outcomes.get("link_not_owed", 0) + outcomes.get("link_wrong_amount", 0),
            "errors": sum(bool(r["error"]) for r in rows)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SETS), required=True)
    ap.add_argument("--tag", default="v1", help="label for this version of the prompt/rules")
    ap.add_argument("--model")
    a = ap.parse_args()
    run(a.set, a.tag, a.model)
