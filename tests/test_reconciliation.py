import pytest

from immunex.simulator.recorded_state import StaleObservation


def _paired(engine):
    engine.truth.apply(("P001", "A12"), -20)
    engine.truth.apply(("P001", "B08"), 20)
    o1 = engine.count(("P001", "A12"))
    o2 = engine.count(("P001", "B08"))
    return o1, o2


def test_role_check(engine):
    o1, o2 = _paired(engine)
    props = engine.reconcile([o1, o2], auto_approve=False)
    p = props[0]
    engine.approve(p, "worker", "w1")
    assert p.status == "PENDING" and engine.wms.get(("P001", "A12")) == 60
    engine.approve(p, "supervisor", "s1")
    assert p.status == "APPLIED" and engine.wms.get(("P001", "A12")) == 40


def test_duplicate_approval_does_nothing(engine):
    o1, o2 = _paired(engine)
    p = engine.reconcile([o1], auto_approve=False)[0]
    engine.approve(p, "supervisor", "s1")
    engine.approve(p, "supervisor", "s1")
    assert engine.wms.get(("P001", "A12")) == 40
    # a brand new proposal from the same observation has the same idempotency key
    q = engine.recon.propose([o1], engine.now)[0]
    engine.approve(q, "supervisor", "s1")
    assert q.status == "DUPLICATE" and engine.wms.get(("P001", "A12")) == 40


def test_stale_count_is_rejected(engine):
    o1, _ = _paired(engine)
    p = engine.reconcile([o1], auto_approve=False)[0]
    engine.inject_receipt("P001", "A12", 10)       # stock moved after the count
    engine.approve(p, "supervisor", "s1")
    assert p.status == "REJECTED_STALE"
    assert engine.wms.get(("P001", "A12")) == 70


def test_paired_correction_is_atomic(engine):
    o1, o2 = _paired(engine)
    engine.wms.post(("P001", "B08"), 1, engine.now, "X")   # make the second line stale
    lines = [(o1.rec, o1.version, o1.observed), (o2.rec, o2.version, o2.observed)]
    with pytest.raises(StaleObservation):
        engine.wms.apply_correction("ADJ-T", "key-t", lines, {"kind": "PAIRED"}, engine.now)
    assert engine.wms.get(("P001", "A12")) == 60, "first line must not be applied alone"
    rows = engine.db.query("SELECT qty FROM inventory_records WHERE sku='P001' AND bin='A12'")
    assert rows[0][0] == 60


def test_fresh_pending_transfer_is_held(engine):
    from immunex import types as T
    t = engine.now
    engine._ingest(T.Event("M1", T.TRANSFER_START, "P001", t, t, src="A12", dst="B08", qty=20, ref="MOV-H"))
    engine.truth.apply(("P001", "A12"), -20)
    engine.truth.apply(("P001", "B08"), 20)
    engine.advance_to(t + 40)
    o = engine.count(("P001", "A12"))
    p = engine.reconcile([o])[0]
    assert p.status == "HELD" and engine.wms.get(("P001", "A12")) == 60
