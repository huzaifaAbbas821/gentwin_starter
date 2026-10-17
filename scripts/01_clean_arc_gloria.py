"""Clean the ARC Gloria generator logs and add the fixed tuning/validation split.

Input : data/raw/arc_gloria/port_generator_2021_2025.xlsx
        data/raw/arc_gloria/starboard_generator_2021_2025.xlsx
Output: data/processed/arc_gloria_generators_clean.csv

Run from the project folder:
    python scripts/01_clean_arc_gloria.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/arc_gloria"
OUT = ROOT / "data/processed/arc_gloria_generators_clean.csv"

FILES = {"port": "port_generator_2021_2025.xlsx", "stbd": "starboard_generator_2021_2025.xlsx"}
NUM = ["Hour_Meter", "RPM", "Oil_Pressure", "Fuel_Pressure", "Exhaust_Temp", "Oil_Temp",
       "Water_Temp", "Air_Temp", "Battery_Voltage", "Amperage", "kW", "Frequency"]

# Wide physical limits: anything outside is a reading/typing error, not engine behaviour.
LIMITS = {"RPM": (1750, 1850), "Oil_Pressure": (20, 100), "Fuel_Pressure": (20, 60),
          "Exhaust_Temp": (150, 500), "Oil_Temp": (60, 115), "Water_Temp": (60, 100),
          "Air_Temp": (40, 100), "Battery_Voltage": (20, 30), "kW": (20, 280),
          "Amperage": (20, 450), "Frequency": (59, 61)}


def load():
    frames = []
    for unit, fname in FILES.items():
        sheets = pd.read_excel(RAW / fname, sheet_name=None, dtype=str)  # one sheet per year
        for year, df in sheets.items():
            df = df.copy()
            df["unit"], df["year"] = unit, int(year)
            for c in NUM:  # text such as "-" or "26..1" becomes missing
                s = df[c].astype("string").str.strip().str.replace(",", ".", regex=False)
                df[c] = pd.to_numeric(s, errors="coerce")
            frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d["dt"] = pd.to_datetime(d["Date"].astype(str).str.strip() + " " + d["Time"].astype(str).str.strip().str[:5],
                             format="%d/%m/%Y %H:%M", errors="coerce")
    return d


def main():
    d = load()
    print(f"rows read: {len(d)}")
    core = d[["kW", "Exhaust_Temp", "Water_Temp", "Oil_Temp"]].notna().all(axis=1)
    c = d[core].copy()
    print(f"rows with load and all three temperatures: {len(c)}")

    bad = pd.Series(False, index=c.index)
    for col, (lo, hi) in LIMITS.items():
        b = c[col].notna() & ((c[col] < lo) | (c[col] > hi))
        print(f"  implausible {col:16s}: {int(b.sum())}")
        bad |= b
    c = c[~bad]
    print(f"rows removed: {int(bad.sum())}  ->  clean rows: {len(c)}")

    c["split"] = "validate_other_unit"
    c.loc[(c.unit == "port") & (c.year == 2021), "split"] = "tune"
    c.loc[(c.unit == "port") & (c.year > 2021), "split"] = "validate_same_unit"

    cols = ["unit", "dt", "year", "split", "Hour_Meter", "kW", "Amperage", "Frequency", "RPM",
            "Exhaust_Temp", "Water_Temp", "Oil_Temp", "Oil_Pressure", "Fuel_Pressure", "Air_Temp",
            "Battery_Voltage", "Sailing_From", "Sailing_To", "Port", "Anchorage"]
    c[cols].sort_values(["unit", "dt"]).to_csv(OUT, index=False)
    print("split sizes:", c.split.value_counts().to_dict())
    print(f"saved {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
