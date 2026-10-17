"""Module 3: temperatures of the Caterpillar 3406C generator set (exhaust, coolant, oil).

Builds on Module 2 (heat flows) and turns heat into temperatures:

  Exhaust gas : air flow from a simple turbocharger model, then the gas temperature that carries the
                Module 2 exhaust heat:  exhaust_kW + intake-air heat = exhaust mass flow x heat per kg(T)
  Coolant     : thermostat-controlled. The thermostat opens a little more as the coolant heat grows, so the
                coolant temperature rises slowly with load:  T_coolant = T_open + gain x (coolant + aftercooler kW)
  Oil         : the oil cooler sits in the coolant circuit, so oil runs above the coolant by the oil heat
                times the cooler's thermal resistance:  T_oil = T_coolant + R x (friction + share x combustion heat)

Sensor layer (what ARC Gloria's logbook shows):
  The logged exhaust temperature moves far less with load than the gas does, so the exhaust gauge is
  modelled as a linear reading of the gas temperature:  reading = a + b x T_gas.
  Coolant and oil readings are taken as the modelled temperatures.

Physics parameters (air flow, intake temperature) come from Caterpillar data and are not tuned on ARC Gloria.
Thermostat, oil-cooler and gauge parameters are tuned on ARC Gloria port 2021 by scripts/05_temperatures.py.
"""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from twin import gas
from twin.heat import heat_split

PARAMS_FILE = Path(__file__).resolve().parent / "params" / "temperature_params.json"
CP_AIR = 1.006  # kJ/kg/K


@dataclass
class TempParams:
    # physics, set before looking at ARC Gloria
    air_idle_kg_s: float = 0.20      # air flow at no load and 1800 rpm (turbo hardly boosting); scales with rpm
    air_per_fuel: float = 14.0       # extra air per kg of fuel from turbo boost; matches the 1800 rpm Cat sheets
    room_temp_c: float = 40.0        # engine-room air drawn into the engine (assumption for a tropical ship)
    # tuned on ARC Gloria port 2021
    thermostat_open_c: float = 82.9      # coolant temperature with no heat load
    thermostat_gain_c_per_kw: float = 0.033
    oil_cooler_c_per_kw: float = 0.362   # oil-cooler thermal resistance
    oil_piston_share: float = 0.057      # share of combustion heat picked up by the oil (piston cooling)
    gauge_exhaust_a: float = 264.7       # exhaust gauge: reading = a + b x T_gas
    gauge_exhaust_b: float = 0.086

    def save(self, path=PARAMS_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path=PARAMS_FILE):
        return cls(**json.loads(Path(path).read_text())) if Path(path).exists() else cls()


def air_flow(fuel_kg_s, rpm=1800.0, params=None):
    """Air mass flow (kg/s): a no-load part that scales with speed plus turbo boost that grows with fuel."""
    p = params or TempParams.load()
    return p.air_idle_kg_s * rpm / 1800.0 + p.air_per_fuel * np.asarray(fuel_kg_s, dtype=float)


def exhaust_gas_temp(exhaust_kw, air_kg_s, fuel_kg_s, room_c=40.0):
    """Gas temperature (C) that carries exhaust_kw (heat above 25 C) plus the heat the warm intake air brought in."""
    ex, ma, mf = np.broadcast_arrays(np.asarray(exhaust_kw, float), np.asarray(air_kg_s, float), np.asarray(fuel_kg_s, float))
    out = np.empty(ex.shape)
    for i in np.ndindex(ex.shape):
        mx, afr = ma[i] + mf[i], ma[i] / mf[i]
        target = ex[i] + ma[i] * CP_AIR * (room_c - 25.0)
        out[i] = brentq(lambda Tk: mx * gas.exhaust_heat_per_kg(afr, Tk, n=60) - target, 280.0, 1600.0) - 273.15
    return out


def engine_temperatures(p_e_kw, rpm=1800.0, rated_ekw=260.0, cooling="heat_exchanger",
                        temp_params=None, heat_params=None, fuel_params=None, offsets=None):
    """Temperatures for an electrical load (kW). Works on numbers or numpy arrays.

    Returns Module 2's results plus: air_kg_s, exhaust_gas_c, coolant_c, oil_c and the logbook readings
    gauge_exhaust_c, gauge_coolant_c, gauge_oil_c. `offsets` (dict) shifts the readings for a specific unit,
    e.g. {"exhaust": 10, "coolant": -6, "oil": -6} for a generator whose gauges read differently.
    """
    p = temp_params or TempParams.load()
    h = heat_split(p_e_kw, rpm=rpm, rated_ekw=rated_ekw, cooling=cooling, fuel_params=fuel_params, heat_params=heat_params)
    fuel = h["fuel_kg_per_h"] / 3600.0
    air = air_flow(fuel, rpm, p)
    t_gas = exhaust_gas_temp(h["exhaust_kw"], air, fuel, p.room_temp_c)
    coolant = p.thermostat_open_c + p.thermostat_gain_c_per_kw * (h["coolant_kw"] + h["aftercooler_kw"])
    oil_heat = h["friction_kw"] + p.oil_piston_share * (h["coolant_kw"] - h["friction_kw"])
    oil = coolant + p.oil_cooler_c_per_kw * oil_heat
    off = {"exhaust": 0.0, "coolant": 0.0, "oil": 0.0, **(offsets or {})}
    out = dict(h)
    out.update({"air_kg_s": air, "exhaust_gas_c": t_gas, "coolant_c": coolant, "oil_c": oil,
                "gauge_exhaust_c": p.gauge_exhaust_a + p.gauge_exhaust_b * t_gas + off["exhaust"],
                "gauge_coolant_c": coolant + off["coolant"], "gauge_oil_c": oil + off["oil"]})
    return out
