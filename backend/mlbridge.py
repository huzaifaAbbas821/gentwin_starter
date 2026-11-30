"""The AI side of the backend: readings in, XGBoost out, faults and diagnostics for the frontend.

It reuses the tested code of the original platform:
  webapp/sim.py  demo clock; replays the REAL ARC Gloria logbook; simulates the twin generators and their faults
  webapp/ai.py   physics-residual features + the XGBoost models of 09_train_models.py; the validation-chosen
                 alarm rule opens an alert
and turns its results into the frontend's records:
  alert opened by the alarm rule   ->  Fault (source "ML Diagnostic") + DiagnosticRecord + notification + history
  AI health class changes          ->  DiagnosticRecord ("health changed")
  manager presses "Run diagnostic" ->  DiagnosticRecord for the latest reading
  technician fixes the fault       ->  alert closed, AI baseline reset, simulated fault removed if it was the one fixed
"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from twin.faults import EXTRA_SENSORS, FAULTS, SENSORS
from webapp import ai, sim
from webapp.db import SEVERITY
from webapp.knowledge import GAUGE_LABEL, invisible_with_logbook

from backend.catalog import CODE_BY_NAME, MODEL_NAME, MODEL_VERSION, action_of, fault_name, subsystem_of

FMT = sim.FMT


def iso(ts):
    """'2025-07-08 13:00:00' -> '2025-07-08T13:00:00' (local demo time, no time zone)."""
    return ts.replace(" ", "T") if ts else None


def now_iso(con):
    return iso(sim.clock(con))


def ml_gen(con, code):
    return con.execute("SELECT * FROM generators WHERE code = ?", (code,)).fetchone()


def gauges_of(gen):
    return SENSORS + (EXTRA_SENSORS if gen["sensor_set"] == "logbook+3" else [])


def latest_reading(con, gen):
    return con.execute("SELECT * FROM readings WHERE generator_id = ? ORDER BY ts DESC LIMIT 1", (gen["id"],)).fetchone()


def reading_summary(gen, r):
    if r is None:
        return {}
    return {g: round(float(r[g]), 2) for g in ["kW"] + gauges_of(gen) if r[g] is not None}


def _next_id(items, prefix, start):
    nums = [int(x["id"].split("-")[-1]) for x in items if x.get("id", "").startswith(prefix)]
    return f"{prefix}{max(nums, default=start - 1) + 1}"


def _uid():
    return np.random.default_rng().integers(1e9).astype(str)


# ---------------------------------------------------------------- records for the frontend

def diagnostic_record(con, st, gen, trigger):
    """A DiagnosticRecord of what the model says now for this generator."""
    s = ai.status(con, gen)
    r = latest_reading(con, gen)
    health = s["health"]
    code = s["fault"] if SEVERITY[health] >= SEVERITY["High"] else None
    if code:
        cls, conf = fault_name(code), float(s.get("fault_prob") or 0)
    else:
        cls = "Early signs (Warning)" if health == "Warning" else fault_name(None)
        conf = float((s["p"] or {}).get(health) or 0)
    return {
        "id": _next_id(st["diagnostics"], "DX-", 2001), "assetId": gen["code"], "timestamp": iso(s["last_ts"]) or now_iso(con),
        "subsystem": subsystem_of(code) if code else "Engine", "predictedClass": cls, "confidence": round(conf, 3),
        "severity": health, "dataSource": source_label(gen), "modelName": MODEL_NAME[gen["sensor_set"]],
        "modelVersion": MODEL_VERSION, "validation": "Valid" if not s["learning"] else "Valid with warnings",
        "inputSummary": reading_summary(gen, r), "probabilities": {k: round(float(v or 0), 3) for k, v in (s["p"] or {}).items()},
        "toCriticalHours": None if s["to_critical"] is None else round(float(s["to_critical"]), 1),
        "signals": s["signals"], "learning": s["learning"], "trigger": trigger,
    }


def source_label(gen):
    return {"arc": "LOGBOOK_REPLAY", "twin": "DIGITAL_TWIN", "manual": "MANUAL"}[gen["source"]]


def generator_live_fields(con, st, doc):
    """Fields of a generator that come from the AI: health, latest readings, last diagnostic, AI summary."""
    gen = ml_gen(con, doc["id"])
    if gen is None:
        return doc
    s = ai.status(con, gen)
    r = latest_reading(con, gen)
    open_sev = [f["severity"] for f in st["faults"] if f["assetId"] == doc["id"] and f["status"] != "Resolved"]
    health = max([s["health"], *open_sev], key=SEVERITY.get)
    return {**doc, "health": health, "aiHealth": s["health"], "latestReadings": reading_summary(gen, r),
            # while the AI relearns after a repair it has no current reading: show the latest diagnostic record instead
            "lastDiagnosticAt": iso(s["last_ts"]) or max((d["timestamp"] for d in st["diagnostics"] if d["assetId"] == doc["id"]),
                                                         default=doc.get("lastDiagnosticAt")),
            "ai": {"health": s["health"], "learning": s["learning"], "readings": s["n"],
                   "suggestedFault": fault_name(s["fault"]) if s["fault"] else None,
                   "toCriticalHours": None if s["to_critical"] is None else round(float(s["to_critical"]), 1),
                   "probabilities": {k: round(float(v or 0), 3) for k, v in (s["p"] or {}).items()}},
            "sensorSet": gen["sensor_set"], "dataSource": source_label(gen)}


# ---------------------------------------------------------------- AI -> faults

def health_since(con, gen, health):
    """Time of the reading from which the AI's steady health (the least severe of the last ALARM_RUN readings, as in
    ai.status) has been `health` without a break. The AI only runs when the demo clock moves, often days at a time,
    so the record of a health change must carry this reading time, not the time of the latest reading."""
    rows = con.execute("SELECT ts, health FROM predictions WHERE generator_id = ? AND ts > ? ORDER BY ts",
                       (gen["id"], gen["baseline_from"] or "0000")).fetchall()
    sev = [SEVERITY[r["health"]] for r in rows]
    since = None
    for i in range(len(rows) - 1, ai.ALARM_RUN - 2, -1):
        if min(sev[max(0, i - ai.ALARM_RUN + 1):i + 1]) != SEVERITY[health]:
            break
        since = rows[i]["ts"]
    return since


def sync_ai(con, st):
    """Turn new or changed alerts into faults, and AI health changes into diagnostic records."""
    now = now_iso(con)
    by_alert = {f.get("alertId"): f for f in st["faults"] if f.get("alertId")}
    meta = {m["id"]: m for m in st["meta"]}
    for gen in con.execute("SELECT * FROM generators ORDER BY id").fetchall():
        doc = st.find("generators", gen["code"])
        if doc is None:
            continue
        # 1) health changes -> diagnostic record (one per change, not one per hourly reading)
        s = ai.status(con, gen)
        key = f"health:{gen['code']}"
        if not s["learning"] and s["last_ts"] and meta.get(key, {}).get("value") != s["health"]:
            dx = diagnostic_record(con, st, gen, f"AI health changed to {s['health']}")
            dx["timestamp"] = iso(health_since(con, gen, s["health"]) or s["last_ts"])
            st["diagnostics"].insert(0, dx)
            st.touch("diagnostics")
            st["history"].insert(0, _hist(dx["timestamp"], "Diagnostic", gen["code"], f"AI: {dx['predictedClass']}",
                                          f"{dx['severity']} · confidence {round(dx['confidence'] * 100)}% · {dx['modelName']}",
                                          {"severity": dx["severity"], "faultType": dx["predictedClass"], "subsystem": dx["subsystem"]}))
            st.touch("history")
            meta[key] = {"id": key, "value": s["health"]}
        # 2) alerts -> faults
        for a in con.execute("SELECT * FROM alerts WHERE generator_id = ? ORDER BY id", (gen["id"],)).fetchall():
            f = by_alert.get(a["id"])
            name = fault_name(a["fault"])
            if f is None:
                if a["status"] == "closed":
                    continue
                dx = diagnostic_record(con, st, gen, "Alarm rule fired (AI alert)")
                dx["timestamp"] = iso(a["opened_ts"])
                st["diagnostics"].insert(0, dx)
                fid = _next_id(st["faults"], "F-", 1001)
                f = {"id": fid, "assetId": gen["code"], "faultType": name, "subsystem": subsystem_of(a["fault"]),
                     "severity": a["peak_health"], "source": "ML Diagnostic", "status": "Open", "reportedAt": iso(a["opened_ts"]),
                     "reportedBy": dx["modelName"], "description": action_of(name), "diagnosticId": dx["id"], "alertId": a["id"],
                     "aiFault": name, "audit": [{"id": _uid(), "at": iso(a["opened_ts"]), "by": dx["modelName"],
                                                 "action": f"Fault created by the AI alarm rule ({a['health']}, suggested {name})"}]}
                st["faults"].insert(0, f)
                by_alert[a["id"]] = f
                st["notifications"].insert(0, _note(now, "fault", f"{a['peak_health']} fault detected by the AI",
                                                    f"{gen['code']}: {name}", a["peak_health"], "/manager/faults"))
                st["history"].insert(0, _hist(iso(a["opened_ts"]), "Fault", gen["code"], f"Fault {fid} opened",
                                              f"{name} (ML Diagnostic)", {"severity": a["peak_health"], "faultType": name,
                                                                          "subsystem": f["subsystem"]}))
                st.touch("faults", "diagnostics", "notifications", "history")
            elif f["status"] != "Resolved":
                changed = False
                if SEVERITY[a["peak_health"]] > SEVERITY[f["severity"]]:
                    f["audit"].append({"id": _uid(), "at": now, "by": "AI", "action": f"Severity raised {f['severity']} → {a['peak_health']}"})
                    f["severity"] = a["peak_health"]
                    changed = True
                    st["notifications"].insert(0, _note(now, "fault", f"Fault {f['id']} is now {a['peak_health']}",
                                                        f"{gen['code']}: {f['faultType']}", a["peak_health"], "/manager/faults"))
                    st.touch("notifications")
                if (f["status"] == "Open" and not f.get("diagnosisByTechnician") and a["fault"] and name != f["faultType"]):
                    f["audit"].append({"id": _uid(), "at": now, "by": "AI", "action": f"Suggested fault updated: {f['faultType']} → {name}"})
                    f["faultType"], f["subsystem"], f["description"], f["aiFault"] = name, subsystem_of(a["fault"]), action_of(name), name
                    changed = True
                if changed:
                    st.touch("faults")
    st.set("meta", list(meta.values()))


def _note(at, type_, title, message, severity=None, link=None, recipient=None):
    n = {"id": _uid(), "at": at, "read": False, "type": type_, "title": title, "message": message}
    if severity:
        n["severity"] = severity
    if link:
        n["link"] = link
    if recipient:
        n["recipientId"] = recipient
    return n


def _hist(at, type_, asset, title, detail, extra=None):
    return {"id": _uid(), "at": at, "type": type_, "assetId": asset, "title": title, "detail": detail, **(extra or {})}


# ---------------------------------------------------------------- closing the loop

def close_alert(con, fault):
    if fault.get("alertId"):
        con.execute("UPDATE alerts SET status = 'closed', closed_ts = ? WHERE id = ? AND status != 'closed'",
                    (sim.clock(con), fault["alertId"]))


def on_rectified(con, fault):
    """A technician fixed the fault: close the AI alert, reset the AI baseline, and on a twin generator remove the
    simulated fault if the technician fixed the fault that was really there. Returns a short note for the timeline."""
    close_alert(con, fault)
    gen = ml_gen(con, fault["assetId"])
    if gen is None:
        return ""
    note = ""
    if gen["source"] == "twin":
        truth = sim.true_severity(con, gen)
        if truth and truth["fault"] == CODE_BY_NAME.get(fault["faultType"]):
            sim.repair(con, gen["id"])
            note = " The simulated fault was the one repaired: the twin generator is healthy again."
        elif truth:
            note = " (Demo truth: the simulated fault was a different one, so it is still there and the AI will alert again.)"
    con.execute("UPDATE generators SET baseline_from = ? WHERE id = ?", (sim.clock(con), gen["id"]))
    return " AI baseline reset: it relearns this generator's normal level from the next 24 readings." + note


# ---------------------------------------------------------------- charts and details

def series(con, code, days=14):
    gen = ml_gen(con, code)
    if gen is None:
        return None
    df = pd.read_sql_query("SELECT r.*, p.health, p.p_high, p.p_critical FROM readings r LEFT JOIN predictions p "
                           "ON p.reading_id = r.id WHERE r.generator_id = ? ORDER BY r.ts", con, params=(gen["id"],))
    if df.empty:
        return {"ts": [], "gauges": {}, "health": [], "resets": []}
    gauges = gauges_of(gen)
    for c in ["kW"] + gauges:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    base = gen["baseline_from"] or "0000"
    resets = sorted(x for x in [base] if x > "2000")
    seg = np.searchsorted(np.array(resets, dtype=object), df.ts.to_numpy(dtype=object), side="left") if resets else np.zeros(len(df))
    exp = pd.concat([ai.expected_healthy(part, gauges) for _, part in df.groupby(seg, sort=False)]).loc[df.index]
    start = datetime.strptime(sim.clock(con), FMT) - timedelta(days=days)
    keep = pd.to_datetime(df.ts) > start if days > 0 else df.ts.notna()
    d, e = df[keep], exp[keep]

    def clean(s):
        return [None if pd.isna(v) else round(float(v), 2) for v in s]

    out = {"ts": [iso(t) for t in d.ts], "health": [h if isinstance(h, str) else None for h in d.health],
           "pAlarm": clean(d.p_high.fillna(0) + d.p_critical.fillna(0)), "resets": [iso(r) for r in resets],
           "gauges": {"kW": {"label": "Load", "unit": "kW", "reading": clean(d.kW), "expected": None}}}
    for g in gauges:
        label, unit = GAUGE_LABEL[g]
        out["gauges"][g] = {"label": label, "unit": unit, "reading": clean(d[g]), "expected": clean(e[g])}
    return out


def ai_detail(con, code, manager):
    gen = ml_gen(con, code)
    if gen is None:
        return None
    s = ai.status(con, gen)
    rule = ai.alarm_rule(gen["sensor_set"])
    out = {"status": {**s, "last_ts": iso(s["last_ts"]),
                      "faultName": fault_name(s["fault"]) if s["fault"] else None},
           "model": MODEL_NAME[gen["sensor_set"]], "modelVersion": MODEL_VERSION, "sensorSet": gen["sensor_set"],
           "alarmRule": rule, "baselineFrom": iso(gen["baseline_from"]),
           "invisible": invisible_with_logbook() if gen["sensor_set"] == "logbook" else [],
           "dataSource": source_label(gen)}
    if manager and gen["source"] == "twin":
        t = sim.true_severity(con, gen)
        out["truth"] = None if t is None else {**t, "faultName": fault_name(t["fault"]), "onset": iso(t["onset"]),
                                               "critical_at": iso(t["critical_at"])}
    return out


def sim_overview(con):
    rows = []
    for gen in con.execute("SELECT * FROM generators WHERE source IN ('arc', 'twin') ORDER BY id").fetchall():
        t = sim.true_severity(con, gen) if gen["source"] == "twin" else None
        rows.append({"assetId": gen["code"], "source": source_label(gen), "sensorSet": gen["sensor_set"],
                     "truth": None if t is None else {**t, "faultName": fault_name(t["fault"]), "onset": iso(t["onset"]),
                                                      "critical_at": iso(t["critical_at"])},
                     "aiHealth": ai.status(con, gen)["health"]})
    return {"clock": now_iso(con), "demoStart": iso(sim.get_setting(con, "demo_start")), "generators": rows,
            "faults": [{"code": c, "name": v[0], "effect": v[1]} for c, v in FAULTS.items()]}
