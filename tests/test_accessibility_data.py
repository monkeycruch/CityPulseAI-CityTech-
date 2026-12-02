import unittest

import numpy as np
import pandas as pd

from accessibility_data import ACTIVE, INDICATORS, ORIGINAL, enrich, indicator_score, reference_values
from scoring_formula import score_dataframe


REFS = {"age65": {"pct": 20.}, "disability": {"pct": 10.}}


def fixture():
    return score_dataframe(pd.DataFrame({
        "unique_key": ["003", "001", "002"], "age65_pct": [20., 0., None],
        "disability_pct": [10., 80., 5.], "age65_pct_moe_derived": [2., 1., None],
        "disability_pct_moe_derived": [3., 33., 7.], "severity": 4., "weather": 1.1,
        "impact": 1.9, "complaints": .88, "accessibility": .9,
        "hazard_review_required": [False, True, True], "borough": "Manhattan",
        "borough_mismatch": [True, False, False], "calibration_id": "october",
        "impact_baseline": 1.5, "feature_version": "original",
    }))


class AccessibilityTests(unittest.TestCase):
    def test_reference_weights_use_population_once_per_tract(self):
        tracts = pd.DataFrame(index=["a", "b", "c"])
        for name in INDICATORS:
            tracts[name+"_count"] = [7, 12, 0]
            tracts[name+"_denominator"] = [11, 200, 0]
            tracts[name+"_pct"] = [700/11, 6., np.nan]
        refs = reference_values(tracts)
        self.assertEqual(refs["age65"], dict(numerator=19, denominator=211, pct=1900/211))
        with self.assertRaises(ValueError):
            reference_values(pd.concat([tracts, tracts]))

    def test_reference_zero_and_aggregate_cap(self):
        data = pd.DataFrame({"age65_pct": [20, 0, 80, 60], "disability_pct": [10, 0, 0, 0]})
        score, fallback = indicator_score(data, REFS, "equal_weight")
        self.assertEqual(score.tolist(), [1., 0., 2., 1.5])
        self.assertFalse(fallback.any())
        for name in ACTIVE:
            self.assertEqual(indicator_score(data, REFS, name)[0].iloc[0], 1.)

    def test_missing_indicators_and_genuine_neutral(self):
        data = pd.DataFrame({"age65_pct": [None, 5., None, 20.],
                             "disability_pct": [5., None, None, 10.]})
        for method, expected in [("equal_weight", [True, True, True, False]),
                                 ("age_only", [True, False, True, False]),
                                 ("disability_only", [False, True, True, False])]:
            score, fallback = indicator_score(data, REFS, method)
            self.assertEqual(fallback.tolist(), expected)
            self.assertTrue(score[fallback].eq(1).all())

    def test_exploratory_bounds_clip_and_missing_moe(self):
        data = fixture()
        data["age65_pct"] = [99., 0., np.nan]
        data["age65_pct_moe_derived"] = [101., np.nan, np.nan]
        refs = {"age65": {"pct": 100.}}
        low, _ = indicator_score(data, refs, "age_only", -1)
        high, flags = indicator_score(data, refs, "age_only", 1)
        self.assertEqual((low[0], high[0]), (0., 1.))
        self.assertTrue(np.isnan(high[1]))
        self.assertFalse(flags[1])
        self.assertEqual(high[2], 1.)
        self.assertTrue(flags[2])

    def test_invalid_inputs(self):
        for value in [-1, 100.01, np.inf, "incorrect"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                enrich(fixture().assign(age65_pct=value), REFS)
        for ref in [0., -1., np.nan, np.inf, 101.]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                indicator_score(fixture(), {"age65":{"pct":ref}}, "age_only")
        with self.assertRaises(ValueError):
            enrich(fixture().assign(disability_pct_moe_derived=-1), REFS)
        with self.assertRaises(ValueError):
            enrich(fixture().assign(unique_key="one"), REFS)
        with self.assertRaises(ValueError):
            enrich(enrich(fixture(), REFS), REFS)

    def test_input_and_all_unrelated_columns_preserved_and_deterministic_by_id(self):
        original = fixture()
        untouched = original.copy()
        result = enrich(original, REFS)
        pd.testing.assert_frame_equal(original, untouched)
        pd.testing.assert_frame_equal(result[original.columns.difference(ORIGINAL)],
                                      original.set_index("unique_key", drop=False)[original.columns.difference(ORIGINAL)])
        for col in ORIGINAL:
            self.assertEqual(result[col + "_original"].tolist(), original[col].tolist())
        repeated = enrich(original.iloc[::-1], REFS)
        pd.testing.assert_frame_equal(result.sort_index(), repeated.sort_index())
        self.assertTrue(result.loc["001", "age65_moe_exceeds_estimate"])
        self.assertTrue(pd.isna(result.loc["002", "age65_moe_exceeds_estimate"]))

    def test_disagreement_sensitivity_and_shared_cutoffs(self):
        data = fixture().assign(age65_pct=40., disability_pct=20., weather=1., severity=4.,
                                complaints=.42, impact=2.)
        primary = enrich(data, REFS)
        alt = enrich(data, REFS, neutral_mismatch=True)
        self.assertEqual(primary.priority_tier.tolist(), ["Critical"]*3)
        self.assertEqual(alt.priority_tier.tolist(), ["High", "Critical", "Critical"])
        self.assertEqual(alt.priority_score.iloc[0], 7.42)
        self.assertEqual(alt.neutralized_disagreement.tolist(), [True, False, False])
        self.assertFalse(alt.missing_estimate_fallback.any())
