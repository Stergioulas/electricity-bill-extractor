"""Run the supplied sample bills and refresh measured JSON, CSV and summary reports."""
import csv
import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from extractor import extract_bill, usd_cost_to_eur

ROOT = Path(__file__).parent
RESULTS_DIR = ROOT / "results"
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

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
benchmark_timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
reports = []

for output_name, filename in SAMPLES:
    path = ROOT / "samples" / filename
    result = extract_bill(path.read_bytes(), filename, MODEL)
    input_tokens = int(result["usage"].get("input_tokens", 0))
    output_tokens = int(result["usage"].get("output_tokens", 0))
    paid_cost_usd = (
        input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE
    ) / 1_000_000
    paid_cost_eur = usd_cost_to_eur(paid_cost_usd, USD_TO_EUR)
    report = {
        "file": filename,
        "provider": result["data"].get("provider"),
        "model": MODEL,
        "timestamp": benchmark_timestamp,
        "status": "measured",
        "response_time_seconds": result["response_time_seconds"],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "free_tier_actual_cost_usd": result.get("cost_usd", 0.0),
        "free_tier_actual_cost_eur": 0.0,
        "paid_tier_equivalent_cost_usd": paid_cost_usd,
        "paid_tier_equivalent_cost_eur": paid_cost_eur,
        "paid_tier_rates_usd_per_million_tokens": {
            "input": INPUT_RATE,
            "output": OUTPUT_RATE,
        },
        "usd_to_eur_assumption": USD_TO_EUR,
        "extracted_fields": result["data"],
        "response_id": result.get("response_id"),
        "metrics_status": "measured_from_live_api_call",
        "pricing_note": result.get("pricing_note"),
    }
    out = RESULTS_DIR / f"{output_name}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    reports.append(report)
    print(f"Saved {out.relative_to(ROOT)}")

total_input = sum(item["input_tokens"] for item in reports)
total_output = sum(item["output_tokens"] for item in reports)
total_paid_usd = sum(item["paid_tier_equivalent_cost_usd"] for item in reports)
total_paid_eur = sum(item["paid_tier_equivalent_cost_eur"] for item in reports)
average_response = (
    sum(item["response_time_seconds"] for item in reports) / len(reports)
    if reports else 0.0
)

summary = {
    "model": MODEL,
    "benchmark_date": benchmark_timestamp[:10],
    "benchmark_timestamp": benchmark_timestamp,
    "pricing_tier": "Standard paid-tier equivalent",
    "input_price_usd_per_1m_tokens": INPUT_RATE,
    "output_price_usd_per_1m_tokens": OUTPUT_RATE,
    "usd_to_eur_assumption": USD_TO_EUR,
    "fx_note": "Indicative conversion assumption from project configuration; use a dated reference rate for exact EUR reporting.",
    "results": reports,
    "totals": {
        "response_time_average_seconds": round(average_response, 4),
        "input_tokens": total_input,
        "output_tokens": total_output,
        "paid_tier_equivalent_cost_usd": round(total_paid_usd, 10),
        "paid_tier_equivalent_cost_eur": round(total_paid_eur, 10),
        "free_tier_actual_cost_usd": sum(
            item["free_tier_actual_cost_usd"] for item in reports
        ),
    },
}
summary_path = RESULTS_DIR / "benchmark_summary.json"
summary_path.write_text(
    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"Updated {summary_path.relative_to(ROOT)}")

csv_path = RESULTS_DIR / "analysis_history.csv"
columns = [
    "timestamp", "filename", "provider", "status",
    "response_time_seconds", "input_tokens", "output_tokens",
    "free_tier_actual_cost_usd", "paid_tier_equivalent_cost_usd",
]
with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=columns)
    writer.writeheader()
    for item in reports:
        writer.writerow({
            "timestamp": item["timestamp"],
            "filename": item["file"],
            "provider": item["provider"] or "Unknown",
            "status": item["status"],
            "response_time_seconds": item["response_time_seconds"],
            "input_tokens": item["input_tokens"],
            "output_tokens": item["output_tokens"],
            "free_tier_actual_cost_usd": item["free_tier_actual_cost_usd"],
            "paid_tier_equivalent_cost_usd": item["paid_tier_equivalent_cost_usd"],
        })
print(f"Updated {csv_path.relative_to(ROOT)}")
