"""Truth file for the 60 real Portuguese receipt photos (Hugging Face Francisco-Cruz/InvoicesReceiptsPT,
Apache-2.0, a random sample with seed 7). Labels are the dataset's own; where PayNudge's answer and the
label disagree, the photo was checked and the correction is recorded in `label_fixes` (see LABEL_FIXES)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PT = ROOT / "data" / "real" / "pt"
SKIP = "__skip__"   # the photo itself can't settle it: the field is left out of the score for that receipt
LABEL_FIXES: dict[str, dict] = {   # checked on the photo wherever PayNudge and the label disagreed
    "20210215_164751": {"tax": 1.49, "why": "label 149 lost the decimal point; photo shows IVA 1,49"},
    "20210215_165304": {"total": 23.62, "why": "photo shows TOTAL (EUR) 23.62; label had 23.68"},
    "20210215_172535": {"invoice_number": "92 A/2019367434", "why": "label had an extra digit"},
    "20210215_172736": {"tax": 4.56, "invoice_number": SKIP,
                        "why": "photo shows IVA 4.56 (label 4.58); a pen mark covers a digit of the number"},
    "20210217_033819": {"tax": 3.20, "why": "two VAT rates, 0.08 + 3.12; label had only one"},
    "20210318_114507": {"invoice_number": None, "why": "card-terminal slip: 00484560 is the terminal ID, not a number"},
    "20210318_172000": {"invoice_number": None, "why": "card-terminal slip: the label's number is the terminal ID"},
    "20210428_184156": {"invoice_number": "FT6173P1T00A9C9007EA965/1513", "why": "label had typos"},
    "20210428_184335": {"invoice_number": "FT6173P1T00A9C9007EA965/3302", "why": "label had a typo (C7 for C9)"},
    "20210508_180901": {"total": 33.00, "why": "photo shows Eur 33,00; the label's 26.83 is the amount before VAT"},
    "20210429_200454": {"tax": SKIP, "why": "two VAT amounts, too faint to confirm"},
    "20210508_204423": {"invoice_number": SKIP, "why": "number is crossed out and unreadable"},
}


def iso(d):
    if not d:
        return None
    m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\s*$", d)
    if m:
        year = m[3] if len(m[3]) == 4 else "20" + m[3]
        return f"{year}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.match(r"^\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\s*$", d)
    return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" if m else None


def num(v):
    v = (v or "").strip().replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


if __name__ == "__main__":
    truth = {}
    for img in sorted((PT / "images").glob("*.jpg")):
        lab = json.loads((PT / "labels" / f"{img.stem}.txt").read_text(encoding="utf-8"))
        fields = {"invoice_number": (lab.get("invoice_number") or "").strip() or None,
                  "invoice_date": iso(lab.get("date")), "total": num(lab.get("total")),
                  "tax": num(lab.get("iva_amount")), "seller": lab.get("company")}
        fixes = LABEL_FIXES.get(img.stem, {})
        for k, v in fixes.items():
            if k != "why":
                fields[k] = v
        truth[img.stem] = {"file": f"images/{img.name}", "fields": fields, "raw_label": lab,
                           "label_fix": fixes.get("why"),
                           "situations": ["NOT_INR", "ALREADY_PAID", "NO_CLIENT_CONTACT", "NO_DUE_DATE"]}
    (PT / "truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False), encoding="utf-8")
    bad_date = [k for k, v in truth.items() if not v["fields"]["invoice_date"]]
    print(len(truth), "receipts; labels without a usable date:", len(bad_date), bad_date[:5])
