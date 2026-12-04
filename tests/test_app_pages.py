"""Smoke test: every page of the web app renders without an exception, and the demo flow works."""
import pytest
from streamlit.testing.v1 import AppTest

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["dashboard", "data_warehouse", "risk_intelligence", "investigation", "gira_planner", "inspections",
         "reconciliation", "simulation_lab", "evaluation"]


@pytest.fixture(scope="module")
def world():
    from immunex.demo.world import DemoWorld
    return DemoWorld()


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page, world):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
    at.session_state["world"] = world
    at.run()
    if page != "dashboard":
        at.switch_page(f"app_pages/{page}.py").run()
    assert not at.exception, at.exception


def test_demo_story_end_to_end():
    from immunex.demo.world import DemoWorld
    w = DemoWorld()
    eng = w.eng
    eng.inject_hidden_transfer("P001", "A12", "B08", 20)
    w.advance(7 * 60)
    _, picked, status = eng.inject_pick("P001", "A12", 50)
    assert status == "SHORT"
    w.analyse()
    inc = eng.incidents.open[("P001", "A12")]
    assert any(h.kind == "UNCONFIRMED_TRANSFER" for h in inc.hypotheses)
    s = eng.session(40, "gira")
    s.run()
    assert {"COUNT:P001:A12", "COUNT:P001:B08"} <= set(s.done)
    props = eng.reconcile(s.observations, links=s.links(), auto_approve=False)
    paired = [p for p in props if p.kind == "PAIRED_TRANSFER_CORRECTION"][0]
    eng.approve(paired, "worker", "w")
    assert paired.status == "PENDING"
    eng.approve(paired, "supervisor", "s")
    assert paired.status == "APPLIED"
    assert eng.wms.get(("P001", "B08")) == eng.ground_truth(("P001", "B08")) == 40
