"""Print the markdown tables for docs/real_data_report.md from eval/results/real/*.json (before = v1, after = v2).

    .venv/Scripts/python eval/real/report_tables.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from fmt import pct  # noqa: E402

sys.path.insert(0, str(ROOT / "src"))
from paynudge.money import format_inr  # noqa: E402

RES = ROOT / "eval" / "results" / "real"
NAMES = {"india": "19 real Indian invoices", "pt": "60 real Portuguese receipt photos",
         "stress": "12 stress tests (damaged copies of real invoices)"}
OUTCOME = {"link_right_amount": "link, right amount", "link_wrong_amount": "**link, WRONG amount**",
           "link_not_owed": "**link for money not owed**", "stopped": "stopped"}


def load(s, tag):
    p = RES / f"{s}_{tag}_results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def money(p):
    return "-" if p is None else format_inr(p)


def overview():
    print("| Set | Version | Field accuracy | Total read right | Bad links | Stopped | Right links |")
    print("|---|---|---|---|---|---|---|")
    for s in ("india", "pt", "stress"):
        for tag, label in (("v1", "before"), ("v2", "after")):
            r = load(s, tag)
            if not r:
                continue
            m, n = r["summary"], r["summary"]["n"]
            o = m["link_outcomes"]
            print(f"| {NAMES[s]} | {label} | {pct(m['overall_field_accuracy'])} | {m['total_correct']}/{n} | "
                  f"{m['bad_links']}/{n} | {o.get('stopped', 0)} | {o.get('link_right_amount', 0)} |")


def situations():
    rows = {}
    for s in ("india", "pt"):
        for tag in ("v1", "v2"):
            r = load(s, tag)
            if not r:
                continue
            for sit, d in r["summary"]["situations_warned"].items():
                key = (s, sit)
                rows.setdefault(key, {})[tag] = d
    print("| Set | Real-world situation | Documents | Warned before | Warned after |")
    print("|---|---|---|---|---|")
    for (s, sit), d in rows.items():
        n = (d.get("v1") or d.get("v2"))["docs"]
        print(f"| {s} | {sit.replace('_', ' ').lower()} | {n} | {d.get('v1', {}).get('warned', '-')} | "
              f"{d.get('v2', {}).get('warned', '-')} |")


def per_doc(s):
    v1, v2 = load(s, "v1"), load(s, "v2")
    if not v1:
        return
    after = {d["id"]: d for d in (v2 or {}).get("docs", [])}
    print(f"| Doc | Situations | Before: checks | Before: outcome | After: checks | After: outcome | Owed |")
    print("|---|---|---|---|---|---|---|")
    for d in v1["docs"]:
        a = after.get(d["id"], {})
        sits = ", ".join(x.replace("_", " ").lower() for x in d["situations"]) or (d.get("change") or "")
        print(f"| {d['id']} | {sits} | {', '.join(d['checks']) or '-'} | {OUTCOME[d['link_outcome']]} "
              f"{money(d['link_paise']) if d['link_paise'] else ''} | {', '.join(a.get('checks', [])) or '-'} | "
              f"{OUTCOME.get(a.get('link_outcome'), '-')} {money(a.get('link_paise')) if a.get('link_paise') else ''} | "
              f"{money(d['owed_paise']) if d['owed_paise'] else 'nothing'} |")


def fields():
    print("| Set | Field | Before | After |")
    print("|---|---|---|---|")
    for s in ("india", "pt", "stress"):
        v1, v2 = load(s, "v1"), load(s, "v2")
        if not v1:
            continue
        for f, a in v1["summary"]["field_accuracy"].items():
            b = v2["summary"]["field_accuracy"][f] if v2 else None
            print(f"| {s} | {f} | {pct(a)} | {pct(b) if b is not None else '-'} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for title, fn in (("Overview", overview), ("Situations", situations), ("Fields", fields)):
        print(f"\n### {title}\n")
        fn()
    for s in ("india", "stress"):
        print(f"\n### Per document: {s}\n")
        per_doc(s)
