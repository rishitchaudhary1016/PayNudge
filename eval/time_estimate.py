"""Time from "invoice in hand" to "payment link sent on WhatsApp": manual vs PayNudge.

METHOD (stated honestly): no real users were timed. Both flows are estimated with the
Keystroke-Level Model (KLM; Card, Moran & Newell, 1980), a standard HCI method that adds up
average times for each physical and mental step. Typing lengths come from the averages of
the 40 test invoices. The only MEASURED number is PayNudge's AI extraction time, taken from
the evaluation run (eval/results/ai_results.json). Steps of the manual flow follow Razorpay's
documented Dashboard form (Payment Links -> Create Payment Link: amount, description,
customer phone/email, reference id). See docs/eval_report.md for limitations.
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
K, P, BB, H, M = 0.28, 1.1, 0.2, 0.4, 1.35   # keystroke, point, click, home hands, think (seconds)
WAIT_RAZORPAY_S = 2.0                         # assumed page/API response when creating a link
WAIT_WHATSAPP_S = 2.0                         # assumed time for WhatsApp to open the chat


def cut2(x: float) -> float:
    """Two decimals, cut not rounded, so a reported number is never rounded up."""
    return math.floor(x * 100 + 1e-9) / 100


def avg_lengths() -> dict:
    gts = [json.loads(p.read_text(encoding="utf-8"))["fields"]
           for p in sorted((ROOT / "data" / "ground_truth").glob("inv_*.json"))]
    def mean_len(f):
        vals = [len(str(g[f])) for g in gts if g[f]]
        return round(statistics.mean(vals))
    return {"amount": round(statistics.mean(len(str(int(g["total"]))) for g in gts)),
            "invoice_number": mean_len("invoice_number"), "client_email": mean_len("client_email"),
            "client_name": mean_len("client_name"), "phone": 10}


def type_field(chars: int) -> list[tuple[str, float]]:
    return [("look up value on invoice (M)", M), ("click field (P+BB)", P + BB), ("hands to keyboard (H)", H),
            (f"type {chars} characters (K x {chars})", K * chars), ("hands to mouse (H)", H)]


def manual_steps(L: dict, message_chars: int = 160) -> list[tuple[str, str, float]]:
    s = []
    s += [("Open Payment Links page", "M+P+BB", M + P + BB), ("Click + Create Payment Link", "P+BB", P + BB)]
    for label, n in (("Amount", L["amount"]), ("Payment for (description)", 8 + L["invoice_number"]),
                     ("Customer phone", L["phone"]), ("Customer email", L["client_email"]),
                     ("Reference id", L["invoice_number"])):
        s.append((f"Copy {label} from invoice", f"M+P+BB+H+{n}K+H", sum(t for _, t in type_field(n))))
    s += [("Re-check amount and details", "M", M), ("Click Create, wait", "P+BB+R", P + BB + WAIT_RAZORPAY_S),
          ("Copy the link", "P+BB", P + BB),
          ("Open WhatsApp, search client", f"M+P+BB+H+{L['client_name']}K+H", M + P + BB + H + K * L["client_name"] + H),
          ("Open the chat", "P+BB", P + BB),
          ("Think what to write (awkward!)", "M+M", 2 * M),
          (f"Type a polite message (~{message_chars} chars) and paste link", f"H+{message_chars}K+2K",
           H + K * message_chars + 2 * K),
          ("Press Send", "K", K)]
    return s


def paynudge_steps(ai_latency_s: float) -> list[tuple[str, str, float]]:
    return [("Click Browse, find file, open", "M+3x(P+BB)", M + 3 * (P + BB)),
            ("Click Read this invoice", "P+BB", P + BB),
            ("AI reads the invoice (measured median)", "R", ai_latency_s),
            ("Check 10 fields against the preview", "10M", 10 * M),
            ("Tick confirm, click Create", "2x(P+BB)", 2 * (P + BB)),
            ("Razorpay creates link, wait", "R", WAIT_RAZORPAY_S),
            ("Click Open WhatsApp", "P+BB", P + BB), ("WhatsApp opens with message", "R", WAIT_WHATSAPP_S),
            ("Read message, press Send", "M+P+BB", M + P + BB)]


def main():
    res = json.loads((ROOT / "eval" / "results" / "ai_results.json").read_text(encoding="utf-8"))
    latency = res["summary"]["latency_s"]["median"]
    L = avg_lengths()
    manual, pn = manual_steps(L), paynudge_steps(latency)
    out = {"method": "Keystroke-Level Model estimate; not measured with users",
           "operators_s": {"K": K, "P": P, "BB": BB, "H": H, "M": M},
           "avg_lengths": L, "ai_latency_median_s": latency,
           "manual_total_s": cut2(sum(t for *_, t in manual)),
           "paynudge_total_s": cut2(sum(t for *_, t in pn)),
           "manual_steps": manual, "paynudge_steps": pn}
    out["paynudge_human_s"] = cut2(sum(t for *_, t in pn) - latency - WAIT_RAZORPAY_S - WAIT_WHATSAPP_S)
    out["saving_pct"] = cut2(100 * (1 - sum(t for *_, t in pn) / sum(t for *_, t in manual)))
    (ROOT / "eval" / "results" / "time_estimate.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if not k.endswith("steps")}, indent=1))


if __name__ == "__main__":
    main()
