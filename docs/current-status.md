# CityPulse handoff

| Item | Current state |
|---|---|
| Branch and latest published checkpoint | `feature/data-pipeline-v2` at `adce7c7ff50849bb839dffd43225478fb009fe9c` (checkpoint four, local FastAPI backend and dashboard). Independent GitHub review of this checkpoint has not been reported. |
| Active work | Repository instructions and skills prepared for review. Phase 3 implementation has not started. |
| Verified baseline | Python 3.11.9; 79 tests passed with zero skips, failures or errors. Desktop and mobile browser acceptance passed with zero external page requests. The 17 demo wheel pins verified and all 23 pre-demo package versions were preserved. |
| Frozen engine | `acs2024-tract-relative-v1`; October citywide calibration, V3 severity, ERA5, hybrid facility baseline 1.5, fixed ACS references, equal weights, cap 2, flagged neutral fallback and existing tier thresholds. Preserve the numerical tier alongside the independent review flags. |
| Development results | November weeks 1 and 2 only. Combined: 6,156 raw, 5,283 scored, 873 excluded, 1,340 scored reviews plus 16 excluded hazard reviews. Bronx DIR is 39591/49513, below 0.80. [Local demo and archive requirements](local-demo.md) |
| Reserved validation | December 6–13, 2026, end-exclusive in NYC. Unopened. The superseded November 15–22 proposal has unresolved independence. [Historical assessment](development-validation-checkpoint.md) |

**Next decisions.** Review this local tooling and checkpoint four. Obtain a Phase 3 scope before implementation. Before any separately authorized December capture, verify live Socrata cursor compatibility on an appropriate unreserved source and obtain independent human review of provider availability, including delayed ERA5 coverage. The cutoff alone does not authorize access. RF and XGBoost remain deferred.

At a milestone, replace stale entries with the verified checkpoint, test scope and outstanding decisions. Keep detailed commands and provenance in their existing guides.
