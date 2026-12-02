"""Thin sqlite3 wrapper. One Database per engine (in-memory for experiments and per app session)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, path: str = ":memory:"):
        # isolation_level=None -> autocommit, we open transactions ourselves with BEGIN
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA.read_text())

    @contextmanager
    def transaction(self):
        cur = self.conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            yield cur
        except Exception:
            cur.execute("ROLLBACK")
            raise
        else:
            cur.execute("COMMIT")

    def execute(self, sql, params=()):
        return self.conn.execute(sql, params)

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def log(self, t, role, action, target, detail=None):
        self.conn.execute("INSERT INTO audit_log(t, role, action, target, detail) VALUES (?,?,?,?,?)",
                          (float(t), role, action, target, json.dumps(detail or {}, default=str)))
