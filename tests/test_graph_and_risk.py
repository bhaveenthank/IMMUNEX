import numpy as np

from immunex import types as T
from immunex.intelligence.risk_model import RiskModel


def _ev(eid, kind, t, ingest=None, **kw):
    return T.Event(eid, kind, kw.pop("sku", "P001"), t, t if ingest is None else ingest, **kw)


def test_future_ingested_event_is_invisible(engine):
    late = _ev("SCAN-LATE", T.SCAN, engine.now - 30, ingest=engine.now + 30, bin="B07")
    engine._push(late.ingest_time, "event", event=late)
    engine.advance_to(engine.now)
    assert "SCAN-LATE" not in engine.store.by_id
    engine.advance_to(engine.now + 31)
    assert "SCAN-LATE" in engine.store.by_id
    ret = engine.graph.retrieve(("P001", "B08"), engine.now - 31, 7 * 1440)
    assert all(e.event_id != "SCAN-LATE" for e in ret.events)


def test_retrieval_filters_sku_and_lookback(engine):
    t = engine.now
    for e in [_ev("MOV-OLD", T.TRANSFER_START, t - 8 * 1440, src="A12", dst="B08", qty=5, ref="M-OLD"),
              _ev("MOV-NEW", T.TRANSFER_START, t - 60, src="A12", dst="B08", qty=5, ref="M-NEW"),
              _ev("OTHER", T.TRANSFER_START, t - 60, sku="P002", src="C04", dst="A12", qty=1, ref="M-X")]:
        engine._ingest(e)
    ret = engine.graph.retrieve(("P001", "A12"), t, 7 * 1440, 4)
    ids = {e.event_id for e in ret.events}
    assert "MOV-NEW" in ids and "MOV-OLD" not in ids and "OTHER" not in ids
    assert ("P001", "B08") in ret.records and all(r[0] == "P001" for r in ret.records)


def test_danger_raises_and_safe_lowers_risk(engine):
    m = RiskModel.from_prior()
    base = np.zeros(7)
    danger = base.copy(); danger[0] = 1
    safe = danger.copy(); safe[4] = 1
    assert m.score(danger) > m.score(base)
    assert m.score(safe) < m.score(danger)


def test_movement_invalidates_previous_safe_count(engine):
    rec = ("P001", "A12")
    engine.count(rec)
    assert engine.features(rec)[4] > 0.99           # fresh matching count reassures
    engine.wms.post(rec, -5, engine.now, "PICK-1")   # something moved since
    assert engine.features(rec)[4] == 0.0


def test_fit_keeps_signs_and_learns():
    rng = np.random.default_rng(0)
    X = np.zeros((600, 7))
    X[:200, 0] = 1                      # failed picks -> mostly wrong
    X[200:300, 4] = 1                   # verified counts -> right
    y = np.zeros(600)
    y[:150] = 1
    y[300:320] = 1
    m = RiskModel.from_prior().fit(X, y)
    p = m.params()
    assert p["failed_pick"] >= 0 and p["verified_count"] >= 0 and p["overdue_transfer"] >= 0
    assert m.score(X[0]) > 0.6 and m.score(X[250]) < m.score(X[400])
    d = RiskModel.from_prior(danger_only=True).fit(X, y)
    assert d.params()["verified_count"] == 0.0
    del rng
