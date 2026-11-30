"""Start the backend API for the new frontend at http://127.0.0.1:8010 (stop with Ctrl+C).

    python scripts/13_run_backend.py            create the demo database the first time, then serve
    python scripts/13_run_backend.py --reset    rebuild the demo database from zero first

The frontend (frontend/, Next.js) runs on http://localhost:3000 and forwards /api to this server.
Easiest: double-click START_GENTWIN.bat in the project folder (starts both).
"""
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if "--reset" in sys.argv:
    from backend import seed
    seed.build()

from backend.app import app  # noqa: E402

if __name__ == "__main__":
    print("GenTwin backend API on http://127.0.0.1:8010  (stop with Ctrl+C)")
    app.run(host="127.0.0.1", port=8010, debug=False, threaded=True)
