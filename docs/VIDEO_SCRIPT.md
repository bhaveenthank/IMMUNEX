# Demo video script (target 4:50, hard limit 5:00)

Record the real app (OBS or the OS screen recorder, 1920x1080, 30 fps, MP4). No fake screens, no sped-up solver. Rehearse twice with the same steps. Numbers below come from `results/` at commit d64875a. If you rerun the benchmark, update them from `report/generated/numbers.tex`.

| Time | Screen | Say (roughly, in your own words) |
|---|---|---|
| 0:00-0:25 | Control Centre | "A warehouse can have enough stock and still fail a pick. The WMS says 60 in A12 and 20 in B08, but someone moved 20 and never confirmed it. Total is still 80, so nobody notices, until a pick of 50 from A12 fails. That location-level mismatch is what IMMUNEX goes after." |
| 0:25-0:50 | Risk Intelligence (weights) + GIRA textbook expander | "Like the immune system, we weigh danger signals against safe context. A temporal knowledge graph builds competing explanations with the checks that would test them, and GIRA spends the limited counting time on checks that finish whole investigations, not just the riskiest single records." |
| 0:50-1:05 | Data & Warehouse | show provenance: synthetic warehouse, footwear dataset option, recorded vs physical kept apart |
| 1:05-1:20 | Simulation Lab | inject hidden transfer, +4 h twice, send the 50-unit order -> SHORT |
| 1:20-1:40 | Risk Intelligence | A12 / B08 signals: overdue transfer, failed pick, destination scan, explain contributions |
| 1:40-2:00 | Investigation Centre | graph around A12, timeline, hypotheses: unconfirmed transfer first, unknown kept |
| 2:00-2:25 | GIRA Planner | budget slider, GIRA vs risk ranking, "why these checks", block a bin and watch it replan |
| 2:25-2:45 | Inspection Console | first count (A12), hypothesis gets support, plan recomputed |
| 2:45-3:00 | Inspection Console | B08 count, finish session |
| 3:00-3:15 | Reconciliation | worker refused, supervisor approves paired correction, net change 0 |
| 3:15-3:30 | Reconciliation | another proposal: simulate receipt -> approval rejected as stale |
| 3:30-4:20 | Evaluation & Reports | "We ran 490 simulations on held-out seeds against random, round-robin, ABC, independent risk ranking and greedy bundles, same 45-minute budget, same workload. In the normal case GIRA resolves 22.9% more episodes per audit hour than risk ranking and lowers inaccuracy by 8.9%. Under stress it resolves 55% more, but its median resolution time is longer, 40 vs 27 hours. And honestly, against a greedy bundle planner the difference is not significant, most of the gain comes from the graph-built bundles." |
| 4:20-4:45 | Evaluation page (limitations text) | "These are simulation results with a mock WMS. Real use needs a validated WMS adapter, warehouse-specific count costs, proper logins and a pilot with consented data. IMMUNEX scores records, never people." |
| 4:45-4:50 | Control Centre | "IMMUNEX: detect in context, investigate relationally, reconcile safely. Team Errorists." |

Tips: hide notifications, zoom the browser to 110%, keep the mouse calm, keep edits to cutting waiting time only.
