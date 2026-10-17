"""Measure how each Aalto fault changes the engine signals (targets for the L3 check).

Input : data/raw/aalto/Reference_Data.csv and any scenario files under data/raw/aalto/<fault folder>/
Output: data/processed/aalto_reference_by_load.csv
        data/processed/aalto_reference_heat_balance.csv
        data/processed/aalto_fault_signatures.csv   (one row per fault file x signal)

Notes on the data:
  * 999 is a sensor-error code -> treated as missing.
  * "Fuel Flow" is kg/h (the dictionary says m3/h, but energy / flow gives 41.8 MJ/kg).
  * Rated power is estimated as 60%-load shaft power / 0.6 (about 257 kW).

Run from the project folder:
    python scripts/02_aalto_signatures.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/aalto"
OUT = ROOT / "data/processed"
RATED_KW = 257.0

SIGNALS = ["Compressor Filter Loss", "Turbine Back Pressure", "Shaft Power", "Fuel Flow", "Charge Air Press.",
           "No.1 Exh.Gas Temp.", "No.2 Exh.Gas Temp.", "No.3 Exh.Gas Temp.", "Exh.Gas Temp. Turbine In",
           "Exh.Gas Temp. Turbine Out", "Charge Air IC Air Temp. In", "Charge Air IC Air Temp. Out",
           "Cooling Water Temp. Engine Out I", "LO Temp. Engine Out", "Exh. Gas Mass Flow",
           "Effective Efficiency", "Engine room Temp."]


def read(path):
    df = pd.read_csv(path, header=0, skiprows=[1, 2], encoding="utf-8")  # 3-row header
    return df.replace(999.0, np.nan)


def reference():
    ref = read(RAW / "Reference_Data.csv")
    ref["band"] = (100 * ref["Shaft Power"] / RATED_KW / 10).round() * 10
    g = ref.groupby("band")
    by_load = g[[s for s in SIGNALS if s in ref]].median().round(2)
    by_load.insert(0, "n_rows", g.size())
    by_load[by_load.n_rows > 300].to_csv(OUT / "aalto_reference_by_load.csv")

    parts = {"shaft": "Shaft Power", "exhaust": "Exh.Gas Total Power", "cooling_water": "Loss with cooling water",
             "lube_oil": "Loss with LO", "charge_air_cooler": "Loss in Charge Air IC"}
    share = pd.DataFrame({k: ref[v] for k, v in parts.items()}).div(ref["Total Input Energy"], axis=0) * 100
    share = share[((share >= 0) & (share < 80)).all(axis=1)]
    share["band"] = ref["band"]
    hb = share.groupby("band").median().round(1)
    hb["sum_listed"] = hb[list(parts)].sum(axis=1).round(1)
    hb["n"] = share.groupby("band").size()
    hb[hb.n > 300].to_csv(OUT / "aalto_reference_heat_balance.csv")
    print("reference: by-load and heat-balance tables saved")
    return ref


def signatures(ref):
    rows = []
    for path in sorted(RAW.glob("*/*.csv")):
        df = read(path)
        if "Anomaly State" not in df:
            continue
        flt = df[df["Anomaly State"] == 1]
        pre = df[df["Anomaly State"] == 0]
        if len(pre) == 0:  # injector files: no pre-fault segment -> compare with reference at same load
            load = 100 * flt["Shaft Power"].median() / RATED_KW
            pre = ref[(100 * ref["Shaft Power"] / RATED_KW - load).abs() < 2.5]
            baseline = "reference_at_same_load"
        else:
            baseline = "pre_fault_segment"
        severe = flt[flt["Time_rel"] >= flt["Time_rel"].quantile(0.8)]  # most severe 20%
        for s in SIGNALS:
            if s not in df or s not in pre or df[s].notna().sum() == 0:
                continue
            a, b, sd = pre[s].median(), severe[s].median(), pre[s].std()
            rows.append({"file": path.relative_to(RAW).as_posix(), "baseline": baseline, "signal": s,
                         "before": round(a, 3), "fault": round(b, 3), "delta": round(b - a, 3),
                         "delta_pct": round(100 * (b - a) / a, 2) if a else np.nan,
                         "delta_over_noise": round(abs(b - a) / sd, 1) if sd else np.nan})
        print(f"  {path.relative_to(RAW).as_posix()}  ({baseline})")
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "aalto_fault_signatures.csv", index=False)
    print(f"fault signatures saved for {out['file'].nunique() if len(out) else 0} file(s)")


if __name__ == "__main__":
    signatures(reference())
