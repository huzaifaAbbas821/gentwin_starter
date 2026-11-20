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
webapp/      Flask platform: app.py (routes), ai.py, db.py (SQLite), sim.py, recommend.py, knowledge.py,
             setup_demo.py, templates/, static/ (d3 + fonts bundled, works offline)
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
python scripts\12_run_platform.py        # http://127.0.0.1:5000  manager/manager123, ali/tech123
```

## Key results (official = the student's laptop run; another sklearn version differs by up to 0.04)

- M1 fuel: worst 4.6% on holdout LEHM5121. M2 heat split: worst 1.3% of fuel energy on 5 test sheets.
- M3 temperatures, port 2023–25 RMSE: exhaust 16.7, coolant 2.3, oil 3.1 °C (targets 18 / 2.7 / 3.5) PASS.
- M4 electrical: current 11.6 A (best line 11.5), frequency 0.09 Hz PASS. Governor isochronous.
- Faults L3 vs Aalto: direction right in 32 of 32; size ratio median 0.73.
- Logbook gauges cannot see air filter, injector, turbo faults; fuel flow meter + exhaust thermocouple + boost gauge fix it.
- AI v4 (HistGradientBoosting, physics residual features, episode split 75/25, scikit-learn 1.4.2 pinned;
  dataset 1,900 episodes: 150 per fault + 400 healthy), logbook / +3 sensors: health balanced acc 0.64 / 0.82,
  Critical recall 0.66 / 0.92, fault type 0.71 / 0.97, time-to-Critical MAE 52.1 / 41.8 readings (median
  baseline 64.5). (v3: 0.62/0.81, 0.63/0.89, 0.65/0.95, 55.4/47.6.)
- Alarm rule chosen on validation episodes (never test): logbook p(High+Critical) >= 0.7, 3 in a row;
  +3 sensors original rule (top class High/Critical, 3 in a row). Only alarms after fault onset count as warnings.
- Early warning v4 (test: 181 episodes reach Critical, 100 healthy, 380 faulty): tuned logbook AI 70% before
  Critical, 65% a day ahead, 2 of 100 healthy with a false alarm, 8 of 380 alarms before onset; original rule
  76% / 71%, 10 of 100, 38 of 380; gauge alarms 30% / 22%, 7 of 100, 22 of 380. +3: 99% / 94%, 0 of 100, 1 of 380.
  Tuned rule = fewer false alarms but slightly later warnings (trade-off).
- Real ARC logbook (v4): 81% Normal, 14% Warning, 5% High/Critical; alarms 43 (original rule) → 17 (tuned)
  (v3: 20 → 7: the v4 model is more sensitive on real data; open point, cannot be scored without real labels).
  Flags cluster in August (hot season; twin has no sea-water temperature input). Starboard 2025 oil pressure really
  drops to 40–42 psi several times (26 readings), flagged 5–16 Aug as oil-pressure loss — a real lead for a
  technician, cause unknown. Flags are leads, not diagnoses.
- Reproduced exactly on a second PC (17 Nov 2026): Modules 1–4, faults and v2 AI identical to the laptop run.

## Status and next tasks

Done: twin, faults, dataset, AI, platform (tested end to end). Remaining, in this order:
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
