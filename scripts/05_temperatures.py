"""Module 3: tune and validate the temperatures against the real ARC Gloria generators.

Data  : data/processed/arc_gloria_generators_clean.csv  (hourly logbook, 2021 and 2023-2025, two 3406C sets)
        data/processed/cat3406c_industrial_sheets.csv   (full-load exhaust temperatures at 1800 rpm)
Checks: 1) Exhaust gas temperature at full load against Caterpillar's 1800 rpm sheets (no ARC data used)
        2) Tune on port 2021 only: thermostat, oil cooler, exhaust gauge (6 numbers)
        3) Validate on port 2023-2025 (same generator, years never used): RMSE against the targets
        4) Transfer to the starboard generator (a different machine)
Output: twin/params/temperature_params.json, twin/params/unit_offsets.json
        data/processed/module3_validation.csv
        docs/figures/module3_temperatures.png

Run from the project folder:
    python scripts/05_temperatures.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin import gas  # noqa: E402
from twin.engine import fuel_model  # noqa: E402
from twin.heat import split_waste_heat  # noqa: E402
from twin.temperatures import TempParams, air_flow, engine_temperatures, exhaust_gas_temp  # noqa: E402

TARGET_RMSE = {"Exhaust_Temp": 18.0, "Water_Temp": 2.7, "Oil_Temp": 3.5}   # 2 x Mendoza et al. random-forest RMSE
LABEL = {"Exhaust_Temp": "Exhaust", "Water_Temp": "Coolant", "Oil_Temp": "Oil"}
GAUGE = {"Exhaust_Temp": "gauge_exhaust_c", "Water_Temp": "gauge_coolant_c", "Oil_Temp": "gauge_oil_c"}
rmse = lambda e: float(np.sqrt(np.mean(np.square(e))))


def check_full_load():
    print("CHECK 1  Exhaust gas temperature at full load vs Caterpillar 1800 rpm sheets (no ARC data used)")
    c = pd.read_csv(ROOT / "data/processed/cat3406c_industrial_sheets.csv")
    worst = 0.0
    for _, r in c[c.rpm == 1800].iterrows():
        mf = r.fuel_L_h_100 * gas.RHO_FUEL_KG_PER_L / 3600
        latent = mf * gas.water_per_kg_fuel() * gas.LATENT_KJ_PER_KG_WATER
        waste = r.jacket_water_kW + r.aftercooler_kW + r.atmosphere_engine_kW + r.exhaust_total_kW - latent
        friction = float(fuel_model(0.0, rpm=r.rpm)["friction_kw"])
        exhaust_kw = float(split_waste_heat(waste, friction)["exhaust_kw"])
        air = float(air_flow(mf, r.rpm))
        t = float(exhaust_gas_temp(exhaust_kw, air, mf, room_c=25.0))   # sheets are rated at 25 C intake air
        err = 100 * (t - r.stack_temp_C) / r.stack_temp_C
        worst = max(worst, abs(err))
        print(f"  {r.performance_no} {r.ekW} ekW: air {air:.3f} kg/s (sheet {gas.air_mass_flow(r.air_m3_min):.3f})  "
              f"gas {t:5.0f} C  sheet stack {r.stack_temp_C:5.0f} C  ({err:+.0f}%)")
    print(f"  Worst: {worst:.0f}% (within 10%: {'yes' if worst <= 10 else 'no'})\n")


def twin_curves(params):
    """Twin values on a 1 kW grid; rows are then read off by interpolation (fast)."""
    grid = np.arange(15.0, 261.0, 1.0)
    t = engine_temperatures(grid, temp_params=params)
    return grid, t


def add_twin(d, grid, t):
    d = d.copy()
    for k in ["exhaust_gas_c", "coolant_kw", "aftercooler_kw", "friction_kw"]:
        d[k] = np.interp(d.kW, grid, t[k])
    return d


def tune(port21, params):
    print("CHECK 2  Tune on port 2021 only (", len(port21), "rows )")
    q_water = port21.coolant_kw + port21.aftercooler_kw
    gain, t_open = np.polyfit(q_water, port21.Water_Temp, 1)
    coolant = t_open + gain * q_water

    def oil_resid(x):
        r_oil, share = x
        return port21.Oil_Temp - (coolant + r_oil * (port21.friction_kw + share * (port21.coolant_kw - port21.friction_kw)))
    r_oil, share = least_squares(oil_resid, [0.3, 0.1], bounds=([0, 0], [2, 1])).x
    b, a = np.polyfit(port21.exhaust_gas_c, port21.Exhaust_Temp, 1)
    p = TempParams(params.air_idle_kg_s, params.air_per_fuel, params.room_temp_c,
                   float(t_open), float(gain), float(r_oil), float(share), float(a), float(b))
    p.save()
    print(f"  Thermostat : coolant {p.thermostat_open_c:.1f} C at no load, +{p.thermostat_gain_c_per_kw:.3f} C per kW of coolant heat")
    print(f"  Oil cooler : {p.oil_cooler_c_per_kw:.3f} C per kW of oil heat; oil takes {100 * p.oil_piston_share:.1f}% of combustion heat")
    print(f"  Exhaust gauge: reading = {p.gauge_exhaust_a:.0f} + {p.gauge_exhaust_b:.3f} x gas temperature")
    print("    (the logged exhaust moves about 1 C for every 11 C of real gas temperature)\n")
    return p


def predict(d, grid, t):
    return {c: np.interp(d.kW, grid, t[g]) for c, g in GAUGE.items()}


def validate_port(d, grid, t, t_phys):
    print("CHECK 3  Validate on port 2023-2025 (same generator, years never used for tuning)")
    v = d[d.split == "validate_same_unit"]
    pr = predict(v, grid, t)
    tune_mean = {c: d.loc[d.split == "tune", c].mean() for c in TARGET_RMSE}
    rows = []
    for c, target in TARGET_RMSE.items():
        r = rmse(v[c] - pr[c])
        best = np.polyval(np.polyfit(v.kW, v[c], 1), v.kW)   # best straight line fitted on the test data itself
        rows.append({"temperature": LABEL[c], "twin_RMSE_C": r, "target_C": target, "pass": r <= target,
                     "bias_C": float(np.mean(v[c] - pr[c])), "baseline_2021_average_RMSE_C": rmse(v[c] - tune_mean[c]),
                     "best_possible_line_RMSE_C": rmse(v[c] - best)})
    res = pd.DataFrame(rows)
    print(res.round(1).to_string(index=False))
    phys = rmse(v.Exhaust_Temp - np.interp(v.kW, grid, t_phys))
    print(f"  Exhaust with physics only (no gauge model, nothing tuned on ARC): RMSE {phys:.1f} C")
    print("  best_possible_line = a straight line fitted on the test data itself (the best a straight line in load can do here).")
    print("  Per year:")
    for y, g in v.groupby("year"):
        pg = predict(g, grid, t)
        print(f"    {y}: " + "  ".join(f"{LABEL[c]} {rmse(g[c] - pg[c]):.1f}" for c in TARGET_RMSE) + f"   ({len(g)} rows)")
    ok = bool(res["pass"].all())
    print("Checkpoint (all three within target on port 2023-2025):", "PASS" if ok else "FAIL", "\n")
    return res


def transfer_starboard(d, grid, t):
    print("CHECK 4  Transfer to the starboard generator (a different machine)")
    s = d[(d.unit == "stbd") & (d.year > 2021)].sort_values("dt")
    n_cal = int(round(0.1 * len(s)))
    cal, test = s.iloc[:n_cal], s.iloc[n_cal:]
    p_cal, p_test = predict(cal, grid, t), predict(test, grid, t)
    offsets, rows = {}, []
    for c, target in TARGET_RMSE.items():
        off = float(np.median(cal[c] - p_cal[c]))
        offsets[{"Exhaust_Temp": "exhaust", "Water_Temp": "coolant", "Oil_Temp": "oil"}[c]] = round(off, 1)
        best = np.polyval(np.polyfit(test.kW, test[c], 1), test.kW)   # best straight line fitted on the test data itself
        rows.append({"temperature": LABEL[c], "no_calibration_RMSE": rmse(test[c] - p_test[c]), "offset_C": off,
                     "after_offset_RMSE": rmse(test[c] - p_test[c] - off), "best_possible_line_RMSE": rmse(test[c] - best),
                     "target_C": target})
    (ROOT / "twin/params/unit_offsets.json").write_text(json.dumps({"port": {"exhaust": 0, "coolant": 0, "oil": 0},
                                                                     "stbd": offsets}, indent=2))
    print(f"  One-time offset per gauge from the first 10% of starboard 2023-2025 ({n_cal} rows, "
          f"{cal.dt.min():%d %b %Y} to {cal.dt.max():%d %b %Y}); tested on the other {len(test)} rows.")
    print(pd.DataFrame(rows).round(1).to_string(index=False))
    s21 = d[(d.unit == "stbd") & (d.year == 2021)]
    p21 = predict(s21, grid, t)
    print("  Starboard 2021 vs the twin (mean gauge minus twin): " +
          ", ".join(f"{LABEL[c]} {np.mean(s21[c] - p21[c]):+.0f} C" for c in TARGET_RMSE) +
          f";  oil pressure {s21.Oil_Pressure.mean():.0f} psi in 2021 vs {s.Oil_Pressure.mean():.0f} psi in 2023-2025")
    print("  -> starboard ran differently in 2021 than afterwards (not recorded why).\n")
    return pd.DataFrame(rows)


def plot(d, grid, t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    tune_c, val_c, twin_c, gas_c = "#6b6a64", "#2a78d6", "#eb6834", "#eb6834"
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.9))
    for ax, (c, g) in zip(axes, GAUGE.items()):
        for split, col, lab, mk in (("tune", tune_c, "Port 2021 (tuning)", "s"), ("validate_same_unit", val_c, "Port 2023-25 (test)", "o")):
            s = d[d.split == split]
            b = s.groupby((s.kW // 10) * 10 + 5)[c]
            m = b.median()[b.size() >= 20]
            q1, q3 = b.quantile(0.25)[m.index], b.quantile(0.75)[m.index]
            ax.errorbar(m.index, m.values, yerr=[m - q1, q3 - m], fmt=mk, ms=5, color=col, mfc=col if split != "tune" else "white",
                        mew=1.4, elinewidth=1, capsize=0, label=lab, zorder=3)
        sel = (grid >= 40) & (grid <= 170)
        ax.plot(grid[sel], t[g][sel], color=twin_c, lw=2.2, label="Twin (gauge reading)", zorder=4)
        if c == "Exhaust_Temp":
            ax.plot(grid[sel], t["exhaust_gas_c"][sel], color=gas_c, lw=1.5, ls="--", label="Twin (real gas temperature)", zorder=2)
        ax.set_title(f"{LABEL[c]} temperature", fontsize=10, color="#2b2a27", loc="left")
        ax.set_xlabel("Load (kW)")
        ax.set_ylabel("C")
        ax.grid(color="#ecebe7", lw=0.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    h1, l1 = axes[0].get_legend_handles_labels()
    fig.legend(h1, l1, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(fig_dir / "module3_temperatures.png", dpi=200)
    print("saved docs/figures/module3_temperatures.png")


def main():
    check_full_load()
    params0 = TempParams.load()
    grid, t0 = twin_curves(params0)
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"])
    d = add_twin(d, grid, t0)
    params = tune(d[d.split == "tune"], params0)
    grid, t = twin_curves(params)
    port = validate_port(d, grid, t, t0["exhaust_gas_c"])
    stbd = transfer_starboard(d, grid, t)
    out = pd.concat([port.assign(check="port 2023-2025"), stbd.assign(check="starboard 2023-2025")])
    out.round(2).to_csv(ROOT / "data/processed/module3_validation.csv", index=False)
    plot(d, grid, t)


if __name__ == "__main__":
    main()
