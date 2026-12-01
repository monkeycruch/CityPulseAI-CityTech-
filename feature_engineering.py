"""Deterministic prototype features; these are proxies, not measurements."""
import math
from clean_data import BOROUGHS
from scoring_formula import score_dataframe, SCORING_VERSION

SEVERITY = {"Pothole": 4., "Street Condition": 3., "Sidewalk Condition": 2.,
            "Street Light Condition": 1.}
POP = {"Brooklyn": 2736074, "Queens": 2405464, "Manhattan": 1694251,
       "Bronx": 1472654, "Staten Island": 495747}
WEIGHTS = {"Bronx": 1.35, "Brooklyn": 1.10, "Queens": 1.15,
           "Manhattan": 1., "Staten Island": 1.20}
IMPACT = {"Manhattan": 2., "Brooklyn": 1.8, "Bronx": 1.6, "Queens": 1.5,
          "Staten Island": 1.2}
ACCESS = {"Bronx": 1.3, "Brooklyn": 1.1, "Queens": 1., "Staten Island": 1.,
          "Manhattan": .9}
FEATURE_VERSION = "deterministic-proxy-v2-pothole"
SEVERITY_VERSIONS = {"v2": FEATURE_VERSION, "v3": "deterministic-proxy-v3-hazard-descriptors"}
# Prototype overrides, not verified physical severity.
HAZARD_SEVERITY = {"lamppost wire exposed": 5., "wood pole wires exposed": 5.,
                   "lamppost knocked down": 5., "cave-in": 5.,
                   "lamppost leaning": 4., "fixture/luminaire hanging": 4.,
                   "sidewalk collapsed": 4., "plate condition - open": 4.}

NORMALIZATIONS = ("minmax", "neutral", "citywide")

def calibrate_complaints(df, method="minmax"):
    """Freeze baseline complaint scores; weights are prototype assumptions."""
    if method not in NORMALIZATIONS:
        raise ValueError(f"Unknown complaint normalization: {method}")
    if df.empty:
        raise ValueError("Cannot calibrate from empty data")
    counts = df["borough"].value_counts()
    if any(counts.get(b, 0) == 0 for b in BOROUGHS):
        raise ValueError("Calibration requires records from all five boroughs")
    rates = {b: counts[b] / POP[b] * 10000 * WEIGHTS[b] for b in BOROUGHS}
    if method == "neutral":
        return {b: 1.0 for b in BOROUGHS}
    if method == "citywide":
        city_rate = sum(rates[b] * POP[b] for b in BOROUGHS) / sum(POP.values())
        return {b: round(min(2.0, r / city_rate), 2) for b, r in rates.items()}
    lo, hi = min(rates.values()), max(rates.values())
    return {b: round(2 * (r-lo)/(hi-lo), 2) if hi > lo else 1.
            for b, r in rates.items()}

def engineer_features(df, calibration, severity_profile="v2"):
    if severity_profile not in SEVERITY_VERSIONS:
        raise ValueError(f"Unknown severity profile: {severity_profile}")
    if set(calibration) != set(BOROUGHS) or any(
            not math.isfinite(float(v)) or not 0 <= float(v) <= 2
            for v in calibration.values()):
        raise ValueError("Calibration must contain five borough scores in [0, 2]")
    df = df.copy()
    df["severity"] = df["complaint_type"].map(SEVERITY)
    # NYC 311 files potholes under Street Condition / Pothole.
    # Keep the existing complaint-type fallback for missing or other descriptors.
    pothole = (df["complaint_type"].eq("Street Condition") &
               df["descriptor"].astype("string").str.strip().str.casefold().eq("pothole")).fillna(False)
    df.loc[pothole, "severity"] = SEVERITY["Pothole"]
    if severity_profile == "v3":
        overrides = df["descriptor"].astype("string").str.strip().str.casefold().map(HAZARD_SEVERITY)
        df["severity"] = overrides.fillna(df["severity"])
    df["severity_profile"] = severity_profile
    month = df["created_date"].dt.month
    df["weather"] = month.map({12: 1.4, 1: 1.4, 2: 1.4, 3: 1.2,
                               4: 1.2, 11: 1.2}).fillna(1.05)
    df["impact"] = df["borough"].map(IMPACT)
    df["accessibility"] = df["borough"].map(ACCESS)
    df["complaints"] = df["borough"].map({b: float(v) for b,v in calibration.items()})
    df = score_dataframe(df)
    df["scoring_version"] = SCORING_VERSION
    df["feature_version"] = SEVERITY_VERSIONS[severity_profile]
    return df
