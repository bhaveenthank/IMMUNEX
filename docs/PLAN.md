# IMMUNEX Round 2 plan (start to finish)

Team Errorists, NEXUS 2026 Ideathon. Deadline: **14 Dec 2026, 11:59 PM**. We want everything frozen by **13 Dec** so the 14th is only for checking and submitting early.

This file is the single place for the plan. If something changes, change it here.

---

## 1. What we are building (and what we are not)

IMMUNEX sits on top of an existing WMS and answers:

1. **Detect**: which SKU-bin records are probably wrong?
2. **Diagnose**: what might have happened (unconfirmed transfer, wrong bin, duplicate receipt...)?
3. **Investigate**: where should someone actually go and look?
4. **Optimise**: with only 45 minutes of counting a day, which checks are worth it?
5. **Verify**: what did the physical counts say?
6. **Reconcile**: fix the WMS safely (versions, roles, idempotency).
7. **Learn**: refit the risk model from verified outcomes.

Not in scope: replacing the WMS, demand forecasting, robots, route optimisation, ranking workers, auto-changing stock without a count and an approval.

The core contribution is **GIRA**: instead of counting the riskiest records one by one, choose the set of checks that *completes* the most valuable investigations within the budget (a hypergraph coverage problem solved with CP-SAT).

## 2. What the judges score (Round 2 brief) and where our effort goes

| Criterion | Marks | Where it lives in the repo |
|---|---|---|
| Working prototype | 30 | `app.py`, `app_pages/`, hosted on Streamlit Community Cloud |
| Testing & baseline results | 20 | `evaluation/`, `scripts/run_benchmark.py`, `results/` |
| Technical approach | 15 | `immunex/`, report section 02 |
| Problem understanding | 10 | report section 01, dataset profiling |
| Nature-inspired design | 10 | `immunex/intelligence/signals.py`, `risk_model.py`, nature-lens experiment |
| Feasibility, KPIs, impact | 10 | report section 05 |
| Integrity & clarity | 5 | `AI_USAGE.md`, `THIRD_PARTY_NOTICES.md`, `docs/DATASETS.md` |

Ground rules we treat as engineering requirements: build on Round 1, no fabricated data, every number has a source or is labelled an assumption, declare all third party stuff and AI use, privacy (no worker ranking), no unnecessary expensive tech, no percentage claims that didnt come out of a real run.

Three kinds of numbers, never mix them up:
- **external facts** (cited papers, the dataset),
- **design assumptions** (45 min budget, 2% fault rate, 3-4 min per count...), all in `config/*.yaml`,
- **measured results** (only from `results/*.csv`).

## 3. Data

Picked after comparing the options from our research:

| Dataset | Use | Status |
|---|---|---|
| Footwear warehouse dataset (Mendeley, DOI 10.17632/pf2w725pw3.1, CC BY 4.0) | real layout, SKU ids, demand mix, hourly pattern | **used** (semi-synthetic benchmark) |
| IMMUNEX synthetic benchmark v1 (ours) | controlled fault experiments with known ground truth | **used** (main benchmark) |
| Zenodo item picking, UCI Online Retail, OCEL 2.0 | considered | not used, so not claimed |

Why the footwear one: it is the only open one we found with real storage coordinates + picking data from an actual WMS. No public dataset has location-level inventory error labels, so discrepancies always come from our simulator, and we say so everywhere. Details: `docs/DATASETS.md`, `data/manifests/footwear_warehouse_v1.yaml`.

## 4. Architecture

```
CSV / simulator events ─► validated event store ─► temporal knowledge graph (NetworkX)
                                   │                          │
                                   ▼                          ▼
                       danger/safe signals ─► risk model ─► incidents + watchlist ─► hypotheses (templates)
                                                                                         │
                                                       GIRA (CP-SAT) ◄───────────────────┘
                                                           │
                                inspection console (count / review) ─► replanning loop
                                                           │
                              reconciliation (versions, roles, idempotency, sync hold) ─► mock WMS (SQLite)
                                                           │
                                         verified outcomes ─► daily risk model refit (memory)
```

Key decisions made while building (keep these in the report):

- **Paired replay**: the schedule (physical operations + faults) is generated once per seed and every policy replays it. Policies only differ in what they count and correct. Fair, but it doesnt model how a corrected WMS changes later order allocation. Disclosed as a limitation.
- **Physical truth is private**: only the count service and the evaluator can read it (`PhysicalTruth`). A test checks that changing reality does not change any planner feature until someone counts.
- **Event time vs ingestion time**: the planner only sees what was ingested by decision time.
- **Watchlist**: alerts open at score ≥ 0.6 or on a failed pick (Round 1 rule). With only those, GIRA almost never had more than a couple of incidents a day and the budget never bound. So records with score 0.2-0.6 also get hypotheses (but no alert). Watchlist entries can drop off when the score decays, alerts never do.
- **Risk model prior**: L2 pull towards the Round 1 illustrative weights for the first fit, then towards the fitted model in daily refits. Without it, signals that never show up in random training counts collapse to 0.
- **GIRA warm start**: CP-SAT gets the greedy plan as a hint and we never return less than greedy. Found this was needed in the scalability test (at 1000 checks CP-SAT alone, 5 s, was worse than greedy).
- **Sync hold**: no correction on a record with an unconfirmed transfer younger than 6 h, it may still be syncing.
- **Residual budget**: if the bundles are done and minutes are left, GIRA/greedy fill them with risk ranking. Same 40 + 5 exploration minutes as independent risk ranking.

## 5. Experiments (held-out seeds 100-109, dev seeds 0-9 only for training)

| Experiment | Config | Policies | Runs |
|---|---|---|---|
| Fault-rate study | synthetic, 0.5% / 2% / 5% | 6 | 180 |
| Combined stress | synthetic, 5% faults, 2x picks days 15-19, 20% transfer evidence withheld, 10% bins blocked during the peak, feed gaps | 6 | 60 |
| Semi-synthetic | footwear profile, normal + stress | 6 | 120 |
| Ablations | synthetic normal + stress: no safe signals / no graph / no feedback / no replanning | 5 | 100 |
| Nature lens | many late-but-real confirmations | risk_rank, gira, gira_no_safe | 30 |
| Scalability | random hypergraph instances 20-4000 checks | GIRA, greedy, risk ranking | 40 instances |

Baselines: random, round-robin, ABC (by pick volume), independent risk ranking (same model), greedy whole bundles (same hypotheses), GIRA. Everyone gets 45 min/day, the same count costs, the same reconciliation engine. Adaptive ones get 40 + 5 random exploration.

KPIs (the four from Round 1, definitions in `evaluation/metrics.py`):
1. location-level inventory inaccuracy % (fixed tracked set incl. empty destinations, mean of end-of-day snapshots)
2. verified fault episodes resolved per audit hour
3. median hours from fault to reconciliation (+ unresolved share, they are censored)
4. unnecessary check rate (correct records that didnt share a hypothesis with a discrepancy that day)

Stats: seed-level means, paired differences vs GIRA, 95% bootstrap CI (10k resamples, seed 2026). Never use individual transactions as replicates.

Also measured: GIRA vs greedy vs risk ranking objective on the *same* planning instance (logged during the runs), solver runtime and optimality share, top-3 hypothesis recall.

## 6. Schedule (2 Dec → 14 Dec)

| Date | Work | Owner |
|---|---|---|
| 2 Dec | repo, dataset, simulator, graph, risk, GIRA, tests, benchmark v1, app v1 | Bhaveenthan |
| 3 Dec | everyone clones, runs tests + app locally, reads `docs/PLAN.md`, picks their area | all |
| 3-4 Dec | deploy to Streamlit Community Cloud, test logged out | Bhaveenthan |
| 3-6 Dec | review the simulator assumptions and fault mix, sanity check results | member owning simulation |
| 3-6 Dec | review graph + hypotheses on real incidents in the app, add partial-transfer / return cases if needed | member owning intelligence |
| 4-7 Dec | build the physical shelf (6-12 bins, printed labels from `scripts/make_labels.py`) and run cases P01-P08 | all, 2 people per run |
| 5-8 Dec | optional: 1-2 real warehouse staff interviews with consent (anonymised) | anyone with a contact |
| 7-9 Dec | report draft in Overleaf from `report/immunex_report.tex`, numbers only from `results/` | all, one editor |
| 9-10 Dec | rerun benchmark on the final commit, regenerate figures, update report tables | Bhaveenthan |
| 10-11 Dec | record video (script in `docs/VIDEO_SCRIPT.md`), max 5 min | presenter + screen driver |
| 12 Dec | freeze: tag `round2-submission`, README link, Drive folder | Bhaveenthan |
| 13 Dec | incognito check of everything, fix only blockers | all |
| 14 Dec | submit early in the day | Bhaveenthan |

## 7. Team split

| Area | Files | Owner |
|---|---|---|
| Data + simulation | `immunex/ingestion`, `immunex/simulator`, `config/` | (fill in) |
| Graph + risk + hypotheses | `immunex/intelligence` | (fill in) |
| GIRA + baselines + evaluation | `immunex/optimization`, `evaluation/`, `scripts/` | Bhaveenthan |
| App + reconciliation + deployment | `app_pages/`, `immunex/operations`, `immunex/demo` | (fill in) |

Everyone must be able to explain their part live. Put real contributions in `CONTRIBUTIONS.md` at the end, based on the git history.

## 8. Final checklist

See `docs/SUBMISSION_CHECKLIST.md`.
