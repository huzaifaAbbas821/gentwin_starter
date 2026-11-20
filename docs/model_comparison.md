# Model comparison for the health-class AI

Made by `scripts/09b_compare_models.py`. Every number below is read from `data/processed/ml_model_comparison.csv`; every setting and fold that was tried is in `ml_model_comparison_trials.csv`, the console output in `ml_model_comparison_log.txt`.

## How the model was chosen (fixed before any result was seen)

1. Same data, features and train/test split as `09_train_models.py` (the functions are imported from it).
2. Each model got the same tuning budget: 6 random settings, each scored with 5-fold GroupKFold on the TRAINING episodes only (all readings of an episode stay in one fold). Inside cross-validation the models were fitted on every 3rd reading and scored on all readings.
3. Selection metric: mean balanced accuracy over the folds (health class: Normal / Warning / High / Critical). Models within 0.01 of the best count as a tie; ties are broken by Critical recall, then fewer healthy episodes with a false alarm, then faster inference.
4. The test episodes were used once, after the choice, to report how every model does on unseen data.

Library versions: numpy 2.5.5, pandas 3.1.1, scikit-learn 1.4.2, lightgbm 4.7.0, xgboost 3.4.1, torch 2.15.0+cpu.

## logbook: winner **XGBoost**

| CV rank | Model | CV balanced acc (mean ± sd) | CV Critical recall | Test balanced acc | Test macro F1 | Test Critical recall | Healthy false alarm (test) | Train (min) | ms per 1,000 readings | Fault type (test) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | XGBoost ✔ | 0.657 ± 0.006 | 0.726 | 0.652 | 0.663 | 0.703 | 0.09 | 1.4 | 11.5 | 0.731 |
| 2 | Random Forest | 0.655 ± 0.005 | 0.708 | 0.649 | 0.675 | 0.681 | 0.08 | 26.4 | 14.4 | 0.717 |
| 3 | LightGBM | 0.652 ± 0.008 | 0.718 | 0.650 | 0.660 | 0.707 | 0.09 | 0.6 | 52.0 | 0.727 |
| 4 | Extra Trees | 0.652 ± 0.009 | 0.681 | 0.644 | 0.678 | 0.645 | 0.02 | 2.9 | 13.5 | — |
| 5 | HistGradientBoosting | 0.646 ± 0.008 | 0.703 | 0.646 | 0.656 | 0.695 | 0.13 | 2.1 | 78.3 | — |
| 6 | 1D-CNN | 0.620 ± 0.008 | 0.695 | 0.619 | 0.626 | 0.683 | 0.28 | 0.9 | 21.4 | — |
| 7 | MLP | 0.596 ± 0.009 | 0.667 | 0.604 | 0.581 | 0.660 | 0.46 | 3.8 | 1.6 | — |
| 8 | Logistic Regression | 0.509 ± 0.014 | 0.586 | 0.496 | 0.486 | 0.527 | 0.32 | 0.3 | 1.2 | — |

Early warning on the test episodes (logbook; top 3 by cross-validation; same method as 09):

| System | Warned before Critical | A day ahead | Median lead | Healthy with false alarm | Alarm before onset |
|---|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 30% | 22% | 2 | 7% | 6% |
| XGBoost, original rule | 76% | 73% | 57 | 9% | 7% |
| XGBoost, tuned rule | 75% | 70% | 56 | 2% | 2% |
| Random Forest, original rule | 76% | 71% | 51 | 8% | 8% |
| Random Forest, tuned rule | 76% | 70% | 50 | 8% | 6% |
| LightGBM, original rule | 77% | 73% | 53 | 9% | 12% |
| LightGBM, tuned rule | 73% | 68% | 52 | 5% | 3% |

## logbook+3: winner **Random Forest**

| CV rank | Model | CV balanced acc (mean ± sd) | CV Critical recall | Test balanced acc | Test macro F1 | Test Critical recall | Healthy false alarm (test) | Train (min) | ms per 1,000 readings | Fault type (test) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | XGBoost | 0.836 ± 0.006 | 0.945 | 0.836 | 0.836 | 0.934 | 0.02 | 3.1 | 26.6 | 0.976 |
| 2 | Random Forest ✔ | 0.835 ± 0.005 | 0.949 | 0.833 | 0.838 | 0.936 | 0.01 | 35.6 | 12.0 | 0.981 |
| 3 | LightGBM | 0.832 ± 0.008 | 0.943 | 0.834 | 0.832 | 0.939 | 0.01 | 0.5 | 37.2 | 0.977 |
| 4 | Extra Trees | 0.828 ± 0.004 | 0.945 | 0.822 | 0.825 | 0.928 | 0.01 | 2.9 | 12.8 | — |
| 5 | HistGradientBoosting | 0.828 ± 0.008 | 0.935 | 0.831 | 0.832 | 0.933 | 0.00 | 2.1 | 71.9 | — |
| 6 | 1D-CNN | 0.804 ± 0.008 | 0.918 | 0.798 | 0.780 | 0.957 | 0.07 | 1.1 | 21.8 | — |
| 7 | MLP | 0.792 ± 0.004 | 0.911 | 0.804 | 0.805 | 0.897 | 0.04 | 3.2 | 1.5 | — |
| 8 | Logistic Regression | 0.699 ± 0.009 | 0.790 | 0.697 | 0.688 | 0.763 | 0.01 | 0.6 | 1.5 | — |

Early warning on the test episodes (logbook+3; top 3 by cross-validation; same method as 09):

| System | Warned before Critical | A day ahead | Median lead | Healthy with false alarm | Alarm before onset |
|---|---|---|---|---|---|
| Gauge alarms (ARC normal ranges) | 30% | 22% | 2 | 7% | 6% |
| XGBoost, original rule | 99% | 94% | 51 | 2% | 0% |
| XGBoost, tuned rule | 99% | 94% | 51 | 2% | 0% |
| Random Forest, original rule | 99% | 93% | 50 | 1% | 0% |
| Random Forest, tuned rule | 97% | 91% | 48 | 0% | 0% |
| LightGBM, original rule | 99% | 94% | 52 | 1% | 1% |
| LightGBM, tuned rule | 99% | 94% | 52 | 1% | 1% |

## Why the winner won

The winner is chosen by the cross-validation columns alone, by the rule above. The test columns only show that the
choice holds on unseen episodes. Every number below is from the tables above or from
`ml_model_comparison_log.txt`. (The run: 19 Nov 2026, office PC, started 14:54, stopped once and resumed at 16:49
from its checkpoints, finished 21:28.)

### Logbook gauges: XGBoost

1. **Accuracy.** Best mean cross-validation balanced accuracy, 0.657 ± 0.006. Random Forest (0.655), LightGBM (0.652)
   and Extra Trees (0.652) are within 0.01, so the four are a tie.
2. **Critical recall breaks the tie.** XGBoost catches the most Critical readings in cross-validation: 0.726
   (LightGBM 0.718, Random Forest 0.708, Extra Trees 0.681).
3. **The choice holds on the test episodes.** Test balanced accuracy 0.652 (Random Forest 0.649, LightGBM 0.650,
   HistGradientBoosting 0.646); Critical recall 0.703. Early warning with its alarm rule chosen on validation: 75% of
   the faults that turn Critical are warned before, 70% at least a day ahead, 2% of healthy episodes with a false
   alarm, 2% of faulty episodes with an alarm before the fault started (gauge alarms: 30%, 22%, 7%, 6%).
4. **Speed and size.** Trains in 1.4 minutes on 426,000 readings, predicts in 11.5 ms per 1,000 readings, and the saved
   model is 1.9 MB: it runs comfortably on the 4 GB laptop and inside the platform.
5. **Easy to explain.** Like the current model it is a gradient-boosted tree ensemble on the same physics residual
   features: many small decision trees, each correcting the ones before.

### Logbook + 3 extra sensors: Random Forest

1. **Accuracy.** Cross-validation balanced accuracy 0.835 ± 0.005, against 0.836 for XGBoost: a difference of 0.001.
   Five models are within 0.01 (Random Forest, Extra Trees, XGBoost, LightGBM, HistGradientBoosting).
2. **Critical recall breaks the tie.** Random Forest 0.949, XGBoost 0.945, Extra Trees 0.945, LightGBM 0.943.
3. **Test.** Balanced accuracy 0.833 (XGBoost 0.836, LightGBM 0.834), Critical recall 0.936, healthy false alarm 1%.
   Early warning with its tuned rule: 97% before Critical, 91% a day ahead, no false alarms on healthy episodes.
4. **Cost (stated openly).** It is the heaviest of the top models: 35.6 minutes to train (XGBoost 3.1) and a 100 MB
   model file. By the rule fixed in advance it is the winner; in practice XGBoost is equally accurate here (0.001
   balanced accuracy apart, inside the tie on both sensor sets) and much lighter.

### Why not deep learning (MLP, 1D-CNN)?

Both neural networks score clearly lower than the tree ensembles on both sensor sets: 1D-CNN 0.620 / 0.804 and MLP
0.596 / 0.792 cross-validation balanced accuracy, against 0.657 / 0.836 for the best model. The gap (0.04–0.06) is
several times the fold-to-fold spread (about 0.008), so it is not chance. The 1D-CNN also raises more false alarms
on healthy episodes in the test (28% with logbook gauges, against 9% for XGBoost). Our data are tabular gauge
readings with physics features that already describe the time behaviour (24-reading means, trends, change since the
start); tree ensembles are the usual best choice for such data, and the CNN, which had to learn its own time
features from the raw residuals, did not catch up.

### What this means for the project

* The model family matters little among tree ensembles: the top five lie within 0.011 (logbook) and 0.008 (+3)
  cross-validation balanced accuracy. The current platform model, HistGradientBoosting, is 0.646 / 0.828.
* The sensors matter much more than the model: the 3 extra sensors add about 0.18 balanced accuracy for every model
  (XGBoost 0.657 → 0.836). This repeats the detectability study: the logbook cannot see air-filter, injector and
  turbocharger faults, and no model can fix that.
* The platform still uses the models of `09_train_models.py`. The winners are saved separately as
  `models/health_logbook_best.joblib` and `models/health_logbook_plus3_best.joblib` and are not used until the
  student decides to switch.

Note: running `09b_compare_models.py --merge` again rewrites the generated part of this file; this section is written
by hand from its numbers and would have to be added again.
