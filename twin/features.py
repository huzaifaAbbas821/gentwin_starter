"""Physics-informed features for the AI models: the same code runs on synthetic and on real ARC Gloria data.

Idea: the healthy twin says what each gauge SHOULD read at the current load. The difference
(residual = reading - healthy twin) removes the effect of load, so what is left is gauge offset, noise and faults.
For every gauge the model then sees, over the readings so far in the record (never the future):
    *_r24    mean residual over the last 24 readings (about a day)
    *_r6     mean residual over the last 6 readings
    *_sd24   spread of the residual over the last 24 readings
    *_chg    change of the 24-reading mean since the start of the record (removes a gauge's fixed offset)
    *_trend  last 6 minus last 24 (is it moving now?)
plus the load (kW now and its 24-reading mean).
"""
import numpy as np
import pandas as pd

from twin.faults import EXTRA_SENSORS, SENSORS, simulate_true

LOGBOOK_GAUGES = [s for s in SENSORS]
WINDOW, SHORT, BASELINE = 24, 6, 24


def healthy_expectation(kw):
    """What each gauge reads on a healthy generator (no offsets, no noise) at loads kw."""
    return simulate_true(np.asarray(kw, dtype=float))


def make_features(df, group_col, gauges=None):
    """Feature table for df (rows in time order within each group). Returns a DataFrame aligned with df."""
    gauges = gauges or LOGBOOK_GAUGES
    exp = healthy_expectation(df["kW"].to_numpy())
    res = pd.DataFrame({g: df[g].to_numpy(dtype=float) - exp[g] for g in gauges}, index=df.index)
    grp = res.groupby(df[group_col].to_numpy())
    r24 = grp.transform(lambda s: s.rolling(WINDOW, min_periods=1).mean())
    r6 = grp.transform(lambda s: s.rolling(SHORT, min_periods=1).mean())
    sd24 = grp.transform(lambda s: s.rolling(WINDOW, min_periods=2).std()).fillna(0.0)
    base = grp.transform(lambda s: s.iloc[:BASELINE].mean())
    out = pd.concat([r24.add_suffix("_r24"), r6.add_suffix("_r6"), sd24.add_suffix("_sd24"),
                     (r24 - base).add_suffix("_chg"), (r6 - r24).add_suffix("_trend")], axis=1)
    kw = df["kW"].astype(float)
    out["kW"] = kw.to_numpy()
    out["kW_r24"] = kw.groupby(df[group_col].to_numpy()).transform(lambda s: s.rolling(WINDOW, min_periods=1).mean()).to_numpy()
    return out


def gauge_sets():
    return {"logbook": LOGBOOK_GAUGES, "logbook+3": LOGBOOK_GAUGES + EXTRA_SENSORS}
