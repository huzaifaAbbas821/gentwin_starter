"""The AI inside the platform: the models trained in scripts/09_train_models.py, run on each generator's readings.

For every new reading the platform stores
  health      Normal / Warning / High / Critical (with the probability of each)
  fault       the most likely fault (meaningful from High onwards, as trained)
  to_critical readings (about hours) left until Critical (meaningful in Warning and High)
  signals     the gauges that moved most since the start of the record, in units of normal reading scatter
An alert opens with the alarm rule chosen in scripts/09_train_models.py on validation episodes (stored with the
health model), for example "chance of High or Critical >= 0.8 for 4 readings in a row". Older model files without a
stored rule use the original rule: the AI says High or Critical 3 readings in a row.
"""
import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from twin.faults import EXTRA_NOISE, load_sensor_params
from twin.features import make_features
from webapp.db import GAUGE_COLUMNS, SEVERITY

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
ALARM_RUN = 3
BASELINE = 24


class ModelsMissing(RuntimeError):
    pass


@lru_cache(maxsize=None)
def models(sensor_set):
    """health, fault and readings-to-Critical models for 'logbook' or 'logbook+3' (loaded once)."""
    tag = sensor_set.replace("+", "_plus")
    try:
        return {k: joblib.load(MODELS / f"{k}_{tag}.joblib") for k in ("health", "fault", "rul")}
    except FileNotFoundError as e:
        raise ModelsMissing(f"{e.filename} not found. Run python scripts/09_train_models.py first.") from None


@lru_cache(maxsize=None)
def noise_sd():
    sp = load_sensor_params()
    return {**sp["noise_sd"], **EXTRA_NOISE}


def record(con, gen):
    """All readings of a generator since its baseline time, oldest first, with any stored predictions."""
    q = ("SELECT r.*, p.health FROM readings r LEFT JOIN predictions p ON p.reading_id = r.id "
         "WHERE r.generator_id = ? AND r.ts > ? ORDER BY r.ts")
    return pd.read_sql_query(q, con, params=(gen["id"], gen["baseline_from"] or "0000"))


def update_predictions(con, gen):
    """Predict every reading of `gen` that has no prediction yet, then update its alerts. Returns how many."""
    df = record(con, gen)
    new = df.health.isna().to_numpy()
    if not new.any():
        return 0
    m = models(gen["sensor_set"])
    gauges = m["health"]["gauges"]
    df["record"] = 0
    for c in ["kW"] + GAUGE_COLUMNS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    X = make_features(df, "record", gauges)[m["health"]["features"]]
    Xn = X[new]

    hp = m["health"]["model"].predict_proba(Xn)
    hc = list(m["health"]["model"].classes_)
    health = np.array(hc)[hp.argmax(1)]
    fp = m["fault"]["model"].predict_proba(Xn)
    fc = np.array(m["fault"]["model"].classes_)
    rul = np.clip(m["rul"]["model"].predict(Xn), 0, None)
    chg = X.loc[new, [f"{g}_chg" for g in gauges]].to_numpy()
    sd = np.array([noise_sd()[g] for g in gauges])

    rows = []
    for i, (rid, ts) in enumerate(zip(df.id[new], df.ts[new])):
        order = np.argsort(fp[i])[::-1]
        top = order[0]
        alt = next(j for j in order if fc[j] != "NONE")
        z = chg[i] / sd
        picks = [j for j in np.argsort(-np.abs(np.nan_to_num(z)))[:3] if abs(np.nan_to_num(z[j])) >= 1.0]
        signals = {"top": [{"gauge": gauges[j], "change": round(float(chg[i, j]), 2), "z": round(float(z[j]), 1)} for j in picks],
                   "alt_fault": str(fc[alt]), "alt_prob": round(float(fp[i, alt]), 3)}
        p = {c: float(hp[i, hc.index(c)]) for c in hc}
        rows.append((int(rid), gen["id"], ts, health[i], p["Normal"], p["Warning"], p["High"], p["Critical"],
                     str(fc[top]), float(fp[i, top]), float(rul[i]), json.dumps(signals)))
    con.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    update_alerts(con, gen, first_new_ts=df.ts[new].iloc[0])
    return len(rows)


def alarm_rule(sensor_set):
    """The alarm rule stored with the health model: {"threshold": float or None, "run": int}."""
    return models(sensor_set)["health"].get("alarm") or {"threshold": None, "run": ALARM_RUN}


def is_alarm_reading(p, rule):
    """One reading counts towards an alarm: chance of High + Critical above the threshold (or top class High/Critical)."""
    if rule["threshold"] is None:
        return SEVERITY[p["health"]] >= SEVERITY["High"]
    return (p["p_high"] or 0.0) + (p["p_critical"] or 0.0) >= rule["threshold"]


def update_alerts(con, gen, first_new_ts):
    """Open an alert when the alarm rule fires; keep the open alert's status current."""
    rule = alarm_rule(gen["sensor_set"])
    last_closed = con.execute("SELECT MAX(closed_ts) AS t FROM alerts WHERE generator_id = ? AND status = 'closed'",
                              (gen["id"],)).fetchone()["t"]
    since = max(gen["baseline_from"] or "0000", last_closed or "0000")
    preds = con.execute("SELECT reading_id, ts, health, p_high, p_critical, fault, signals FROM predictions "
                        "WHERE generator_id = ? AND ts > ? ORDER BY ts", (gen["id"], since)).fetchall()
    active = con.execute("SELECT * FROM alerts WHERE generator_id = ? AND status != 'closed' ORDER BY id DESC LIMIT 1",
                         (gen["id"],)).fetchone()
    run = []
    for p in preds:
        bad = is_alarm_reading(p, rule)
        run = run + [p] if bad else []
        if p["ts"] < first_new_ts:
            continue
        if active is None and len(run) >= rule["run"]:
            faults = [suggested_fault(r) for r in run]
            fault = max(set(faults), key=faults.count)
            cur = con.execute("INSERT INTO alerts (generator_id, opened_ts, reading_id, health, peak_health, fault) "
                              "VALUES (?, ?, ?, ?, ?, ?)", (gen["id"], p["ts"], p["reading_id"], p["health"], p["health"], fault))
            active = con.execute("SELECT * FROM alerts WHERE id = ?", (cur.lastrowid,)).fetchone()
        elif active is not None:
            peak = max(active["peak_health"], p["health"], key=SEVERITY.get)
            fault = suggested_fault(p) if bad else active["fault"]
            con.execute("UPDATE alerts SET health = ?, peak_health = ?, fault = ? WHERE id = ?",
                        (p["health"], peak, fault, active["id"]))
            active = con.execute("SELECT * FROM alerts WHERE id = ?", (active["id"],)).fetchone()


def suggested_fault(pred):
    """The fault to show: the model's top fault, or its best real fault if the top answer is 'no fault'."""
    if pred["fault"] and pred["fault"] != "NONE":
        return pred["fault"]
    s = json.loads(pred["signals"]) if pred["signals"] else {}
    return s.get("alt_fault", "NONE")


def status(con, gen):
    """What the platform shows for a generator now."""
    since = gen["baseline_from"] or "0000"
    last = con.execute("SELECT p.*, r.kW FROM predictions p JOIN readings r ON r.id = p.reading_id "
                       "WHERE p.generator_id = ? AND p.ts > ? ORDER BY p.ts DESC LIMIT ?", (gen["id"], since, ALARM_RUN)).fetchall()
    n = con.execute("SELECT COUNT(*) AS n FROM readings WHERE generator_id = ? AND ts > ?", (gen["id"], since)).fetchone()["n"]
    if not last:
        return {"health": "Normal", "learning": True, "n": n, "fault": None, "to_critical": None, "signals": [],
                "last_ts": None, "kW": None, "p": {}}
    # steady status: the least severe of the last 3 readings, so one odd reading does not change the panel
    health = min((p["health"] for p in last), key=SEVERITY.get)
    p0 = last[0]
    sig = json.loads(p0["signals"]) if p0["signals"] else {}
    fault = suggested_fault(p0) if SEVERITY[health] >= SEVERITY["High"] else None
    fault_prob = None
    if fault:
        fault_prob = p0["fault_prob"] if p0["fault"] == fault else sig.get("alt_prob")
    return {"health": health, "learning": n < BASELINE, "n": n, "fault": fault, "fault_prob": fault_prob,
            "to_critical": p0["to_critical"] if health in ("Warning", "High") else None,
            "signals": sig.get("top", []), "last_ts": p0["ts"], "kW": p0["kW"],
            "p": {"Normal": p0["p_normal"], "Warning": p0["p_warning"], "High": p0["p_high"], "Critical": p0["p_critical"]}}


def expected_healthy(df, gauges):
    """Healthy-twin value of each gauge at the logged load, shifted to this generator's start-of-record level
    (the comparison the model makes). Returns a DataFrame aligned with df."""
    from twin.faults import simulate_true
    exp = simulate_true(df["kW"].to_numpy(dtype=float))
    out = {}
    for g in gauges:
        e = np.asarray(exp[g], dtype=float)
        res = df[g].to_numpy(dtype=float) - e
        offset = np.nanmean(res[:BASELINE]) if np.isfinite(res[:BASELINE]).any() else 0.0
        out[g] = e + offset
    return pd.DataFrame(out, index=df.index)
