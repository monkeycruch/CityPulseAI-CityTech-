# NYC tract demographic preparation

Desktop snapshot `recovery_v1` · December 1, 2026 · pipeline commit `376c570`

All 5,283 development incidents intersected exactly one 2024 TIGER/Line tract. Both 2020–2024 ACS percentages were available for 5,188 incidents (98.20%). The other 95 incident rows carry their tract identifiers and missing percentages. The existing hybrid scores are retained for comparison. Approval of an accessibility formula is a separate decision.

## Recovery

The desktop had no transferred output directory. We fetched new source records and froze the October calibration, raw 311 extracts, historical weather responses and one facility snapshot. Both weeks used citywide complaint normalization, severity profile V3, ERA5, descriptor hazard review and hybrid impact baseline 1.5. All dates below are in 2026 and the end is exclusive.

| Window | Raw 311 | Valid incidents | Critical | High | Medium | Low | Flagged |
|---|---:|---:|---:|---:|---:|---:|---:|
| Oct 1–Nov 1, calibration | 15,084 | 12,847 | — | — | — | — | — |
| Nov 1–Nov 8, week 1 | 3,111 | 2,674 | 412 | 301 | 380 | 1,581 | 244 |
| Nov 8–Nov 15, week 2 | 3,045 | 2,609 | 390 | 294 | 406 | 1,519 | 235 |

October complaint scores were Bronx 1.00, Brooklyn 0.95, Manhattan 0.88, Queens 0.97 and Staten Island 1.82. All five calibration values, both sets of tier totals and the 479 flags match the supplied laptop aggregates. All flagged reports were High or Critical. Original laptop files were unavailable for record-level comparison. The January 1–16 and March 1–16 training windows are recorded for future recovery. This run regenerated October and the two development weeks. [Snapshot and file hashes](../output/recovery_v1/manifest.json)

## Demographic indicators

We used the official bulk files. Before extraction, the preparation script checked the universes, total rows and every numerator line against the Census Bureau's 2024 five-year table definitions. B01001 uses total population (001) and sums lines 020–025 and 044–049, the six age bands beginning at 65 for each sex. B18101 uses the civilian noninstitutionalized population (001) and sums the 12 “With a disability” lines, 004, 007, 010, 013, 016, 019, 023, 026, 029, 032, 035 and 038. The export retains the original E and M cells as well as separate derived counts, denominators, percentages and margins. [Verified definitions](../output/preparation/selected_definitions.csv) · [Official table shells](https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/documentation/ACS20245YR_Table_Shells.txt)

The **citywide population-weighted references** are the sum of the relevant tract numerators divided by the sum of their corresponding denominators. Age 65+ is **16.55%** (1,404,296 of 8,483,844 residents). Disability is **12.42%** (1,046,747 of 8,429,077 civilian noninstitutionalized residents). The two indicators have different population bases and can include the same person.

| Borough | TIGER tracts | Valid age / disability | Median tract age 65+ | Median tract disability |
|---|---:|---:|---:|---:|
| Bronx | 361 | 348 / 347 | 13.44% | 16.17% |
| Brooklyn | 805 | 779 / 778 | 15.40% | 10.67% |
| Manhattan | 310 | 304 / 303 | 17.26% | 9.77% |
| Queens | 725 | 690 / 690 | 16.94% | 10.15% |
| Staten Island | 126 | 122 / 122 | 17.17% | 10.85% |
| **NYC** | **2,327** | **2,243 / 2,240** | **15.92%** | **11.13%** |

Each tract with a positive denominator and complete estimates contributes once to the following distribution.

| Indicator | Min | 10th | 25th | Median | 75th | 90th | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| Age 65+ | 0% | 8.00% | 11.37% | 15.92% | 21.10% | 26.22% | 100% |
| Disability | 0% | 5.76% | 8.13% | 11.13% | 15.10% | 20.20% | 100% |

All three inputs contained 2,327 unique NYC tract GEOIDs. Every polygon passed geometry validation. Both ACS sources covered every polygon. The selected source cells contained no negative sentinels or unavailable values. A zero denominator made age undefined for 84 tracts and disability undefined for 87, including the same 84. Those cases are distinct from observed zero percentages in 15 age tracts and 10 disability tracts. [Full distributions by borough](../output/preparation/distributions.csv) · [Tract data and published source cells](../output/preparation/tract_demographics.csv)

### Sampling uncertainty

The margins on the percentage columns are **derived approximate 90% margins**, in percentage points. The calculation combines numerator-cell margins by root-sum-of-squares, counting the largest zero-count margin once. For proportion p and denominator D, the percentage margin is 100 × √(M_num² − p²M_den²) / D. A negative radicand uses the Census ratio approximation with a plus sign. The export identifies that fallback by tract. Missing component estimates invalidate the percentage, and missing margins invalidate the derived margin. [Census handbook on derived estimates](https://www.census.gov/content/dam/Census/library/publications/2018/acs/acs_general_handbook_2018_ch08.pdf) · [2020–2024 guidance on zero-count margins](https://www2.census.gov/programs-surveys/acs/replicate_estimates/2024/documentation/5-year/2020-2024_Variance_Replicate_Table_Documentation.pdf)

| Indicator | Tracts with percentage margin | Median margin | 90th percentile margin | Margin exceeds estimate | Ratio fallback |
|---|---:|---:|---:|---:|---:|
| Age 65+ | 2,243 | ±4.24 pp | ±7.56 pp | 39 | 37 |
| Disability | 2,240 | ±3.91 pp | ±6.64 pp | 41 | 8 |

## Geographic matching

We filtered state 36 to county codes 005, 047, 061, 081 and 085, retained the 11-digit GEOID as a string, and transformed incident coordinates from WGS 84 to the polygon CRS (EPSG:4269). Point–polygon intersection includes boundary candidates. Multiple candidates leave the assigned GEOID empty and retain all candidate IDs. The audit preserves the source borough and the tract borough separately.

| Measure | Week 1 | Week 2 |
|---|---:|---:|
| Raw rows retained in audit | 3,111 | 3,045 |
| Raw rows with invalid or missing coordinates | 437 | 436 |
| Development rows retained | 2,674 | 2,609 |
| Unique tract match | 2,674 (100%) | 2,609 (100%) |
| Valid coordinates with no polygon / ambiguous matches | 0 / 0 | 0 / 0 |
| Duplicate incident rows, raw or development | 0 | 0 |
| Source borough differs from tract borough | 4 | 4 |
| Missing age 65+ / disability | 41 / 44 | 50 / 51 |
| Both percentages available | 2,630 (98.35%) | 2,558 (98.05%) |

The weeks share zero incident IDs. Of the eight borough disagreements, seven reports list the Bronx and intersect Manhattan, and one lists Brooklyn and intersects Queens. None was reassigned in the baseline. The 44 and 51 development incidents missing either percentage lie in 25 and 29 distinct tracts, respectively. For each week, the exported development rows matched the hybrid input on every original column, including scores, tiers and hazard flags. [Coverage audit](../output/preparation/coverage.json) · [Week 1 rows](../output/preparation/week1_development.csv) · [Week 2 rows](../output/preparation/week2_development.csv)

## Reproduction and verification

Run from the project root. Reuse the named snapshot for offline replay. Use a fresh snapshot directory for an intentional re-fetch. The Census cache records URLs, UTC retrieval dates, byte sizes and SHA-256 hashes. Re-running the cache step validated all four files locally. [Census source manifest](../output/census_cache/manifest.json)

```powershell
.\.venv\Scripts\python.exe -B cache_census.py
.\.venv\Scripts\python.exe -B recover_development.py output/recovery_v1
.\.venv\Scripts\python.exe -B prepare_tracts.py output/recovery_v1 output/preparation
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Python 3.11.9 ran **35 passing regression tests**: the original 32 and three new tests covering sentinel and missing values, variance calculations, ambiguous and unmatched coordinates, duplicate incident IDs and borough disagreement. The virtual environment passed `pip check`. GeoPandas 1.2.0, Shapely 2.2.0, pyproj 3.7.2, pyogrio 0.13.0 and packaging 26.4 were installed into the project virtual environment. [Separate geospatial requirements](../requirements-geo.txt) · [Recorded versions](../output/preparation/versions.json)
