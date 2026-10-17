"""Faults stage, part 1: calibrate and check the fault library before making the dataset.

Data  : data/processed/arc_gloria_generators_clean.csv   (ARC Gloria logbook)
        data/processed/arc_normal_ranges.csv            (ARC Gloria data dictionary: normal operating ranges)
        data/raw/aalto/                                 (Aalto fault experiments, all 15 files + Reference_Data.csv)
Steps : 1) No fault = the healthy twin
        2) Remaining logbook signals and the sensor layer (noise, gauge steps, offsets) from the logbook
        3) What each fault did to the real Aalto engine (load drift removed)
        4) Severity scales: where Critical starts, for each fault, and why
        5) Twin vs Aalto, fault by fault and load by load (L3 check)
        6) Detectability: which faults the ARC Gloria gauges can see
        7) Do synthetic healthy readings look like the real logbook?
Output: twin/params/sensor_params.json, twin/params/fault_params.json
        data/processed/aalto_fault_effects.csv, data/processed/fault_l3_check.csv, data/processed/fault_detectability.csv
        docs/figures/faults_vs_aalto.png, docs/figures/faults_detectability.png

Run from the project folder:
    python scripts/07_faults_check.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.engine import fuel_model  # noqa: E402
from twin.faults import (DEFAULT_FAULT_PARAMS, DEFAULT_SENSOR_PARAMS, EXTRA_NOISE, EXTRA_SENSORS, FAULT_PARAMS_FILE,  # noqa: E402
                         FAULTS, SENSOR_PARAMS_FILE, SENSORS, read_gauges, simulate_true)
from twin.heat import heat_split  # noqa: E402
from twin.simulate import simulate  # noqa: E402
from twin.temperatures import TempParams  # noqa: E402

AALTO = ROOT / "data/raw/aalto"
AALTO_RATED_KW, TWIN_RATED_KW, TYPICAL_KW = 257.0, 260.0, 110.0
rmse = lambda e: float(np.sqrt(np.nanmean(np.square(e))))
SHORT = {"Exhaust_Temp": "Exhaust", "Water_Temp": "Coolant", "Oil_Temp": "Oil", "Air_Temp": "Charge air",
         "Oil_Pressure": "Oil press.", "Fuel_Pressure": "Fuel press.", "Battery_Voltage": "Battery",
         "Amperage": "Current", "Frequency": "Frequency", "RPM": "RPM",
         "Fuel_Rate": "+Fuel flow", "Exhaust_TC": "+Exhaust TC", "Boost_Pressure": "+Boost"}
AALTO_SIG = {"fuel": "Fuel Flow", "boost": "Charge Air Press.", "t_out": "Exh.Gas Temp. Turbine Out",
             "ch_air": "Charge Air IC Air Temp. Out", "cw_out": "Cooling Water Temp. Engine Out I",
             "lo_out": "LO Temp. Engine Out", "mflow": "Exh. Gas Mass Flow", "eff": "Effective Efficiency",
             "dpf": "Compressor Filter Loss", "dpex": "Turbine Back Pressure", "lo_flow": "LO Cooling water flow"}
AALTO_FILES = {"AF": ("AF_Clogging/AF_Clogging_{}_Load.csv", [40, 60, 75, 85]),
               "CAC": ("AC_Fouling/AC_Fouling_{}_Load.csv", [40, 60, 75, 85]),
               "TC": ("Turbine_Degradation/Turbine_Degradation_{}_Load.csv", [40, 60, 85]),
               "COOL": ("Pump_Cavitation/CW_Pump_Cavitation_{}_Load.csv", [60, 85])}


# ---------------------------------------------------------------- 1, 2: healthy twin and sensor layer
def check_healthy():
    print("STEP 1  No fault = the healthy twin")
    kw = np.array([60.0, 110.0, 160.0])
    a, b = simulate_true(kw, fault_params=DEFAULT_FAULT_PARAMS), simulate(kw)
    diff = max(float(np.max(np.abs(a[s] - b[s]))) for s in ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Amperage", "Frequency"])
    print(f"  Largest difference from Modules 1-4: {diff:.3f} (should be ~0)\n")


def sensor_layer(d):
    print("STEP 2  Remaining logbook signals (tuned on port 2021) and the sensor layer")
    t = d[d.split == "tune"].dropna(subset=["Air_Temp"])
    sp = dict(DEFAULT_SENSOR_PARAMS)
    sp["air_temp"] = [float(x) for x in np.polyfit(t.kW, t.Air_Temp, 1)[::-1]]
    sp["oil_pressure"] = float(t.Oil_Pressure.mean())
    sp["fuel_pressure"] = [float(x) for x in np.polyfit(t.kW, t.Fuel_Pressure, 1)[::-1]]
    sp["battery_v"] = float(t.Battery_Voltage.mean())
    print(f"  Charge air {sp['air_temp'][0]:.1f} + {sp['air_temp'][1]:.3f} x kW C | oil pressure {sp['oil_pressure']:.1f} psi | "
          f"fuel pressure {sp['fuel_pressure'][0]:.1f} {sp['fuel_pressure'][1]:+.3f} x kW psi | battery {sp['battery_v']:.1f} V")
    fp = DEFAULT_FAULT_PARAMS
    tw = simulate_true(t.kW.to_numpy(), sensor_params=sp, fault_params=fp)
    noise = {s: float(np.sqrt(max((t[s] - tw[s]).dropna().var() - sp["step"][s] ** 2 / 12, 0.0))) for s in SENSORS}
    tw_all = simulate_true(d.kW.to_numpy(), sensor_params=sp, fault_params=fp)
    res = pd.DataFrame({s: d[s].to_numpy() - tw_all[s] for s in SENSORS})
    res["uy"] = (d.unit + d.year.astype(str)).to_numpy()
    offsets = {s: float(v) for s, v in res.groupby("uy")[SENSORS].mean().std().items()}
    slopes = [np.polyfit(g.gas, g.Exhaust_Temp, 1)[0]
              for _, g in d.assign(gas=tw_all["true_exhaust_gas_c"]).groupby(["unit", "year"])]
    sp.update({"noise_sd": noise, "offset_sd": offsets, "gauge_exhaust_b_range": [float(min(slopes)), float(max(slopes))]})
    SENSOR_PARAMS_FILE.write_text(json.dumps(sp, indent=2))
    tab = pd.DataFrame({"reading noise": noise, "gauge step": sp["step"], "offset between unit-years": offsets})
    tab.index = [SHORT[s] for s in tab.index]
    print(tab.round(2).T.to_string())
    print(f"  Exhaust gauge sensitivity across the 8 unit-years: {min(slopes):.2f} to {max(slopes):.2f}\n")
    return sp


# ---------------------------------------------------------------- 3: Aalto
def _read(path):
    return pd.read_csv(path, header=0, skiprows=[1, 2]).replace(999.0, np.nan)


def aalto_effects():
    print("STEP 3  What each fault did to the real Aalto engine (most severe 20% of each test vs before; load drift removed)")
    ref = _read(AALTO / "Reference_Data.csv")

    def ref_slope(col, p0):
        r = ref[(ref["Shaft Power"] - p0).abs() < 0.15 * p0][["Shaft Power", col]].dropna()
        return np.polyfit(r["Shaft Power"], r[col], 1)[0] if len(r) > 50 else 0.0

    rows = []
    for fault, (pattern, loads) in AALTO_FILES.items():
        for load in loads:
            d = _read(AALTO / pattern.format(load))
            pre, flt = d[d["Anomaly State"] == 0], d[d["Anomaly State"] == 1]
            sev = flt[flt.Time_rel >= flt.Time_rel.quantile(0.8)]
            p0, p1 = pre["Shaft Power"].median(), sev["Shaft Power"].median()
            r = {"fault": fault, "load_pct": load, "power_drift_pct": 100 * (p1 / p0 - 1)}
            for k, c in AALTO_SIG.items():
                a, b = pre[c].median(), sev[c].median()
                corr = ref_slope(c, p0) * (p1 - p0) if c in ref else 0.0
                r[k + "_before"] = a
                r["d_" + k] = b - a - corr
                r["pct_" + k] = 100 * (b - a - corr) / a if a else np.nan
            rows.append(r)
    t = pd.DataFrame(rows)
    t.round(3).to_csv(ROOT / "data/processed/aalto_fault_effects.csv", index=False)
    show = t[["fault", "load_pct", "d_dpf", "d_dpex", "d_ch_air", "pct_lo_flow", "pct_mflow", "pct_boost", "d_t_out", "pct_eff", "d_lo_out", "d_cw_out"]].copy()
    show.columns = ["fault", "load%", "filter loss Pa", "back press. Pa", "charge air C", "oil-cooler water flow %",
                    "exh. flow %", "boost %", "exhaust out C", "efficiency %", "oil out C", "coolant out C"]
    print(show.round(1).to_string(index=False))

    # injector files: anomalous only, compared with the reference at the same shaft power
    inj = []
    for name, f in (("1 hole plugged", "Injector_Nozzle/Clogged_Injector_Nozzle1_40_60_85_Load.csv"),
                    ("2 holes plugged", "Injector_Nozzle/Clogged_Injector_Nozzle2_LoadProgram.csv")):
        d = _read(AALTO / f)
        d["band"] = (d["Shaft Power"] / AALTO_RATED_KW * 100 / 5).round() * 5
        for band, g in d.groupby("band"):
            if len(g) < 300 or band < 55:      # below 55% load the fuel-meter readings are implausible (efficiency -40 to -60%)
                continue
            p0 = g["Shaft Power"].median()
            rr = ref[(ref["Shaft Power"] - p0).abs() < 0.025 * p0]
            inj.append({"nozzle": name, "load_pct": band,
                        "efficiency_pct": 100 * (g["Effective Efficiency"].median() / rr["Effective Efficiency"].median() - 1),
                        "exhaust_out_C": g["Exh.Gas Temp. Turbine Out"].median() - rr["Exh.Gas Temp. Turbine Out"].median(),
                        "cyl3_exhaust_C": g["No.3 Exh.Gas Temp."].median() - rr["No.3 Exh.Gas Temp."].median()})
    inj = pd.DataFrame(inj)
    odd = inj[inj.efficiency_pct < -15]
    inj = inj[inj.efficiency_pct >= -15]
    print("  Injector nozzle (vs reference at the same power, 55-85% load):")
    print("  " + inj.round(1).to_string(index=False).replace("\n", "\n  "))
    for _, r in odd.iterrows():
        print(f"  ({r.nozzle} at {r.load_pct:.0f}% left out: efficiency {r.efficiency_pct:.0f}% is not believable, same fuel-meter problem as below 55%)")
    print(f"  The plugged injector shows mainly as one cold cylinder (cylinder 3 exhaust {-inj.cyl3_exhaust_C.max():.0f}-"
          f"{-inj.cyl3_exhaust_C.min():.0f} C colder); the stack")
    print("  temperature barely changes. Neither ARC Gloria nor the twin has per-cylinder exhaust readings.\n")
    return t, inj


# ---------------------------------------------------------------- 4: severity scales
def severity_scales(sp, aalto):
    print("STEP 4  Severity scales: where Critical starts (s = 2/3) and why")
    lim = pd.read_csv(ROOT / "data/processed/arc_normal_ranges.csv").set_index("variable")
    tp = TempParams.load()
    fp = dict(DEFAULT_FAULT_PARAMS)
    healthy = simulate_true(np.array([TYPICAL_KW]), sensor_params=sp, fault_params=fp)
    h = heat_split(np.array([TYPICAL_KW]))
    oil_heat = float(h["friction_kw"][0] + tp.oil_piston_share * (h["coolant_kw"][0] - h["friction_kw"][0]))
    q_water = float(h["coolant_kw"][0] + h["aftercooler_kw"][0])
    val = {s: float(healthy[s][0]) for s in SENSORS}
    k = 1.5    # value at s = 1 is 1.5 x the change at s = 2/3

    fp["af_restriction_kpa_max"] = 5.0 * k
    fp["tc_backpressure_kpa_max"] = 6.7 * k
    fp["cac_charge_rise_c_max"] = 25.0
    fp["inj_eff_loss_max"] = 0.08
    fp["cool_flow_loss_at_critical"] = 1 - tp.thermostat_gain_c_per_kw * q_water / (lim.loc["Water_Temp", "normal_max"] - tp.thermostat_open_c)
    fp["oilc_resistance_rise_max"] = ((lim.loc["Oil_Temp", "normal_max"] - val["Water_Temp"]) / (tp.oil_cooler_c_per_kw * oil_heat) - 1) * k
    fp["oilp_drop_max"] = (1 - lim.loc["Oil_Pressure", "normal_min"] / val["Oil_Pressure"]) * k
    fp["fuelf_drop_max"] = (1 - lim.loc["Fuel_Pressure", "normal_min"] / val["Fuel_Pressure"]) * k
    fp["batt_drop_v_max"] = (val["Battery_Voltage"] - lim.loc["Battery_Voltage", "normal_min"]) * k
    fp["sens_drift_max"] = {"Exhaust_Temp": (lim.loc["Exhaust_Temp", "normal_max"] - val["Exhaust_Temp"]) * k,
                            "Water_Temp": (lim.loc["Water_Temp", "normal_max"] - val["Water_Temp"]) * k,
                            "Oil_Temp": (lim.loc["Oil_Temp", "normal_max"] - val["Oil_Temp"]) * k}

    # constants measured on the Aalto engine at 60% load (the other loads are kept for checking)
    a60 = aalto.set_index(["fault", "load_pct"])
    tc, cac = a60.loc[("TC", 60)], a60.loc[("CAC", 60)]
    fp["tc_air_loss_pct_per_kpa"] = float(-tc.pct_mflow / (tc.d_dpex / 1000))
    fp["cac_eff_loss_pct_per_c"] = float(-cac.pct_eff / cac.d_ch_air)
    kw60 = np.array([0.6 * TWIN_RATED_KW])
    base60 = simulate_true(kw60, sensor_params=sp, fault_params=fp)["Exhaust_TC"][0]

    def gap(c):
        p = dict(fp, tc_exhaust_heat_pct_per_kpa=c)
        s = (tc.d_dpex / 1000) / p["tc_backpressure_kpa_max"]
        return simulate_true(kw60, {"TC": s}, sensor_params=sp, fault_params=p)["Exhaust_TC"][0] - base60 - tc.d_t_out
    fp["tc_exhaust_heat_pct_per_kpa"] = float(brentq(gap, 0.0, 30.0))
    boost60 = simulate_true(kw60, sensor_params=sp, fault_params=fp)["Boost_Pressure"][0] - 101.3

    def boost_gap(share):
        p = dict(fp, cac_boost_share=share)
        f = simulate_true(kw60, {"CAC": cac.d_ch_air / p["cac_charge_rise_c_max"]}, sensor_params=sp, fault_params=p)
        return 100 * ((f["Boost_Pressure"][0] - 101.3) / boost60 - 1) - cac.pct_boost
    fp["cac_boost_share"] = float(brentq(boost_gap, 0.0, 1.0))
    FAULT_PARAMS_FILE.write_text(json.dumps(fp, indent=2))

    rows = [
        ("AF", f"filter restriction {fp['af_restriction_kpa_max'] * 2 / 3:.1f} kPa",
         "filter industry: max allowable restriction for diesels 5.0-7.5 kPa (FMC TSB 89-3)"),
        ("INJ", f"combustion efficiency -{100 * fp['inj_eff_loss_max'] * 2 / 3:.1f}%",
         "within the -3 to -10% measured with plugged nozzles on the Aalto engine (55-85% load)"),
        ("TC", f"exhaust back pressure {fp['tc_backpressure_kpa_max'] * 2 / 3:.1f} kPa",
         "Caterpillar 3406C sheets: maximum allowable exhaust back pressure 6.7 kPa"),
        ("CAC", f"charge air +{fp['cac_charge_rise_c_max'] * 2 / 3:.1f} C",
         "within the +10 to +19 C reached in the Aalto cooler-fouling tests"),
        ("COOL", f"coolant flow -{100 * fp['cool_flow_loss_at_critical']:.0f}%",
         f"coolant reaches {lim.loc['Water_Temp', 'normal_max']:.0f} C at 110 kW (top of ARC normal range)"),
        ("OILC", f"oil-cooler resistance +{100 * fp['oilc_resistance_rise_max'] * 2 / 3:.0f}%",
         f"oil reaches {lim.loc['Oil_Temp', 'normal_max']:.0f} C at 110 kW (top of ARC normal range)"),
        ("OILP", f"oil pressure -{100 * fp['oilp_drop_max'] * 2 / 3:.0f}%",
         f"oil pressure falls to {lim.loc['Oil_Pressure', 'normal_min']:.0f} psi (bottom of ARC normal range)"),
        ("FUELF", f"fuel pressure -{100 * fp['fuelf_drop_max'] * 2 / 3:.0f}%",
         f"fuel pressure falls to {lim.loc['Fuel_Pressure', 'normal_min']:.0f} psi (bottom of ARC normal range)"),
        ("BATT", f"battery -{fp['batt_drop_v_max'] * 2 / 3:.1f} V",
         f"battery falls to {lim.loc['Battery_Voltage', 'normal_min']:.0f} V (bottom of ARC normal range)"),
        ("SENS", "gauge reads at the edge of its normal range",
         f"exhaust {lim.loc['Exhaust_Temp', 'normal_max']:.0f} C, coolant {lim.loc['Water_Temp', 'normal_max']:.0f} C, "
         f"oil {lim.loc['Oil_Temp', 'normal_max']:.0f} C (ARC normal range)"),
    ]
    print(pd.DataFrame(rows, columns=["fault", "Critical starts at", "why"]).to_string(index=False))
    print(f"  Measured on the Aalto engine at 60% load: back pressure costs {fp['tc_air_loss_pct_per_kpa']:.2f}% air and "
          f"adds {fp['tc_exhaust_heat_pct_per_kpa']:.1f}% exhaust heat per kPa;")
    print(f"  a hotter charge air costs {fp['cac_eff_loss_pct_per_c']:.3f}% efficiency per C and raises boost by "
          f"{100 * fp['cac_boost_share']:.0f}% of the density make-up.  saved twin/params/fault_params.json\n")
    return fp


# ---------------------------------------------------------------- 5: twin vs Aalto
def check_vs_aalto(sp, fp, aalto, inj):
    print("STEP 5  Twin vs the real Aalto engine: same fault size, same load fraction (60% load was used for fitting)")
    rows = []
    for _, a in aalto.iterrows():
        kw = np.array([a.load_pct / 100 * TWIN_RATED_KW])
        base = simulate_true(kw, sensor_params=sp, fault_params=fp)
        if a.fault == "AF":
            dose, s = f"filter loss {a.d_dpf / 1000:.2f} kPa", (a.d_dpf / 1000) / fp["af_restriction_kpa_max"]
        elif a.fault == "TC":
            dose, s = f"back pressure {a.d_dpex / 1000:.2f} kPa", (a.d_dpex / 1000) / fp["tc_backpressure_kpa_max"]
        elif a.fault == "CAC":
            dose, s = f"charge air +{a.d_ch_air:.1f} C", a.d_ch_air / fp["cac_charge_rise_c_max"]
        else:
            loss = -a.pct_lo_flow / 100
            dose, s = f"cooler water flow -{100 * loss:.0f}%", np.log(1 - loss) / (1.5 * np.log(1 - fp["cool_flow_loss_at_critical"]))
        f = simulate_true(kw, {a.fault: s}, sensor_params=sp, fault_params=fp)
        boost_g = lambda x: x["Boost_Pressure"][0] - 101.3
        twin = {"air flow %": 100 * (f["true_air_kg_s"][0] / base["true_air_kg_s"][0] - 1),
                "boost %": 100 * (boost_g(f) / boost_g(base) - 1),
                "exhaust C": f["Exhaust_TC"][0] - base["Exhaust_TC"][0],
                "efficiency %": 100 * (f["true_efficiency"][0] / base["true_efficiency"][0] - 1),
                "oil C": f["Oil_Temp"][0] - base["Oil_Temp"][0], "coolant C": f["Water_Temp"][0] - base["Water_Temp"][0]}
        real = {"air flow %": a.pct_mflow, "boost %": a.pct_boost, "exhaust C": a.d_t_out, "efficiency %": a.pct_eff,
                "oil C": a.d_lo_out, "coolant C": a.d_cw_out}
        checks = {"AF": ["air flow %", "boost %", "exhaust C"], "TC": ["air flow %", "boost %", "exhaust C", "efficiency %"],
                  "CAC": ["exhaust C", "efficiency %", "boost %"], "COOL": ["oil C", "coolant C"]}[a.fault]
        for sig in checks:
            fitted = a.load_pct == 60 and (a.fault, sig) in {("TC", "exhaust C"), ("TC", "air flow %"), ("CAC", "efficiency %"),
                                                             ("CAC", "boost %")}
            rows.append({"fault": a.fault, "load_pct": a.load_pct, "dose": dose, "signal": sig, "aalto": real[sig], "twin": twin[sig],
                         "fitted": fitted})
    t = pd.DataFrame(rows)
    small = {"air flow %": 0.5, "boost %": 0.5, "exhaust C": 1.0, "efficiency %": 0.2, "oil C": 0.5, "coolant C": 0.5}
    t["aalto_clear"] = [abs(v) >= small[s] for v, s in zip(t.aalto, t.signal)]
    t["same_direction"] = np.sign(t.aalto) == np.sign(t.twin)
    t["twin_over_aalto"] = t.twin / t.aalto.where(t.aalto_clear)
    t.round(3).to_csv(ROOT / "data/processed/fault_l3_check.csv", index=False)
    show = t.copy()
    show["agree"] = np.where(~show.aalto_clear, "(Aalto ~0)", np.where(show.same_direction, "yes", "NO")) + np.where(show.fitted, " fitted", "")
    print(show[["fault", "load_pct", "dose", "signal", "aalto", "twin", "agree"]].round(2).to_string(index=False))
    test = t[t.aalto_clear & ~t.fitted]
    n_ok, n = int(test.same_direction.sum()), len(test)
    ratio = test.twin_over_aalto.abs()
    print(f"\n  Direction agrees in {n_ok} of {n} clear, non-fitted comparisons.")
    print(f"  Size (twin / Aalto): median {ratio.median():.2f}, middle half {ratio.quantile(.25):.2f}-{ratio.quantile(.75):.2f}"
          " (different engine: 3-cylinder, 350 rpm vs 6-cylinder, 1800 rpm)")
    print(f"  Injector: twin efficiency loss at Critical onset -{100 * fp['inj_eff_loss_max'] * 2 / 3:.1f}%; "
          f"Aalto plugged nozzles {inj.efficiency_pct.min():.1f} to {inj.efficiency_pct.max():.1f}%.")
    print("Checkpoint (direction agrees in at least 80% of clear comparisons):", "PASS" if n_ok >= 0.8 * n else "FAIL", "\n")
    return t


# ---------------------------------------------------------------- 6, 7: detectability and realism
def detectability(sp, fp):
    print("STEP 6  Detectability at 110 kW, Critical onset: change in each gauge / its reading noise")
    kw = np.array([TYPICAL_KW])
    base = simulate_true(kw, sensor_params=sp, fault_params=fp)
    allg = SENSORS + EXTRA_SENSORS
    rows = []
    for code in FAULTS:
        for tgt in (["Exhaust_Temp", "Water_Temp", "Oil_Temp"] if code == "SENS" else ["Exhaust_Temp"]):
            f = simulate_true(kw, {code: 2 / 3}, sens_target=tgt, sensor_params=sp, fault_params=fp)
            row = {"fault": code if code != "SENS" else f"SENS-{SHORT[tgt]}"}
            for g in allg:
                sd = max(sp["noise_sd"][g], sp["step"][g] / np.sqrt(12)) if g in SENSORS else EXTRA_NOISE[g]
                row[g] = float((f[g][0] - base[g][0]) / sd)
            rows.append(row)
    crit = pd.DataFrame(rows).set_index("fault")
    crit.round(2).to_csv(ROOT / "data/processed/fault_detectability.csv")
    show = crit.copy()
    show.columns = [SHORT[c] for c in show.columns]
    print(show.round(1).to_string())
    seen = (crit[SENSORS].abs() >= 3).any(axis=1)
    seen_plus = (crit.abs() >= 3).any(axis=1)
    print("  (+ = sensors the ship does not log: fuel flow meter, exhaust thermocouple, boost pressure)")
    print(f"  Visible in one logbook reading: {', '.join(seen[seen].index)}")
    print(f"  Not visible with the logbook gauges: {', '.join(seen[~seen].index) or 'none'}")
    print(f"  ...of these, visible with the 3 extra sensors: {', '.join(seen_plus[seen_plus & ~seen].index) or 'none'}\n")
    return crit


def realism(d, sp, fp):
    print("STEP 7  Synthetic healthy readings vs the real logbook (port 2023-2025, same loads)")
    v = d[d.split == "validate_same_unit"]
    rng = np.random.default_rng(1)
    parts = []
    for _, g in v.groupby("year"):
        off = {s: rng.normal(0, sp["offset_sd"][s]) for s in SENSORS}
        b = rng.uniform(*sp["gauge_exhaust_b_range"])
        tr = simulate_true(g.kW.to_numpy(), gauge_b=b, sensor_params=sp, fault_params=fp)
        parts.append(pd.DataFrame(read_gauges(tr, rng, sp, off))[SENSORS])
    syn = pd.concat(parts)
    rows = []
    for s in ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Air_Temp", "Oil_Pressure", "Fuel_Pressure", "Amperage"]:
        r, q = v[s].dropna(), syn[s]
        rows.append({"signal": SHORT[s], "real mean": r.mean(), "synthetic mean": q.mean(), "real sd": r.std(), "synthetic sd": q.std()})
    print(pd.DataFrame(rows).round(1).to_string(index=False))
    print("  (one random draw of gauge offsets; the dataset uses a new draw for every episode)\n")


# ---------------------------------------------------------------- figures
def plots(l3, crit):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})

    # twin vs Aalto
    panels = [("AF", "exhaust C", "Air filter clogging: exhaust (C)"), ("TC", "exhaust C", "Exhaust back pressure: exhaust (C)"),
              ("CAC", "exhaust C", "Charge-air cooler fouling: exhaust (C)"), ("COOL", "oil C", "Coolant pump trouble: oil (C)")]
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.4))
    for ax, (fault, sig, title) in zip(axes, panels):
        g = l3[(l3.fault == fault) & (l3.signal == sig)].sort_values("load_pct")
        x = np.arange(len(g))
        ax.set_axisbelow(True)
        ax.bar(x - 0.19, g.aalto, 0.34, color="#6b6a64", label="Aalto engine (measured)")
        ax.bar(x + 0.19, g.twin, 0.34, color="#eb6834", label="Twin")
        ax.set_xticks(x, [f"{int(v)}%" + ("*" if f else "") for v, f in zip(g.load_pct, g.fitted)])
        ax.set_title(title, loc="left", fontsize=9, color="#2b2a27")
        ax.axhline(0, color="#c9c8c2", lw=0.8)
        ax.grid(axis="y", color="#ecebe7", lw=0.6)
        for sp_ in ("top", "right"):
            ax.spines[sp_].set_visible(False)
    axes[0].set_ylabel("Change caused by the fault")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.text(0.99, 0.01, "load (* = used for fitting)", ha="right", fontsize=8, color="#6b6a64")
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(fig_dir / "faults_vs_aalto.png", dpi=200)
    plt.close(fig)

    # detectability heatmap
    cmap = LinearSegmentedColormap.from_list("seq", ["#f7f7f5", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
    v = np.clip(np.abs(crit.to_numpy()), 0, 20)
    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    ax.imshow(v, cmap=cmap, vmin=0, vmax=20, aspect="auto")
    names = [FAULTS[i.split("-")[0]][0] + (f" ({i.split('-')[1]})" if "-" in i else "") for i in crit.index]
    ax.set_yticks(range(len(names)), names, fontsize=8.5)
    ax.set_xticks(range(len(crit.columns)), [SHORT[c] for c in crit.columns], fontsize=8.5, rotation=30, ha="right")
    for i in range(v.shape[0]):
        for j in range(v.shape[1]):
            x = abs(crit.iat[i, j])
            if x >= 1:
                ax.text(j, i, f"{x:.0f}" if x < 100 else "99+", ha="center", va="center", fontsize=8,
                        color="white" if x >= 8 else "#2b2a27")
    n_log = len(SENSORS)
    ax.axvline(n_log - 0.5, color="#2b2a27", lw=1.5)
    ax.text((n_log - 1) / 2, -0.9, "Gauges in ARC Gloria's logbook", ha="center", fontsize=8.5, color="#52514e")
    ax.text(n_log + 1, -0.9, "Extra sensors", ha="center", fontsize=8.5, color="#52514e")
    ax.set_xticks(np.arange(-.5, v.shape[1]), minor=True)
    ax.set_yticks(np.arange(-.5, v.shape[0]), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)
    for sp_ in ax.spines.values():
        sp_.set_visible(False)
    ax.set_title("How strongly each gauge reacts when a fault turns Critical (110 kW)\n"
                 "number = change / reading noise;  3 or more stands out in a single reading", fontsize=9.5, loc="left",
                 color="#2b2a27", pad=22)
    fig.tight_layout()
    fig.savefig(fig_dir / "faults_detectability.png", dpi=200)
    print("saved docs/figures/faults_vs_aalto.png and docs/figures/faults_detectability.png")


def main():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"])
    check_healthy()
    sp = sensor_layer(d)
    aalto, inj = aalto_effects()
    fp = severity_scales(sp, aalto)
    l3 = check_vs_aalto(sp, fp, aalto, inj)
    crit = detectability(sp, fp)
    realism(d, sp, fp)
    plots(l3, crit)


if __name__ == "__main__":
    main()
