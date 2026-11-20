"""AI stage, part 1b: compare 8 machine-learning models for the health-class task and pick one in a fair way.

This script only COMPARES. It does not change 09_train_models.py, the dataset, or the platform's models.
The winner is saved separately as models/health_<sensorset>_best.joblib.

Same data, features and split as 09_train_models.py (imported from it, so they cannot drift apart):
  data/synthetic/gentwin_dataset.csv, features of twin/features.py, test = 25% of the episodes of every fault.
  The test episodes are used ONCE, at the end. Nothing is chosen on them.

Models (class balancing in brackets)
  1 Logistic Regression   linear baseline, with scaling                  (class_weight="balanced")
  2 Random Forest         many deep trees on random parts of the data    (class_weight="balanced")
  3 Extra Trees           like Random Forest, more random splits         (class_weight="balanced")
  4 HistGradientBoosting  trees added one by one, each fixing the last   (class_weight="balanced")  <- current model
  5 LightGBM              another gradient-boosting library             (class_weight="balanced")
  6 XGBoost               another gradient-boosting library             (balanced sample weights)
  7 MLP                   small neural network on the same features     (classes balanced by random oversampling;
                                                                          sklearn's MLP has no class weights)
  8 1D-CNN                small neural network that reads the last 24 readings itself (PyTorch, CPU)
                          (class-weighted loss). Input per reading: each gauge minus the healthy twin, the same
                          minus its start-of-record level, and the load. It learns its own time features instead of
                          the hand-made ones (rolling means, trend).

Fair selection (all decided before any result was seen)
  * Tuning: random search, the same number of settings for every model (N_ITER, at most 10), scored with
    GroupKFold (5 folds, groups = episodes) on the TRAINING episodes only. Implemented as an explicit loop over
    sklearn's ParameterSampler + GroupKFold (what RandomizedSearchCV does inside), so that per-episode
    false alarms can be scored too.
  * Inside cross-validation each model is fitted on every 3rd reading (runtime and memory on a small laptop);
    it is always scored on ALL readings of the held-out fold. The final models use all training readings.
  * Main task: health class. Selection metric: mean balanced accuracy over the 5 folds (best setting of each model).
    Models within TIE_BA (0.01) of the best are a tie; ties are broken, in this order, by mean Critical recall,
    then fewer healthy validation episodes with a false alarm (original rule: top class High/Critical, 3 in a row),
    then faster inference.
  * Then every tuned model is refitted on all training episodes and tested ONCE on the test episodes.
  * The top 3 (by the cross-validation ranking, not by test) also get the early-warning test exactly as
    09_train_models.py (alarm rule chosen on validation episodes; only alarms after fault onset count) and the
    fault-type task. Gauge alarms (ARC normal ranges) are the non-ML reference.

Outputs
  data/processed/ml_model_comparison.csv          cross-validation and test results, every model
  data/processed/ml_model_comparison_trials.csv   every setting x fold tried (the full record)
  data/processed/ml_model_comparison_log.txt      this script's console output
  docs/figures/ml_model_comparison.png            test balanced accuracy, logbook vs logbook+3
  docs/model_comparison.md                        report: tables, the winner and why
  models/health_<sensorset>_best.joblib           the winner of each sensor set (NOT used by the platform)

Run from the project folder (after 08 and 09):
    python scripts/09b_compare_models.py            (both sensor sets one after the other: many hours)
  or, on a PC with 4+ cores and 8 GB RAM, the two sensor sets in parallel (two windows), then merge:
    python scripts/09b_compare_models.py --set logbook
    python scripts/09b_compare_models.py --set logbook+3
    python scripts/09b_compare_models.py --merge
    python scripts/09b_compare_models.py --quick    (v2 episodes, 2 settings, 2 folds: only to test the script)
  Not for the 4 GB laptop: the 570,000-reading dataset needs about 2-3 GB per run.
  Easiest: double-click RUN_MODEL_COMPARISON.bat in the project folder (runs overnight, no internet needed).

Resume: every finished fold, refit and top-3 check is saved at once in data/processed/ml_comparison_checkpoints/.
If the run stops (power cut, crash, window closed), start it again with the same command: finished work is
loaded from the checkpoints and the run continues where it stopped (at most one fold is repeated). Delete that
folder only to start again from zero.
"""
try:   # Windows: LightGBM must be loaded before scikit-learn and XGBoost, otherwise its OpenMP runtime clashes and
    import lightgbm  # noqa: F401  # LightGBM crashes with "access violation" (tested 19 Nov 2026, lightgbm 4.7.0).
except Exception:  # noqa: BLE001
    pass
try:
    import torch
    import torch.nn as _nn

    class CNNNet(_nn.Module):
        """Two 1D convolutions over the last 24 readings; average over the window + the latest step -> classes."""

        def __init__(self, c_in, ch, k, dropout, n_out):
            super().__init__()
            self.conv = _nn.Sequential(_nn.Conv1d(c_in, ch, k, padding=k // 2), _nn.ReLU(),
                                       _nn.Conv1d(ch, ch, k, padding=k // 2), _nn.ReLU())
            self.drop = _nn.Dropout(dropout)
            self.out = _nn.Linear(2 * ch, n_out)

        def forward(self, x):                      # x: (n, 24, c) -> (n, c, 24)
            h = self.conv(x.transpose(1, 2))
            h = torch.cat([h.mean(2), h[:, :, -1]], 1)
            return self.out(self.drop(h))
except Exception:  # noqa: BLE001
    torch = None
import importlib.util
import os
import io
import json
import platform
import sys
import time
import warnings
from contextlib import redirect_stdout
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score, recall_score
from sklearn.model_selection import GroupKFold, ParameterSampler
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import CLASSES, FAULTS  # noqa: E402
from twin.features import gauge_sets, healthy_expectation, make_features  # noqa: E402

_spec = importlib.util.spec_from_file_location("train09", ROOT / "scripts/09_train_models.py")
T9 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T9)

QUICK = "--quick" in sys.argv
ONLY_SET = sys.argv[sys.argv.index("--set") + 1] if "--set" in sys.argv else None   # run one sensor set (in parallel)
MERGE = "--merge" in sys.argv                                                          # combine the two parallel runs
N_ITER = 2 if QUICK else 6            # same for every model; the brief allows at most 10 (see the report for why 6)
N_FOLDS = 2 if QUICK else 5
CV_EVERY = 3                          # fit on every 3rd reading inside cross-validation only
TIE_BA = 0.01
N_JOBS = 2
SEED = 0
WINDOW = 24

OUT_CSV = ROOT / "data/processed/ml_model_comparison.csv"
OUT_TRIALS = ROOT / "data/processed/ml_model_comparison_trials.csv"
OUT_LOG = ROOT / "data/processed/ml_model_comparison_log.txt"
OUT_FIG = ROOT / "docs/figures/ml_model_comparison.png"
OUT_MD = ROOT / "docs/model_comparison.md"
if QUICK:   # never overwrite the real record with a quick test
    OUT_CSV, OUT_TRIALS, OUT_LOG = (p.with_name(p.stem + "_quick" + p.suffix) for p in (OUT_CSV, OUT_TRIALS, OUT_LOG))
    OUT_FIG, OUT_MD = OUT_FIG.with_name("ml_model_comparison_quick.png"), OUT_MD.with_name("model_comparison_quick.md")

LOG = io.StringIO()


def say(*a):
    text = " ".join(str(x) for x in a)
    print(text, flush=True)
    LOG.write(text + "\n")


# ---------------------------------------------------------------- checkpoints (resume after a stop)

def ckpt_dir(set_name):
    d = ROOT / "data/processed/ml_comparison_checkpoints" / (set_name.replace("+", "_plus") + ("_quick" if QUICK else ""))
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe(name):
    return name.replace(" ", "_").replace("/", "_")


def write_json_atomic(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, default=float), encoding="utf-8")
    os.replace(tmp, path)


def dump_atomic(obj, path):
    tmp = path.with_suffix(path.suffix + ".tmp")
    joblib.dump(obj, tmp, compress=3)
    os.replace(tmp, path)


def load_fold_results(set_name):
    """Finished folds from earlier runs: {(model, setting, fold): row}."""
    f = ckpt_dir(set_name) / "cv_folds.jsonl"
    done = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:      # a line cut off by a power cut: that fold is simply run again
                continue
            done[(r["model"], r["setting"], r["fold"])] = r
    return done


def append_fold_result(set_name, row):
    with open(ckpt_dir(set_name) / "cv_folds.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, default=float) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


# ---------------------------------------------------------------- model wrappers (one fit/predict_proba interface)

class Encoded(BaseEstimator, ClassifierMixin):
    """Wraps a model that needs integer labels (XGBoost), with balanced sample weights."""

    def __init__(self, base=None, balance=True):
        self.base, self.balance = base, balance

    def fit(self, X, y):
        self.le_ = LabelEncoder().fit(y)
        self.classes_ = self.le_.classes_
        w = compute_sample_weight("balanced", y) if self.balance else None
        self.model_ = clone(self.base).fit(X, self.le_.transform(y), sample_weight=w)
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(X)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(1)]


class Oversampled(BaseEstimator, ClassifierMixin):
    """Balances classes by random oversampling (for models without class weights, e.g. sklearn's MLP)."""

    def __init__(self, base=None, seed=SEED):
        self.base, self.seed = base, seed

    def fit(self, X, y):
        rng = np.random.default_rng(self.seed)
        y = np.asarray(y)
        n = max(np.sum(y == c) for c in np.unique(y))
        idx = np.concatenate([rng.choice(np.flatnonzero(y == c), n, replace=True) for c in np.unique(y)])
        rng.shuffle(idx)
        Xa = X.iloc[idx] if hasattr(X, "iloc") else X[idx]
        self.model_ = clone(self.base).fit(Xa, y[idx])
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(X)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(1)]


class SeqCNN(BaseEstimator, ClassifierMixin):
    """1D-CNN on the last 24 readings. X is a column of row positions into the shared sequence table SEQ."""

    def __init__(self, channels=32, kernel=5, dropout=0.2, lr=1e-3, epochs=5, batch=512, seed=SEED):
        self.channels, self.kernel, self.dropout, self.lr, self.epochs, self.batch, self.seed = \
            channels, kernel, dropout, lr, epochs, batch, seed

    def _windows(self, rows):
        pos = rows[:, None] + np.arange(-WINDOW + 1, 1)[None, :]
        pos = np.maximum(pos, SEQ["start"][rows][:, None])          # never look into the previous episode
        return (SEQ["x"][pos] - self.mu_) / self.sd_                 # (n, 24, channels)

    def _net(self, c_in, n_out):
        return CNNNet(c_in, self.channels, self.kernel, self.dropout, n_out)

    def fit(self, X, y):
        torch.manual_seed(self.seed)
        torch.set_num_threads(N_JOBS)
        rows = np.asarray(X).ravel().astype(np.int64)
        self.le_ = LabelEncoder().fit(y)
        self.classes_ = self.le_.classes_
        yi = self.le_.transform(y)
        sample = SEQ["x"][rows]
        self.mu_, self.sd_ = sample.mean(0), sample.std(0) + 1e-6
        self.net_ = self._net(SEQ["x"].shape[1], len(self.classes_))
        w = torch.tensor(compute_sample_weight("balanced", yi)[np.unique(yi, return_index=True)[1]], dtype=torch.float32)
        loss_fn = torch.nn.CrossEntropyLoss(weight=w)
        opt = torch.optim.Adam(self.net_.parameters(), lr=self.lr)
        rng = np.random.default_rng(self.seed)
        self.net_.train()
        for _ in range(self.epochs):
            order = rng.permutation(len(rows))
            for b in range(0, len(rows), self.batch):
                sel = order[b:b + self.batch]
                xb = torch.tensor(self._windows(rows[sel]), dtype=torch.float32)
                yb = torch.tensor(yi[sel], dtype=torch.long)
                opt.zero_grad()
                loss = loss_fn(self.net_(xb), yb)
                loss.backward()
                opt.step()
        return self

    def predict_proba(self, X):
        rows = np.asarray(X).ravel().astype(np.int64)
        self.net_.eval()
        out = []
        with torch.no_grad():
            for b in range(0, len(rows), 4096):
                xb = torch.tensor(self._windows(rows[b:b + 4096]), dtype=torch.float32)
                out.append(torch.softmax(self.net_(xb), 1).numpy())
        return np.concatenate(out)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(1)]


SEQ = {}


def build_sequences(d, gauges):
    """Per reading: gauge minus healthy twin, the same minus the episode's first-24 mean, and load/100."""
    exp = healthy_expectation(d["kW"].to_numpy())
    res = np.stack([d[g].to_numpy(dtype=float) - exp[g] for g in gauges], 1)
    first = d.groupby("episode").cumcount().to_numpy() < 24
    base = pd.DataFrame(np.where(first[:, None], res, np.nan)).groupby(d.episode.to_numpy()).transform("mean").to_numpy()
    x = np.concatenate([res, res - base, d["kW"].to_numpy(dtype=float)[:, None] / 100.0], 1).astype(np.float32)
    start = d.groupby("episode").cumcount().to_numpy()
    SEQ["x"] = np.nan_to_num(x)
    SEQ["start"] = np.arange(len(d)) - start


# ---------------------------------------------------------------- the 8 models and their search spaces

def available():
    out = {}
    for name in ("lightgbm", "xgboost", "torch"):
        try:
            if name == "torch" and torch is None:
                raise ImportError("torch did not import at start-up")
            out[name] = __import__(name)
        except Exception as e:  # noqa: BLE001
            out[name] = None
            say(f"  !! {name} could not be imported ({e.__class__.__name__}: {e}); its model is skipped.")
    return out


def candidates(libs):
    imp = SimpleImputer(strategy="median")
    m = {
        "Logistic Regression": (lambda p: make_pipeline(clone(imp), StandardScaler(), LogisticRegression(
            class_weight="balanced", max_iter=500, C=p["C"], random_state=SEED)),
            {"C": [0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0]}),
        "Random Forest": (lambda p: make_pipeline(clone(imp), RandomForestClassifier(
            class_weight="balanced", n_jobs=N_JOBS, random_state=SEED, **p)),
            {"n_estimators": [100, 200], "max_depth": [10, 16, 24], "min_samples_leaf": [5, 20, 50],
             "max_features": ["sqrt", 0.3]}),   # depth/leaf limits keep a forest on 426,000 readings under ~1 GB
        "Extra Trees": (lambda p: make_pipeline(clone(imp), ExtraTreesClassifier(
            class_weight="balanced", n_jobs=N_JOBS, random_state=SEED, **p)),
            {"n_estimators": [100, 200], "max_depth": [10, 16, 24], "min_samples_leaf": [5, 20, 50],
             "max_features": ["sqrt", 0.3]}),   # depth/leaf limits keep a forest on 426,000 readings under ~1 GB
        "HistGradientBoosting": (lambda p: HistGradientBoostingClassifier(
            class_weight="balanced", random_state=SEED, **p),
            {"max_iter": [150, 300, 500], "learning_rate": [0.03, 0.08, 0.15], "max_leaf_nodes": [15, 31, 63],
             "l2_regularization": [0.0, 1.0]}),
    }
    if libs["lightgbm"]:
        m["LightGBM"] = (lambda p: libs["lightgbm"].LGBMClassifier(
            class_weight="balanced", n_jobs=N_JOBS, random_state=SEED, verbose=-1, **p),
            {"n_estimators": [150, 300, 500], "learning_rate": [0.03, 0.08, 0.15], "num_leaves": [15, 31, 63],
             "subsample": [0.8, 1.0], "subsample_freq": [1], "colsample_bytree": [0.7, 1.0]})
    if libs["xgboost"]:
        m["XGBoost"] = (lambda p: Encoded(libs["xgboost"].XGBClassifier(
            tree_method="hist", n_jobs=N_JOBS, random_state=SEED, verbosity=0, **p)),
            {"n_estimators": [150, 300, 500], "learning_rate": [0.03, 0.08, 0.15], "max_depth": [4, 6, 8],
             "subsample": [0.8, 1.0], "colsample_bytree": [0.7, 1.0]})
    m["MLP"] = (lambda p: Oversampled(make_pipeline(clone(imp), StandardScaler(), MLPClassifier(
        early_stopping=True, max_iter=200, random_state=SEED, **p))),
        {"hidden_layer_sizes": [(64,), (128,), (64, 32), (128, 64)], "alpha": [1e-4, 1e-3, 1e-2],
         "learning_rate_init": [1e-3, 3e-3]})
    if libs["torch"]:
        m["1D-CNN"] = (lambda p: SeqCNN(**p),
                       {"channels": [16, 32, 48], "kernel": [3, 5], "dropout": [0.0, 0.2], "lr": [1e-3, 3e-3],
                        "epochs": [3, 5, 8]})
    return m


# ---------------------------------------------------------------- scoring

def healthy_false_alarm_share(d, rows, proba, classes):
    """Share of healthy episodes in `rows` with an alarm (original rule: top class High/Critical, 3 in a row)."""
    flag = np.zeros(len(d), dtype=bool)
    flag[rows] = T9.alarm_flags(proba, list(classes), None)
    eps = d.loc[rows][d.fault.to_numpy()[rows] == "NONE"]
    if eps.empty:
        return np.nan
    hits = [not np.isnan(T9.first_run(flag[g.index], g.step.to_numpy(), T9.ALARM_RUN)) for _, g in eps.groupby("episode")]
    return float(np.mean(hits))


def scores(y, p, proba=None, classes=None, d=None, rows=None):
    out = {"balanced_accuracy": balanced_accuracy_score(y, p), "macro_F1": f1_score(y, p, average="macro"),
           "critical_recall": recall_score(y, p, labels=["Critical"], average="macro", zero_division=0)}
    if proba is not None:
        out["healthy_false_alarm"] = healthy_false_alarm_share(d, rows, proba, classes)
    return out


def model_input(name, X, rows):
    return rows.reshape(-1, 1) if name == "1D-CNN" else X.iloc[rows]


def timed_proba(model, Xin):
    t = time.perf_counter()
    proba = model.predict_proba(Xin)
    return proba, (time.perf_counter() - t) / len(Xin) * 1000.0 * 1000.0    # milliseconds per 1,000 readings


METRICS = ["balanced_accuracy", "macro_F1", "critical_recall", "healthy_false_alarm", "infer_ms_per_1000"]


def cross_validate(name, build, space, d, X, y, train_rows, trials, set_name, done):
    groups = d.episode.to_numpy()[train_rows]
    folds = list(GroupKFold(n_splits=N_FOLDS).split(train_rows, groups=groups))
    settings = list(ParameterSampler(space, n_iter=N_ITER, random_state=SEED))
    best = None
    for k, params in enumerate(settings):
        per_fold, seconds, resumed = [], 0.0, 0
        pjson = json.dumps(params, default=str)
        for f, (tr, va) in enumerate(folds):
            old = done.get((name, k, f))
            if old is not None and old.get("params") == pjson:
                s = {m: old[m] for m in METRICS}
                seconds += old.get("fold_seconds", 0.0)
                resumed += 1
            else:
                t0 = time.perf_counter()
                fit_rows = train_rows[tr]
                fit_rows = fit_rows[d.step.to_numpy()[fit_rows] % CV_EVERY == 0]
                val_rows = train_rows[va]
                mdl = build(params).fit(model_input(name, X, fit_rows), y[fit_rows])
                proba, ms = timed_proba(mdl, model_input(name, X, val_rows))
                pred = np.asarray(mdl.classes_)[proba.argmax(1)]
                s = scores(y[val_rows], pred, proba, mdl.classes_, d, val_rows)
                s["infer_ms_per_1000"] = ms
                fs = time.perf_counter() - t0
                seconds += fs
                append_fold_result(set_name, {"sensors": set_name, "model": name, "setting": k, "params": pjson,
                                              "fold": f, **s, "fold_seconds": fs})
            per_fold.append(s)
            trials.append({"sensors": set_name, "model": name, "setting": k, "params": pjson, "fold": f, **s})
        agg = pd.DataFrame(per_fold)
        row = {"params": params, **{f"cv_{c}_mean": agg[c].mean() for c in agg}, **{f"cv_{c}_std": agg[c].std() for c in agg},
               "cv_minutes": seconds / 60}
        note = f", {resumed} fold(s) from checkpoint" if resumed else ""
        say(f"    {name:<21} setting {k + 1}/{len(settings)}: balanced acc {row['cv_balanced_accuracy_mean']:.3f} "
            f"± {row['cv_balanced_accuracy_std']:.3f}  ({row['cv_minutes']:.1f} min{note})  {pjson}")
        if best is None or row["cv_balanced_accuracy_mean"] > best["cv_balanced_accuracy_mean"]:
            best = row
    return best


def pick_winner(cv):
    """Selection rule fixed in advance: best mean CV balanced accuracy; ties (within TIE_BA) broken by Critical
    recall, then fewer healthy false alarms, then faster inference."""
    top = cv.cv_balanced_accuracy_mean.max()
    tied = cv[cv.cv_balanced_accuracy_mean >= top - TIE_BA].copy()
    tied = tied.sort_values(["cv_critical_recall_mean", "cv_healthy_false_alarm_mean", "cv_infer_ms_per_1000_mean"],
                            ascending=[False, True, True])
    return tied.iloc[0]["model"], list(tied.model)


# ---------------------------------------------------------------- main

def main():
    import sklearn
    say("GenTwin model comparison" + ("  [QUICK TEST RUN: not a result]" if QUICK else ""))
    say(f"Python {platform.python_version()} on {platform.system()} {platform.release()}")
    libs = available()
    vers = {"numpy": np.__version__, "pandas": pd.__version__, "scikit-learn": sklearn.__version__,
            **{k: (v.__version__ if v else "not installed") for k, v in libs.items()}}
    say("Library versions: " + ", ".join(f"{k} {v}" for k, v in vers.items()))
    say(f"Settings per model {N_ITER}, folds {N_FOLDS}, fit on every {CV_EVERY}rd reading inside CV, n_jobs {N_JOBS}, "
        f"seed {SEED}, tie margin {TIE_BA}")

    d = pd.read_csv(ROOT / "data/synthetic/gentwin_dataset.csv", low_memory=False)
    if "batch" not in d:
        d["batch"] = "v2"
    if QUICK:   # script test only: the v2 episodes (460), so it runs in minutes
        d = d[d.batch == "v2"].reset_index(drop=True)
    test = T9.split_episodes(d)
    train_rows, test_rows = np.flatnonzero(~test), np.flatnonzero(test)
    y = d.health_class.to_numpy()
    say(f"Episodes {d.episode.nunique()}: train {d[~test].episode.nunique()}, test {d[test].episode.nunique()} "
        f"(same split as 09_train_models.py); readings train {len(train_rows):,}, test {len(test_rows):,}\n")

    trials, rows_out, winners = [], [], {}
    gauge_flag = T9.rule_alarm(d)
    for set_name, gauges in gauge_sets().items():
        if ONLY_SET and set_name != ONLY_SET:
            continue
        say(f"=== Sensor set: {set_name} ({len(gauges)} gauges) ===")
        X = make_features(d, "episode", gauges).astype(np.float32)
        build_sequences(d, gauges)
        cands = candidates(libs)

        say(" 1) Tuning on the TRAINING episodes (GroupKFold by episode)")
        cv_rows = []
        done = load_fold_results(set_name)
        if done:
            say(f"  Resuming: {len(done)} finished fold(s) found in {ckpt_dir(set_name).relative_to(ROOT)}")
        for name, (build, space) in cands.items():
            best = cross_validate(name, build, space, d, X, y, train_rows, trials, set_name, done)
            cv_rows.append({"sensors": set_name, "model": name, **best})
        cv = pd.DataFrame(cv_rows).sort_values("cv_balanced_accuracy_mean", ascending=False)
        winner, tied = pick_winner(cv)
        winners[set_name] = winner
        say(f"\n  Cross-validation ranking ({set_name}):")
        for _, r in cv.iterrows():
            say(f"    {r.model:<21} balanced acc {r.cv_balanced_accuracy_mean:.3f} ± {r.cv_balanced_accuracy_std:.3f} | "
                f"Critical recall {r.cv_critical_recall_mean:.3f} | healthy false alarm {r.cv_healthy_false_alarm_mean:.3f} | "
                f"{r.cv_infer_ms_per_1000_mean:.1f} ms per 1,000 readings")
        say(f"  Within {TIE_BA} of the best (tie): {', '.join(tied)}  ->  WINNER ({set_name}): {winner}\n")

        say(" 2) Refit on all training episodes, test ONCE on the test episodes")
        fitted, ck = {}, ckpt_dir(set_name)
        for _, r in cv.iterrows():
            build = cands[r.model][0]
            f_model, f_res = ck / f"final_{safe(r.model)}.joblib", ck / f"final_{safe(r.model)}.json"
            pjson = json.dumps(r.params, default=str)
            res = json.loads(f_res.read_text(encoding="utf-8")) if f_res.exists() else None
            if res is not None and res.get("params") == pjson and f_model.exists():
                mdl = joblib.load(f_model)
                s, train_min, ms = res["scores"], res["train_minutes"], res["infer_ms_per_1000"]
                say(f"    ({r.model}: loaded from checkpoint)")
            else:
                t = time.perf_counter()
                mdl = build(r.params).fit(model_input(r.model, X, train_rows), y[train_rows])
                train_min = (time.perf_counter() - t) / 60
                proba, ms = timed_proba(mdl, model_input(r.model, X, test_rows))
                pred = np.asarray(mdl.classes_)[proba.argmax(1)]
                s = scores(y[test_rows], pred, proba, mdl.classes_, d, test_rows)
                dump_atomic(mdl, f_model)
                write_json_atomic(f_res, {"params": pjson, "scores": s, "train_minutes": train_min, "infer_ms_per_1000": ms})
            fitted[r.model] = mdl
            rows_out.append({**r.drop("params").to_dict(), "params": json.dumps(r.params, default=str),
                             "cv_rank": int(list(cv.model).index(r.model) + 1), "winner": r.model == winner,
                             **{f"test_{k}": v for k, v in s.items()}, "train_minutes": train_min,
                             "test_infer_ms_per_1000": ms})
            say(f"    {r.model:<21} test balanced acc {s['balanced_accuracy']:.3f}, macro F1 {s['macro_F1']:.3f}, "
                f"Critical recall {s['critical_recall']:.3f}, healthy false alarm {s['healthy_false_alarm']:.2f}, "
                f"train {train_min:.1f} min, {ms:.1f} ms per 1,000 readings")

        say("\n 3) Top 3 (by cross-validation): early warning as in 09_train_models.py, and the fault-type task")
        val = T9.split_validation(d, test)
        systems = {T9.GAUGE: (gauge_flag, T9.ALARM_RUN)}
        top3 = list(cv.model[:3])
        for name in top3:
            build, params = cands[name][0], cv.set_index("model").params[name]
            f_top = ck / f"top3_{safe(name)}.json"
            top = json.loads(f_top.read_text(encoding="utf-8")) if f_top.exists() else None
            if top is not None and top.get("params") == json.dumps(params, default=str):
                rule, fba = top["rule"], top["fault_type_balanced_accuracy"]
                say(f"    ({name}: alarm rule and fault-type result loaded from checkpoint)")
            else:
                mdl_val = build(params).fit(model_input(name, X, np.flatnonzero(~test & ~val)), y[~test & ~val])
                proba_val = mdl_val.predict_proba(model_input(name, X, np.flatnonzero(val)))
                rule = choose_rule_from_proba(d, val, proba_val, list(mdl_val.classes_))
                fba = None
                del mdl_val
            proba_all = fitted[name].predict_proba(model_input(name, X, np.arange(len(d))))
            cls = list(fitted[name].classes_)
            systems[f"{name}, original rule"] = (T9.alarm_flags(proba_all, cls, None), T9.ALARM_RUN)
            systems[f"{name}, tuned rule"] = (T9.alarm_flags(proba_all, cls, rule["threshold"]), rule["run"])
            if fba is None:
                sel = ((d.severity >= 1 / 3) | (d.fault == "NONE")).to_numpy()
                yf = d.fault.to_numpy()
                fr, te = np.flatnonzero(sel & ~test), np.flatnonzero(sel & test)
                mf = build(params).fit(model_input(name, X, fr), yf[fr])
                pf = mf.predict(model_input(name, X, te))
                fba = float(balanced_accuracy_score(yf[te], pf))
                del mf
                write_json_atomic(f_top, {"params": json.dumps(params, default=str), "rule": rule,
                                          "fault_type_balanced_accuracy": fba})
            for row in rows_out:
                if row["sensors"] == set_name and row["model"] == name:
                    row.update({"fault_type_balanced_accuracy": fba, "alarm_rule": T9.rule_text(rule)})
            say(f"    {name}: fault type balanced acc {fba:.3f}; alarm rule chosen on validation: {T9.rule_text(rule)}")
            if name == winner and not QUICK:
                payload = {"model": fitted[name], "features": list(X.columns), "gauges": gauges, "alarm": rule,
                           "name": name, "params": params, "sensor_set": set_name,
                           "selected_by": "best mean 5-fold GroupKFold balanced accuracy on training episodes; "
                                          f"ties within {TIE_BA} broken by Critical recall, healthy false alarms, speed",
                           "versions": vers}
                if name == "1D-CNN":
                    payload["note"] = "needs the sequence table built by build_sequences(); not a drop-in platform model"
                joblib.dump(payload, ROOT / f"models/health_{set_name.replace('+', '_plus')}_best.joblib")
        ew = T9.early_warning(d, test, systems)
        summ = T9.summarise(ew)
        say(summ.round(2).to_string())
        for system, r in summ.iterrows():
            rows_out.append({"sensors": set_name, "model": system, "stage": "early_warning_test",
                             **{f"ew_{k}": v for k, v in r.items()}})
        say("")

    if ONLY_SET:   # one of two parallel runs: keep this half; `--merge` writes the final files
        part = part_file(ONLY_SET)
        run_log = ROOT / f"data/processed/ml_model_comparison_run_{ONLY_SET.replace('+', '_plus')}{'_quick' if QUICK else ''}.txt"
        log = run_log.read_text(encoding="utf-8", errors="replace") if run_log.exists() else LOG.getvalue()
        dump_atomic({"rows": rows_out, "trials": trials, "winners": winners, "versions": vers, "log": log}, part)
        say(f"saved part {part.relative_to(ROOT)}; when both sensor sets are done run:  python scripts/09b_compare_models.py --merge")
        return
    finish(rows_out, trials, winners, vers)


def part_file(set_name):
    return ROOT / f"data/processed/ml_model_comparison_part_{set_name.replace('+', '_plus')}{'_quick' if QUICK else ''}.joblib"


def finish(rows_out, trials, winners, vers):
    out = pd.DataFrame(rows_out)
    out.to_csv(OUT_CSV, index=False)
    pd.DataFrame(trials).to_csv(OUT_TRIALS, index=False)
    plot(out)
    report(out, winners, vers)
    say(f"saved {OUT_CSV.relative_to(ROOT)}, {OUT_TRIALS.relative_to(ROOT)}, {OUT_FIG.relative_to(ROOT)}, "
        f"{OUT_MD.relative_to(ROOT)} and models/health_*_best.joblib")
    OUT_LOG.write_text(LOG.getvalue(), encoding="utf-8")


def merge():
    """Combine the two parallel runs (--set logbook, --set logbook+3) into the final outputs."""
    rows, trials, winners, vers = [], [], {}, None
    for s in gauge_sets():
        p = joblib.load(part_file(s))
        rows += p["rows"]
        trials += p["trials"]
        winners.update(p["winners"])
        vers = vers or p["versions"]
        LOG.write(p["log"])
    finish(rows, trials, winners, vers)


def choose_rule_from_proba(d, val, proba, classes):
    """The same rule search as 09_train_models.choose_rule, from validation probabilities of any model."""
    cands = []
    for thr in T9.THRESHOLD_GRID:
        flag = np.zeros(len(d), dtype=bool)
        flag[val] = T9.alarm_flags(proba, classes, thr)
        for n in T9.RUN_GRID:
            s = T9.summarise(T9.early_warning(d, val, {"r": (flag, n)})).iloc[0]
            cands.append({"threshold": thr, "run": n, "day": s.warned_a_day_ahead, "fa": s.any_false_alarm})
    c = pd.DataFrame(cands)
    base = c[c.threshold.isna() & (c.run == T9.ALARM_RUN)].iloc[0]
    ok = c[c.day >= base.day - T9.MAX_DAY_AHEAD_DROP - 1e-9]
    best = ok.sort_values(["fa", "day", "run"], ascending=[True, False, True]).iloc[0]
    return {"threshold": None if pd.isna(best.threshold) else float(best.threshold), "run": int(best.run)}


def plot(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = out[out.test_balanced_accuracy.notna()]
    order = (t[t.sensors == "logbook"].sort_values("test_balanced_accuracy", ascending=False).model.tolist())
    order += [m for m in t.model.unique() if m not in order]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(order))
    for k, (s, col) in enumerate([("logbook", "#2a78d6"), ("logbook+3", "#eb6834")]):
        v = t[t.sensors == s].set_index("model").reindex(order).test_balanced_accuracy
        ax.bar(x + (k - 0.5) * 0.38, v, 0.36, color=col, label="Logbook gauges" if s == "logbook" else "Logbook + 3 extra sensors")
        for xx, vv in zip(x + (k - 0.5) * 0.38, v):
            if pd.notna(vv):
                ax.text(xx, vv + 0.01, f"{vv:.2f}", ha="center", fontsize=7.5, color="#2b2a27")
    ax.set_xticks(x, order, rotation=20, ha="right")
    ax.set_ylim(0, 1)
    ax.set_ylabel("Test balanced accuracy (health class)")
    ax.grid(axis="y", color="#ecebe7", lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(frameon=False, loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT_FIG, dpi=200)


def report(out, winners, vers):
    t = out[out.test_balanced_accuracy.notna()]
    lines = ["# Model comparison for the health-class AI", "",
             "Made by `scripts/09b_compare_models.py`" + (" (QUICK TEST RUN, not a result)" if QUICK else "") + ". "
             "Every number below is read from `data/processed/ml_model_comparison.csv`; every setting and fold that "
             "was tried is in `ml_model_comparison_trials.csv`, the console output in `ml_model_comparison_log.txt`.", "",
             "## How the model was chosen (fixed before any result was seen)", "",
             f"1. Same data, features and train/test split as `09_train_models.py` (the functions are imported from it).",
             f"2. Each model got the same tuning budget: {N_ITER} random settings, each scored with {N_FOLDS}-fold "
             "GroupKFold on the TRAINING episodes only (all readings of an episode stay in one fold). Inside "
             f"cross-validation the models were fitted on every {CV_EVERY}rd reading and scored on all readings.",
             "3. Selection metric: mean balanced accuracy over the folds (health class: Normal / Warning / High / "
             f"Critical). Models within {TIE_BA} of the best count as a tie; ties are broken by Critical recall, then "
             "fewer healthy episodes with a false alarm, then faster inference.",
             "4. The test episodes were used once, after the choice, to report how every model does on unseen data.",
             "", "Library versions: " + ", ".join(f"{k} {v}" for k, v in vers.items()) + ".", ""]
    for s in ("logbook", "logbook+3"):
        ts = t[t.sensors == s].sort_values("cv_rank")
        lines += [f"## {s}: winner **{winners[s]}**", "",
                  "| CV rank | Model | CV balanced acc (mean ± sd) | CV Critical recall | Test balanced acc | Test macro F1 | "
                  "Test Critical recall | Healthy false alarm (test) | Train (min) | ms per 1,000 readings | Fault type (test) |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for _, r in ts.iterrows():
            ft = f"{r.fault_type_balanced_accuracy:.3f}" if pd.notna(r.get("fault_type_balanced_accuracy")) else "—"
            lines.append(f"| {int(r.cv_rank)} | {r.model}{' ✔' if r.winner else ''} | {r.cv_balanced_accuracy_mean:.3f} ± "
                         f"{r.cv_balanced_accuracy_std:.3f} | {r.cv_critical_recall_mean:.3f} | {r.test_balanced_accuracy:.3f} | "
                         f"{r.test_macro_F1:.3f} | {r.test_critical_recall:.3f} | {r.test_healthy_false_alarm:.2f} | "
                         f"{r.train_minutes:.1f} | {r.test_infer_ms_per_1000:.1f} | {ft} |")
        ew = out[(out.sensors == s) & (out.get("stage") == "early_warning_test")]
        if len(ew):
            lines += ["", f"Early warning on the test episodes ({s}; top 3 by cross-validation; same method as 09):", "",
                      "| System | Warned before Critical | A day ahead | Median lead | Healthy with false alarm | Alarm before onset |",
                      "|---|---|---|---|---|---|"]
            for _, r in ew.iterrows():
                lines.append(f"| {r.model} | {r.ew_warned_before_critical:.0%} | {r.ew_warned_a_day_ahead:.0%} | "
                             f"{r.ew_median_lead_readings:.0f} | {r.ew_healthy_with_false_alarm:.0%} | "
                             f"{r.ew_faulty_alarm_before_onset:.0%} |")
        lines.append("")
    lines += ["## Why the winner won", "",
              "See the cross-validation columns: the winner is chosen by them alone, by the rule above. "
              "The test columns are there to show that the choice holds on unseen episodes, not to choose. "
              "The written explanation (accuracy, Critical recall, speed, small-laptop fit, explainability) is added "
              "to this file after the run, using only these numbers.", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    merge() if MERGE else main()
