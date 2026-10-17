# GenTwin: Caterpillar 3406C digital twin for predictive maintenance

Final-year project starter. The data preparation is done; the twin is built module by module in `twin/`.

## Folder layout

| Folder | Contents |
|---|---|
| `data/raw/` | Downloaded source files (not in Git). See `PUT_FILES_HERE.txt` in each subfolder. |
| `data/processed/` | Cleaned and derived files, ready to use (included). |
| `docs/` | Proposal PDF, feasibility/timeline document, running setup summary. |
| `scripts/` | `00_check_setup.py`, `01_clean_arc_gloria.py`, `02_aalto_signatures.py` |
| `twin/` | Digital-twin code (Module 1 onwards). |
| `notebooks/` | Jupyter notebooks for exploration and plots. |

## Setup (once)

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python scripts/00_check_setup.py
```

## Re-create the processed data (optional; results are already included)

```
python scripts/01_clean_arc_gloria.py     # -> data/processed/arc_gloria_generators_clean.csv (8,845 rows)
python scripts/02_aalto_signatures.py     # -> Aalto reference tables + fault signatures
```

## Data sources (all CC BY 4.0, cite them)

- ARC Gloria hourly logs 2021–2025: https://doi.org/10.5281/zenodo.18307281
- ARC Gloria 1 Hz sensor data 2025: https://doi.org/10.5281/zenodo.18330661
- Aalto Marine Engine Fault dataset: https://doi.org/10.5281/zenodo.19857425 (preprint arXiv:2607.19444)
- Caterpillar 3406C spec sheets LEHM1604, LEHM1609, LEHM5121 and the 300 kVA industrial sheet
