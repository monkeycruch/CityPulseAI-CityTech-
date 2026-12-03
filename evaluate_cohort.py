"""Evaluate published validation ledgers offline. The default replay uses the two pinned development runs."""
import argparse
import json
from datetime import date, datetime
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

import accessibility_data as access
from clean_data import BOROUGHS
from cohort_validation import (COMMIT, NY, RESERVED, ROOT, check_flags, check_stage, check_window,
                               checkpoint, incident_ids)
from operational_review import boolean_flag, classify
from scoring_formula import score_dataframe
from validate_cohort import check_dates, verified_bytes

DEVELOPMENT = {
    "week1": ("2026-11-01", "2026-11-08", "3a1042802740ce2b1cb1882301629ca75adae4b5cc34d32eb690f621f4dd1eaf"),
    "week2": ("2026-11-08", "2026-11-15", "e1a327b68df314d92ba04cad43982e10446208a7550ea69a3a28c98da274fd88"),
}
LEDGERS = ("scored", "scored_queue", "excluded", "excluded_hazards")
TIERS = access.TIERS
URGENT = ("High", "Critical")


def read_run(folder, pin, window, purpose, freeze):
    check_window(*window, purpose, datetime.now(NY))
    folder = folder.resolve()
    folder.relative_to(ROOT / "output")
    metadata = (folder/"summary.json").resolve()
    metadata.relative_to(folder)
    summary = json.loads(verified_bytes(metadata, pin))
    if ((summary["start"], summary["end_exclusive"]) != tuple(map(str, window))
            or summary["purpose"] != purpose or summary["checkpoint"] != COMMIT
            or set(summary["output_sha256"]) != {name+".csv" for name in LEDGERS}):
        raise ValueError("Unexpected run identity, window or ledger inventory")
    frames = {}
    for name in LEDGERS:
        path = (folder/(name+".csv")).resolve()
        path.relative_to(folder)
        data = verified_bytes(path, summary["output_sha256"][path.name])
        # Empty scored ledgers from the frozen all-excluded path have no date column.
        dates = pd.read_csv(BytesIO(data), usecols=lambda c: c in {"created_date", "unique_key"}, dtype="string")
        if len(dates):
            check_dates(dates, *window)
        frame = access.read_csv(BytesIO(data))
        incident_ids(frame)
        check_flags(frame)
        frames[name] = frame.set_index("unique_key", drop=False).sort_index()
    scored, queue, excluded, excluded_hazards = (frames[n] for n in LEDGERS)
    if not scored.empty:
        check_stage(scored, freeze, accessibility=True, operational=True)
        replay = classify(scored)
        for col in ("operational_review_reason","operational_review_required"):
            if not replay[col].eq(scored[col]).all():
                raise ValueError("Operational review reasons or flags disagree")
    if len(scored.index.intersection(excluded.index)) or any(
            col in excluded and excluded[col].notna().any() for col in ("priority_score","priority_tier")):
        raise ValueError("Scored and excluded paths overlap or exclusions have a numerical result")
    for parent, subset, flag in [(scored,queue,"operational_review_required"),
                                 (excluded,excluded_hazards,"hazard_review_required")]:
        pd.testing.assert_frame_equal(parent.loc[boolean_flag(parent[flag])], subset, check_dtype=False, check_exact=True)
    totals = workload(scored, excluded)
    for field in ("raw","scored","excluded","scored_reviews","excluded_hazards","triggered_reviews",
                  "hazard_flags","emergency_flags"):
        if totals[field] != summary[field]:
            raise ValueError(f"Run summary disagrees with ledger count: {field}")
    return scored, excluded, {"summary_sha256":pin, **summary}


def rate(n, d):
    return float(n/d) if d else None


def workload(scored, excluded):
    tiers = scored.priority_tier
    urgent = tiers.isin(URGENT)
    hazard = boolean_flag(scored.hazard_review_required)
    other = int(boolean_flag(excluded.hazard_review_required).sum())
    emergency = int(boolean_flag(scored.emergency_review_required).sum())
    excluded_emergency = int(boolean_flag(excluded.emergency_review_required).sum())
    reviews = int((urgent | hazard).sum())
    return dict(raw=len(scored)+len(excluded), scored=len(scored), excluded=len(excluded),
                scored_reviews=reviews, excluded_hazards=other, triggered_reviews=reviews+other,
                hazard_flags=int(hazard.sum())+other, emergency_flags=emergency+excluded_emergency,
                scored_hazards=int(hazard.sum()), scored_emergency=emergency, excluded_emergency=excluded_emergency,
                numerical_only=int((urgent & ~hazard).sum()), hazard_only=int((hazard & ~urgent).sum()),
                both=int((urgent & hazard).sum()), hazard_only_low=int((hazard & tiers.eq("Low")).sum()),
                hazard_only_medium=int((hazard & tiers.eq("Medium")).sum()), urgent=int(urgent.sum()),
                high=int(tiers.eq("High").sum()), critical=int(tiers.eq("Critical").sum()),
                urgent_rate=rate(urgent.sum(),len(scored)), high_rate=rate(tiers.eq("High").sum(),len(scored)),
                critical_rate=rate(tiers.eq("Critical").sum(),len(scored)), review_rate=rate(reviews,len(scored)),
                exclusion_rate=rate(len(excluded),len(scored)+len(excluded)))


def transitions(old, new):
    both = pd.concat([old.rename("before"), new.rename("after")], axis=1).dropna()
    if not (both.before.isin(TIERS) & both.after.isin(TIERS)).all():
        raise ValueError("Unknown priority tier")
    return pd.crosstab(both.before,both.after).reindex(index=TIERS,columns=TIERS,fill_value=0).to_dict("index")


def allocation(scored, tier):
    borough = scored.get("borough", pd.Series(index=scored.index,dtype=str))
    urgent = tier.isin(URGENT)
    reference = borough.eq("Manhattan")
    ref_n, ref_u = int(reference.sum()), int((urgent & reference).sum())
    rows = []
    for name in BOROUGHS:
        mask = borough.eq(name)
        n, u = int(mask.sum()), int((mask & urgent).sum())
        ratio = Fraction(u*ref_n, n*ref_u) if n and ref_u else None
        reviews = int((mask & (urgent | boolean_flag(scored.hazard_review_required))).sum())
        rows.append(dict(borough=name, scored=n, urgent=u, urgent_rate=rate(u,n), operational_reviews=reviews,
                         review_rate=rate(reviews,n), manhattan_scored=ref_n, manhattan_urgent=ref_u,
                         manhattan_rate=rate(ref_u,ref_n), dir=float(ratio) if ratio is not None else None,
                         dir_fraction=str(ratio) if ratio is not None else None,
                         dir_status=("unavailable" if ratio is None else
                                     "below_0.80" if ratio < Fraction(4,5) else "at_or_above_0.80")))
    return rows


def sensitivity(scored, refs):
    results = {}
    for name, direction in (("minus_margin",-1), ("plus_margin",1), ("neutral_disagreement",0)):
        if scored.empty:
            scores = scored.priority_score
            tiers = scored.priority_tier
        else:
            if direction:
                accessibility, _ = access.indicator_score(scored, refs, "equal_weight", direction)
            else:
                accessibility = scored.accessibility.mask(scored.borough_mismatch.eq(True), 1.)
            # Replace just the fifth feature on a copy. Never call enrich on an enriched ledger.
            eligible = scored.loc[accessibility.notna()].assign(accessibility=accessibility.dropna())
            scenario = score_dataframe(eligible)
            scores, tiers = scenario.priority_score, scenario.priority_tier
        primary = scored.loc[tiers.index]
        urgent = tiers.isin(URGENT)
        hazard = boolean_flag(primary.hazard_review_required)
        results[name] = dict(available=len(tiers), unavailable=len(scored)-len(tiers),
                             changed_scores=int(scores.ne(primary.priority_score).sum()),
                             changed_tiers=int(tiers.ne(primary.priority_tier).sum()),
                             urgent=int(urgent.sum()), urgent_rate=rate(urgent.sum(), len(tiers)),
                             reviews=int((urgent | hazard).sum()), flagged_below_high=int((hazard & ~urgent).sum()),
                             flagged_unavailable=int(boolean_flag(scored.hazard_review_required).sum()-hazard.sum()),
                             transitions=transitions(primary.priority_tier,tiers))
    return results


def histogram(values):
    return {str(key):int(n) for key,n in values.astype("string").fillna("(missing)").value_counts().items()}


def demographics(scored):
    stats = []
    for borough in ("Citywide", *BOROUGHS):
        group = scored if borough == "Citywide" or scored.empty else scored.loc[scored.borough.eq(borough)]
        row = dict(borough=borough, scored=len(group))
        values = group.get("accessibility",pd.Series(dtype=float))
        for stat, value in {"min":values.min(),"p25":values.quantile(.25),"median":values.median(),
                            "mean":values.mean(),"p75":values.quantile(.75),"max":values.max()}.items():
            row[stat] = None if pd.isna(value) else float(value)
        row["cap"] = int(values.eq(2).sum())
        for flag in ("missing_estimate_fallback", "borough_mismatch", "age65_moe_exceeds_estimate",
                     "disability_moe_exceeds_estimate"):
            row[flag] = int(group[flag].eq(True).sum()) if len(group) else 0
        for indicator in access.INDICATORS:
            for suffix in ("_pct", "_pct_moe_derived"):
                row[indicator+suffix+"_missing"] = int(group[indicator+suffix].isna().sum()) if len(group) else 0
        row["either_margin_exceeds_estimate"] = int((group.age65_moe_exceeds_estimate.eq(True)
                | group.disability_moe_exceeds_estimate.eq(True)).sum()) if len(group) else 0
        row["match_status"] = histogram(group.match_status) if len(group) else {}
        stats.append(row)
    return stats


def exclusion_tables(scored, excluded):
    cols = ["borough","complaint_type","descriptor","hazard_review_required","emergency_review_required"]
    rows = pd.concat([scored.reindex(columns=cols).assign(excluded=False),
                      excluded.assign(borough=excluded.source_borough)[cols].assign(excluded=True)],ignore_index=True)
    for flag in cols[-2:]:
        rows[flag] = boolean_flag(rows[flag]) & rows.excluded
    tables = {}
    for keys in (["borough"], ["complaint_type"], ["descriptor"], ["borough","complaint_type"],
                 ["borough","complaint_type","descriptor"]):
        groups = rows.groupby(keys,dropna=False).agg(raw=("excluded","size"),excluded=("excluded","sum"),
                    excluded_hazards=("hazard_review_required","sum"),excluded_emergency=("emergency_review_required","sum"))
        groups["scored"] = groups.raw - groups.excluded
        groups["exclusion_rate"] = groups.excluded / groups.raw
        tables["_".join(keys)] = json.loads(groups.reset_index().to_json(orient="records", double_precision=15))
    tables["findings"] = {field:histogram(excluded[field]) for field in
                          ("coordinate_finding","latitude_status","longitude_status","exclusion_reason","match_status")}
    return tables


def metrics(scored, excluded, refs):
    old = scored.get("priority_tier_original", scored.priority_tier)
    if len(scored):
        baseline = score_dataframe(scored.assign(accessibility=scored.accessibility_original))
        if not baseline.priority_tier.eq(old).all() or not baseline.priority_score.eq(scored.priority_score_original).all():
            raise ValueError("Archived borough baseline failed exact replay")
        point, fallback = access.indicator_score(scored, refs, "equal_weight")
        if not point.eq(scored.accessibility).all() or not fallback.eq(scored.missing_estimate_fallback).all():
            raise ValueError("Archived accessibility failed exact replay")
    delta = scored.priority_score - scored.get("priority_score_original", scored.priority_score)
    return dict(workload=workload(scored,excluded), tiers={t:int(scored.priority_tier.eq(t).sum()) for t in TIERS},
                tier_rates={t:rate(scored.priority_tier.eq(t).sum(),len(scored)) for t in TIERS},
                original_tiers={t:int(old.eq(t).sum()) for t in TIERS}, transitions=transitions(old,scored.priority_tier),
                score_changes=dict(increased=int(delta.gt(0).sum()), decreased=int(delta.lt(0).sum()),
                                   equal=int(delta.eq(0).sum()), mean=float(delta.mean()) if len(delta) else None,
                                   min=float(delta.min()) if len(delta) else None,max=float(delta.max()) if len(delta) else None),
                allocation=allocation(scored,scored.priority_tier), original_allocation=allocation(scored,old),
                demographics=demographics(scored), exclusions=exclusion_tables(scored,excluded),
                sensitivity=sensitivity(scored,refs))


def compare(current, previous):
    def difference(a,b):
        return None if a is None or b is None else a-b
    return dict(workload_delta={k:difference(v,previous["workload"][k]) for k,v in current["workload"].items()},
                sensitivity_urgent_delta={s:r["urgent"]-previous["sensitivity"][s]["urgent"]
                                          for s,r in current["sensitivity"].items()},
                fallback_delta=current["demographics"][0]["missing_estimate_fallback"]
                               -previous["demographics"][0]["missing_estimate_fallback"],
                tier_delta={t:current["tiers"][t]-previous["tiers"][t] for t in TIERS},
                boroughs=[dict(borough=a["borough"], urgent_rate_delta_pp=(
                    100*(a["urgent_rate"]-b["urgent_rate"]) if None not in (a["urgent_rate"],b["urgent_rate"]) else None),
                    dir_delta=difference(a["dir"],b["dir"])) for a,b in zip(current["allocation"],previous["allocation"])])


def evaluate(output, run=None, pin=None):
    if (run is None) != (pin is None):
        raise ValueError("Supply the validation run and its independently recorded summary digest together")
    if run is not None:
        check_window(*RESERVED,"validation",datetime.now(NY))
    output = output.resolve()
    output.relative_to(ROOT/"output")
    if output.exists():
        raise ValueError("Expected a fresh evaluation directory")
    freeze, _, _ = checkpoint()
    refs = freeze["accessibility"]["refs"]
    runs = {}
    for week,(first,last,expected) in DEVELOPMENT.items():
        runs[week] = read_run(ROOT/"output/validated_development_v1"/week, expected,
                              (date.fromisoformat(first),date.fromisoformat(last)), "development", freeze)
    if run is not None:
        runs["validation"] = read_run(run,pin,RESERVED,"validation",freeze)
    ids = set()
    reports, inputs = {}, {}
    for name,(scored,excluded,summary) in runs.items():
        keys = set(scored.index) | set(excluded.index)
        if keys & ids:
            raise ValueError("Incident IDs overlap across cohorts")
        ids.update(keys)
        reports[name] = metrics(scored,excluded,refs)
        inputs[name] = summary
    pooled = [pd.concat([runs[w][i] for w in DEVELOPMENT]) for i in (0,1)]
    reports["development_combined"] = metrics(*pooled,refs)
    target = "validation" if run is not None else "development_combined"
    result = dict(target=target, cohorts=reports,
                  comparisons={w:compare(reports[target],reports[w]) for w in DEVELOPMENT})
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp)/"report"
        dest.mkdir()
        (dest/"metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False),encoding="utf-8")
        pd.DataFrame([dict(cohort=k,**r["workload"]) for k,r in reports.items()]).to_csv(dest/"workloads.csv",index=False)
        pd.DataFrame([dict(cohort=k,**row) for k,r in reports.items() for row in r["allocation"]]).to_csv(
            dest/"allocation.csv",index=False)
        pd.DataFrame([dict(cohort=k,from_tier=t,**row) for k,r in reports.items()
                      for t,row in r["transitions"].items()]).to_csv(dest/"transitions.csv",index=False)
        pd.DataFrame([dict(cohort=k,scenario=s,**{f:v for f,v in row.items() if f!="transitions"})
                      for k,r in reports.items() for s,row in r["sensitivity"].items()]).to_csv(
            dest/"sensitivity.csv",index=False)
        pd.DataFrame([dict(cohort=k,**row) for k,r in reports.items()
                      for row in r["exclusions"]["borough_complaint_type_descriptor"]]).to_csv(
            dest/"coordinate_exclusions.csv",index=False)
        lines = ["# Cohort evaluation", "",f"Comparison target: {target}.", "",
                 "| Cohort | Raw | Scored | Excluded | Urgent | Scored reviews | Additional hazards | Combined reviews |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name,report in reports.items():
            w = report["workload"]
            lines.append(f"| {name} | {w['raw']} | {w['scored']} | {w['excluded']} | {w['urgent']} | "
                         f"{w['scored_reviews']} | {w['excluded_hazards']} | {w['triggered_reviews']} |")
        primary = reports[target]
        lines += ["","## Allocation by source borough","",
                  "| Source borough | Urgent / scored | DIR vs Manhattan | Status |","|---|---:|---:|---|"]
        for row in primary["allocation"]:
            ratio = format(row["dir"],".8f") if row["dir"] is not None else "Unavailable"
            lines.append(f"| {row['borough']} | {row['urgent']} / {row['scored']} | {ratio} | {row['dir_status']} |")
        lines += ["","## Exploratory scenarios","","| Scenario | Evaluable | Changed tiers | Urgent | Hazard below High |",
                  "|---|---:|---:|---:|---:|"]
        for scenario,row in primary["sensitivity"].items():
            lines.append(f"| {scenario} | {row['available']} | {row['changed_tiers']} | {row['urgent']} | "
                         f"{row['flagged_below_high']} |")
        lines += ["","Margin scenarios use derived percentage-point margins clipped to the valid range. "
                  "They do not represent a joint confidence interval.",
                  "Detailed metrics, both weekly comparisons and scenario matrices are in metrics.json.",
                  "Rates describe allocation among scored reports. ERA5 reanalysis and archived facilities support retrospective evaluation."]
        (dest/"report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        manifest = dict(candidate=freeze["candidate"], checkpoint=COMMIT, inputs=inputs,
                        evaluator_sha256=access.digest(Path(__file__)), references=refs,
                        files={p.name:access.digest(p) for p in sorted(dest.iterdir())})
        (dest/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
        dest.rename(output)
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--validation-run",type=Path)
    parser.add_argument("--summary-sha256")
    args=parser.parse_args()
    evaluate(args.output,args.validation_run,args.summary_sha256)
    print("Evaluation manifest SHA-256:",access.digest(args.output/"manifest.json"))
