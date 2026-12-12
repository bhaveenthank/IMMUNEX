# IMMUNEX

**Immune-inspired warehouse inventory investigation, reconciliation and inspection planning.**
Team Errorists · NEXUS 2026 Ideathon, Round 2

A warehouse can have enough stock for an order and still fail the pick, because the WMS thinks the stock is in a different bin. IMMUNEX sits on top of the existing WMS and works like an immune system for the inventory records:

- **detect**: danger signals (failed picks, overdue transfers, duplicate receipts, odd scans) vs safe signals (still-valid counts, confirmed moves) -> a risk score per SKU-bin record
- **investigate**: a temporal knowledge graph links the events around a suspicious record and builds competing explanations, each with the physical checks that would test it
- **allocate**: **GIRA** picks the set of checks that *completes* the most valuable investigations inside the daily counting budget (CP-SAT), and replans after every count
- **reconcile**: verified counts become corrections, only with a supervisor, an unchanged stock version and an idempotency key
- **learn**: the risk model refits every day from verified outcomes

No LLMs, no GPUs, no paid APIs. Runs on a laptop.

## Try it

Live demo: **https://immunex-nexus-comp-uope22.streamlit.app** (free hosting, if it's been idle for a while it shows a wake up button, takes about 30 s)

Locally:
```
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Then open http://localhost:8501 in the browser.

About the look: all the styling lives in `app_pages/ui.py` (colours, cards, banner, risk tiles, feed, icons), so the pages only hold logic. Teal sidebar, coral for actions, and the warehouse risk map is one small square per bin, grey when calm going up to red at the alert threshold (0.6). Striped squares are high-level forklift bins.
Quick tour: Simulation Lab -> inject hidden transfer (P001, A12 -> B08, 20) -> +4 hours twice -> Failed pick tab, send 50 from A12 -> Investigation Centre -> GIRA Planner -> start session -> count -> finish -> Reconciliation -> approve as supervisor. Use the sidebar to move around (a browser reload starts a fresh demo warehouse).

## Reproduce the results
```
python -m pytest -q                       # 45 tests
python scripts/download_data.py           # optional, raw footwear dataset (sha256 checked)
python scripts/prepare_data.py            # optional, rebuilds data/processed/
python scripts/train_risk_model.py        # initial model from dev seeds 0-9
python scripts/run_benchmark.py           # 490 runs, ~6 min on 9 cores
python scripts/run_scalability.py         # CP-SAT runtime vs size
python scripts/analyse_results.py         # summary + paired bootstrap CIs
python scripts/generate_figures.py        # report/figures
python scripts/report_tables.py           # report/generated (tables + numbers for LaTeX)
```

## What we found (simulation, held-out seeds 100-109, from `results/`)
- Synthetic normal (2% faults): vs independent risk ranking with the same model, GIRA resolves 22.9% more fault episodes per audit hour (1.45 -> 1.78) and lowers location inaccuracy 8.9% (5.27% -> 4.80%), CIs exclude zero.
- Stress (5% faults, peak demand, missing evidence, blocked bins): +55% episodes per audit hour, but the median time to resolve gets worse (27 h -> 40 h) and inaccuracy is about the same. Real trade-off, we report it.
- GIRA vs greedy whole-bundle planning: no significant difference in the KPIs. GIRA's plans are never worse and better on 60% of stress instances, but only by ~1% in value. Most of the gain comes from the graph-built bundles (removing the graph is the biggest drop in the ablation).
- 0 incorrect and 0 unauthorised adjustments across all 490 runs.

These are simulation results (synthetic and semi-synthetic), not measured savings in a real warehouse.

## Repo map
| Path | What |
|---|---|
| `immunex/simulator/` | warehouse profiles, schedule + fault generator, private physical truth, mock WMS |
| `immunex/intelligence/` | event store, temporal graph, signals, risk model, incidents + hypotheses |
| `immunex/optimization/` | GIRA (CP-SAT), greedy, brute force, risk ranking, replanning session |
| `immunex/operations/` | reconciliation (proposals, roles, version + duplicate protection) |
| `immunex/engine.py` | the one engine used by tests, benchmark and app |
| `immunex/ingestion/` | CSV import + validation, footwear dataset adapter |
| `evaluation/` | baselines, KPIs/evaluator, benchmark job, statistics |
| `app.py`, `app_pages/` | Streamlit app (9 pages) |
| `config/` | all assumptions (base + scenarios) |
| `data/processed/` | processed footwear files, `data/manifests/` provenance + checksums |
| `results/` | generated experiment outputs |
| `report/` | LaTeX report draft, figures, generated tables |
| `docs/` | plan, datasets, deployment, video script, physical shelf protocol, checklist |

## Data
Footwear warehouse dataset: Furlan de Assis, R. (2024), Mendeley Data V1, doi:10.17632/pf2w725pw3.1, CC BY 4.0 (changed: subset, derived SKUs, dropped columns). Everything else is generated by our simulator. Details in `docs/DATASETS.md`.

## Team & disclosures
See `CONTRIBUTIONS.md`, `AI_USAGE.md`, `THIRD_PARTY_NOTICES.md`. License: MIT.
