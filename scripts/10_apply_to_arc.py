"""AI stage, part 2: run the trained model on the REAL ARC Gloria logbook (sim-to-real check).

The model never saw real data. If the twin and its fault library are realistic, the model should call the real
generators mostly Normal (they were in service and nothing was reported), and anything it flags is worth a look.

Data  : data/processed/arc_gloria_generators_clean.csv, models/health_logbook.joblib, models/fault_logbook.joblib
Output: data/processed/arc_predictions.csv, docs/figures/arc_health.png

Run from the project folder (after 09_train_models.py):
    python scripts/10_apply_to_arc.py
"""
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import CLASSES, FAULTS  # noqa: E402
from twin.features import make_features  # noqa: E402


def main():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"]).sort_values(["unit", "dt"])
    d = d.reset_index(drop=True)
    d["record"] = d.unit + "_" + d.year.astype(str)        # each unit-year is one record; its first day is the baseline
    health = joblib.load(ROOT / "models/health_logbook.joblib")
    fault = joblib.load(ROOT / "models/fault_logbook.joblib")
    X = make_features(d, "record", health["gauges"])[health["features"]]
    d["predicted_health"] = health["model"].predict(X)
    flagged = d.predicted_health.isin(["High", "Critical"])
    d["predicted_fault"] = ""
    if flagged.any():
        d.loc[flagged, "predicted_fault"] = fault["model"].predict(X[flagged])
    d[["unit", "dt", "year", "kW", "predicted_health", "predicted_fault"]].to_csv(ROOT / "data/processed/arc_predictions.csv", index=False)

    share = pd.crosstab(d.record, d.predicted_health, normalize="index").reindex(columns=CLASSES, fill_value=0) * 100
    share["readings"] = d.groupby("record").size()
    print("Predicted health of the REAL generators (% of readings)")
    print(share.round(1).to_string())
    print(f"\nAll readings: Normal {100 * (d.predicted_health == 'Normal').mean():.0f}%, Warning "
          f"{100 * (d.predicted_health == 'Warning').mean():.0f}%, High or Critical {100 * flagged.mean():.0f}%")

    runs = []
    for rec, g in d.groupby("record"):
        f = g.predicted_health.isin(["High", "Critical"]).to_numpy()
        n, best, start = 0, (0, None, None), None
        for i, v in enumerate(f):
            n = n + 1 if v else 0
            if n == 1:
                start = i
            if n > best[0]:
                best = (n, g.dt.iloc[start], g.dt.iloc[i])
        top = g.predicted_fault[g.predicted_fault != ""].value_counts()
        runs.append({"record": rec, "longest High/Critical run (readings)": best[0],
                     "from": best[1].date() if best[1] is not None else "", "to": best[2].date() if best[2] is not None else "",
                     "most suggested fault": f"{top.index[0]} ({FAULTS[top.index[0]][0]})" if len(top) and top.index[0] in FAULTS
                     else (top.index[0] if len(top) else "")})
    print("\nLongest stretch of High/Critical readings in each record, and the fault the model suggests most")
    print(pd.DataFrame(runs).to_string(index=False))
    plot(share)


def plot(share):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    status = {"Normal": "#0ca30c", "Warning": "#fab219", "High": "#ec835a", "Critical": "#d03b3b"}
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    fig, ax = plt.subplots(figsize=(8.4, 3.8))
    recs = list(share.index)
    left = np.zeros(len(recs))
    for c in CLASSES:
        ax.barh(recs, share[c], left=left, color=status[c], edgecolor="white", linewidth=1.5, label=c)
        for i, (l, v) in enumerate(zip(left, share[c])):
            if v >= 6:
                ax.text(l + v / 2, i, f"{v:.0f}%", ha="center", va="center", fontsize=8, color="white" if c in ("Normal", "Critical") else "#2b2a27")
        left += share[c].to_numpy()
    ax.set_yticks(range(len(recs)), [r.replace("stbd", "starboard").replace("_", " ") for r in recs])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of logbook readings (%)")
    ax.set_title("What the AI (trained only on twin data) says about the real ARC Gloria generators", loc="left",
                 fontsize=9.5, color="#2b2a27")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.32))
    fig.tight_layout()
    fig.savefig(ROOT / "docs/figures/arc_health.png", dpi=200)
    print("\nsaved data/processed/arc_predictions.csv and docs/figures/arc_health.png")


if __name__ == "__main__":
    main()
