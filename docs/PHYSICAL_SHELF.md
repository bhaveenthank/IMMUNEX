# Physical shelf check (small, controlled, optional but worth it)

Goal: show that counts typed in from a real shelf go through the same planning, replanning and approval code. This is a demo-scale check, not a field trial.

## Setup
- 6-12 labelled spots (a bookshelf or a few boxes is fine), 2-3 product types (any boxes).
- Labels: `python scripts/make_labels.py A11 A12 A13 B07 B08 B09 --skus P001 P002 P003`, print `report/labels/labels.png`.
- One laptop running the app (`streamlit run app.py`), one phone for scanning labels.
- Roles: a **controller** who secretly causes the fault, and an **operator** who only uses IMMUNEX and does the counts. The operator must not know what the controller did.

## Cases
| Case | What the controller does physically | What IMMUNEX should do |
|---|---|---|
| P01 | correct move, recorded | nothing / safe signal, no correction |
| P02 | moves 20 from A12 to B08, transfer never confirmed | transfer hypothesis, counts A12 + B08, paired correction |
| P03 | puts stock in the bin next to the right one | adjacent misplacement hypothesis |
| P04 | posts the same receipt twice in the app | duplicate posting hypothesis + review |
| P05 | move confirmed late | holds the correction while the transfer is fresh |
| P06 | destination shelf "blocked" | blocked bin is never planned, replans |
| P07 | source count matches | transfer hypothesis gets contradicted, replans |
| P08 | moves stock after the count, before approval | approval rejected as stale, recount needed |

For each run write down: date, case, what was done, counts entered, what IMMUNEX proposed, did the safeguard work (yes/no), minutes taken. Put it in `results/physical_shelf_log.csv` (columns: date, case, run, operator_counts, proposal, safeguard_ok, minutes, notes). Use the "Physical (type the count)" mode on the Inspection Console.

No photos of people, no names in the log. Only fill the log with what really happened.
