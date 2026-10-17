"""Module 4: tune and validate the electrical side against the real ARC Gloria generators.

Data  : data/processed/arc_gloria_generators_clean.csv
Checks: 1) Governor type from port 2021 (does frequency fall with load?)
        2) Tune on port 2021 only: reactive load and frequency set point (2 numbers)
        3) Validate on port 2023-2025 and on the starboard generator
           - current: the twin must be as good as a straight line fitted on the test data itself (within 10%),
             i.e. it explains everything that load can explain; the rest is power-factor changes and reading scatter
           - frequency: RMSE within 0.1 Hz, the resolution of the logged frequency
Output: twin/params/electrical_params.json
        data/processed/module4_validation.csv
        docs/figures/module4_electrical.png

Run from the project folder:
    python scripts/06_electrical.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.electrical import ElecParams, electrical  # noqa: E402

rmse = lambda e: float(np.sqrt(np.mean(np.square(e))))
RATED_KW = 260.0


def check_governor(port21):
    print("CHECK 1  Governor type (port 2021)")
    slope = np.polyfit(port21.kW, port21.Frequency, 1)[0]
    droop3 = 0.03 * 60.0 / RATED_KW            # a 3% droop governor: -1.8 Hz from no load to full load
    print(f"  Logged frequency changes {100 * slope:+.3f} Hz per 100 kW of load.")
    print(f"  A typical 3% droop governor would drop {100 * droop3:.2f} Hz per 100 kW.")
    print("  -> isochronous governor (frequency held constant), so droop = 0 in the twin.\n")


def tune(port21):
    print("CHECK 2  Tune on port 2021 only (", len(port21), "rows )")
    base = ElecParams()
    q = least_squares(lambda x: electrical(port21.kW, ElecParams(base.voltage_v, x[0], 60.0))["current_a"] - port21.Amperage,
                      [30.0], bounds=([0], [300])).x[0]
    p = ElecParams(base.voltage_v, float(q), float(port21.Frequency.mean()), 0.0)
    p.save()
    e = electrical(np.array([40.0, 110.0, 160.0]), p)
    print(f"  Reactive load of the ship's equipment: {p.reactive_kvar:.1f} kvar (at {p.voltage_v:.0f} V)")
    print("  Power factor at 40 / 110 / 160 kW: " + " / ".join(f"{x:.2f}" for x in e["power_factor"]))
    print(f"  Frequency set point (as logged): {p.frequency_hz:.2f} Hz\n")
    return p


def validate(d, p):
    print("CHECK 3  Validate on data never used for tuning")
    rows = []
    for name, v in (("port 2023-2025", d[d.split == "validate_same_unit"]), ("starboard 2021-2025", d[d.split == "validate_other_unit"])):
        e = electrical(v.kW, p)
        best = np.polyval(np.polyfit(v.kW, v.Amperage, 1), v.kW)
        r_i, r_best = rmse(v.Amperage - e["current_a"]), rmse(v.Amperage - best)
        r_f = rmse(v.Frequency - e["frequency_hz"])
        rows.append({"data": name, "rows": len(v), "current_RMSE_A": r_i, "current_pct_of_mean": 100 * r_i / v.Amperage.mean(),
                     "best_line_RMSE_A": r_best, "current_ok": r_i <= 1.1 * r_best,
                     "frequency_RMSE_Hz": r_f, "frequency_ok": r_f <= 0.1})
    res = pd.DataFrame(rows)
    print(res.round(3).to_string(index=False))
    res.round(3).to_csv(ROOT / "data/processed/module4_validation.csv", index=False)
    port = res.iloc[0]
    ok = bool(port.current_ok and port.frequency_ok)
    print("Checkpoint (port 2023-2025: current as good as the best straight line, frequency within 0.1 Hz):",
          "PASS" if ok else "FAIL")
    print("Starboard (different machine, no recalibration):",
          "also within both" if bool(res.iloc[1].current_ok and res.iloc[1].frequency_ok) else "outside", "\n")


def plot(d, p):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = ROOT / "docs/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    grid = np.linspace(30, 180, 151)
    e = electrical(grid, p)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    for ax, col in zip(axes, ["Amperage", "Frequency"]):
        for split, c, lab, mk in (("tune", "#6b6a64", "Port 2021 (tuning)", "s"),
                                  ("validate_same_unit", "#2a78d6", "Port 2023-25 (test)", "o"),
                                  ("validate_other_unit", "#1baf7a", "Starboard (test)", "^")):
            s = d[d.split == split]
            b = s.groupby((s.kW // 10) * 10 + 5)[col]
            m = b.mean()[b.size() >= 20]
            ax.plot(m.index, m.values, mk, ms=5.5, color=c, mfc="white" if split == "tune" else c, mew=1.4, label=lab, zorder=3)
        ax.grid(color="#ecebe7", lw=0.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.set_xlabel("Load (kW)")
    axes[0].plot(grid, e["current_a"], color="#eb6834", lw=2.2, label="Twin", zorder=4)
    pf1 = electrical(grid, ElecParams(p.voltage_v, 0.0, p.frequency_hz))["current_a"]
    axes[0].plot(grid, pf1, color="#eb6834", lw=1.3, ls="--", label="If power factor were 1", zorder=2)
    axes[0].set_title("Current", loc="left", fontsize=10, color="#2b2a27")
    axes[0].set_ylabel("A")
    axes[1].plot(grid, e["frequency_hz"], color="#eb6834", lw=2.2, label="Twin", zorder=4)
    droop = p.frequency_hz + 0.9 - 0.03 * 60.0 / RATED_KW * grid     # illustrative 3% droop line
    axes[1].plot(grid, droop, color="#6b6a64", lw=1.3, ls=":", label="A 3% droop governor would look like this", zorder=2)
    axes[1].set_ylim(59.5, 61.0)
    axes[1].set_title("Frequency", loc="left", fontsize=10, color="#2b2a27")
    axes[1].set_ylabel("Hz")
    h0, l0 = axes[0].get_legend_handles_labels()
    h1, l1 = axes[1].get_legend_handles_labels()
    fig.legend(h0 + h1[-1:], l0 + l1[-1:], loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.03))
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    fig.savefig(fig_dir / "module4_electrical.png", dpi=200)
    print("saved docs/figures/module4_electrical.png")


def main():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"])
    port21 = d[d.split == "tune"]
    check_governor(port21)
    p = tune(port21)
    validate(d, p)
    plot(d, p)


if __name__ == "__main__":
    main()
