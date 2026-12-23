# Submission checklist (tick in a PR as we go)

Last updated 23 Dec 2026, after the finale. Boxes still open are things not done or not recorded in this repo.

## Prototype
- [x] Round 1 problem, nature lens, temporal KG, danger/safe model, GIRA, verified reconciliation kept
- [x] simulator with separate physical state (`PhysicalTruth`, test `test_planner_cannot_see_physical_truth`)
- [x] public dataset origin + transformations documented (`docs/DATASETS.md`, manifest)
- [x] graph retrieves real event evidence (`test_retrieval_filters_sku_and_lookback`)
- [x] danger/safe signals computed by code, hypotheses from observable evidence
- [x] GIRA runs real CP-SAT, budget + accessibility enforced, matches brute force on 150 random cases
- [x] counts trigger replanning, reconciliation + approval, stale and duplicate corrections blocked
- [x] hosted app opens without install: https://immunex-nexus-comp-uope22.streamlit.app

## Testing
- [x] normal scenario, stress scenario, fair baselines on the same data
- [x] independent risk + greedy bundle comparisons
- [x] held-out seeds 100-109, configs recorded, results in CSV, 4 KPIs
- [x] unresolved cases + limitations reported
- [x] automated tests run (`python -m pytest -q`)
- [x] results still valid on the final code (nothing in the engine, config or data changed since the benchmark commit `d64875a`)
- [ ] physical shelf runs P01-P08 logged (`docs/PHYSICAL_SHELF.md`), not run yet

## Report (max 5 pages + refs, one PDF)
- [x] six sections, evidence since Round 1, architecture diagram + simpler-method paragraph
- [x] nature lens + where the analogy breaks
- [x] results tables copied from `results/` (or regenerate with `scripts/report_tables.py`)
- [x] 4 KPIs + five-model snapshot
- [x] dataset, library, AI disclosures, real member contributions, privacy note
- [x] every number traceable

## Video (max 5 min, screen + voice)
- [ ] problem, solution, live prototype (> half the time), normal + stress results, limitations
- [ ] plays from the Drive folder

## Packaging
- [x] `SUBMISSION_README.md` has the live app link
- [x] commit hash in `SUBMISSION_README.md`
- [ ] Drive folder: report PDF, README, source zip, video, "anyone with the link can view"
- [ ] checked in incognito, logged out
- [ ] portal submission done before 14 Dec 11:59 PM, keep the acknowledgement
