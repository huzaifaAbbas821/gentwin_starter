"""Check that Python, the packages and the data files are in place.

Run from the project folder:
    python scripts/00_check_setup.py
"""
import importlib
import importlib.metadata
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ok = True


def report(passed, text):
    global ok
    ok &= passed
    print(("  [OK]   " if passed else "  [MISS] ") + text)


print("1. Python version")
report(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]} (need 3.10 or newer)")

print("\n2. Packages")
for pkg in ["numpy", "pandas", "scipy", "matplotlib", "openpyxl", "sklearn", "joblib", "flask"]:
    try:
        importlib.import_module(pkg)
        dist = {"sklearn": "scikit-learn"}.get(pkg, pkg)
        report(True, f"{pkg} {importlib.metadata.version(dist)}")
    except ImportError:
        report(False, f"{pkg} not installed -> run: pip install -r requirements.txt")

print("\n3. Prepared files (already included)")
for f in ["cat3406c_fuel_targets.csv", "cat3406c_thermal_targets.csv", "cat3406c_industrial_sheets.csv",
          "arc_normal_ranges.csv",
          "arc_gloria_generators_clean.csv", "aalto_af60_fault_signature.csv", "aalto_reference_by_load.csv",
          "aalto_reference_heat_balance.csv"]:
    report((ROOT / "data/processed" / f).exists(), f"data/processed/{f}")

print("\n4. Raw data you downloaded (needed to re-run the cleaning scripts)")
raw = {
    "data/raw/arc_gloria": ["port_generator_2021_2025.xlsx", "starboard_generator_2021_2025.xlsx",
                            "data_dictionary_generators.xlsx"],
    "data/raw/aalto": ["Reference_Data.csv", "variable_dictionary.csv", "dataset_index.csv",
                       "AF_Clogging/AF_Clogging_60_Load.csv", "AC_Fouling/AC_Fouling_60_Load.csv",
                       "Turbine_Degradation/Turbine_Degradation_60_Load.csv", "Pump_Cavitation/CW_Pump_Cavitation_60_Load.csv",
                       "Injector_Nozzle/Clogged_Injector_Nozzle2_LoadProgram.csv"],
    "data/raw/spec_sheets": ["LEHM1604.pdf", "LEHM1609.pdf", "LEHM5121.pdf", "3406C_industrial_300kVA.pdf"],
}
for folder, files in raw.items():
    for f in files:
        report((ROOT / folder / f).exists(), f"{folder}/{f}")

print("\n5. Twin code (one line per module file)")
for f in ["twin/engine.py", "scripts/03_calibrate_fuel.py", "twin/gas.py", "twin/heat.py", "scripts/04_heat_split.py",
          "twin/temperatures.py", "scripts/05_temperatures.py", "twin/electrical.py", "scripts/06_electrical.py",
          "twin/simulate.py", "twin/faults.py", "scripts/07_faults_check.py", "scripts/08_generate_dataset.py",
          "twin/features.py", "scripts/09_train_models.py", "scripts/10_apply_to_arc.py"]:
    report((ROOT / f).exists(), f)

print("\n6. Web platform")
for f in ["webapp/app.py", "webapp/ai.py", "webapp/db.py", "webapp/sim.py", "webapp/recommend.py", "webapp/knowledge.py",
          "webapp/setup_demo.py", "webapp/templates/dashboard.html", "webapp/static/style.css", "webapp/static/d3.v7.min.js",
          "scripts/11_setup_platform.py", "scripts/12_run_platform.py"]:
    report((ROOT / f).exists(), f)
report((ROOT / "models/health_logbook.joblib").exists(), "models/health_logbook.joblib (made by 09_train_models.py)")

print("\nAll set." if ok else "\nSome items are missing; see [MISS] lines above.")
