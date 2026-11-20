"""The classifier used by the AI (09_train_models.py) and the platform: XGBoost.

Chosen in the 8-model comparison (scripts/09b_compare_models.py, docs/model_comparison.md, 19 Nov 2026):
  * logbook gauges: XGBoost won (best cross-validation balanced accuracy 0.657; tie broken by Critical recall).
  * logbook + 3 sensors: Random Forest won the tie-break by the fixed rule, but XGBoost was 0.001 higher in balanced
    accuracy (0.836 vs 0.835), inside the tie, and trains about 10 times faster with a much smaller file. The student
    chose XGBoost for both sensor sets (one model family for the whole platform).
The settings below are the best of the 6 settings tried for XGBoost in that comparison (5-fold GroupKFold on the
training episodes only). The readings-to-Critical regressor was not part of the comparison and stays
HistGradientBoosting.
"""
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight

XGB_PARAMS = {
    "logbook": {"n_estimators": 300, "max_depth": 4, "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.7},
    "logbook+3": {"n_estimators": 500, "max_depth": 6, "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.7},
}
SEED = 0
N_JOBS = 2          # small laptop: at most 2 threads


class XGBLabelled(BaseEstimator, ClassifierMixin):
    """XGBoost with text labels (Normal / Warning / ... or fault codes) and balanced class weights.

    Same interface as the scikit-learn models before it: fit(X, y), predict(X), predict_proba(X), classes_.
    """

    def __init__(self, n_estimators=300, max_depth=6, learning_rate=0.03, subsample=0.8, colsample_bytree=0.7,
                 seed=SEED, n_jobs=N_JOBS):
        self.n_estimators, self.max_depth, self.learning_rate = n_estimators, max_depth, learning_rate
        self.subsample, self.colsample_bytree, self.seed, self.n_jobs = subsample, colsample_bytree, seed, n_jobs

    def fit(self, X, y):
        from xgboost import XGBClassifier
        y = np.asarray(y)
        self.le_ = LabelEncoder().fit(y)
        self.classes_ = self.le_.classes_
        self.model_ = XGBClassifier(n_estimators=self.n_estimators, max_depth=self.max_depth,
                                    learning_rate=self.learning_rate, subsample=self.subsample,
                                    colsample_bytree=self.colsample_bytree, tree_method="hist", n_jobs=self.n_jobs,
                                    random_state=self.seed, verbosity=0)
        self.model_.fit(X, self.le_.transform(y), sample_weight=compute_sample_weight("balanced", y))
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(X)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(1)]


def classifier(sensor_set):
    return XGBLabelled(**XGB_PARAMS[sensor_set])
