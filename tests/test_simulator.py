from collections import defaultdict

from immunex import types as T
from immunex.config import load_config
from immunex.simulator.event_generator import build_schedule
from immunex.simulator.layout import load_profile


def _replay(sched):
    phys = defaultdict(int, sched.initial)
    for _, r, d in sched.phys:
        phys[r] += d
        assert phys[r] >= 0, "physical stock went negative"
    return phys


def test_schedule_is_deterministic_and_sane():
    cfg = load_config("normal", overrides={"simulation": {"days": 5}})
    p = load_profile(cfg, 7)
    a, b = build_schedule(p, cfg, 7), build_schedule(p, cfg, 7)
    assert [e.event_id for e in a.events] == [e.event_id for e in b.events]
    assert len({e.event_id for e in a.events}) == len(a.events), "event ids must be unique"
    _replay(a)
    assert all(a.events[i].ingest_time <= a.events[i + 1].ingest_time for i in range(len(a.events) - 1))


def test_stress_has_blocked_bins_and_gaps():
    cfg = load_config("stress", overrides={"simulation": {"days": 17}})
    s = build_schedule(load_profile(cfg, 3), cfg, 3)
    assert 14 in s.blocked and len(s.blocked[14]) == 20
    assert any(e.kind == T.FEED_GAP for e in s.events)


def test_transfers_conserve_physical_stock():
    cfg = load_config("normal", overrides={"simulation": {"days": 4}, "faults": {"rate": 0.0, "pick_factor": 0.0}})
    p = load_profile(cfg, 1)
    s = build_schedule(p, cfg, 1)
    # with no faults, every physical change except picks/receipts/returns must net out per transfer
    phys = _replay(s)
    nom = defaultdict(int, s.initial)
    for _, r, d, _ in s.posts:
        nom[r] += d
    assert all(phys[r] == nom[r] for r in s.universe), "fault-free run must keep WMS == physical"


def test_duplicate_import_is_ignored(engine):
    e = T.Event("X-1", T.SCAN, "P001", engine.now, engine.now, bin="A12")
    assert engine.store.ingest(e) is True
    assert engine.store.ingest(e) is False
    assert engine.store.duplicates_rejected == 1


def test_planner_cannot_see_physical_truth(engine):
    from immunex.engine import _Ctx
    ctx = _Ctx(engine)
    assert not any("truth" in k for k in vars(ctx))
    rec = ("P001", "A12")
    before = engine.features(rec).copy()
    engine.truth.apply(rec, -30)       # reality changes, nobody looked
    assert (engine.features(rec) == before).all()
    assert engine.wms.get(rec) == 60
    assert engine.count(rec).observed == 30     # only a count reveals it
