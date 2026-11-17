"""AI stage: train the models on the twin's dataset and compare them with ordinary gauge alarms.

Data  : data/synthetic/gentwin_dataset.csv (run 08_generate_dataset.py first)
Models: gradient-boosted trees (scikit-learn HistGradientBoosting) on the physics-informed features of twin/features.py
        1) health class   Normal / Warning / High / Critical
        2) fault type     which of the 10 faults (from High onwards)
        3) steps to Critical  how many readings are left before the fault turns Critical (the predictive part)
        each trained twice: logbook gauges only (what ARC Gloria has) and logbook + 3 extra sensors
Test  : 25% of the episodes, never seen in training (split by episode, same share of every fault)
Compared with: alarms on the ship's own normal operating ranges (what a crew watching the gauges would get)
Output: models/*.joblib, data/processed/ml_results.csv, data/processed/ml_early_warning.csv
        docs/figures/ml_confusion.png, docs/figures/ml_early_warning.png

Run from the project folder:
    python scripts/09_train_models.py
"""
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score, mean_absolute_error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import CLASSES, FAULTS  # noqa: E402
from twin.features import gauge_sets, make_features  # noqa: E402

MODELS = ROOT / "models"
SEED = 0
ALARM_RUN = 3                 # an alarm needs 3 readings in a row (filters single bad readings)
WARN_AHEAD = 24               # "early" = at least 24 readings (about a day) before Critical
RULES = {"Exhaust_Temp": (None, 360), "Water_Temp": (None, 95), "Oil_Temp": (None, 105), "Oil_Pressure": (40, None),
         "Fuel_Pressure": (25, None), "Battery_Voltage": (24, None), "RPM": (1795, 1810), "Frequency": (59.5, 60.5)}


def split_episodes(d):
    ep = d.groupby("episode").fault.first()
    rng = np.random.default_rng(SEED)
    test = []
    for f, g in ep.groupby(ep):
        ids = g.index.to_numpy()
        test += list(rng.choice(ids, size=round(0.25 * len(ids)), replace=False))
    return d.episode.isin(test).to_numpy()


def model(kind):
    if kind == "clf":
        return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, class_weight="balanced", random_state=SEED)
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08, random_state=SEED)


def first_run(flag, steps, n=ALARM_RUN):
    """Step at which `flag` has been true for n readings in a row, or NaN."""
    run = 0
    for f, s in zip(flag, steps):
        run = run + 1 if f else 0
        if run >= n:
            return s
    return np.nan


def rule_alarm(df):
    flag = np.zeros(len(df), dtype=bool)
    for g, (lo, hi) in RULES.items():
        if lo is not None:
            flag |= df[g].to_numpy() < lo
        if hi is not None:
            flag |= df[g].to_numpy() > hi
    return flag


def early_warning(d, test, alarm_by_system):
    """Lead time per test episode: readings between the first alarm and Critical (positive = before Critical)."""
    rows = []
    t = d[test]
    for ep, g in t.groupby("episode"):
        fault = g.fault.iloc[0]
        crit = g.step[g.health_class == "Critical"].min() if (g.health_class == "Critical").any() else np.nan
        onset = g.step[g.severity > 0].min() if fault != "NONE" else np.nan
        for name, flag in alarm_by_system.items():
            a = first_run(flag[g.index], g.step.to_numpy())
            rows.append({"episode": ep, "fault": fault, "system": name, "critical_step": crit, "onset_step": onset,
                         "alarm_step": a, "lead": crit - a if not np.isnan(a) and not np.isnan(crit) else np.nan,
                         "false_alarm": (fault == "NONE" and not np.isnan(a)) or (fault != "NONE" and a < onset)})
    return pd.DataFrame(rows)


def main():
    d = pd.read_csv(ROOT / "data/synthetic/gentwin_dataset.csv", low_memory=False)
    test = split_episodes(d)
    print(f"Episodes: {d.episode.nunique()}  (train {d[~test].episode.nunique()}, test {d[test].episode.nunique()}); "
          f"rows: train {int((~test).sum()):,}, test {int(test.sum()):,}\n")
    MODELS.mkdir(exist_ok=True)
    results, alarms, conf = [], {"Gauge alarms (ARC normal ranges)": rule_alarm(d)}, {}
    for set_name, gauges in gauge_sets().items():
        X = make_features(d, "episode", gauges)
        cols = list(X.columns)

        # 1) health class
        y = d.health_class.to_numpy()
        m = model("clf").fit(X[~test], y[~test])
        p = m.predict(X[test])
        conf[set_name] = confusion_matrix(y[test], p, labels=CLASSES, normalize="true")
        results.append({"model": "health class", "sensors": set_name, "balanced_accuracy": balanced_accuracy_score(y[test], p),
                        "macro_F1": f1_score(y[test], p, average="macro"),
                        **{f"recall_{c}": conf[set_name][i, i] for i, c in enumerate(CLASSES)}})
        joblib.dump({"model": m, "features": cols, "gauges": gauges}, MODELS / f"health_{set_name.replace('+', '_plus')}.joblib")
        pred_all = pd.Series(m.predict(X), index=d.index)
        alarms[f"AI, {set_name}"] = pred_all.isin(["High", "Critical"]).to_numpy()

        # 2) fault type (rows from High onwards, plus healthy episodes)
        sel = (d.severity >= 1 / 3) | (d.fault == "NONE")
        yf = d.fault.to_numpy()
        mf = model("clf").fit(X[sel & ~test], yf[sel & ~test])
        pf = mf.predict(X[sel & test])
        results.append({"model": "fault type", "sensors": set_name,
                        "balanced_accuracy": balanced_accuracy_score(yf[sel & test], pf),
                        "macro_F1": f1_score(yf[sel & test], pf, average="macro"),
                        **{f"recall_{f}": float(np.mean(pf[yf[sel & test] == f] == f)) for f in ["NONE"] + list(FAULTS)}})
        joblib.dump({"model": mf, "features": cols, "gauges": gauges}, MODELS / f"fault_{set_name.replace('+', '_plus')}.joblib")

        # 3) readings left until Critical (rows of faulty episodes in Warning or High)
        sr = (d.severity > 0) & (d.severity < 2 / 3)
        yr = np.minimum(d.steps_to_critical.to_numpy(), 300.0)
        mr = model("reg").fit(X[sr & ~test], yr[sr & ~test])
        pr = mr.predict(X[sr & test])
        base = np.median(yr[sr & ~test])
        results.append({"model": "readings to Critical", "sensors": set_name,
                        "MAE_readings": mean_absolute_error(yr[sr & test], pr),
                        "MAE_if_always_median": mean_absolute_error(yr[sr & test], np.full(len(pr), base))})
        joblib.dump({"model": mr, "features": cols, "gauges": gauges}, MODELS / f"rul_{set_name.replace('+', '_plus')}.joblib")

    res = pd.DataFrame(results)
    res.round(3).to_csv(ROOT / "data/processed/ml_results.csv", index=False)
    print("RESULTS ON THE TEST EPISODES")
    h = res[res.model == "health class"][["sensors", "balanced_accuracy", "macro_F1"] + [f"recall_{c}" for c in CLASSES]]
    print("1) Health class\n" + h.round(2).to_string(index=False))
    f = res[res.model == "fault type"][["sensors", "balanced_accuracy", "macro_F1"] + [f"recall_{x}" for x in ["NONE"] + list(FAULTS)]]
    print("\n2) Fault type (from High onwards)\n" + f.round(2).to_string(index=False))
    r = res[res.model == "readings to Critical"][["sensors", "MAE_readings", "MAE_if_always_median"]]
    print("\n3) Readings left until Critical (Warning and High rows)\n" + r.round(1).to_string(index=False))

    ew = early_warning(d, test, alarms)
    ew.to_csv(ROOT / "data/processed/ml_early_warning.csv", index=False)
    faulty = ew[(ew.fault != "NONE") & ew.critical_step.notna()]
    summ = faulty.groupby("system").agg(episodes=("episode", "count"),
                                        warned_before_critical=("lead", lambda s: float((s > 0).mean())),
                                        warned_a_day_ahead=("lead", lambda s: float((s >= WARN_AHEAD).mean())),
                                        median_lead_readings=("lead", "median"))
    summ["healthy_episodes_with_false_alarm"] = ew[ew.fault == "NONE"].groupby("system").false_alarm.mean()
    print("\n4) Early warning on test episodes that reach Critical (alarm = 3 readings in a row)")
    print(summ.round(2).to_string())
    by_fault = (faulty.assign(ahead=faulty.lead >= WARN_AHEAD).groupby(["fault", "system"]).ahead.mean().unstack())
    print("\n   Share warned at least 24 readings (about a day) before Critical, by fault")
    print(by_fault.round(2).to_string())
    plots(conf, by_fault)


def plots(conf, by_fault):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    fig_dir = ROOT / "docs/figures"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    cmap = LinearSegmentedColormap.from_list("seq", ["#f7f7f5", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2))
    for ax, (name, cm) in zip(axes, conf.items()):
        ax.imshow(cm, cmap=cmap, vmin=0, vmax=1)
        for i in range(4):
            for j in range(4):
                ax.text(j, i, f"{100 * cm[i, j]:.0f}%", ha="center", va="center", fontsize=9,
                        color="white" if cm[i, j] > 0.5 else "#2b2a27")
        ax.set_xticks(range(4), CLASSES)
        ax.set_yticks(range(4), CLASSES)
        ax.set_xlabel("AI says")
        ax.set_ylabel("Truth")
        ax.set_title("Logbook gauges only" if name == "logbook" else "Logbook + 3 extra sensors", loc="left", fontsize=10, color="#2b2a27")
        for sp in ax.spines.values():
            sp.set_visible(False)
    fig.tight_layout()
    fig.savefig(fig_dir / "ml_confusion.png", dpi=200)
    plt.close(fig)

    names = {code: FAULTS[code][0] for code in FAULTS}
    order = [c for c in FAULTS if c in by_fault.index]
    systems = list(by_fault.columns)
    colors = {"Gauge alarms (ARC normal ranges)": "#6b6a64", "AI, logbook": "#2a78d6", "AI, logbook+3": "#eb6834"}
    labels = {"Gauge alarms (ARC normal ranges)": "Gauge alarms (ship's normal ranges)", "AI, logbook": "AI, logbook gauges",
              "AI, logbook+3": "AI, logbook + 3 extra sensors"}
    fig, ax = plt.subplots(figsize=(8.6, 5.6))
    y = np.arange(len(order))
    h = 0.26
    for k, s in enumerate(systems):
        vals = 100 * by_fault.loc[order, s]
        ax.barh(y + (k - 1) * h, vals, h * 0.92, color=colors.get(s, "#999"), label=labels.get(s, s))
        for yy, v in zip(y + (k - 1) * h, vals):
            if v < 1:     # a zero bar is invisible, so say it
                ax.text(1, yy, "0%", va="center", fontsize=7.5, color="#6b6a64")
    ax.set_yticks(y, [names[c] for c in order])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Episodes warned at least a day (24 readings) before the fault turned Critical (%)")
    ax.grid(axis="x", color="#ecebe7", lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.45, -0.25), ncol=3, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(fig_dir / "ml_early_warning.png", dpi=200)
    print("\nsaved models/, docs/figures/ml_confusion.png and docs/figures/ml_early_warning.png")


if __name__ == "__main__":
    main()
