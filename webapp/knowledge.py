"""What the platform knows about each fault: the skill it needs, what a technician should check, and which
sensors can see it. Fault names and codes come from the twin's fault library (twin/faults.py)."""
import csv
from pathlib import Path

from twin.faults import EXTRA_SENSORS, FAULTS, SENSORS

ROOT = Path(__file__).resolve().parents[1]

SKILLS = ["Cooling", "Lubrication", "Fuel system", "Air and turbo", "Electrical", "Instrumentation"]

FAULT_SKILL = {
    "AF": "Air and turbo", "TC": "Air and turbo", "CAC": "Cooling", "COOL": "Cooling",
    "OILC": "Lubrication", "OILP": "Lubrication", "INJ": "Fuel system", "FUELF": "Fuel system",
    "BATT": "Electrical", "SENS": "Instrumentation",
}

# What to check on site, in order. General practice for a turbocharged, aftercooled diesel generator set.
CHECKS = {
    "AF": ["Read the air-filter restriction indicator.", "Inspect the filter element; replace it if clogged or damaged.",
           "Check the air intake and ducting for blockage.", "Confirm the exhaust temperature returns to normal under load."],
    "INJ": ["Compare the exhaust temperature of each cylinder (a cold cylinder points to its injector).",
            "Check for black smoke and uneven running.", "Test or replace the suspect injector.",
            "Check fuel quality and the fuel filters."],
    "TC": ["Check the turbocharger for oil leaks, noise and shaft play.", "Measure exhaust back pressure (limit 6.7 kPa).",
           "Inspect the exhaust piping and silencer for blockage.", "Check the boost pressure under load."],
    "CAC": ["Measure the charge-air temperature before and after the cooler.",
            "Check the cooling-water flow and temperature to the aftercooler.",
            "Inspect the cooler core for fouling; clean it.",
            "Compare with the other generator: if both are hot, check the engine-room and sea-water temperature first."],
    "COOL": ["Check the coolant level and look for leaks.", "Check the jacket-water pump and the sea-water pump impeller.",
             "Inspect the heat exchanger for fouling or blocked tubes.", "Check the thermostat opens fully."],
    "OILC": ["Measure oil temperature in and out of the oil cooler.", "Check the coolant flow through the oil cooler.",
             "Clean or replace the oil cooler.", "Check the oil level and grade."],
    "OILP": ["Check the oil level now; stop the engine if pressure is below 40 psi.",
             "Check the oil filter and the pressure relief valve.", "Verify the gauge with a test gauge.",
             "If pressure is truly low, check the oil pump and bearings."],
    "FUELF": ["Check the fuel filter restriction; replace the filters.", "Drain the water separator.",
              "Check the fuel transfer pump and supply lines.", "Confirm fuel pressure returns to 40 psi."],
    "BATT": ["Measure battery voltage with the engine running (expect about 26 V).",
             "Check the alternator belt and connections.", "Test the alternator and voltage regulator output.",
             "Clean and tighten the battery terminals."],
    "SENS": ["Compare the gauge with a calibrated test instrument.", "Check the sender wiring and connections.",
             "Replace the sender or gauge if it reads wrong.", "Reset the AI baseline after the repair."],
}

GAUGE_LABEL = {
    "kW": ("Load", "kW"), "Exhaust_Temp": ("Exhaust temperature", "°C"), "Water_Temp": ("Coolant temperature", "°C"),
    "Oil_Temp": ("Oil temperature", "°C"), "Air_Temp": ("Charge-air temperature", "°C"),
    "Oil_Pressure": ("Oil pressure", "psi"), "Fuel_Pressure": ("Fuel pressure", "psi"),
    "Battery_Voltage": ("Battery voltage", "V"), "Amperage": ("Current", "A"), "Frequency": ("Frequency", "Hz"),
    "RPM": ("Speed", "rpm"), "Fuel_Rate": ("Fuel flow", "L/h"), "Exhaust_TC": ("Exhaust thermocouple", "°C"),
    "Boost_Pressure": ("Boost pressure", "kPa"),
}

# Physical limits for typed readings (wider than normal ranges: only impossible values are refused)
LIMITS = {
    "kW": (0, 300), "Exhaust_Temp": (0, 700), "Water_Temp": (0, 130), "Oil_Temp": (0, 150), "Air_Temp": (0, 150),
    "Oil_Pressure": (0, 120), "Fuel_Pressure": (0, 100), "Battery_Voltage": (0, 32), "Amperage": (0, 600),
    "Frequency": (40, 70), "RPM": (0, 2200), "Fuel_Rate": (0, 120), "Exhaust_TC": (0, 900), "Boost_Pressure": (50, 400),
}


def fault_name(code):
    if not code or code == "NONE":
        return "No fault"
    return FAULTS.get(code, (code,))[0]


def detectability():
    """Fault -> (best signal with logbook gauges, best with the 3 extra sensors), in units of reading noise."""
    path = ROOT / "data/processed/fault_detectability.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open() as f:
        for row in csv.DictReader(f):
            code = row["fault"].split("-")[0]
            log = max(abs(float(row[s])) for s in SENSORS)
            extra = max(log, *(abs(float(row[s])) for s in EXTRA_SENSORS))
            prev = out.get(code)
            out[code] = (max(log, prev[0]) if prev else log, max(extra, prev[1]) if prev else extra)
    return out


def invisible_with_logbook(threshold=3.0):
    """Faults a logbook-only generator cannot see in one reading, and whether the extra sensors fix that."""
    rows = []
    for code, (log, extra) in detectability().items():
        if log < threshold:
            rows.append({"code": code, "name": fault_name(code), "logbook": log, "extra": extra,
                         "fixed_by_extra": extra >= threshold})
    return rows
