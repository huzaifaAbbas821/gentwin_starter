"""SQLite database of the platform: one file, data/platform/gentwin.db (not in Git; re-create with 11_setup_platform.py).

Tables
  users          logins; role is manager or technician
  technicians    skills, base location, experience, availability (workload is counted from open work orders)
  generators     each generator set, its site, which sensors it has and where its readings come from
  readings       hourly logbook readings (same column names as the ARC Gloria logbook)
  predictions    what the AI said for each reading
  alerts         opened when the AI says High or Critical 3 readings in a row
  work_orders    a technician sent to an alert, and what the technician found (the closed-loop label)
  sim_state      settings of the demo generators that the twin simulates
  settings       the demo clock
"""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data/platform/gentwin.db"

GAUGE_COLUMNS = ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Air_Temp", "Oil_Pressure", "Fuel_Pressure",
                 "Battery_Voltage", "Amperage", "Frequency", "RPM", "Fuel_Rate", "Exhaust_TC", "Boost_Pressure"]

SCHEMA = f"""
CREATE TABLE technicians (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    phone TEXT,
    base TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    skills TEXT NOT NULL,                       -- comma separated, from knowledge.SKILLS
    experience_years REAL NOT NULL,
    availability TEXT NOT NULL DEFAULT 'available' CHECK (availability IN ('available', 'on_leave'))
);
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('manager', 'technician')),
    full_name TEXT NOT NULL,
    technician_id INTEGER REFERENCES technicians(id)
);
CREATE TABLE generators (
    id INTEGER PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    site TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    model TEXT NOT NULL DEFAULT 'Caterpillar 3406C',
    rated_ekw REAL NOT NULL DEFAULT 260,
    sensor_set TEXT NOT NULL CHECK (sensor_set IN ('logbook', 'logbook+3')),
    source TEXT NOT NULL CHECK (source IN ('arc', 'twin', 'manual')),
    source_key TEXT,                            -- arc: port_2025 / stbd_2025
    baseline_from TEXT,                         -- the AI compares readings with the first 24 after this time
    description TEXT
);
CREATE TABLE readings (
    id INTEGER PRIMARY KEY,
    generator_id INTEGER NOT NULL REFERENCES generators(id),
    ts TEXT NOT NULL,
    kW REAL NOT NULL,
    {", ".join(f"{c} REAL" for c in GAUGE_COLUMNS)},
    origin TEXT NOT NULL DEFAULT 'logbook',     -- logbook (typed), upload (CSV), replay (ARC log), twin (simulated)
    entered_by INTEGER REFERENCES users(id),
    UNIQUE (generator_id, ts)
);
CREATE TABLE predictions (
    reading_id INTEGER PRIMARY KEY REFERENCES readings(id),
    generator_id INTEGER NOT NULL REFERENCES generators(id),
    ts TEXT NOT NULL,
    health TEXT NOT NULL,
    p_normal REAL, p_warning REAL, p_high REAL, p_critical REAL,
    fault TEXT,
    fault_prob REAL,
    to_critical REAL,                           -- readings (hours) left until Critical
    signals TEXT                                -- JSON: the gauges that changed most
);
CREATE TABLE alerts (
    id INTEGER PRIMARY KEY,
    generator_id INTEGER NOT NULL REFERENCES generators(id),
    opened_ts TEXT NOT NULL,
    reading_id INTEGER REFERENCES readings(id),
    health TEXT NOT NULL,
    peak_health TEXT NOT NULL,
    fault TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'assigned', 'closed')),
    closed_ts TEXT
);
CREATE TABLE work_orders (
    id INTEGER PRIMARY KEY,
    alert_id INTEGER REFERENCES alerts(id),
    generator_id INTEGER NOT NULL REFERENCES generators(id),
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    assigned_by INTEGER REFERENCES users(id),
    assigned_ts TEXT NOT NULL,
    score REAL,
    score_detail TEXT,                          -- JSON: why this technician was recommended
    status TEXT NOT NULL DEFAULT 'assigned' CHECK (status IN ('assigned', 'done')),
    result TEXT CHECK (result IN ('confirmed', 'different_fault', 'no_fault')),
    found_fault TEXT,
    action TEXT,
    notes TEXT,
    reset_baseline INTEGER DEFAULT 0,
    closed_ts TEXT
);
CREATE TABLE sim_state (
    generator_id INTEGER PRIMARY KEY REFERENCES generators(id),
    seed INTEGER NOT NULL,
    profile TEXT NOT NULL,                      -- which real kW log drives the load
    profile_start INTEGER NOT NULL,
    fault TEXT,                                 -- NULL = healthy
    onset_ts TEXT,
    hours_to_full REAL,
    shape REAL,
    sens_target TEXT,
    gauge_b REAL NOT NULL,
    offsets TEXT NOT NULL                       -- JSON: this generator's gauge offsets
);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX idx_readings_gen_ts ON readings (generator_id, ts);
CREATE INDEX idx_predictions_gen_ts ON predictions (generator_id, ts);
"""

SEVERITY = {"Normal": 0, "Warning": 1, "High": 2, "Critical": 3}


def connect(path=DB_PATH):
    con = sqlite3.connect(path, detect_types=0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def create(path=DB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = connect(path)
    con.executescript(SCHEMA)
    con.commit()
    return con


def get_setting(con, key, default=None):
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)))


def clock(con):
    """The platform's current time (the demo clock), as 'YYYY-MM-DD HH:MM:SS'."""
    return get_setting(con, "clock")


def loads(text, default=None):
    return json.loads(text) if text else default
