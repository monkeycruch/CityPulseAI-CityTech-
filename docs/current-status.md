# CityPulse handoff

| Item | Current state |
|---|---|
| Branch and latest published checkpoint | `feature/data-pipeline-v2` at `e91f5e7d142d94cd7defcbcf058b91a431da91e3` (checkpoint five). Independent reviews of checkpoints four and five are complete. |
| Active work | All five Phase 3A tasks provisionally accepted. Checkpoint six is ready for staging approval. |
| Verified baseline | Python 3.11.9; 79 tests passed with zero skips, failures or errors. Desktop and mobile browser acceptance passed with zero external page requests. The 17 demo wheel pins verified and all 23 pre-demo package versions were preserved. |
| Frozen engine | `acs2024-tract-relative-v1`; October citywide calibration, V3 severity, ERA5, hybrid facility baseline 1.5, fixed ACS references, equal weights, cap 2, flagged neutral fallback and existing tier thresholds. Preserve the numerical tier alongside the independent review flags. |
| Development results | November weeks 1 and 2 only. Combined: 6,156 raw, 5,283 scored, 873 excluded, 1,340 scored reviews plus 16 excluded hazard reviews. Bronx DIR is 39591/49513, below 0.80. [Local demo and archive requirements](local-demo.md) |
| Reserved validation | December 6–13, 2026, end-exclusive in NYC. Unopened. The superseded November 15–22 proposal has unresolved independence. [Historical assessment](development-validation-checkpoint.md) |

**Checkpoint six verification.** The first full run passed 80 of 81 tests. Windows denied the final temporary snapshot rename in `test_all_excluded_has_no_weather_request` (WinError 5). Inspection found no evident handle leak or shared destination; the cause remains unconfirmed. The isolated retry passed, followed by one authorized full rerun with all 81 passing and zero skips, failures or errors. Existing frozen archive verification and final desktop/mobile acceptance evidence were reused.

**Next decisions.** Await staging approval. Before any separately authorized December capture, verify live Socrata cursor compatibility on an appropriate unreserved source and obtain independent human review of provider availability, including delayed ERA5 coverage. The cutoff alone does not authorize access. RF and XGBoost remain deferred.

**3A.5 verification.** The regression helper with `--file test_demo_api.py` passed all nine tests, including field comparisons for both November exclusion ledgers and exact map membership. Desktop/mobile `node tests/demo_browser.mjs` passed with zero external requests or JavaScript exceptions. Tested catalog, dashboard JS, CSS, API-test and browser-test blob prefixes were `b641206`, `abb880b`, `8fc017f`, `9117352` and `79b4475`.

**3A.4 verification.** Desktop/mobile `node tests/demo_browser.mjs` passed. A click at a lower-tier marker covered by a Critical marker selected the exact top incident ID. All tier counts matched archived metrics. Expand/restore and mobile control sizes passed, with zero external requests or JavaScript exceptions. Tested map JS, dashboard JS, CSS and browser-test blob prefixes were `20cd713`, `a569ec9`, `53bd99c` and `d7f746d`. API behavior was unchanged.

**3A.3 verification.** The regression helper with `--file test_demo_api.py` passed all eight tests with zero skips. `node tests/demo_browser.mjs` checked DIR bars, both reference lines and three scenario rates against the archived metrics in each cohort view. A synthetic unavailable DIR retained its reason on mobile. Browser acceptance passed with zero external requests or JavaScript exceptions. Tested JS, CSS and browser-test blob prefixes were `71f5517`, `45e7cd4` and `f15c710`.

**3A.2 verification.** The regression helper with `--file test_demo_api.py` passed all eight tests with zero skips. Desktop/mobile `node tests/demo_browser.mjs` passed against the updated localhost server with zero external page requests or JavaScript exceptions. Tested blob prefixes for API, dashboard JS, CSS, API tests and browser tests were `7ca1028`, `7bc5b9c`, `569d841`, `ff3d00a` and `c4b8e9c`. [Incident index controls and API parameters](local-demo.md#verification)

**3A.1 verification.** The regression helper with `--file test_demo_api.py` passed all seven tests with zero skips. `node tests/demo_browser.mjs` passed desktop and mobile checks against archived values, with zero external page requests or JavaScript exceptions. Tested Git blob prefixes for dashboard JS, CSS and browser checks were `619bec1`, `4be736e` and `c748e68`, respectively.
