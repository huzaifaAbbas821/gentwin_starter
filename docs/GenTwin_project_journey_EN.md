# GenTwin: from idea to final system, step by step

**Project:** GenTwin — predictive maintenance for Caterpillar 3406C generator sets (digital twin + AI + web platform)
**Final Year Project:** BS Computer Science, Bahria University Islamabad · **Student:** Huzaifa Abbas (two-person team)
**Supervisor:** Dr. Arif Ur Rahman · **This document:** the whole project up to 20 November 2026

> Every number in this document comes from a script output. Full technical detail:
> `docs/twin_setup_summary.md` (progress log), `docs/model_comparison.md`, `docs/model_metrics_detailed.md`.
> A Roman Urdu version of this document is `docs/GenTwin_project_journey.md`.

---

## 1. Problem and idea

### 1.1 The problem
Hospitals, factories, data centres and ships depend on diesel generator sets. A sudden failure is costly.
**Predictive maintenance** aims to detect a developing fault **before** it becomes serious, so that a technician can
act in time.

### 1.2 Our constraints
- We had **no generator** and **no budget**.
- There is **no public fault data** for this engine (Caterpillar 3406C). An AI needs examples of faulty machines to
  learn from, and we had none.

### 1.3 Our approach: a digital twin
We built a **digital twin** of the generator set from public data: a computer model, based on physics, that
predicts every gauge reading of a healthy generator at any load.
1. The twin was **validated** against the real logbook of a ship.
2. **Ten faults** were added to the twin to generate a **labelled dataset**.
3. **AI models** were trained on that dataset.
4. The AI was tested on the **real ship logbook**.
5. A **web platform** was built (the supervisor's idea): manager and technician roles, Normal / Warning / High /
   Critical status, technician recommendation, and technician feedback to the AI (a closed loop).

This is a **grey-box** model: physics (white box) with parameters tuned on data (black box).

### 1.4 The first defense panel's three requests
| Panel request | What we did |
|---|---|
| One specific generator model | Caterpillar 3406C (the sets installed on the real ship ARC Gloria) |
| An answer on real data | Real ARC Gloria logbook 2021–2025 and real Aalto fault data |
| Model training | 10-fault dataset, AI training, comparison of 8 models |

---

## 2. Data sources (all public)

| Source | Content | Used for |
|---|---|---|
| **ARC Gloria machinery logbook** (zenodo.org/records/18307281) | Two Caterpillar 3406C generator sets (port, starboard) of a training ship, 2021–2025, hourly hand-logged gauge readings | Tuning (port 2021), validation (port 2023–25), transfer to a second machine (starboard), real-data test of the AI |
| **Aalto Marine Engine Fault Dataset** (zenodo.org/record/19857425, arXiv:2607.19444) | Test-bench engine with five deliberately induced faults | Direction and size of fault effects (validation L3) |
| **Caterpillar specification sheets** LEHM1609, LEHM1604, LEHM5121 + 8 industrial sheets | Manufacturer fuel and heat data | Fuel model and heat split |
| ARC Gloria 1 Hz sensor data | One reading per second, Sep–Dec 2025 | Not used yet (no load column) — future work |

---

## 3. Understanding the data (Steps 0–6)

**Step 0 — Specification sheets.** LEHM1609 became the main sheet (60 Hz, 1800 rpm, 260 ekW). Fuel-to-electricity
efficiency is about 36–38% at 75–100% load and 28–31% at 25% load.

**Step 1 — Logbook data dictionary.** 18 columns per hour: load (kW), RPM, frequency, current, exhaust, coolant and
oil temperatures, oil and fuel pressure, battery voltage, and others. **Load is the twin's input**; the other gauges
are validation targets. Fuel flow, boost pressure and vibration are **not** logged.

**Steps 2–4 — Cleaning the logbook.** 16,182 rows; 214 implausible rows (2.4%) removed (typing errors such as RPM
80002 or oil temperature 959 °C), leaving **8,845 clean rows**. Key findings:
- The sets run at **part load**: mostly 75–150 kW (29–58% of rating).
- `Air_Temp` is most likely **charge-air** temperature (about 81 °C), not ambient.
- The exhaust gauge is read in 5–10 °C steps, so errors below 3–5 °C are not achievable.
- The data were split once, so that tuning and validation never mix:

| Split | Rows | Use |
|---|---|---|
| Port 2021 | 1,351 | Tuning only |
| Port 2023–2025 | 4,289 | Validation, same machine, later years |
| Starboard, all years | 3,205 | Validation on a second machine the twin never saw |

**Step 5 — 1 Hz data.** No load signal, so it cannot validate the twin yet; kept for future work.

**Step 6 — Aalto fault data.** Real tests of air-filter clogging, injector, turbine back pressure, charge-air cooler
fouling and pump cavitation. Air-filter clogging lowers boost pressure and raises exhaust temperature, but so little
that a **logbook gauge cannot see it**. This led to the platform's sensor recommendation.

---

## 4. Building the digital twin (four modules)

For each module: build the model, fit it on tuning data only, then check it on data it never saw.

| Module | Purpose | Check | Result |
|---|---|---|---|
| **1. Fuel** (`twin/engine.py`) | Fuel use from load (friction, efficiency) | Sheet LEHM5121, not used in fitting | Worst error **4.6%** (target 5%) ✅ |
| **2. Heat split** (`twin/heat.py`) | Where fuel energy goes: exhaust, coolant, surface, aftercooler | Five 1500 rpm sheets | Worst error **1.3%** of fuel energy (target 2%) ✅ |
| **3. Temperatures** (`twin/temperatures.py`) | Exhaust, coolant and oil temperatures | Port 2023–25 (4,289 readings) | RMSE exhaust **16.7**, coolant **2.3**, oil **3.1** °C (targets 18 / 2.7 / 3.5) ✅ |
| **4. Electrical** (`twin/electrical.py`) | Current and frequency | Port 2023–25 and starboard | Current **11.6 A** (best straight line 11.5 A), frequency **0.09 Hz** ✅ |

On the starboard set, after a one-time gauge offset, the temperature errors are 20.0 / 3.6 / 3.6 °C; this is
reported as a transfer result, not a pass.

**All modules together form the healthy twin** (`twin/simulate.py`): for any load it returns what each gauge of a
healthy generator should read.

---

## 5. Faults and the labelled dataset

### 5.1 Ten faults
Each fault changes one physical part of the twin; severity runs from 0 to 1. Health classes:
**Normal** (0), **Warning** (below 1/3), **High** (below 2/3), **Critical** (2/3 and above).
The start of Critical is tied to published limits (for example air-filter restriction 5.0 kPa, exhaust back
pressure 6.7 kPa, coolant 95 °C, oil pressure 40 psi).

| Code | Fault | Code | Fault |
|---|---|---|---|
| AF | Air filter clogging | OILC | Oil cooler fouling |
| INJ | Injector wear | OILP | Lube oil pressure loss |
| TC | Turbocharger / exhaust restriction | FUELF | Fuel filter clogging |
| CAC | Charge-air cooler fouling | BATT | Battery charging failure |
| COOL | Cooling-water pump / heat exchanger | SENS | Gauge drift |

### 5.2 Validation against a real engine (L3)
The twin's fault effects were compared with the real Aalto tests: the direction agrees in **32 of 32** comparisons;
the median size ratio is 0.73. ✅

### 5.3 Which fault shows on which gauge (detectability)
- **Visible with logbook gauges:** charge-air cooler, cooling-water pump, oil pressure, fuel filter, battery, gauge drift.
- **Not visible:** air filter, injector, turbocharger (oil cooler and oil-gauge drift only as a long trend).
- With **three extra sensors** (fuel flow meter, exhaust thermocouple, boost gauge), air filter, injector and
  turbocharger also become visible. This became the platform's "which sensor to install" advice.

### 5.4 Dataset versions
| Version | Episodes (300 readings each) | Readings | Reason |
|---|---|---|---|
| v2 (Oct 2026) | 460: 60 healthy + 40 per fault | 138,000 | First dataset |
| v3 (17 Nov) | 600: +140 healthy | 180,000 | Measure false alarms on 50 healthy machines instead of 15 |
| **v4 (19 Nov)** | **1,900: 400 healthy + 150 per fault** | **570,000** | More training data and a test set three times larger |

Earlier episodes never change between versions (separate random seeds 2026, 2027, 2028), so versions compare fairly.

---

## 6. AI models

### 6.1 Physics-informed features
For each gauge: **reading minus what the healthy twin expects** at the current load (the residual), then its mean
over the last 24 and 6 readings, its spread, its change since the start of the record, and its trend. Only past
readings are used, never future ones.

### 6.2 Three models
1. **Health class** — Normal / Warning / High / Critical
2. **Fault type** — which of the 10 faults (from High onwards)
3. **Time to Critical** — how many hours until Critical

Each is trained twice: logbook gauges only, and logbook plus 3 extra sensors. 75% of the episodes train, 25% test;
the test episodes are never used in training.

### 6.3 First version (laptop, 18 Oct 2026, dataset v2, HistGradientBoosting)
Health balanced accuracy 0.62 / 0.80, fault type 0.67 / 0.95.

---

## 7. Reproducibility check on a second PC (17 Nov 2026)

On the office PC, Python 3.12, Git and the libraries were installed, and scripts 00–12 were run again:
- Modules 1–4, the fault library and the v2 AI gave **exactly the same numbers** as the laptop. ✅
- The saved models were made with scikit-learn **1.4.2**; newer versions cannot load them, so the version was pinned.
- 30 automated platform checks passed (login, every page, alerts, technician assignment, report, repair).

**Problems found and fixed:**
1. **Early-warning count:** an alarm raised **before** the fault started was counted as an early warning (3 of 51
   episodes). It is now counted as a false alarm.
2. Some platform pages crashed (error 500) on a malformed number; fixed.
3. One code comment stated a wrong value; fixed.
4. The documented demo check was out of date (an early GEN-04 alert on 7 July); corrected.

---

## 8. AI v3: honest counting and a better alarm rule (17 Nov)

- The **alarm rule is chosen on a validation set** (25% of the training episodes), never on the test set. 25 rules
  were tried: "the AI is at least X% sure of High or Critical for N readings in a row".
- Rule fixed in advance: fewest false alarms, while warning a day ahead at most 5 points less often.
- Result: far fewer false alarms, slightly later warnings — a **trade-off**, stated openly.
- The platform uses the same rule for every generator.

---

## 9. Dataset v4 and retraining (19 Nov)

Three times more episodes (1,900). The test set now has **181 episodes that reach Critical, 100 healthy and 380
faulty**. Almost every result improved. The new model was, however, **more sensitive on the real logbook** (alarms
7 → 17); without real labels this is reported as an open point.

---

## 10. Comparison of eight models (19 Nov)

### 10.1 Method (fixed before the run)
- Eight models: Logistic Regression, Random Forest, Extra Trees, HistGradientBoosting, LightGBM, XGBoost, MLP, 1D-CNN.
- **Equal budget:** 6 settings × 5-fold GroupKFold (grouped by episode), training episodes only.
- Winner = best mean balanced accuracy. Within 0.01 = tie, broken by Critical recall, then fewer false alarms,
  then speed.
- The test set is used **once**, at the end.

### 10.2 Unattended overnight runner
The run was long, so `RUN_MODEL_COMPARISON.bat` was created: double-click to start, no internet needed, keeps the PC
awake, restarts a crashed run automatically, and saves every finished fold. The real run started at 14:54, stopped
once, **resumed from its checkpoints** at 16:49 and finished at 21:28 (480 setting × fold results).

### 10.3 Results (test balanced accuracy)
| Model | Logbook | +3 sensors |
|---|---|---|
| **XGBoost** | **0.652** | **0.836** |
| Random Forest | 0.649 | 0.833 |
| LightGBM | 0.650 | 0.834 |
| Extra Trees | 0.644 | 0.822 |
| HistGradientBoosting | 0.646 | 0.831 |
| 1D-CNN | 0.619 | 0.798 |
| MLP | 0.604 | 0.804 |
| Logistic Regression | 0.496 | 0.697 |

- **Logbook winner: XGBoost** (cross-validation 0.657; highest Critical recall among the tied models, 0.726).
- **+3 winner by the fixed rule: Random Forest** (0.835; only 0.001 below XGBoost's 0.836, but the highest Critical
  recall, 0.949). Random Forest is heavy: 35.6 minutes to train and a 100 MB file.
- **Three lessons:** (1) tree ensembles are nearly equal; (2) deep learning (MLP, CNN) is 0.04–0.06 lower;
  (3) **sensors matter more than the model** — the 3 extra sensors add about 0.18 for every model.

### 10.4 Why deep learning did worse
The data are tabular (10 gauges per hour, 13 with the extra sensors), the physics features already describe the time
behaviour, the classes are defined by sharp severity thresholds, and 1,420 training episodes are few for deep
learning. Honest limit: each model had only 6 settings and the CNN ran on CPU only; more tuning might narrow the gap,
but under equal conditions the tree ensembles are clearly better.

---

## 11. Detailed accuracy, precision, recall and F1 (20 Nov)

A new script, `09d_model_metrics.py`, computes the confusion matrix and the per-class precision, recall and F1 of all
eight models (nothing is retrained). Key finding: with logbook gauges, the **1,729 true Critical readings** that
XGBoost calls Normal are **all** air-filter (746), injector (723) or turbocharger (260) faults — exactly the faults the
logbook cannot see. With the 3 extra sensors, no Critical reading is called Normal.

---

## 12. XGBoost in the platform (20 Nov) — the final model

The student chose **XGBoost** for both sensor sets (tied with Random Forest on +3 sensors, but about ten times faster
and much smaller). It is implemented in `twin/ml.py`; training took 28 minutes; the demo was tested again.

### 12.1 Final test results (144,000 test readings)
| | Logbook gauges | Logbook + 3 sensors |
|---|---|---|
| Accuracy | 0.683 | 0.811 |
| **Balanced accuracy** | **0.652** | **0.836** |
| Macro precision / recall / F1 | 0.711 / 0.652 / 0.663 | 0.856 / 0.836 / 0.836 |
| Critical precision / recall | 0.722 / 0.703 | 0.955 / 0.934 |
| Warning recall (weakest class) | 0.373 | 0.556 |
| Fault type, balanced accuracy | 0.731 | 0.976 |
| Time to Critical, mean error | 52.1 readings (median baseline 64.5) | 41.8 readings |

### 12.2 Early warning (181 episodes that reach Critical)
| System | Warned before Critical | At least a day ahead | Healthy with a false alarm (of 100) |
|---|---|---|---|
| Gauge alarms (ship's normal ranges) | 30% | 22% | 7 |
| **AI, logbook (tuned rule)** | **75%** | **70%** | **2** |
| **AI, logbook + 3 sensors** | **99%** | **94%** | **2** |

Compared with the previous model (HistGradientBoosting v4): health 0.638 → 0.652, Critical recall 0.661 → 0.703,
warning a day ahead 65% → 70%. The previous models are kept in `models/backup_hgb_v4/`.

### 12.3 On the real ship (ARC Gloria)
75% Normal, 20% Warning, 5% High/Critical; **15 alarms** over 8,845 real readings (tuned rule). Most flags fall in
August (hot season — the twin has no sea-water temperature input). The starboard set's oil pressure really dropped
to 40–42 psi several times in 2025 (26 readings), and the AI points to oil-pressure loss there. **This is a lead for a
technician, not a diagnosis.**

---

## 13. Web platform

`python scripts\12_run_platform.py` → http://127.0.0.1:5000 (manager / manager123, technician: ali / tech123).

- **Manager:** fleet view (annunciator panel), alerts, technician assignment, logbook, reports, simulation.
- **Technician:** own jobs, logbook, report of what was found.
- **Demo fleet:** six generators — ARC-P and ARC-S (real logbook, July–September 2025, replayed hour by hour) and
  GEN-03 to GEN-06 (simulated by the twin; three develop a fault, one stays healthy). The manager advances the demo clock.
- **Alerts:** an alert opens when the AI's tuned alarm rule fires.
- **Technician recommendation (score out of 100):** skill 40, availability 20, workload 15, distance 15, experience 10.
- **Closed loop:** the technician reports "AI was right / a different fault / no fault"; this is stored as a label
  (CSV download) for retraining.
- **Demo check (XGBoost):** GEN-04 (oil cooler) 12 July 23:00, GEN-03 (pump) 13 July 00:00, GEN-05 (air filter)
  13 July 03:00 — right fault, 3–4 days before Critical. 30 checks pass.

---

## 14. Limitations we state openly

1. The AI learned faults from the **twin**, not from real failures (no real fault labels exist).
2. With logbook gauges, air filter, injector and turbocharger faults are **invisible**; no model can fix that — the
   3 extra sensors do.
3. The **Warning class is weak** (logbook recall 0.37): a small fault is about as large as normal gauge scatter.
4. Flags on the real logbook are **leads**, not diagnoses; the hot-season effect is not in the twin yet.
5. The twin covers one engine model at 1800 rpm; Aalto is a different engine, so only directions and rough sizes transfer.
6. The tuned alarm rule gives fewer false alarms but slightly later warnings (a trade-off).

---

## 15. Likely panel questions (short answers)

- **Where does the data come from?** — Public sources: Caterpillar sheets, the real ARC Gloria logbook, real Aalto fault tests.
- **How do you know the twin is right?** — Each module was checked on data not used for tuning; all targets passed.
- **Is the AI test fair?** — Split by episode (75/25); settings chosen on validation; the test set used once.
- **Which model and why?** — Eight models under equal conditions; XGBoost best with logbook gauges, tied and lighter with +3.
- **Why not deep learning?** — We tried it: 4–6 points lower and more false alarms; trees suit tabular data.
- **Does it work on real data?** — 75% of readings Normal, some hot-season flags and one real oil-pressure lead;
  without labels accuracy cannot be measured on real data — which is what the closed loop is for.

---

## 16. Files and run order

```
python scripts\00_check_setup.py        # check files and libraries
python scripts\03_calibrate_fuel.py     # Module 1
python scripts\04_heat_split.py         # Module 2
python scripts\05_temperatures.py       # Module 3
python scripts\06_electrical.py         # Module 4
python scripts\07_faults_check.py       # faults + Aalto validation
python scripts\08_generate_dataset.py   # dataset v4 (570,000 readings)
python scripts\09_train_models.py       # XGBoost training (~28 min on the office PC)
RUN_MODEL_COMPARISON.bat                # 8-model comparison (overnight, office PC)
python scripts\09d_model_metrics.py     # precision / recall / F1 / confusion matrices
python scripts\10_apply_to_arc.py       # AI on the real logbook
python scripts\11_setup_platform.py     # demo database
python scripts\12_run_platform.py       # platform
```

Key documents: `docs/twin_setup_summary.md` (full log), `docs/model_comparison.md`, `docs/model_metrics_detailed.md`,
`docs/figures/` (all figures), `requirements-lock.txt` (library versions).

---

## 17. Timeline

| Date | Work |
|---|---|
| Oct 2026 (laptop) | Data understanding, the four twin modules, ten faults, dataset v2 (17 Oct), first AI (18 Oct), platform |
| 17 Nov 2026 | Full reproduction on the office PC, fixes, AI v3 (honest early warning, validation-chosen alarm rule) |
| 19 Nov 2026 | Dataset v4 (570,000 readings), comparison of eight models (overnight run) |
| 20 Nov 2026 | Detailed metrics, platform switched to XGBoost |
| 29 Nov 2026 | Team-mate's Next.js frontend + new backend + XGBoost: the full platform (section 18) |

## 18. The full platform — team-mate's frontend + real backend + AI (29 Nov 2026)

The team-mate built a Next.js frontend (about 30 manager and technician pages) that ran on mock data in the browser,
with a random "model" and placeholder fault classes. It is now a complete system:
- **Backend** (`backend/`, Flask + SQLite): login, generators, faults, work orders, technicians, parts, notifications —
  all stored on the server; the workflow rules are enforced there (only managers assign; technicians act on their own tasks).
- **Real AI:** every new reading goes through the digital twin and XGBoost; when the alarm rule fires, a **fault is
  created automatically**.
- **Real data:** ARC-P / ARC-S replay the ship's logbook; GEN-03…06 come from the twin.
- **Closed loop:** "Fault rectified" closes the AI alert, resets the AI baseline, removes the twin fault if it was the one
  repaired, and stores the technician's diagnosis as a label.
- **New pages:** *AI Model* (the trained model's accuracy, precision, recall, F1, confusion matrix) and *Simulation*.
- **Tests:** 22 backend checks passed; the full flow ran in the browser for both roles; the AI opened the same three
  faults as the first platform (GEN-04 on 12 July, GEN-03 and GEN-05 on 13 July).
- **Run:** `START_GENTWIN.bat` (details: `docs/GenTwin_full_platform.md`).

## Remaining work
1. Study every module (with MCQ checks) and prepare for panel questions.
2. Thesis chapters, defense slides and a 5-minute demo script.
3. Future work: retrain with technician labels; add sea-water temperature to the twin; use the 1 Hz data.
4. **Required:** disclose to the supervisor and in the thesis that **AI assistance (Claude)** was used in this work.
