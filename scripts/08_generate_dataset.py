"""Faults stage, part 2: generate the labelled dataset.

Each episode is about 300 logbook readings (about one reading per hour) of one generator:
  * load   : a real stretch of ARC Gloria's kW log, so the operating pattern is real
  * gauges : their own offsets and exhaust-gauge sensitivity, drawn from what the logbook shows
  * fault  : none (healthy episodes) or one fault that starts at a random time and worsens,
             linearly or faster and faster, at a random rate
Labels on every row: fault type, severity (0-1), health class (Normal / Warning / High / Critical),
and steps_to_critical (readings left until the fault turns Critical: the "predictive" label).

Output: data/synthetic/gentwin_dataset.csv   (one row per reading)
        data/synthetic/gentwin_episodes.csv  (one row per episode: its settings)
        docs/figures/dataset_examples.png

Run from the project folder (after 07_faults_check.py):
    python scripts/08_generate_dataset.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twin.faults import (EXTRA_SENSORS, FAULTS, SENSORS, health_class, load_sensor_params,  # noqa: E402
                         read_gauges, simulate_true)

SEED = 2026
EPISODE_LEN = 300
N_HEALTHY = 60
N_PER_FAULT = 40
# v3: extra healthy episodes, so the false-alarm rate is measured on many healthy machines, not 15.
# They come from their own random stream (SEED + 1) and are appended at the end, so the first 460 episodes
# (dataset v2) stay exactly the same.
N_EXTRA_HEALTHY = 140
EXTRA_SEED = SEED + 1
# v4: more episodes of everything (150 per fault, 400 healthy in total), from a third random stream (SEED + 2),
# appended after the 600 episodes of v3, which stay exactly the same.
V4_EXTRA_PER_FAULT = 110
V4_EXTRA_HEALTHY = 200
V4_SEED = SEED + 2
OUT_DIR = ROOT / "data/synthetic"


def load_profiles():
    d = pd.read_csv(ROOT / "data/processed/arc_gloria_generators_clean.csv", parse_dates=["dt"]).sort_values(["unit", "dt"])
    return {f"{u}_{y}": g.kW.to_numpy() for (u, y), g in d.groupby(["unit", "year"])}


def make_episode(i, fault, rng, profiles, sp):
    key = rng.choice(sorted(profiles))
    series = profiles[key]
    start = rng.integers(0, len(series))
    kw = np.take(series, np.arange(start, start + EPISODE_LEN), mode="wrap")
    step = np.arange(EPISODE_LEN)
    offsets = {s: rng.normal(0.0, sp["offset_sd"][s]) for s in SENSORS}
    gauge_b = rng.uniform(*sp["gauge_exhaust_b_range"])
    meta = {"episode": i, "fault": fault, "load_profile": key, "gauge_exhaust_b": gauge_b,
            **{f"offset_{s}": offsets[s] for s in SENSORS}}
    sev = np.zeros(EPISODE_LEN)
    to_crit = np.full(EPISODE_LEN, np.nan)
    target = "Exhaust_Temp"
    if fault != "NONE":
        onset = rng.uniform(0.15, 0.5) * EPISODE_LEN
        duration = rng.uniform(0.4, 1.5) * EPISODE_LEN          # readings from onset until severity 1
        shape = rng.choice([1.0, 2.0])                           # 1 = steady wear, 2 = speeding up
        sev = np.clip(np.where(step >= onset, (step - onset) / duration, 0.0) ** shape, 0, 1)
        t_crit = onset + duration * (2 / 3) ** (1 / shape)
        to_crit = np.maximum(t_crit - step, 0.0)
        if fault == "SENS":
            target = rng.choice(["Exhaust_Temp", "Water_Temp", "Oil_Temp"])
        meta.update({"onset_step": onset, "steps_to_full_severity": duration, "shape": shape,
                     "critical_step": t_crit, "sensor_drifting": target if fault == "SENS" else "none"})
    true = simulate_true(kw, {fault: sev} if fault != "NONE" else {}, sens_target=target, gauge_b=gauge_b, sensor_params=sp)
    read = read_gauges(true, rng, sp, offsets)
    df = pd.DataFrame({"episode": i, "step": step, "fault": fault, "sensor_drifting": target if fault == "SENS" else "none",
                       "severity": sev, "health_class": health_class(sev), "steps_to_critical": to_crit, "kW": kw})
    for s in SENSORS + EXTRA_SENSORS:
        df[s] = read[s]
    for s in ["true_fuel_l_per_h", "true_exhaust_gas_c", "true_air_kg_s", "true_efficiency"]:
        df[s] = true[s]
    return df, meta


def plot_examples(data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = ROOT / "docs/figures"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c9c8c2", "axes.labelcolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    status = {"Warning": "#fab219", "High": "#ec835a", "Critical": "#d03b3b"}
    picks = [("COOL", "Water_Temp", "Coolant temperature (C)"), ("OILC", "Oil_Temp", "Oil temperature (C)"),
             ("OILP", "Oil_Pressure", "Oil pressure (psi)"), ("CAC", "Air_Temp", "Charge-air temperature (C)")]
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.2), sharex=True)
    for ax, (fault, col, title) in zip(axes.ravel(), picks):
        eps = data[data.fault == fault].groupby("episode").severity.max()
        ep = data[data.episode == eps[eps >= 0.9].index[0]] if (eps >= 0.9).any() else data[data.episode == eps.idxmax()]
        for cls, c in status.items():
            idx = ep.step[ep.health_class == cls]
            if len(idx):
                ax.axvspan(idx.min(), idx.max() + 1, color=c, alpha=0.18, lw=0)
                ax.text((idx.min() + idx.max()) / 2, 1.0, cls, transform=ax.get_xaxis_transform(), ha="center",
                        va="bottom", fontsize=8, color="#52514e")
        ax.plot(ep.step, ep[col], ".", ms=3, color="#2b2a27")
        ax.set_title(f"{FAULTS[fault][0]}: {title}", loc="left", fontsize=9.5, color="#2b2a27", pad=14)
        ax.grid(color="#ecebe7", lw=0.6)
        for sp_ in ("top", "right"):
            ax.spines[sp_].set_visible(False)
    for ax in axes[1]:
        ax.set_xlabel("Reading number (about one per hour)")
    fig.tight_layout()
    fig.savefig(fig_dir / "dataset_examples.png", dpi=200)
    print("saved docs/figures/dataset_examples.png")


def main():
    rng = np.random.default_rng(SEED)
    sp = load_sensor_params()
    profiles = load_profiles()
    plan = ["NONE"] * N_HEALTHY + [f for f in FAULTS for _ in range(N_PER_FAULT)]
    parts, metas = [], []
    for i, fault in enumerate(plan):
        df, meta = make_episode(i, fault, rng, profiles, sp)
        parts.append(df.assign(batch="v2"))
        metas.append({**meta, "batch": "v2"})
    rng_extra = np.random.default_rng(EXTRA_SEED)
    for k in range(N_EXTRA_HEALTHY):
        df, meta = make_episode(len(plan) + k, "NONE", rng_extra, profiles, sp)
        parts.append(df.assign(batch="extra_healthy"))
        metas.append({**meta, "batch": "extra_healthy"})
    rng_v4 = np.random.default_rng(V4_SEED)
    plan_v4 = ["NONE"] * V4_EXTRA_HEALTHY + [f for f in FAULTS for _ in range(V4_EXTRA_PER_FAULT)]
    first = len(plan) + N_EXTRA_HEALTHY
    for k, fault in enumerate(plan_v4):
        df, meta = make_episode(first + k, fault, rng_v4, profiles, sp)
        parts.append(df.assign(batch="v4_extra"))
        metas.append({**meta, "batch": "v4_extra"})
    data = pd.concat(parts, ignore_index=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data.round(3).to_csv(OUT_DIR / "gentwin_dataset.csv", index=False)
    pd.DataFrame(metas).round(3).to_csv(OUT_DIR / "gentwin_episodes.csv", index=False)
    n_healthy = N_HEALTHY + N_EXTRA_HEALTHY + V4_EXTRA_HEALTHY
    n_per_fault = N_PER_FAULT + V4_EXTRA_PER_FAULT
    print(f"Episodes: {first + len(plan_v4)}  ({n_healthy} healthy + {n_per_fault} per fault x {len(FAULTS)} faults)")
    print(f"  v2 : episodes 0-{len(plan) - 1} (seed {SEED}), unchanged")
    print(f"  v3 : episodes {len(plan)}-{first - 1}, {N_EXTRA_HEALTHY} extra healthy (seed {EXTRA_SEED}), unchanged")
    print(f"  v4 : episodes {first}-{first + len(plan_v4) - 1}, {V4_EXTRA_HEALTHY} healthy + {V4_EXTRA_PER_FAULT} per fault (seed {V4_SEED})")
    print(f"Rows    : {len(data):,}  ({EPISODE_LEN} readings per episode)")
    print("\nRows per fault and health class:")
    t = pd.crosstab(data.fault, data.health_class)[["Normal", "Warning", "High", "Critical"]]
    t["episodes"] = data.groupby("fault").episode.nunique()
    print(t.to_string())
    print("\nColumns:")
    print("  labels   : fault, sensor_drifting, severity, health_class, steps_to_critical")
    print("  logbook  : " + ", ".join(SENSORS) + "  (what ARC Gloria records)")
    print("  extra    : " + ", ".join(EXTRA_SENSORS) + "  (common sensors the ship does not log)")
    print("  hidden   : true_* (the twin's internal values; never use them as model inputs)")
    print(f"\nsaved {(OUT_DIR / 'gentwin_dataset.csv').relative_to(ROOT)} and gentwin_episodes.csv")
    plot_examples(data)


if __name__ == "__main__":
    main()
