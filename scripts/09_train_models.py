"""AI stage: train the models on the twin's dataset and compare them with ordinary gauge alarms.

Data  : data/synthetic/gentwin_dataset.csv (run 08_generate_dataset.py first)
Models: XGBoost (twin/ml.py; chosen in the 8-model comparison, docs/model_comparison.md) on the physics-informed
        features of twin/features.py; the readings-to-Critical regressor stays scikit-learn HistGradientBoosting
        1) health class   Normal / Warning / High / Critical
        2) fault type     which of the 10 faults (from High onwards)
        3) steps to Critical  how many readings are left before the fault turns Critical (the predictive part)
        each trained twice: logbook gauges only (what ARC Gloria has) and logbook + 3 extra sensors
Test  : 25% of the episodes, never seen in training (split by episode, same share of every fault)
Alarm rule (v3): chosen on a VALIDATION set (25% of the training episodes), never on the test set:
        an alarm = the AI's chance of High or Critical is above a threshold for n readings in a row.
        Rule: fewest false alarms, while warning at least a day ahead no less often (minus 5 points)
        than the original rule (top class High or Critical, 3 readings in a row). The test set is used once.
Early warning: an alarm counts as a warning only if it comes after the fault started; an alarm before the fault
        started (or on a healthy machine) is a false alarm.
Compared with: alarms on the ship's own normal operating ranges (what a crew watching the gauges would get)
Output: models/*.joblib, data/processed/ml_results.csv, data/processed/ml_early_warning.csv,
        data/processed/ml_alarm_rule.csv, docs/figures/ml_confusion.png, docs/figures/ml_early_warning.png

Run from the project folder:
    python scripts/09_train_models.py
"""
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score, mean_absolute_error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import CLASSES, FAULTS  # noqa: E402
from twin.features import gauge_sets, make_features  # noqa: E402
from twin.ml import classifier  # noqa: E402

MODELS = ROOT / "models"
SEED = 0
ALARM_RUN = 3                 # original rule: an alarm needs 3 readings in a row (filters single bad readings)
WARN_AHEAD = 24               # "early" = at least 24 readings (about a day) before Critical
RULES = {"Exhaust_Temp": (None, 360), "Water_Temp": (None, 95), "Oil_Temp": (None, 105), "Oil_Pressure": (40, None),
         "Fuel_Pressure": (25, None), "Battery_Voltage": (24, None), "RPM": (1795, 1810), "Frequency": (59.5, 60.5)}
VAL_SHARE = 0.25
RUN_GRID = [3, 4, 6, 8, 12]
THRESHOLD_GRID = [None, 0.6, 0.7, 0.8, 0.9]   # None = original rule: the AI's top class is High or Critical
MAX_DAY_AHEAD_DROP = 0.05
GAUGE = "Gauge alarms (ARC normal ranges)"


def _episode_split(ep_fault, rng, share):
    picked = []
    for _, g in ep_fault.groupby(ep_fault):
        ids = g.index.to_numpy()
        picked += list(rng.choice(ids, size=round(share * len(ids)), replace=False))
    return picked


def split_episodes(d):
    """Test = 25% of the episodes of each fault. The v2 episodes are split exactly as before (seed 0); the extra
    healthy episodes of v3 get their own split (seed 1) and the v4 episodes theirs (seed 3; seed 2 is the validation
    split), so adding episodes never moves an earlier episode between train and test."""
    ep = d.groupby("episode").agg(fault=("fault", "first"), batch=("batch", "first"))
    test = []
    for batch, seed in (("v2", SEED), ("extra_healthy", SEED + 1), ("v4_extra", SEED + 3)):
        part = ep[ep.batch == batch].fault
        if len(part):
            test += _episode_split(part, np.random.default_rng(seed), 0.25)
    return d.episode.isin(test).to_numpy()


def split_validation(d, test):
    """Validation = 25% of the TRAINING episodes of each fault (used only to choose the alarm rule)."""
    ep = d[~test].groupby("episode").fault.first()
    return d.episode.isin(_episode_split(ep, np.random.default_rng(SEED + 2), VAL_SHARE)).to_numpy()


def model(kind, sensor_set=None):
    """Classifiers: XGBoost with the settings chosen in the comparison (twin/ml.py). Regressor: HistGradientBoosting."""
    if kind == "clf":
        return classifier(sensor_set)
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


def alarm_flags(proba, classes, threshold):
    """Reading-level alarm flag from the health model's class probabilities."""
    if threshold is None or pd.isna(threshold):
        return np.isin(np.array(classes)[proba.argmax(1)], ["High", "Critical"])
    return proba[:, classes.index("High")] + proba[:, classes.index("Critical")] >= threshold


def early_warning(d, sel, systems):
    """Per episode of d[sel] and per system {name: (flag, n)}: first alarm, lead time and false alarms.

    false_alarm: an alarm on a healthy episode, or one that came before the fault started.
    alarm_step : first alarm AFTER the fault started (alarms before it do not count as a warning).
    lead       : readings between that alarm and Critical (positive = warned before Critical).
    """
    rows = []
    for ep, g in d[sel].groupby("episode"):
        fault = g.fault.iloc[0]
        steps = g.step.to_numpy()
        crit = g.step[g.health_class == "Critical"].min() if (g.health_class == "Critical").any() else np.nan
        onset = g.step[g.severity > 0].min() if fault != "NONE" else np.nan
        for name, (flag, n) in systems.items():
            fl = flag[g.index]
            first = first_run(fl, steps, n)
            if fault == "NONE":
                false_alarm, a = not np.isnan(first), np.nan
            else:
                false_alarm = bool(first < onset)
                a = first_run(fl & (steps >= onset), steps, n)
            rows.append({"episode": ep, "fault": fault, "system": name, "critical_step": crit, "onset_step": onset,
                         "first_alarm_step": first, "alarm_step": a,
                         "lead": crit - a if not np.isnan(a) and not np.isnan(crit) else np.nan, "false_alarm": false_alarm})
    return pd.DataFrame(rows)


def summarise(ew):
    faulty = ew[(ew.fault != "NONE") & ew.critical_step.notna()]
    healthy = ew[ew.fault == "NONE"]
    s = faulty.groupby("system", sort=False).agg(episodes=("episode", "count"),
                                                 warned_before_critical=("lead", lambda x: float((x > 0).mean())),
                                                 warned_a_day_ahead=("lead", lambda x: float((x >= WARN_AHEAD).mean())),
                                                 median_lead_readings=("lead", "median"))
    s["healthy_episodes"] = healthy.groupby("system").size()
    s["healthy_with_false_alarm"] = healthy.groupby("system").false_alarm.mean()
    s["faulty_alarm_before_onset"] = ew[ew.fault != "NONE"].groupby("system").false_alarm.mean()
    s["any_false_alarm"] = ew.groupby("system").false_alarm.mean()
    return s


def choose_rule(d, X, y, fit_rows, val, set_name):
    """Fit the health model on training-minus-validation episodes and pick the alarm rule on the validation episodes."""
    m = model("clf", set_name).fit(X[fit_rows], y[fit_rows])
    proba, classes = m.predict_proba(X[val]), list(m.classes_)
    cands = []
    for thr in THRESHOLD_GRID:
        flag = np.zeros(len(d), dtype=bool)
        flag[val] = alarm_flags(proba, classes, thr)
        for n in RUN_GRID:
            s = summarise(early_warning(d, val, {"r": (flag, n)})).iloc[0]
            cands.append({"sensors": set_name, "threshold": thr, "run": n, "warned_before_critical": s.warned_before_critical,
                          "warned_a_day_ahead": s.warned_a_day_ahead, "median_lead": s.median_lead_readings,
                          "healthy_with_false_alarm": s.healthy_with_false_alarm,
                          "faulty_alarm_before_onset": s.faulty_alarm_before_onset, "any_false_alarm": s.any_false_alarm})
    c = pd.DataFrame(cands)
    base = c[c.threshold.isna() & (c.run == ALARM_RUN)].iloc[0]
    ok = c[c.warned_a_day_ahead >= base.warned_a_day_ahead - MAX_DAY_AHEAD_DROP - 1e-9]
    best = ok.sort_values(["any_false_alarm", "warned_a_day_ahead", "run"], ascending=[True, False, True]).iloc[0]
    c["chosen"] = (c.threshold.fillna(-1) == (-1 if pd.isna(best.threshold) else best.threshold)) & (c.run == best.run)
    c["original_rule"] = c.threshold.isna() & (c.run == ALARM_RUN)
    rule = {"threshold": None if pd.isna(best.threshold) else float(best.threshold), "run": int(best.run)}
    return rule, c


def rule_text(rule):
    head = "top class High/Critical" if rule["threshold"] is None else f"chance of High+Critical >= {rule['threshold']:.1f}"
    return f"{head}, {rule['run']} readings in a row"


def main():
    d = pd.read_csv(ROOT / "data/synthetic/gentwin_dataset.csv", low_memory=False)
    if "batch" not in d:
        d["batch"] = "v2"
    test = split_episodes(d)
    val = split_validation(d, test)
    n_ep = lambda m: d[m].episode.nunique()  # noqa: E731
    healthy = d.fault == "NONE"
    print(f"Episodes: {d.episode.nunique()}  (train {n_ep(~test)} of which validation {n_ep(val)}, test {n_ep(test)}); "
          f"healthy episodes: train {n_ep(~test & healthy)}, test {n_ep(test & healthy)}; "
          f"rows: train {int((~test).sum()):,}, test {int(test.sum()):,}\n")
    MODELS.mkdir(exist_ok=True)
    results, conf, grids, rules = [], {}, [], {}
    systems = {GAUGE: (rule_alarm(d), ALARM_RUN)}
    for set_name, gauges in gauge_sets().items():
        X = make_features(d, "episode", gauges)
        cols = list(X.columns)
        tag = set_name.replace("+", "_plus")

        # 1) health class; the alarm rule is chosen on validation episodes first
        y = d.health_class.to_numpy()
        rule, grid = choose_rule(d, X, y, ~test & ~val, val, set_name)
        rules[set_name] = rule
        grids.append(grid)
        m = model("clf", set_name).fit(X[~test], y[~test])
        p = m.predict(X[test])
        conf[set_name] = confusion_matrix(y[test], p, labels=CLASSES, normalize="true")
        results.append({"model": "health class", "sensors": set_name, "balanced_accuracy": balanced_accuracy_score(y[test], p),
                        "macro_F1": f1_score(y[test], p, average="macro"),
                        **{f"recall_{c}": conf[set_name][i, i] for i, c in enumerate(CLASSES)}})
        joblib.dump({"model": m, "features": cols, "gauges": gauges, "alarm": rule, "algorithm": "XGBoost"},
                    MODELS / f"health_{tag}.joblib")
        proba_all, classes = m.predict_proba(X), list(m.classes_)
        systems[f"AI, {set_name}, original rule"] = (alarm_flags(proba_all, classes, None), ALARM_RUN)
        systems[f"AI, {set_name}"] = (alarm_flags(proba_all, classes, rule["threshold"]), rule["run"])

        # 2) fault type (rows from High onwards, plus healthy episodes)
        sel = (d.severity >= 1 / 3) | (d.fault == "NONE")
        yf = d.fault.to_numpy()
        mf = model("clf", set_name).fit(X[sel & ~test], yf[sel & ~test])
        pf = mf.predict(X[sel & test])
        results.append({"model": "fault type", "sensors": set_name,
                        "balanced_accuracy": balanced_accuracy_score(yf[sel & test], pf),
                        "macro_F1": f1_score(yf[sel & test], pf, average="macro"),
                        **{f"recall_{f}": float(np.mean(pf[yf[sel & test] == f] == f)) for f in ["NONE"] + list(FAULTS)}})
        joblib.dump({"model": mf, "features": cols, "gauges": gauges}, MODELS / f"fault_{tag}.joblib")

        # 3) readings left until Critical (rows of faulty episodes in Warning or High)
        sr = (d.severity > 0) & (d.severity < 2 / 3)
        yr = np.minimum(d.steps_to_critical.to_numpy(), 300.0)
        mr = model("reg").fit(X[sr & ~test], yr[sr & ~test])
        pr = mr.predict(X[sr & test])
        base = np.median(yr[sr & ~test])
        results.append({"model": "readings to Critical", "sensors": set_name,
                        "MAE_readings": mean_absolute_error(yr[sr & test], pr),
                        "MAE_if_always_median": mean_absolute_error(yr[sr & test], np.full(len(pr), base))})
        joblib.dump({"model": mr, "features": cols, "gauges": gauges}, MODELS / f"rul_{tag}.joblib")

    res = pd.DataFrame(results)
    res.round(3).to_csv(ROOT / "data/processed/ml_results.csv", index=False)
    print("RESULTS ON THE TEST EPISODES")
    h = res[res.model == "health class"][["sensors", "balanced_accuracy", "macro_F1"] + [f"recall_{c}" for c in CLASSES]]
    print("1) Health class\n" + h.round(2).to_string(index=False))
    f = res[res.model == "fault type"][["sensors", "balanced_accuracy", "macro_F1"] + [f"recall_{x}" for x in ["NONE"] + list(FAULTS)]]
    print("\n2) Fault type (from High onwards)\n" + f.round(2).to_string(index=False))
    r = res[res.model == "readings to Critical"][["sensors", "MAE_readings", "MAE_if_always_median"]]
    print("\n3) Readings left until Critical (Warning and High rows)\n" + r.round(1).to_string(index=False))

    g = pd.concat(grids, ignore_index=True)
    g.round(3).to_csv(ROOT / "data/processed/ml_alarm_rule.csv", index=False)
    print("\n4) Alarm rule chosen on the VALIDATION episodes (fewest false alarms; warned a day ahead at most "
          f"{100 * MAX_DAY_AHEAD_DROP:.0f} points less often than the original rule)")
    show = g[g.chosen | g.original_rule][["sensors", "threshold", "run", "warned_a_day_ahead", "healthy_with_false_alarm",
                                           "faulty_alarm_before_onset", "any_false_alarm", "chosen"]]
    print(show.round(2).to_string(index=False))
    for s, rule in rules.items():
        print(f"   {s}: {rule_text(rule)}")

    ew = early_warning(d, test, systems)
    ew.to_csv(ROOT / "data/processed/ml_early_warning.csv", index=False)
    summ = summarise(ew)
    print("\n5) Early warning on the TEST episodes (alarm before the fault started = false alarm, not a warning)")
    print(summ.round(2).to_string())
    faulty = ew[(ew.fault != "NONE") & ew.critical_step.notna()]
    by_fault = (faulty.assign(ahead=faulty.lead >= WARN_AHEAD).groupby(["fault", "system"]).ahead.mean().unstack())
    by_fault = by_fault[[GAUGE, "AI, logbook", "AI, logbook+3"]]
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
    colors = {GAUGE: "#6b6a64", "AI, logbook": "#2a78d6", "AI, logbook+3": "#eb6834"}
    labels = {GAUGE: "Gauge alarms (ship's normal ranges)", "AI, logbook": "AI, logbook gauges",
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
    print("\nsaved models/, data/processed/ml_alarm_rule.csv, docs/figures/ml_confusion.png and docs/figures/ml_early_warning.png")


if __name__ == "__main__":
    main()
