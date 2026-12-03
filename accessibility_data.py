"""Offline accessibility comparison for the two prepared CityPulse development weeks."""
import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from fairness import fairness_report
from scoring_formula import SCORING_VERSION, score_dataframe

VERSION = "acs2024-tract-relative-v1"
INDICATORS = ("age65", "disability")
ACTIVE = {"age_only": ("age65",), "disability_only": ("disability",), "equal_weight": INDICATORS}
PRIMARY = ("borough", "neutral", *ACTIVE)
TIERS = ["Low", "Medium", "High", "Critical"]
WEEKS = ("week1", "week2")
ORIGINAL = ["accessibility", "priority_score", "priority_tier"]


def numeric(series, maximum=None):
    values = pd.to_numeric(series, errors="raise").astype(float)
    valid = np.isfinite(values) & values.ge(0)
    if maximum is not None:
        valid &= values.le(maximum)
    if not (valid | series.isna()).all():
        raise ValueError(f"Invalid {series.name}")
    return values


def reference_values(tracts):
    if tracts.empty or not tracts.index.is_unique or tracts.index.hasnans:
        raise ValueError("Expected one row per tract")
    refs = {}
    for name in INDICATORS:
        count = numeric(tracts[name + "_count"])
        denom = numeric(tracts[name + "_denominator"])
        pct = numeric(tracts[name + "_pct"], 100)
        if count.gt(denom).any() or not np.allclose(100 * count / denom.where(denom.gt(0)),
                                                    pct, equal_nan=True):
            raise ValueError(f"Inconsistent {name} counts and percentages")
        valid = pct.notna()
        if not valid.any() or not count[valid].sum() > 0:
            raise ValueError(f"Undefined {name} reference")
        n, d = count[valid].sum(), denom[valid].sum()
        if not (count.dropna().mod(1).eq(0).all() and denom.dropna().mod(1).eq(0).all()):
            raise ValueError("Expected population counts in whole persons")
        refs[name] = {"numerator": int(n), "denominator": int(d), "pct": 100 * int(n) / int(d)}
    return refs


def indicator_score(frame, refs, method, direction=0):
    """Return accessibility and a missing-estimate fallback flag for one tract method."""
    if direction not in (-1, 0, 1) or method not in ACTIVE:
        raise ValueError("Unknown tract method or margin direction")
    components = []
    fallback = pd.Series(False, index=frame.index)
    for name in ACTIVE[method]:
        pct = numeric(frame[name + "_pct"], 100)
        ref = refs[name]["pct"]
        if not np.isfinite(ref) or not 0 < ref <= 100:
            raise ValueError(f"Invalid {name} reference")
        fallback |= pct.isna()
        if direction:
            margin = numeric(frame[name + "_pct_moe_derived"])
            pct = (pct + direction * margin).clip(0, 100)
        components.append(pct / ref)
    score = (sum(components) / len(components)).clip(upper=2)
    return score.mask(fallback, 1.), fallback


def enrich(frame, refs, method="equal_weight", direction=0, neutral_mismatch=False):
    """Score by incident ID and keep the three original scoring columns alongside the result."""
    if (frame.empty or not frame.unique_key.is_unique or frame.unique_key.isna().any()
            or "accessibility_version" in frame):
        raise ValueError("Expected unique pre-accessibility incidents")
    out = frame.set_index("unique_key", drop=False).copy()
    for col in ORIGINAL:
        out[col + "_original"] = out[col]
    out["accessibility_version"] = VERSION
    out["accessibility_method"] = method
    out["missing_estimate_fallback"] = False
    out["neutralized_disagreement"] = False
    for name in INDICATORS:
        pct = numeric(out[name + "_pct"], 100)
        moe = numeric(out[name + "_pct_moe_derived"])
        out[name + "_moe_exceeds_estimate"] = moe.gt(pct).astype("boolean").where(moe.notna() & pct.notna())
    if method in ACTIVE:
        out["accessibility"], out["missing_estimate_fallback"] = indicator_score(out, refs, method, direction)
    elif method == "neutral":
        out["accessibility"] = 1.
    elif method != "borough":
        raise ValueError("Unknown accessibility configuration")
    if neutral_mismatch:
        mismatch = out.borough_mismatch.eq(True)
        out.loc[mismatch, "accessibility"] = 1.
        out["neutralized_disagreement"] = mismatch
    # An available estimate with an unavailable margin has no exploratory endpoint.
    available = out.accessibility.notna()
    if not direction and not available.all():
        raise ValueError("Missing point score")
    scored = score_dataframe(out.loc[available])
    out["priority_score"] = scored.priority_score
    out["priority_tier"] = scored.priority_tier
    if method == "borough" and (not out.priority_score.eq(out.priority_score_original).all()
                                or not out.priority_tier.eq(out.priority_tier_original).all()):
        raise ValueError("Baseline scores disagree with the shared scorer")
    return out


def summarize(df):
    acc = df.accessibility
    scored = df.priority_tier.notna()
    tiers = df.priority_tier.value_counts().reindex(TIERS, fill_value=0)
    delta = df.priority_score - df.priority_score_original
    high, critical = int(tiers["High"]), int(tiers["Critical"])
    total = int(scored.sum())
    flagged = df.hazard_review_required
    return dict(rows=len(df), scored=total, mean=acc.mean(), sd=acc.std(), minimum=acc.min(),
                p10=acc.quantile(.10), p25=acc.quantile(.25), median=acc.median(),
                p75=acc.quantile(.75), p90=acc.quantile(.90), maximum=acc.max(),
                cap=int(acc.eq(2).sum()), fallback=int(df.missing_estimate_fallback.sum()),
                changed_scores=int((scored & delta.ne(0)).sum()), mean_delta=delta.mean(),
                min_delta=delta.min(), max_delta=delta.max(),
                changed_tiers=int((scored & df.priority_tier.ne(df.priority_tier_original)).sum()),
                low=tiers["Low"], medium=tiers["Medium"], high=high, critical=critical,
                urgent=high+critical, high_pct=100*high/total if total else np.nan,
                critical_pct=100*critical/total if total else np.nan,
                urgent_pct=100*(high+critical)/total if total else np.nan,
                flagged=int(flagged.sum()), flagged_below_high=int((flagged & df.priority_tier.isin(TIERS[:2])).sum()),
                flagged_unscored=int((flagged & ~scored).sum()))


def periods(df):
    yield "combined", df
    yield from df.groupby("week", sort=True)


def exclusions(raw):
    rows = []
    for week, group in periods(raw):
        work = group.assign(excluded=~group.in_development_keys,
                            coordinate_excluded=~group.in_development_keys & group.match_status.eq("invalid_coordinates"))
        for cols in [["borough"], ["complaint_type"], ["borough", "complaint_type"]]:
            counts = work.groupby(cols, as_index=False, dropna=False).agg(
                raw=("unique_key", "size"), excluded=("excluded","sum"),
                coordinate_excluded=("coordinate_excluded","sum"))
            counts["coordinate_excluded_pct"] = 100 * counts.coordinate_excluded / counts.raw
            rows.append(counts.assign(week=week, grouping="+".join(cols)))
    return pd.concat(rows, ignore_index=True)


def paired_changes(results):
    matrices, comparisons = [], []
    pairs = list(combinations(PRIMARY, 2))
    for label in results:
        if label not in PRIMARY:
            center = label.split("__")[0]
            pairs.append((center, label))
            if center != "borough":
                pairs.append(("borough", label))
    for first, second in pairs:
        before, after = results[first], results[second]
        # Explicit one-to-one ID alignment, including for sensitivity endpoints.
        pair = before[["week","priority_tier","priority_score"]].join(
            after[["priority_tier","priority_score"]], rsuffix="_new", validate="one_to_one")
        for week, part in periods(pair):
            valid = part.dropna()
            table = pd.crosstab(valid.priority_tier, valid.priority_tier_new).reindex(
                index=TIERS, columns=TIERS, fill_value=0)
            table.index.name = "from_tier"
            tags = dict(week=week, before=first, after=second)
            matrices.append(table.reset_index().assign(**tags))
            delta = (valid.priority_score_new - valid.priority_score).round(2)
            ranks = valid.priority_tier_new.map(TIERS.index) - valid.priority_tier.map(TIERS.index)
            comparisons.append(dict(**tags, pairs=len(valid), unavailable=len(part)-len(valid),
                scores_up=int(delta.gt(0).sum()), scores_down=int(delta.lt(0).sum()),
                mean_delta=delta.mean(), min_delta=delta.min(), max_delta=delta.max(),
                tiers_up=int(ranks.gt(0).sum()), tiers_down=int(ranks.lt(0).sum())))
    return pd.concat(matrices), pd.DataFrame(comparisons)


def read_csv(path):
    return pd.read_csv(path, dtype={"unique_key":"string", "GEOID":"string"},
                       float_precision="round_trip").copy()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def export(prep, dest):
    tract_path = prep / "tract_demographics.csv"
    tracts = read_csv(tract_path).set_index("GEOID")
    refs = reference_values(tracts)
    inputs = {tract_path.name: digest(tract_path)}
    frames, audits = [], []
    for week in WEEKS:
        paths = [prep / f"{week}_{kind}.csv" for kind in ("development", "raw")]
        df, raw = [read_csv(p).assign(week=week) for p in paths]
        inputs.update({p.name: digest(p) for p in paths})
        if (not raw.unique_key.is_unique or raw.unique_key.isna().any() or
                set(raw.loc[raw.in_development_keys, "unique_key"]) != set(df.unique_key)):
            raise ValueError(f"Raw and development IDs disagree in {week}")
        cols = [name + suffix for name in INDICATORS for suffix in ("_pct","_pct_moe_derived")]
        expected = tracts[cols].reindex(df.GEOID).reset_index(drop=True)
        if not np.allclose(df[cols], expected, equal_nan=True, rtol=1e-13, atol=1e-13):
            raise ValueError("Prepared incident demographics disagree with frozen tract inputs")
        frames.append(df)
        audits.append(raw)
    data = pd.concat(frames, ignore_index=True)
    for col, value in {"impact_baseline":1.5, "impact_version":"facdb-hybrid-v1",
                       "severity_profile":"v3", "complaint_normalization":"citywide",
                       "scoring_version":SCORING_VERSION, "weather_version":"era5-prior24h-heuristic-v1"}.items():
        if not data[col].eq(value).all():
            raise ValueError(f"Unexpected baseline {col}")
    for col in ["calibration_id","facility_snapshot_id"]:
        if data[col].isna().any() or data[col].nunique() != 1:
            raise ValueError(f"Expected one frozen {col}")
    if not data.hazard_review_required.isin([True, False]).all():
        raise ValueError("Invalid hazard flags")
    if not data.borough_mismatch.dropna().isin([True, False]).all() or (
            data.GEOID.notna() & data.borough_mismatch.isna()).any():
        raise ValueError("Invalid tract borough disagreement flags")
    freeze = dict(version=VERSION, references=refs, source_sha256=inputs,
                  calibration_id=data.calibration_id.iloc[0], facility_snapshot_id=data.facility_snapshot_id.iloc[0])
    (dest / "references.json").write_text(json.dumps(freeze, indent=2))
    raw = pd.concat(audits, ignore_index=True)
    exclusions(raw).to_csv(dest / "coordinate_exclusions.csv", index=False)

    scenarios = [(method, method, 0, False) for method in PRIMARY]
    for method in ACTIVE:
        scenarios.extend([(method+"__lower", method, -1, False), (method+"__upper", method, 1, False)])
    scenarios.append(("equal_weight__neutral_mismatch", "equal_weight", 0, True))
    results, stats, boroughs = {}, [], []
    fields = ["unique_key","week","borough","tract_borough","borough_mismatch","GEOID","hazard_review_required",
              *ORIGINAL, *[c+"_original" for c in ORIGINAL], "missing_estimate_fallback","neutralized_disagreement"]
    for label, method, direction, mismatch in scenarios:
        out = enrich(data, refs, method, direction, mismatch)
        if label == "equal_weight":
            out.to_csv(dest / "accessibility_scored.csv", index=False)
        results[label] = out[fields].assign(configuration=label)
        for week, sub in periods(out):
            stats.append(dict(week=week, configuration=label, **summarize(sub)))
            fairness = fairness_report(sub).set_index("borough")
            for borough, group in sub.groupby("borough"):
                boroughs.append(dict(week=week, configuration=label, borough=borough, **summarize(group),
                    urgent_rate=fairness.loc[borough,"high_critical_rate"], dir_vs_manhattan=fairness.loc[borough,"priority_dir"]))
    pd.concat(results.values()).to_csv(dest / "paired_incidents.csv", index=False)
    pd.DataFrame(stats).to_csv(dest / "workloads.csv", index=False)
    pd.DataFrame(boroughs).to_csv(dest / "borough_statistics.csv", index=False)
    matrices, changes = paired_changes(results)
    matrices.to_csv(dest / "tier_transitions.csv", index=False)
    changes.to_csv(dest / "paired_changes.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--preparation", type=Path, help="Run the full two-week comparison")
    inputs.add_argument("--input", type=Path, help="Score one prepared incident CSV with frozen references")
    parser.add_argument("--references", type=Path, help="references.json from a frozen comparison")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output directory to preserve frozen experiments")
    if bool(args.input) != bool(args.references):
        parser.error("--input and --references must be used together")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        run = Path(tmp) / "results"
        run.mkdir()
        if args.preparation:
            export(args.preparation, run)
        else:
            frozen = json.loads(args.references.read_text())
            if frozen["version"] != VERSION or any(
                    item["denominator"] <= 0 or item["pct"] != 100 * item["numerator"] / item["denominator"]
                    for item in frozen["references"].values()):
                raise ValueError("Invalid frozen reference metadata")
            incident = read_csv(args.input)
            if not incident.impact_baseline.eq(1.5).all() or not incident.calibration_id.eq(frozen["calibration_id"]).all():
                raise ValueError("Incompatible hybrid baseline or complaint calibration")
            scored = enrich(incident, frozen["references"])
            scored.to_csv(run / "accessibility_scored.csv", index=False)
            metadata = dict(version=VERSION, input_sha256=digest(args.input),
                            references_sha256=digest(args.references), rows=len(scored),
                            fallback=int(scored.missing_estimate_fallback.sum()))
            (run / "summary.json").write_text(json.dumps(metadata, indent=2))
        run.rename(args.output)
    print(f"{VERSION} results saved to {args.output}")


if __name__ == "__main__":
    main()
