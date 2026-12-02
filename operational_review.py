"""Offline human-review eligibility from existing scored 311 incidents."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scoring_formula import assign_tier

VERSION = "priority-or-hazard-review-v1"


def boolean_flag(series):
    values = series.astype("string").str.strip().str.lower()
    if not values.isin(["true", "false"]).all():
        raise ValueError(f"Missing or invalid {series.name}")
    return values.eq("true")


def classify(frame):
    if frame.unique_key.isna().any() or frame.unique_key.astype("string").str.strip().eq("").any() or not frame.unique_key.is_unique:
        raise ValueError("Expected one nonblank identifier per scored incident")
    scores = pd.to_numeric(frame.priority_score, errors="raise")
    if (not np.isfinite(scores).all() or frame.priority_tier.isna().any()
            or not scores.map(assign_tier).eq(frame.priority_tier).all()):
        raise ValueError("Invalid numerical score or inconsistent priority tier")
    hazard = boolean_flag(frame.hazard_review_required)
    boolean_flag(frame.emergency_review_required)
    urgent = frame.priority_tier.isin(["High", "Critical"])
    out = frame.copy()
    out["operational_review_version"] = VERSION
    out["operational_review_required"] = urgent | hazard
    out["operational_review_reason"] = np.select(
        [urgent & hazard, urgent, hazard],
        ["high_or_critical_and_hazard", "high_or_critical", "hazard_flag"], default="no_trigger")
    return out


def counts(frame):
    reasons = frame.operational_review_reason
    return dict(scored=len(frame), numerical_urgent=int(frame.priority_tier.isin(["High","Critical"]).sum()),
                hazard=int(boolean_flag(frame.hazard_review_required).sum()),
                emergency_review=int(boolean_flag(frame.emergency_review_required).sum()),
                both=int(reasons.eq("high_or_critical_and_hazard").sum()),
                numerical_only=int(reasons.eq("high_or_critical").sum()),
                hazard_only=int(reasons.eq("hazard_flag").sum()),
                operational_review=int(frame.operational_review_required.sum()),
                no_trigger=int(reasons.eq("no_trigger").sum()))


def export(frame, destination):
    out = classify(frame)
    rows = [dict(period="combined", **counts(out))]
    if "week" in out:
        rows.extend(dict(period=week, **counts(group)) for week, group in out.groupby("week"))
    destination.mkdir(parents=True, exist_ok=False)
    out.to_csv(destination / "review_scored.csv", index=False)
    out.loc[out.operational_review_required].to_csv(destination / "review_queue.csv", index=False)
    out.loc[out.operational_review_reason.eq("hazard_flag")].to_csv(destination / "hazard_only.csv", index=False)
    pd.DataFrame(rows).to_csv(destination / "workload.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output directory")
    data = pd.read_csv(args.input, dtype={"unique_key":"string","GEOID":"string"}, float_precision="round_trip")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        dest = Path(tmp) / "review"
        export(data, dest)
        dest.rename(args.output)
