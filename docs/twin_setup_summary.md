# Caterpillar 3406C digital twin: setup summary

Running log of what each data source gives the twin. Updated after each step.

## Step 0: Spec sheets (done)

Files: `cat3406c_fuel_targets.csv`, `cat3406c_thermal_targets.csv`

- Main calibration sheet: **LEHM1609** (60 Hz, 1800 rpm, radiator cooled; table 100% load = 260 ekW).
- Fuel to electricity efficiency at 60 Hz: about 36–38% at 75–100% load, 28–31% at 25% load.
- Heat split (industrial 50 Hz sheet, 100% load): exhaust about 37%, jacket water about 23% of fuel energy. Use as proportions only; the sheet's heat figures sum about 7% above fuel energy.

## Step 1: ARC Gloria generator data dictionary (done)

The hourly logs record 18 columns for each 3406C generator set.

| Variable | Unit | Normal range | Role in the twin |
|---|---|---|---|
| Date, Time | — | — | Ordering and splitting only (not a model input) |
| Hour_Meter | h | increasing | Engine age; for drift and degradation analysis later |
| kW | kW | 80–150 | **Input** (load) |
| Air_Temp | °C | 20–40 | **Input** (ambient/intake) |
| RPM | rpm | 1795–1810 | Output (governor); near-constant |
| Frequency | Hz | 59.5–60.5 | Output (governor); near-constant |
| Amperage | A | 50–200 | Output (electrical); used to infer voltage × power factor |
| Exhaust_Temp | °C | 220–360 | **Validation target** |
| Coolant_Temp | °C | 35–95 | **Validation target** |
| Oil_Temp | °C | 40–105 | **Validation target** |
| Oil_Pressure | psi | 40–88 | **Validation target** |
| Fuel_Pressure | psi | 25–45 | **Validation target** |
| Battery_Voltage | V | 24–26 | Validation target for the charging system (running voltage, not cranking) |
| Sailing_From, Sailing_To, Port, Anchorage | text | — | Operating context only (sailing vs port) |

### What this means for the twin

1. **The sets run at part load.** Normal power is 80–150 kW, which is about 31–58% of the 260 ekW rating. The twin must be most accurate between 25% and 60% load, where efficiency changes fastest (about 28% to 35%).
2. **Not recorded:** fuel consumption, boost pressure, intake manifold temperature, per-cylinder exhaust temperatures, voltage, power factor, vibration, cranking voltage. Fuel use is calibrated only from the spec sheets. Air-path internals stay unvalidated against ARC Gloria and are checked through Aalto fault trends instead.
3. **Readings come from analog gauges read by people once an hour.** The twin's sensor layer must imitate this: rounding to gauge resolution, occasional missing values and typing errors. Resolution will be measured from the real logs in Step 3.
4. **New fault you can validate:** a charging-system fault (battery voltage below 24 V while running). It shows up in real data, unlike cranking voltage.
5. **Main propulsion engine dictionary:** a different, slower engine (500–900 rpm), not a 3406C. Not used for the twin.

## Steps 2–4: README and both generator logs (done)

File: `arc_gloria_generators_clean.csv` (8,845 rows, both units, with a `split` column)

### What is in the logs

- 16,182 hourly rows in total; 9,059 have load and all three temperatures recorded. The rest are blank rounds (engine off or not recorded).
- Years: 2021, 2023, 2024, 2025 (no 2022, as the README states).
- The coolant column is named `Water_Temp` in the files, not `Coolant_Temp` as in the dictionary.
- Cleaning: 214 rows (2.4%) removed for impossible values, mostly typing errors such as RPM 80002, oil temperature 959, kW 1215, battery voltage 2601 and `26..1`. Rule: wide physical limits, documented in the code.

### What the real engines do

| Variable | Typical value (median) | Depends on load? | Gauge resolution |
|---|---|---|---|
| kW | 110 (most rows 75–150) | — | 1 kW, often rounded to 5 |
| Exhaust_Temp | 300 °C (250 at <50 kW, 310 at 125–150 kW) | moderately (ρ = 0.48) | read to 5–10 °C |
| Water_Temp | 84 °C (77–86) | weakly (0.22); thermostat holds it | 1 °C |
| Oil_Temp | 95 °C (89–99) | weakly (0.20) | 1 °C |
| Oil_Pressure | 63 psi | no | 1 psi |
| Fuel_Pressure | 40 psi | no (regulated) | 1 psi, mostly exactly 40 |
| Air_Temp | 81 °C (71–89) | yes (0.43); tracks exhaust (0.60) | 1 °C |
| Battery_Voltage | 25.6 V | slightly | 0.1 V |
| Frequency / RPM | 60.1 Hz / 1800–1801 rpm | no | 0.1 Hz / 1 rpm |

### Findings that change the twin

1. **Part-load operation confirmed.** 85% of rows are 75–150 kW, which is 29–58% of the 260 ekW rating. Calibrate most carefully in this band.
2. **`Air_Temp` is almost certainly not ambient.** 99.5% of readings exceed the dictionary's 20–40 °C range. It rises with load and exhaust temperature and does not follow coolant temperature. It most likely measures charge-air (intake manifold) temperature. The twin therefore outputs it as a **validation target for the air path**, which the earlier plan lacked. Ambient temperature becomes an assumed input (about 28–32 °C, Cartagena climate). To confirm: check the 1 Hz dataset's dictionary in Step 5.
3. **Electrical consistency check works.** kW / (√3 × amperage) gives a stable 425 V × power factor, consistent with a 440 V system at power factor about 0.97. The twin can reproduce `Amperage` from `kW`.
4. **Exhaust gauge resolution limits validation.** Exhaust is read to the nearest 5–10 °C, so even a perfect model cannot get the exhaust error far below about 3–5 °C. State this when setting acceptance thresholds.
5. **The two units differ.** At the same load, starboard runs about 5 °C cooler on coolant and oil than port, with a slightly higher exhaust temperature. The twin keeps one engine model plus small per-unit offsets (thermostat and sensor differences), and reports both.
6. **Possible real condition changes (unconfirmed).** At 100–125 kW, starboard exhaust drops from 340 °C (2021) to 310 °C (2023), with oil pressure 72 → 61 psi. That could be maintenance between 2021 and 2023, but there are no maintenance records to confirm it. A candidate case study for the anomaly detector, not a label.
7. **High-hour engines.** Hour meters read about 47,000–57,000 h, so these are old, heavily used engines. Port logged about 9,700 h over the period. Useful for studying slow drift.
8. **Run pattern.** About 227 run segments across both units (median 4 h, some running for days). These segments approximate start events for the starting-system model.

### Data split (fixed now so tuning and validation never mix)

| Split | Rows | Use |
|---|---|---|
| `tune`: port 2021 | 1,351 | Set the temperature offsets the spec sheets cannot provide |
| `validate_same_unit`: port 2023–2025 | 4,289 | Validation on later years of the same engine |
| `validate_other_unit`: starboard, all years | 3,205 | Validation on a second 3406C the twin never saw |

## Step 5: 1 Hz sensor dataset dictionary (done)

Covers 8 Sep – 19 Dec 2025, after the hourly logs end (early Sep 2025), so the two datasets do not overlap in time.

Generator variables at 1 Hz (6):

| Variable | Unit | Sensor | Accuracy |
|---|---|---|---|
| `oil_pressure_bar` | bar | SITRANS P200, 0–10 bar | ±0.25% of full scale (±0.025 bar) |
| `fuel_pressure_bar` | bar | SITRANS P200, 0–10 bar | ±0.025 bar |
| `generator_speed_rpm` | rpm | magnetic pick-up | not stated |
| `freshwater_temperature_c` | °C | Pt100 RTD, class B | about ±0.7 °C at 85 °C; slow (t90 = 33 s in water) |
| `oil_temperature_c` | °C | Pt100 RTD, class B | about ±0.7 °C |
| `seawater_outlet_temperature_c` | °C | Pt100 RTD, class B | about ±0.7 °C |

### What this means

1. **No load signal.** There is no kW, amperage, exhaust or air temperature. Load is the twin's main input, so this data **cannot validate the twin's steady-state temperatures**. The hourly logs remain the main validation set.
2. **The generators are cooled by a seawater heat exchanger**, not a radiator (there is a seawater outlet sensor). The twin's cooling module is a freshwater-to-seawater heat exchanger with seawater temperature as an input (about 27–29 °C, Caribbean). Fuel calibration still uses LEHM1609 and LEHM1604: same engine, and LEHM1604 lists the heat exchanger option.
3. **It does not settle the `Air_Temp` question.** No air temperature here, so charge-air temperature stays the most likely reading, and the thesis should say it is inferred.
4. **Useful later, not now.** It can give:
   - thermal time constants, from warm-up curves after each start (dynamic twin);
   - real 1 Hz sensor noise, for the sensor layer;
   - start events with oil-pressure build-up (starting-system module);
   - a heat-exchanger fouling signature, from freshwater vs seawater outlet temperature.
5. **Units differ from the hourly logs.** These are in bar, the hourly logs in psi (63 psi = 4.3 bar oil; 40 psi = 2.8 bar fuel). Convert before comparing.

Decision: **do not download the 92 MB zip yet.** Get it when building the dynamic model and cooling faults.

## Step 6a: Aalto fault data documentation (done)

Engine: Matsui Iron Works MU323DGSC, 3-cylinder, turbocharged, intercooled marine diesel on a test bench. Load is applied by a water brake, not a generator. License CC BY 4.0. Cite both the dataset (doi:10.5281/zenodo.19857425) and the preprint (arXiv:2607.19444).

Files: a baseline `Reference_Data.csv` (25,302 rows, 70 columns, no fault label) and 15 fault files (73 columns, with a column `Anomaly State`: 0 = before fault, 1 = during fault).

| Fault folder | Loads | How the fault was created | Severity measured? |
|---|---|---|---|
| AF_Clogging | 40, 60, 75, 85% | air filter gradually covered | yes: filter pressure loss `dPf` (Pa) |
| AC_Fouling | 40, 60, 75, 85% | charge-air cooling degraded | via charge-air temperatures |
| Injector_Nozzle | 1 hole: 40/60/85%; 2 holes: load program | nozzle holes plugged | 1 vs 2 holes; **no baseline segment** (compare with `Reference_Data.csv`) |
| Pump_Cavitation | 60, 85% | air injected into cooling-water pump suction | via water flow and pressure |
| Turbine_Degradation | 40, 60, 85% | exhaust back pressure raised after the turbine | yes: back pressure `dPex` (Pa) |

### Mapping Aalto signals to the twin and to ARC Gloria

| Twin quantity | Aalto variable | ARC Gloria variable |
|---|---|---|
| Exhaust temperature | `Exh.Gas Temp. Turbine In/Out`, per-cylinder `No.1–3 Exh.Gas Temp.` | `Exhaust_Temp` |
| Charge-air temperature | `Charge Air IC Air Temp. Out` | `Air_Temp` (probable) |
| Boost pressure | `Charge Air Press.` | — |
| Coolant temperature | `Cooling Water Temp. Engine Out I–III` | `Water_Temp` |
| Oil temperature | `LO Temp. Engine Out` | `Oil_Temp` |
| Fuel flow | `Fuel Flow` | — (spec sheets only) |
| Heat to coolant, oil, charge-air cooler, exhaust | `Loss with cooling water`, `Loss with LO`, `Loss in Charge Air IC`, `Exh.Gas Total Power` | — |
| Efficiency | `Effective Efficiency` | — |
| Load | `Shaft Power` | `kW` |

### What this means

1. **Fault-trend validation (L3) is fully possible.** Four of the five Aalto faults match the twin's fault library one-to-one (air filter, injector, turbine/exhaust restriction, charge-air cooler); cavitation matches partly (coolant flow loss).
2. **Model each fault the way Aalto created it**, so the comparison is like-for-like:
   - air-filter clogging = more intake pressure loss;
   - turbine degradation = more exhaust back pressure;
   - air-cooler fouling = less cooler effectiveness;
   - injector clogging = less fuel through one cylinder;
   - cavitation = less coolant flow.
3. **Measured severity.** Filter loss `dPf` and back pressure `dPex` are measured, so trends can be compared per unit of severity ("exhaust rises X °C per kPa of filter loss"), not only before vs after.
4. **The baseline file gives a real heat balance across loads**: shares of fuel energy to shaft, coolant, oil, charge-air cooler and exhaust. This checks the twin's heat split, since the Caterpillar industrial sheet's heat figures don't add up exactly. Compare shares (%), not kW, because the engines differ in size.
5. **Use the 40% and 60% load files first.** They overlap with how the ARC Gloria generators actually run (29–58% load).
6. **Several pressures are raw sensor volts** (oil, fuel and cooling-water pumps). Use only their relative change, never absolute values.
7. **Different engine, different size.** Compare direction and relative size of change, never absolute values. This is how L3 was defined.
8. The README says the record "will be opened on acceptance", but the Zenodo record is already public (CC BY 4.0); the README is simply older than the release.

## Step 6b: Aalto reference and air-filter clogging at 60% (done)

Files: `aalto_reference_by_load.csv`, `aalto_reference_heat_balance.csv`, `aalto_af60_fault_signature.csv`

### Data facts

- Sampling about every 1–2 s (median 2 s). Reference run: 11.5 h; AF 60% run: 3.1 h (0.96 h before the fault, 2.15 h during).
- **`999` is a sensor-error code**, not a reading (798 cells in the reference file). Always replace it with missing.
- **`Fuel Flow` is in kg/h, not m³/h** as the dictionary says. Total input energy / fuel flow gives a fuel heating value of 41.76 MJ/kg in both files, which fits kg/h of marine gas oil.
- Rated power is about 257 kW (60% load ≈ 155 kW shaft), close to the 3406C's 260 ekW. But it is a slow engine: 286–391 rpm (speed rises with load in the reference run), versus a fixed 1800 rpm for the 3406C.

### Reference run: how the Matsui engine behaves across load

| Load | 30% | 40% | 50% | 60% | 70% | 80% | 90% |
|---|---|---|---|---|---|---|---|
| Turbine-in exhaust (°C) | 424 | 474 | 502 | 540 | 551 | 580 | 610 |
| Boost (kgf/cm²) | 0.15 | 0.23 | 0.31 | 0.43 | 0.56 | 0.65 | 0.85 |
| Charge air before cooler (°C) | 42 | 53 | 60 | 72 | 83 | 95 | 112 |
| Charge air after cooler (°C) | 34 | 34 | 34 | 34 | 34 | 34 | 34 |
| Efficiency (%) | 31.9 | 32.4 | 32.5 | 32.5 | 32.7 | 32.6 | 32.3 |

Heat-balance shares of fuel energy: shaft about 32–33%, exhaust 29–32%, cooling water 8–10%, lube oil 4–6.5%. The charge-air-cooler share is erratic (4–24%) and the listed shares sum to 81–103%, so **the bench's derived heat-loss channels are approximate**.

**Decision:** the 3406C's heat split comes from the Caterpillar sheet, not from Aalto. The engines differ too much: the Cat sheet puts 23% of fuel energy into jacket water (which includes the oil cooler) and about 38% into exhaust, versus about 15% coolant + oil and 30% exhaust for the Matsui. Aalto is used for fault trends only.

### Air-filter clogging at 60% load: the real fault signature

Filter pressure loss rose stepwise from 163 to 581 Pa (+0.42 kPa) over about 2 h. Comparing the hour before with the most severe 20% of the fault:

| Signal | Change | Relative | Change ÷ normal noise | Correlation with filter loss |
|---|---|---|---|---|
| Boost pressure | −0.016 kgf/cm² | **−3.9%** | **4.5×** | −0.75 |
| Exhaust mass flow | −0.003 kg/s | **−1.2%** | **5.3×** | −0.76 |
| Turbine-out exhaust | +2.8 °C | +0.6% | 1.2× | +0.73 |
| Turbine-in exhaust | +2.3 °C | +0.4% | 1.1× | +0.50 |
| Cylinder exhaust (1–3) | +1.2 to +2.5 °C | +0.3–0.6% | about 1× | +0.29 to +0.56 |
| Efficiency | −0.1 point | −0.3% | 0.4× | −0.14 |

Engine room temperature drifted +0.4 °C during the test, so small temperature changes are partly confounded.

### What this means for the twin and the project

1. **The physics directions are confirmed on a real engine:** clogging lowers boost and air flow and raises exhaust temperature. The twin's air-filter fault must reproduce these signs (L3 check).
2. **Magnitude targets for L3** (per kPa of filter loss, near 60% load): turbine-in exhaust about **+5 °C/kPa**, turbine-out about **+5 °C/kPa**, boost about **−4% per 0.42 kPa**.
3. **This was a mild fault.** At this severity, exhaust temperature moves only 2–3 °C, about the size of normal noise. On ARC Gloria's gauge (read to 5–10 °C) it would be **invisible**. It shows most clearly in boost pressure and air flow, which ARC Gloria does not log.
4. **The twin must simulate larger severities** than Aalto reached. Aalto validates the slope near the start of clogging; anything beyond 0.6 kPa is extrapolation, and the thesis should say so.
5. **New result for the platform: a sensor recommendation.** Some faults cannot be detected from the sensors these generators have. The twin can show, fault by fault, which sensors make each fault detectable. That gives the platform a "what to install" feature and answers a likely panel question.

## Data mapping complete

All sources are checked. Remaining Aalto files (other loads and faults) are loaded later, during the L3 validation, with the same script.

## Module 1: fuel and power model (done)

Code: `twin/engine.py` (model), `scripts/03_calibrate_fuel.py` (fit and checks). Parameters: `twin/params/fuel_params.json`. Results: `data/processed/module1_fuel_check.csv`, `docs/figures/module1_efficiency.png`.

**Model.** Energy chain from the electrical load back to the fuel:

- Brake power = electrical load + generator losses + radiator fan (radiator sets only).
- Generator losses at full load = 19 kW per 240 ekW (industrial sheet), split half constant and half proportional to load squared (assumption).
- Indicated power = brake power + engine friction; friction scales with speed (constant friction mean effective pressure).
- Indicated efficiency falls slightly with brake power: eta = eta0 (1 − c P_b / 300 kW).
- Fuel power converted with the spec-sheet fuel: 838.9 g/L, LHV 42 780 kJ/kg.

**Calibration.** Four free parameters fitted by least squares on relative error to the 8 points of the two 60 Hz / 1800 rpm sheets (LEHM1604, LEHM1609).

| Parameter | Value | Meaning |
|---|---|---|
| Friction at 1800 rpm | 29.1 kW | Engine friction and pumping power |
| eta0 | 0.492 | Indicated efficiency at light load |
| c | 0.098 | Efficiency fall per 300 kW brake power |
| Radiator fan | 7.4 kW | Explains why LEHM1609 (radiator) is about 1.5 points less efficient than LEHM1604 |

**Checks (checkpoint: within 5% of the sheets everywhere).**

| Check | Points | Worst error |
|---|---|---|
| Calibration fit | 8 (60 Hz) | 1.8% |
| Leave-one-out (refit without each point, predict it) | 8 | 3.7% |
| Holdout: LEHM5121, 50 Hz / 1500 rpm, never used in fitting | 4 | 4.6% (model under-predicts fuel by 2.9–4.6%) |

Result: **PASS.** Efficiency against load follows the spec sheets, including the steep drop below 50% load where the ARC Gloria sets run.

**Limitations to state in the thesis.**

1. The holdout error is systematic (always under-prediction at 1500 rpm), so friction-speed scaling is only approximate. The twin is scoped to 1800 rpm, the ARC Gloria speed; 50 Hz operation is outside scope.
2. The 300 kVA industrial standby sheet is not used for fuel: it is a different configuration and is 1.7 points less efficient at full load than the marine 50 Hz sheet (the model under-predicts its fuel by 8–20%). It is used only for heat-split ratios in Module 2.
3. ARC Gloria does not log fuel flow, so fuel cannot be checked against the ship data. Fuel is validated against the manufacturer sheets only (L1).

**Twin output for the ARC Gloria configuration (heat exchanger, 1800 rpm, 260 ekW).**

| Load (kW) | 65 | 80 | 110 | 130 | 150 | 195 | 260 |
|---|---|---|---|---|---|---|---|
| Fuel (L/h) | 21.9 | 25.3 | 32.1 | 36.8 | 41.5 | 52.6 | 69.5 |
| Efficiency (%) | 29.7 | 31.7 | 34.4 | 35.5 | 36.3 | 37.2 | 37.6 |

## Module 2: heat split (done)

Code: `twin/heat.py` (model), `twin/gas.py` (air, diesel and exhaust properties), `scripts/04_heat_split.py` (fit and checks). Parameters: `twin/params/heat_params.json`. Results: `data/processed/module2_heat_check.csv`, `docs/figures/module2_energy_split.png`, `docs/figures/module2_check.png`.

**New data.** Eight Caterpillar 3406C generator-set performance sheets (Technical Spec Sheets on emc.cat.com), saved in `data/processed/cat3406c_industrial_sheets.csv` with their links: DM2267, DM2271, DM2274 at 1800 rpm (60 Hz, 300–365 ekW) and DM7523, DM2268, DM2269, DM2272, DM2273 at 1500 rpm (50 Hz, 240–320 ekW). Each gives fuel at 4 loads and, at full load, air flow, exhaust flow and stack temperature, and heat to jacket water, exhaust, aftercooler, room air (engine) and room air (generator). All are radiator-cooled industrial packages; fuel is "with fan". These replace the single industrial sheet as the heat-split source. DM7523-01 lists engine heat to atmosphere as 50 kW; an older copy listed 52 kW, which is the value in `cat3406c_thermal_targets.csv` (that file is kept unchanged but is no longer used for the heat split).

**Check 1: the sheets agree with themselves.**
- Mass: exhaust mass flow (from its volume at stack temperature) equals air + fuel mass flow within 1.2% on all 8 sheets. This also checks our gas-property code (`twin/gas.py`, NIST Shomate heat capacities).
- Energy: "exhaust (total)" includes the heat of condensing the combustion water. With that removed (our fuel energy is on the lower heating value), electricity + all listed heat = 100–104% of fuel energy. Without removing it the sheets would over-balance by 7–11%, so this interpretation is the consistent one.

**Check 2: Module 1 on 32 new fuel points.** None of these sheets were used to fit Module 1. With one constant package loss fitted per sheet (radiator fan and alternator differences, not listed on the sheets; fitted 4–24 kW), Module 1's curve shape matches all 32 points within 2.8% (7 of 8 sheets within 1%). The fitted losses fall in two groups (about 20 kW for 5 sheets, about 5 kW for 3), consistent with two package types.

**Model.** Waste heat W = fuel energy − brake power (from Module 1, so the balance always closes).
- Coolant (jacket water, incl. oil cooler) = friction + 0.323 × (W − friction). All friction heat goes to oil and water, so the coolant share rises at low load.
- Engine surface to room air = 0.126 × W.
- Aftercooler = 0.100 × W² / 1000 (grows faster than load because boost rises with load).
- Exhaust (heat above 25 °C) = what is left.

**Check 3: fitted on the 3 sheets at 1800 rpm (ARC Gloria speed), tested on the 5 sheets at 1500 rpm.**

| Heat flow | Worst error, fitted sheets | Worst error, test sheets | Worst error as % of fuel energy (test) |
|---|---|---|---|
| Coolant | 0.7% | 3.6% | 0.8 |
| Exhaust | 4.0% | 4.5% | 1.3 |
| Engine surface | 4.4% | 8.5% | 0.6 |
| Aftercooler | 17% | 69% | 1.1 |

Checkpoint (every heat flow within 2% of fuel energy on the test sheets): **PASS** (worst 1.3%).

**Twin output, ARC Gloria configuration (heat exchanger, 1800 rpm, 260 ekW).** At 110 kW: electricity 34.4%, exhaust 26.7%, coolant 26.1%, engine surface 7.8%, generator heat 3.8%, aftercooler 1.2% of the fuel energy. At full load the coolant share falls to 22% and electricity rises to 38%.

**Limitations to state in the thesis.**
1. Heat data exist only at full load. The part-load split comes from the model structure (friction heat to coolant, aftercooler growing with boost), not from measured part-load heat data. Module 3 tests it indirectly: ARC Gloria exhaust and coolant temperatures at 30–58% load.
2. The sheets are radiator-cooled industrial packages; ARC Gloria's sets are marine heat-exchanger sets. The engine is the same 3406C, so the split of waste heat is assumed to carry over.
3. The aftercooler flow depends on hardware (separate circuit at 50 °C or 78 °C on these sheets), so its relative error is large; it is the smallest heat flow (1–2.5% of fuel energy for ARC Gloria). ARC Gloria's logged Air_Temp of about 81 °C suggests a jacket-water aftercooler, in which case this heat joins the coolant in Module 3 (to confirm there).
4. Generator loss in Module 1 (19 kW per 240 ekW, from DM7523) is the highest of the 8 sheets (others 5.5–6.3% of rating). Refitting Module 1 with 6.1% or 5.0% changes fuel errors by at most 0.2 points (friction absorbs it), so the result does not depend on this assumption.

## Module 3: temperatures (done)

Code: `twin/temperatures.py` (model), `scripts/05_temperatures.py` (tuning and validation). Parameters: `twin/params/temperature_params.json`, `twin/params/unit_offsets.json`. Results: `data/processed/module3_validation.csv`, `docs/figures/module3_temperatures.png`.

**What the ARC Gloria logbook shows (before modelling).** The logged temperatures change little with load. Coolant is thermostat-controlled (about 82–86 °C), oil runs about 10–13 °C above coolant, and the exhaust reading is about 250–320 °C. Most of the variation is between units and years, not with load: for example, starboard coolant reads 76–78 °C in 2023–2024 but 82–83 °C in 2021. The exhaust reading of port 2021 is unusually flat (+11 °C per 100 kW, against +36 to +74 °C per 100 kW in every other unit-year).

**Model.**
- Air flow = 0.20 kg/s (no load, 1800 rpm) + 14 × fuel flow (turbo boost). Matches the Caterpillar 1800 rpm sheets' air flow within 2% for DM2267 and DM2271 (DM2274, a prime rating with a larger air flow, is 11% lower).
- Exhaust gas temperature: the temperature at which the exhaust mass flow carries Module 2's exhaust heat plus the heat of the warm intake air (engine room assumed 40 °C). NIST gas properties (`twin/gas.py`).
- Coolant = thermostat opening temperature + gain × (coolant + aftercooler heat).
- Oil = coolant + oil-cooler resistance × (friction + share × combustion heat to coolant).
- Exhaust gauge (sensor layer) = a + b × gas temperature.

**Check 1: full-load gas temperature vs the Caterpillar 1800 rpm sheets (no ARC data).** The twin gives 489–513 °C against printed stack temperatures of 538–551 °C (−6 to −9%). Same direction and size as Module 2's Check 1 finding that the sheets' exhaust heat is lower than their flow × temperature implies.

**Check 2: tuned on port 2021 only (6 numbers).** Thermostat 82.9 °C + 0.033 °C/kW; oil cooler 0.364 °C/kW with 5.7% of combustion heat to oil; exhaust gauge reading = 265 + 0.086 × gas temperature.

**Check 3: validation on port 2023–2025 (4,289 rows, never used for tuning).**

| Temperature | Twin RMSE | Target | Bias | Average-of-2021 baseline | Best straight line fitted on the test data itself |
|---|---|---|---|---|---|
| Exhaust | 16.7 °C | 18 °C | +6.9 | 18.0 | 11.7 |
| Coolant | 2.3 °C | 2.7 °C | −1.8 | 2.5 | 1.5 |
| Oil | 3.1 °C | 3.5 °C | −2.1 | 3.3 | 2.2 |

Checkpoint (all three within target): **PASS.** Per year: exhaust 15.0–17.9, coolant 1.9–3.5 (2024 is above target), oil 2.3–3.2. Exhaust with physics only (no gauge model, nothing tuned on ARC): 20.6 °C.

**Check 4: transfer to the starboard generator.** Without calibration the levels are off (coolant −7.8 °C, oil −6.2 °C, exhaust +14.9 °C), so RMSE is 22.4 / 7.3 / 5.7 °C. With a one-time offset per gauge from the first 10% of starboard 2023–2025 (226 rows, May–June 2023), tested on the other 2,037 rows: 20.0 / 3.6 / 3.6 °C, against targets 18 / 2.7 / 3.5. The best straight line fitted on that test data itself gets 15.0 / 3.3 / 3.2 °C, so the starboard logs themselves are noisier than port's; the twin is within 5 / 0.3 / 0.4 °C of that reference. Report starboard as a transfer result, not a pass.

**Observation: starboard 2021.** Against the twin, starboard 2021 reads +45 °C on exhaust and its oil pressure averages 72 psi against 60 psi in 2023–2025. Something changed on starboard between 2021 and 2023 (maintenance, a gauge change, or a fault that was repaired); there is no record of what. This is the kind of deviation the platform is meant to flag, but it cannot be confirmed.

**Limitations to state in the thesis.**
1. The temperatures are hand-logged gauge readings (exhaust in 5–10 °C steps, coolant and oil in 1 °C steps), so part of the RMSE is reading resolution and logging habit.
2. The exhaust gauge model tuned on 2021 is nearly flat (b = 0.086) because the 2021 readings are flat. Later years respond about five times more to load. For the detectability study, also run the case b ≈ 0.45 (typical of the other unit-years) so the conclusion does not rest on one odd year.
3. Seawater temperature is not logged hourly, so the coolant model has no seawater input; in the thermostat's working range this matters little, but it is untested.
4. Air_Temp (about 81 °C) is not modelled yet. It reads a few degrees below the coolant outlet, which fits a jacket-water aftercooler fed by the cooler engine-inlet water, but the sensor's location is not documented.
5. Unit and year offsets (gauges, thermostats) dominate the starboard error; each generator needs a one-time calibration of its gauge offsets.

## Module 4: electrical (done)

Code: `twin/electrical.py` (model), `scripts/06_electrical.py` (tuning and validation), `twin/simulate.py` (the whole healthy twin in one call, returning ARC-style readings). Parameters: `twin/params/electrical_params.json`. Results: `data/processed/module4_validation.csv`, `docs/figures/module4_electrical.png`.

**Model.**
- Current = √(P² + Q²) / (√3 × 440 V), with Q the reactive load of the ship's equipment (motors, transformers). Only V × power factor matters for the current; 440 V is the nominal switchboard voltage (assumption).
- Frequency = governor set point − droop × load. Speed = 30 × frequency (4-pole generator).

**Check 1: governor type.** Port 2021 frequency changes −0.019 Hz per 100 kW; a 3% droop governor would drop 0.69 Hz per 100 kW. The governor is isochronous, so droop = 0 (kept as a parameter for governor-fault simulation).

**Check 2: tuned on port 2021 (2 numbers).** Reactive load 29.1 kvar, so the power factor is 0.81 at 40 kW, 0.97 at 110 kW, 0.98 at 160 kW. Frequency set point 60.05 Hz as logged.

**Check 3: validation (data never used for tuning).**

| Data | Current RMSE | % of mean current | Best straight line fitted on the test data itself | Frequency RMSE |
|---|---|---|---|---|
| Port 2023–2025 (4,289 rows) | 11.6 A | 8.1% | 11.5 A | 0.093 Hz |
| Starboard 2021–2025 (3,205 rows) | 13.7 A | 9.5% | 13.5 A | 0.066 Hz |

Checkpoint (current within 10% of the best straight line; frequency within 0.1 Hz, the logged resolution): **PASS** on port, and starboard passes too without recalibration (the load–current relation is electrical physics, not unit-specific).

These targets were set for this module because the proposal did not give numeric ones for current and frequency. The current target is relative: the remaining 11–14 A is scatter that load cannot explain (power-factor changes from whatever equipment is running, and readings taken at slightly different moments), so no load-based model can do better than the straight line on the test data itself.

**Limitations.** Voltage is not logged, so 440 V is assumed. Reactive load is taken as constant; in reality it depends on which equipment is running. Frequency is steady-state only; load-step transients (ISO 8528-5, validation L4) are not modelled yet.

## Healthy twin complete

Modules 1–4 give, for any load, fuel, heat flows, gas and gauge temperatures and electrical readings, each checked against Caterpillar data or the ARC Gloria logs. `twin/simulate.py` returns them in the logbook's own column names.

## Faults and labelled dataset (done)

Code: `twin/faults.py` (fault library, sensor layer), `scripts/07_faults_check.py` (calibration and checks, including validation L3 against all Aalto faults), `scripts/08_generate_dataset.py` (dataset). Parameters: `twin/params/sensor_params.json`, `twin/params/fault_params.json`. Data: `data/processed/arc_normal_ranges.csv` (from the ARC Gloria data dictionary), full Aalto folder in `data/raw/aalto/`. Results: `data/processed/aalto_fault_effects.csv`, `data/processed/fault_l3_check.csv`, `data/processed/fault_detectability.csv`, `docs/figures/faults_vs_aalto.png`, `docs/figures/faults_detectability.png`, `docs/figures/dataset_examples.png`, `data/synthetic/gentwin_dataset.csv` (not in Git; fixed seed 2026).

**Fault library.** Each fault changes one physical part of the twin; severity s runs 0 → 1 and the twin's physics decides what each sensor shows. Health class: s = 0 Normal, < 1/3 Warning, < 2/3 High, ≥ 2/3 Critical. Where Critical starts is tied to a published limit (s = 1 is 1.5 × that change):

| Code | Fault | Critical starts at (s = 2/3) | Source of the limit |
|---|---|---|---|
| AF | Air filter clogging | 5.0 kPa filter restriction | Filter Manufacturers Council TSB 89-3: maximum allowable restriction for diesels 5.0–7.5 kPa |
| INJ | Injector wear | combustion efficiency −5.3% | Aalto plugged-nozzle tests: −2.8 to −10.4% (55–85% load) |
| TC | Turbocharger / exhaust restriction | 6.7 kPa exhaust back pressure | Caterpillar 3406C sheets: maximum allowable exhaust back pressure 6.7 kPa |
| CAC | Charge-air cooler fouling | charge air +16.7 °C | Aalto cooler-fouling tests reached +10 to +19 °C |
| COOL | Cooling-water pump / heat exchanger | coolant flow −76% | coolant reaches 95 °C at 110 kW (ARC normal range max) |
| OILC | Oil cooler fouling | oil-cooler resistance +64% | oil reaches 105 °C at 110 kW (ARC normal range max) |
| OILP | Lube oil pressure loss | oil pressure −32% | 40 psi (ARC normal range min) |
| FUELF | Fuel filter clogging | fuel pressure −40% | 25 psi (ARC normal range min) |
| BATT | Battery charging failure | battery −2.1 V | 24 V (ARC normal range min) |
| SENS | Gauge drift | reading at the edge of the normal range | exhaust 360 °C, coolant 95 °C, oil 105 °C (ARC normal ranges) |

ARC normal ranges (data dictionary): RPM 1795–1810, oil pressure 40–88 psi, fuel pressure 25–45 psi, exhaust 220–360 °C, oil 40–105 °C, coolant 35–95 °C, battery 24–26 V, current 50–200 A, kW 80–150, frequency 59.5–60.5 Hz. The dictionary calls Air_Temp "ambient/intake air, 20–40 °C", but the logged values are about 80 °C, so the twin treats it as charge-air temperature and uses no dictionary limit for it.

**Constants measured on the Aalto engine (fitted at 60% load only; other loads are the check).** Exhaust back pressure: −0.36% air flow and +1.7% exhaust heat per kPa. Charge-air cooler fouling: −0.121% efficiency per °C of charge-air rise; boost rises by 14% of what would keep the air density unchanged; air mass flow unchanged, as measured on the Aalto engine.

**Aalto effects (most severe 20% of each test vs before; load drift removed with the reference data).** Air filter (filter loss +0.3 to +0.75 kPa): boost −1.7 to −2.6%, exhaust +1.7 to +7.7 °C. Cooler fouling (charge air +9.7 to +19.2 °C): exhaust +20 to +28 °C, efficiency −0.5 to −2.1%, boost +2.3 to +5.0%. Back pressure (+1.9 to +4.6 kPa): air flow −1.0 to −2.0%, boost −3.7 to −5.4%, exhaust +9 to +37 °C. Pump cavitation: oil-cooler water flow −28 to −34%, oil +2.2 to +5.2 °C, coolant barely changes (+0.3 to +0.4 °C). Plugged injector: stack exhaust changes little (−8 to +15 °C) but cylinder 3 runs 68–81 °C colder; the one-hole nozzle at 60% (efficiency −32%) and all bands below 55% load were left out as implausible fuel-meter readings.

**Validation L3: twin vs Aalto (same fault size, same load fraction).** Direction agrees in **32 of 32** clear comparisons not used for fitting (checkpoint ≥ 80%: **PASS**). Size, twin / Aalto: median 0.73, middle half 0.54–1.03. The twin under-reacts most for the air filter (exhaust 0.3–0.4×) and over-reacts for pump trouble on oil (1.4–2.3×). Different engine (3 cylinders, about 350 rpm vs 6 cylinders, 1800 rpm), so only directions and rough sizes are expected to carry over. The injector fault's real signature (one cold cylinder) cannot be compared: neither the twin nor ARC Gloria has per-cylinder exhaust temperatures.

**Detectability at 110 kW, Critical onset (change / reading noise; ≥ 3 visible in one reading).** Visible with the logbook gauges: charge-air cooler (charge air 8.5), cooling-water pump (oil 10.4, coolant 4.9), oil pressure loss (−4.9), fuel filter (−14.4), battery (−13.8), exhaust and coolant gauge drift (5.9, 4.9). Not visible in one reading: air filter, injector, turbocharger (exhaust gauge ≤ 0.3), oil cooler fouling and oil gauge drift (2.3; need a trend over many readings). With a fuel flow meter, an exhaust thermocouple and a boost gauge, air filter (6.5, −7.3), injector (6.0, 10.6) and turbocharger (18.3) become visible.

**Sensor layer and realism.** Reading noise (rounding removed) from port 2021: exhaust 11.8 °C, coolant 1.9, oil 3.3, charge air 2.0, oil pressure 4.0 psi, fuel pressure 1.2 psi, battery 0.15 V, current 16.8 A. Gauge offsets between the 8 unit-years: exhaust 13.6 °C, coolant 2.9, oil 2.9 (one random offset per episode). Exhaust-gauge sensitivity drawn per episode from the observed 0.09–0.56 (domain randomisation). Extra sensors with typical instrument noise: fuel flow 0.3 L/h, exhaust thermocouple 2 °C, boost 1 kPa. Synthetic healthy readings have similar means and spreads to the real port 2023–2025 logbook.

**Dataset.** 460 episodes × 300 readings = 138,000 rows: 60 healthy episodes and 40 per fault, each on a real stretch of ARC Gloria's kW log, with its own gauge offsets and a random fault onset (15–50% of the episode), rate (full severity after 0.4–1.5 episode lengths) and shape (steady or speeding up). Labels: fault, sensor_drifting, severity, health_class, steps_to_critical.

**Learnability check (internal, not a result).** Random forest on 24-reading rolling means and change-from-start, split by episode: balanced accuracy 0.62 (health class) and 0.63 (fault type, from High onwards) with logbook gauges only; 0.69 and 0.78 with the three extra sensors.

**Limitations to state in the thesis.** Fault physics is simplified: one physical change per fault and no interactions between faults. Aalto is a different engine, so its numbers calibrate directions and rough sizes, not exact values. The injector's main real signature (one cold cylinder) is not modelled. The s = 1 end of each scale is set at 1.5 × the Critical-onset change by construction.

## AI models (first version done; early warning and alarm rule superseded by "AI models v3" below)

Code: `twin/features.py` (physics-informed features), `scripts/09_train_models.py` (training and evaluation), `scripts/10_apply_to_arc.py` (real-data check). Models: `models/*.joblib` (not in Git). Results: `data/processed/ml_results.csv`, `data/processed/ml_early_warning.csv`, `data/processed/arc_predictions.csv`, `docs/figures/ml_confusion.png`, `docs/figures/ml_early_warning.png`, `docs/figures/arc_health.png`.

**Features.** For each gauge: reading minus what the healthy twin expects at the current load (residual), then its mean over the last 24 and 6 readings, its spread over 24, its change since the start of the record (removes a gauge's fixed offset) and its trend (6 vs 24). Only past readings are used. Same code on synthetic and real data.

**Models.** scikit-learn HistGradientBoosting (balanced class weights), trained on 345 episodes (75%) and tested on 115 episodes never seen in training (split by episode, same share of each fault). Each model trained twice: logbook gauges only, and logbook + 3 extra sensors (fuel flow, exhaust thermocouple, boost).

**Results on the test episodes** (official numbers: run on the project laptop, 18 Oct 2026. A second machine with a newer scikit-learn gave results within 0.04 (4 points) of these; small differences between library versions are expected).

| Task | Logbook gauges only | Logbook + 3 extra sensors |
|---|---|---|
| Health class (Normal / Warning / High / Critical), balanced accuracy | 0.62 | 0.80 |
| Critical recall | 0.62 | 0.88 |
| Fault type (from High onwards), balanced accuracy | 0.67 | 0.95 |
| Readings left until Critical, mean error (always-median baseline 64.7) | 55.4 | 47.6 |

Fault type with logbook gauges only: charge-air cooler, cooling-water pump, oil pressure, fuel filter, battery recognised 99–100%; gauge drift 78%; oil cooler 41%; air filter 16%, turbocharger 20%, injector 2% (the logbook cannot see them, as the detectability study predicted). With the 3 extra sensors these three reach 100%.

**Early warning vs ordinary gauge alarms** (51 test episodes that reach Critical; alarm = 3 readings in a row; gauge alarm = reading outside the ship's normal range):

| System | Warned before Critical | Warned at least a day (24 readings) ahead | Median lead (readings) | Healthy episodes with a false alarm |
|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 33% | 25% | 15 | 13% (2 of 15) |
| AI, logbook gauges | 73% | 63% | 51 | 13% (2 of 15) |
| AI, logbook + 3 extra sensors | 98% | 88% | 52 | 13% (2 of 15) |

Gauge alarms fire, by definition, only when a reading leaves its normal range, which is where Critical starts; the AI recognises the developing fault earlier, with the same false-alarm rate. Only 15 healthy episodes are in the test set, so false-alarm rates cannot be compared more finely (the second machine gave 1 of 15 for the logbook AI).

**Sim-to-real check: the model on the REAL ARC Gloria logbook (never seen in training).** Laptop run: 86% of readings Normal, 12% Warning, 3% High or Critical (second machine: 88 / 10 / 1).

- **Flags cluster in August.** Longest High/Critical stretches: starboard 10 Aug 2021 (charge-air cooler), port 12–13 Aug 2021 (oil cooler), port 30–31 Aug 2025 (charge-air cooler). In August the logged charge air and oil run hotter than at the start of each record (for example starboard 2021: charge air 88.5 °C vs 82.6 °C in January; 2025: 80–81 °C in July to 88–89 °C in August on BOTH generators, back to 82–83 °C in September). The same pattern in two different years and on both units points to the hot season (engine-room or cooling-water temperature), not to fouled coolers. The twin has no seawater or engine-room temperature input; that is the next improvement.
- **Starboard 2025 oil pressure.** The laptop model flags 5–15 Aug 2025 on starboard as lube-oil pressure loss (the second machine's model flags 6 Aug, also oil pressure). In the logbook, starboard 2025 oil pressure drops from about 60 to 40–42 psi (the ARC minimum is 40) in several stretches: 1–2 Jul, 22 Jul, 2 Aug, 5 Aug 09:00–15:00, 21 Aug 09:00–14:00; 26 readings at or below 42 psi, against at most 3 in any other unit-year. The port generator read 61–62 psi at the same time. A real recurring symptom on one unit; the cause (real pressure loss, the gauge, or how it was read) cannot be known from the data. This is the case for the platform's technician check.
- **Flags depend on the model build.** Two machines (different scikit-learn versions) agree on the overall picture (86–88% Normal, August and starboard-2025 oil pressure) but not on every flagged stretch. Flags on real data are therefore leads for a technician, not diagnoses.
- The level shift on starboard between 2021 and 2023 (exhaust +45 °C vs the twin, oil pressure 72 → 60 psi) is not flagged: the features treat a constant level as a gauge offset.

**Limitations to state in the thesis.** Trained on simulated faults only; real fault labels for this ship do not exist. Classes are fixed severity bands, so Warning is hard to separate from Normal. Readings-to-Critical error is large (about 2 days) because fault speed varies a lot between episodes. The real-data check can show the model is quiet on healthy machines and reacts to real symptoms, but cannot measure accuracy on real faults.

## Web platform (first version done)

Code: `webapp/` (Flask, SQLite), `scripts/11_setup_platform.py` (create or reset the demo), `scripts/12_run_platform.py` (start it at http://127.0.0.1:5000). Database: `data/platform/gentwin.db` (not in Git).

**Roles.** Manager: fleet view, alerts, choosing a technician, technicians, logbook, technician reports, simulation control. Technician: own jobs, logbook, reporting findings. Passwords are hashed (Werkzeug); every form carries a CSRF token.

**Demo fleet (six Caterpillar 3406C sets).** ARC-P and ARC-S: the REAL ARC Gloria logbook, July–September 2025, replayed hour by hour. GEN-03 to GEN-06: simulated by the twin at four made-up sites (hospital Islamabad, textile mill Faisalabad, data centre Lahore with the 3 extra sensors, telecom site Rawalpindi); cooling-water pump, oil cooler and air filter faults develop on the first three, the fourth stays healthy. The demo clock starts 1 July 2025, the setup loads the first week, and the manager advances it (1 hour to 7 days). Any of the 10 faults can be started on a twin generator from the Simulation page, which also shows the hidden truth (never given to the AI) so the panel can check the AI.

**AI in the platform.** Every new reading goes through the models of `scripts/09_train_models.py` (logbook models, or logbook + 3 models for generators with the extra sensors), with the same physics-informed features. Shown status = the least severe of the last 3 readings (one odd reading does not change the panel). An alert opens after 3 High or Critical readings in a row, the same rule as the evaluation. The generator page explains the call: class probabilities, suggested fault, time to Critical, the gauges that moved most since the start of the record (in units of normal reading scatter), the readings against the healthy twin, a checklist for the technician, and sensor advice from the detectability study.

**Technician recommendation.** Score out of 100: skill for the suggested fault 40, availability 20, workload (open jobs) 15, distance (haversine, 0 at 300 km) 15, experience 10. Technicians more than 1,000 km away are listed last. The score breakdown is shown and stored with the work order.

**Closed loop.** The technician reports: the AI was right / a different fault / no fault, plus the action and notes. This closes the alert and the job, is stored as a label (Reports page; CSV download with the readings from 48 h before the alert to the report), and, if ticked, resets the generator's AI baseline. On a twin generator the repair removes the simulated fault only if the technician repaired the fault that was really there.

**Demo check (18 Oct 2026).** From the first week: GEN-04 (oil cooler) alert 12 Jul 23:00, GEN-03 (cooling-water pump) 13 Jul 03:00, GEN-05 (air filter, extra sensors) 13 Jul 09:00, each about 3–4 days before the twin's Critical point, with the right suggested fault. Recommended technicians: Ali Raza (cooling, Islamabad), Bilal Ahmed (air and turbo, Lahore), Hamza Khan (lubrication, Faisalabad). After Ali's repair report, GEN-03 returned to Normal. The healthy GEN-06 shows Warning at times but no alert, matching the weak Warning class.

**Limitations.** Local demo server (Flask development server), one engine model, and a demo clock instead of live sensors. Readings come from the replayed logbook, the twin, typed entries or CSV upload. Retraining with the technician labels is not automated yet.

## Reproducibility check on a second PC (17 Nov 2026)

Python 3.12.10, numpy 2.5.5, pandas 3.1.1, scikit-learn 1.4.2 (the version the saved models were made with; 1.9.1
cannot load them, so `requirements.txt` now pins 1.4.2). Scripts 00–10 were re-run from the raw data: every CSV
and parameter file of Modules 1–4, the fault library and the v2 AI results came out identical to the laptop run
(only line endings and PNG bytes differ). The platform was tested end to end (30 automated checks: login, every page,
clock advance, alerts, technician assignment, technician report, repair, logbook validation).

Found and fixed: (1) the early-warning count in `09_train_models.py` counted an alarm that came BEFORE the fault
started as an early warning (3 of 51 logbook-AI episodes in v2), see v3 below; (2) platform pages crashed (error 500)
on a malformed number in a form, query or uploaded CSV; (3) a comment in `twin/faults.py` gave the boost share as
"about a quarter" while the fitted value is 0.14. Also: the v2 demo opened an early alert on GEN-04 on 7 Jul 11:00
suggesting "Air filter" (true fault: oil cooler, still at Warning-level severity); the "12 Jul 23:00" in the Web
platform section was out of date.

## AI models v3: honest early warning, more healthy episodes, alarm rule chosen on validation (done)

Code: `scripts/08_generate_dataset.py`, `scripts/09_train_models.py`, `webapp/ai.py`. Results:
`data/processed/ml_results.csv`, `ml_early_warning.csv`, `ml_alarm_rule.csv` (the whole validation grid).

**Changes.**
1. **Early warning counted honestly.** Only an alarm after the fault started counts as a warning. An alarm before
   it is a false alarm (reported separately), like an alarm on a healthy episode.
2. **More healthy episodes.** 140 extra healthy episodes (own random stream, seed 2027) appended to the 460 of
   dataset v2, which stay byte-for-byte the same: 600 episodes, 180,000 readings, 200 healthy. The v2 episodes keep
   their v2 train/test split; the extra ones get their own 25% test split. The test set now has 50 healthy
   episodes instead of 15, so a false-alarm rate is measured on 50 machines.
3. **Alarm rule chosen on a validation set**, never on the test set. Validation = 25% of the training episodes
   (118 episodes). Grid: chance of High + Critical >= 0.6 / 0.7 / 0.8 / 0.9 or the original "top class High or
   Critical", for 3 / 4 / 6 / 8 / 12 readings in a row. Rule fixed before looking at the test set: fewest episodes
   with a false alarm, while warning a day ahead at most 5 points less often than the original rule.
   Chosen: logbook gauges **chance >= 0.8, 3 readings in a row**; with the 3 extra sensors **chance >= 0.6, 6 readings
   in a row**. The rule is stored with the health model and the platform uses it.

**Test results** (150 test episodes: 50 healthy, 100 faulty, 51 of them reach Critical).

| Task | Logbook gauges only | Logbook + 3 extra sensors |
|---|---|---|
| Health class, balanced accuracy | 0.62 | 0.81 |
| Critical recall | 0.63 | 0.89 |
| Normal recall | 0.85 (v2: 0.75) | 0.93 (v2: 0.85) |
| Warning recall | 0.41 (v2: 0.52) | 0.54 (v2: 0.61) |
| Fault type (from High onwards), balanced accuracy | 0.65 (v2: 0.67) | 0.95 |
| Readings left until Critical, mean error (median baseline 64.7) | 55.4 | 47.6 |

The extra healthy data makes the model call Normal more often: fewer false Warnings, but also fewer early Warnings,
and the faults the logbook cannot see (air filter 2%, injector 0%, turbocharger 6%) are now mostly called "no fault"
instead of a wrong fault. The time-to-Critical model is trained on faulty rows only, so it did not change.

| System (test episodes) | Warned before Critical (of 51) | At least a day ahead | Median lead (readings) | Healthy episodes with a false alarm (of 50) | Alarm before the fault started (of 100) |
|---|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 33% (17) | 25% (13) | 15 | 4 | 4 |
| AI, logbook, original rule | 75% (38) | 69% (35) | 51 | 5 | 4 |
| **AI, logbook, tuned rule** | **67% (34)** | **59% (30)** | 42 | **0** | **1** |
| AI, logbook + 3, original rule | 100% (51) | 94% (48) | 51 | 1 | 0 |
| **AI, logbook + 3, tuned rule** | **98% (50)** | **86% (44)** | 41 | **0** | **0** |

**What this means.** The tuned rule removes almost all false alarms (logbook AI: 9 false alarms in 150 test
episodes down to 1) but warns later and a little less often (a day ahead 69% down to 59%). On validation the drop was
3 points; on the test set it is 10 points, so the validation set (8 episodes per fault) is too small to predict
the trade-off exactly. This is a trade-off to state, not a free gain. Against gauge alarms, the tuned logbook AI
warns a day ahead more than twice as often (59% vs 25%) with fewer false alarms in this test (1 vs 8 episodes);
these are small counts, so say "fewer in this test", not a general rate.

**Real ARC Gloria logbook (v3 models).** 85% Normal, 12% Warning, 3% High or Critical. Alarms over all 8,845 real
readings: 20 with the original rule, 7 with the tuned rule, still in August (hot season) and on starboard 2025
(oil-pressure suggestions 12 Aug and 21 Aug). Of the 26 starboard 2025 readings at or below 42 psi oil pressure, the
model calls 4 High and 22 Normal, and suggests oil-pressure loss for 16 of them: still a lead for a technician,
not a diagnosis.

**Platform demo check (v3, tuned rule).** From the first week: GEN-03 (cooling-water pump) alert 13 Jul 05:00,
GEN-04 (oil cooler) 13 Jul 07:00, GEN-05 (air filter, extra sensors) 13 Jul 12:00, each with the right suggested
fault and 3–4 days before the twin's Critical point; no early alert on GEN-04 any more. Ali Raza is recommended for
GEN-03; after his repair report GEN-03 returns to Normal.

## Dataset v4: three times more episodes (done, 19 Nov 2026)

Code: `scripts/08_generate_dataset.py` (v4 batch), `scripts/09_train_models.py` (split of the v4 batch).

**Change.** 1,300 more episodes from a third random stream (seed 2028): 110 more per fault and 200 more healthy,
appended after the 600 episodes of v3, which stay exactly the same. Total **1,900 episodes, 570,000 readings**:
150 per fault, 400 healthy. The v4 episodes get their own 25% test split (seed 3); the v2 and v3 episodes keep
their split. The validation split (seed 2, 25% of the training episodes) is drawn again over the larger training
set. Train 1,420 episodes (426,000 readings, of which 355 validation episodes), test 480 episodes (144,000
readings: 100 healthy, 380 faulty, 181 reach Critical). `09_train_models.py` took 12 minutes on the office PC.

**Why.** More training data, and above all a test set more than three times larger (181 instead of 51 episodes that
reach Critical, 100 instead of 50 healthy), so every rate below is measured more reliably.

**Alarm rule chosen on validation (v4).** Logbook gauges: chance of High or Critical >= **0.7**, 3 readings in a row.
With the 3 extra sensors the original rule already had no false alarms on validation, so it stays:
top class High or Critical, 3 readings in a row.

**Test results v4** (v3 in brackets).

| Task | Logbook gauges only | Logbook + 3 extra sensors |
|---|---|---|
| Health class, balanced accuracy | 0.64 (0.62) | 0.82 (0.81) |
| Critical recall | 0.66 (0.63) | 0.92 (0.89) |
| Normal / Warning recall | 0.80 / 0.49 (0.85 / 0.41) | 0.89 / 0.60 (0.93 / 0.54) |
| Fault type (from High onwards), balanced accuracy | 0.71 (0.65) | 0.97 (0.95) |
| Readings left until Critical, mean error (median baseline 64.5) | 52.1 (55.4) | 41.8 (47.6) |

Fault type with logbook gauges: oil cooler now 82% (v3 38%); air filter 3%, injector 8%, turbocharger 15% stay low
(the logbook cannot see them). With the 3 extra sensors all faults 85–100%.

| System (test episodes) | Warned before Critical (of 181) | At least a day ahead | Median lead (readings) | Healthy with a false alarm (of 100) | Alarm before the fault started (of 380) |
|---|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 30% (55) | 22% (40) | 2 | 7 | 22 |
| AI, logbook, original rule | 76% (138) | 71% (129) | 52 | 10 | 38 |
| **AI, logbook, tuned rule** | **70% (127)** | **65% (117)** | 49 | **2** | **8** |
| **AI, logbook + 3** (rule unchanged) | **99% (179)** | **94% (170)** | 50 | **0** | **1** |

The tuned rule again trades a few points of early warning (71% → 65% a day ahead) for far fewer false alarms
(48 → 10 episodes with a false alarm, of 480). On validation the trade was 69% → 64%, close to the test, so with
the larger dataset the validation set now predicts the test well (in v3 it did not).

**Real ARC Gloria logbook (v4 models).** 81% Normal, 14% Warning, 5% High or Critical (v3: 85 / 12 / 3). Alarms over
the 8,845 real readings: 43 with the original rule, **17 with the tuned rule** (v3: 20 and 7). The model trained on
more data is MORE sensitive on the real logbook. Longest stretches: starboard 2025, 5–16 Aug, suggested lube-oil
pressure loss (the real 40–42 psi drops; of those 26 readings, 9 High, 2 Warning, 15 Normal); port 2025 30 Aug
(charge-air cooler, hot season); port 2021 10–11 Jun (no fault suggested). Better test numbers on twin data do not
by themselves mean better behaviour on real data; the real logbook has no fault labels, so this cannot be scored.
State it as an open point.

**Platform demo check (v4).** GEN-04 (oil cooler) alert 12 Jul 22:00, GEN-03 (cooling-water pump) 13 Jul 03:00,
GEN-05 (air filter, extra sensors) 13 Jul 04:00, each with the right suggested fault, about 3–4 days before the twin's
Critical point. GEN-04 has a few single High readings on 3 and 6–7 Jul (suggesting turbocharger), but the tuned rule
does not open an alert for them. 30 automated platform checks pass.

## Model comparison: 8 models for the health class (done, 19 Nov 2026)

Code: `scripts/09b_compare_models.py` (comparison), `scripts/09c_run_overnight.py` + `RUN_MODEL_COMPARISON.bat`
(unattended run with checkpoints). Results: `docs/model_comparison.md` (report and why the winner won),
`data/processed/ml_model_comparison.csv`, `ml_model_comparison_trials.csv` (all 480 setting × fold results),
`ml_model_comparison_log.txt`, `docs/figures/ml_model_comparison.png`. Library versions: `requirements-lock.txt`.

**Method (fixed before the run).** Dataset v4, same features and train/test split as `09_train_models.py`. Eight
models: Logistic Regression, Random Forest, Extra Trees, HistGradientBoosting, LightGBM, XGBoost, MLP, 1D-CNN (PyTorch,
last 24 readings), all class-balanced. Each got 6 random settings, scored with 5-fold GroupKFold by episode on the
training episodes only (fitted on every 3rd reading inside cross-validation, scored on all readings). Winner = best mean
balanced accuracy; models within 0.01 are a tie, broken by Critical recall, then healthy false alarms, then speed.
Test episodes used once. Run on the office PC: 14:54–21:28, stopped once and resumed from checkpoints.

| Model | CV balanced acc, logbook | Test, logbook | CV balanced acc, +3 | Test, +3 |
|---|---|---|---|---|
| **XGBoost** (winner, logbook) | 0.657 ± 0.006 | 0.652 | 0.836 ± 0.006 | 0.836 |
| **Random Forest** (winner, +3) | 0.655 ± 0.005 | 0.649 | 0.835 ± 0.005 | 0.833 |
| LightGBM | 0.652 ± 0.008 | 0.650 | 0.832 ± 0.008 | 0.834 |
| Extra Trees | 0.652 ± 0.009 | 0.644 | 0.828 ± 0.004 | 0.822 |
| HistGradientBoosting (platform model) | 0.646 ± 0.008 | 0.646 | 0.828 ± 0.008 | 0.831 |
| 1D-CNN | 0.620 ± 0.008 | 0.619 | 0.804 ± 0.008 | 0.798 |
| MLP | 0.596 ± 0.009 | 0.604 | 0.792 ± 0.004 | 0.804 |
| Logistic Regression | 0.509 ± 0.014 | 0.496 | 0.699 ± 0.009 | 0.697 |

**Why these winners.** Logbook: XGBoost has the best cross-validation balanced accuracy; Random Forest, LightGBM and
Extra Trees tie with it (within 0.01) and XGBoost has the highest Critical recall of the four (0.726). It trains in
1.4 min, predicts in 11.5 ms per 1,000 readings, the file is 1.9 MB. Test: Critical recall 0.703; early warning with
its validation-chosen alarm rule 75% before Critical, 70% a day ahead, 2% healthy false alarms (gauge alarms 30%, 22%,
7%). +3 sensors: five models tie; Random Forest has the highest Critical recall (0.949) and wins by the fixed rule,
although XGBoost is 0.001 higher in balanced accuracy and far lighter (3.1 vs 35.6 min training; the Random Forest
file is 100 MB).

**Findings.** (1) Among tree ensembles the model family hardly matters (top five within 0.011 / 0.008). (2) The neural
networks are clearly lower (gap 0.04–0.06, several times the fold spread of about 0.008); the CNN also has more healthy
false alarms (28% vs 9% for XGBoost, logbook). (3) The sensors matter far more than the model: +3 sensors add about
0.18 for every model. (4) The platform keeps the `09_train_models.py` models; the winners are saved as
`models/health_*_best.joblib` and are not used until the student decides to switch.

**Detailed test metrics** (`scripts/09d_model_metrics.py`, from the saved models, nothing retrained;
`docs/model_metrics_detailed.md`, `data/processed/ml_model_metrics_detailed.csv`, `ml_model_confusion_matrices.csv`,
`ml_model_critical_by_fault.csv`, `docs/figures/ml_confusion_all_*.png`). Test: 144,000 readings (Normal 68,539,
Warning 47,191, High 17,217, Critical 11,053). XGBoost, logbook: accuracy 0.683, balanced accuracy 0.652, macro
precision / recall / F1 0.711 / 0.652 / 0.663; recall Normal 0.91, Warning 0.37, High 0.62, Critical 0.70; precision
Critical 0.72. Warning is the weak class: 55% of true Warning readings are called Normal. All 1,729 true Critical
readings it calls Normal are air-filter (746), injector (723) or turbocharger (260) faults, the three the logbook
cannot see; every other fault is caught at Critical 99–100%. XGBoost, +3 sensors: accuracy 0.811, balanced 0.836;
recall 0.94 / 0.56 / 0.91 / 0.93; no true Critical reading is called Normal.

## Platform switched to XGBoost (done, 20 Nov 2026)

Code: `twin/ml.py` (XGBoost with text labels and balanced class weights, the settings chosen in the comparison),
`scripts/09_train_models.py` (health and fault models now XGBoost; the readings-to-Critical regressor stays
HistGradientBoosting, it was not part of the comparison). `requirements.txt` adds xgboost 3.4.1. The previous
HistGradientBoosting models are kept in `models/backup_hgb_v4/`. Settings (best of 6 in the comparison): logbook
300 trees, depth 4, learning rate 0.03; +3 sensors 500 trees, depth 6, learning rate 0.03; both subsample 0.8,
column sample 0.7. For +3 sensors Random Forest won the comparison's tie-break; XGBoost was inside the tie (0.001
higher balanced accuracy) and is about 10 times faster to train, so the student chose XGBoost for both sensor sets.
`09_train_models.py` took 28 minutes on the office PC. Its test results are identical to the XGBoost of the
comparison (`09d_model_metrics.py`, row "Platform model (09)").

**Test results, XGBoost (HistGradientBoosting v4 in brackets).**

| Task | Logbook gauges only | Logbook + 3 extra sensors |
|---|---|---|
| Health class, balanced accuracy | 0.652 (0.638) | 0.836 (0.824) |
| Accuracy (all readings) | 0.683 | 0.811 |
| Macro precision / recall / F1 | 0.711 / 0.652 / 0.663 | 0.856 / 0.836 / 0.836 |
| Critical precision / recall | 0.722 / 0.703 (recall 0.661) | 0.955 / 0.934 (recall 0.917) |
| Fault type (from High onwards), balanced accuracy | 0.731 (0.711) | 0.976 (0.973) |
| Readings left until Critical, mean error (unchanged model) | 52.1 | 41.8 |

| System (test episodes) | Warned before Critical (of 181) | At least a day ahead | Median lead | Healthy with a false alarm (of 100) | Alarm before the fault started (of 380) |
|---|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 30% (55) | 22% (40) | 2 | 7 | 22 |
| XGBoost, logbook, original rule | 76% (138) | 73% (132) | 57 | 9 | 26 |
| **XGBoost, logbook, tuned rule** (chance >= 0.6, 3 in a row) | **75% (135)** | **70% (126)** | 56 | **2** | **7** |
| **XGBoost, + 3** (original rule kept) | **99% (179)** | **94% (170)** | 51 | **2** | **1** |

Against HistGradientBoosting v4 the tuned logbook AI warns earlier and more often (a day ahead 65% → 70%) with the
same healthy false alarms (2 of 100) and one fewer alarm before onset (8 → 7 of 380). With +3 sensors the warning
is the same (99% / 94%) but healthy false alarms rise from 0 to 2 of 100.

**Real ARC Gloria logbook (XGBoost).** 75% Normal, 20% Warning, 5% High or Critical (HistGradientBoosting v4: 81 / 14 / 5).
Alarms over the 8,845 real readings: 41 with the original rule, **15 with the tuned rule** (v4: 43 and 17). XGBoost
calls more real readings Warning but raises slightly fewer alarms. The longest stretch is again starboard 2025
(21–23 Jul, suggested lube-oil pressure loss); of the 26 starboard 2025 readings at or below 42 psi, 9 are called High.
Without real fault labels this cannot be scored: flags remain leads for a technician.

**Platform demo check (XGBoost).** GEN-04 (oil cooler) alert 12 Jul 23:00, GEN-03 (cooling-water pump) 13 Jul 00:00,
GEN-05 (air filter, extra sensors) 13 Jul 03:00, each with the right suggested fault, about 3–4 days before the twin's
Critical point; no early alert on GEN-04. 30 automated platform checks pass.

## Full platform: team-mate's Next.js frontend + new backend + XGBoost (done, 29 Nov 2026)

Details: `docs/GenTwin_full_platform.md`. Code: `backend/` (Flask API, SQLite `data/platform/backend.db`),
`frontend/` (Next.js 16), `scripts/13_run_backend.py`, `scripts/14_export_frontend_catalog.py`, `START_GENTWIN.bat`.

The team-mate's frontend (manager and technician modules) ran on mock data in the browser with a random "model" and
placeholder fault classes. It is now connected to a backend that stores every record in SQLite and enforces the
workflow rules on the server (only managers assign; technicians act only on their own tasks and from the allowed
status). The AI side reuses the tested code of the first platform (`webapp/ai.py`, `webapp/sim.py`): every new
reading goes through the physics-residual features and the XGBoost models; when the validation-chosen alarm rule
fires, the backend creates a Fault, a DiagnosticRecord, a notification and a history entry. Completing a task with
"Fault rectified" closes the alert, resets the AI baseline and (twin units) removes the simulated fault only if it
was the one repaired; the technician's final diagnosis is stored as a label. The frontend now shows the 10 twin
faults and the logbook gauges, the Caterpillar 3406C, the demo clock, a gauge-vs-healthy-twin chart with the AI health
strip, and two new pages (AI Model with the trained model's metrics; Simulation).

**Checks (29 Nov 2026).** Backend test (22 checks) passed: after +7 days the AI opened exactly three faults — GEN-04 oil
cooler 12 Jul 23:00, GEN-03 cooling-water pump 13 Jul 00:00, GEN-05 air filter 13 Jul 03:00 (all High), the same as the
first platform; the full technician cycle ended with the fault resolved, a label stored and GEN-03 healthy again.
The same flow was run in the browser with both roles. TypeScript clean; ESLint 0 errors (the frontend as received had 3).
Fixed in the team-mate's code: the technician bell showed the manager's notifications; technicians over 1,000 km away
were recommended for a site (now not eligible); a menu effect flagged by the linter.

**QA pass (30 Nov 2026, gstack /qa-only, report `.gstack/qa-reports/`).** 8 of 8 checks passed (login, all 17 manager
and 8 technician pages without console errors, map after navigation, form validation, technician blocked from manager
pages and actions, 375 px phone width). Two medium issues fixed: (1) diagnostics and history are now sent newest first
(`backend/store.py`); (2) an "AI health changed" record now carries the time of the reading from which the AI's steady
health held (`health_since` in `backend/mlbridge.py`), not the time of the latest reading. On a copy of the demo
database the GEN-03 High record moves from 15 Jul 00:00 to 13 Jul 00:00 (its alarm time) and GEN-04 from 15 Jul 00:00
to 12 Jul 22:00 (alarm 12 Jul 23:00). Records made before the fix keep their old time until the demo is reset.
Four low issues remain open (sidebar hides Reports/Settings at 720 px height; GEN-05 "Last diagnostic" empty after
repair; "Record" column says Running instead of Active; forgot-password and notification settings are placeholders).

## Next

Retrain with technician labels; give the twin a sea-water / engine-room temperature input; thesis write-up and defense demo script.
