"""Run the three supplied sample bills and write measured Gemini API metrics."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from extractor import extract_bill, usd_cost_to_eur

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
USD_TO_EUR = float(os.getenv("USD_TO_EUR", "0.92"))
INPUT_RATE = float(os.getenv("INPUT_PRICE_PER_MILLION", "0.30"))
OUTPUT_RATE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "2.50"))
SAMPLES = [
    ("bill_1_dei", "logariasmos_1.pdf"),
    ("bill_2_nrg", "logariasmos_2.pdf"),
    ("bill_3_protergia", "logariasmos_3.pdf"),
]

if not os.getenv("GEMINI_API_KEY"):
    raise SystemExit("Δεν βρέθηκε GEMINI_API_KEY στο .env")

for output_name, filename in SAMPLES:
    path = ROOT / "samples" / filename
    result = extract_bill(path.read_bytes(), filename, MODEL)
    report = {
        "file": filename,
        "provider": result["data"].get("provider"),
        "model": MODEL,
        "response_time_seconds": result["response_time_seconds"],
        "input_tokens": result["usage"]["input_tokens"],
        "output_tokens": result["usage"]["output_tokens"],
        "free_tier_actual_cost_usd": result["cost_usd"],
        "free_tier_actual_cost_eur": 0.0,
        "paid_tier_equivalent_cost_usd": result["paid_tier_equivalent_cost_usd"],
        "paid_tier_equivalent_cost_eur": usd_cost_to_eur(result["paid_tier_equivalent_cost_usd"], USD_TO_EUR),
        "paid_tier_rates_usd_per_million_tokens": {
    "input": INPUT_RATE,
    "output": OUTPUT_RATE
},
        "usd_to_eur_assumption": USD_TO_EUR,
        "extracted_fields": result["data"],
        "response_id": result["response_id"],
        "metrics_status": "measured_from_live_api_call",
        "pricing_note": result["pricing_note"],
    }
    out = ROOT / "results" / f"{output_name}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {out.relative_to(ROOT)}")
