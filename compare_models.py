"""Offline comparison of formula-label imitation models; not production inference."""
import argparse
import json
from pathlib import Path
import pandas as pd
from clean_data import clean_311
from feature_engineering import NORMALIZATIONS, calibrate_complaints, engineer_features
from fairness import fairness_report
from scoring_formula import SCORING_VERSION
from feature_engineering import SEVERITY_VERSIONS

CLASSES = ["Low", "Medium", "High", "Critical"]
FEATURES = ["severity", "weather", "impact", "complaints", "accessibility"]
METHODS = NORMALIZATIONS
SEED = 42

def calibrations(train):
    return {method: calibrate_complaints(train, method) for method in METHODS}

def read_input(path):
    raw = pd.read_csv(path, dtype={"unique_key": "string"})
    if "weather_version" in raw.columns:
        raise ValueError("Historical-weather model comparison is not supported yet; use pre-weather CSVs")
    df = clean_311(raw)
    if df.empty or len(df) != len(raw):
        raise ValueError(f"{path}: expected nonempty cleaned CSV with no removed rows")
    return df

def verify_split(train, test):
    if train.empty or test.empty:
        raise ValueError("Both datasets must be nonempty")
    if train.created_date.max() >= test.created_date.min():
        raise ValueError("Training must strictly precede evaluation")
    if set(train.unique_key) & set(test.unique_key):
        raise ValueError("Training and evaluation share unique keys")

def evaluate(train, test, output, severity_profile="v2"):
    if severity_profile not in SEVERITY_VERSIONS:
        raise ValueError(f"Unknown severity profile: {severity_profile}")
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, f1_score, recall_score, confusion_matrix
    from sklearn.utils.class_weight import compute_sample_weight
    from xgboost import XGBClassifier
    verify_split(train, test)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    metrics, allocations, confusions, predictions, distributions = [], [], [], [], []
    cals = calibrations(train)
    for method, cal in cals.items():
        a, b = (engineer_features(train, cal, severity_profile),
                engineer_features(test, cal, severity_profile))
        y, truth = a.priority_tier, b.priority_tier
        seen = [c for c in CLASSES if c in set(y)]
        missing = [c for c in CLASSES if c not in seen]
        for split, labels in [("train", y), ("evaluation", truth)]:
            distributions.extend({"normalization": method, "split": split,
                                  "tier": c, "n": int((labels == c).sum())} for c in CLASSES)
        pred = {"Formula": truth.to_numpy()}
        if len(seen) >= 2:
            rf = RandomForestClassifier(n_estimators=100, max_features="sqrt",
                class_weight="balanced", random_state=SEED, n_jobs=2)
            rf.fit(a[FEATURES], y)
            pred["Random Forest"] = rf.predict(b[FEATURES])
            mapping = {c: i for i, c in enumerate(seen)}
            enc = y.map(mapping).astype(int)
            xgb = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8, reg_alpha=0.1, reg_lambda=1.0,
                random_state=SEED, n_jobs=2,
                eval_metric="mlogloss" if len(seen) > 2 else "logloss")
            xgb.fit(a[FEATURES], enc, sample_weight=compute_sample_weight("balanced", enc))
            pred["XGBoost"] = [seen[int(i)] for i in xgb.predict(b[FEATURES])]
        else:
            for model in ["Random Forest", "XGBoost"]:
                metrics.append({"normalization": method, "model": model,
                    "status": "Skipped: fewer than two training classes",
                    "missing_training_classes": ", ".join(missing)})
        supported = [c for c in CLASSES if c in set(truth)]
        for model, labels in pred.items():
            result = b.assign(priority_tier=labels)
            # Formula is the label generator, not an independently evaluated classifier.
            is_formula = model == "Formula"
            critical_n = int((truth == "Critical").sum())
            metrics.append({"normalization": method, "model": model,
                "status": "Reference labels" if is_formula else "Experimental",
                "missing_training_classes": ", ".join(missing) if not is_formula else "",
                "accuracy_vs_formula": None if is_formula else accuracy_score(truth, labels),
                "macro_f1_vs_formula": None if is_formula else f1_score(truth, labels, labels=supported, average="macro", zero_division=0),
                "critical_recall_vs_formula": None if is_formula or not critical_n else recall_score(truth, labels, labels=["Critical"], average="macro", zero_division=0),
                "critical_eval_support": critical_n,
                "high_critical_rate": result.priority_tier.isin(["High", "Critical"]).mean()})
            alloc = fairness_report(result).assign(normalization=method, model=model)
            allocations.append(alloc)
            cm = confusion_matrix(truth, labels, labels=CLASSES)
            confusions.extend({"normalization": method, "model": model, "formula_tier": actual,
                "predicted_tier": predicted, "n": int(cm[i,j])}
                for i,actual in enumerate(CLASSES) for j,predicted in enumerate(CLASSES))
            predictions.append(b[["unique_key", "borough", "descriptor", "priority_score"]].assign(
                normalization=method, model=model, formula_tier=truth, predicted_tier=labels))
    pd.DataFrame(metrics).to_csv(output / "metrics.csv", index=False)
    pd.concat(allocations, ignore_index=True).to_csv(output / "fairness.csv", index=False)
    pd.DataFrame(confusions).to_csv(output / "confusion.csv", index=False)
    pd.concat(predictions, ignore_index=True).to_csv(output / "predictions.csv", index=False)
    pd.DataFrame(distributions).to_csv(output / "class_distribution.csv", index=False)
    meta = {"train_records": len(train), "evaluation_records": len(test),
            "train_start": str(train.created_date.min()), "train_end": str(train.created_date.max()),
            "evaluation_start": str(test.created_date.min()), "evaluation_end": str(test.created_date.max()),
            "calibrations": cals, "scoring_version": SCORING_VERSION, "feature_version": SEVERITY_VERSIONS[severity_profile], "severity_profile": severity_profile,
            "seed": SEED, "features": FEATURES,
            "target": "Formula-generated priority tiers, not observed urgency",
            "evaluation": "Exploratory temporal holdout; not final independent validation",
            "warning": "Class weighting addresses tier imbalance, not geographical fairness"}
    (output / "experiment.json").write_text(json.dumps(meta, indent=2))
    return pd.DataFrame(metrics)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train", required=True)
    p.add_argument("--evaluate", required=True)
    p.add_argument("--output", default="output/model_comparison")
    p.add_argument("--severity-profile", choices=SEVERITY_VERSIONS, default="v2")
    args = p.parse_args()
    print(evaluate(read_input(args.train), read_input(args.evaluate), args.output,
                   args.severity_profile).to_string(index=False))

if __name__ == "__main__":
    main()
