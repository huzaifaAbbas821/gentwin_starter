"""Create (or reset) the backend database data/platform/backend.db for the demo.

AI side: the same demo as the original platform (webapp/setup_demo.py): six Caterpillar 3406C sets —
ARC-P and ARC-S replay the REAL ARC Gloria logbook (July–Sep 2025); GEN-03..GEN-06 are simulated by the digital
twin, three of them develop a fault (cooling-water pump, oil cooler, air filter), one stays healthy — and the first
week of readings, so the AI already knows each generator's normal level.

Workflow side: users, technicians, inventory and the generator records the frontend shows. Faults, work orders,
diagnostics and notifications start empty: they are created by the AI and by the people using the platform.
Names of technicians and sites are made up for the demonstration.
"""
from werkzeug.security import generate_password_hash

from backend import mlbridge as ml
from backend import store
from backend.catalog import MODEL, RATED_KVA
from webapp import setup_demo

MANAGER = {"id": "u-mgr", "name": "Fleet Manager", "email": "manager@gentwin.pk", "role": "manager", "password": "manager123"}
TECH_PASSWORD = "tech123"

ADDRESS = {"ARC-P": "Base Naval ARC Bolívar, Cartagena, Colombia", "ARC-S": "Base Naval ARC Bolívar, Cartagena, Colombia",
           "GEN-03": "H-8, Islamabad", "GEN-04": "Sargodha Road, Faisalabad", "GEN-05": "Raiwind Road, Lahore",
           "GEN-06": "Saddar, Rawalpindi"}

# id, name, skills, years, availability, base, lat, lon, certifications
TECHNICIANS = [
    ("t1", "Usman Tariq", ["Engine Mechanical", "Lubrication", "Cooling System"], 9, "Available", "Saddar, Rawalpindi", 33.5973, 73.0479, ["Diesel Engine Service Level 3"]),
    ("t2", "Bilal Ahmed", ["Alternator & Electrical", "Controls & Instrumentation"], 6, "Available", "G-9, Islamabad", 33.69, 73.03, ["Electrical Technician (NAVTTC)"]),
    ("t3", "Sana Malik", ["Fuel System", "Turbocharger & Exhaust", "Engine Mechanical"], 4, "Available", "Gulberg, Lahore", 31.5204, 74.3587, []),
    ("t4", "Imran Qureshi", ["Cooling System", "Lubrication"], 12, "Available", "Chaklala, Rawalpindi", 33.614, 73.098, ["Caterpillar 3400 series"]),
    ("t5", "Hamza Sheikh", ["Alternator & Electrical", "Engine Mechanical"], 3, "On Leave", "Satellite Town, Rawalpindi", 33.637, 73.062, []),
    ("t6", "Faisal Mehmood", ["Turbocharger & Exhaust", "Fuel System", "Controls & Instrumentation"], 7, "Available", "Madina Town, Faisalabad", 31.4180, 73.0790, []),
    ("t7", "Zainab Akhtar", ["Lubrication", "Cooling System", "Engine Mechanical"], 5, "Available", "Peoples Colony, Faisalabad", 31.4048, 73.1060, []),
    ("t8", "Carlos Rojas", ["Cooling System", "Lubrication", "Fuel System"], 12, "Available", "ARC Gloria engine crew, Cartagena", 10.3910, -75.4794, ["Ship's engine crew"]),
    ("t9", "Andres Perez", ["Alternator & Electrical", "Turbocharger & Exhaust", "Controls & Instrumentation"], 4, "Available", "ARC Gloria engine crew, Cartagena", 10.3997, -75.5144, ["Ship's engine crew"]),
]

# id, name, code, component (= skill name, so parts match the task's skills), quantity, min stock, unit, location
PARTS = [
    ("P-01", "Air filter element", "CAT-1R-0716", "Turbocharger & Exhaust", 6, 2, "pcs", "Store A / Rack 1"),
    ("P-02", "Turbocharger gasket kit", "CAT-TG-150", "Turbocharger & Exhaust", 3, 2, "kit", "Store A / Rack 1"),
    ("P-03", "Fuel injector", "CAT-FI-310", "Fuel System", 6, 4, "pcs", "Store A / Rack 2"),
    ("P-04", "Fuel filter", "CAT-1R-0751", "Fuel System", 8, 4, "pcs", "Store A / Rack 2"),
    ("P-05", "Jacket-water pump repair kit", "CAT-WP-221", "Cooling System", 2, 1, "kit", "Store B / Rack 1"),
    ("P-06", "Engine coolant (ELC)", "CAT-ELC-5L", "Cooling System", 60, 20, "L", "Store B / Drum area"),
    ("P-07", "Heat-exchanger tube cleaning kit", "HX-CK-01", "Cooling System", 2, 1, "kit", "Store B / Rack 2"),
    ("P-08", "Oil cooler core", "CAT-OC-118", "Lubrication", 1, 1, "pcs", "Store A / Rack 3"),
    ("P-09", "Oil filter", "CAT-1R-0716-OF", "Lubrication", 12, 5, "pcs", "Store A / Rack 3"),
    ("P-10", "Engine oil 15W-40", "CAT-DEO-20L", "Lubrication", 80, 40, "L", "Store B / Drum area"),
    ("P-11", "Charging alternator belt", "CAT-AB-902", "Alternator & Electrical", 3, 2, "pcs", "Store C / Rack 1"),
    ("P-12", "Gauge sender (temperature / pressure)", "SND-TP-01", "Controls & Instrumentation", 4, 2, "pcs", "Store C / Rack 2"),
]


def build(quiet=False):
    """Create the database from zero (replaces any existing one)."""
    setup_demo.build(path=store.DB_PATH, quiet=True)          # AI tables, six generators, first week of readings
    con = store.connect()
    con.executescript(store.DOCS_SCHEMA)
    con.execute("DELETE FROM docs")
    st = store.State()
    st.load(con)
    users = [{**{k: v for k, v in MANAGER.items() if k != "password"}, "passwordHash": generate_password_hash(MANAGER["password"])}]
    techs = []
    for tid, name, skills, years, av, base, lat, lon, certs in TECHNICIANS:
        email = f"{name.split()[0].lower()}@gentwin.pk"
        techs.append({"id": tid, "name": name, "phone": f"+92 300 {1000000 + int(tid[1:]) * 137137 % 9000000:07d}"[:16],
                      "email": email, "skills": skills, "certifications": certs, "experienceYears": years, "availability": av,
                      "maxConcurrent": 3, "baseLocation": base, "lat": lat, "lng": lon, "active": True})
        users.append({"id": tid, "name": name, "email": email, "role": "technician", "passwordHash": generate_password_hash(TECH_PASSWORD)})
    gens = []
    for g in con.execute("SELECT * FROM generators ORDER BY id").fetchall():
        gens.append({"id": g["code"], "model": MODEL, "serialNumber": f"4ZR-{10400 + g['id']:05d}", "ratedCapacityKva": RATED_KVA,
                     "siteName": g["site"], "address": ADDRESS.get(g["code"], g["site"]), "lat": g["lat"], "lng": g["lon"],
                     "installDate": "2014-05-12" if g["source"] == "arc" else "2021-03-14", "operationalStatus": "Running",
                     "active": True, "notes": g["description"], "sensorSet": g["sensor_set"], "health": "Normal",
                     "lastDiagnosticAt": None, "latestReadings": {}})
    st.set("users", users)
    st.set("technicians", techs)
    st.set("generators", gens)
    st.set("parts", [{"id": p, "name": n, "code": c, "component": comp, "quantity": q, "minStock": m, "unit": u, "location": loc, "notes": ""}
                     for p, n, c, comp, q, m, u, loc in PARTS])
    for k in ["diagnostics", "faults", "workOrders", "partRequests", "notifications", "assignments", "history",
              "techNotifications", "inspections", "labels", "sessions", "meta"]:
        st.set(k, [])
    ml.sync_ai(con, st)                     # alerts of the first week (if any) and the first AI diagnostics
    st.dirty.update(store.KINDS + store.PRIVATE)
    st.save(con)
    con.close()
    if not quiet:
        print(f"Backend database: {store.DB_PATH}")
        print(f"  {len(gens)} generators, {len(techs)} technicians, {len(PARTS)} parts; demo clock 2025-07-08 00:00")
        print(f"  logins: {MANAGER['email']} / {MANAGER['password']};  technicians <first name>@gentwin.pk / {TECH_PASSWORD} "
              f"(e.g. usman@gentwin.pk)")
