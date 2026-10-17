"""The whole healthy twin in one call: load in, ARC Gloria-style sensor readings out.

    from twin.simulate import simulate
    r = simulate(110)                 # port generator at 110 kW
    r = simulate([80, 110, 150], unit="stbd")

Readings use the same names as the ARC Gloria logbook (Exhaust_Temp, Water_Temp, Oil_Temp, Amperage,
Frequency, RPM). Internal states (fuel, heat flows, real gas temperature) are returned too.
"""
import json
from pathlib import Path

import numpy as np

from twin.electrical import electrical
from twin.temperatures import engine_temperatures

OFFSETS_FILE = Path(__file__).resolve().parent / "params" / "unit_offsets.json"


def unit_offsets(unit):
    if OFFSETS_FILE.exists():
        return json.loads(OFFSETS_FILE.read_text()).get(unit, {})
    return {}


def simulate(p_e_kw, unit="port"):
    p = np.asarray(p_e_kw, dtype=float)
    t = engine_temperatures(p, offsets=unit_offsets(unit))
    e = electrical(p)
    readings = {"kW": p, "Exhaust_Temp": t["gauge_exhaust_c"], "Water_Temp": t["gauge_coolant_c"],
                "Oil_Temp": t["gauge_oil_c"], "Amperage": e["current_a"], "Frequency": e["frequency_hz"], "RPM": e["rpm"]}
    states = {"fuel_l_per_h": t["fuel_l_per_h"], "efficiency": t["eta_electrical"], "exhaust_gas_c": t["exhaust_gas_c"],
              "air_kg_s": t["air_kg_s"], "coolant_kw": t["coolant_kw"], "exhaust_kw": t["exhaust_kw"],
              "power_factor": e["power_factor"]}
    return {**readings, **states}
