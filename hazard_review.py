"""Offline descriptor-based review screening, independent of numerical priority."""
import argparse
import json
from pathlib import Path
import pandas as pd

VERSION = "descriptor-review-v1"
# A report is not proof of a hazard. These rules are prototype screening rules,
# not emergency dispatch instructions or official response-time standards.
URGENT = {
    "lamppost wire exposed": "reported exposed electrical wire",
    "wood pole wires exposed": "reported exposed electrical wire",
    "lamppost knocked down": "reported fallen pole",
    "cave-in": "reported road cave-in",
}
REVIEW = {
    "lamppost leaning": "reported leaning pole",
    "fixture/luminaire hanging": "reported hanging fixture",
    "sidewalk collapsed": "reported sidewalk collapse",
    "plate condition - open": "reported open street plate",
}
LEVELS = ("urgent_review", "hazard_review", "no_rule_match", "descriptor_missing")
REQUIRED = {"unique_key", "descriptor", "priority_score", "priority_tier",
            "created_date", "borough"}

def screen(df):
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Missing scored input columns: {sorted(missing)}")
    if df.empty or df.unique_key.isna().any() or not df.unique_key.is_unique:
        raise ValueError("Expected nonempty input with unique incident identifiers")
    out = df.copy()
    desc = out.descriptor.astype("string").str.strip().str.casefold()
    urgent, review = desc.isin(URGENT), desc.isin(REVIEW)
    absent = desc.isna() | desc.eq("").fillna(False)
    out["hazard_review_level"] = "no_rule_match"
    out.loc[absent, "hazard_review_level"] = "descriptor_missing"
    out.loc[review, "hazard_review_level"] = "hazard_review"
    out.loc[urgent, "hazard_review_level"] = "urgent_review"
    out["hazard_review_required"] = urgent | review
    out["emergency_review_required"] = urgent
    out["hazard_review_reason"] = desc.map({**URGENT, **REVIEW}).fillna("")
    out["hazard_review_version"] = VERSION
    return out

def review_queue(screened):
    queue = screened.loc[screened.hazard_review_required].copy()
    queue = queue.sort_values(
        ["emergency_review_required", "created_date", "unique_key"],
        ascending=[False, True, True], kind="stable")
    return queue

def export(df, output):
    out = screen(df)
    queue = review_queue(out)
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True)
    out.to_csv(root / "review_scored.csv", index=False)
    queue.to_csv(root / "review_queue.csv", index=False)
    pd.crosstab(out.hazard_review_level, out.priority_tier).reindex(
        index=LEVELS, columns=["Low", "Medium", "High", "Critical"],
        fill_value=0).to_csv(root / "review_by_tier.csv")
    summary = {
        "records": len(out),
        "review_version": VERSION,
        "review_levels": out.hazard_review_level.value_counts().reindex(
            LEVELS, fill_value=0).to_dict(),
        "flagged_below_high": int((out.hazard_review_required &
                                   ~out.priority_tier.isin(["High", "Critical"])).sum()),
        "historical_screening_only": True,
        "warning": "Reports may already be closed; no dispatch or emergency notification."
    }
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve() == args.input.parent.resolve():
        parser.error("Use a separate output directory")
    df = pd.read_csv(args.input, dtype={"unique_key": "string"})
    print(json.dumps(export(df, args.output), indent=2))

if __name__ == "__main__":
    main()
