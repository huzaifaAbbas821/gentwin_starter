"""Fault library: the healthy twin with physical damage added, for any load and any severity.

Every fault changes one physical part of the twin. Severity s runs from 0 (healthy) to 1. The twin's physics
then decides how each sensor reacts, so effects spread naturally: for example a weak cooling-water pump cuts
the flow through the oil cooler, so the oil heats up before the thermostat-controlled coolant does.

Health classes from severity (the same for every fault):
    s = 0          Normal
    0 < s < 1/3    Warning
    1/3 <= s < 2/3 High
    s >= 2/3       Critical

Where Critical starts (s = 2/3) is anchored to a published limit for each fault:
  * the ship's own normal operating ranges (ARC Gloria data dictionary) for faults that show on a gauge
  * Caterpillar's maximum allowable exhaust back pressure (6.7 kPa) for the turbocharger / exhaust fault
  * the filter industry's maximum air-filter restriction for diesels (5.0-7.5 kPa) for the air filter
  * the range tested on the real Aalto engine for charge-air cooler fouling and injector wear
scripts/07_faults_check.py computes the anchors and the Aalto-calibrated constants and saves them in
twin/params/fault_params.json; the values below are only fallbacks.
"""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from twin import gas
from twin.electrical import electrical
from twin.engine import FuelParams, fuel_model
from twin.heat import HeatParams, split_waste_heat
from twin.temperatures import CP_AIR, TempParams, air_flow

P_AMBIENT_KPA = 101.3
DISPLACEMENT_M3 = 0.01464          # 3406C, 14.6 L
PARAMS_DIR = Path(__file__).resolve().parent / "params"
SENSOR_PARAMS_FILE = PARAMS_DIR / "sensor_params.json"
FAULT_PARAMS_FILE = PARAMS_DIR / "fault_params.json"

FAULTS = {
    "AF":    ("Air filter clogging", "inlet restriction rises; less air, extra pumping work"),
    "INJ":   ("Injector wear", "combustion efficiency falls; more fuel for the same power"),
    "TC":    ("Turbocharger / exhaust restriction", "exhaust back pressure rises; less air, hotter exhaust"),
    "CAC":   ("Charge-air cooler fouling", "charge air leaves the cooler hotter; hotter exhaust, lower efficiency"),
    "COOL":  ("Cooling-water pump / heat exchanger", "less coolant flow; oil cooler and engine cooling weaken"),
    "OILC":  ("Oil cooler fouling", "oil-cooler thermal resistance rises; hotter oil"),
    "OILP":  ("Lube oil pressure loss", "oil pump or bearing wear; lower oil pressure"),
    "FUELF": ("Fuel filter clogging", "lower fuel supply pressure"),
    "BATT":  ("Battery charging failure", "battery voltage falls"),
    "SENS":  ("Gauge drift", "one gauge (exhaust, coolant or oil) reads too high"),
}
CLASSES = ["Normal", "Warning", "High", "Critical"]
SENSORS = ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Air_Temp", "Oil_Pressure", "Fuel_Pressure",
           "Battery_Voltage", "Amperage", "Frequency", "RPM"]          # what ARC Gloria's logbook records
EXTRA_SENSORS = ["Fuel_Rate", "Exhaust_TC", "Boost_Pressure"]          # common sensors the ship does not log
EXTRA_NOISE = {"Fuel_Rate": 0.3, "Exhaust_TC": 2.0, "Boost_Pressure": 1.0}   # L/h, C, kPa (typical instrument noise)
EXTRA_STEP = {"Fuel_Rate": 0.1, "Exhaust_TC": 1.0, "Boost_Pressure": 1.0}

DEFAULT_SENSOR_PARAMS = {
    "air_temp": [80.0, 0.01], "oil_pressure": 59.0, "fuel_pressure": [43.0, -0.02], "battery_v": 26.1,
    "noise_sd": {s: 0.0 for s in SENSORS}, "offset_sd": {s: 0.0 for s in SENSORS},
    "step": {"Exhaust_Temp": 5, "Water_Temp": 1, "Oil_Temp": 1, "Air_Temp": 1, "Oil_Pressure": 1, "Fuel_Pressure": 1,
             "Battery_Voltage": 0.1, "Amperage": 1, "Frequency": 0.1, "RPM": 1},
    "gauge_exhaust_b_range": [0.086, 0.45],
}
DEFAULT_FAULT_PARAMS = {
    "af_restriction_kpa_max": 7.5,          # s = 2/3 -> 5.0 kPa
    "inj_eff_loss_max": 0.08,
    "tc_backpressure_kpa_max": 10.05,       # s = 2/3 -> 6.7 kPa
    "tc_air_loss_pct_per_kpa": 0.36,        # Aalto, 60% load
    "tc_exhaust_heat_pct_per_kpa": 3.0,     # Aalto, 60% load (fitted)
    "cac_charge_rise_c_max": 25.0,          # s = 2/3 -> +16.7 C
    "cac_eff_loss_pct_per_c": 0.12,         # Aalto, 60% load
    "cac_boost_share": 0.27,                # Aalto, 60% load (fitted): share of the full density make-up seen in boost
    "cool_flow_loss_at_critical": 0.76,
    "oilc_resistance_rise_max": 0.96,
    "oilp_drop_max": 0.49, "fuelf_drop_max": 0.60, "batt_drop_v_max": 3.15,
    "sens_drift_max": {"Exhaust_Temp": 105.0, "Water_Temp": 13.8, "Oil_Temp": 11.3},
}


def _load(path, default):
    return {**default, **json.loads(path.read_text())} if path.exists() else dict(default)


def load_sensor_params():
    return _load(SENSOR_PARAMS_FILE, DEFAULT_SENSOR_PARAMS)


def load_fault_params():
    return _load(FAULT_PARAMS_FILE, DEFAULT_FAULT_PARAMS)


def health_class(severity):
    s = np.asarray(severity, dtype=float)
    return np.select([s <= 0, s < 1 / 3, s < 2 / 3], CLASSES[:3], CLASSES[3])


def cool_flow_loss(s, fp):
    """Coolant-flow loss for severity s: 0 at s = 0, the Critical-onset value at s = 2/3, below 1 at s = 1."""
    return 1 - (1 - fp["cool_flow_loss_at_critical"]) ** (1.5 * np.asarray(s, dtype=float))


def simulate_true(kw, severity=None, sens_target="Exhaust_Temp", gauge_b=None, rpm=1800.0,
                  sensor_params=None, fault_params=None):
    """Noise-free readings for loads `kw` with fault severities `severity` = {code: array or number}.

    Returns logbook-style readings (SENSORS), extra sensors (EXTRA_SENSORS) and hidden states (true_*).
    gauge_b: exhaust-gauge sensitivity (logged change per C of real gas temperature); None = tuned value.
    """
    kw = np.asarray(kw, dtype=float)
    sev = {c: np.broadcast_to(np.asarray((severity or {}).get(c, 0.0), dtype=float), kw.shape) for c in FAULTS}
    sp = sensor_params or load_sensor_params()
    fp = fault_params or load_fault_params()
    fuel_p, heat_p, temp_p = FuelParams.load(), HeatParams.load(), TempParams.load()

    restriction = fp["af_restriction_kpa_max"] * sev["AF"]
    backpressure = fp["tc_backpressure_kpa_max"] * sev["TC"]
    charge_rise = fp["cac_charge_rise_c_max"] * sev["CAC"]
    pumping_kw = (restriction + backpressure) * DISPLACEMENT_M3 * rpm / 120.0
    eff = (1 - fp["inj_eff_loss_max"] * sev["INJ"]) * (1 - fp["cac_eff_loss_pct_per_c"] / 100 * charge_rise)
    f = fuel_model(kw, rpm=rpm, params=replace(fuel_p, eta0=fuel_p.eta0 * eff,
                                               friction_kw_1800=fuel_p.friction_kw_1800 + pumping_kw * 1800.0 / rpm))
    h = split_waste_heat(f["fuel_power_kw"] - f["p_brake_kw"], f["friction_kw"], heat_p)
    fuel = f["fuel_kg_per_h"] / 3600.0

    # air: a clogged filter lowers the inlet pressure; exhaust back pressure slows the turbocharger.
    # Charge-air cooler fouling leaves air flow unchanged (on the Aalto engine the turbocharger made up for it).
    air = air_flow(fuel, rpm, temp_p) * (1 - restriction / P_AMBIENT_KPA) * (1 - fp["tc_air_loss_pct_per_kpa"] / 100 * backpressure)
    exhaust_kw = (h["exhaust_kw"] * (1 + fp["tc_exhaust_heat_pct_per_kpa"] / 100 * backpressure)
                  + air * CP_AIR * charge_rise)
    heat_per_kg = (exhaust_kw + air * CP_AIR * (temp_p.room_temp_c - 25.0)) / (air + fuel)
    t_gas = gas.exhaust_temp_fast(heat_per_kg, air / fuel) - 273.15

    # coolant and oil: less coolant flow weakens both the engine cooling and the oil cooler
    loss = cool_flow_loss(sev["COOL"], fp)
    coolant = temp_p.thermostat_open_c + temp_p.thermostat_gain_c_per_kw / (1 - loss) * (h["coolant_kw"] + h["aftercooler_kw"])
    oil_heat = f["friction_kw"] + temp_p.oil_piston_share * (h["coolant_kw"] - f["friction_kw"])
    r_oil = temp_p.oil_cooler_c_per_kw * (1 + fp["oilc_resistance_rise_max"] * sev["OILC"]) / (1 - loss) ** 0.8
    oil = coolant + r_oil * oil_heat

    air_temp_healthy = sp["air_temp"][0] + sp["air_temp"][1] * kw
    t_charge = 273.15 + air_temp_healthy
    e = electrical(kw)
    b = temp_p.gauge_exhaust_b if gauge_b is None else gauge_b
    ref_gas, ref_read = 298.4, temp_p.gauge_exhaust_a + temp_p.gauge_exhaust_b * 298.4   # gauges agree at 110 kW
    out = {
        "Exhaust_Temp": ref_read + b * (t_gas - ref_gas),
        "Water_Temp": coolant, "Oil_Temp": oil,
        "Air_Temp": air_temp_healthy + charge_rise,
        "Oil_Pressure": sp["oil_pressure"] * (1 - fp["oilp_drop_max"] * sev["OILP"]) + 0 * kw,
        "Fuel_Pressure": (sp["fuel_pressure"][0] + sp["fuel_pressure"][1] * kw) * (1 - fp["fuelf_drop_max"] * sev["FUELF"]),
        "Battery_Voltage": sp["battery_v"] - fp["batt_drop_v_max"] * sev["BATT"] + 0 * kw,
        "Amperage": e["current_a"], "Frequency": e["frequency_hz"] + 0 * kw, "RPM": e["rpm"] + 0 * kw,
        "Fuel_Rate": f["fuel_l_per_h"], "Exhaust_TC": t_gas,
        # charge-air pressure (absolute): rises with the air pushed in; with a fouled cooler it rises a little
        # (fitted on the Aalto engine: cac_boost_share, about 14% of what would keep the air density unchanged)
        "Boost_Pressure": P_AMBIENT_KPA * air / (temp_p.air_idle_kg_s * rpm / 1800.0) * (1 + fp["cac_boost_share"] * charge_rise / t_charge),
        "true_fuel_l_per_h": f["fuel_l_per_h"], "true_exhaust_gas_c": t_gas, "true_air_kg_s": air,
        "true_efficiency": f["eta_electrical"],
    }
    out[sens_target] = out[sens_target] + fp["sens_drift_max"][sens_target] * sev["SENS"]
    return out


def read_gauges(true, rng, sensor_params=None, offsets=None):
    """Turn noise-free values into logbook readings: per-reading noise, then rounding to the gauge step."""
    sp = sensor_params or load_sensor_params()
    out = dict(true)
    for s in SENSORS + EXTRA_SENSORS:
        noise, step = (sp["noise_sd"][s], sp["step"][s]) if s in SENSORS else (EXTRA_NOISE[s], EXTRA_STEP[s])
        v = np.asarray(true[s], dtype=float) + (offsets or {}).get(s, 0.0)
        v = v + rng.normal(0.0, noise, v.shape)
        out[s] = np.round(v / step) * step
    return out
