"""Mock WMS: the recorded inventory. Postings come from the schedule, corrections from IMMUNEX.

Every record carries a version number that goes up on any change. Observations remember the
version they saw, and a correction is only applied if the version is still the same
(otherwise the count is stale). Corrections are written in one SQLite transaction with a unique
idempotency key, so the same approved correction can never be applied twice.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict

from immunex.storage.database import Database


class StaleObservation(Exception):
    pass


class DuplicateCorrection(Exception):
    pass


class MockWMS:
    def __init__(self, initial: dict, db: Database | None = None):
        self.db = db or Database(":memory:")
        self._qty = defaultdict(int)
        self._ver = defaultdict(int)
        rows = []
        for rec, q in initial.items():
            self._qty[rec] = int(q)
            rows.append((rec[0], rec[1], int(q)))
        self.db.conn.executemany("INSERT OR REPLACE INTO inventory_records(sku, bin, qty, version) VALUES (?,?,?,0)", rows)
        self.last_correction = {}
        self.n_postings = 0

    def get(self, rec) -> int:
        return self._qty.get(rec, 0)

    def version(self, rec) -> int:
        return self._ver.get(rec, 0)

    def records(self):
        return list(self._qty.keys())

    def post(self, rec, delta: int, t: float = 0.0, ref: str | None = None):
        self.db.conn.execute(
            "INSERT INTO inventory_records(sku, bin, qty, version) VALUES (?,?,?,1) "
            "ON CONFLICT(sku, bin) DO UPDATE SET qty = qty + excluded.qty, version = version + 1",
            (rec[0], rec[1], int(delta)))
        self._qty[rec] += int(delta)
        self._ver[rec] += 1
        self.n_postings += 1

    def apply_correction(self, correction_id: str, idem_key: str, lines: list, meta: dict, t: float):
        """lines = [(rec, expected_version, new_qty)]. All or nothing."""
        db = self.db
        try:
            with db.transaction() as cur:
                if cur.execute("SELECT 1 FROM corrections WHERE idempotency_key=?", (idem_key,)).fetchone():
                    raise DuplicateCorrection(f"correction with key {idem_key} was already applied")
                for rec, ev, _new in lines:
                    row = cur.execute("SELECT qty, version FROM inventory_records WHERE sku=? AND bin=?", rec).fetchone()
                    cur_ver = row[1] if row else 0
                    if cur_ver != ev:
                        raise StaleObservation(f"{rec[0]}@{rec[1]} changed (version {ev} -> {cur_ver}) after it was counted")
                cur.execute(
                    "INSERT INTO corrections(correction_id, idempotency_key, kind, incident_id, reason, approved_by, role, applied_at, evidence) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (correction_id, idem_key, meta.get("kind"), meta.get("incident_id"), meta.get("reason"),
                     meta.get("approved_by"), meta.get("role"), float(t), json.dumps(meta.get("evidence", []))))
                for rec, ev, new in lines:
                    before = self._qty.get(rec, 0)
                    cur.execute("INSERT INTO correction_lines VALUES (?,?,?,?,?,?)", (correction_id, rec[0], rec[1], before, int(new), ev))
                    cur.execute(
                        "INSERT INTO inventory_records(sku, bin, qty, version) VALUES (?,?,?,1) "
                        "ON CONFLICT(sku, bin) DO UPDATE SET qty = excluded.qty, version = version + 1",
                        (rec[0], rec[1], int(new)))
        except sqlite3.IntegrityError as exc:
            raise DuplicateCorrection(f"correction with key {idem_key} was already applied") from exc
        # only touch the cache after the commit went through
        for rec, _ev, new in lines:
            self._qty[rec] = int(new)
            self._ver[rec] += 1
            self.last_correction[rec] = t
        return True
