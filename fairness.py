"""Describe priority allocation and 311 closure times separately."""
import pandas as pd
from clean_data import BOROUGHS

def fairness_report(df, reference="Manhattan"):
    if reference not in BOROUGHS:
        raise ValueError("Unknown reference borough")
    rows = []
    for b in BOROUGHS:
        sub = df[df["borough"] == b]
        tiers = sub["priority_tier"].dropna()
        closure = sub["days_to_311_closure"].dropna()
        rows.append({"borough": b, "n": len(sub), "priority_n": len(tiers),
                     "high_critical_rate": tiers.isin(["High","Critical"]).mean(),
                     "closure_n": len(closure), "median_311_closure_days": closure.median()})
    out = pd.DataFrame(rows)
    ref = out.loc[out.borough == reference, "high_critical_rate"].iloc[0]
    out["priority_dir"] = out["high_critical_rate"] / ref if pd.notna(ref) and ref > 0 else float("nan")
    out["priority_dir_status"] = out["priority_dir"].map(
        lambda x: "Unavailable" if pd.isna(x) else ("At/above 0.80" if x >= .8 else "Below 0.80"))
    out["reference_borough"] = reference
    return out
