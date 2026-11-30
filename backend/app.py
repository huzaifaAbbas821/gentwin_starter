"""GenTwin backend: the REST API behind the Next.js frontend (frontend/).

Start:  python scripts/13_run_backend.py      (http://127.0.0.1:8010; the frontend proxies /api to it)

Endpoints (JSON; all except /api/login and /api/health need "Authorization: Bearer <token>")
  POST /api/login                {email, password} -> {token, user}
  POST /api/logout
  GET  /api/state                everything the frontend shows (generators with live AI fields, faults, work orders,
                                 technicians, parts, notifications, history, ...) + serverNow (the demo clock)
  POST /api/action/<name>        {args: [...]} -> {result} or {error}; then the new state. Actions: backend/workflow.py
  GET  /api/generators/<id>/series?days=14   readings, healthy-twin expectation and AI health for the charts
  GET  /api/generators/<id>/ai               what the model says now and why (manager also sees the demo truth)
  GET  /api/sim                  demo clock and the hidden truth of the twin generators (manager)
  POST /api/reset                rebuild the demo database (manager)
  GET  /api/model                how the AI was trained and how well it does (from data/processed/*.csv)
  GET  /api/figures/<file>       result figures of docs/figures
  GET  /api/health               {ok: true}
"""
import json
import secrets
import sys
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import mlbridge as ml  # noqa: E402
from backend import seed, store, workflow  # noqa: E402
from backend.catalog import MODEL, MODEL_NAME, MODEL_VERSION, catalog, readings_meta  # noqa: E402
from backend.store import LOCK, STATE  # noqa: E402
from webapp import ai  # noqa: E402

app = Flask(__name__)
app.json.sort_keys = False


# ---------------------------------------------------------------- start-up and helpers

def init():
    with LOCK:
        if not store.DB_PATH.exists():
            seed.build()
        con = store.connect()
        STATE.load(con)
        con.close()


def current_user():
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        return None
    s = next((x for x in STATE["sessions"] if x["id"] == token), None)
    u = next((x for x in STATE["users"] if s and x["id"] == s["userId"]), None)
    if u is None:
        return None
    if u["role"] == "technician":
        t = STATE.find("technicians", u["id"])
        if t is None or not t.get("active", True):
            return None
    return u


def public_user(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}


def snapshot(con, user):
    data = STATE.public()
    data["generators"] = [ml.generator_live_fields(con, STATE, g) for g in data["generators"]]
    if user["role"] == "technician":
        data["techNotifications"] = [n for n in data["techNotifications"] if n.get("recipientId") == user["id"]]
    return {"serverNow": ml.now_iso(con), "me": public_user(user), **data}


def fail(msg, code=400):
    return jsonify({"error": msg}), code


@app.errorhandler(Exception)
def _error(e):
    code = getattr(e, "code", 500)
    if not isinstance(code, int):
        code = 500
    app.logger.exception(e) if code == 500 else None
    return jsonify({"error": str(e) if code != 500 else f"Server error: {e.__class__.__name__}: {e}"}), code


# ---------------------------------------------------------------- auth

@app.post("/api/login")
def login():
    body = request.get_json(silent=True) or {}
    email, password = str(body.get("email", "")).strip().lower(), str(body.get("password", ""))
    with LOCK:
        u = next((x for x in STATE["users"] if x["email"] == email), None)
        if u is None or not check_password_hash(u["passwordHash"], password):
            return fail("Invalid email or password.", 401)
        if u["role"] == "technician":
            t = STATE.find("technicians", u["id"])
            if t is None or not t.get("active", True):
                return fail("This technician account is deactivated.", 403)
        token = secrets.token_urlsafe(24)
        STATE["sessions"].append({"id": token, "userId": u["id"]})
        STATE.touch("sessions")
        con = store.connect()
        STATE.save(con)
        con.close()
    return jsonify({"token": token, "user": public_user(u)})


@app.post("/api/logout")
def logout():
    auth = request.headers.get("Authorization", "")
    with LOCK:
        STATE.set("sessions", [s for s in STATE["sessions"] if s["id"] != auth[7:]])
        con = store.connect()
        STATE.save(con)
        con.close()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- state and actions

@app.get("/api/state")
def state():
    with LOCK:
        user = current_user()
        if user is None:
            return fail("Not signed in", 401)
        con = store.connect()
        try:
            return jsonify(snapshot(con, user))
        finally:
            con.close()


@app.post("/api/action/<name>")
def action(name):
    fn = workflow.ACTIONS.get(name)
    if fn is None:
        return fail(f"Unknown action {name}", 404)
    args = (request.get_json(silent=True) or {}).get("args", [])
    with LOCK:
        user = current_user()
        if user is None:
            return fail("Not signed in", 401)
        con = store.connect()
        try:
            try:
                result = fn(con, STATE, user, *args)
            except workflow.Refused as e:
                con.rollback()
                STATE.load(con)              # drop any half-done change of the refused action
                return jsonify({"error": str(e), "state": snapshot(con, user)})
            STATE.save(con)
            return jsonify({"result": result, "state": snapshot(con, user)})
        finally:
            con.close()


@app.post("/api/reset")
def reset():
    with LOCK:
        user = current_user()
        if user is None or user["role"] != "manager":
            return fail("Only a manager can reset the demo", 403)
        seed.build(quiet=True)
        con = store.connect()
        STATE.load(con)
        con.close()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- AI views

@app.get("/api/generators/<gid>/series")
def series(gid):
    with LOCK:
        if current_user() is None:
            return fail("Not signed in", 401)
        con = store.connect()
        try:
            out = ml.series(con, gid, float(request.args.get("days", 14, type=float)))
        finally:
            con.close()
    return jsonify(out) if out is not None else fail("Unknown generator", 404)


@app.get("/api/generators/<gid>/ai")
def ai_detail(gid):
    with LOCK:
        user = current_user()
        if user is None:
            return fail("Not signed in", 401)
        con = store.connect()
        try:
            out = ml.ai_detail(con, gid, user["role"] == "manager")
        finally:
            con.close()
    return jsonify(out) if out is not None else fail("Unknown generator", 404)


@app.get("/api/sim")
def sim_view():
    with LOCK:
        user = current_user()
        if user is None or user["role"] != "manager":
            return fail("Manager only", 403)
        con = store.connect()
        try:
            return jsonify(ml.sim_overview(con))
        finally:
            con.close()


def _csv(name):
    p = ROOT / "data/processed" / name
    return pd.read_csv(p) if p.exists() else None


@app.get("/api/model")
def model_info():
    if current_user() is None:
        return fail("Not signed in", 401)
    res, ew, cmp_, det, met, cm = (_csv(n) for n in ("ml_results.csv", "ml_early_warning.csv", "ml_model_comparison.csv",
                                                      "fault_detectability.csv", "ml_model_metrics_detailed.csv",
                                                      "ml_model_confusion_matrices.csv"))
    out = {"generatorModel": MODEL, "models": MODEL_NAME, "version": MODEL_VERSION,
           "alarmRules": {s: ai.alarm_rule(s) for s in ("logbook", "logbook+3")}}
    if res is not None:
        out["results"] = json.loads(res.to_json(orient="records"))
    if ew is not None:
        rows = []
        for system, g in ew.groupby("system", sort=False):
            crit = g[(g.fault != "NONE") & g.critical_step.notna()]
            rows.append({"system": system, "episodes": len(crit), "before": float((crit.lead > 0).mean()),
                         "dayAhead": float((crit.lead >= 24).mean()), "medianLead": float(crit.lead.median()),
                         "healthyFalse": int(g[g.fault == "NONE"].false_alarm.sum()), "healthy": int((g.fault == "NONE").sum()),
                         "preOnset": int(g[g.fault != "NONE"].false_alarm.sum()), "faulty": int((g.fault != "NONE").sum())})
        out["earlyWarning"] = rows
    if cmp_ is not None:
        t = cmp_[cmp_.test_balanced_accuracy.notna()]
        out["comparison"] = json.loads(t[["sensors", "model", "cv_balanced_accuracy_mean", "cv_balanced_accuracy_std",
                                          "cv_critical_recall_mean", "test_balanced_accuracy", "test_macro_F1",
                                          "test_critical_recall", "train_minutes", "test_infer_ms_per_1000"]].to_json(orient="records"))
    if met is not None:
        pm = met[met.model == "Platform model (09)"]
        out["perClass"] = json.loads(pm.to_json(orient="records"))
    if cm is not None:
        out["confusion"] = json.loads(cm[cm.model == "Platform model (09)"].to_json(orient="records"))
    if det is not None:
        out["detectability"] = json.loads(det.to_json(orient="records"))
    out["figures"] = sorted(p.name for p in (ROOT / "docs/figures").glob("*.png"))
    return jsonify(out)


@app.get("/api/figures/<path:name>")
def figure(name):
    return send_from_directory(ROOT / "docs/figures", name)


@app.get("/api/meta")
def meta():
    return jsonify({"catalog": catalog(), "readingMeta": readings_meta(), "generatorModel": MODEL})


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


init()
