"""CSV-only command line pipeline; never writes to a database."""
import argparse
import hashlib
import json
from pathlib import Path
from datetime import date
import pandas as pd
from ingest_311 import fetch_311
from clean_data import clean_311
from feature_engineering import calibrate_complaints, engineer_features, FEATURE_VERSION
from fairness import fairness_report
from scoring_formula import SCORING_VERSION

def run(raw, output, calibration_file=None, window=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    clean = clean_311(raw)
    if clean.empty:
        raise ValueError("No valid records; refusing to export empty dataset")
    if calibration_file:
        meta = json.loads(Path(calibration_file).read_text())
        calibration = meta["complaint_scores"]
    else:
        meta = {"baseline_window": window, "baseline_records": len(clean),
                "complaint_scores": calibrate_complaints(clean)}
        calibration = meta["complaint_scores"]
    fingerprint = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
    scored = engineer_features(clean, calibration)
    scored["calibration_id"] = fingerprint
    scored.to_csv(output / "citypulse_real_311_scored.csv", index=False)
    fairness_report(scored).to_csv(output / "fairness.csv", index=False)
    (output / "calibration.json").write_text(json.dumps(meta, indent=2))
    summary = {"input_records": len(raw), "valid_records": len(clean),
               "removed_records": len(raw)-len(clean), "window": window,
               "calibration_id": fingerprint, "scoring_version": SCORING_VERSION, "feature_version": FEATURE_VERSION,
               "priority_counts": scored.priority_tier.value_counts().reindex(
                   ["Critical", "High", "Medium", "Low"], fill_value=0).to_dict()}
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-csv", type=Path)
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--max-rows", type=int, default=10000)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    if args.input_csv:
        if args.start or args.end:
            parser.error("Choose CSV or API date window, not both")
        raw = pd.read_csv(args.input_csv, dtype={"unique_key": "string"})
        window = {"input_csv": str(args.input_csv)}
    else:
        if not args.start or not args.end:
            parser.error("Supply --start and --end (exclusive)")
        raw = fetch_311(args.start, args.end, max_rows=args.max_rows)
        window = {"start": args.start, "end_exclusive": args.end}
    print(json.dumps(run(raw, args.output, args.calibration, window), indent=2))

if __name__ == "__main__":
    main()
