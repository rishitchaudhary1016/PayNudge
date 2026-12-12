"""Run the real AI once on the demo sample invoices and save the answers to data/demo_cache/extractions.json.

Demo mode (no AI key) then shows these saved, genuine AI results for the samples, clearly labelled.
Run with a working AI key in .env:   .venv/Scripts/python scripts/record_demo_cache.py
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from paynudge import config  # noqa: E402
from paynudge.llm import DemoAI, cache_key, get_ai, save_to_cache  # noqa: E402
from paynudge.readers import read_path  # noqa: E402

ai = get_ai(config.load_settings())
if isinstance(ai, DemoAI):
    sys.exit("Needs a working AI key in .env")
for path in sorted((ROOT / "data" / "samples").glob("*")):
    res = ai.extract(read_path(path))
    if res.error:
        print(path.name, "ERROR", res.error)
        continue
    payload = {**res.data.to_dict(), "confidence": res.confidence, "uncertain_fields": res.uncertain_fields}
    save_to_cache(cache_key(path.read_bytes()), payload, f"{ai.name}, recorded {time.strftime('%Y-%m-%d')}")
    print(path.name, "saved", res.latency_s, "s")
