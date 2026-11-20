# GenTwin: Caterpillar 3406C digital twin for predictive maintenance

Final-year project starter. The data preparation is done; the twin is built module by module in `twin/`.

## Folder layout

| Folder | Contents |
|---|---|
| `data/raw/` | Downloaded source files (not in Git). See `PUT_FILES_HERE.txt` in each subfolder. |
| `data/processed/` | Cleaned and derived files, ready to use (included). |
| `docs/` | Proposal PDF, feasibility/timeline document, running setup summary. |
| `scripts/` | `00_check_setup.py`, `01_clean_arc_gloria.py`, `02_aalto_signatures.py`, `03_calibrate_fuel.py`, `04_heat_split.py`, `05_temperatures.py`, `06_electrical.py`, `07_faults_check.py`, `08_generate_dataset.py`, `09_train_models.py`, `10_apply_to_arc.py`, `11_setup_platform.py`, `12_run_platform.py` |
| `twin/` | Digital-twin code (Module 1 onwards), fault library, AI features. |
| `models/` | Trained AI models (not in Git; re-create with `09_train_models.py`). |
| `webapp/` | The web platform (Flask): fleet view, alerts, technician recommendation, jobs, closed loop. |
| `notebooks/` | Jupyter notebooks for exploration and plots. |

## Setup (once)

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python scripts/00_check_setup.py
```

## Re-create the processed data (optional; results are already included)

```
python scripts/01_clean_arc_gloria.py     # -> data/processed/arc_gloria_generators_clean.csv (8,845 rows)
python scripts/02_aalto_signatures.py     # -> Aalto reference tables + fault signatures
```

## Build the twin, module by module

| Module | Run | Checkpoint | Status |
|---|---|---|---|
| 1. Fuel and power | `python scripts/03_calibrate_fuel.py` | Within 5% of spec-sheet fuel at all loads | Done (worst 4.6%) |
| 2. Heat split | `python scripts/04_heat_split.py` | Every heat flow within 2% of fuel energy on 5 test sheets | Done (worst 1.3%) |
| 3. Temperatures | `python scripts/05_temperatures.py` | Exhaust ≤ 18 °C, coolant ≤ 2.7 °C, oil ≤ 3.5 °C RMSE on ARC Gloria port 2023–25 | Done (16.7 / 2.3 / 3.1 °C) |
| 4. Electrical | `python scripts/06_electrical.py` | Current as good as the best straight line on the test data; frequency within 0.1 Hz | Done (11.6 A vs 11.5 A; 0.09 Hz) |

Use the model in your own code:

```python
from twin.engine import fuel_model
r = fuel_model(110)                       # 110 kW electrical load, 1800 rpm, ARC Gloria set
print(r["fuel_l_per_h"], r["eta_electrical"])

from twin.heat import heat_split
h = heat_split(110)                       # where the fuel energy goes at 110 kW
print(h["exhaust_kw"], h["coolant_kw"], h["surface_kw"], h["aftercooler_kw"])

from twin.temperatures import engine_temperatures
t = engine_temperatures(110)              # temperatures at 110 kW
print(t["exhaust_gas_c"], t["coolant_c"], t["oil_c"], t["gauge_exhaust_c"])
```

The whole healthy twin in one call (ARC Gloria-style readings):

```python
from twin.simulate import simulate
r = simulate(110)                         # port generator at 110 kW; unit="stbd" for starboard
print(r["Exhaust_Temp"], r["Water_Temp"], r["Oil_Temp"], r["Amperage"], r["Frequency"])
```

## Faults and the labelled dataset

```
python scripts/07_faults_check.py       # sensor layer, severity scales, Aalto check, detectability (needs data/raw/aalto)
python scripts/08_generate_dataset.py   # -> data/synthetic/gentwin_dataset.csv (570,000 rows: 1,900 episodes, 150 per fault + 400 healthy)
```

10 faults (`twin/faults.py`): air filter, injector, turbocharger / exhaust restriction, charge-air cooler, cooling-water
pump / heat exchanger, oil cooler, oil pressure, fuel filter, battery charging, gauge drift. Where "Critical" starts is
tied to a published limit (ARC Gloria's normal operating ranges, Caterpillar's 6.7 kPa exhaust back-pressure limit,
the filter industry's 5–7.5 kPa air-filter limit, Aalto's tested range), and the fault physics is checked against
the real Aalto fault experiments (direction agrees in 32 of 32 comparisons). Each row is labelled with the fault, its severity (0–1),
health class (Normal / Warning / High / Critical) and `steps_to_critical`. Columns starting with `true_` are the
twin's hidden values: never use them as model inputs. The dataset is not stored in Git; re-create it with the script
(fixed random seed, so everyone gets the same file).

## AI models

```
python scripts/09_train_models.py   # health class, fault type, readings to Critical; vs ordinary gauge alarms (~2-3 min)
python scripts/10_apply_to_arc.py   # run the trained model on the real ARC Gloria logbook
```

Features (`twin/features.py`) are physics-informed: each gauge's difference from what the healthy twin expects at the
current load, averaged and trended over the last 6 and 24 readings. Health and fault models are XGBoost (gradient-
boosted trees, `twin/ml.py`), chosen in an 8-model comparison (`scripts/09b_compare_models.py`,
`docs/model_comparison.md`); the time-to-Critical model is scikit-learn HistGradientBoosting. Trained on 75% of the
episodes and tested on the other 25%.

## Web platform

```
pip install flask                     # once (it is in requirements.txt)
python scripts/11_setup_platform.py   # create or reset the demo database (data/platform/gentwin.db)
python scripts/12_run_platform.py     # start it; opens http://127.0.0.1:5000 (stop with Ctrl+C)
```

Sign in as `manager` / `manager123`, or as a technician (`ali`, `usman`, `bilal`, `hamza`, `sana`, `carlos`, `andres`)
with `tech123`. The demo has six Caterpillar 3406C sets: the two REAL ARC Gloria sets (their July-September 2025
logbook, replayed hour by hour) and four sets simulated by the twin, three of which develop a fault. The demo clock
moves only when the manager presses an advance button, so a demonstration is repeatable.

| Part | File |
|---|---|
| Pages and roles (manager, technician) | `webapp/app.py`, `webapp/templates/` |
| AI on each new reading, alerts (High or Critical 3 readings in a row) | `webapp/ai.py` |
| Technician recommendation (skill 40, availability 20, workload 15, distance 15, experience 10) | `webapp/recommend.py` |
| Demo data: ARC replay, twin generators, start a fault | `webapp/sim.py`, `webapp/setup_demo.py` |
| Fault checklists, skills, sensor advice | `webapp/knowledge.py` |
| Database tables | `webapp/db.py` (SQLite) |

Closed loop: the technician's report closes the alert, is stored as a label (download it from Reports as CSV),
and a repair resets that generator's AI baseline. On a twin generator, the repair removes the simulated fault only
if the technician repaired the fault that was really there.

Bundled for offline use: d3 v7 (ISC licence) and the TeX Gyre Heros fonts (GUST font licence).

## Data sources (all CC BY 4.0, cite them)

- ARC Gloria hourly logs 2021–2025: https://doi.org/10.5281/zenodo.18307281
- ARC Gloria 1 Hz sensor data 2025: https://doi.org/10.5281/zenodo.18330661
- Aalto Marine Engine Fault dataset: https://doi.org/10.5281/zenodo.19857425 (preprint arXiv:2607.19444)
- Caterpillar 3406C spec sheets LEHM1604, LEHM1609, LEHM5121 and the 300 kVA industrial sheet
- Caterpillar 3406C generator-set performance sheets DM2267, DM2268, DM2269, DM2271, DM2272, DM2273, DM2274, DM7523 (links in `data/processed/cat3406c_industrial_sheets.csv`)
