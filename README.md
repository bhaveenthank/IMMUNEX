# IMMUNEX

[![tests](https://github.com/bhaveenthank/IMMUNEX/actions/workflows/tests.yml/badge.svg)](https://github.com/bhaveenthank/IMMUNEX/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-0F5C69.svg)](LICENSE)
[![live demo](https://img.shields.io/badge/live%20demo-open%20the%20app-EC6A43.svg)](https://immunex-nexus-comp-uope22.streamlit.app)

**Finds misplaced warehouse stock by counting the bins that belong together. Inspired by how the immune system decides what is dangerous.**

🥈 **1st Runner-up, NEXUS 2026 Ideathon** (organised by the Rotaract Club of University of Moratuwa) · **Team Errorists**

### Try it: https://immunex-nexus-comp-uope22.streamlit.app

No login needed. It's on free hosting, so if nobody opened it for a while it goes to sleep. Click the wake up button and give it a minute.

![Control Centre](docs/images/control_centre.jpg)

## The problem

An order needs 50 USB cables. The system says there are 80 in stock. The picker goes to bin A12 and finds only 40.

| Bin | System says | Really on the shelf |
|---|---:|---:|
| A12 | 60 | 40 |
| B08 | 20 | 40 |
| **Total** | **80** | **80** |

Someone moved 20 units from A12 to B08 and the move was never confirmed. The total still matches, so a stock report shows nothing wrong, but both bins are wrong.

The usual way is to rank bins by risk and count from the top. That finds the shortage at A12. It doesn't tell you where the 20 units went, because nobody complains about a bin that has extra stock.

## What is different here

1. **We count linked bins together.** A lost transfer can only be proven by checking both ends. Our planner gives no credit for checking half of an explanation.
2. **Danger and safe signals, not only alarms.** A failed pick raises the risk of a record. A recent matching count lowers it, until the stock moves again. This comes from the Danger Model in immunology.
3. **Every suggestion has evidence.** An event graph links the picks, scans and transfers around a problem and builds competing explanations, each with the counts that would test it.
4. **It learns from real counts.** The risk model refits every day from verified results. Five minutes a day go to random checks so it doesn't only learn from its own choices.
5. **Software never edits stock by itself.** It needs a physical count, a supervisor's approval, and a record that hasn't changed since the count.

No LLMs, no GPU and no paid APIs in the product. It runs on a laptop.

## How it works

```mermaid
flowchart LR
    A[Warehouse events] --> B[Ledger<br/>SQLite]
    B --> C[Risk model<br/>danger vs safe]
    C --> D[Event graph<br/>4 hops, 7 days]
    D --> E[Explanations]
    E --> F[GIRA planner<br/>CP-SAT]
    F --> G[Blind counts<br/>by staff]
    G --> H[Supervisor<br/>approval]
    G -. replan after every count .-> F
    G -. daily learning .-> C
```

- **Risk model:** logistic regression with sign limits, so a danger signal can only push the score up and a safe signal can only push it down. Signals lose half their strength every 24 hours. A failed pick or a score of 0.6 opens a case.
- **Event graph:** follows the same product only, up to 4 hops, over the last 7 days, using only events that were already received.
- **GIRA** (Graph-based Immune Response Allocation): picks the set of counts that completes the most valuable explanations inside the time budget. A shared count is paid for once and waiting orders add urgency. Solved with OR-Tools CP-SAT with a 5 second limit.
- **Reconciliation:** paired corrections are applied together. Stale and duplicate corrections are blocked and everything goes to the audit log.

The full maths and design are in the [technical report (PDF)](report/immunex_report.pdf).

| Investigation Centre | GIRA Planner |
|---|---|
| ![Investigation Centre](docs/images/investigation.jpg) | ![GIRA Planner](docs/images/gira_planner.jpg) |

## 3 minute tour of the app

1. **Simulation Lab:** click *Inject hidden transfer* (P001, A12 to B08, 20 units), then *+4 hours* twice.
2. **Simulation Lab, Failed pick tab:** send an order for 50 from A12. It comes back SHORT.
3. **Risk Intelligence:** see which signals pushed the score.
4. **Investigation Centre:** open the P001 @ A12 incident and look at the evidence and explanations.
5. **GIRA Planner:** compare the three planners, then start an inspection session.
6. **Inspection Console:** submit the counts. The plan updates after each one.
7. **Reconciliation:** approve the paired correction as supervisor. Try it as worker first, it gets refused.
8. **Evaluation & Reports:** see all the benchmark results.

Use the sidebar to move around. Reloading the browser starts a fresh demo warehouse.

## Results

Everything here is **from simulation**, not from a real warehouse. Each method got the same orders, the same faults and the same 45 minutes of counting a day, for 30 days, on 10 random seeds kept aside for testing. "Risk ranking" uses the same risk model as IMMUNEX, so what we compare is how the counts are chosen.

| | Risk ranking | IMMUNEX | Change |
|---|---:|---:|---:|
| **Normal** (2% faults) | | | |
| Cases resolved per audit hour | 1.45 | **1.78** | +22.9% |
| Wrong location records | 5.27% | **4.80%** | 8.9% lower |
| Median time to resolve | 23.3 h | **22.1 h** | 5.0% faster |
| **Stress** (5% faults, demand peak, missing data, blocked bins) | | | |
| Cases resolved per audit hour | 1.83 | **2.85** | +55.2% |
| Wrong location records | 15.37% | 15.12% | no significant difference |
| Median time to resolve | **27.1 h** | 39.6 h | 46% slower |

Across all 490 runs there were 0 incorrect and 0 unauthorised corrections.

![Ablation](report/figures/fig_ablation.png)

**What we learned, including the parts that didn't go our way**
- The gain comes from counting linked bins together. Taking out the event graph causes the biggest drop.
- A simple greedy planner that keeps the same groups does about as well as the exact solver. The difference is not significant.
- Under stress we close more cases, but the typical case waits longer.
- We met 2 of our 4 targets (record accuracy and cases per hour). Time to resolve and unnecessary checks improved only about 5%.
- With the layout and demand of a real footwear warehouse and simulated faults, the gain was 18.8% in normal conditions and 8.5% under stress. Cases also took longer to resolve there, and under stress risk ranking kept slightly fewer wrong records (4.72% vs 5.04%).

**Not done yet:** a trial in a real warehouse, the physical shelf test ([protocol](docs/PHYSICAL_SHELF.md)), and a live WMS connection. Right now it reads CSV files and uses a mock WMS.

## Run it on your computer

Needs Python 3.12.

```bash
git clone https://github.com/bhaveenthank/IMMUNEX.git
cd IMMUNEX
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Then open http://localhost:8501.

You can also load your own CSV files from the Data & Warehouse page. There is an example in `data/fixtures/example_import/`. Please don't upload confidential data to the public demo.

## Reproduce the results

```bash
python -m pytest -q                     # 45 tests
python scripts/train_risk_model.py      # starting model, dev seeds 0-9
python scripts/run_benchmark.py         # 490 runs, about 6 min on 9 cores
python scripts/run_scalability.py       # solver time vs problem size
python scripts/analyse_results.py       # summary and confidence intervals
python scripts/generate_figures.py      # report/figures
python scripts/report_tables.py         # tables and numbers for the report
```

The processed dataset is already in the repo. To rebuild it from the raw files, run `scripts/download_data.py` and then `scripts/prepare_data.py`.

## What is where

| Path | What |
|---|---|
| `app.py`, `app_pages/` | Streamlit app, 9 pages (styling is in `app_pages/ui.py`) |
| `immunex/engine.py` | the one engine used by the app, the tests and the benchmark |
| `immunex/intelligence/` | event store, event graph, signals, risk model, explanations |
| `immunex/optimization/` | GIRA, greedy, brute force, risk ranking, replanning |
| `immunex/operations/` | corrections, roles, version and duplicate checks |
| `immunex/simulator/` | warehouse, events, faults, hidden physical stock, mock WMS |
| `immunex/ingestion/` | CSV import and checks, footwear dataset adapter |
| `evaluation/`, `scripts/` | baselines, KPIs, statistics, benchmark scripts |
| `config/` | all assumptions and scenarios |
| `results/` | raw outputs behind every number above |
| `report/` | technical report, figures, tables |
| `docs/` | plan, datasets, deployment, shelf test protocol |

**Built with** Python, SciPy, NetworkX, Google OR-Tools, SQLite, Streamlit and Plotly.

## Team Errorists

| Member | Role |
|---|---|
| **Lakshigan Jeyanth** (team lead) | coordination, system testing, error analysis and debugging, UI/UX polish |
| **Bhaveenthan Kajanikanth** | simulator, event graph, risk model, GIRA planner, reconciliation, benchmark |
| **Pathimilan Paraparan** | backend testing, baseline comparison, technical report, demo video |

## What's next

We are looking for a distributor who would try IMMUNEX in one warehouse zone for a few weeks. If you know one, open an [issue](https://github.com/bhaveenthank/IMMUNEX/issues) and say hi.

## Data, disclosures and license

- **Dataset:** Furlan de Assis, R. (2024), *Order Picking Dataset from a Warehouse of a Footwear Manufacturing Company*, Mendeley Data V1, [doi:10.17632/pf2w725pw3.1](https://doi.org/10.17632/pf2w725pw3.1), CC BY 4.0. We used a subset, derived the SKUs and dropped some columns. Details in [docs/DATASETS.md](docs/DATASETS.md).
- **AI tools we used while building:** [AI_USAGE.md](AI_USAGE.md)
- **Libraries and methods:** [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- **Privacy:** we score stock records and shelves, never people.
- **License:** [MIT](LICENSE)
