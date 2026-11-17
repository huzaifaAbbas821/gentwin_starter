"""Demo data streams. The platform has no live sensors, so readings arrive in three ways:
  arc    the REAL ARC Gloria logbook (port and starboard generators, July-September 2025), replayed hour by hour
  twin   generators simulated by the digital twin, with a fault that can be started from the Simulation page
  manual readings typed into the logbook form or uploaded as a CSV file
The demo clock moves only when someone presses an advance button, so a demonstration is repeatable.
"""
import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from twin.faults import EXTRA_SENSORS, EXTRA_STEP, SENSORS, load_sensor_params, simulate_true
from twin.faults import EXTRA_NOISE
from webapp import ai
from webapp.db import clock, get_setting, set_setting

ROOT = Path(__file__).resolve().parents[1]
FMT = "%Y-%m-%d %H:%M:%S"
COLUMNS = ["kW"] + SENSORS + EXTRA_SENSORS


def parse(ts):
    return datetime.strptime(ts, FMT)


def fmt(t):
    return t.strftime(FMT)


@lru_cache(maxsize=None)
def arc_log():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"])
    d["key"] = d.unit + "_" + d.year.astype(str)
    return d.sort_values("dt")


@lru_cache(maxsize=None)
def kw_profile(key):
    d = arc_log()
    return d.kW[d.key == key].to_numpy(dtype=float)


def advance(con, hours):
    """Move the demo clock forward and bring in every reading up to the new time. Returns readings added."""
    start = parse(clock(con))
    end = start + timedelta(hours=hours)
    added = 0
    for gen in con.execute("SELECT * FROM generators WHERE source IN ('arc', 'twin')").fetchall():
        if gen["source"] == "arc":
            added += _replay_arc(con, gen, start, end)
        else:
            added += _simulate_twin(con, gen, start, end)
    set_setting(con, "clock", fmt(end))
    for gen in con.execute("SELECT * FROM generators").fetchall():
        ai.update_predictions(con, gen)
    con.commit()
    return added


def _replay_arc(con, gen, start, end):
    d = arc_log()
    rows = d[(d.key == gen["source_key"]) & (d.dt > start) & (d.dt <= end)]
    vals = [(gen["id"], fmt(r.dt), *(None if pd.isna(getattr(r, c)) else float(getattr(r, c)) for c in ["kW"] + SENSORS))
            for r in rows.itertuples()]
    cols = ", ".join(["generator_id", "ts", "kW"] + SENSORS)
    con.executemany(f"INSERT OR IGNORE INTO readings ({cols}, origin) VALUES ({', '.join('?' * (len(SENSORS) + 3))}, 'replay')", vals)
    return len(vals)


def _simulate_twin(con, gen, start, end):
    st = con.execute("SELECT * FROM sim_state WHERE generator_id = ?", (gen["id"],)).fetchone()
    demo_start = parse(get_setting(con, "demo_start"))
    times = [start + timedelta(hours=h) for h in range(1, int((end - start).total_seconds() // 3600) + 1)]
    if not times:
        return 0
    k = np.array([int((t - demo_start).total_seconds() // 3600) for t in times])
    prof = kw_profile(st["profile"])
    kw = prof[(st["profile_start"] + k) % len(prof)]
    sev = np.zeros(len(times))
    if st["fault"]:
        onset = parse(st["onset_ts"])
        hrs = np.array([(t - onset).total_seconds() / 3600 for t in times])
        sev = np.clip(np.where(hrs >= 0, hrs / st["hours_to_full"], 0.0), 0, 1) ** st["shape"]
    true = simulate_true(kw, {st["fault"]: sev} if st["fault"] else {}, sens_target=st["sens_target"] or "Exhaust_Temp",
                         gauge_b=st["gauge_b"])
    sp = load_sensor_params()
    offsets = json.loads(st["offsets"])
    has_extra = gen["sensor_set"] == "logbook+3"
    gauges = SENSORS + (EXTRA_SENSORS if has_extra else [])
    rows = []
    for i, t in enumerate(times):
        rng = np.random.default_rng([st["seed"], int(k[i])])
        vals = []
        for g in gauges:
            noise, step = (sp["noise_sd"][g], sp["step"][g]) if g in SENSORS else (EXTRA_NOISE[g], EXTRA_STEP[g])
            v = float(np.asarray(true[g])[i]) + offsets.get(g, 0.0) + rng.normal(0.0, noise)
            vals.append(round(round(v / step) * step, 2))
        rows.append((gen["id"], fmt(t), float(kw[i]), *vals))
    cols = ", ".join(["generator_id", "ts", "kW"] + gauges)
    con.executemany(f"INSERT OR IGNORE INTO readings ({cols}, origin) VALUES ({', '.join('?' * (len(gauges) + 3))}, 'twin')", rows)
    return len(rows)


def start_fault(con, gen_id, fault, days_to_critical, shape=1.0, sens_target=None):
    """Start a fault on a simulated generator now; it reaches Critical after `days_to_critical` days."""
    hours_to_full = days_to_critical * 24 / (2 / 3) ** (1 / shape)
    con.execute("UPDATE sim_state SET fault = ?, onset_ts = ?, hours_to_full = ?, shape = ?, sens_target = ? "
                "WHERE generator_id = ?", (fault, clock(con), hours_to_full, shape, sens_target, gen_id))


def repair(con, gen_id):
    """The technician fixed it: a simulated generator becomes healthy from now on."""
    con.execute("UPDATE sim_state SET fault = NULL, onset_ts = NULL WHERE generator_id = ?", (gen_id,))


def true_severity(con, gen):
    """Hidden truth for simulated generators (shown only on the Simulation page, never to the AI)."""
    st = con.execute("SELECT * FROM sim_state WHERE generator_id = ?", (gen["id"],)).fetchone()
    if st is None or not st["fault"]:
        return None
    hrs = (parse(clock(con)) - parse(st["onset_ts"])).total_seconds() / 3600
    s = float(np.clip(max(hrs, 0) / st["hours_to_full"], 0, 1) ** st["shape"])
    crit_at = parse(st["onset_ts"]) + timedelta(hours=st["hours_to_full"] * (2 / 3) ** (1 / st["shape"]))
    return {"fault": st["fault"], "severity": s, "onset": st["onset_ts"], "critical_at": fmt(crit_at)}
