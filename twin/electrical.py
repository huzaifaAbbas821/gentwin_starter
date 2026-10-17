"""Module 4: electrical side of the generator set (current, power factor, frequency, speed).

Current : three-phase power. The ship's loads (motors, transformers) also draw reactive power, which adds
          current without adding kW:
              apparent power S = sqrt(P^2 + Q^2)      current I = S / (sqrt(3) x V)      power factor = P / S
          The reactive load Q is tuned on ARC Gloria port 2021; the voltage is the nominal 440 V.
Frequency: set by the engine governor. An isochronous governor holds the frequency at its set point at any
          load; a droop governor lets it fall as load rises. ARC Gloria's logs show no droop, so droop = 0;
          the parameter stays so that governor faults can be simulated later.
Speed   : a 4-pole generator turns at 30 x frequency (60 Hz -> 1800 rpm).
"""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

import numpy as np

PARAMS_FILE = Path(__file__).resolve().parent / "params" / "electrical_params.json"


@dataclass
class ElecParams:
    voltage_v: float = 440.0           # nominal switchboard voltage
    reactive_kvar: float = 29.1        # reactive load of the ship's equipment (tuned on port 2021)
    frequency_hz: float = 60.05        # governor set point as read on the switchboard (tuned on port 2021)
    droop_hz_per_kw: float = 0.0       # 0 = isochronous governor

    def save(self, path=PARAMS_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path=PARAMS_FILE):
        return cls(**json.loads(Path(path).read_text())) if Path(path).exists() else cls()


def electrical(p_e_kw, params=None):
    """Current (A), power factor, apparent power (kVA), frequency (Hz) and speed (rpm) for a load in kW."""
    e = params or ElecParams.load()
    p = np.asarray(p_e_kw, dtype=float)
    s = np.sqrt(p**2 + e.reactive_kvar**2)
    f = e.frequency_hz - e.droop_hz_per_kw * p
    return {"apparent_kva": s, "power_factor": p / s, "current_a": s * 1000.0 / (np.sqrt(3) * e.voltage_v),
            "frequency_hz": f, "rpm": 30.0 * f}
