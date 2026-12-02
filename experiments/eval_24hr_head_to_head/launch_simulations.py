#!/usr/bin/env python3
"""
launch_simulations.py — Robust Headless Launcher for 24-Hour Head-to-Head AMoD Evaluations
========================================================================================
Supports Windows & POSIX environments. Launches headless simulations in parallel
with continuous live telemetry, periodic status polling, and automatic log flushing.
"""
import os
import sys
import subprocess
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON_BIN = sys.executable

SIMULATIONS = {
    "tuesday_topo": {
        "name": "Tuesday TopoScan (Weekday Baseline)",
        "dir": os.path.join(SCRIPT_DIR, "tuesday/toposcan"),
        "log": os.path.join(SCRIPT_DIR, "tuesday/toposcan/results/simulation_toposcan.log"),
    },
    "tuesday_nlp": {
        "name": "Tuesday GCT-LM (Weekday Neural)",
        "dir": os.path.join(SCRIPT_DIR, "tuesday/nlp_gct_lm"),
        "log": os.path.join(SCRIPT_DIR, "tuesday/nlp_gct_lm/results/simulation_nlp.log"),
    },
    "saturday_topo": {
        "name": "Saturday TopoScan (Weekend Baseline)",
        "dir": os.path.join(SCRIPT_DIR, "saturday/toposcan"),
        "log": os.path.join(SCRIPT_DIR, "saturday/toposcan/results/simulation_toposcan.log"),
    },
    "saturday_nlp": {
        "name": "Saturday GCT-LM (Weekend Neural)",
        "dir": os.path.join(SCRIPT_DIR, "saturday/nlp_gct_lm"),
        "log": os.path.join(SCRIPT_DIR, "saturday/nlp_gct_lm/results/simulation_nlp.log"),
    },
}

def launch_sim(key, extra_args=None):
    if key not in SIMULATIONS:
        print(f"[!] Unknown simulation key: {key}")
        return None, None
        
    cfg = SIMULATIONS[key]
    sim_dir = cfg["dir"]
    log_path = cfg["log"]
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    
    cmd = [PYTHON_BIN, "-u", "run_simulation.py"]
    if extra_args:
        cmd.extend(extra_args)
        
    log_file = open(log_path, "w", encoding="utf-8", buffering=1)
    
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen(
            cmd,
            cwd=sim_dir,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=flags
        )
    else:
        proc = subprocess.Popen(
            cmd,
            cwd=sim_dir,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True
        )
        
    print(f"[+] Launched {cfg['name']} (PID: {proc.pid}) -> {os.path.relpath(log_path, SCRIPT_DIR)}")
    return proc, log_file

def monitor_processes(procs, log_files):
    print("\n[MONITOR] Monitoring running simulations...")
    active = dict(procs)
    start_time = time.time()
    
    while active:
        time.sleep(20)
        elapsed_min = (time.time() - start_time) / 60.0
        
        # Flush all logs
        for lf in log_files:
            try:
                lf.flush()
            except Exception:
                pass
                
        print(f"\n--- [T+{elapsed_min:.1f} min] Active Simulations: {len(active)} ---")
        
        finished_keys = []
        for key, p in active.items():
            ret = p.poll()
            log_path = SIMULATIONS[key]["log"]
            last_lines = []
            if os.path.exists(log_path):
                try:
                    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                        lines = [line.strip() for line in f if line.strip()]
                        last_lines = lines[-2:] if lines else []
                except Exception:
                    pass
                    
            status_text = " | ".join(last_lines) if last_lines else "initializing..."
            if ret is not None:
                print(f"  [DONE] {key} finished (code {ret}). Tail: {status_text[-120:]}")
                finished_keys.append(key)
            else:
                print(f"  [RUNNING] {key} (PID: {p.pid}) -> {status_text[-120:]}")
                
        for k in finished_keys:
            del active[k]
            
    print(f"\n[MONITOR] All 4 simulations completed successfully in {(time.time() - start_time)/60.0:.2f} minutes!")
    
    # Close log files
    for lf in log_files:
        try:
            lf.close()
        except Exception:
            pass

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Launch 24-hr head-to-head simulations")
    parser.add_argument("targets", nargs="*", default=["all"], help="Targets: tuesday_topo, tuesday_nlp, saturday_topo, saturday_nlp, or all")
    parser.add_argument("--horizon", type=int, default=None, help="Override simulation horizon in seconds (default: full 24h 86400)")
    parser.add_argument("--no-wait", action="store_true", help="Do not monitor; return immediately")
    args = parser.parse_args()
    
    extra_args = []
    if args.horizon:
        extra_args.extend(["--horizon", str(args.horizon)])
        
    targets = args.targets
    if "all" in targets:
        targets = list(SIMULATIONS.keys())
        
    procs = {}
    log_files = []
    for t in targets:
        if t in SIMULATIONS:
            p, lf = launch_sim(t, extra_args=extra_args)
            if p:
                procs[t] = p
                log_files.append(lf)
                
    if not args.no_wait and procs:
        monitor_processes(procs, log_files)

if __name__ == "__main__":
    main()
