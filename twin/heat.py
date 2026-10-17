"""Module 2: where the fuel energy goes (heat split) for the Caterpillar 3406C generator set.

Energy conservation, using Module 1 for the fuel and the shaft power:

    fuel energy = electricity + generator heat + fan + waste heat of the engine
    waste heat W = fuel energy - brake power

The engine's waste heat is divided into four buckets:

    coolant (jacket water, incl. oil cooler) = friction + coolant_share * (W - friction)
    engine surface to room air               = surface_share * W
    aftercooler (charge-air cooling)         = aftercooler_k * W^2 / 1000
    exhaust (heat above 25 C)                = W - coolant - surface - aftercooler

Why this shape:
  * All friction heat (pistons, bearings) ends up in the oil and the jacket water, so the coolant share
    rises at low load, where friction is a large part of the waste heat.
  * Aftercooler heat grows faster than the load because boost pressure (and so the charge-air
    temperature) rises with load.
  * The exhaust takes whatever is left, so the energy always balances exactly.

The three shares are fitted by scripts/04_heat_split.py to eight Caterpillar 3406C sheets
(data/processed/cat3406c_industrial_sheets.csv): fitted on the 1800 rpm sheets, tested on the 1500 rpm sheets.
"""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

import numpy as np

from twin.engine import fuel_model

PARAMS_FILE = Path(__file__).resolve().parent / "params" / "heat_params.json"


@dataclass
class HeatParams:
    coolant_share: float = 0.323   # share of combustion waste heat to jacket water (all friction heat goes there too)
    surface_share: float = 0.126   # share of waste heat lost from the engine surface to room air
    aftercooler_k: float = 0.100   # aftercooler heat = k * W^2 / 1000 (kW)

    def save(self, path=PARAMS_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path=PARAMS_FILE):
        return cls(**json.loads(Path(path).read_text())) if Path(path).exists() else cls()


def split_waste_heat(waste_kw, friction_kw, params=None):
    """Divide the engine's waste heat W (kW) into coolant, surface, aftercooler and exhaust (kW)."""
    h = params or HeatParams.load()
    W = np.asarray(waste_kw, dtype=float)
    coolant = friction_kw + h.coolant_share * (W - friction_kw)
    surface = h.surface_share * W
    aftercooler = h.aftercooler_k * W**2 / 1000.0
    exhaust = W - coolant - surface - aftercooler
    return {"coolant_kw": coolant, "surface_kw": surface, "aftercooler_kw": aftercooler, "exhaust_kw": exhaust}


def heat_split(p_e_kw, rpm=1800.0, rated_ekw=260.0, cooling="heat_exchanger", fuel_params=None, heat_params=None):
    """Full energy balance for an electrical load (kW). Works on numbers or numpy arrays.

    Returns Module 1's results plus: waste_kw, coolant_kw, surface_kw, aftercooler_kw, exhaust_kw.
    The buckets always add up: fuel = electricity + generator loss + fan + coolant + surface + aftercooler + exhaust.
    """
    f = fuel_model(p_e_kw, rpm=rpm, rated_ekw=rated_ekw, cooling=cooling, params=fuel_params)
    waste = f["fuel_power_kw"] - f["p_brake_kw"]
    out = dict(f)
    out["waste_kw"] = waste
    out.update(split_waste_heat(waste, f["friction_kw"], heat_params))
    return out
