"""Workflow actions of the platform, on the server. Each action is the server version of the action of the same
name in the frontend's store (frontend/src/lib/store.ts) and keeps its rules: who may do it, from which task
status, what it writes to the timeline, the fault, the generator, notifications and history.

Every action:  action(con, st, user, **args) -> result      (raise Refused("message") to refuse)
Times are the platform's demo clock (backend/mlbridge.now_iso), so the AI and the workflow share one time line.

Closed loop: when a technician completes a task with "Fault rectified", the AI alert is closed, the AI baseline of
that generator is reset, and (on a twin generator) the simulated fault is removed if it was the fault repaired.
The technician's final diagnosis is stored as a label (labels) for retraining.
"""
import secrets

from backend import mlbridge as ml
from backend.catalog import CODE_BY_NAME, MODEL, RATED_KVA, catalog, readings_meta
from webapp import sim

ALLOW_DECLINE = True
ACTIVE = ["Assigned", "Accepted", "In Progress", "On Hold"]
OUTCOMES = ["Fault rectified", "Partially rectified", "Not rectified – follow-up needed"]
CAT = catalog()
RMETA = readings_meta()


class Refused(Exception):
    """An action that is not allowed; the message is shown to the user."""


def uid():
    return secrets.token_hex(4)


def need_manager(user):
    if user["role"] != "manager":
        raise Refused("Only a manager can do this")


# ---------------------------------------------------------------- small helpers (same as the store's)

def _ctx(con, st, user):
    return {"now": ml.now_iso(con), "me": user["name"] if user else "System"}


def note(c, type_, title, message, severity=None, link=None):
    return ml._note(c["now"], type_, title, message, severity, link)


def tnote(c, recipient, type_, title, message, link=None):
    return ml._note(c["now"], type_, title, message, None, link, recipient)


def hist(c, type_, asset, title, detail, **extra):
    return ml._hist(c["now"], type_, asset, title, detail, extra)


def tl(c, text, status=None):
    e = {"id": uid(), "at": c["now"], "by": c["me"], "text": text}
    if status:
        e["status"] = status
    return e


def audit(c, text, by=None):
    return {"id": uid(), "at": c["now"], "by": by or c["me"], "action": text}


def wo_of(st, wid):
    w = st.find("workOrders", wid)
    if w is None:
        raise Refused("Work order not found")
    return w


def reserved_qty(st, part_id, exclude=None):
    return sum(a["qty"] for w in st["workOrders"] if w["status"] not in ("Completed", "Cancelled") and w["id"] != exclude
               for a in w["allocations"] if a["partId"] == part_id)


def available_qty(st, p):
    return p["quantity"] - reserved_qty(st, p["id"])


def upsert_alloc(lst, part_id, qty):
    for a in lst:
        if a["partId"] == part_id:
            a["qty"] += qty
            return lst
    return lst + [{"partId": part_id, "qty": qty}]


def own(st, user, wid, allowed):
    w = st.find("workOrders", wid)
    if w is None:
        raise Refused("Work order not found")
    if w.get("assignedTo") != user["id"]:
        raise Refused("This task is not assigned to you")
    if w["status"] not in allowed:
        raise Refused(f'Not allowed while the task is "{w["status"]}"')
    return w


def set_gen_status(st, asset, op):
    g = st.find("generators", asset)
    if g:
        g["operationalStatus"] = op
        st.touch("generators")


def step(con, st, c, w, status, text, kind, fault_status=None, op=None):
    """One status change done by the technician (timeline + fault + generator + manager notification + history)."""
    w["status"] = status
    w["timeline"].append(tl(c, text, status))
    if fault_status and w.get("faultId"):
        f = st.find("faults", w["faultId"])
        if f:
            f["status"] = fault_status
            f["audit"].append(audit(c, text))
    if op:
        set_gen_status(st, w["assetId"], op)
    st["notifications"].insert(0, note(c, kind, f"Task {status.lower()}", f"{w['id']}: {c['me']} – {text}", link=f"/manager/tasks/{w['id']}"))
    st["history"].insert(0, hist(c, "Task", w["assetId"], f"{w['id']} → {status}", text, technicianId=w.get("assignedTo"), severity=w["severity"]))
    st.touch("workOrders", "faults", "notifications", "history")


def notify_assignee(st, c, w, title, message):
    if w.get("assignedTo"):
        st["techNotifications"].insert(0, tnote(c, w["assignedTo"], "progress", title, f"{w['id']}: {message}", f"/technician/tasks/{w['id']}"))
        st.touch("techNotifications")


# ---------------------------------------------------------------- generators and technicians (manager)

LIVE_FIELDS = ("health", "aiHealth", "latestReadings", "lastDiagnosticAt", "ai", "dataSource")


def saveGenerator(con, st, user, g):
    need_manager(user)
    c = _ctx(con, st, user)
    gid = str(g.get("id", "")).strip().upper()
    if not gid:
        raise Refused("Give the asset an ID")
    doc = {k: v for k, v in g.items() if k not in LIVE_FIELDS}
    doc.update({"id": gid, "model": MODEL, "ratedCapacityKva": doc.get("ratedCapacityKva") or RATED_KVA})
    old = st.find("generators", gid)
    if old:
        old.update(doc)
    else:
        doc.setdefault("sensorSet", "logbook")
        doc.setdefault("active", True)
        doc.setdefault("operationalStatus", "Running")
        st["generators"].insert(0, doc)
        con.execute("INSERT INTO generators (code, name, site, lat, lon, sensor_set, source, baseline_from, description) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'manual', '0000', ?)",
                    (gid, doc.get("siteName", gid), doc.get("siteName", ""), float(doc.get("lat") or 0), float(doc.get("lng") or 0),
                     doc["sensorSet"] if doc["sensorSet"] in ("logbook", "logbook+3") else "logbook",
                     "Registered by the manager; readings come from the logbook entry form or CSV upload."))
    st["history"].insert(0, hist(c, "Generator", gid, "Asset updated" if old else "Asset registered", f"{gid} at {doc.get('siteName', '')}"))
    st.touch("generators", "history")
    return gid


def toggleGenerator(con, st, user, id):
    need_manager(user)
    g = st.find("generators", id)
    if g:
        g["active"] = not g.get("active", True)
        st.touch("generators")


SELF_EDITABLE = ("phone", "availability", "skills", "certifications", "baseLocation", "lat", "lng")


def saveTechnician(con, st, user, t):
    """Manager: add or edit any technician. Technician: edit only their own profile fields (not 'active')."""
    from werkzeug.security import generate_password_hash
    old = st.find("technicians", t.get("id"))
    if user["role"] == "technician":
        if old is None or old["id"] != user["id"]:
            raise Refused("You can only change your own profile")
        old.update({k: t[k] for k in SELF_EDITABLE if k in t})
        st.touch("technicians")
        return old["id"]
    if old:
        old.update(t)
    else:
        t["id"] = t.get("id") or f"t{len(st['technicians']) + 1}-{uid()[:3]}"
        st["technicians"].insert(0, t)
        email = t["email"].strip().lower()
        if any(u["email"] == email for u in st["users"]):
            raise Refused("A user with this email already exists")
        st["users"].append({"id": t["id"], "name": t["name"], "email": email, "role": "technician",
                            "passwordHash": generate_password_hash("tech123")})
        st.touch("users")
    st.touch("technicians")
    return t["id"]


def toggleTechnician(con, st, user, id):
    need_manager(user)
    t = st.find("technicians", id)
    if t:
        t["active"] = not t.get("active", True)
        st.touch("technicians")


# ---------------------------------------------------------------- diagnostics and faults

def runDiagnostic(con, st, user, assetId):
    """Run the real model now on this generator's latest readings (manager)."""
    need_manager(user)
    gen = ml.ml_gen(con, assetId)
    if gen is None:
        raise Refused("Unknown asset")
    c = _ctx(con, st, user)
    dx = ml.diagnostic_record(con, st, gen, f"Run by {c['me']}")
    st["diagnostics"].insert(0, dx)
    st["history"].insert(0, hist(c, "Diagnostic", assetId, f"AI: {dx['predictedClass']}",
                                 f"{dx['severity']} · confidence {round(dx['confidence'] * 100)}% · {dx['modelName']}",
                                 severity=dx["severity"], faultType=dx["predictedClass"], subsystem=dx["subsystem"]))
    st.touch("diagnostics", "history")
    return dx


def reportManualFault(con, st, user, assetId, faultType, description):
    c = _ctx(con, st, user)
    cat = CAT.get(faultType)
    if cat is None or cat["severity"] == "Normal":
        raise Refused("Select a fault type")
    if len(description.strip()) < 5:
        raise Refused("Describe the symptoms")
    fid = ml._next_id(st["faults"], "F-", 1001)
    f = {"id": fid, "assetId": assetId, "faultType": faultType, "subsystem": cat["subsystem"], "severity": cat["severity"],
         "source": "Manual Report", "status": "Open", "reportedAt": c["now"], "reportedBy": c["me"], "description": description.strip(),
         "audit": [audit(c, "Manual fault report submitted")]}
    st["faults"].insert(0, f)
    st["notifications"].insert(0, note(c, "fault", f"{cat['severity']} fault reported", f"{assetId}: {faultType} (manual)", cat["severity"], "/manager/faults"))
    st["history"].insert(0, hist(c, "Fault", assetId, f"Fault {fid} opened", f"{faultType} (Manual Report)",
                                 subsystem=cat["subsystem"], faultType=faultType, severity=cat["severity"]))
    st.touch("faults", "notifications", "history")
    return fid


def setFaultStatus(con, st, user, id, status, note_text=None):
    need_manager(user)
    c = _ctx(con, st, user)
    f = st.find("faults", id)
    if f is None:
        raise Refused("Fault not found")
    f["status"] = status
    f["audit"].append(audit(c, f"Status → {status}" + (f" ({note_text})" if note_text else "")))
    if status == "Resolved":
        ml.close_alert(con, f)
    st["history"].insert(0, hist(c, "Fault", f["assetId"], f"Fault {id} → {status}", f["faultType"],
                                 subsystem=f["subsystem"], faultType=f["faultType"], severity=f["severity"]))
    st.touch("faults", "history")


# ---------------------------------------------------------------- work orders (manager)

def createWorkOrder(con, st, user, i):
    need_manager(user)
    c = _ctx(con, st, user)
    wid = ml._next_id(st["workOrders"], "WO-", 1001)
    wo = {**i, "id": wid, "status": "Pending Assignment", "createdAt": c["now"], "allocations": [], "usedParts": [],
          "timeline": [tl(c, "Work order created", "Pending Assignment")]}
    if not wo.get("faultId"):
        wo.pop("faultId", None)
    st["workOrders"].insert(0, wo)
    f = st.find("faults", i.get("faultId"))
    if f:
        f["workOrderId"] = wid
        if f["status"] == "Open":
            f["status"] = "Acknowledged"
        f["audit"].append(audit(c, f"Work order {wid} created"))
    st["history"].insert(0, hist(c, "Task", i["assetId"], f"{wid} created", i["title"], severity=i["severity"]))
    st.touch("workOrders", "faults", "history")
    return wid


def assignWorkOrder(con, st, user, woId, techId, meta):
    need_manager(user)
    c = _ctx(con, st, user)
    wo, t = wo_of(st, woId), st.find("technicians", techId)
    if t is None:
        raise Refused("Technician not found")
    overridden = bool(meta.get("recommendedId")) and meta.get("recommendedId") != techId
    st["assignments"].insert(0, {"id": f"A-{len(st['assignments']) + 1}", "workOrderId": woId, "assetId": wo["assetId"],
                                 "technicianId": techId, "recommendedId": meta.get("recommendedId"), "score": meta.get("score"),
                                 "overridden": overridden, "reason": meta.get("overrideReason"), "at": c["now"], "by": c["me"]})
    wo.update({"assignedTo": techId, "status": "Assigned"})
    wo["timeline"].append(tl(c, f"Assigned to {t['name']}" + (" (manager override)" if overridden else ""), "Assigned"))
    st["notifications"].insert(0, note(c, "assignment", "Work order dispatched", f"{woId} assigned to {t['name']}", link=f"/manager/tasks/{woId}"))
    st["techNotifications"].insert(0, tnote(c, techId, "assignment", "New work order assigned", f"{woId} · {wo['title']} ({wo['assetId']})", f"/technician/tasks/{woId}"))
    st["history"].insert(0, hist(c, "Assignment", wo["assetId"], f"{woId} assigned to {t['name']}",
                                 "Manager override of recommendation" if overridden else f"Followed recommendation (score {meta.get('score', '–')})",
                                 technicianId=techId, severity=wo["severity"]))
    st.touch("workOrders", "assignments", "notifications", "techNotifications", "history")


def setTaskStatus(con, st, user, id, status, note_text):
    need_manager(user)
    c = _ctx(con, st, user)
    w = wo_of(st, id)
    w["status"] = status
    w["timeline"].append(tl(c, note_text, status))
    st["history"].insert(0, hist(c, "Task", w["assetId"], f"{id} → {status}", note_text))
    notify_assignee(st, c, w, f"Task {status.lower()}", note_text)
    st.touch("workOrders", "history")


def addTaskNote(con, st, user, id, text):
    need_manager(user)
    c = _ctx(con, st, user)
    w = wo_of(st, id)
    w["timeline"].append(tl(c, f"Manager note: {text}"))
    notify_assignee(st, c, w, "Message from manager", text)
    st.touch("workOrders")


def allocatePart(con, st, user, woId, partId, qty):
    need_manager(user)
    c = _ctx(con, st, user)
    p = st.find("parts", partId)
    if p is None:
        raise Refused("Part not found")
    if not isinstance(qty, (int, float)) or qty < 1:
        raise Refused("Quantity must be at least 1")
    avail = available_qty(st, p)
    if qty > avail:
        raise Refused(f"Only {avail} {p['unit']} available")
    w = wo_of(st, woId)
    w["allocations"] = upsert_alloc(w["allocations"], partId, int(qty))
    w["timeline"].append(tl(c, f"Allocated {int(qty)} {p['unit']} × {p['name']}"))
    st["history"].insert(0, hist(c, "Parts", w["assetId"], f"Parts allocated to {woId}", f"{int(qty)} × {p['name']}"))
    st.touch("workOrders", "history")


def savePart(con, st, user, p):
    need_manager(user)
    old = st.find("parts", p.get("id"))
    if old:
        old.update(p)
    else:
        st["parts"].insert(0, p)
    st.touch("parts")


def decidePartRequest(con, st, user, id, status, approvedQty, note_text):
    need_manager(user)
    c = _ctx(con, st, user)
    r = st.find("partRequests", id)
    if r is None:
        raise Refused("Request not found")
    if status != "Rejected":
        allocatePart(con, st, user, r["workOrderId"], r["partId"], approvedQty)
    r.update({"status": status, "approvedQty": 0 if status == "Rejected" else approvedQty, "decisionNote": note_text, "decidedAt": c["now"]})
    st["notifications"].insert(0, note(c, "part_request", f"Part request {status.lower()}", f"{id} for {r['workOrderId']}", link="/manager/part-requests"))
    msg = f"{id}" + ("" if status == "Rejected" else f" – {approvedQty} approved") + (f": {note_text}" if note_text else "")
    st["techNotifications"].insert(0, tnote(c, r["technicianId"], "part_request", f"Part request {status.lower()}", msg, "/technician/part-requests"))
    st.touch("partRequests", "notifications", "techNotifications")


def markRead(con, st, user, id):
    for n in st["notifications"]:
        if n["id"] == id:
            n["read"] = True
    st.touch("notifications")


def markAllRead(con, st, user):
    for n in st["notifications"]:
        n["read"] = True
    st.touch("notifications")


def _finish(con, st, c, w, outcome, summary, by):
    """Shared by completeTask and simulateTechnician: close the work order, update fault, generator, parts, AI."""
    rectified = outcome == "Fault rectified"
    w.update({"status": "Completed", "completedAt": c["now"], "workSummary": summary})
    ai_note = ""
    f = st.find("faults", w.get("faultId"))
    if f:
        if rectified:
            f["status"] = "Resolved"
            f["audit"].append(audit(c, "Resolved on task completion", by))
            ai_note = ml.on_rectified(con, f)
        else:
            f["status"] = "Open"
            f.pop("workOrderId", None)
            f["audit"].append(audit(c, f"Task {w['id']} closed – {outcome}; follow-up work order needed", by))
        st["labels"].insert(0, {"id": f"L-{len(st['labels']) + 1}", "at": c["now"], "workOrderId": w["id"], "assetId": w["assetId"],
                                "faultId": f["id"], "aiFault": f.get("aiFault"), "finalFault": f["faultType"],
                                "diagnosisChanged": bool(f.get("aiFault")) and f.get("aiFault") != f["faultType"],
                                "source": f["source"], "outcome": outcome, "technicianId": w.get("assignedTo")})
        st.touch("labels")
    w["timeline"].append({"id": uid(), "at": c["now"], "by": by, "text": f"Completed – {outcome}.{ai_note}", "status": "Completed"})
    set_gen_status(st, w["assetId"], "Stopped" if outcome.startswith("Not rectified") else "Running")
    for p in st["parts"]:
        u = next((x for x in w["usedParts"] if x["partId"] == p["id"]), None)
        if u:
            p["quantity"] = max(0, p["quantity"] - u["qty"])
    for r in st["partRequests"]:
        if r["workOrderId"] == w["id"] and r["status"] in ("Approved", "Partially Approved"):
            r["status"] = "Fulfilled"
    st.touch("workOrders", "faults", "parts", "partRequests")
    return ai_note


def simulateTechnician(con, st, user, woId, action):
    """Demo only: the manager plays the technician's step (accept / start / hold / complete)."""
    need_manager(user)
    c = _ctx(con, st, user)
    w = wo_of(st, woId)
    t = st.find("technicians", w.get("assignedTo"))
    name = t["name"] if t else "Technician"
    status = {"accept": "Accepted", "start": "In Progress", "hold": "On Hold", "complete": "Completed"}[action]
    text = {"accept": "Accepted task", "start": "Work started on site", "hold": "Placed on hold – waiting for parts",
            "complete": "Completed – fault rectified and unit tested"}[action]
    if action == "complete":
        if not w["usedParts"]:
            w["usedParts"] = [dict(a) for a in w["allocations"]]
        _finish(con, st, c, w, "Fault rectified", "Fault rectified and unit tested under load (simulated technician report).", name)
    else:
        w["status"] = status
        w["timeline"].append({"id": uid(), "at": c["now"], "by": name, "text": text, "status": status})
        if action == "start":
            f = st.find("faults", w.get("faultId"))
            if f:
                f["status"] = "Under Maintenance"
                f["audit"].append(audit(c, "Maintenance started", name))
            set_gen_status(st, w["assetId"], "Under Maintenance")
    kind = {"accept": "acceptance", "complete": "completion"}.get(action, "progress")
    st["notifications"].insert(0, note(c, kind, f"Task {status.lower()}", f"{woId}: {name} – {text}", link=f"/manager/tasks/{woId}"))
    st["history"].insert(0, hist(c, "Task", w["assetId"], f"{woId} → {status}", text, technicianId=w.get("assignedTo"), severity=w["severity"]))
    st.touch("workOrders", "faults", "notifications", "history")


# ---------------------------------------------------------------- technician actions

def acceptTask(con, st, user, woId):
    w = own(st, user, woId, ["Assigned"])
    step(con, st, _ctx(con, st, user), w, "Accepted", "Accepted task", "acceptance")


def declineTask(con, st, user, woId, reason):
    if not ALLOW_DECLINE:
        raise Refused("Declining is disabled by the manager workflow")
    w = own(st, user, woId, ["Assigned", "Accepted"])
    why = reason.strip()
    if len(why) < 5:
        raise Refused("Give a reason (min 5 characters)")
    c = _ctx(con, st, user)
    tech = w.get("assignedTo")
    w.update({"assignedTo": None, "status": "Pending Assignment"})
    w["timeline"].append(tl(c, f"Declined by {c['me']}: {why}", "Pending Assignment"))
    st["notifications"].insert(0, note(c, "assignment", "Assignment declined", f"{woId}: {c['me']} declined – {why}", link=f"/manager/recommendations?wo={woId}"))
    st["history"].insert(0, hist(c, "Assignment", w["assetId"], f"{woId} declined by {c['me']}", why, technicianId=tech, severity=w["severity"]))
    st.touch("workOrders", "notifications", "history")


def startWork(con, st, user, woId):
    w = own(st, user, woId, ["Accepted"])
    step(con, st, _ctx(con, st, user), w, "In Progress", "Work started on site", "progress", "Under Maintenance", "Under Maintenance")


def holdTask(con, st, user, woId, reason):
    w = own(st, user, woId, ["In Progress"])
    if len(reason.strip()) < 5:
        raise Refused("Give the reason the task is blocked (min 5 characters)")
    step(con, st, _ctx(con, st, user), w, "On Hold", f"Placed on hold: {reason.strip()}", "progress")


def resumeTask(con, st, user, woId):
    w = own(st, user, woId, ["On Hold"])
    step(con, st, _ctx(con, st, user), w, "In Progress", "Work resumed", "progress")


def addProgressNote(con, st, user, woId, i):
    w = own(st, user, woId, ["In Progress"])
    c = _ctx(con, st, user)
    text = i.get("text", "").strip()
    if len(text) < 5:
        raise Refused("Describe the work or observation (min 5 characters)")
    f = st.find("faults", w.get("faultId"))
    new_type = i.get("newFaultType") if i.get("diagnosis") == "Changed" else None
    if i.get("diagnosis") == "Changed" and (not new_type or new_type not in CAT):
        raise Refused("Select the corrected fault type")
    changed = bool(f) and bool(new_type) and new_type != f["faultType"]
    dx = (" Diagnosis confirmed." if i.get("diagnosis") == "Confirmed"
          else f" Diagnosis changed: {f['faultType']} → {new_type}." if changed else "")
    rd = [(k, v) for k, v in (i.get("readings") or {}).items() if isinstance(v, (int, float))]
    rd_txt = (" Readings: " + ", ".join(f"{RMETA.get(k, {}).get('label', k)} {v} {RMETA.get(k, {}).get('unit', '')}".strip() for k, v in rd) + ".") if rd else ""
    if changed:
        cat = CAT[new_type]
        f["audit"].append(audit(c, f"Diagnosis changed by technician: {f['faultType']} → {new_type}"))
        f.update({"faultType": new_type, "subsystem": cat["subsystem"], "severity": cat["severity"] if cat["severity"] != "Normal" else f["severity"],
                  "diagnosisByTechnician": True})
        w["severity"] = f["severity"]
    elif f and i.get("diagnosis") == "Confirmed":
        f["diagnosisByTechnician"] = True
    w["timeline"].append(tl(c, f"{text}{dx}{rd_txt}"))
    st["notifications"].insert(0, note(c, "progress", "Diagnosis changed on site" if changed else "Progress update", f"{woId}: {text}{dx}",
                                       f["severity"] if changed else None, f"/manager/tasks/{woId}"))
    st["history"].insert(0, hist(c, "Task", w["assetId"], f"{woId} progress update", f"{text}{dx}", technicianId=w.get("assignedTo"), severity=w["severity"]))
    st.touch("workOrders", "faults", "notifications", "history")


def recordPartUsage(con, st, user, woId, partId, qty):
    w = own(st, user, woId, ["In Progress", "On Hold"])
    c = _ctx(con, st, user)
    p = st.find("parts", partId)
    if p is None:
        raise Refused("Part not found")
    if not isinstance(qty, int) or qty < 1:
        raise Refused("Quantity must be a whole number of at least 1")
    others = reserved_qty(st, partId, exclude=woId)
    used_here = next((u["qty"] for u in w["usedParts"] if u["partId"] == partId), 0)
    room = p["quantity"] - others - used_here
    if qty > room:
        raise Refused(f"Only {room} {p['unit']} can still be used – request more from the manager" if room > 0
                      else f"No {p['name']} left to use – request it from the manager")
    w["usedParts"] = upsert_alloc(w["usedParts"], partId, qty)
    w["timeline"].append(tl(c, f"Recorded part usage: {qty} {p['unit']} × {p['name']}"))
    st.touch("workOrders")


def removePartUsage(con, st, user, woId, partId):
    w = own(st, user, woId, ["In Progress", "On Hold"])
    c = _ctx(con, st, user)
    p = st.find("parts", partId)
    w["usedParts"] = [u for u in w["usedParts"] if u["partId"] != partId]
    w["timeline"].append(tl(c, f"Removed part usage entry: {p['name'] if p else partId}"))
    st.touch("workOrders")


def submitPartRequest(con, st, user, i):
    w = own(st, user, i["workOrderId"], ["Assigned", "Accepted", "In Progress", "On Hold"])
    c = _ctx(con, st, user)
    p = st.find("parts", i.get("partId"))
    if p is None:
        raise Refused("Select a part")
    qty = i.get("qty")
    if not isinstance(qty, int) or qty < 1:
        raise Refused("Quantity must be a whole number of at least 1")
    if len(i.get("reason", "").strip()) < 5:
        raise Refused("Give a reason for the request (min 5 characters)")
    rid = f"PR-{len(st['partRequests']) + 1}"
    st["partRequests"].insert(0, {"id": rid, "workOrderId": w["id"], "partId": p["id"], "technicianId": user["id"], "qty": qty,
                                  "reason": i["reason"].strip(), "status": "Pending", "requestedAt": c["now"]})
    w["timeline"].append(tl(c, f"Requested {qty} {p['unit']} × {p['name']} ({rid})"))
    st["notifications"].insert(0, note(c, "part_request", "New part request", f"{c['me']} requested {qty} {p['unit']} × {p['name']} for {w['id']}", link="/manager/part-requests"))
    st["history"].insert(0, hist(c, "Parts", w["assetId"], f"Part requested for {w['id']}", f"{qty} × {p['name']}", technicianId=w.get("assignedTo")))
    st.touch("partRequests", "workOrders", "notifications", "history")


def submitInspection(con, st, user, i):
    c = _ctx(con, st, user)
    iid = f"INS-{len(st['inspections']) + 1}"
    insp = {**i, "id": iid, "at": c["now"]}
    st["inspections"].insert(0, insp)
    flagged = sum(1 for x in i.get("checklist", []) if x.get("state") == "Needs attention")
    summary = f"Inspection {iid} submitted – condition {i['condition']}" + (f", {flagged} item(s) need attention" if flagged else "")
    if i.get("workOrderId"):
        w = st.find("workOrders", i["workOrderId"])
        if w:
            w["timeline"].append(tl(c, f"{summary}. {i.get('notes', '')}"))
            st.touch("workOrders")
    st["notifications"].insert(0, note(c, "progress", "Inspection submitted",
                                       f"{i['assetId']}: condition {i['condition']}" + (f", {flagged} item(s) need attention" if flagged else "")
                                       + (f" ({i['workOrderId']})" if i.get("workOrderId") else ""),
                                       "High" if i["condition"] == "Poor" else None,
                                       f"/manager/tasks/{i['workOrderId']}" if i.get("workOrderId") else "/manager/history"))
    st["history"].insert(0, hist(c, "Generator", i["assetId"], f"Inspection {iid}", f"{i['condition']} · {i.get('notes', '')[:80]}", technicianId=i.get("technicianId")))
    st.touch("inspections", "notifications", "history")
    return iid


def completeTask(con, st, user, woId, i):
    w = own(st, user, woId, ["In Progress"])
    c = _ctx(con, st, user)
    if len(i.get("summary", "").strip()) < 20:
        raise Refused("Work summary must be at least 20 characters")
    if i.get("outcome") not in OUTCOMES:
        raise Refused("Choose the outcome")
    rec = i.get("recommendations", "").strip()
    summary = f"{i['summary'].strip()} · Outcome: {i['outcome']}." + (f" Recommendations: {rec}" if rec else "")
    f = st.find("faults", w.get("faultId"))
    fault_type = f["faultType"] if f else None
    used = [dict(u) for u in w["usedParts"]]
    _finish(con, st, c, w, i["outcome"], summary, c["me"])
    st["notifications"].insert(0, note(c, "completion", "Task completed", f"{woId}: {c['me']} – {i['outcome']}", link=f"/manager/tasks/{woId}"))
    st["history"].insert(0, hist(c, "Task", w["assetId"], f"{woId} completed", f"{i['outcome']}. {i['summary'].strip()[:90]}",
                                 technicianId=w.get("assignedTo"), faultType=fault_type, severity=w["severity"]))
    if used:
        names = {p["id"]: p["name"] for p in st["parts"]}
        st["history"].insert(0, hist(c, "Parts", w["assetId"], f"Parts used on {woId}", ", ".join(f"{u['qty']} × {names.get(u['partId'], u['partId'])}" for u in used),
                                     technicianId=w.get("assignedTo"), faultType=fault_type, severity=w["severity"]))
    st.touch("notifications", "history")


def markTechRead(con, st, user, id):
    for n in st["techNotifications"]:
        if n["id"] == id:
            n["read"] = True
    st.touch("techNotifications")


def markAllTechRead(con, st, user, recipientId):
    for n in st["techNotifications"]:
        if n.get("recipientId") == recipientId:
            n["read"] = True
    st.touch("techNotifications")


# ---------------------------------------------------------------- simulation (manager, demo)

def advanceClock(con, st, user, hours):
    need_manager(user)
    hours = int(hours)
    if not 1 <= hours <= 24 * 14:
        raise Refused("Advance between 1 hour and 14 days")
    before = len(st["faults"])
    added = sim.advance(con, hours)
    ml.sync_ai(con, st)
    return {"readings": added, "newFaults": len(st["faults"]) - before, "clock": ml.now_iso(con)}


def startSimFault(con, st, user, assetId, fault, days=5, shape="steady", sensTarget=None):
    need_manager(user)
    gen = ml.ml_gen(con, assetId)
    code = CODE_BY_NAME.get(fault, fault)
    from twin.faults import FAULTS
    if gen is None or gen["source"] != "twin" or code not in FAULTS:
        raise Refused("Faults can only be started on the twin generators (GEN-03 to GEN-06)")
    days = max(1.0, min(30.0, float(days)))
    sim.start_fault(con, gen["id"], code, days, 2.0 if shape == "speeding" else 1.0, sensTarget if code == "SENS" else None)
    c = _ctx(con, st, user)
    st["history"].insert(0, hist(c, "Generator", assetId, "Simulated fault started (demo)", f"{FAULTS[code][0]}, Critical in {days:g} days — hidden from the AI"))
    st.touch("history")
    return {"fault": FAULTS[code][0], "days": days}


ACTIONS = {f.__name__: f for f in [
    saveGenerator, toggleGenerator, saveTechnician, toggleTechnician, runDiagnostic, reportManualFault, setFaultStatus,
    createWorkOrder, assignWorkOrder, setTaskStatus, addTaskNote, allocatePart, savePart, decidePartRequest, markRead,
    markAllRead, simulateTechnician, acceptTask, declineTask, startWork, holdTask, resumeTask, addProgressNote,
    recordPartUsage, removePartUsage, submitPartRequest, submitInspection, completeTask, markTechRead, markAllTechRead,
    advanceClock, startSimFault]}
