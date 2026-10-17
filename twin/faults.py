"""Fault library: the healthy twin with physical damage added, for any load and any severity.

Every fault changes one physical part of the twin. Severity s runs from 0 (healthy) to 1 (end of the
scale below). The twin's physics then decides how each sensor reacts, so effects spread naturally: for example a
fouled charge-air cooler makes the charge air hotter and thinner, so less air enters and the exhaust gets hotter.

Health classes from severity (the same for every fault):
    s = 0          Normal
    0 < s < 1/3    Warning
    1/3 <= s < 2/3 High
    s >= 2/3       Critical

The s = 1 ends of the scales are engineering assumptions, written here so they can be checked and changed.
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
SENSOR_PARAMS_FILE = Path(__file__).resolve().parent / "params" / "sensor_params.json"

FAULTS = {
    "AF":    ("Air filter clogging",            "inlet restriction 0 to 6 kPa (dirty-filter limit, assumed)"),
    "INJ":   ("Injector wear",                  "combustion efficiency 0 to 8% lower"),
    "TC":    ("Turbocharger degradation",       "air flow 0 to 15% lower, plus up to 3 kW extra pumping loss"),
    "CAC":   ("Charge-air cooler fouling",      "cooler loses 0 to 100% of its cooling; charge air hotter"),
    "COOL":  ("Cooling system degradation",     "pump / heat exchanger capacity 0 to 90% lower"),
    "OILC":  ("Oil cooler fouling",             "oil-cooler thermal resistance 0 to 200% higher"),
    "OILP":  ("Lube oil pressure loss",         "oil pressure 0 to 60% lower (oil pump or bearing wear)"),
    "FUELF": ("Fuel filter clogging",           "fuel supply pressure 0 to 50% lower"),
    "BATT":  ("Battery charging failure",       "battery voltage 0 to 3.5 V lower"),
    "SENS":  ("Gauge drift",                    "one gauge drifts: exhaust 0 to +40 C, coolant or oil 0 to +12 C"),
}
CLASSES = ["Normal", "Warning", "High", "Critical"]
SENSORS = ["Exhaust_Temp", "Water_Temp", "Oil_Temp", "Air_Temp", "Oil_Pressure", "Fuel_Pressure",
           "Battery_Voltage", "Amperage", "Frequency", "RPM"]          # what ARC Gloria's logbook records
EXTRA_SENSORS = ["Fuel_Rate", "Exhaust_TC", "Boost_Pressure"]          # common sensors the ship does not log
EXTRA_NOISE = {"Fuel_Rate": 0.3, "Exhaust_TC": 2.0, "Boost_Pressure": 1.0}   # L/h, C, kPa (typical instrument noise)
EXTRA_STEP = {"Fuel_Rate": 0.1, "Exhaust_TC": 1.0, "Boost_Pressure": 1.0}

# Healthy levels of the logbook signals not covered by Modules 1-4. scripts/07_faults_check.py tunes them on
# port 2021 and saves them with the sensor noise model; these defaults are only a fallback.
DEFAULT_SENSOR_PARAMS = {
    "air_temp": [80.0, 0.01], "oil_pressure": 59.0,
    "fuel_pressure": [43.0, -0.02], "battery_v": 26.1,
    "noise_sd": {s: 0.0 for s in SENSORS}, "offset_sd": {s: 0.0 for s in SENSORS},
    "step": {"Exhaust_Temp": 5, "Water_Temp": 1, "Oil_Temp": 1, "Air_Temp": 1, "Oil_Pressure": 1, "Fuel_Pressure": 1,
             "Battery_Voltage": 0.1, "Amperage": 1, "Frequency": 0.1, "RPM": 1},
    "gauge_exhaust_b_range": [0.086, 0.45],
}


def load_sensor_params():
    if SENSOR_PARAMS_FILE.exists():
        return {**DEFAULT_SENSOR_PARAMS, **json.loads(SENSOR_PARAMS_FILE.read_text())}
    return dict(DEFAULT_SENSOR_PARAMS)


def health_class(severity):
    s = np.asarray(severity, dtype=float)
    return np.select([s <= 0, s < 1 / 3, s < 2 / 3], CLASSES[:3], CLASSES[3])


def simulate_true(kw, severity=None, sens_target="Exhaust_Temp", gauge_b=None, rpm=1800.0, sensor_params=None):
    """Noise-free readings for loads `kw` with fault severities `severity` = {code: array or number}.

    Returns logbook-style readings (SENSORS) and hidden physical states (prefixed true_).
    gauge_b: exhaust-gauge sensitivity (logged change per C of real gas temperature); None = tuned value.
    """
    kw = np.asarray(kw, dtype=float)
    sev = {c: np.broadcast_to(np.asarray((severity or {}).get(c, 0.0), dtype=float), kw.shape) for c in FAULTS}
    sp = sensor_params or load_sensor_params()
    fp, hp, tp = FuelParams.load(), HeatParams.load(), TempParams.load()

    # engine: injector wear lowers combustion efficiency; clogged filter / worn turbo add pumping loss
    restriction_kpa = 6.0 * sev["AF"]
    pumping_kw = restriction_kpa * DISPLACEMENT_M3 * rpm / 120.0 + 3.0 * sev["TC"]
    f = fuel_model(kw, rpm=rpm, params=replace(fp, eta0=fp.eta0 * (1 - 0.08 * sev["INJ"]),
                                               friction_kw_1800=fp.friction_kw_1800 + pumping_kw * 1800.0 / rpm))
    waste = f["fuel_power_kw"] - f["p_brake_kw"]
    h = split_waste_heat(waste, f["friction_kw"], hp)

    # charge air: a fouled cooler leaves heat in the air (which ends up in the exhaust) and makes it less dense
    fuel = f["fuel_kg_per_h"] / 3600.0
    air_healthy = air_flow(fuel, rpm, tp)
    cac_heat_left = sev["CAC"] * h["aftercooler_kw"]
    charge_rise = cac_heat_left / (air_healthy * CP_AIR)
    air_temp_healthy = sp["air_temp"][0] + sp["air_temp"][1] * kw
    density = (273.15 + air_temp_healthy) / (273.15 + air_temp_healthy + charge_rise)
    air = air_healthy * (1 - restriction_kpa / P_AMBIENT_KPA) * (1 - 0.15 * sev["TC"]) * density
    exhaust_kw = h["exhaust_kw"] + cac_heat_left
    aftercooler_kw = h["aftercooler_kw"] - cac_heat_left
    heat_per_kg = (exhaust_kw + air * CP_AIR * (tp.room_temp_c - 25.0)) / (air + fuel)
    t_gas = gas.exhaust_temp_fast(heat_per_kg, air / fuel) - 273.15

    # coolant and oil
    gain = tp.thermostat_gain_c_per_kw / (1 - 0.9 * sev["COOL"])
    coolant = tp.thermostat_open_c + gain * (h["coolant_kw"] + aftercooler_kw)
    oil_heat = f["friction_kw"] + tp.oil_piston_share * (h["coolant_kw"] - f["friction_kw"])
    oil = coolant + tp.oil_cooler_c_per_kw * (1 + 2.0 * sev["OILC"]) * oil_heat
    oil_p = sp["oil_pressure"] * (1 - 0.6 * sev["OILP"]) + 0 * kw

    e = electrical(kw)
    b = tp.gauge_exhaust_b if gauge_b is None else gauge_b
    ref_gas, ref_read = 298.4, tp.gauge_exhaust_a + tp.gauge_exhaust_b * 298.4   # gauges agree at 110 kW
    out = {
        "Exhaust_Temp": ref_read + b * (t_gas - ref_gas),
        "Water_Temp": coolant, "Oil_Temp": oil,
        "Air_Temp": air_temp_healthy + charge_rise,
        "Oil_Pressure": oil_p,
        "Fuel_Pressure": (sp["fuel_pressure"][0] + sp["fuel_pressure"][1] * kw) * (1 - 0.5 * sev["FUELF"]),
        "Battery_Voltage": sp["battery_v"] - 3.5 * sev["BATT"] + 0 * kw,
        "Amperage": e["current_a"], "Frequency": e["frequency_hz"] + 0 * kw, "RPM": e["rpm"] + 0 * kw,
        "Fuel_Rate": f["fuel_l_per_h"], "Exhaust_TC": t_gas,
        # charge-air pressure (absolute): rises with the air the turbo pushes in; a fouled cooler does not change it
        "Boost_Pressure": P_AMBIENT_KPA * air / density / (tp.air_idle_kg_s * rpm / 1800.0),
        "true_fuel_l_per_h": f["fuel_l_per_h"], "true_exhaust_gas_c": t_gas, "true_air_kg_s": air,
        "true_efficiency": f["eta_electrical"],
    }
    drift = {"Exhaust_Temp": 40.0, "Water_Temp": 12.0, "Oil_Temp": 12.0}
    out[sens_target] = out[sens_target] + drift[sens_target] * sev["SENS"]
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
