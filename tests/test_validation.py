import io

import pandas as pd
import pytest

from immunex.ingestion.csv_loader import read_table, validate_inventory
from immunex.ingestion.validation import validate_events

BINS = {"A12", "B08"}
SKUS = {"P001"}


def test_missing_column_is_reported():
    with pytest.raises(ValueError, match="missing column"):
        read_table(io.StringIO("sku_id,qty\nP001,3\n"), "inventory")


def test_malformed_and_unknown_inventory_rows_rejected():
    df = pd.DataFrame({"sku_id": ["P001", "P001", "P001", "P009"], "bin_id": ["A12", "A12", "Z99", "A12"], "qty": [5, "abc", 3, 2]})
    ok, bad = validate_inventory(df, BINS, SKUS)
    assert ok == [("P001", "A12", 5)]
    reasons = " ".join(b["reason"] for b in bad)
    assert "bad quantity" in reasons and "unknown bin" in reasons and "unknown SKU" in reasons


def test_event_rules():
    rows = [
        {"event_id": "E1", "kind": "RECEIPT", "sku": "P001", "event_time": 10, "bin": "A12", "qty": 5, "ref": "GRN-1"},
        {"event_id": "E2", "kind": "RECEIPT", "sku": "P001", "event_time": 11, "bin": "A12", "qty": -5},   # negative receipt
        {"event_id": "E3", "kind": "TRANSFER_START", "sku": "P001", "event_time": 12, "src": "A12", "dst": "Z1", "qty": 2},  # bad bin
        {"event_id": "E1", "kind": "RECEIPT", "sku": "P001", "event_time": 10, "bin": "A12", "qty": 5, "ref": "GRN-1"},   # exact dup
        {"event_id": "E4", "kind": "RECEIPT", "sku": "P001", "event_time": 12, "bin": "A12", "qty": 5, "ref": "GRN-1"},   # semantic dup
        {"event_id": "E5", "kind": "TELEPORT", "sku": "P001", "event_time": 12, "bin": "A12"},
        {"event_id": "E6", "kind": "SCAN", "sku": "P001", "event_time": 20, "ingest_time": 10, "bin": "A12"},  # arrives before it happened
    ]
    events, rejected, warnings = validate_events(rows, BINS, SKUS)
    assert [e.event_id for e in events] == ["E1", "E4"]
    assert len(rejected) == 5
    assert any("duplicate event_id" in r["reason"] for r in rejected)
    assert warnings and warnings[0]["type"] == "semantic_duplicate" and set(warnings[0]["event_ids"]) == {"E1", "E4"}


def test_example_import_builds_a_world():
    from pathlib import Path

    from immunex.demo.world import DemoWorld
    from immunex.ingestion.csv_loader import load_events, profile_from_tables

    d = Path(__file__).resolve().parent.parent / "data" / "fixtures" / "example_import"
    bdf, sdf = read_table(d / "bins.csv", "bins"), read_table(d / "skus.csv", "skus")
    ok, bad = validate_inventory(read_table(d / "inventory.csv", "inventory"), set(bdf.bin_id), set(sdf.sku_id))
    events, rej, warn = load_events(read_table(d / "events.csv", "events"), set(bdf.bin_id), set(sdf.sku_id))
    assert not bad and not rej and len(events) == 6
    assert warn and warn[0]["ref"] == "GRN-1"
    w = DemoWorld.from_import(profile_from_tables(bdf, sdf, ok), events)
    assert w.manual_only
    assert ("P001", "A12") in w.eng.incidents.open      # the short pick opened an incident
    assert w.eng.wms.get(("P001", "A12")) == 20           # 60 - 40 picked
