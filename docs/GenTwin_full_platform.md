# GenTwin full platform: frontend + backend + AI model

**What this document covers:** how the team-mate's Next.js frontend was connected to a real backend, the digital twin
and the XGBoost model, what was changed and why, how every part works, how it was tested, and how to run it.
**Date:** 29 November 2026. **Roman Urdu quick guide:** section 0. **Technical detail:** sections 1–10.

---

## 0. Roman Urdu mein mukhtasar

**Pehle kya tha:** dost ka frontend (Next.js) dekhne mein mukammal tha (30 pages: manager aur technician), lekin
sab kuch **nakli** tha. Data browser ke andar ek file (`mock-data.ts`) se aata tha, "AI" sirf random number deta tha,
faults bhi hamare nahi the (rotor bar, bearing, vibration), aur generator ka naam "Selected Model (TBC)" tha.

**Ab kya hai:**
1. **Asal backend** (`backend/`, Python Flask + SQLite): login, generators, faults, work orders, technicians, parts,
   inspections, notifications — sab server ke database mein, har tabdeeli foran save.
2. **Asal AI:** har nayi reading par digital twin + **XGBoost** model chalta hai. Alarm rule poora ho to **fault khud
   ban jata hai**, manager ko notification jati hai.
3. **Asal data:** ARC-P aur ARC-S par **ARC Gloria jahaz ka asli logbook** chalta hai; GEN-03…06 digital twin se.
4. **Closed loop:** technician "Fault rectified" kare to AI ka alert band, AI dobara normal seekhta hai, aur twin par
   simulated fault theek ho jata hai. Technician ki asal tashkhees "label" ban kar save hoti hai.
5. **Naye pages:** *AI Model* (model kaise kaam karta hai + asli accuracy, precision, recall, F1, confusion matrix, 8 models
   ka muqabla) aur *Simulation* (demo clock aage karna, fault shuru karna).
6. **Generator page par graph:** har gauge ki asal reading vs healthy twin, neeche AI ki rang wali patti.

**Kaise chalayein:** project folder mein **`START_GENTWIN.bat`** par double-click. Do windows khulengi (backend,
frontend) — inhein khula rakhein. Browser mein `http://localhost:3000`.
- Manager: `manager@gentwin.pk` / `manager123`
- Technician: `imran@gentwin.pk` / `tech123` (aur `usman@`, `sana@`, `zainab@`, `bilal@`, `faisal@` … `@gentwin.pk`)

**5 minute demo:** Simulation → "+7 days" → AI 3 faults kholta hai → Faults/Recommendations → work order + technician →
technician ke tor par login → Accept → Start → note → Complete ("Fault rectified") → Simulation par woh generator
healthy.

---

## 1. Architecture

```
 Browser (manager / technician)
        │  http://localhost:3000
        ▼
 Next.js frontend  (frontend/)  ── /api/* is forwarded (next.config.ts rewrites) ──┐
                                                                                     ▼
                                              Flask backend API  (backend/app.py, port 8000)
                                               ├─ workflow.py   business rules of every action
                                               ├─ mlbridge.py   AI results → faults, diagnostics, charts
                                               ├─ store.py      SQLite: data/platform/backend.db
                                               └─ seed.py       demo data
                                                      │ reuses (unchanged, already tested)
                                                      ▼
                         webapp/sim.py   demo clock; replays the REAL ARC Gloria logbook; twin generators + faults
                         webapp/ai.py    physics-residual features + XGBoost models + validation-chosen alarm rule
                         twin/           digital twin (Modules 1–4), fault library, features, XGBoost wrapper (twin/ml.py)
                         models/*.joblib trained by scripts/09_train_models.py
```

**Why this design**
- The frontend keeps its pages; only the data layer changed. Every store action has the same name and arguments
  as before, but it is now sent to the server (`POST /api/action/<name>`), which applies the rules and returns the new
  state. The browser keeps only the login token.
- The AI code of the original platform (`webapp/ai.py`, `webapp/sim.py`) was already tested end to end, so the backend
  reuses it instead of rewriting it.
- Next.js forwards `/api` to Flask, so the browser talks to one site (no CORS, no second address to configure).

---

## 2. How the AI works inside the platform

1. **Readings arrive** when the demo clock moves (Simulation page): ARC-P/ARC-S get the real logbook rows of that
   period; GEN-03…06 get readings from the digital twin (with any simulated fault), with realistic gauge noise and
   rounding.
2. For every new reading the backend builds the **physics-residual features** (reading − healthy twin at the same
   load; 24- and 6-reading means, spread, trend, change since the start of the record) and runs the **XGBoost**
   models: health class, fault type, readings left until Critical (`webapp/ai.py → update_predictions`).
3. The **alarm rule** chosen on validation data (logbook: chance of High+Critical ≥ 0.6 for 3 readings in a row;
   +3 sensors: top class High/Critical 3 in a row) opens an **alert**.
4. `backend/mlbridge.py → sync_ai` turns each new alert into a **Fault** (source "ML Diagnostic"), a
   **DiagnosticRecord** (probabilities, suggested fault, time to Critical, the gauges that moved), a manager
   **notification** and a **history** entry. If the alert grows from High to Critical, the fault's severity is raised.
   A DiagnosticRecord is also written whenever a generator's AI health class changes, and when the manager presses
   *Run diagnostic*.
5. **Closed loop** (`workflow._finish`, `mlbridge.on_rectified`): when a technician completes a task with
   "Fault rectified", the alert is closed, the AI baseline of the generator is reset (it relearns its normal level from
   the next 24 readings), and on a twin generator the simulated fault is removed **only if the technician repaired the
   fault that was really there**. The final diagnosis (confirmed or changed by the technician) is stored as a **label**
   for retraining.

**Demo truth:** the Simulation page and the generator page show the manager the hidden truth of the twin generators
(fault, severity, when it turns Critical). The AI never sees it.

---

## 3. What was changed in the team-mate's frontend (and why)

| Area | Before | After |
|---|---|---|
| Data | Mock data in the browser (`mock-data.ts`, localStorage) | Backend database; browser keeps only the session token (`lib/store.ts`, `lib/api.ts`) |
| Store actions | Synchronous, run in the browser | Same names, async, run on the server; pages `await` them |
| AI | `simulateDiagnostic`: random class and confidence | Real XGBoost results from the backend; *Run diagnostic now* runs the model |
| Fault classes | 11 placeholder classes (rotor bar, bearing, …) from the proposal | The 10 faults of the digital twin + normal (`lib/catalog.generated.ts`, written from `backend/catalog.py`) |
| Gauges | 12 placeholder channels (vibration, THD, …) | The ARC Gloria logbook gauges (+ fuel flow, exhaust thermocouple, boost on GEN-05) |
| Subsystems | Alternator / Engine | Engine / Electrical (battery charging) / Instrumentation (gauge drift) |
| Generator | "Selected Model (TBC)", 500 kVA, 3 mock units | Caterpillar 3406C, 325 kVA, 6 units (2 real-logbook, 4 twin) |
| Time | The PC clock | The backend's demo clock (`lib/clock.ts`), so "2 h ago", overdue and periods match the data |
| Generator page | Static readings | Chart of every gauge vs the healthy twin + AI health strip; *What the AI says now* panel |
| New pages | — | *AI Model* (how it works + live metrics), *Simulation (demo)* |
| Technician recommendation | Max distance 40 km; any distance eligible | Proximity scaled to 300 km; technicians > 1,000 km away are not eligible (cannot reach the site in a day) |
| Technician bell | Showed the **manager's** notifications (bug) | Shows the technician's own notifications |
| Technician guard | (with server data) logged the technician out before the list arrived | Waits until the data has arrived |
| Detail pages | "Not found" while loading | Skeleton while loading |
| Lint | 3 errors, 5 warnings | 0 errors, 5 warnings (all pre-existing library warnings) |

The frontend as received is kept in Git (commit "Add the Next.js frontend … as received"), so every change can be
reviewed with `git diff`.

---

## 4. Backend API

All JSON. Every endpoint except login/health needs `Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/login` | `{email, password}` → `{token, user}` (passwords hashed with Werkzeug) |
| POST | `/api/logout` | end the session |
| GET | `/api/state` | everything the pages show; generators include live AI fields; `serverNow` = demo clock |
| POST | `/api/action/<name>` | run a workflow action with `{args: [...]}` → `{result}` or `{error}` + new state |
| GET | `/api/generators/<id>/series?days=14` | readings, healthy-twin expectation, AI health per reading |
| GET | `/api/generators/<id>/ai` | what the model says now and why (+ demo truth for the manager) |
| GET | `/api/sim` | demo clock and twin truth (manager) |
| POST | `/api/reset` | rebuild the demo database (manager) |
| GET | `/api/model` | training results, per-class metrics, confusion matrix, early warning, 8-model comparison |
| GET | `/api/figures/<file>` | result figures from `docs/figures` |

**Actions** (`backend/workflow.py`): saveGenerator, toggleGenerator, saveTechnician, toggleTechnician, runDiagnostic,
reportManualFault, setFaultStatus, createWorkOrder, assignWorkOrder, setTaskStatus, addTaskNote, allocatePart, savePart,
decidePartRequest, markRead, markAllRead, simulateTechnician, acceptTask, declineTask, startWork, holdTask, resumeTask,
addProgressNote, recordPartUsage, removePartUsage, submitPartRequest, submitInspection, completeTask, markTechRead,
markAllTechRead, advanceClock, startSimFault.

**Rules enforced on the server:** only managers create/assign work orders, decide part requests, move the clock or reset;
a technician may only act on tasks assigned to them and only from the allowed status (Assigned → Accepted → In
Progress ⇄ On Hold → Completed); a technician may edit only their own profile; part quantities are checked against stock
and reservations; refused actions return a message and change nothing.

---

## 5. Data model (SQLite, `data/platform/backend.db`)

- **AI / sensor tables** (same schema as the original platform, `webapp/db.py`): `generators`, `readings`,
  `predictions`, `alerts`, `sim_state`, `settings` (demo clock).
- **`docs`**: one JSON document per workflow record — generators (asset record), technicians, faults, workOrders,
  diagnostics, parts, partRequests, inspections, assignments, notifications, techNotifications, history, labels, users,
  sessions. Saved at once after every action (write-through).

---

## 6. Demo data (`backend/seed.py`)

- 6 Caterpillar 3406C sets: **ARC-P, ARC-S** (real ARC Gloria logbook, July–September 2025, Cartagena) and
  **GEN-03** hospital Islamabad (cooling-water pump fault develops), **GEN-04** textile mill Faisalabad (oil cooler),
  **GEN-05** data centre Lahore (air filter; has the 3 extra sensors), **GEN-06** telecom Rawalpindi (healthy).
- 9 technicians (7 in Pakistan, 2 ship's engine crew in Cartagena), 12 spare parts for this engine.
- Faults, work orders and diagnostics start empty: they are created by the AI and by the users.
- Demo clock starts 8 July 2025 00:00 (one week of readings already loaded, so the AI knows each unit's normal level).
- Names of technicians and sites are made up for the demonstration.

---

## 7. Tests that were run (29 Nov 2026)

**Backend (Flask test client, 22 checks, all passed):** wrong password refused; state without login refused; demo
loaded (6 generators); +7 days → the AI opened exactly 3 faults (GEN-05 air filter 13 Jul 03:00, GEN-04 oil cooler
12 Jul 23:00, GEN-03 cooling-water pump 13 Jul 00:00, all High) — the same three as the original platform; run
diagnostic gives an XGBoost result; work order → assign Imran → another technician cannot accept → accept → start →
progress note (diagnosis confirmed) → part usage → too-short summary refused → complete "Fault rectified" → fault
Resolved → label stored → twin GEN-03 healthy again (simulated fault removed) → 2 days later GEN-03 Normal; chart series
(336 points); AI detail; model info; technician cannot move the clock; simulated fault start.

**Browser (manual, both roles):** login (manager); dashboard with real readings; Simulation +7 days → "672 new readings
· 3 new fault(s) from the AI", 3 notifications; Recommendations → work order WO-1001 → top pick Imran Qureshi (score
99.4, 11 km) → dispatched; login as Imran → new assignment + notification → accept → start → note + part → complete →
timeline shows "AI baseline reset … The simulated fault was the one repaired"; GEN-04 chart: oil temperature drifts
above the healthy-twin line and the AI strip turns yellow then orange; AI Model page shows the trained model's numbers.

**Static checks:** TypeScript `tsc --noEmit` clean; ESLint 0 errors.

---

## 8. How to run

**Easiest:** double-click `START_GENTWIN.bat`. First time it installs the frontend libraries (needs internet, a few
minutes) and builds the demo database (about a minute).

**By hand (two windows):**
```
python scripts\13_run_backend.py          (add --reset to rebuild the demo)
cd frontend
npm run dev
```
Open http://localhost:3000. Needs Python 3.12 with `requirements.txt` (scikit-learn 1.4.2, xgboost 3.4.1, flask) and
Node.js (LTS). After changing faults or gauges in `backend/catalog.py`, run `python scripts\14_export_frontend_catalog.py`.

---

## 9. Limitations (state them openly)

- Demo, not production: Flask and Next.js development servers, one SQLite file, simple token sessions, no HTTPS.
- No live sensors: readings come from the replayed logbook and the twin when the demo clock moves (a real site would
  send readings through the same `readings` table).
- The AI was trained on twin data; on the real logbook its flags are leads for a technician, not diagnoses.
- The technician recommendation is computed in the browser (it is a pure scoring formula); the server stores and
  enforces the manager's decision.
- Retraining from the technician labels is not automated yet (labels are collected in `labels`).
- The old Flask/Jinja platform (`webapp/`, `scripts/12_run_platform.py`) still works and is kept for reference.

---

## 10. Files

| Path | What it is |
|---|---|
| `backend/app.py` | Flask API (routes, login, state, actions, AI views) |
| `backend/workflow.py` | every action's rules (manager + technician), closed loop, labels |
| `backend/mlbridge.py` | AI → faults/diagnostics, charts, AI detail, simulation overview |
| `backend/store.py`, `backend/seed.py`, `backend/catalog.py` | storage, demo data, fault/gauge catalog |
| `scripts/13_run_backend.py` | start the backend |
| `scripts/14_export_frontend_catalog.py` | write the catalog into the frontend |
| `START_GENTWIN.bat` | start everything |
| `frontend/src/lib/api.ts`, `store.ts`, `clock.ts`, `catalog.generated.ts` | frontend data layer |
| `frontend/src/components/GaugeChart.tsx`, `AiPanel.tsx` | chart and AI panel |
| `frontend/src/app/manager/ai-model`, `frontend/src/app/manager/simulation` | new pages |
