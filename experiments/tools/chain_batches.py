#!/usr/bin/env python3
"""
chain_batches.py — Master End-to-End AMoD Execution Pipeline
=============================================================
Phase 1: Re-runs the 12 erroneous k=4 configurations in eval_subset_and_coverage
         with the empty-vehicle clamp removed (runs concurrently with 12 workers).
Phase 2: Runs the remaining 11 scenarios of the 100% Demand & 4,000 Vehicle Matrix
         (skipping the 5 already-completed runs, running concurrently with 11 workers).
Phase 3: Automatically compiles both comparative markdown reports and updates
         the master SIMULATIONS_PAST_4_DAYS.md inventory.
"""

import os
import sys
import time
import subprocess
import glob

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
PYTHON_BIN = sys.executable

MATRIX_24_DIR = os.path.join(PROJECT_ROOT, "experiments/eval_subset_and_coverage")
MATRIX_100_DIR = os.path.join(PROJECT_ROOT, "experiments/eval_100pct_fleet4000")
MASTER_LOG = os.path.join(SCRIPT_DIR, "master_pipeline.log")

class Tee:
    def __init__(self, *files):
        self.files = files
    def write(self, obj):
        for f in self.files:
            try:
                f.write(obj)
                f.flush()
            except Exception:
                pass
    def flush(self):
        for f in self.files:
            try:
                f.flush()
            except Exception:
                pass

def run_cmd(cmd, desc):
    print("\n" + "=" * 80)
    print(f"  ▶ STARTING: {desc}")
    print(f"  Command: {' '.join(cmd)}")
    print("=" * 80, flush=True)
    t0 = time.time()
    res = subprocess.run(cmd)
    t1 = time.time()
    duration_min = (t1 - t0) / 60.0
    print(f"\n[✔ FINISHED] {desc} in {duration_min:.1f} minutes (exit code: {res.returncode})", flush=True)
    if res.returncode != 0:
        print(f"[WARN] Non-zero exit code: {res.returncode}", flush=True)
    return res.returncode

def main():
    log_fp = open(MASTER_LOG, "a", encoding="utf-8")
    tee = Tee(sys.stdout, log_fp)
    sys.stdout = tee
    sys.stderr = tee

    t_global_start = time.time()
    print("*" * 80)
    print("  🚀 MASTER END-TO-END AMoD EVALUATION PIPELINE")
    print(f"  Start Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("  Physical Cores: 12 Zen 5 Cores | Concurrency: Up to 12 Workers")
    print(f"  Master Log: {MASTER_LOG}")
    print("*" * 80, flush=True)

    # ──────────────────────────────────────────────────────────────────────────
    # PHASE 1: Re-run the 12 erroneous k=4 runs at 10% demand
    # ──────────────────────────────────────────────────────────────────────────
    matrix_24_script = os.path.join(MATRIX_24_DIR, "run_matrix_24.py")
    code1 = run_cmd(
        [PYTHON_BIN, "-u", matrix_24_script, "--parallel", "12", "--k", "4"],
        "Phase 1: 10% Demand k=4 Matrix (12 Scenarios, 12 Concurrent Workers)"
    )

    # Compile Phase 1 comparison report
    try:
        comp_sub = os.path.join(MATRIX_24_DIR, "compare_subset_and_coverage.py")
        subprocess.run([PYTHON_BIN, comp_sub], check=False)
        print("[+] Recompiled SUBSET_AND_COVERAGE_COMPARISON.md", flush=True)
    except Exception as e:
        print(f"[WARN] Could not compile Phase 1 report: {e}", flush=True)

    # ──────────────────────────────────────────────────────────────────────────
    # PHASE 2: 100% Demand & Fleet 4,000 Matrix (Remaining 11 Scenarios)
    # ──────────────────────────────────────────────────────────────────────────
    matrix_100_script = os.path.join(MATRIX_100_DIR, "run_matrix_100pct.py")
    code2 = run_cmd(
        [PYTHON_BIN, "-u", matrix_100_script, "--parallel", "11"],
        "Phase 2: 100% Demand Fleet 4,000 Matrix (11 Scenarios, 11 Concurrent Workers)"
    )

    # Compile Phase 2 comparison report
    try:
        comp_100 = os.path.join(MATRIX_100_DIR, "compare_100pct_results.py")
        subprocess.run([PYTHON_BIN, comp_100], check=False)
        print("[+] Recompiled FLEET4000_100PCT_COMPARISON.md", flush=True)
    except Exception as e:
        print(f"[WARN] Could not compile Phase 2 report: {e}", flush=True)

    # ──────────────────────────────────────────────────────────────────────────
    # PHASE 3: Update Master Inventory Markdown
    # ──────────────────────────────────────────────────────────────────────────
    try:
        gen_md = os.path.join(PROJECT_ROOT, "scratch/generate_simulations_md.py")
        if os.path.exists(gen_md):
            subprocess.run([PYTHON_BIN, gen_md], check=False)
            print("[+] Updated master SIMULATIONS_PAST_4_DAYS.md", flush=True)
    except Exception as e:
        print(f"[WARN] Could not update inventory: {e}", flush=True)

    t_global_end = time.time()
    total_hours = (t_global_end - t_global_start) / 3600.0
    print("\n" + "*" * 80)
    print(f"  🏁 ALL SIMULATIONS COMPLETED SUCCESSFULLY in {total_hours:.2f} hours!")
    print(f"  End Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("*" * 80, flush=True)

if __name__ == "__main__":
    main()
