import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import evaluate_cohort as ev
from scoring_formula import score_dataframe


class EvaluationTests(unittest.TestCase):
    def test_transition_matrix_has_every_cell_and_pairs_ids(self):
        old = pd.Series(ev.TIERS*4, index=range(16))
        new = pd.Series([t for t in ev.TIERS for _ in range(4)], index=old.index)
        matrix = ev.transitions(old.sample(frac=1, random_state=21),new)
        self.assertEqual(matrix,{t:{u:1 for u in ev.TIERS} for t in ev.TIERS})
        matrix = ev.transitions(old.iloc[:1],new.iloc[:1])
        self.assertEqual(sum(sum(row.values()) for row in matrix.values()),1)
        self.assertEqual(len(matrix["Critical"]),4)

    def test_dir_threshold_and_missing_reference(self):
        # 7996/10000 vs 1 gives exactly 0.7996, which displays as 0.80 at two decimal places.
        sample = pd.DataFrame(dict(borough=["Bronx"]*10000+["Manhattan"],hazard_review_required=False))
        tiers = pd.Series(["High"]*7996+["Low"]*2004+["Critical"])
        row = ev.allocation(sample,tiers)[0]
        self.assertEqual((row["dir_fraction"],row["dir_status"]),("1999/2500","below_0.80"))
        tiers.iloc[-1]="Low"
        self.assertIsNone(ev.allocation(sample,tiers)[0]["dir"])

    def test_sensitivity_leaves_primary_intact_and_accounts_for_missing_margins(self):
        refs = {k:{"pct":50.} for k in ev.access.INDICATORS}
        frame=pd.DataFrame(dict(age65_pct=[0.,99.,None],disability_pct=[0.,99.,5.],
                    age65_pct_moe_derived=[10.,None,None],disability_pct_moe_derived=[5.,5.,3.],
                    severity=4.,weather=1.,impact=1.5,complaints=1.,borough_mismatch=[True,False,False],
                    hazard_review_required=[False,True,True]),index=["001","002","003"])
        frame["accessibility"],_ = ev.access.indicator_score(frame,refs,"equal_weight")
        primary=score_dataframe(frame)
        before=primary.copy(deep=True)
        with patch.object(ev.access,"enrich",side_effect=AssertionError("double enrichment")):
            result=ev.sensitivity(primary,refs)
        for key in ("minus_margin","plus_margin"):
            self.assertEqual([result[key][k] for k in ("available","unavailable","flagged_unavailable")],[2,1,1])
        self.assertEqual(result["minus_margin"]["changed_scores"],0)
        self.assertEqual(result["neutral_disagreement"]["changed_scores"],1)
        pd.testing.assert_frame_equal(primary,before)

    def test_all_excluded_schema(self):
        scored=pd.DataFrame(columns=["priority_score","priority_tier","hazard_review_required","emergency_review_required"])
        excluded=pd.DataFrame([dict(source_borough="Queens",complaint_type="Street Condition",descriptor="Cave-in",
                     hazard_review_required=True,emergency_review_required=True,latitude_status="missing",
                     longitude_status="missing",exclusion_reason="unusable_coordinate_pair",
                     coordinate_finding="both_missing",match_status="missing_coordinates")])
        result=ev.metrics(scored,excluded,{})
        self.assertEqual(result["workload"]["triggered_reviews"],1)
        self.assertIsNone(result["workload"]["urgent_rate"])
        self.assertEqual(result["sensitivity"]["minus_margin"]["available"],0)
        self.assertEqual(result["exclusions"]["borough"][0]["exclusion_rate"],1)

    def test_bad_pin_and_partial_inventory_fail_before_loading_rows(self):
        with tempfile.TemporaryDirectory(dir=ev.ROOT/"output") as tmp:
            root=Path(tmp)
            summary=dict(start="2026-11-01",end_exclusive="2026-11-08",purpose="development",
                         checkpoint=ev.COMMIT,output_sha256={})
            file=root/"summary.json"
            file.write_text(json.dumps(summary))
            for pin in ("0"*64,ev.access.digest(file)):
                with self.subTest(pin=pin),self.assertRaises(ValueError):
                    ev.read_run(root,pin,(date(2026,11,1),date(2026,11,8)),"development",{})

    def test_full_replay_matches_frozen_experiments_and_output_hashes(self):
        root=ev.ROOT/"output"
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            output=Path(tmp)/"report"
            results=ev.evaluate(output)
            manifest=json.loads((output/"manifest.json").read_text())
            for name,h in manifest["files"].items():
                ev.verified_bytes(output/name,h)
            self.assertEqual(set(results["comparisons"]),set(ev.DEVELOPMENT))
            transitions=pd.read_csv(root/"accessibility_v1/tier_transitions.csv")
            workloads=pd.read_csv(root/"accessibility_v1/workloads.csv").set_index(["week","configuration"])
            allocations=pd.read_csv(root/"accessibility_v1/borough_statistics.csv").set_index(["week","configuration","borough"])
            counts=json.loads((ev.ROOT/"docs/development-checkpoint.json").read_text())["development_counts"]
            for expected in counts:
                period=expected["period"]
                name="development_combined" if period=="combined" else period
                metrics=results["cohorts"][name]
                for field, old in (("raw","raw"),("scored","scored"),("excluded","unscored"),("urgent","numerical_urgent"),
                                   ("scored_reviews","scored_reviews"),("triggered_reviews","combined_triggered"),
                                   ("excluded_hazards","unscored_hazard_reviews"),("hazard_flags","combined_hazards"),
                                   ("emergency_flags","combined_emergency")):
                    self.assertEqual(metrics["workload"][field],expected[old])
                for before,after,matrix in [("borough","equal_weight",metrics["transitions"])]+[
                        ("equal_weight","equal_weight__"+suffix,metrics["sensitivity"][scenario]["transitions"])
                        for scenario,suffix in (("minus_margin","lower"),("plus_margin","upper"),
                                                ("neutral_disagreement","neutral_mismatch"))]:
                    archived=transitions.query("week == @period and before == @before and after == @after")
                    self.assertEqual(matrix,archived.set_index("from_tier")[ev.TIERS].to_dict("index"))
                for scenario,suffix in (("minus_margin","lower"),("plus_margin","upper"),("neutral_disagreement","neutral_mismatch")):
                    row=workloads.loc[(period,"equal_weight__"+suffix)]
                    for field in ("urgent","flagged_below_high"):
                        self.assertEqual(metrics["sensitivity"][scenario][field],row[field])
                for row in metrics["allocation"]:
                    self.assertAlmostEqual(row["dir"],allocations.loc[(period,"equal_weight",row["borough"]),"dir_vs_manhattan"])
                point=workloads.loc[(period,"equal_weight")]
                self.assertEqual(metrics["demographics"][0]["cap"],point["cap"])
                self.assertEqual(metrics["demographics"][0]["missing_estimate_fallback"],point["fallback"])

    def test_tampered_ledger_and_rehashed_wrong_queue_fail(self):
        base=ev.ROOT/"output"
        freeze=json.loads((ev.ROOT/"docs/operational-candidate-v1.json").read_text())
        window=(date(2026,11,1),date(2026,11,8))
        with tempfile.TemporaryDirectory(dir=base) as temp:
            folder=Path(temp)/"run"
            shutil.copytree(base/"validated_development_v1/week1",folder)
            path=folder/"scored_queue.csv"
            lines=path.read_bytes().splitlines(keepends=True)
            path.write_bytes(b"".join(lines[:-1]))
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                ev.read_run(folder,ev.DEVELOPMENT["week1"][2],window,"development",freeze)
            meta=folder/"summary.json"
            manifest=json.loads(meta.read_bytes())
            manifest["output_sha256"][path.name]=ev.access.digest(path)
            meta.write_text(json.dumps(manifest))
            with self.assertRaises(AssertionError):
                ev.read_run(folder,ev.access.digest(meta),window,"development",freeze)
