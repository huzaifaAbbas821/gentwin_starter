"""Module 2: calibrate and check the heat split (where the fuel energy goes).

Data  : data/processed/cat3406c_industrial_sheets.csv
        8 Caterpillar 3406C generator-set sheets: 3 at 1800 rpm (60 Hz), 5 at 1500 rpm (50 Hz).
        Each gives fuel at 4 loads and, at full load, air flow, exhaust flow and temperature, and
        heat to jacket water, exhaust, aftercooler and room air.
Checks: 1) Caterpillar's own numbers agree with each other (mass and energy balance)
        2) Module 1 on 32 new fuel points (one package loss per sheet)
        3) Heat split fitted on the 1800 rpm sheets, tested on the 1500 rpm sheets
Output: twin/params/heat_params.json
        data/processed/module2_heat_check.csv
        docs/figures/module2_energy_split.png, docs/figures/module2_check.png

Run from the project folder:
    python scripts/04_heat_split.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin import gas  # noqa: E402
from twin.engine import fuel_model  # noqa: E402
from twin.heat import HeatParams, heat_split, split_waste_heat  # noqa: E402

BUCKETS = {"coolant_kw": "jacket_water_kW", "surface_kw": "atmosphere_engine_kW",
           "aftercooler_kw": "aftercooler_kW", "exhaust_kw": "exhaust_lhv_kW"}
NAMES = {"coolant_kw": "Coolant", "surface_kw": "Engine surface", "aftercooler_kw": "Aftercooler", "exhaust_kw": "Exhaust"}


def load_sheets():
    d = pd.read_csv(ROOT / "data/processed/cat3406c_industrial_sheets.csv")
    d["fuel_kg_s"] = d.fuel_L_h_100 * gas.RHO_FUEL_KG_PER_L / 3600
    d["fuel_kw"] = d.fuel_kg_s * gas.LHV_KJ_PER_KG
    d["air_kg_s"] = gas.air_mass_flow(d.air_m3_min)
    d["afr"] = d.air_kg_s / d.fuel_kg_s
    # "Exhaust (total)" includes the heat of condensing the water made by combustion. Our fuel energy uses the
    # lower heating value, which leaves that heat out, so remove it to compare like with like.
    d["latent_kW"] = d.fuel_kg_s * gas.water_per_kg_fuel() * gas.LATENT_KJ_PER_KG_WATER
    d["exhaust_lhv_kW"] = d.exhaust_total_kW - d.latent_kW
    d["waste_kW"] = d.jacket_water_kW + d.aftercooler_kW + d.atmosphere_engine_kW + d.exhaust_lhv_kW
    d["friction_kW"] = [float(fuel_model(0.0, rpm=r)["friction_kw"]) for r in d.rpm]
    return d


def check_sheets(d):
    print("CHECK 1  Do Caterpillar's own numbers agree with each other? (full load)")
    rows = []
    for _, r in d.iterrows():
        R = gas.gas_constant(r.afr)
        exh_kg_s = r.exhaust_m3_min / 60 * 100.0 / (R * (r.stack_temp_C + 273.15))
        out = r.ekW + r.atmosphere_generator_kW + r.waste_kW
        rows.append({"sheet": r.performance_no, "rpm": r.rpm, "ekW": r.ekW,
                     "exhaust_out_vs_air+fuel_in_%": 100 * exh_kg_s / (r.air_kg_s + r.fuel_kg_s),
                     "energy_out_vs_fuel_in_%": 100 * out / r.fuel_kw})
    t = pd.DataFrame(rows)
    print(t.round(1).to_string(index=False))
    print("  Mass: exhaust leaving = air + diesel entering, within "
          f"{(t.iloc[:, 3] - 100).abs().max():.1f}%.")
    print(f"  Energy: electricity + all listed heat = {t.iloc[:, 4].min():.0f}-{t.iloc[:, 4].max():.0f}% of the fuel energy, "
          "inside the +5% fuel-rate tolerance printed on the Caterpillar marine sheets.\n")


def check_module1(d):
    print("CHECK 2  Module 1 on 32 new fuel points (these sheets were never used to fit Module 1)")
    print("  Each package has its own radiator fan and alternator, which the sheets do not list,")
    print("  so one constant package loss is fitted per sheet; the curve shape comes from Module 1.")
    worst = 0
    for _, r in d.iterrows():
        loads = r.ekW * np.array([1, .75, .5, .25])
        sheet = r[["fuel_L_h_100", "fuel_L_h_75", "fuel_L_h_50", "fuel_L_h_25"]].to_numpy(float)

        def sq(F):
            m = fuel_model(loads + F, rpm=r.rpm, rated_ekw=r.ekW, cooling="heat_exchanger")
            return np.sum(((m["fuel_l_per_h"] - sheet) / sheet) ** 2)
        F = minimize_scalar(sq, bounds=(0, 60), method="bounded").x
        m = fuel_model(loads + F, rpm=r.rpm, rated_ekw=r.ekW, cooling="heat_exchanger")
        err = 100 * (m["fuel_l_per_h"] - sheet) / sheet
        worst = max(worst, np.abs(err).max())
        print(f"  {r.performance_no} {r.rpm:4d} rpm {r.ekW:3d} ekW  package loss {F:4.1f} kW  "
              f"errors at 100/75/50/25%: {np.array2string(err, precision=1, sign='+')}")
    print(f"  Worst error over 32 points: {worst:.1f}%\n")


def fit_split(c):
    """Least-squares shares from sheets c (uses each sheet's own waste heat and Module 1 friction)."""
    x = c.waste_kW - c.friction_kW
    coolant_share = np.sum((c.jacket_water_kW - c.friction_kW) * x) / np.sum(x**2)
    surface_share = np.sum(c.atmosphere_engine_kW * c.waste_kW) / np.sum(c.waste_kW**2)
    w2 = c.waste_kW**2 / 1000
    aftercooler_k = np.sum(c.aftercooler_kW * w2) / np.sum(w2**2)
    return HeatParams(float(coolant_share), float(surface_share), float(aftercooler_k))


def check_split(d):
    print("CHECK 3  Heat split: fitted on the 3 sheets at 1800 rpm, tested on the 5 sheets at 1500 rpm")
    params = fit_split(d[d.rpm == 1800])
    params.save()
    print(f"  coolant share {params.coolant_share:.3f} (plus all friction heat) | engine surface share "
          f"{params.surface_share:.3f} | aftercooler k {params.aftercooler_k:.4f}")
    pred = split_waste_heat(d.waste_kW.to_numpy(), d.friction_kW.to_numpy(), params)
    rows = []
    for b, col in BUCKETS.items():
        for i, r in d.reset_index().iterrows():
            model = float(pred[b][i])
            rows.append({"check": "calibration" if r.rpm == 1800 else "test", "sheet": r.performance_no, "rpm": r.rpm,
                         "bucket": NAMES[b], "sheet_kW": r[col], "model_kW": model,
                         "error_pct": 100 * (model - r[col]) / r[col],
                         "error_pct_of_fuel": 100 * (model - r[col]) / r.fuel_kw})
    t = pd.DataFrame(rows)
    t.round(2).to_csv(ROOT / "data/processed/module2_heat_check.csv", index=False)
    summary = t.groupby(["bucket", "check"]).agg(worst_error_pct=("error_pct", lambda s: s.abs().max()),
                                                  worst_pct_of_fuel=("error_pct_of_fuel", lambda s: s.abs().max()))
    print(summary.round(1).to_string())
    worst_test = t.loc[t.check == "test", "error_pct_of_fuel"].abs().max()
    print(f"\n  Worst test error: {worst_test:.1f}% of the fuel energy")
    print("Checkpoint (every bucket within 2% of fuel energy on the test sheets):",
          "PASS" if worst_test <= 2 else "FAIL")
    return params, t


def arc_gloria_table(params):
    print("\nARC Gloria configuration (heat exchanger, 1800 rpm, 260 ekW): where the fuel energy goes")
    loads = np.array([65, 80, 110, 130, 150, 195, 260.0])
    h = heat_split(loads, heat_params=params)
    q = h["fuel_power_kw"]
    t = pd.DataFrame({"load_kW": loads, "fuel_kW": q,
                      "electricity_%": 100 * loads / q, "generator_heat_%": 100 * h["generator_loss_kw"] / q,
                      "exhaust_%": 100 * h["exhaust_kw"] / q, "coolant_%": 100 * h["coolant_kw"] / q,
                      "surface_%": 100 * h["surface_kw"] / q, "aftercooler_%": 100 * h["aftercooler_kw"] / q})
    t["total_%"] = t.iloc[:, 2:].sum(axis=1)
    print(t.round(1).to_string(index=False))


def plots(params, check):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    ink, muted, grid = "#2b2a27", "#6b6a64", "#ecebe7"
    plt.rcParams.update({"font.size": 9.5, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})

    # Figure 1: where the fuel energy goes, ARC Gloria configuration
    pct = np.linspace(20, 100, 81)
    h = heat_split(pct / 100 * 260, heat_params=params)
    q = h["fuel_power_kw"]
    layers = [("Electricity", pct / 100 * 260, "#2a78d6"), ("Exhaust", h["exhaust_kw"], "#eb6834"),
              ("Coolant", h["coolant_kw"], "#1baf7a"), ("Engine surface", h["surface_kw"], "#eda100"),
              ("Aftercooler", h["aftercooler_kw"], "#e87ba4"), ("Generator heat", h["generator_loss_kw"], "#008300")]
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    ys = [100 * v / q for _, v, _ in layers]
    ax.stackplot(pct, *ys, colors=[c for *_, c in layers], edgecolor="white", linewidth=1.5)
    base = np.zeros_like(pct)
    i = np.searchsorted(pct, 43.5)
    for (name, v, _), y in zip(layers, ys):
        if name in ("Electricity", "Exhaust", "Coolant"):
            ax.text(pct[i], base[i] + y[i] / 2, f"{name}  {y[i]:.0f}%", ha="center", va="center", color="white",
                    fontsize=10, fontweight="bold")
        base = base + y
    for x in (29, 58):
        ax.axvline(x, color=ink, lw=1, ls=":")
    ax.text(43.5, 101.5, "ARC Gloria usually runs here", ha="center", va="bottom", fontsize=8.5, color=muted)
    ax.set_xlim(20, 100)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Load (% of 260 ekW)")
    ax.set_ylabel("Share of the diesel energy (%)")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for *_, c in layers][::-1]
    ax.legend(handles, [n for n, *_ in layers][::-1], frameon=False, loc="center left", bbox_to_anchor=(1.01, 0.5))
    fig.tight_layout()
    fig.savefig(fig_dir / "module2_energy_split.png", dpi=200)
    plt.close(fig)

    # Figure 2: Caterpillar sheet vs twin, each heat bucket
    colors = {"Exhaust": "#eb6834", "Coolant": "#1baf7a", "Engine surface": "#eda100", "Aftercooler": "#e87ba4"}
    marks = {"Exhaust": "o", "Coolant": "s", "Engine surface": "^", "Aftercooler": "D"}
    fig, ax = plt.subplots(figsize=(6.2, 5.6))
    lim = [0, 340]
    ax.plot(lim, lim, color=muted, lw=1)
    for b, g in check.groupby("bucket"):
        for chk, fill in (("calibration", True), ("test", False)):
            gg = g[g.check == chk]
            ax.plot(gg.sheet_kW, gg.model_kW, marks[b], ms=7, mew=1.6, color=colors[b],
                    mfc=colors[b] if fill else "white", ls="none")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_xlabel("Caterpillar sheet (kW)")
    ax.set_ylabel("Twin (kW)")
    ax.grid(color=grid, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    hb = [Line2D([], [], marker=marks[b], color=colors[b], ls="none", ms=7, label=b) for b in colors]
    hc = [Line2D([], [], marker="o", color=muted, ls="none", ms=7, label="Fitted (1800 rpm)"),
          Line2D([], [], marker="o", color=muted, mfc="white", ls="none", ms=7, label="Test (1500 rpm)")]
    ax.legend(handles=hb + hc, frameon=False, loc="upper left", title="On the line = perfect match", title_fontsize=8.5)
    fig.tight_layout()
    fig.savefig(fig_dir / "module2_check.png", dpi=200)
    plt.close(fig)
    print("\nsaved docs/figures/module2_energy_split.png and docs/figures/module2_check.png")


def main():
    d = load_sheets()
    check_sheets(d)
    check_module1(d)
    params, check = check_split(d)
    arc_gloria_table(params)
    plots(params, check)


if __name__ == "__main__":
    main()
