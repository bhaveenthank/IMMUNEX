-- IMMUNEX ledger schema (SQLite). The mock WMS inventory lives here too.
CREATE TABLE IF NOT EXISTS sku_master (sku_id TEXT PRIMARY KEY, name TEXT, barcode TEXT, unit TEXT DEFAULT 'unit');
CREATE TABLE IF NOT EXISTS bin_master (bin_id TEXT PRIMARY KEY, zone TEXT, aisle TEXT, col INTEGER, level INTEGER, x REAL, y REAL, accessible INTEGER);
CREATE TABLE IF NOT EXISTS inventory_records (
    sku TEXT NOT NULL, bin TEXT NOT NULL, qty INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (sku, bin));
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY, kind TEXT, sku TEXT, bin TEXT, src TEXT, dst TEXT, qty INTEGER,
    ref TEXT, status TEXT, event_time REAL, ingest_time REAL, source_system TEXT);
CREATE TABLE IF NOT EXISTS observations (
    obs_id TEXT PRIMARY KEY, sku TEXT, bin TEXT, observed INTEGER, recorded INTEGER, version INTEGER,
    obs_time REAL, source TEXT, exploration INTEGER, task_id TEXT);
CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY, sku TEXT, bin TEXT, reason TEXT, risk REAL, status TEXT, opened_at REAL, closed_at REAL);
CREATE TABLE IF NOT EXISTS hypotheses (
    hyp_id TEXT PRIMARY KEY, incident_id TEXT, kind TEXT, checks TEXT, weight REAL, status TEXT);
CREATE TABLE IF NOT EXISTS inspection_plans (
    plan_id TEXT PRIMARY KEY, created_at REAL, method TEXT, budget INTEGER, selected TEXT, covered TEXT,
    objective REAL, cost INTEGER, solver_status TEXT, runtime_s REAL);
CREATE TABLE IF NOT EXISTS corrections (
    correction_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, kind TEXT, incident_id TEXT,
    reason TEXT, approved_by TEXT, role TEXT, applied_at REAL, evidence TEXT);
CREATE TABLE IF NOT EXISTS correction_lines (
    correction_id TEXT, sku TEXT, bin TEXT, before_qty INTEGER, after_qty INTEGER, expected_version INTEGER);
CREATE TABLE IF NOT EXISTS model_versions (
    version TEXT PRIMARY KEY, fitted_at REAL, n_train INTEGER, n_pos INTEGER, params TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL, role TEXT, action TEXT, target TEXT, detail TEXT);
