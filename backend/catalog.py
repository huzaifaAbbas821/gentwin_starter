"""What the new frontend needs to know about faults and gauges, built from the project's own knowledge
(twin/faults.py, webapp/knowledge.py), so the frontend shows the REAL fault classes and sensors of the model.

Skills use the frontend's skill names (frontend/src/lib/config.ts: SKILLS).
"""
from twin.faults import EXTRA_SENSORS, FAULTS, SENSORS
from webapp.knowledge import CHECKS, GAUGE_LABEL

MODEL = "Caterpillar 3406C"
RATED_KVA = 325          # 260 ekW at power factor 0.8
MODEL_NAME = {"logbook": "XGBoost (logbook gauges)", "logbook+3": "XGBoost (logbook + 3 sensors)"}
MODEL_VERSION = "4 (trained 20 Nov 2026)"

SKILLS = ["Engine Mechanical", "Cooling System", "Fuel System", "Lubrication", "Turbocharger & Exhaust",
          "Alternator & Electrical", "Controls & Instrumentation"]

# code -> (subsystem, skills, default severity of a manual report)
_FAULT_INFO = {
    "AF": ("Engine", ["Turbocharger & Exhaust"], "Warning"),
    "INJ": ("Engine", ["Fuel System", "Engine Mechanical"], "High"),
    "TC": ("Engine", ["Turbocharger & Exhaust"], "High"),
    "CAC": ("Engine", ["Cooling System", "Turbocharger & Exhaust"], "Warning"),
    "COOL": ("Engine", ["Cooling System"], "High"),
    "OILC": ("Engine", ["Lubrication", "Cooling System"], "High"),
    "OILP": ("Engine", ["Lubrication", "Engine Mechanical"], "Critical"),
    "FUELF": ("Engine", ["Fuel System"], "Warning"),
    "BATT": ("Electrical", ["Alternator & Electrical"], "Warning"),
    "SENS": ("Instrumentation", ["Controls & Instrumentation"], "Warning"),
}

NORMAL = "Normal operation"


def fault_name(code):
    if not code or code == "NONE":
        return NORMAL
    return FAULTS[code][0] if code in FAULTS else code


CODE_BY_NAME = {FAULTS[c][0]: c for c in FAULTS}


def catalog():
    """Frontend FAULT_CATALOG: name -> subsystem, severity, skills, action, code, effect."""
    out = {NORMAL: {"code": "NONE", "subsystem": "Engine", "severity": "Normal", "skills": [],
                    "action": "No action required.", "effect": "All gauges as the healthy twin expects."}}
    for code, (name, effect) in FAULTS.items():
        sub, skills, sev = _FAULT_INFO[code]
        out[name] = {"code": code, "subsystem": sub, "severity": sev, "skills": skills,
                     "action": " ".join(CHECKS.get(code, [])), "effect": effect}
    return out


def readings_meta():
    """Frontend READING_META: gauge -> label, unit, subsystem, extra (needs the 3 extra sensors)."""
    sub = {"Battery_Voltage": "Electrical", "Amperage": "Electrical", "Frequency": "Electrical"}
    out = {}
    for g in ["kW"] + SENSORS + EXTRA_SENSORS:
        label, unit = GAUGE_LABEL[g]
        out[g] = {"label": label, "unit": unit, "subsystem": sub.get(g, "Engine"), "extra": g in EXTRA_SENSORS}
    return out


def subsystem_of(code):
    return _FAULT_INFO.get(code, ("Engine",))[0]


def skills_of(name):
    code = CODE_BY_NAME.get(name)
    return _FAULT_INFO[code][1] if code else []


def action_of(name):
    code = CODE_BY_NAME.get(name)
    return " ".join(CHECKS.get(code, [])) if code else "No action required."
