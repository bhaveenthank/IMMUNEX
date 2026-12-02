from evaluation.benchmark import run_job


def test_full_hidden_transfer_incident(engine):
    engine.inject_hidden_transfer("P001", "A12", "B08", 20)
    engine.advance_to(engine.now + 7 * 60)          # past the grace period and the sync hold
    oid, picked, status = engine.inject_pick("P001", "A12", 50)
    assert status == "SHORT" and picked == 40
    engine.begin_audit(0)
    engine.refresh_incidents()
    inc = engine.incidents.open[("P001", "A12")]
    assert inc.reason == "failed_pick"
    engine.build_hypotheses()
    s = engine.session(9, "gira")
    s.run()
    props = engine.reconcile(s.observations, links=s.links())
    paired = [p for p in props if p.kind == "PAIRED_TRANSFER_CORRECTION"]
    assert paired and paired[0].status == "APPLIED" and paired[0].net_change == 0
    # 60 - 20 moved - 40 picked = 0 on the shelf, the WMS had 20 left after the short pick
    assert engine.wms.get(("P001", "A12")) == engine.ground_truth(("P001", "A12")) == 0
    assert engine.wms.get(("P001", "B08")) == engine.ground_truth(("P001", "B08")) == 40
    assert inc.status == "RESOLVED"


def test_short_benchmark_runs_and_respects_budget():
    rows, daily = run_job({"dataset": "synthetic", "scenario": "stress", "seed": 5, "policies": ["random", "risk_rank", "gira"],
                           "commit": "test"})
    for r in rows:
        assert r["unauthorized_adjustments"] == 0
        assert r["incorrect_adjustments"] == 0
        assert r["inspection_minutes"] <= 45 * 30
    assert all(d["audit_minutes"] <= 45 for d in daily)
    gira = [r for r in rows if r["policy"] == "gira"][0]
    assert gira["solver_fallbacks"] == 0 and gira["solver_runtime_max_s"] < 5.0
