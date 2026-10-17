"""Faults stage, part 1: set up the sensor layer and check the fault library before making the dataset.

Data  : data/processed/arc_gloria_generators_clean.csv, data/processed/aalto_af60_fault_signature.csv
Checks: 1) The fault simulator with no fault gives exactly the healthy twin (Modules 1-4)
        2) Remaining logbook signals (charge air, oil and fuel pressure, battery): tuned on port 2021
        3) Sensor layer: reading noise, gauge steps and gauge offsets measured from the logbook
        4) Air filter clogging vs the real Aalto engine (same restriction, same load fraction)
        5) Detectability: which faults the ARC Gloria gauges can see, and how early
        6) Do synthetic healthy readings look like the real logbook?
Output: twin/params/sensor_params.json
        data/processed/fault_detectability.csv
        docs/figures/faults_detectability.png

Run from the project folder:
    python scripts/07_faults_check.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import (EXTRA_NOISE, EXTRA_SENSORS, FAULTS, SENSORS, SENSOR_PARAMS_FILE,  # noqa: E402
                         DEFAULT_SENSOR_PARAMS, read_gauges, simulate_true)
from twin.simulate import simulate  # noqa: E402
from twin.temperatures import TempParams  # noqa: E402

rmse = lambda e: float(np.sqrt(np.nanmean(np.square(e))))
SHORT = {"Exhaust_Temp": "Exhaust", "Water_Temp": "Coolant", "Oil_Temp": "Oil", "Air_Temp": "Charge air",
         "Oil_Pressure": "Oil press.", "Fuel_Pressure": "Fuel press.", "Battery_Voltage": "Battery",
         "Amperage": "Current", "Frequency": "Frequency", "RPM": "RPM",
         "Fuel_Rate": "+Fuel flow", "Exhaust_TC": "+Exhaust TC", "Boost_Pressure": "+Boost"}


def check_healthy():
    print("CHECK 1  No fault = the healthy twin")
    kw = np.array([60.0, 110.0, 160.0])
    a, b = simulate_true(kw), simulate(kw)
    diff = max(float(np.max(np.abs(a[s] - b[s]))) for s in ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Amperage", "Frequency"])
    print(f"  Largest difference from Modules 1-4: {diff:.3f} (should be ~0)\n")


def tune_aux(d):
    print("CHECK 2  Remaining logbook signals, tuned on port 2021, tested on port 2023-2025")
    t, v = d[d.split == "tune"].dropna(subset=["Air_Temp"]), d[d.split == "validate_same_unit"].dropna(subset=["Air_Temp"])
    sp = dict(DEFAULT_SENSOR_PARAMS)
    sp["air_temp"] = [float(x) for x in np.polyfit(t.kW, t.Air_Temp, 1)[::-1]]
    sp["oil_pressure"] = float(t.Oil_Pressure.mean())
    sp["fuel_pressure"] = [float(x) for x in np.polyfit(t.kW, t.Fuel_Pressure, 1)[::-1]]
    sp["battery_v"] = float(t.Battery_Voltage.mean())
    print(f"  Charge air  = {sp['air_temp'][0]:.1f} + {sp['air_temp'][1]:.3f} x kW  (C)")
    print(f"  Oil press.  = {sp['oil_pressure']:.1f} psi (no clear link to load or oil temperature in the logbook)")
    print(f"  Fuel press. = {sp['fuel_pressure'][0]:.1f} {sp['fuel_pressure'][1]:+.3f} x kW  (psi)")
    print(f"  Battery     = {sp['battery_v']:.1f} V (charging voltage)")
    tw = simulate_true(v.kW.to_numpy(), sensor_params=sp)
    rows = []
    for s in ["Air_Temp", "Oil_Pressure", "Fuel_Pressure", "Battery_Voltage"]:
        best = np.polyval(np.polyfit(v.kW, v[s], 1), v.kW)
        rows.append({"signal": SHORT[s], "twin_RMSE": rmse(v[s] - tw[s]), "bias": float(np.mean(v[s] - tw[s])),
                     "best_line_on_test_RMSE": rmse(v[s] - best)})
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("  These signals barely depend on load; most of the error is a level shift between years (bias).\n")
    return sp


def noise_model(d, sp):
    print("CHECK 3  Sensor layer measured from the logbook")
    t = d[d.split == "tune"]
    tw = simulate_true(t.kW.to_numpy(), sensor_params=sp)
    noise = {}
    for s in SENSORS:
        r = (t[s] - tw[s]).dropna()
        noise[s] = float(np.sqrt(max(r.var() - sp["step"][s] ** 2 / 12, 0.0)))   # remove the rounding part
    offsets, slopes = {}, []
    tw_all = simulate_true(d.kW.to_numpy(), sensor_params=sp)
    res = pd.DataFrame({s: d[s].to_numpy() - tw_all[s] for s in SENSORS})
    res["uy"] = d.unit + d.year.astype(str)
    means = res.groupby("uy")[SENSORS].mean()
    for s in SENSORS:
        offsets[s] = float(means[s].std())
    gas_t = simulate_true(d.kW.to_numpy(), sensor_params=sp)["true_exhaust_gas_c"]
    for (u, y), g in d.assign(gas=gas_t).groupby(["unit", "year"]):
        slopes.append(np.polyfit(g.gas, g.Exhaust_Temp, 1)[0])
    sp.update({"noise_sd": noise, "offset_sd": offsets,
               "gauge_exhaust_b_range": [float(min(slopes)), float(max(slopes))]})
    SENSOR_PARAMS_FILE.write_text(json.dumps(sp, indent=2))
    tab = pd.DataFrame({"reading noise (1 sd)": noise, "gauge step": sp["step"], "offset between unit-years (1 sd)": offsets})
    tab.index = [SHORT[s] for s in tab.index]
    print(tab.round(2).to_string())
    print(f"  Exhaust gauge sensitivity across the 8 unit-years: {min(slopes):.2f} to {max(slopes):.2f} "
          "(logged C per C of gas temperature); the dataset varies it in this range.")
    print("  saved twin/params/sensor_params.json\n")
    return sp


def check_aalto(sp):
    print("CHECK 4  Air filter clogging: twin vs the real Aalto engine (60% load, filter loss 0.163 -> 0.581 kPa)")
    a = pd.read_csv(ROOT / "data/processed/aalto_af60_fault_signature.csv").set_index("signal")
    kw = np.array([0.6 * 260.0] * 2)
    sev = np.array([0.163, 0.581]) / 6.0
    t = simulate_true(kw, {"AF": sev}, sensor_params=sp)
    d_air = 100 * (t["true_air_kg_s"][1] / t["true_air_kg_s"][0] - 1)
    d_gas = t["true_exhaust_gas_c"][1] - t["true_exhaust_gas_c"][0]
    load_drop = a.loc["Shaft Power", "delta_pct"]
    rows = [("Exhaust mass flow", f"{d_air:+.2f}%", f"{a.loc['Exh. Gas Mass Flow', 'delta_pct']:+.2f}% "
             f"(of which about {load_drop:+.1f}% is the test load drifting down)"),
            ("Exhaust gas temperature after turbine", f"{d_gas:+.1f} C", f"{a.loc['Exh.Gas Temp. Turbine Out', 'delta']:+.1f} C"),
            ("Exhaust temperature per kPa of filter loss", f"{d_gas / 0.418:+.1f} C/kPa",
             f"{a.loc['Exh.Gas Temp. Turbine Out', 'slope_per_kPa_filter_loss']:+.1f} C/kPa")]
    print(pd.DataFrame(rows, columns=["", "Twin (3406C)", "Aalto engine (measured)"]).to_string(index=False))
    print("  Same direction on both. Air flow: the twin's -0.4% matches Aalto once its load drift is removed.")
    print("  Exhaust temperature: the twin reacts about half as much per kPa as the Aalto engine (different engine).\n")


def detectability(sp):
    print("CHECK 5  Detectability at 110 kW: change in each gauge divided by its reading noise")
    kw = np.array([110.0])
    base = simulate_true(kw, sensor_params=sp)
    allg = SENSORS + EXTRA_SENSORS
    rows = []
    for code in FAULTS:
        for label, s in (("High starts (s=1/3)", 1 / 3), ("Critical starts (s=2/3)", 2 / 3)):
            targets = ["Exhaust_Temp", "Water_Temp", "Oil_Temp"] if code == "SENS" else ["Exhaust_Temp"]
            for tgt in targets:
                f = simulate_true(kw, {code: s}, sens_target=tgt, sensor_params=sp)
                row = {"fault": code if code != "SENS" else f"SENS-{SHORT[tgt]}", "stage": label}
                for g in allg:
                    sd = max(sp["noise_sd"][g], sp["step"][g] / np.sqrt(12)) if g in SENSORS else EXTRA_NOISE[g]
                    row[g] = float((f[g][0] - base[g][0]) / sd)
                rows.append(row)
    t = pd.DataFrame(rows)
    t.round(2).to_csv(ROOT / "data/processed/fault_detectability.csv", index=False)
    crit = t[t.stage.str.startswith("Critical")].set_index("fault")[allg]
    show = crit.copy()
    show.columns = [SHORT[c] for c in show.columns]
    print("  Critical onset (|value| >= 3 means one reading already stands out from noise):")
    print(show.round(1).to_string())
    seen = (crit[SENSORS].abs() >= 3).any(axis=1)
    seen_plus = (crit.abs() >= 3).any(axis=1)
    print("  (columns with + are sensors the ship does not log: fuel flow meter, exhaust thermocouple, boost pressure)")
    print(f"  Visible in one logbook reading at Critical onset: {', '.join(seen[seen].index)}")
    print(f"  Not visible with the logbook gauges: {', '.join(seen[~seen].index) or 'none'}")
    print(f"  ...of these, visible once the 3 extra sensors are added: {', '.join(seen_plus[seen_plus & ~seen].index) or 'none'}\n")
    return crit


def realism(d, sp):
    print("CHECK 6  Synthetic healthy readings vs the real logbook (port 2023-2025, same loads)")
    v = d[d.split == "validate_same_unit"]
    rng = np.random.default_rng(1)
    parts = []
    for y, g in v.groupby("year"):     # one random gauge offset per year, like the real logbook
        off = {s: rng.normal(0, sp["offset_sd"][s]) for s in SENSORS}
        b = rng.uniform(*sp["gauge_exhaust_b_range"])
        parts.append(pd.DataFrame(read_gauges(simulate_true(g.kW.to_numpy(), gauge_b=b, sensor_params=sp), rng, sp, off))[SENSORS])
    syn = pd.concat(parts)
    rows = []
    for s in ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Air_Temp", "Oil_Pressure", "Fuel_Pressure", "Amperage"]:
        r, q = v[s].dropna(), syn[s]
        rows.append({"signal": SHORT[s], "real mean": r.mean(), "synthetic mean": q.mean(), "real sd": r.std(),
                     "synthetic sd": q.std(), "real 5-95%": f"{r.quantile(.05):.0f}-{r.quantile(.95):.0f}",
                     "synthetic 5-95%": f"{q.quantile(.05):.0f}-{q.quantile(.95):.0f}"})
    print(pd.DataFrame(rows).round(1).to_string(index=False))
    print("  (one random draw of gauge offsets; the dataset uses a new draw for every episode)\n")


def plot(crit):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    cmap = LinearSegmentedColormap.from_list("seq", ["#f7f7f5", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
    v = np.clip(np.abs(crit.to_numpy()), 0, 20)
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    ax.imshow(v, cmap=cmap, vmin=0, vmax=20, aspect="auto")
    names = [f"{FAULTS[i.split('-')[0]][0]}" + (f" ({i.split('-')[1]})" if "-" in i else "") for i in crit.index]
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
    print("saved docs/figures/faults_detectability.png")


def main():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"])
    check_healthy()
    sp = tune_aux(d)
    sp = noise_model(d, sp)
    check_aalto(sp)
    crit = detectability(sp)
    realism(d, sp)
    plot(crit)


if __name__ == "__main__":
    main()
