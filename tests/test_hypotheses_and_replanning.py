import pytest

from immunex import types as T
from immunex.intelligence import hypotheses as H


def _setup_hidden_transfer(engine, scan=True, withhold_dst=False):
    t = engine.now
    dst = None if withhold_dst else "B08"
    engine._ingest(T.Event("MOV-EV-1", T.TRANSFER_START, "P001", t, t, src="A12", dst=dst, qty=20, ref="MOV-1", status="STARTED"))
    engine.truth.apply(("P001", "A12"), -20)
    engine.truth.apply(("P001", "B08"), 20)
    if scan:
        engine._ingest(T.Event("SCAN-1", T.SCAN, "P001", t + 3, t + 3, bin="B08"))
    engine.advance_to(t + 45)
    engine.inject_pick("P001", "A12", 50)
    engine.begin_audit(0)
    engine.refresh_incidents()
    return engine.build_hypotheses()


def test_hidden_transfer_gives_transfer_hypothesis(engine):
    hyps = _setup_hidden_transfer(engine)
    tr = [h for h in hyps if h.kind == H.UNCONFIRMED]
    assert tr, "expected an unconfirmed transfer hypothesis"
    h = tr[0]
    assert set(h.checks) == {"COUNT:P001:A12", "COUNT:P001:B08"}
    assert {"overdue_transfer", "destination_scan", "failed_pick_at_source"} <= h.support_types
    assert "MOV-EV-1" in h.support_ids
    best = max((x for x in hyps if x.incident_id == h.incident_id), key=lambda x: x.q)
    assert best.kind == H.UNCONFIRMED


def test_missing_destination_stays_unknown(engine):
    hyps = _setup_hidden_transfer(engine, scan=False, withhold_dst=True)
    assert not [h for h in hyps if h.kind == H.UNCONFIRMED]
    unk = [h for h in hyps if h.kind == H.UNKNOWN]
    assert unk and "no destination" in unk[0].explanation


def test_grace_period_is_respected(engine):
    t = engine.now
    engine._ingest(T.Event("MOV-EV-2", T.TRANSFER_START, "P001", t, t, src="A12", dst="B08", qty=5, ref="MOV-2"))
    engine.advance_to(t + 10)
    assert engine.features(("P001", "A12"))[1] == 0.0
    engine.advance_to(t + 31)
    assert engine.features(("P001", "A12"))[1] > 0.0


def test_session_counts_and_replans(engine):
    _setup_hidden_transfer(engine)
    s = engine.session(9, "gira")
    s.run()
    assert s.minutes_used <= 9 and s.remaining == 9 - s.minutes_used
    assert {"COUNT:P001:A12", "COUNT:P001:B08"} <= set(s.done)
    assert len(s.plans) >= 2, "should replan after the first count"


def test_contradiction_drops_hypothesis(engine):
    hyps = _setup_hidden_transfer(engine)
    # undo the physical move so the source count matches -> transfer story is contradicted
    engine.truth.apply(("P001", "A12"), 20)
    engine.truth.apply(("P001", "B08"), -20)
    s = engine.session(30, "gira")
    s.execute("COUNT:P001:A12")
    tr = [h for h in s.hyps if h.kind == H.UNCONFIRMED][0]
    assert tr.status == "CONTRADICTED" and tr.value == 0.0
    del hyps


def test_inaccessible_bin_triggers_replan(engine):
    _setup_hidden_transfer(engine)
    s = engine.session(30, "gira")
    s.report_inaccessible("B08")
    res, checks = s.plan()
    assert "COUNT:P001:B08" not in res.selected
    with pytest.raises(ValueError):
        s.execute("COUNT:P001:B08")
