"""Create the platform's demo database: logins, technicians, six Caterpillar 3406C generator sets, and the first week
of readings (so the AI has each generator's normal level before the demonstration starts).

Generators
  ARC-P, ARC-S   ARC Gloria port and starboard sets: the REAL logbook, July-September 2025, replayed
  GEN-03..06     sets simulated by the twin at four sites; three develop a fault, one stays healthy
Names of technicians and sites are made up for the demonstration.
"""
import json

import numpy as np
from werkzeug.security import generate_password_hash

from twin.faults import SENSORS, load_sensor_params
from webapp import db, sim

DEMO_START = "2025-07-01 00:00:00"
FIRST_WEEK_HOURS = 7 * 24
TECH_PASSWORD, MANAGER_PASSWORD = "tech123", "manager123"

TECHNICIANS = [  # name, username, base, lat, lon, skills, years
    ("Ali Raza", "ali", "Islamabad", 33.6844, 73.0479, "Cooling, Lubrication", 8),
    ("Usman Tariq", "usman", "Rawalpindi", 33.5651, 73.0169, "Electrical, Instrumentation", 5),
    ("Bilal Ahmed", "bilal", "Lahore", 31.5204, 74.3587, "Fuel system, Air and turbo", 10),
    ("Hamza Khan", "hamza", "Faisalabad", 31.4504, 73.1350, "Lubrication, Fuel system", 3),
    ("Sana Malik", "sana", "Lahore", 31.5497, 74.3436, "Instrumentation, Electrical, Cooling", 6),
    ("Carlos Rojas", "carlos", "Cartagena (ship's engine crew)", 10.3910, -75.4794, "Cooling, Lubrication, Fuel system", 12),
    ("Andres Perez", "andres", "Cartagena (ship's engine crew)", 10.3997, -75.5144, "Electrical, Air and turbo, Instrumentation", 4),
]

GENERATORS = [  # code, name, site, lat, lon, sensor_set, source, source_key, description
    ("ARC-P", "ARC Gloria port set", "ARC Gloria training ship, Cartagena", 10.3910, -75.5300, "logbook", "arc", "port_2025",
     "Real hourly logbook of the ship's port generator (July-September 2025), replayed hour by hour."),
    ("ARC-S", "ARC Gloria starboard set", "ARC Gloria training ship, Cartagena", 10.3910, -75.5300, "logbook", "arc", "stbd_2025",
     "Real hourly logbook of the ship's starboard generator (June-September 2025), replayed hour by hour."),
    ("GEN-03", "Hospital standby set", "Hospital, Islamabad", 33.7077, 73.0498, "logbook", "twin", None,
     "Simulated by the digital twin. Logbook gauges only."),
    ("GEN-04", "Textile mill set", "Textile mill, Faisalabad", 31.4180, 73.0790, "logbook", "twin", None,
     "Simulated by the digital twin. Logbook gauges only."),
    ("GEN-05", "Data centre set", "Data centre, Lahore", 31.4697, 74.2728, "logbook+3", "twin", None,
     "Simulated by the digital twin. Logbook gauges plus fuel flow meter, exhaust thermocouple and boost gauge."),
    ("GEN-06", "Telecom site set", "Telecom site, Rawalpindi", 33.6007, 73.0679, "logbook", "twin", None,
     "Simulated by the digital twin. Logbook gauges only."),
]

# simulated faults: code -> (fault, start, days from start to Critical, shape 1 = steady, 2 = speeding up)
SCENARIOS = {
    "GEN-03": ("COOL", "2025-07-10 06:00:00", 6, 1.0),
    "GEN-04": ("OILC", "2025-07-05 00:00:00", 12, 2.0),
    "GEN-05": ("AF", "2025-07-09 12:00:00", 7, 1.0),
    "GEN-06": (None, None, None, None),
}
PROFILES = {"GEN-03": ("port_2023", 400), "GEN-04": ("stbd_2023", 100), "GEN-05": ("port_2023", 1800),
            "GEN-06": ("stbd_2021", 300)}


def build(path=db.DB_PATH, quiet=False):
    con = db.create(path)
    db.set_setting(con, "demo_start", DEMO_START)
    db.set_setting(con, "clock", DEMO_START)
    con.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'manager', ?)",
                ("manager", generate_password_hash(MANAGER_PASSWORD), "Fleet manager"))
    for name, user, base, lat, lon, skills, years in TECHNICIANS:
        cur = con.execute("INSERT INTO technicians (full_name, base, lat, lon, skills, experience_years) VALUES (?,?,?,?,?,?)",
                          (name, base, lat, lon, skills, years))
        con.execute("INSERT INTO users (username, password_hash, role, full_name, technician_id) VALUES (?,?,?,?,?)",
                    (user, generate_password_hash(TECH_PASSWORD), "technician", name, cur.lastrowid))

    sp = load_sensor_params()
    rng = np.random.default_rng(7)
    for i, (code, name, site, lat, lon, sensor_set, source, key, desc) in enumerate(GENERATORS):
        cur = con.execute("INSERT INTO generators (code, name, site, lat, lon, sensor_set, source, source_key, baseline_from, "
                          "description) VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (code, name, site, lat, lon, sensor_set, source, key, "2025-06-01 00:00:00", desc))
        if source == "twin":
            fault, onset, days, shape = SCENARIOS[code]
            profile, start = PROFILES[code]
            offsets = {s: float(rng.normal(0, sp["offset_sd"][s])) for s in SENSORS}
            hours_to_full = days * 24 / (2 / 3) ** (1 / shape) if fault else None
            con.execute("INSERT INTO sim_state VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (cur.lastrowid, 100 + i, profile, start, fault, onset, hours_to_full, shape, None,
                         float(rng.uniform(*sp["gauge_exhaust_b_range"])), json.dumps(offsets)))
    con.commit()
    sim.advance(con, FIRST_WEEK_HOURS)
    n = con.execute("SELECT COUNT(*) AS n FROM readings").fetchone()["n"]
    if not quiet:
        print(f"Demo database: {path}")
        print(f"  {len(GENERATORS)} generators, {len(TECHNICIANS)} technicians, {n} readings (first week)")
        print(f"  demo clock: {db.clock(con)}")
        print(f"  logins: manager / {MANAGER_PASSWORD}   technicians: ali, usman, bilal, hamza, sana, carlos, andres / {TECH_PASSWORD}")
    con.close()
