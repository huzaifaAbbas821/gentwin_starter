"""Platform, part 1: create (or reset) the demo database of the web platform.

Makes data/platform/gentwin.db with logins, technicians, six Caterpillar 3406C generator sets
(the two REAL ARC Gloria sets, replayed from the logbook, and four sets simulated by the twin)
and the first week of readings, already checked by the AI.

Needs: the trained models (python scripts/09_train_models.py) and the cleaned ARC data.
Run from the project folder:
    python scripts/11_setup_platform.py
Running it again resets the demo to its starting point.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from webapp import setup_demo  # noqa: E402

if __name__ == "__main__":
    setup_demo.build()
    print("\nNext: python scripts/12_run_platform.py")
