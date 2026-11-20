"""AI stage, part 1d: detailed test metrics and confusion matrices for every model of the 8-model comparison.

Uses the models that 09b_compare_models.py already trained and saved (data/processed/ml_comparison_checkpoints/),
so nothing is trained again; it only predicts the TEST episodes (the same split as 09 and 09b) and counts.

For each model and sensor set:
  * accuracy          share of all test readings put in the right class
  * balanced accuracy mean of the four recalls (each class counts the same; the selection metric of 09b)
  * per class (Normal, Warning, High, Critical): precision, recall, F1 and support (number of true readings)
  * macro average (every class counts the same) and weighted average (classes weighted by their size)
  * confusion matrix: counts, and the share of each true class (rows add up to 100%)

Outputs
  data/processed/ml_model_metrics_detailed.csv     one row per model x sensor set x class (+ averages)
  data/processed/ml_model_confusion_matrices.csv   counts of every confusion matrix
  docs/figures/ml_confusion_all_logbook.png, docs/figures/ml_confusion_all_logbook_plus3.png
  docs/model_metrics_detailed.md                   all tables

Run from the project folder (after RUN_MODEL_COMPARISON.bat has finished):
    python scripts/09d_model_metrics.py        (a few minutes; office PC: about 2-3 GB of memory)
"""
try:   # same import order as 09b (LightGBM first on Windows)
    import lightgbm  # noqa: F401
except Exception:  # noqa: BLE001
    pass
import importlib.util
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, precision_recall_fscore_support

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import CLASSES  # noqa: E402
from twin.features import gauge_sets, make_features  # noqa: E402

# 09b defines the model wrappers; the saved models refer to them, so load that module and expose its classes
_spec = importlib.util.spec_from_file_location("compare09b", ROOT / "scripts/09b_compare_models.py")
M = importlib.util.module_from_spec(_spec)
sys.argv = [sys.argv[0]]                 # 09b reads its own options from the command line
_spec.loader.exec_module(M)
import __main__  # noqa: E402

for _name in ("Encoded", "Oversampled", "SeqCNN", "CNNNet"):
    if hasattr(M, _name):
        setattr(__main__, _name, getattr(M, _name))

MODELS = ["XGBoost", "Random Forest", "LightGBM", "Extra Trees", "HistGradientBoosting", "1D-CNN", "MLP",
          "Logistic Regression"]
CKPT = ROOT / "data/processed/ml_comparison_checkpoints"
PLATFORM = "Platform model (09)"   # models/health_*.joblib, the model the platform uses (XGBoost since 20 Nov 2026)
OUT_METRICS = ROOT / "data/processed/ml_model_metrics_detailed.csv"
OUT_CM = ROOT / "data/processed/ml_model_confusion_matrices.csv"
OUT_MD = ROOT / "docs/model_metrics_detailed.md"
OUT_BY_FAULT = ROOT / "data/processed/ml_model_critical_by_fault.csv"


def main():
    d = pd.read_csv(ROOT / "data/synthetic/gentwin_dataset.csv", low_memory=False)
    if "batch" not in d:
        d["batch"] = "v2"
    test = M.T9.split_episodes(d)
    test_rows = np.flatnonzero(test)
    y = d.health_class.to_numpy()[test_rows]
    faults = d.fault.to_numpy()[test_rows]
    print(f"Test episodes {d[test].episode.nunique()}, readings {len(test_rows):,}: "
          + ", ".join(f"{c} {int((y == c).sum()):,}" for c in CLASSES))
    metrics, cms, summary, by_fault = [], [], [], []
    for set_name, gauges in gauge_sets().items():
        tag = set_name.replace("+", "_plus")
        print(f"\n=== {set_name} ===")
        X = make_features(d, "episode", gauges).astype(np.float32)
        M.build_sequences(d, gauges)
        for name in MODELS + [PLATFORM]:
            f = (ROOT / f"models/health_{tag}.joblib") if name == PLATFORM else CKPT / tag / f"final_{M.safe(name)}.joblib"
            if not f.exists():
                print(f"  {name}: no saved model ({f.name}), skipped")
                continue
            mdl = joblib.load(f)
            if name == PLATFORM:     # the file of 09_train_models.py holds the model and its feature list
                mdl = mdl["model"]
            proba = mdl.predict_proba(M.model_input(name, X, test_rows))
            pred = np.asarray(mdl.classes_)[proba.argmax(1)]
            p, r, f1, s = precision_recall_fscore_support(y, pred, labels=CLASSES, zero_division=0)
            for i, c in enumerate(CLASSES):
                metrics.append({"sensors": set_name, "model": name, "class": c, "precision": p[i], "recall": r[i],
                                "f1": f1[i], "support": int(s[i])})
            for avg in ("macro", "weighted"):
                pa, ra, fa, _ = precision_recall_fscore_support(y, pred, labels=CLASSES, average=avg, zero_division=0)
                metrics.append({"sensors": set_name, "model": name, "class": f"{avg} avg", "precision": pa, "recall": ra,
                                "f1": fa, "support": len(y)})
            acc, bacc = accuracy_score(y, pred), balanced_accuracy_score(y, pred)
            summary.append({"sensors": set_name, "model": name, "accuracy": acc, "balanced_accuracy": bacc,
                            "macro_precision": metrics[-2]["precision"], "macro_recall": metrics[-2]["recall"],
                            "macro_f1": metrics[-2]["f1"], "weighted_f1": metrics[-1]["f1"]})
            crit = y == "Critical"
            for fault, g in pd.DataFrame({"fault": faults[crit], "pred": pred[crit]}).groupby("fault"):
                by_fault.append({"sensors": set_name, "model": name, "fault": fault, "critical_readings": len(g),
                                 "called_Normal": int((g.pred == "Normal").sum()),
                                 "caught_High_or_Critical": int(g.pred.isin(["High", "Critical"]).sum())})
            cm = confusion_matrix(y, pred, labels=CLASSES)
            for i, t in enumerate(CLASSES):
                for j, q in enumerate(CLASSES):
                    cms.append({"sensors": set_name, "model": name, "true": t, "predicted": q, "count": int(cm[i, j])})
            print(f"  {name:<21} accuracy {acc:.3f}  balanced {bacc:.3f}  macro F1 {metrics[-2]['f1']:.3f}")
            del mdl
    met, cm, summ = pd.DataFrame(metrics), pd.DataFrame(cms), pd.DataFrame(summary)
    met.round(4).to_csv(OUT_METRICS, index=False)
    cm.to_csv(OUT_CM, index=False)
    bf = pd.DataFrame(by_fault)
    bf["caught_pct"] = (100 * bf.caught_High_or_Critical / bf.critical_readings).round(1)
    bf.to_csv(OUT_BY_FAULT, index=False)
    for s in ("logbook", "logbook+3"):
        x = bf[(bf.sensors == s) & (bf.model == "XGBoost")]
        print(f"\nXGBoost, {s}: true Critical readings called Normal, by fault: "
              + ", ".join(f"{r.fault} {r.called_Normal}" for r in x.itertuples() if r.called_Normal) + f" (total {x.called_Normal.sum()})")
    plots(cm)
    report(met, cm, summ, bf)
    print(f"\nsaved {OUT_METRICS.relative_to(ROOT)}, {OUT_CM.relative_to(ROOT)}, {OUT_MD.relative_to(ROOT)} and "
          "docs/figures/ml_confusion_all_*.png")


def matrix(cm, s, name):
    t = cm[(cm.sensors == s) & (cm.model == name)].pivot(index="true", columns="predicted", values="count")
    return t.reindex(index=CLASSES, columns=CLASSES).to_numpy()


def plots(cm):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("seq", ["#f7f7f5", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
    plt.rcParams.update({"font.size": 8})
    for s in ("logbook", "logbook+3"):
        names = [m for m in MODELS if ((cm.sensors == s) & (cm.model == m)).any()]
        fig, axes = plt.subplots(2, 4, figsize=(14, 7.2))
        for ax, name in zip(axes.ravel(), names):
            c = matrix(cm, s, name)
            share = c / c.sum(1, keepdims=True)
            ax.imshow(share, cmap=cmap, vmin=0, vmax=1)
            for i in range(4):
                for j in range(4):
                    ax.text(j, i, f"{100 * share[i, j]:.0f}%\n{c[i, j]:,}", ha="center", va="center", fontsize=7,
                            color="white" if share[i, j] > 0.5 else "#2b2a27")
            ax.set_xticks(range(4), CLASSES, rotation=25)
            ax.set_yticks(range(4), CLASSES)
            ax.set_title(name, fontsize=9.5, loc="left")
            ax.set_xlabel("AI says")
            ax.set_ylabel("Truth")
        for ax in axes.ravel()[len(names):]:
            ax.axis("off")
        fig.suptitle(f"Confusion matrices on the test episodes ({'logbook gauges' if s == 'logbook' else 'logbook + 3 extra sensors'}); "
                     "rows = truth, % of each true class and count", fontsize=10, x=0.01, ha="left")
        fig.tight_layout()
        fig.savefig(ROOT / f"docs/figures/ml_confusion_all_{s.replace('+', '_plus')}.png", dpi=170)
        plt.close(fig)


def report(met, cm, summ, bf):
    L = ["# Detailed test metrics of the 8 models", "",
         "Made by `scripts/09d_model_metrics.py` from the models trained by `09b_compare_models.py` (nothing retrained). "
         "Test episodes only (the same split as `09_train_models.py`). Numbers: `data/processed/ml_model_metrics_detailed.csv` "
         "and `ml_model_confusion_matrices.csv`.", "",
         "* **Accuracy**: share of all readings in the right class. Most readings are Normal or Warning, so it favours "
         "the big classes.",
         "* **Balanced accuracy**: mean recall of the 4 classes, each class counts the same (the selection metric).",
         "* **Precision** of a class: of the readings the AI put in that class, the share that really are that class.",
         "* **Recall** of a class: of the readings that really are that class, the share the AI found.",
         "* **F1**: one number for precision and recall together (their harmonic mean).",
         "* **Macro average**: every class counts the same. **Weighted average**: classes weighted by their size.", ""]
    for s in ("logbook", "logbook+3"):
        L += [f"## {'Logbook gauges' if s == 'logbook' else 'Logbook + 3 extra sensors'}", "",
              "| Model | Accuracy | Balanced accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |",
              "|---|---|---|---|---|---|---|"]
        for _, r in summ[summ.sensors == s].iterrows():
            L.append(f"| {r.model} | {r.accuracy:.3f} | {r.balanced_accuracy:.3f} | {r.macro_precision:.3f} | "
                     f"{r.macro_recall:.3f} | {r.macro_f1:.3f} | {r.weighted_f1:.3f} |")
        L.append("")
        for name in summ[summ.sensors == s].model:
            m = met[(met.sensors == s) & (met.model == name)]
            c = matrix(cm, s, name)
            L += [f"### {name} ({s})", "", "| Class | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
            for _, r in m.iterrows():
                L.append(f"| {r['class']} | {r.precision:.3f} | {r.recall:.3f} | {r.f1:.3f} | {int(r.support):,} |")
            L += ["", "Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):", "",
                  "| Truth \\ AI says | " + " | ".join(CLASSES) + " |", "|---|" + "---|" * len(CLASSES)]
            for i, t in enumerate(CLASSES):
                cells = [f"{c[i, j]:,} ({100 * c[i, j] / c[i].sum():.0f}%)" for j in range(len(CLASSES))]
                L.append(f"| **{t}** | " + " | ".join(cells) + " |")
            L.append("")
        L += [f"![Confusion matrices]({'figures/ml_confusion_all_' + s.replace('+', '_plus') + '.png'})", ""]
    L += ["## Which Critical readings are missed? (true Critical readings, by fault)", "",
          "Share of each fault's true Critical readings that the model calls High or Critical (caught), and how many it "
          "calls Normal. Numbers: `data/processed/ml_model_critical_by_fault.csv`.", ""]
    faults = sorted(bf.fault.unique())
    for s in ("logbook", "logbook+3"):
        L += [f"**{s}** (caught %; called Normal in brackets)", "",
              "| Model | " + " | ".join(faults) + " |", "|---|" + "---|" * len(faults)]
        for name in summ[summ.sensors == s].model:
            x = bf[(bf.sensors == s) & (bf.model == name)].set_index("fault")
            L.append(f"| {name} | " + " | ".join(f"{x.caught_pct[f]:.0f}% ({x.called_Normal[f]})" for f in faults) + " |")
        L.append("")
    OUT_MD.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
