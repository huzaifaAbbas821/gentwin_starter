# GenTwin: predictive maintenance for Caterpillar 3406C generator sets (FYP)

Final-year project, BS Computer Science, Bahria University Islamabad (student: Huzaifa Abbas, two-person team,
supervisor Dr. Arif Ur Rahman). Read `docs/twin_setup_summary.md` for the full step-by-step log with every number.

## How to work with me (the student)

- Explain in **simple Roman Urdu**, one step at a time. My English writing is basic and theory is hard to memorise.
- For every step say exactly which file to open, which command to run, and what output to expect.
- For understanding checks, give **multiple-choice questions** (clickable options), not written answers.
- Be honest about limits; the defense panel must get defensible, honest results. Never invent numbers.
- I am on **Windows** (PowerShell, `python scripts\xx.py`, Python 3.12, plain pip, no venv). Laptop is slow
  (~4 GB RAM): keep jobs light. Git is local only (no GitHub).

## The idea in one paragraph

No generator and no budget, and no public fault data for this engine. So we built a **grey-box digital twin** of the
Caterpillar 3406C generator set from public data, validated it against real logs, used it to **simulate 10 faults**
and create a labelled dataset (570,000 readings, v4), trained **AI models** on it, tested them on the **real ship logbook**,
and built a **web platform** (supervisor's idea: manager/technician roles, Normal/Warning/High/Critical, technician
recommendation, technician feedback = closed loop). The first defense panel asked for one specific generator model,
a real dataset answer, and model training; all three are covered.

## Data sources (all public)

| Source | Link | Used for |
|---|---|---|
| ARC Gloria machinery logbook 2021–2025 (port + starboard 3406C sets, hourly, hand-logged gauges) | https://zenodo.org/records/18307281 | Tuning (port 2021), validation (port 2023–25), transfer (starboard), sim-to-real test |
| Aalto Marine Engine Fault Dataset (Matsui test-bench engine, 5 induced faults) | https://zenodo.org/record/19857425 , paper arXiv:2607.19444 | Fault directions/sizes (validation L3) |
| Caterpillar 3406C spec sheets LEHM1609, LEHM1604 (fit), LEHM5121 (holdout) + 8 industrial DM sheets | depco.com PDFs; DM links in `data/processed/cat3406c_industrial_sheets.csv` | Fuel model, heat split |
| ARC Gloria 1 Hz sensor data (Sep–Dec 2025) | https://zenodo.org/records/18330661 | Not used yet (no kW column); future work |

Raw files live in `data/raw/` (not in Git). Cleaned files are in `data/processed/`.

## Folder layout

```
twin/        engine.py (M1 fuel), gas.py (NIST cp), heat.py (M2), temperatures.py (M3), electrical.py (M4),
             simulate.py (whole healthy twin), faults.py (fault library + sensor layer), features.py (AI features)
twin/params/ fitted parameters (json)
scripts/     00_check_setup, 01_clean_arc_gloria, 02_aalto_signatures, 03_calibrate_fuel, 04_heat_split,
             05_temperatures, 06_electrical, 07_faults_check, 08_generate_dataset, 09_train_models,
             10_apply_to_arc, 11_setup_platform, 12_run_platform
webapp/      first platform (Flask + Jinja, kept for reference); its ai.py, sim.py, db.py, knowledge.py are reused
             by backend/
backend/     API for the new frontend: app.py (Flask routes), workflow.py (action rules), mlbridge.py (AI -> faults,
             charts), store.py (SQLite data/platform/backend.db), seed.py (demo), catalog.py (faults, gauges)
frontend/    team-mate's Next.js 16 app (manager + technician), connected to backend/ via /api (next.config.ts);
             lib/store.ts calls the API; lib/catalog.generated.ts written by scripts/14_export_frontend_catalog.py
data/        raw/ (not in Git), processed/, synthetic/ (dataset, not in Git), platform/ (demo DB, not in Git)
models/      trained joblib models (not in Git; re-create with 09)
docs/        proposal PDF, feasibility/timeline docx, twin_setup_summary.md (progress log), figures/
```

## Run order

```
python scripts\00_check_setup.py
python scripts\03_calibrate_fuel.py      # Module 1
python scripts\04_heat_split.py          # Module 2
python scripts\05_temperatures.py        # Module 3
python scripts\06_electrical.py          # Module 4
python scripts\07_faults_check.py        # fault library + L3 vs Aalto (STEP 1-7)
python scripts\08_generate_dataset.py    # 1,900 episodes x 300 readings (v2 seed 2026, v3 2027, v4 2028)
python scripts\09_train_models.py        # ~12 min on the office PC; chooses the alarm rule on validation
RUN_MODEL_COMPARISON.bat                 # 8-model comparison (09b via 09c runner), overnight, resumes after a stop;
                                         # office PC only (needs ~2-3 GB per run), no internet needed
python scripts\10_apply_to_arc.py        # AI on the real logbook
python scripts\11_setup_platform.py      # demo DB
python scripts\12_run_platform.py        # old platform http://127.0.0.1:5000  manager/manager123, ali/tech123
START_GENTWIN.bat                        # NEW full platform: backend :8010 + frontend :3000 (needs Node.js)
                                         # manager@gentwin.pk/manager123, imran@gentwin.pk/tech123; see docs/GenTwin_full_platform.md
```

## Key results (official = the student's laptop run; another sklearn version differs by up to 0.04)

- M1 fuel: worst 4.6% on holdout LEHM5121. M2 heat split: worst 1.3% of fuel energy on 5 test sheets.
- M3 temperatures, port 2023–25 RMSE: exhaust 16.7, coolant 2.3, oil 3.1 °C (targets 18 / 2.7 / 3.5) PASS.
- M4 electrical: current 11.6 A (best line 11.5), frequency 0.09 Hz PASS. Governor isochronous.
- Faults L3 vs Aalto: direction right in 32 of 32; size ratio median 0.73.
- Logbook gauges cannot see air filter, injector, turbo faults; fuel flow meter + exhaust thermocouple + boost gauge fix it.
- 8-model comparison (09b, 19 Nov 2026; `docs/model_comparison.md`): XGBoost best with logbook gauges (CV balanced
  acc 0.657), Random Forest won the +3 tie-break (0.835 vs XGBoost 0.836); tree ensembles within 0.011; MLP and
  1D-CNN 0.04–0.06 lower; +3 sensors add about 0.18 for every model. Detailed metrics: 09d, `docs/model_metrics_detailed.md`.
- AI (since 20 Nov 2026): XGBoost (`twin/ml.py`) for health and fault, HistGradientBoosting for time-to-Critical;
  physics residual features, episode split 75/25, scikit-learn 1.4.2 + xgboost 3.4.1 pinned; dataset v4 (1,900
  episodes: 150 per fault + 400 healthy). Logbook / +3: health balanced acc 0.652 / 0.836, accuracy 0.683 / 0.811,
  macro F1 0.663 / 0.836, Critical precision 0.72 / 0.96 and recall 0.70 / 0.93, Warning recall 0.37 / 0.56,
  fault type 0.731 / 0.976, time-to-Critical MAE 52.1 / 41.8 readings (median baseline 64.5).
  (HGB v4: 0.638/0.824, Critical recall 0.66/0.92, fault 0.711/0.973.) All 1,729 logbook Critical readings called
  Normal are air filter, injector or turbo faults. Old models kept in `models/backup_hgb_v4/`.
- Alarm rule chosen on validation episodes (never test): logbook p(High+Critical) >= 0.6, 3 in a row;
  +3 sensors original rule (top class High/Critical, 3 in a row). Only alarms after fault onset count as warnings.
- Early warning (test: 181 episodes reach Critical, 100 healthy, 380 faulty): tuned logbook AI 75% before
  Critical, 70% a day ahead, 2 of 100 healthy with a false alarm, 7 of 380 alarms before onset; original rule
  76% / 73%, 9 of 100, 26 of 380; gauge alarms 30% / 22%, 7 of 100, 22 of 380. +3: 99% / 94%, 2 of 100, 1 of 380.
  Tuned rule = fewer false alarms but slightly later warnings (trade-off).
- Real ARC logbook (XGBoost): 75% Normal, 20% Warning, 5% High/Critical; alarms 41 (original rule) → 15 (tuned)
  (HGB v4: 81/14/5, 43 → 17; v3: 20 → 7; open point, cannot be scored without real labels).
  Flags cluster in August (hot season; twin has no sea-water temperature input). Starboard 2025 oil pressure really
  drops to 40–42 psi several times (26 readings), flagged (21–23 Jul, oil-pressure loss) — a real lead for a
  technician, cause unknown. Flags are leads, not diagnoses.
- Reproduced exactly on a second PC (17 Nov 2026): Modules 1–4, faults and v2 AI identical to the laptop run.

## Status and next tasks

Done: twin, faults, dataset, AI, first platform, and the full platform (team-mate's Next.js frontend + backend/ API +
XGBoost; 22 backend checks and a browser run of both roles passed, 29 Nov 2026). Remaining, in this order:
1. Teach the student every module (Roman Urdu, examples, MCQ checks, likely panel questions).
2. Thesis/report chapters + defense slides + 5-minute demo script.
3. Optional future work: retrain with technician labels (CSV from the Reports page); add sea-water/engine-room
   temperature input to the twin; use the 1 Hz ARC data for thermal time constants.
4. Remind the student to disclose AI assistance to the supervisor and in the thesis.

## Rules for changing code

- Keep the tune/validate split: never tune on port 2023–25 or starboard; LEHM5121 stays holdout.
- Keep seeds (dataset 2026 / 2027 / 2028, test split 0/1/3, validation 2) so results are reproducible; rerun
  08 → 09 → 10 → 11 after any twin/fault change. Never choose settings by looking at test-set results.
- Every claim in the docs must come from a script output. Update `docs/twin_setup_summary.md` after each change.
