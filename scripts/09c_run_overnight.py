"""Run the 8-model comparison (09b_compare_models.py) unattended, e.g. overnight. No internet and no Claude needed.

Started by RUN_MODEL_COMPARISON.bat (double-click it), or:  python scripts/09c_run_overnight.py

What it does
  * Runs the two sensor sets (logbook, logbook+3) at the same time on a PC with 7 GB RAM or more,
    one after the other on a smaller PC.
  * Keeps Windows from going to sleep while it runs (the normal setting comes back by itself when it ends).
  * If a run crashes, starts it again (up to 5 times). It continues from the checkpoints, so no finished work is lost.
  * If the PC loses power or the window is closed: just start the .bat again; it continues where it stopped.
  * When both sets are done, writes the final results into the project folder:
        docs/model_comparison.md, docs/figures/ml_model_comparison.png,
        data/processed/ml_model_comparison.csv (+ _trials.csv, _log.txt), models/health_*_best.joblib
  * data/processed/ml_model_comparison_STATUS.txt always says what is happening (RUNNING / DONE / FAILED).

Options:  --quick  (a short test on the small dataset; real results are not touched)
"""
import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/09b_compare_models.py"
QUICK = "--quick" in sys.argv
SETS = ["logbook", "logbook+3"]
MAX_RESTARTS = 5
SUFFIX = "_quick" if QUICK else ""
STATUS = ROOT / f"data/processed/ml_model_comparison_STATUS{SUFFIX}.txt"


def tag(s):
    return s.replace("+", "_plus")


def part_file(s):
    return ROOT / f"data/processed/ml_model_comparison_part_{tag(s)}{SUFFIX}.joblib"


def run_log(s):
    return ROOT / f"data/processed/ml_model_comparison_run_{tag(s)}{SUFFIX}.txt"


def now():
    return datetime.now().strftime("%d %b %Y %H:%M")


def status(text):
    STATUS.write_text(f"{now()}  {text}\n", encoding="utf-8")
    print(f"[{now()}] {text}", flush=True)


def keep_awake(on):
    """Ask Windows not to sleep while this program runs (ES_CONTINUOUS | ES_SYSTEM_REQUIRED). Undone at exit."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))
    except Exception:  # noqa: BLE001  (not Windows)
        pass


def total_ram_gb():
    try:
        class MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEM()
        m.dwLength = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullTotalPhys / 1024 ** 3
    except Exception:  # noqa: BLE001
        return 8.0


def start(s, threads):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg", OMP_NUM_THREADS=str(threads),
               OPENBLAS_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads))
    log = open(run_log(s), "a", encoding="utf-8")
    log.write(f"\n===== started {now()} =====\n")
    log.flush()
    cmd = [sys.executable, "-W", "ignore", str(SCRIPT), "--set", s] + (["--quick"] if QUICK else [])
    return subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env), log


def last_line(s):
    try:
        lines = [x for x in run_log(s).read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        return lines[-1].strip()[:110] if lines else ""
    except OSError:
        return ""


def main():
    print("=" * 78)
    print(" GenTwin: 8-model comparison" + (" (QUICK TEST)" if QUICK else ""))
    print(" Keep this window open. You may close it: starting the .bat again continues where it stopped.")
    print(" Progress: data\\processed\\ml_model_comparison_run_*.txt   Status: " + str(STATUS.relative_to(ROOT)))
    print("=" * 78, flush=True)
    keep_awake(True)
    ram = total_ram_gb()
    parallel = ram >= 7.0
    threads = max(1, (os.cpu_count() or 4) // (2 if parallel else 1))
    threads = min(threads, 4)
    print(f" RAM {ram:.1f} GB, {os.cpu_count()} CPU threads -> "
          f"{'both sensor sets at the same time' if parallel else 'one sensor set after the other'}, {threads} threads each")
    if ram < 6.0 and not QUICK:
        print(" WARNING: less than 6 GB RAM. The full comparison needs about 2-3 GB per run; it may fail on this PC.")

    todo = [s for s in SETS if not part_file(s).exists()]
    for s in SETS:
        if s not in todo:
            print(f" {s}: already finished earlier (part file found), not run again.")
    restarts = {s: 0 for s in SETS}
    running = {}
    failed = []
    try:
        while todo or running:
            while todo and (parallel or not running):
                s = todo.pop(0)
                running[s] = start(s, threads)
                status(f"RUNNING: {', '.join(running)}")
            time.sleep(30)
            for s, (proc, log) in list(running.items()):
                rc = proc.poll()
                if rc is None:
                    continue
                log.close()
                del running[s]
                if rc == 0 and part_file(s).exists():
                    print(f"[{now()}] {s}: finished.", flush=True)
                elif restarts[s] < MAX_RESTARTS:
                    restarts[s] += 1
                    print(f"[{now()}] {s}: stopped with code {rc} ({last_line(s)}). "
                          f"Restarting from the checkpoint ({restarts[s]}/{MAX_RESTARTS}) in 1 minute.", flush=True)
                    time.sleep(60)
                    todo.insert(0, s)
                else:
                    failed.append(s)
                    print(f"[{now()}] {s}: failed {MAX_RESTARTS + 1} times, giving up. See {run_log(s).relative_to(ROOT)}",
                          flush=True)
            if running and int(time.time()) % 600 < 30:          # a short progress note about every 10 minutes
                for s in running:
                    print(f"[{now()}] {s}: {last_line(s)}", flush=True)
        if failed:
            status(f"FAILED: {', '.join(failed)}. Look at the end of the run_*.txt log. Starting the .bat again retries.")
            return 1
        status("MERGING: writing the final report")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
        rc = subprocess.call([sys.executable, "-W", "ignore", str(SCRIPT), "--merge"] + (["--quick"] if QUICK else []),
                             cwd=ROOT, env=env)
        if rc != 0:
            status("FAILED in the merge step. Starting the .bat again retries the merge only.")
            return 1
        md = "docs/model_comparison" + ("_quick" if QUICK else "") + ".md"
        status(f"DONE. Results: {md}, data/processed/ml_model_comparison{SUFFIX}.csv, "
               f"docs/figures/ml_model_comparison{SUFFIX}.png")
        try:
            for line in (ROOT / md).read_text(encoding="utf-8").splitlines():
                if line.startswith("## ") and "winner" in line:
                    print("   " + line[3:].replace("**", ""))
        except OSError:
            pass
        return 0
    except KeyboardInterrupt:
        status("STOPPED by the user (Ctrl+C). Starting the .bat again continues from the checkpoints.")
        return 1
    finally:
        for s, (proc, log) in running.items():
            proc.terminate()
            log.close()
        keep_awake(False)


if __name__ == "__main__":
    sys.exit(main())
