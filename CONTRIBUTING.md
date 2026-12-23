# Working on IMMUNEX (team guide)

## First time setup
```
git clone https://github.com/bhaveenthank/IMMUNEX.git
cd IMMUNEX
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                # should be all green
streamlit run app.py
```
Raw dataset only if you need to rebuild the processed files: `python scripts/download_data.py && python scripts/prepare_data.py`.

## How we work
- `main` is always working. Dont push half done stuff straight to main.
- Make a branch per task: `git checkout -b feat/partial-transfer-template`
- Commit small, write what and why in the message.
- Open a pull request, ask one teammate to look, merge when CI is green.
- Before merging anything that changes simulation, risk, hypotheses or GIRA: run `python -m pytest -q` and `python scripts/run_benchmark.py --quick`.
- If you change anything that affects results, the final numbers must be regenerated on the final commit (`scripts/run_benchmark.py` -> `analyse_results.py` -> `generate_figures.py`).

## Golden rules
- Never type a result number into the report or slides by hand, copy from `results/`.
- Planner code must never touch `PhysicalTruth` directly (only `Engine.count` / `Engine.review`).
- Log AI tool use in `AI_USAGE.md`.
- No personal data, no worker ids in any file.

## Where things are
| Folder | What |
|---|---|
| `immunex/simulator` | warehouse profiles, schedule + fault generator, physical truth, mock WMS |
| `immunex/intelligence` | event store, temporal graph, signals, risk model, incidents + hypotheses |
| `immunex/optimization` | GIRA (CP-SAT), greedy, brute force, risk ranking, replanning session |
| `immunex/operations` | reconciliation (proposals, approval, version checks) |
| `immunex/engine.py` | ties it together, used by tests, benchmark and app |
| `evaluation/` | baselines, KPIs, benchmark job, stats |
| `scripts/` | data download/prepare, training, benchmark, analysis, figures, labels |
| `app_pages/` | Streamlit pages |
| `results/` | generated experiment outputs (committed) |
| `report/` | technical report (LaTeX + PDF) and figures |
