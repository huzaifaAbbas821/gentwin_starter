# Detailed test metrics of the 8 models

Made by `scripts/09d_model_metrics.py` from the models trained by `09b_compare_models.py` (nothing retrained). Test episodes only (the same split as `09_train_models.py`). Numbers: `data/processed/ml_model_metrics_detailed.csv` and `ml_model_confusion_matrices.csv`.

* **Accuracy**: share of all readings in the right class. Most readings are Normal or Warning, so it favours the big classes.
* **Balanced accuracy**: mean recall of the 4 classes, each class counts the same (the selection metric).
* **Precision** of a class: of the readings the AI put in that class, the share that really are that class.
* **Recall** of a class: of the readings that really are that class, the share the AI found.
* **F1**: one number for precision and recall together (their harmonic mean).
* **Macro average**: every class counts the same. **Weighted average**: classes weighted by their size.

## Logbook gauges

| Model | Accuracy | Balanced accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
|---|---|---|---|---|---|---|
| XGBoost | 0.683 | 0.652 | 0.711 | 0.652 | 0.663 | 0.661 |
| Random Forest | 0.690 | 0.649 | 0.745 | 0.649 | 0.675 | 0.669 |
| LightGBM | 0.677 | 0.650 | 0.691 | 0.650 | 0.660 | 0.664 |
| Extra Trees | 0.694 | 0.644 | 0.786 | 0.644 | 0.678 | 0.666 |
| HistGradientBoosting | 0.668 | 0.646 | 0.675 | 0.646 | 0.656 | 0.660 |
| 1D-CNN | 0.629 | 0.619 | 0.635 | 0.619 | 0.626 | 0.628 |
| MLP | 0.604 | 0.604 | 0.569 | 0.604 | 0.581 | 0.598 |
| Logistic Regression | 0.541 | 0.496 | 0.480 | 0.496 | 0.486 | 0.539 |
| Platform model (09) | 0.683 | 0.652 | 0.711 | 0.652 | 0.663 | 0.661 |

### XGBoost (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.665 | 0.909 | 0.768 | 68,539 |
| Warning | 0.685 | 0.373 | 0.483 | 47,191 |
| High | 0.771 | 0.621 | 0.688 | 17,217 |
| Critical | 0.722 | 0.703 | 0.712 | 11,053 |
| macro avg | 0.711 | 0.652 | 0.663 | 144,000 |
| weighted avg | 0.689 | 0.683 | 0.661 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 62,317 (91%) | 5,383 (8%) | 82 (0%) | 757 (1%) |
| **Warning** | 25,996 (55%) | 17,594 (37%) | 2,500 (5%) | 1,101 (2%) |
| **High** | 3,664 (21%) | 1,725 (10%) | 10,693 (62%) | 1,135 (7%) |
| **Critical** | 1,729 (16%) | 965 (9%) | 587 (5%) | 7,772 (70%) |

### Random Forest (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.660 | 0.919 | 0.768 | 68,539 |
| Warning | 0.694 | 0.389 | 0.499 | 47,191 |
| High | 0.848 | 0.606 | 0.707 | 17,217 |
| Critical | 0.776 | 0.681 | 0.725 | 11,053 |
| macro avg | 0.745 | 0.649 | 0.675 | 144,000 |
| weighted avg | 0.702 | 0.690 | 0.669 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 63,007 (92%) | 4,901 (7%) | 81 (0%) | 550 (1%) |
| **Warning** | 26,810 (57%) | 18,378 (39%) | 1,161 (2%) | 842 (2%) |
| **High** | 3,790 (22%) | 2,210 (13%) | 10,439 (61%) | 778 (5%) |
| **Critical** | 1,919 (17%) | 983 (9%) | 628 (6%) | 7,523 (68%) |

### LightGBM (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.677 | 0.855 | 0.755 | 68,539 |
| Warning | 0.638 | 0.440 | 0.521 | 47,191 |
| High | 0.769 | 0.597 | 0.672 | 17,217 |
| Critical | 0.679 | 0.707 | 0.693 | 11,053 |
| macro avg | 0.691 | 0.650 | 0.660 | 144,000 |
| weighted avg | 0.675 | 0.677 | 0.664 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 58,589 (85%) | 8,761 (13%) | 290 (0%) | 899 (1%) |
| **Warning** | 23,038 (49%) | 20,749 (44%) | 2,094 (4%) | 1,310 (3%) |
| **High** | 3,273 (19%) | 2,177 (13%) | 10,286 (60%) | 1,481 (9%) |
| **Critical** | 1,702 (15%) | 825 (7%) | 710 (6%) | 7,816 (71%) |

### Extra Trees (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.646 | 0.961 | 0.773 | 68,539 |
| Warning | 0.769 | 0.344 | 0.475 | 47,191 |
| High | 0.818 | 0.625 | 0.708 | 17,217 |
| Critical | 0.910 | 0.645 | 0.755 | 11,053 |
| macro avg | 0.786 | 0.644 | 0.678 | 144,000 |
| weighted avg | 0.727 | 0.694 | 0.666 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 65,881 (96%) | 2,519 (4%) | 90 (0%) | 49 (0%) |
| **Warning** | 29,140 (62%) | 16,214 (34%) | 1,566 (3%) | 271 (1%) |
| **High** | 4,500 (26%) | 1,581 (9%) | 10,754 (62%) | 382 (2%) |
| **Critical** | 2,420 (22%) | 769 (7%) | 738 (7%) | 7,126 (64%) |

### HistGradientBoosting (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.684 | 0.815 | 0.744 | 68,539 |
| Warning | 0.606 | 0.474 | 0.532 | 47,191 |
| High | 0.729 | 0.601 | 0.659 | 17,217 |
| Critical | 0.680 | 0.695 | 0.688 | 11,053 |
| macro avg | 0.675 | 0.646 | 0.656 | 144,000 |
| weighted avg | 0.664 | 0.668 | 0.660 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 55,849 (81%) | 11,234 (16%) | 533 (1%) | 923 (1%) |
| **Warning** | 21,140 (45%) | 22,350 (47%) | 2,397 (5%) | 1,304 (3%) |
| **High** | 3,115 (18%) | 2,367 (14%) | 10,354 (60%) | 1,381 (8%) |
| **Critical** | 1,542 (14%) | 917 (8%) | 914 (8%) | 7,680 (69%) |

### 1D-CNN (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.681 | 0.713 | 0.697 | 68,539 |
| Warning | 0.527 | 0.519 | 0.523 | 47,191 |
| High | 0.673 | 0.562 | 0.613 | 17,217 |
| Critical | 0.658 | 0.683 | 0.670 | 11,053 |
| macro avg | 0.635 | 0.619 | 0.626 | 144,000 |
| weighted avg | 0.628 | 0.629 | 0.628 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 48,840 (71%) | 17,546 (26%) | 985 (1%) | 1,168 (2%) |
| **Warning** | 18,834 (40%) | 24,485 (52%) | 2,746 (6%) | 1,126 (2%) |
| **High** | 2,674 (16%) | 3,239 (19%) | 9,675 (56%) | 1,629 (9%) |
| **Critical** | 1,334 (12%) | 1,202 (11%) | 966 (9%) | 7,551 (68%) |

### MLP (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.673 | 0.723 | 0.697 | 68,539 |
| Warning | 0.556 | 0.413 | 0.474 | 47,191 |
| High | 0.471 | 0.621 | 0.536 | 17,217 |
| Critical | 0.577 | 0.660 | 0.616 | 11,053 |
| macro avg | 0.569 | 0.604 | 0.581 | 144,000 |
| weighted avg | 0.603 | 0.604 | 0.598 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 49,530 (72%) | 12,496 (18%) | 4,338 (6%) | 2,175 (3%) |
| **Warning** | 19,860 (42%) | 19,505 (41%) | 6,090 (13%) | 1,736 (4%) |
| **High** | 2,706 (16%) | 2,386 (14%) | 10,694 (62%) | 1,431 (8%) |
| **Critical** | 1,451 (13%) | 719 (7%) | 1,588 (14%) | 7,295 (66%) |

### Logistic Regression (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.668 | 0.696 | 0.682 | 68,539 |
| Warning | 0.447 | 0.377 | 0.409 | 47,191 |
| High | 0.318 | 0.386 | 0.349 | 17,217 |
| Critical | 0.484 | 0.527 | 0.505 | 11,053 |
| macro avg | 0.480 | 0.496 | 0.486 | 144,000 |
| weighted avg | 0.540 | 0.541 | 0.539 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 47,692 (70%) | 17,911 (26%) | 2,603 (4%) | 333 (0%) |
| **Warning** | 19,913 (42%) | 17,778 (38%) | 8,555 (18%) | 945 (2%) |
| **High** | 2,530 (15%) | 3,112 (18%) | 6,643 (39%) | 4,932 (29%) |
| **Critical** | 1,209 (11%) | 948 (9%) | 3,071 (28%) | 5,825 (53%) |

### Platform model (09) (logbook)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.665 | 0.909 | 0.768 | 68,539 |
| Warning | 0.685 | 0.373 | 0.483 | 47,191 |
| High | 0.771 | 0.621 | 0.688 | 17,217 |
| Critical | 0.722 | 0.703 | 0.712 | 11,053 |
| macro avg | 0.711 | 0.652 | 0.663 | 144,000 |
| weighted avg | 0.689 | 0.683 | 0.661 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 62,317 (91%) | 5,383 (8%) | 82 (0%) | 757 (1%) |
| **Warning** | 25,996 (55%) | 17,594 (37%) | 2,500 (5%) | 1,101 (2%) |
| **High** | 3,664 (21%) | 1,725 (10%) | 10,693 (62%) | 1,135 (7%) |
| **Critical** | 1,729 (16%) | 965 (9%) | 587 (5%) | 7,772 (70%) |

![Confusion matrices](figures/ml_confusion_all_logbook.png)

## Logbook + 3 extra sensors

| Model | Accuracy | Balanced accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
|---|---|---|---|---|---|---|
| XGBoost | 0.811 | 0.836 | 0.856 | 0.836 | 0.836 | 0.801 |
| Random Forest | 0.813 | 0.833 | 0.870 | 0.833 | 0.838 | 0.801 |
| LightGBM | 0.809 | 0.834 | 0.848 | 0.834 | 0.832 | 0.799 |
| Extra Trees | 0.803 | 0.822 | 0.871 | 0.822 | 0.825 | 0.786 |
| HistGradientBoosting | 0.806 | 0.831 | 0.844 | 0.831 | 0.832 | 0.798 |
| 1D-CNN | 0.741 | 0.798 | 0.765 | 0.798 | 0.780 | 0.741 |
| MLP | 0.770 | 0.804 | 0.808 | 0.804 | 0.805 | 0.768 |
| Logistic Regression | 0.694 | 0.697 | 0.684 | 0.697 | 0.688 | 0.690 |
| Platform model (09) | 0.811 | 0.836 | 0.856 | 0.836 | 0.836 | 0.801 |

### XGBoost (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.772 | 0.942 | 0.848 | 68,539 |
| Warning | 0.840 | 0.556 | 0.669 | 47,191 |
| High | 0.856 | 0.912 | 0.883 | 17,217 |
| Critical | 0.955 | 0.934 | 0.944 | 11,053 |
| macro avg | 0.856 | 0.836 | 0.836 | 144,000 |
| weighted avg | 0.818 | 0.811 | 0.801 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 64,539 (94%) | 3,965 (6%) | 35 (0%) | 0 (0%) |
| **Warning** | 18,985 (40%) | 26,234 (56%) | 1,942 (4%) | 30 (0%) |
| **High** | 94 (1%) | 970 (6%) | 15,700 (91%) | 453 (3%) |
| **Critical** | 0 (0%) | 69 (1%) | 666 (6%) | 10,318 (93%) |

### Random Forest (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.760 | 0.965 | 0.851 | 68,539 |
| Warning | 0.873 | 0.533 | 0.662 | 47,191 |
| High | 0.893 | 0.897 | 0.895 | 17,217 |
| Critical | 0.955 | 0.936 | 0.945 | 11,053 |
| macro avg | 0.870 | 0.833 | 0.838 | 144,000 |
| weighted avg | 0.828 | 0.813 | 0.801 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 66,167 (97%) | 2,355 (3%) | 16 (0%) | 1 (0%) |
| **Warning** | 20,758 (44%) | 25,156 (53%) | 1,231 (3%) | 46 (0%) |
| **High** | 120 (1%) | 1,214 (7%) | 15,438 (90%) | 445 (3%) |
| **Critical** | 0 (0%) | 98 (1%) | 608 (6%) | 10,347 (94%) |

### LightGBM (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.773 | 0.937 | 0.847 | 68,539 |
| Warning | 0.835 | 0.557 | 0.668 | 47,191 |
| High | 0.853 | 0.901 | 0.876 | 17,217 |
| Critical | 0.931 | 0.939 | 0.935 | 11,053 |
| macro avg | 0.848 | 0.834 | 0.832 | 144,000 |
| weighted avg | 0.815 | 0.809 | 0.799 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 64,232 (94%) | 4,243 (6%) | 63 (0%) | 1 (0%) |
| **Warning** | 18,828 (40%) | 26,303 (56%) | 1,995 (4%) | 65 (0%) |
| **High** | 87 (1%) | 908 (5%) | 15,516 (90%) | 706 (4%) |
| **Critical** | 0 (0%) | 51 (0%) | 625 (6%) | 10,377 (94%) |

### Extra Trees (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.742 | 0.985 | 0.846 | 68,539 |
| Warning | 0.917 | 0.474 | 0.625 | 47,191 |
| High | 0.870 | 0.903 | 0.886 | 17,217 |
| Critical | 0.957 | 0.928 | 0.942 | 11,053 |
| macro avg | 0.871 | 0.822 | 0.825 | 144,000 |
| weighted avg | 0.831 | 0.803 | 0.786 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 67,530 (99%) | 996 (1%) | 13 (0%) | 0 (0%) |
| **Warning** | 23,161 (49%) | 22,363 (47%) | 1,579 (3%) | 88 (0%) |
| **High** | 329 (2%) | 968 (6%) | 15,544 (90%) | 376 (2%) |
| **Critical** | 0 (0%) | 62 (1%) | 736 (7%) | 10,255 (93%) |

### HistGradientBoosting (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.777 | 0.919 | 0.842 | 68,539 |
| Warning | 0.805 | 0.579 | 0.674 | 47,191 |
| High | 0.862 | 0.893 | 0.877 | 17,217 |
| Critical | 0.933 | 0.933 | 0.933 | 11,053 |
| macro avg | 0.844 | 0.831 | 0.832 | 144,000 |
| weighted avg | 0.808 | 0.806 | 0.798 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 63,012 (92%) | 5,503 (8%) | 24 (0%) | 0 (0%) |
| **Warning** | 18,052 (38%) | 27,343 (58%) | 1,749 (4%) | 47 (0%) |
| **High** | 83 (0%) | 1,061 (6%) | 15,382 (89%) | 691 (4%) |
| **Critical** | 0 (0%) | 44 (0%) | 693 (6%) | 10,316 (93%) |

### 1D-CNN (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.796 | 0.738 | 0.766 | 68,539 |
| Warning | 0.625 | 0.659 | 0.641 | 47,191 |
| High | 0.787 | 0.839 | 0.812 | 17,217 |
| Critical | 0.854 | 0.957 | 0.903 | 11,053 |
| macro avg | 0.765 | 0.798 | 0.780 | 144,000 |
| weighted avg | 0.743 | 0.741 | 0.741 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 50,564 (74%) | 17,667 (26%) | 308 (0%) | 0 (0%) |
| **Warning** | 12,878 (27%) | 31,084 (66%) | 3,135 (7%) | 94 (0%) |
| **High** | 69 (0%) | 997 (6%) | 14,443 (84%) | 1,708 (10%) |
| **Critical** | 0 (0%) | 3 (0%) | 475 (4%) | 10,575 (96%) |

### MLP (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.779 | 0.828 | 0.803 | 68,539 |
| Warning | 0.688 | 0.619 | 0.651 | 47,191 |
| High | 0.829 | 0.871 | 0.849 | 17,217 |
| Critical | 0.938 | 0.897 | 0.917 | 11,053 |
| macro avg | 0.808 | 0.804 | 0.805 | 144,000 |
| weighted avg | 0.767 | 0.770 | 0.768 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 56,780 (83%) | 11,607 (17%) | 151 (0%) | 1 (0%) |
| **Warning** | 15,975 (34%) | 29,204 (62%) | 1,894 (4%) | 118 (0%) |
| **High** | 112 (1%) | 1,575 (9%) | 14,988 (87%) | 542 (3%) |
| **Critical** | 0 (0%) | 88 (1%) | 1,050 (9%) | 9,915 (90%) |

### Logistic Regression (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.760 | 0.803 | 0.781 | 68,539 |
| Warning | 0.608 | 0.515 | 0.558 | 47,191 |
| High | 0.590 | 0.709 | 0.644 | 17,217 |
| Critical | 0.777 | 0.763 | 0.770 | 11,053 |
| macro avg | 0.684 | 0.697 | 0.688 | 144,000 |
| weighted avg | 0.691 | 0.694 | 0.690 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 55,028 (80%) | 13,378 (20%) | 131 (0%) | 2 (0%) |
| **Warning** | 17,046 (36%) | 24,326 (52%) | 5,783 (12%) | 36 (0%) |
| **High** | 343 (2%) | 2,295 (13%) | 12,203 (71%) | 2,376 (14%) |
| **Critical** | 26 (0%) | 40 (0%) | 2,557 (23%) | 8,430 (76%) |

### Platform model (09) (logbook+3)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Normal | 0.772 | 0.942 | 0.848 | 68,539 |
| Warning | 0.840 | 0.556 | 0.669 | 47,191 |
| High | 0.856 | 0.912 | 0.883 | 17,217 |
| Critical | 0.955 | 0.934 | 0.944 | 11,053 |
| macro avg | 0.856 | 0.836 | 0.836 | 144,000 |
| weighted avg | 0.818 | 0.811 | 0.801 | 144,000 |

Confusion matrix (rows = truth, columns = what the AI says; count and share of the true class):

| Truth \ AI says | Normal | Warning | High | Critical |
|---|---|---|---|---|
| **Normal** | 64,539 (94%) | 3,965 (6%) | 35 (0%) | 0 (0%) |
| **Warning** | 18,985 (40%) | 26,234 (56%) | 1,942 (4%) | 30 (0%) |
| **High** | 94 (1%) | 970 (6%) | 15,700 (91%) | 453 (3%) |
| **Critical** | 0 (0%) | 69 (1%) | 666 (6%) | 10,318 (93%) |

![Confusion matrices](figures/ml_confusion_all_logbook_plus3.png)

## Which Critical readings are missed? (true Critical readings, by fault)

Share of each fault's true Critical readings that the model calls High or Critical (caught), and how many it calls Normal. Numbers: `data/processed/ml_model_critical_by_fault.csv`.

**logbook** (caught %; called Normal in brackets)

| Model | AF | BATT | CAC | COOL | FUELF | INJ | OILC | OILP | SENS | TC |
|---|---|---|---|---|---|---|---|---|---|---|
| XGBoost | 1% (746) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 16% (723) | 99% (0) | 100% (0) | 100% (0) | 56% (260) |
| Random Forest | 0% (752) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 8% (831) | 96% (0) | 100% (0) | 100% (0) | 52% (336) |
| LightGBM | 4% (732) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 22% (734) | 98% (0) | 100% (0) | 100% (0) | 61% (236) |
| Extra Trees | 0% (890) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 2% (1048) | 95% (0) | 100% (0) | 100% (0) | 35% (482) |
| HistGradientBoosting | 4% (712) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 25% (659) | 98% (0) | 100% (0) | 100% (0) | 64% (171) |
| 1D-CNN | 10% (640) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 24% (504) | 95% (0) | 100% (0) | 100% (0) | 56% (190) |
| MLP | 27% (565) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 33% (632) | 98% (0) | 100% (0) | 100% (0) | 58% (254) |
| Logistic Regression | 10% (615) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 41% (419) | 99% (0) | 99% (0) | 100% (0) | 65% (175) |
| Platform model (09) | 1% (746) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 16% (723) | 99% (0) | 100% (0) | 100% (0) | 56% (260) |

**logbook+3** (caught %; called Normal in brackets)

| Model | AF | BATT | CAC | COOL | FUELF | INJ | OILC | OILP | SENS | TC |
|---|---|---|---|---|---|---|---|---|---|---|
| XGBoost | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 96% (0) | 100% (0) | 100% (0) | 100% (0) |
| Random Forest | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 94% (0) | 100% (0) | 100% (0) | 100% (0) |
| LightGBM | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 97% (0) | 100% (0) | 100% (0) | 100% (0) |
| Extra Trees | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 96% (0) | 100% (0) | 100% (0) | 100% (0) |
| HistGradientBoosting | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 97% (0) | 100% (0) | 100% (0) | 100% (0) |
| 1D-CNN | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) |
| MLP | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 94% (0) | 100% (0) | 100% (0) | 100% (0) |
| Logistic Regression | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 98% (0) | 100% (0) | 96% (26) | 100% (0) |
| Platform model (09) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 100% (0) | 96% (0) | 100% (0) | 100% (0) | 100% (0) |
