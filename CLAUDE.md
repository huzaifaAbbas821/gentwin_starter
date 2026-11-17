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
and create a labelled dataset (138,000 readings), trained **AI models** on it, tested them on the **real ship logbook**,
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
python scripts\08_generate_dataset.py    # 460 episodes x 300 readings, seed 2026
python scripts\09_train_models.py        # ~2-3 min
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
- AI (HistGradientBoosting, physics residual features, episode split 75/25), logbook / +3 sensors:
  health balanced acc 0.62 / 0.80, Critical recall 0.62 / 0.88, fault type 0.67 / 0.95,
  time-to-Critical MAE 55.4 / 47.6 readings (median baseline 64.7).
- Early warning (51 test episodes): AI logbook 73% before Critical, 63% a day ahead; gauge alarms 33% / 25%;
  false alarms equal, 2 of 15 healthy episodes (do NOT claim fewer false alarms).
- Real ARC logbook: 86% Normal, 12% Warning, 3% High/Critical. Flags cluster in August (hot season; twin has no
  sea-water temperature input). Starboard 2025 oil pressure really drops to 40–42 psi several times (26 readings) —
  a real lead for a technician, cause unknown. Flags are leads, not diagnoses.

## Status and next tasks

Done: twin, faults, dataset, AI, platform (tested end to end). Remaining, in this order:
1. Teach the student every module (Roman Urdu, examples, MCQ checks, likely panel questions).
2. Thesis/report chapters + defense slides + 5-minute demo script.
3. Optional future work: retrain with technician labels (CSV from the Reports page); add sea-water/engine-room
   temperature input to the twin; use the 1 Hz ARC data for thermal time constants.
4. Remind the student to disclose AI assistance to the supervisor and in the thesis.

## Rules for changing code

- Keep the tune/validate split: never tune on port 2023–25 or starboard; LEHM5121 stays holdout.
- Keep seeds (dataset 2026, split 0) so results are reproducible; rerun 08 → 09 → 10 after any twin/fault change.
- Every claim in the docs must come from a script output. Update `docs/twin_setup_summary.md` after each change.
