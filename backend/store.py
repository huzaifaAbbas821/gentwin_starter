"""Storage of the backend: one SQLite file, data/platform/backend.db.

Two parts share the file:
  * the AI / sensor tables of the original platform (webapp/db.py): generators, readings, predictions, alerts,
    sim_state, settings (demo clock). The AI code (webapp/ai.py, webapp/sim.py) works on these unchanged.
  * `docs`: the workflow records of the new frontend (faults, work orders, technicians, parts, part requests,
    inspections, notifications, history, assignments, diagnostics, labels, users, sessions), one JSON document
    per record. Every action writes its changes at once (write-through), so nothing is lost if the server stops.

The whole workflow state is also kept in memory (it is small) behind one lock, so every request sees a
consistent picture.
"""
import json
import sqlite3
import threading
from pathlib import Path

from webapp import db as mldb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data/platform/backend.db"

KINDS = ["generators", "technicians", "diagnostics", "faults", "workOrders", "parts", "partRequests", "notifications",
         "assignments", "history", "techNotifications", "inspections", "labels"]
PRIVATE = ["users", "sessions", "meta"]          # never sent to the browser

DOCS_SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (
    kind TEXT NOT NULL,
    id   TEXT NOT NULL,
    pos  INTEGER NOT NULL,          -- order inside the list (0 = newest first, as the frontend expects)
    data TEXT NOT NULL,             -- the record as JSON
    PRIMARY KEY (kind, id)
);
"""

LOCK = threading.RLock()


def connect():
    con = mldb.connect(DB_PATH)
    con.execute("PRAGMA journal_mode = WAL")
    return con


class State:
    """In-memory copy of every workflow list, loaded from `docs` and saved back kind by kind."""

    def __init__(self):
        self.data = {}
        self.dirty = set()

    def load(self, con):
        con.executescript(DOCS_SCHEMA)
        self.data = {k: [] for k in KINDS + PRIVATE}
        for kind, data in con.execute("SELECT kind, data FROM docs ORDER BY kind, pos"):
            self.data.setdefault(kind, []).append(json.loads(data))
        self.dirty = set()

    def __getitem__(self, kind):
        return self.data[kind]

    def set(self, kind, items):
        self.data[kind] = items
        self.dirty.add(kind)

    def touch(self, *kinds):
        self.dirty.update(kinds)

    def find(self, kind, id_):
        return next((x for x in self.data[kind] if x.get("id") == id_), None)

    def save(self, con):
        for kind in self.dirty:
            con.execute("DELETE FROM docs WHERE kind = ?", (kind,))
            con.executemany("INSERT INTO docs (kind, id, pos, data) VALUES (?, ?, ?, ?)",
                            [(kind, str(x.get("id", i)), i, json.dumps(x)) for i, x in enumerate(self.data[kind])])
        con.commit()
        self.dirty = set()

    def public(self):
        out = {k: self.data[k] for k in KINDS}
        # timelines newest first by their own time (records are not always added in time order, e.g. an AI health
        # change is found when the demo clock moves, after later events); ties keep the order they were added in
        out["diagnostics"] = sorted(out["diagnostics"], key=lambda d: d.get("timestamp") or "", reverse=True)
        out["history"] = sorted(out["history"], key=lambda h: h.get("at") or "", reverse=True)
        return out


STATE = State()
