"""Calibrate Module 1 (fuel and power) to the Caterpillar 3406C spec sheets and check it.

Calibration : LEHM1604 (320 ekW, heat exchanger) + LEHM1609 (table 100% = 260 ekW, radiator), both 60 Hz / 1800 rpm
Checks      : 1) leave-one-point-out on the 8 calibration points
              2) LEHM5121 (245 ekW, 50 Hz / 1500 rpm), never used in fitting
Outputs     : twin/params/fuel_params.json
              data/processed/module1_fuel_check.csv
              docs/figures/module1_efficiency.png

Run from the project folder:
    python scripts/03_calibrate_fuel.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.engine import FuelParams, fuel_model, FUEL_DENSITY_KG_PER_L, FUEL_LHV_KJ_PER_KG  # noqa: E402

COOLING = {"LEHM1604": "heat_exchanger", "LEHM1609": "radiator", "LEHM5121": "heat_exchanger"}


def predict(x, d):
    p = FuelParams(*x)
    out = []
    for _, r in d.iterrows():
        m = fuel_model(r.ekW, rpm=r.rpm, rated_ekw=r.table_ekW, cooling=COOLING[r.sheet], params=p)
        out.append(float(m["fuel_power_kw"]))
    return np.array(out)


def fit(d):
    resid = lambda x: (predict(x, d) - d.fuel_kw.values) / d.fuel_kw.values  # relative error
    r = least_squares(resid, x0=[40, 0.45, 0.05, 8], bounds=([0, 0.30, -0.5, 0], [150, 0.60, 0.5, 40]))
    return r.x


def main():
    t = pd.read_csv(ROOT / "data/processed/cat3406c_fuel_targets.csv")
    t = t[t.sheet.isin(COOLING)].copy()  # industrial standby sheet: heat split only (Module 2), not fuel
    t["table_ekW"] = t.groupby("sheet").ekW.transform("max")  # 100% row of the table (LEHM1609: 260 ekW)
    t["fuel_kw"] = t.fuel_L_per_h * FUEL_DENSITY_KG_PER_L * FUEL_LHV_KJ_PER_KG / 3600.0
    cal, hold = t[t.Hz == 60].copy(), t[t.sheet == "LEHM5121"].copy()

    x = fit(cal)
    params = FuelParams(*x)
    params.save()
    print("Fitted parameters")
    print(f"  engine friction at 1800 rpm : {params.friction_kw_1800:6.1f} kW")
    print(f"  indicated efficiency eta0   : {params.eta0:6.3f}")
    print(f"  efficiency slope c          : {params.c:6.3f}")
    print(f"  radiator fan power          : {params.fan_kw:6.1f} kW")

    cal["check"], hold["check"] = "calibration", "holdout_50Hz"
    cal["pred_kw"], hold["pred_kw"] = predict(x, cal), predict(x, hold)
    loo = []
    for i in range(len(cal)):  # refit without point i, predict point i
        xi = fit(cal.drop(cal.index[i]))
        loo.append(predict(xi, cal.iloc[[i]])[0])
    cal["loo_pred_kw"] = loo

    res = pd.concat([cal, hold])
    res["err_pct"] = 100 * (res.pred_kw - res.fuel_kw) / res.fuel_kw
    res["loo_err_pct"] = 100 * (res.loo_pred_kw - res.fuel_kw) / res.fuel_kw
    res["eff_sheet_pct"] = 100 * res.ekW / res.fuel_kw
    res["eff_model_pct"] = 100 * res.ekW / res.pred_kw
    cols = ["check", "sheet", "rpm", "load_pct", "ekW", "fuel_L_per_h", "fuel_kw", "pred_kw", "err_pct",
            "loo_err_pct", "eff_sheet_pct", "eff_model_pct"]
    res[cols].round(2).to_csv(ROOT / "data/processed/module1_fuel_check.csv", index=False)
    print("\nFuel power: spec sheet vs model")
    print(res[cols].round(1).to_string(index=False))

    worst_cal = res.loc[res.check == "calibration", "err_pct"].abs().max()
    worst_loo = res.loc[res.check == "calibration", "loo_err_pct"].abs().max()
    worst_hold = res.loc[res.check == "holdout_50Hz", "err_pct"].abs().max()
    print(f"\nWorst error  calibration: {worst_cal:.1f}%   leave-one-out: {worst_loo:.1f}%   50 Hz holdout: {worst_hold:.1f}%")
    print("Checkpoint (<= 5% everywhere):", "PASS" if max(worst_cal, worst_loo, worst_hold) <= 5 else "FAIL")

    print("\nARC Gloria configuration (heat exchanger, 1800 rpm, 260 ekW rating)")
    loads = np.array([65, 80, 110, 130, 150, 195, 260.0])
    m = fuel_model(loads, rated_ekw=260, cooling="heat_exchanger", params=params)
    print(pd.DataFrame({"kW": loads, "fuel_L_per_h": m["fuel_l_per_h"], "efficiency_pct": 100 * m["eta_electrical"],
                        "sfc_g_per_kWh": m["sfc_g_per_kwh_e"]}).round(1).to_string(index=False))

    plot(res, params)


def plot(res, params):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    colors = {"LEHM1604": "#2a78d6", "LEHM1609": "#eb6834", "LEHM5121": "#1baf7a"}
    labels = {"LEHM1604": "LEHM1604 · 60 Hz · heat exchanger",
              "LEHM1609": "LEHM1609 · 60 Hz · radiator",
              "LEHM5121": "LEHM5121 · 50 Hz · holdout"}
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for sheet, g in res.groupby("sheet"):
        rated, rpm = g.ekW.max(), g.rpm.iloc[0]
        x = np.linspace(0.2 * rated, rated, 60)
        m = fuel_model(x, rpm=rpm, rated_ekw=rated, cooling=COOLING[sheet], params=params)
        ax.plot(100 * x / rated, 100 * m["eta_electrical"], color=colors[sheet], lw=2,
                ls="--" if sheet == "LEHM5121" else "-")
        ax.plot(g.load_pct, g.eff_sheet_pct, "o", ms=7, color=colors[sheet], mec="white", mew=1.5,
                label=labels[sheet])
    ax.set_xlabel("Load (% of rated ekW)")
    ax.set_ylabel("Fuel-to-electricity efficiency (%)")
    ax.set_xlim(15, 105)
    ax.grid(color="#ecebe7", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, loc="lower right", title="Dots: spec sheet · lines: twin", title_fontsize=8)
    fig.tight_layout()
    fig.savefig(fig_dir / "module1_efficiency.png", dpi=200)
    print(f"\nsaved {fig_dir.relative_to(ROOT)}/module1_efficiency.png")


if __name__ == "__main__":
    main()
