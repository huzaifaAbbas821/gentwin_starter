"""GenTwin platform: the web application (Flask).

Managers see the fleet, get alerts from the AI, and send the best-matched technician.
Technicians see their jobs, check the generator, and report what they found; that report closes the loop
(it is saved as a label for retraining, and a repair resets the AI's baseline for that generator).

Start it with:  python scripts/12_run_platform.py   (create the demo first: python scripts/11_setup_platform.py)
"""
import io
import json
import secrets
import sys
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

import numpy as np
import pandas as pd
from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from twin.faults import CLASSES, EXTRA_SENSORS, FAULTS, SENSORS  # noqa: E402
from webapp import ai, db, knowledge, recommend, sim  # noqa: E402
from webapp.db import SEVERITY  # noqa: E402

REPAIR_ACTIONS = ["Repaired", "Cleaned", "Replaced a part", "Adjusted"]
ACTIONS = REPAIR_ACTIONS + ["Nothing needed"]

app = Flask(__name__)
_key_file = ROOT / "data/platform/secret_key"
if not _key_file.exists():
    _key_file.parent.mkdir(parents=True, exist_ok=True)
    _key_file.write_text(secrets.token_hex(32))
app.secret_key = _key_file.read_text().strip()


# ---------------------------------------------------------------- helpers

def con():
    if "con" not in g:
        if not db.DB_PATH.exists():
            abort(503, "The platform database does not exist yet. Run: python scripts/11_setup_platform.py")
        g.con = db.connect()
    return g.con


@app.teardown_appcontext
def _close(exc):
    c = g.pop("con", None)
    if c is not None:
        c.close()


def login_required(role=None):
    def deco(view):
        @wraps(view)
        def wrapped(*a, **kw):
            if g.user is None:
                return redirect(url_for("login", next=request.path))
            if role and g.user["role"] != role:
                abort(403)
            return view(*a, **kw)
        return wrapped
    return deco


@app.before_request
def _load_user_and_check_csrf():
    g.user = None
    if "user_id" in session and db.DB_PATH.exists():
        g.user = con().execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    if request.method == "POST":
        token = session.get("csrf")
        if not token or request.form.get("csrf") != token:
            abort(400, "The form expired. Go back, reload the page and try again.")


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def get_generator(gid):
    gen = con().execute("SELECT * FROM generators WHERE id = ?", (gid,)).fetchone()
    if gen is None:
        abort(404)
    return gen


@app.context_processor
def _globals():
    out = {"csrf_token": csrf_token, "user": g.user, "CLASSES": CLASSES, "fault_name": knowledge.fault_name,
           "gauge": lambda c: knowledge.GAUGE_LABEL.get(c, (c, "")), "SEVERITY": SEVERITY,
           "FAULT_LIST": [(code, v[0]) for code, v in FAULTS.items()]}
    if g.user is not None:
        c = con()
        out["clock"] = db.clock(c)
        out["open_alerts"] = c.execute("SELECT COUNT(*) AS n FROM alerts WHERE status = 'open'").fetchone()["n"]
        if g.user["role"] == "technician":
            out["my_open_jobs"] = c.execute("SELECT COUNT(*) AS n FROM work_orders WHERE technician_id = ? AND status = 'assigned'",
                                            (g.user["technician_id"],)).fetchone()["n"]
    return out


@app.template_filter("when")
def _when(ts):
    if not ts:
        return "—"
    t = datetime.strptime(ts, sim.FMT)
    return f"{t.day} {t:%b %Y}, {t:%H:%M}"


@app.template_filter("short")
def _short(ts):
    if not ts:
        return "—"
    t = datetime.strptime(ts, sim.FMT)
    return f"{t.day} {t:%b}, {t:%H:%M}"


@app.template_filter("conf")
def _conf(p):
    """Model confidence; boosted trees give values like 0.99998 on twin data, which overstates real-world certainty."""
    if p is None:
        return "—"
    return "over 99%" if p > 0.99 else f"{100 * p:.0f}%"


@app.template_filter("hours")
def _hours(h):
    if h is None:
        return "—"
    h = float(h)
    if h < 36:
        return f"about {max(1, round(h))} h"
    return f"about {h / 24:.1f} days"


@app.template_filter("pct")
def _pct(p):
    return "—" if p is None else f"{100 * p:.0f}%"


def fleet():
    """Every generator with what the AI says now, the open alert and the latest reading."""
    c = con()
    rows = []
    for gen in c.execute("SELECT * FROM generators ORDER BY id").fetchall():
        st = ai.status(c, gen)
        alert = c.execute("SELECT * FROM alerts WHERE generator_id = ? AND status != 'closed' ORDER BY id DESC LIMIT 1",
                          (gen["id"],)).fetchone()
        last = c.execute("SELECT * FROM readings WHERE generator_id = ? ORDER BY ts DESC LIMIT 1", (gen["id"],)).fetchone()
        gap = (datetime.strptime(db.clock(c), sim.FMT) - datetime.strptime(last["ts"], sim.FMT)) if last else None
        stale = gap is not None and gap > timedelta(hours=24)
        days = gap.total_seconds() / 86400 if gap else 0
        rows.append({"gen": gen, "st": st, "alert": alert, "last": last, "stale": stale,
                     "stale_days": f"{days:.0f} days" if days >= 1.5 else "a day"})
    return rows


# ---------------------------------------------------------------- login

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = con().execute("SELECT * FROM users WHERE username = ?", (request.form.get("username", "").strip().lower(),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = u["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("home"))
        flash("Wrong username or password.", "error")
    techs = con().execute("SELECT u.username, t.full_name, t.skills FROM users u JOIN technicians t ON t.id = u.technician_id "
                          "ORDER BY u.id").fetchall()
    return render_template("login.html", techs=techs)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required()
def home():
    return redirect(url_for("dashboard" if g.user["role"] == "manager" else "jobs"))


# ---------------------------------------------------------------- manager: fleet

@app.route("/fleet")
@login_required("manager")
def dashboard():
    c = con()
    rows = fleet()
    alerts = c.execute("SELECT a.*, g.code, g.name, g.site FROM alerts a JOIN generators g ON g.id = a.generator_id "
                       "WHERE a.status = 'open' ORDER BY a.opened_ts").fetchall()
    alerts = sorted(alerts, key=lambda a: -SEVERITY[a["health"]])
    jobs = c.execute("SELECT w.*, g.code, g.name, t.full_name, a.fault AS ai_fault FROM work_orders w "
                     "JOIN generators g ON g.id = w.generator_id JOIN technicians t ON t.id = w.technician_id "
                     "LEFT JOIN alerts a ON a.id = w.alert_id WHERE w.status = 'assigned' ORDER BY w.assigned_ts").fetchall()
    counts = {k: sum(r["st"]["health"] == k for r in rows) for k in CLASSES}
    return render_template("dashboard.html", rows=rows, alerts=alerts, jobs=jobs, counts=counts)


@app.route("/generators/<int:gid>")
@login_required()
def generator(gid):
    c = con()
    gen = get_generator(gid)
    st = ai.status(c, gen)
    alert = c.execute("SELECT * FROM alerts WHERE generator_id = ? AND status != 'closed' ORDER BY id DESC LIMIT 1",
                      (gid,)).fetchone()
    history = c.execute("SELECT a.*, w.id AS wo_id, w.result, w.found_fault, w.action, w.closed_ts AS wo_closed, "
                        "t.full_name FROM alerts a LEFT JOIN work_orders w ON w.alert_id = a.id "
                        "LEFT JOIN technicians t ON t.id = w.technician_id WHERE a.generator_id = ? ORDER BY a.opened_ts DESC",
                        (gid,)).fetchall()
    last = c.execute("SELECT * FROM readings WHERE generator_id = ? ORDER BY ts DESC LIMIT 1", (gid,)).fetchone()
    gauges = SENSORS + (EXTRA_SENSORS if gen["sensor_set"] == "logbook+3" else [])
    invisible = knowledge.invisible_with_logbook() if gen["sensor_set"] == "logbook" else []
    checks = knowledge.CHECKS.get(st["fault"] or (alert["fault"] if alert else None), [])
    return render_template("generator.html", gen=gen, st=st, alert=alert, history=history, last=last, gauges=gauges,
                           invisible=invisible, checks=checks)


@app.route("/generators/<int:gid>/series")
@login_required()
def generator_series(gid):
    """Readings, healthy-twin expectation and AI health for the chart."""
    c = con()
    gen = get_generator(gid)
    days = request.args.get("days", 14.0, type=float)   # a bad value falls back to 14 days instead of crashing
    df = pd.read_sql_query("SELECT r.*, p.health FROM readings r LEFT JOIN predictions p ON p.reading_id = r.id "
                           "WHERE r.generator_id = ? ORDER BY r.ts", c, params=(gid,))
    if df.empty:
        return jsonify({"ts": []})
    gauges = SENSORS + (EXTRA_SENSORS if gen["sensor_set"] == "logbook+3" else [])
    for col in ["kW"] + gauges:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    # each baseline reset (after a repair) starts a new record: match the twin line to each record's own start
    resets = sorted(r["closed_ts"] for r in c.execute("SELECT closed_ts FROM work_orders WHERE generator_id = ? AND "
                                                       "reset_baseline = 1 AND status = 'done'", (gid,)).fetchall())
    segment = np.searchsorted(np.array(resets, dtype=object), df.ts.to_numpy(dtype=object), side="left") if resets else np.zeros(len(df))
    exp = pd.concat([ai.expected_healthy(part, gauges) for _, part in df.groupby(segment, sort=False)]).loc[df.index]
    start = pd.to_datetime(db.clock(c)) - timedelta(days=days)
    keep = pd.to_datetime(df.ts) > start if days > 0 else df.ts.notna()
    d, e = df[keep], exp[keep]
    shown_resets = [r for r in resets if days <= 0 or pd.to_datetime(r) > start]

    def clean(s):
        return [None if pd.isna(v) else round(float(v), 2) for v in s]

    return jsonify({"ts": list(d.ts), "kW": clean(d.kW), "resets": shown_resets, "health": [h if isinstance(h, str) else None for h in d.health],
                    "gauges": {gname: {"label": knowledge.GAUGE_LABEL[gname][0], "unit": knowledge.GAUGE_LABEL[gname][1],
                                       "reading": clean(d[gname]), "expected": clean(e[gname])} for gname in ["kW"] + gauges
                               if gname != "kW"} | {"kW": {"label": "Load", "unit": "kW", "reading": clean(d.kW), "expected": None}}})


@app.route("/generators/new", methods=["GET", "POST"])
@login_required("manager")
def generator_new():
    if request.method == "POST":
        f = request.form
        try:
            lat, lon = float(f["lat"]), float(f["lon"])
        except ValueError:
            flash("Latitude and longitude must be numbers, for example 33.68 and 73.05.", "error")
            return render_template("generator_new.html", form=f)
        code = f["code"].strip().upper()
        if not code or con().execute("SELECT 1 FROM generators WHERE code = ?", (code,)).fetchone():
            flash("Choose a code that no other generator uses.", "error")
            return render_template("generator_new.html", form=f)
        cur = con().execute("INSERT INTO generators (code, name, site, lat, lon, sensor_set, source, baseline_from, description) "
                            "VALUES (?, ?, ?, ?, ?, ?, 'manual', '0000', ?)",
                            (code, f["name"].strip(), f["site"].strip(), lat, lon, f["sensor_set"],
                             "Readings typed into the logbook or uploaded as CSV."))
        con().commit()
        flash(f"{code} added. Enter its readings in the logbook; the AI learns its normal level from the first 24.", "ok")
        return redirect(url_for("generator", gid=cur.lastrowid))
    return render_template("generator_new.html", form={})


# ---------------------------------------------------------------- manager: alerts and assigning

@app.route("/alerts")
@login_required("manager")
def alerts():
    rows = con().execute("SELECT a.*, g.code, g.name, g.site, w.id AS wo_id, t.full_name, w.result FROM alerts a "
                         "JOIN generators g ON g.id = a.generator_id LEFT JOIN work_orders w ON w.alert_id = a.id "
                         "LEFT JOIN technicians t ON t.id = w.technician_id ORDER BY a.status = 'closed', a.opened_ts DESC").fetchall()
    return render_template("alerts.html", rows=rows)


@app.route("/alerts/<int:aid>/assign", methods=["GET", "POST"])
@login_required("manager")
def assign(aid):
    c = con()
    alert = c.execute("SELECT * FROM alerts WHERE id = ?", (aid,)).fetchone()
    if alert is None:
        abort(404)
    gen = get_generator(alert["generator_id"])
    ranking = recommend.rank(c, gen, alert["fault"])
    if request.method == "POST":
        if alert["status"] != "open":
            flash("This alert already has a technician.", "error")
            return redirect(url_for("alerts"))
        tid = request.form.get("technician_id", 0, type=int)
        pick = next((r for r in ranking if r["technician"]["id"] == tid), None)
        if pick is None:
            abort(400)
        c.execute("INSERT INTO work_orders (alert_id, generator_id, technician_id, assigned_by, assigned_ts, score, score_detail) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?)", (aid, gen["id"], tid, g.user["id"], db.clock(c), pick["score"],
                                                   json.dumps({"points": pick["points"], "km": round(pick["km"], 1),
                                                               "open_jobs": pick["open_jobs"], "rank": ranking.index(pick) + 1})))
        c.execute("UPDATE alerts SET status = 'assigned' WHERE id = ?", (aid,))
        c.commit()
        flash(f"{pick['technician']['full_name']} has been sent to {gen['code']}.", "ok")
        return redirect(url_for("dashboard"))
    st = ai.status(c, gen)
    return render_template("assign.html", alert=alert, gen=gen, st=st, ranking=ranking, weights=recommend.WEIGHTS,
                           need=knowledge.FAULT_SKILL.get(alert["fault"]))


@app.route("/technicians", methods=["GET", "POST"])
@login_required("manager")
def technicians():
    c = con()
    if request.method == "POST":
        f = request.form
        skills = [s for s in knowledge.SKILLS if f.get(f"skill_{s}")]
        username = f.get("username", "").strip().lower()
        try:
            lat, lon, years = float(f["lat"]), float(f["lon"]), float(f["years"])
        except ValueError:
            flash("Latitude, longitude and years must be numbers.", "error")
            return redirect(url_for("technicians"))
        if not (f.get("full_name", "").strip() and skills and username and len(f.get("password", "")) >= 6):
            flash("Give a name, at least one skill, a username and a password of 6 or more characters.", "error")
            return redirect(url_for("technicians"))
        if c.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            flash(f"The username {username} is taken.", "error")
            return redirect(url_for("technicians"))
        cur = c.execute("INSERT INTO technicians (full_name, phone, base, lat, lon, skills, experience_years) VALUES (?,?,?,?,?,?,?)",
                        (f["full_name"].strip(), f.get("phone", "").strip(), f["base"].strip(), lat, lon, ", ".join(skills), years))
        c.execute("INSERT INTO users (username, password_hash, role, full_name, technician_id) VALUES (?, ?, 'technician', ?, ?)",
                  (username, generate_password_hash(f["password"]), f["full_name"].strip(), cur.lastrowid))
        c.commit()
        flash(f"{f['full_name'].strip()} added. They can sign in as {username}.", "ok")
        return redirect(url_for("technicians"))
    rows = c.execute("SELECT t.*, u.username, (SELECT COUNT(*) FROM work_orders w WHERE w.technician_id = t.id AND w.status = 'assigned') "
                     "AS open_jobs, (SELECT COUNT(*) FROM work_orders w WHERE w.technician_id = t.id AND w.status = 'done') AS done_jobs "
                     "FROM technicians t LEFT JOIN users u ON u.technician_id = t.id ORDER BY t.full_name").fetchall()
    return render_template("technicians.html", rows=rows, skills=knowledge.SKILLS)


@app.route("/technicians/<int:tid>/availability", methods=["POST"])
@login_required("manager")
def technician_availability(tid):
    value = request.form.get("availability")
    if value not in ("available", "on_leave"):
        abort(400)
    con().execute("UPDATE technicians SET availability = ? WHERE id = ?", (value, tid))
    con().commit()
    return redirect(url_for("technicians"))


# ---------------------------------------------------------------- jobs (technicians report back)

@app.route("/jobs")
@login_required()
def jobs():
    q = ("SELECT w.*, g.code, g.name, g.site, t.full_name, a.fault AS ai_fault, a.peak_health FROM work_orders w "
         "JOIN generators g ON g.id = w.generator_id JOIN technicians t ON t.id = w.technician_id "
         "LEFT JOIN alerts a ON a.id = w.alert_id")
    if g.user["role"] == "technician":
        rows = con().execute(q + " WHERE w.technician_id = ? ORDER BY w.status, w.assigned_ts DESC", (g.user["technician_id"],)).fetchall()
    else:
        rows = con().execute(q + " ORDER BY w.status, w.assigned_ts DESC").fetchall()
    return render_template("jobs.html", rows=rows)


@app.route("/jobs/<int:wid>", methods=["GET", "POST"])
@login_required()
def job(wid):
    c = con()
    wo = c.execute("SELECT w.*, t.full_name FROM work_orders w JOIN technicians t ON t.id = w.technician_id WHERE w.id = ?",
                   (wid,)).fetchone()
    if wo is None:
        abort(404)
    is_mine = g.user["role"] == "technician" and g.user["technician_id"] == wo["technician_id"]
    if g.user["role"] == "technician" and not is_mine:
        abort(403)
    alert = c.execute("SELECT * FROM alerts WHERE id = ?", (wo["alert_id"],)).fetchone()
    gen = get_generator(wo["generator_id"])
    if request.method == "POST":
        if not is_mine or wo["status"] != "assigned":
            abort(403)
        f = request.form
        result, action = f.get("result"), f.get("action")
        if result not in ("confirmed", "different_fault", "no_fault") or action not in ACTIONS:
            flash("Choose what you found and what you did.", "error")
            return redirect(url_for("job", wid=wid))
        found = {"confirmed": alert["fault"], "no_fault": "NONE"}.get(result) or f.get("found_fault")
        if found not in FAULTS and found != "NONE":
            flash("Choose the fault you found.", "error")
            return redirect(url_for("job", wid=wid))
        now = db.clock(c)
        reset = 1 if f.get("reset_baseline") else 0
        c.execute("UPDATE work_orders SET status = 'done', result = ?, found_fault = ?, action = ?, notes = ?, reset_baseline = ?, "
                  "closed_ts = ? WHERE id = ?", (result, found, action, f.get("notes", "").strip(), reset, now, wid))
        c.execute("UPDATE alerts SET status = 'closed', closed_ts = ? WHERE id = ?", (now, alert["id"]))
        if gen["source"] == "twin" and action in REPAIR_ACTIONS:
            truth = sim.true_severity(c, gen)
            if truth and truth["fault"] == found:
                sim.repair(c, gen["id"])          # the real (simulated) fault is fixed only if it was the one repaired
        if reset:
            c.execute("UPDATE generators SET baseline_from = ? WHERE id = ?", (now, gen["id"]))
        c.commit()
        flash("Report saved. The job is closed and your finding is stored as a label for the AI.", "ok")
        return redirect(url_for("jobs"))
    st = ai.status(c, gen)
    opened = c.execute("SELECT * FROM predictions WHERE reading_id = ?", (alert["reading_id"],)).fetchone() if alert else None
    signals = json.loads(opened["signals"])["top"] if opened and opened["signals"] else []
    truth = sim.true_severity(c, gen) if gen["source"] == "twin" else None
    return render_template("job.html", wo=wo, alert=alert, gen=gen, st=st, signals=signals, is_mine=is_mine, truth=truth,
                           checks=knowledge.CHECKS.get(alert["fault"], []) if alert else [], actions=ACTIONS,
                           detail=json.loads(wo["score_detail"]) if wo["score_detail"] else {})


# ---------------------------------------------------------------- logbook (typed readings and CSV upload)

@app.route("/logbook", methods=["GET", "POST"])
@login_required()
def logbook():
    c = con()
    gens = c.execute("SELECT * FROM generators ORDER BY id").fetchall()
    if request.method == "POST":
        gen = get_generator(request.form.get("generator_id", 0, type=int))
        gauges = SENSORS + (EXTRA_SENSORS if gen["sensor_set"] == "logbook+3" else [])
        try:
            ts = datetime.strptime(request.form["ts"].replace("T", " ")[:16], "%Y-%m-%d %H:%M").strftime(sim.FMT)
        except ValueError:
            flash("Give the date and time of the reading.", "error")
            return redirect(url_for("logbook", generator_id=gen["id"]))
        values, problems = {}, []
        for col in ["kW"] + gauges:
            raw = request.form.get(col, "").strip()
            if raw == "":
                if col == "kW":
                    problems.append("Load (kW) is needed: the AI compares every gauge with the twin at this load.")
                values[col] = None
                continue
            try:
                v = float(raw)
            except ValueError:
                problems.append(f"{knowledge.GAUGE_LABEL[col][0]}: '{raw}' is not a number.")
                continue
            lo, hi = knowledge.LIMITS[col]
            if not lo <= v <= hi:
                problems.append(f"{knowledge.GAUGE_LABEL[col][0]} {v:g} is outside {lo}-{hi} {knowledge.GAUGE_LABEL[col][1]}; check the reading.")
            values[col] = v
        latest = c.execute("SELECT MAX(ts) AS t FROM readings WHERE generator_id = ?", (gen["id"],)).fetchone()["t"]
        if latest and ts <= latest:
            problems.append(f"{gen['code']} already has a reading at {_when(latest)}. A new reading must be later.")
        if problems:
            for p in problems:
                flash(p, "error")
            return redirect(url_for("logbook", generator_id=gen["id"]))
        cols = list(values)
        c.execute(f"INSERT INTO readings (generator_id, ts, {', '.join(cols)}, origin, entered_by) VALUES (?, ?, "
                  f"{', '.join('?' * len(cols))}, 'logbook', ?)", (gen["id"], ts, *values.values(), g.user["id"]))
        ai.update_predictions(c, gen)
        c.commit()
        st = ai.status(c, gen)
        flash(f"Reading saved for {gen['code']}. The AI now says: {st['health']}.", "ok")
        return redirect(url_for("generator", gid=gen["id"]))
    sel = request.args.get("generator_id", type=int) or (gens[0]["id"] if gens else None)
    return render_template("logbook.html", gens=gens, sel=sel, clock_input=db.clock(c)[:16].replace(" ", "T"),
                           sensors=SENSORS, extra=EXTRA_SENSORS)


@app.route("/logbook/upload", methods=["POST"])
@login_required()
def logbook_upload():
    c = con()
    gen = get_generator(request.form.get("generator_id", 0, type=int))
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a CSV file to upload.", "error")
        return redirect(url_for("logbook", generator_id=gen["id"]))
    try:
        df = pd.read_csv(io.BytesIO(file.read()))
    except Exception:
        flash("That file could not be read as CSV.", "error")
        return redirect(url_for("logbook", generator_id=gen["id"]))
    tcol = next((x for x in ("ts", "dt", "datetime", "time") if x in df.columns), None)
    if tcol is None or "kW" not in df.columns:
        flash("The CSV needs a time column (ts or dt) and a kW column, plus gauge columns named as in the ARC Gloria logbook.", "error")
        return redirect(url_for("logbook", generator_id=gen["id"]))
    gauges = SENSORS + (EXTRA_SENSORS if gen["sensor_set"] == "logbook+3" else [])
    df["ts"] = pd.to_datetime(df[tcol], errors="coerce").dt.strftime(sim.FMT)
    df = df.dropna(subset=["ts", "kW"]).sort_values("ts")
    latest = c.execute("SELECT MAX(ts) AS t FROM readings WHERE generator_id = ?", (gen["id"],)).fetchone()["t"]
    if latest:
        df = df[df.ts > latest]
    cols = ["kW"] + [x for x in gauges if x in df.columns]
    for x in cols:   # a typing error such as "26..1" becomes an empty cell instead of crashing the upload
        df[x] = pd.to_numeric(df[x], errors="coerce")
    df = df.dropna(subset=["kW"])
    rows = [(gen["id"], r["ts"], *(None if pd.isna(r[x]) else float(r[x]) for x in cols), g.user["id"]) for _, r in df.iterrows()]
    c.executemany(f"INSERT OR IGNORE INTO readings (generator_id, ts, {', '.join(cols)}, origin, entered_by) "
                  f"VALUES (?, ?, {', '.join('?' * len(cols))}, 'upload', ?)", rows)
    ai.update_predictions(c, gen)
    c.commit()
    missing = [knowledge.GAUGE_LABEL[x][0] for x in gauges if x not in df.columns]
    flash(f"{len(rows)} readings added to {gen['code']}." + (f" Not in the file: {', '.join(missing)}." if missing else ""), "ok")
    return redirect(url_for("generator", gid=gen["id"]))


# ---------------------------------------------------------------- simulation control (demo)

@app.route("/simulation")
@login_required("manager")
def simulation():
    c = con()
    gens = c.execute("SELECT g.*, s.fault AS sim_fault FROM generators g LEFT JOIN sim_state s ON s.generator_id = g.id "
                     "WHERE g.source IN ('arc', 'twin') ORDER BY g.id").fetchall()
    rows = [{"gen": x, "truth": sim.true_severity(c, x) if x["source"] == "twin" else None, "st": ai.status(c, x)} for x in gens]
    return render_template("simulation.html", rows=rows, faults=FAULTS, demo_start=db.get_setting(c, "demo_start"))


@app.route("/simulation/advance", methods=["POST"])
@login_required("manager")
def simulation_advance():
    hours = request.form.get("hours", 0, type=int)
    if not 1 <= hours <= 24 * 14:
        abort(400)
    c = con()
    before = c.execute("SELECT COUNT(*) AS n FROM alerts").fetchone()["n"]
    added = sim.advance(c, hours)
    new = c.execute("SELECT COUNT(*) AS n FROM alerts").fetchone()["n"] - before
    flash(f"Clock moved {hours} h to {_when(db.clock(c))}. {added} new readings" +
          (f", {new} new alert{'s' if new != 1 else ''}." if new else ", no new alerts."), "ok")
    return redirect(request.form.get("back") or url_for("simulation"))


@app.route("/simulation/fault", methods=["POST"])
@login_required("manager")
def simulation_fault():
    c = con()
    gen = get_generator(request.form.get("generator_id", 0, type=int))
    fault = request.form.get("fault")
    if gen["source"] != "twin" or fault not in FAULTS:
        abort(400)
    days = max(1.0, min(30.0, request.form.get("days", 5.0, type=float)))
    shape = 2.0 if request.form.get("shape") == "speeding" else 1.0
    target = request.form.get("sens_target") if fault == "SENS" else None
    sim.start_fault(c, gen["id"], fault, days, shape, target)
    c.commit()
    flash(f"{knowledge.fault_name(fault)} started on {gen['code']}; it reaches Critical in {days:g} days. Advance the clock to watch the AI.", "ok")
    return redirect(url_for("simulation"))


@app.route("/simulation/reset", methods=["POST"])
@login_required("manager")
def simulation_reset():
    from webapp import setup_demo
    c = g.pop("con", None)
    if c is not None:
        c.close()
    setup_demo.build(quiet=True)
    session.clear()
    flash("The demo has been reset to its starting point. Sign in again.", "ok")
    return redirect(url_for("login"))


# ---------------------------------------------------------------- closed loop: technician reports as labels

@app.route("/feedback")
@login_required("manager")
def feedback():
    rows = con().execute("SELECT w.*, g.code, g.name, t.full_name, a.fault AS ai_fault, a.peak_health, a.opened_ts FROM work_orders w "
                         "JOIN generators g ON g.id = w.generator_id JOIN technicians t ON t.id = w.technician_id "
                         "LEFT JOIN alerts a ON a.id = w.alert_id WHERE w.status = 'done' ORDER BY w.closed_ts DESC").fetchall()
    n = len(rows)
    summary = {k: sum(r["result"] == k for r in rows) for k in ("confirmed", "different_fault", "no_fault")}
    return render_template("feedback.html", rows=rows, n=n, summary=summary)


@app.route("/feedback/labels.csv")
@login_required("manager")
def feedback_labels():
    """Readings around every closed job, labelled with what the technician found (ready for retraining)."""
    c = con()
    parts = []
    for w in c.execute("SELECT w.*, a.opened_ts, a.fault AS ai_fault, a.peak_health, g.code FROM work_orders w "
                       "JOIN alerts a ON a.id = w.alert_id JOIN generators g ON g.id = w.generator_id WHERE w.status = 'done'").fetchall():
        start = (datetime.strptime(w["opened_ts"], sim.FMT) - timedelta(hours=48)).strftime(sim.FMT)
        df = pd.read_sql_query("SELECT * FROM readings WHERE generator_id = ? AND ts >= ? AND ts <= ? ORDER BY ts", c,
                               params=(w["generator_id"], start, w["closed_ts"]))
        df.insert(0, "generator", w["code"])
        df.insert(0, "work_order", w["id"])
        df["ai_fault"], df["ai_peak_health"] = w["ai_fault"], w["peak_health"]
        df["technician_result"], df["label_fault"] = w["result"], w["found_fault"]
        parts.append(df.drop(columns=["id", "generator_id", "entered_by"]))
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["work_order", "generator", "ts", "label_fault"])
    return Response(out.to_csv(index=False), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=gentwin_technician_labels.csv"})


# ---------------------------------------------------------------- how it works (for the panel)

@app.route("/about")
@login_required()
def about():
    res = ROOT / "data/processed/ml_results.csv"
    ew = ROOT / "data/processed/ml_early_warning.csv"
    results = {}
    if res.exists():
        for r in pd.read_csv(res).to_dict("records"):
            results[(r["model"], r["sensors"])] = r
    early = []
    if ew.exists():
        e = pd.read_csv(ew)
        faulty = e[(e.fault != "NONE") & e.critical_step.notna()]
        for system, grp in faulty.groupby("system", sort=False):
            healthy = e[(e.fault == "NONE") & (e.system == system)]
            all_faulty = e[(e.fault != "NONE") & (e.system == system)]
            early.append({"system": system, "episodes": len(grp), "before": float((grp.lead > 0).mean()),
                          "day": float((grp.lead >= 24).mean()), "lead": float(grp.lead.median()),
                          "false": int(healthy.false_alarm.sum()), "healthy": len(healthy),
                          "pre_onset": int(all_faulty.false_alarm.sum()), "faulty": len(all_faulty)})
        order = {"Gauge alarms (ARC normal ranges)": 0, "AI, logbook, original rule": 1, "AI, logbook": 2,
                 "AI, logbook+3, original rule": 3, "AI, logbook+3": 4}
        early.sort(key=lambda r: order.get(r["system"], 9))
    rules = {}
    for s in ("logbook", "logbook+3"):
        try:
            rules[s] = ai.alarm_rule(s)
        except ai.ModelsMissing:
            pass
    return render_template("about.html", results=results, early=early, rules=rules)


@app.errorhandler(ai.ModelsMissing)
def _models_missing(e):
    return render_template("error.html", title="The AI models are missing", message=str(e)), 500


@app.errorhandler(403)
def _forbidden(e):
    return render_template("error.html", title="Not available for your role",
                           message="Your account cannot open this page. Use the menu to go back."), 403


@app.errorhandler(404)
def _not_found(e):
    return render_template("error.html", title="Page not found", message="That page does not exist."), 404


@app.errorhandler(400)
def _bad(e):
    return render_template("error.html", title="That did not work", message=e.description), 400


@app.errorhandler(503)
def _unavailable(e):
    return render_template("error.html", title="Set up the platform first", message=e.description), 503
