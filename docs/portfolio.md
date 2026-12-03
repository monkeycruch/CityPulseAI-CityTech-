# CityPulse AI portfolio case study

**City Tech team research prototype** · Python, FastAPI, JavaScript, and Docker

**[Open the live synthetic dashboard](https://citypulse-ai-demo.onrender.com/)**

When a 311 complaint lacks coordinates or enough information to calculate a score, a potential hazard can still merit review. CityPulse AI keeps two decisions visible in the dashboard. Eligible reports receive numerical priorities, while independent hazard and emergency flags remain available even when a report has no score.

## What to explore

| Dashboard view | What it shows |
|---|---|
| Map and score inspector | Trace a priority score to severity and weather, facility impact, complaint history, and accessibility. |
| Review queue and exclusions | Follow numerical and hazard triggers, then inspect an excluded report's reason and flags. |
| Allocation and provenance | Compare how the formula allocates urgent tiers across source boroughs and identify the artifacts behind the results. |

## Dashboard gallery

All screenshots use the bundled fictional reports and schematic geography.

![Desktop overview with report counts, incident map and the score breakdown for a fictional excavation](images/synthetic-overview.png)

**Desktop overview.** The inspector breaks down the fictional excavation's score and shows its independent review flags.

![Data-quality backlog showing an excluded fictional report with a missing coordinate pair and active hazard and emergency flags](images/synthetic-exclusion.png)

**Data-quality backlog.** The missing coordinate pair leaves the report unscored. Its hazard and emergency flags remain visible.

<img src="images/synthetic-mobile.png" alt="Narrow-screen dashboard with navigation, synthetic cohort counts and the top of the incident map" width="390">

## Team and individual contributions

Mohammed Imad and Ronny Yeap developed the original project for CET4973, Intro to Artificial Intelligence, at New York City College of Technology, CUNY, with mentorship from Prof. Benito Mendoza-Garcia.

Ronny's subsequent work spans three areas.

- Built the standalone NYC 311 ingestion and deterministic scoring pipeline. [Pipeline implementation](https://github.com/monkeycruch/CityPulseAI-CityTech-/commit/614a9644af921c953979467ee153a1861b780544)
- Implemented guarded cohort acquisition and reproducible offline evaluation, with audit records for scored and excluded reports. [Acquisition and evaluation implementation](https://github.com/monkeycruch/CityPulseAI-CityTech-/commit/8b988bb97269f9a6fd193cb05dfad977b5818d41)
- Built the read-only FastAPI dashboard and added a portable fictional dataset and an isolated public Docker entry point. [Dashboard implementation](https://github.com/monkeycruch/CityPulseAI-CityTech-/commit/adce7c7ff50849bb839dffd43225478fb009fe9c) · [Synthetic Docker implementation](https://github.com/monkeycruch/CityPulseAI-CityTech-/commit/8183f948870817dbbf58768ceb6c214a6ec82b88)

## Development evidence

From November 1–14, 2026, the frozen pipeline scored 5,283 of 6,156 reports. All 873 exclusions retained their reasons and unassigned scores and tiers. Of those excluded reports, 16 still triggered hazard review. The results measure review workload under the prototype rules. Field evidence is needed to establish actual urgency and repair outcomes. [November demo and interpretation](local-demo.md#interpretation-and-outstanding-validation)

[Explore the architecture](architecture.md) · [Run the synthetic demo locally](local-demo.md#portable-synthetic-demonstration)
