"""Module 1: fuel and power model of the Caterpillar 3406C generator set.

Steady-state energy chain, from the electrical load back to the fuel:

    electrical load P_e
      + generator losses      L_gen  = L0 + L1 * (P_e / P_rated)^2      (iron/windage + copper)
      + radiator fan          P_fan  (only for radiator-cooled sets)
      = brake power           P_b
      + engine friction       P_fr   = P_fr,1800 * (rpm / 1800)          (constant friction mean effective pressure)
      = indicated power       P_i
    fuel power  Q_fuel = P_i / eta_ind,   eta_ind = eta0 * (1 - c * P_b / 300 kW)

Fuel power is converted to litres per hour with the fuel properties printed on every
Caterpillar spec sheet: density 838.9 g/L and lower heating value 42 780 kJ/kg.

Free parameters (fitted by scripts/03_calibrate_fuel.py to the 60 Hz spec sheets):
    friction_kw_1800, eta0, c, fan_kw
Fixed from the 300 kVA industrial sheet: generator loss at full load = 19 kW per 240 ekW,
split 50/50 between constant losses and load-squared losses (assumption).
"""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

import numpy as np

FUEL_DENSITY_KG_PER_L = 0.8389  # 838.9 g/L (spec-sheet fuel definition)
FUEL_LHV_KJ_PER_KG = 42780.0    # 42 780 kJ/kg (spec-sheet fuel definition)
GEN_LOSS_FRACTION_FULL = 19.0 / 240.0  # industrial sheet: 19 kW generator heat at 240 ekW
GEN_LOSS_CONSTANT_SHARE = 0.5          # assumption: half constant, half load-squared

PARAMS_FILE = Path(__file__).resolve().parent / "params" / "fuel_params.json"


@dataclass
class FuelParams:
    friction_kw_1800: float = 29.1   # engine friction power at 1800 rpm (kW)
    eta0: float = 0.492              # indicated efficiency at zero brake power
    c: float = 0.098                 # fall of indicated efficiency per 300 kW of brake power
    fan_kw: float = 7.4              # radiator fan power at 1800 rpm (kW)

    def save(self, path=PARAMS_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path=PARAMS_FILE):
        return cls(**json.loads(Path(path).read_text())) if Path(path).exists() else cls()


def fuel_model(p_e_kw, rpm=1800.0, rated_ekw=260.0, cooling="heat_exchanger", params=None):
    """Return the energy chain for an electrical load (kW). Works on numbers or numpy arrays.

    cooling: "heat_exchanger" (ARC Gloria sets, LEHM1604 / LEHM5121) or "radiator" (LEHM1609).
    """
    p = params or FuelParams.load()
    p_e = np.asarray(p_e_kw, dtype=float)
    gen_full = GEN_LOSS_FRACTION_FULL * rated_ekw
    gen_loss = gen_full * (GEN_LOSS_CONSTANT_SHARE + (1 - GEN_LOSS_CONSTANT_SHARE) * (p_e / rated_ekw) ** 2)
    fan = p.fan_kw * (rpm / 1800.0) ** 3 if cooling == "radiator" else 0.0
    p_brake = p_e + gen_loss + fan
    friction = p.friction_kw_1800 * (rpm / 1800.0)
    eta_ind = p.eta0 * (1.0 - p.c * p_brake / 300.0)
    p_ind = p_brake + friction
    q_fuel = p_ind / eta_ind
    fuel_kg_h = q_fuel * 3600.0 / FUEL_LHV_KJ_PER_KG
    return {
        "p_electrical_kw": p_e,
        "generator_loss_kw": gen_loss,
        "fan_kw": np.broadcast_to(fan, p_e.shape) * 1.0,
        "p_brake_kw": p_brake,
        "friction_kw": np.broadcast_to(friction, p_e.shape) * 1.0,
        "p_indicated_kw": p_ind,
        "eta_indicated": eta_ind,
        "fuel_power_kw": q_fuel,
        "fuel_kg_per_h": fuel_kg_h,
        "fuel_l_per_h": fuel_kg_h / FUEL_DENSITY_KG_PER_L,
        "eta_electrical": p_e / q_fuel,
        "sfc_g_per_kwh_e": 1000.0 * fuel_kg_h / np.where(p_e > 0, p_e, np.nan),
    }
