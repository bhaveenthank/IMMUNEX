# IMMUNEX - NEXUS 2026 Round 2
Team Errorists · 1st Runner-up, NEXUS 2026 Ideathon

## Working prototype
App: **https://immunex-nexus-comp-uope22.streamlit.app**
Access: no login needed. Each visitor gets their own demo warehouse, nothing is shared.

## Recommended walkthrough (about 3 minutes)
1. **Simulation Lab** (sidebar): click *Inject hidden transfer* (P001, A12 -> B08, 20 units).
2. Click *+4 hours* twice (past the grace period).
3. Tab *Failed pick*: send the order (P001, A12, 50). It comes back SHORT.
4. **Risk Intelligence**: see the danger and safe signals and their contributions.
5. **Investigation Centre**: pick the A12 incident, see the evidence graph and the competing explanations.
6. **GIRA Planner**: compare GIRA with independent risk ranking under the budget, then *Start an inspection session*.
7. **Inspection Console**: submit the counts (simulation mode, or type them in physical mode). The plan updates after each count.
8. **Reconciliation**: approve the paired correction as *supervisor* (try *worker* first, it is refused, or *simulate a receipt* first to see a stale count rejected).
9. **Evaluation & Reports**: measured normal and stress results, paired comparisons, downloads.

Use the sidebar to move between pages. Reloading the browser starts a fresh warehouse.

## Source and reproducibility
Source: https://github.com/bhaveenthank/IMMUNEX (public)
Round 2 version: commit `b165fee` (main as it was on 12 Dec 2026, before the 14 Dec deadline)
Results: `results/` (runs.csv, daily.csv, paired_comparisons.csv, summary.csv, scalability.csv, run_manifest.json)

Data: public footwear warehouse dataset (CC BY 4.0) for layout, SKUs and demand, plus our own synthetic operations and faults. The app uses a mock WMS, it does not connect to a live warehouse system.

Optional local run: `pip install -r requirements.txt` then `streamlit run app.py`. Reviewers do not need to install anything.
