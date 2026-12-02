#!/usr/bin/env python3
"""
run_experiment_batch.py — High-Performance Parallel Batch Simulation Runner
==========================================================================
Runs AMoD simulation experiments in parallel batches on multi-core CPUs (e.g. 4 concurrent
processes on AMD Ryzen 9 9900X), ensuring clean process isolation, automatic stdout flushing,
and unified comparative telemetry extraction.
"""

import os
import sys
import time
import json
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
ENGINE_PATH = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py")
PYTHON_BIN = sys.executable

@dataclass
class SimConfig:
    name: str
    day: str
    state_file: str
    soft_routes_file: str
    overlay_file: str
    results_dir: str
    prefix: str = "nlp"
    fleet_size: int = 300
    dispatch_mode: str = "boltzmann"
    no_predictive: bool = False
    max_subset_size: int = 2
    horizon: int = 86400

def launch_sim_proc(cfg: SimConfig):
    os.makedirs(cfg.results_dir, exist_ok=True)
    log_path = os.path.join(cfg.results_dir, f"simulation_{cfg.name}.log")
    log_file = open(log_path, "w", encoding="utf-8", buffering=1)
    
    cmd = [
        PYTHON_BIN, "-u", ENGINE_PATH,
        "--state-file", cfg.state_file,
        "--soft-routes-file", cfg.soft_routes_file,
        "--overlay-file", cfg.overlay_file,
        "--results-dir", cfg.results_dir,
        "--prefix", cfg.prefix,
        "--day", cfg.day,
        "--dispatch-mode", cfg.dispatch_mode,
        "--horizon", str(cfg.horizon),
    ]
    if cfg.fleet_size:
        cmd.extend(["--fleet-size", str(cfg.fleet_size)])
    if cfg.no_predictive:
        cmd.append("--no-predictive-dispatch")
    if cfg.max_subset_size:
        cmd.extend(["--max-subset-size", str(cfg.max_subset_size)])
        
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT, creationflags=flags)
    else:
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT, start_new_session=True)
        
    print(f"[+] Launched {cfg.name} (PID: {proc.pid}) -> {log_path}")
    return proc, log_file, log_path

def is_already_completed(cfg: SimConfig) -> bool:
    if os.path.exists(cfg.results_dir):
        import glob
        sums = glob.glob(os.path.join(cfg.results_dir, "simulation_summary_*.md"))
        jsons = glob.glob(os.path.join(cfg.results_dir, "metrics_per_bin_*.json"))
        if sums and jsons:
            try:
                if os.path.getsize(sums[-1]) > 500 and os.path.getsize(jsons[-1]) > 500:
                    return True
            except Exception:
                pass
    return False

def run_batch(configs: List[SimConfig], max_parallel: int = 12):
    print("=" * 80)
    print(f" 🚀 EXECUTING PARALLEL SIMULATION BATCH ({len(configs)} total, max {max_parallel} concurrent)")
    print("=" * 80)
    
    pending = []
    completed = []
    for cfg in configs:
        if is_already_completed(cfg):
            print(f"[SKIP] Scenario already completed: {cfg.name}")
            completed.append(cfg.name)
        else:
            pending.append(cfg)

    print(f"[*] To execute: {len(pending)} scenarios | Already completed: {len(completed)} scenarios")
    start_time = time.time()
    running = {}   # cfg.name -> (proc, log_file, log_path, t0)
    
    while pending or running:
        # Spawn up to max_parallel
        while pending and len(running) < max_parallel:
            cfg = pending.pop(0)
            proc, lf, lp = launch_sim_proc(cfg)
            running[cfg.name] = (proc, lf, lp, time.time())
            
        time.sleep(15)
        elapsed_min = (time.time() - start_time) / 60.0
        
        # Check active processes
        finished_keys = []
        for name, (p, lf, lp, t0) in running.items():
            ret = p.poll()
            try:
                lf.flush()
            except Exception:
                pass
                
            last_line = ""
            if os.path.exists(lp):
                try:
                    with open(lp, "r", encoding="utf-8", errors="replace") as f:
                        lines = [line.strip() for line in f if line.strip()]
                        if lines:
                            last_line = lines[-1]
                except Exception:
                    pass
                    
            if ret is not None:
                duration_min = (time.time() - t0) / 60.0
                print(f"  [DONE] {name} exited with code {ret} in {duration_min:.1f} min. Last: {last_line[:80]}")
                finished_keys.append(name)
                completed.append((name, ret, duration_min))
            else:
                print(f"  [RUNNING] {name} (PID: {p.pid}) -> {last_line[:90]}")
                
        for k in finished_keys:
            p, lf, lp, _ = running[k]
            try:
                lf.close()
            except Exception:
                pass
            del running[k]
            
    print(f"\n[COMPLETE] Batch finished in {(time.time() - start_time)/60.0:.2f} minutes!")
    return completed

