"""Which technician to send. Every technician gets a score out of 100 from five parts; the weights are set here
so they can be explained and changed:

  skill         40  has the skill the suggested fault needs (half marks for everyone when the fault is unclear)
  availability  20  available today (technicians on leave are listed but not recommended)
  workload      15  fewer open jobs is better (3 or more open jobs = 0)
  distance      15  closer is better (300 km or more = 0)
  experience    10  more years is better (15 years or more = full marks)
Technicians more than 1,000 km away (another region) are listed after everyone who can reach the site.
"""
import math

from webapp.knowledge import FAULT_SKILL

WEIGHTS = {"skill": 40, "availability": 20, "workload": 15, "distance": 15, "experience": 10}
MAX_JOBS, MAX_KM, MAX_YEARS = 3, 300.0, 15.0
REACH_KM = 1000.0            # farther than this the technician cannot reach the site in a day: listed last


def distance_km(lat1, lon1, lat2, lon2):
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def rank(con, gen, fault):
    need = FAULT_SKILL.get(fault)
    rows = []
    for t in con.execute("SELECT t.*, (SELECT COUNT(*) FROM work_orders w WHERE w.technician_id = t.id AND w.status = 'assigned') "
                         "AS open_jobs FROM technicians t").fetchall():
        skills = [s.strip() for s in t["skills"].split(",")]
        km = distance_km(gen["lat"], gen["lon"], t["lat"], t["lon"])
        part = {
            "skill": 1.0 if need and need in skills else (0.5 if not need else 0.0),
            "availability": 1.0 if t["availability"] == "available" else 0.0,
            "workload": max(0.0, 1 - t["open_jobs"] / MAX_JOBS),
            "distance": max(0.0, 1 - km / MAX_KM),
            "experience": min(t["experience_years"], MAX_YEARS) / MAX_YEARS,
        }
        points = {k: round(WEIGHTS[k] * v, 1) for k, v in part.items()}
        rows.append({"technician": dict(t), "skills": skills, "km": km, "open_jobs": t["open_jobs"], "need": need,
                     "has_skill": bool(need and need in skills), "points": points, "score": round(sum(points.values()), 1),
                     "available": t["availability"] == "available", "reachable": km <= REACH_KM})
    rows.sort(key=lambda r: (r["available"] and r["reachable"], r["score"]), reverse=True)
    return rows
