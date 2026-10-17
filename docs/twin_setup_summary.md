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

## Next: start building the twin

Module 1, engine fuel and power model: calibrate electrical efficiency vs load to LEHM1609 / LEHM1604 (`cat3406c_fuel_targets.csv`).
