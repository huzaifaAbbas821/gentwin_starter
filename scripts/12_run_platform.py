"""Platform, part 2: start the web platform on this computer and open it in the browser.

Run from the project folder (after 11_setup_platform.py):
    python scripts/12_run_platform.py
Then use http://127.0.0.1:5000 . Stop it with Ctrl+C in this window.
"""
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from webapp.app import app  # noqa: E402
from webapp.db import DB_PATH  # noqa: E402

URL = "http://127.0.0.1:5000"

if __name__ == "__main__":
    if not DB_PATH.exists():
        print("The demo database is missing. Run first:  python scripts/11_setup_platform.py")
        sys.exit(1)
    print(f"GenTwin platform running at {URL}  (stop with Ctrl+C)")
    print("Sign in as manager / manager123, or as a technician (for example ali / tech123)")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(URL)).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
