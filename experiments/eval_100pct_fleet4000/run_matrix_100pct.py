#!/usr/bin/env python3
"""
run_matrix_100pct.py — Master 100% Demand & 4,000 Vehicle Simulation Runner
=============================================================================
Executes the full 16-simulation 100% Demand evaluation:
  - 4 Coverage Tiers: 80%, 90%, 95%, 100%
  - 2 Day Types: Tuesday (Weekday) & Saturday (Weekend)
  - 2 Alonso-Mora Subset Sizes: k=3 and k=4
  - Dispatch Strategy: Pure Reactive (--no-predictive-dispatch)
  - Fleet Size: 4,000 vehicles (Full Fleet Scale)
  - Parallelism: 2 concurrent workers (RAM-safe for 32 GB system memory)
"""

import os
import sys
import time
import json
import glob
import argparse
from typing import List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.append(os.path.join(PROJECT_ROOT, "experiments/tools"))

from run_experiment_batch import SimConfig, run_batch

RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")
DATA_DIR = os.path.join(SCRIPT_DIR, "data")

def build_100pct_matrix(horizon: int = 86400, target_k: List[int] = [3, 4], target_tiers: List[int] = [80, 90, 95, 100]) -> List[SimConfig]:
    days = [
        ("tuesday", "Tuesday", os.path.join(DATA_DIR, "simulation_state_tuesday_100pct.json"), "weekday"),
        ("saturday", "Saturday", os.path.join(DATA_DIR, "simulation_state_saturday_100pct.json"), "weekend")
    ]
    
    configs = []
    for k in target_k:
        for pct in target_tiers:
            for d_key, d_name, state_f, prefix in days:
                name = f"{d_key}_cov{pct}_k{k}_fleet4000"
                soft_routes = os.path.join(PROJECT_ROOT, f"src/sumo_lmc/dynamic_soft_routes_{prefix}_cov{pct}.json")
                overlay = os.path.join(PROJECT_ROOT, f"src/sumo_lmc/dynamic_soft_routes_{prefix}_cov{pct}_overlay.json")
                res_dir = os.path.join(RESULTS_BASE, name)
                
                cfg = SimConfig(
                    name=name,
                    day=d_name,
                    state_file=state_f,
                    soft_routes_file=soft_routes,
                    overlay_file=overlay,
                    results_dir=res_dir,
                    prefix="nlp",
                    fleet_size=4000,
                    dispatch_mode="boltzmann",
                    no_predictive=True,
                    max_subset_size=k,
                    horizon=horizon
                )
                configs.append(cfg)
    return configs

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run 100% Demand Matrix (4000 Vehicles, k=3, k=4 across 4 Tiers)")
    parser.add_argument("--parallel", type=int, default=11, help="Max concurrent simulations (default: 11)")
    parser.add_argument("--horizon", type=int, default=86400, help="Simulation horizon (s) (default: 86400)")
    parser.add_argument("--k", type=int, nargs="+", default=[3, 4], help="Subset sizes to run (default: 3 4)")
    parser.add_argument("--tiers", type=int, nargs="+", default=[80, 90, 95, 100], help="Tiers to run (default: 80 90 95 100)")
    parser.add_argument("--skip-completed", action="store_true", default=True, help="Skip scenarios that already completed successfully")
    parser.add_argument("--force-all", action="store_true", help="Force rerunning all scenarios even if completed")
    args = parser.parse_args()

    all_configs = build_100pct_matrix(horizon=args.horizon, target_k=args.k, target_tiers=args.tiers)
    
    configs = []
    skipped = []
    for c in all_configs:
        is_done = False
        if not args.force_all:
            summaries = glob.glob(os.path.join(c.results_dir, "simulation_summary_*.md"))
            for s_path in summaries:
                try:
                    with open(s_path, "r", encoding="utf-8", errors="replace") as f:
                        if "Passengers completed (dropped off):" in f.read():
                            is_done = True
                            break
                except Exception:
                    pass
        if is_done:
            skipped.append(c)
        else:
            configs.append(c)

    print("=" * 80)
    print(f"      100% DEMAND (4,000 VEHICLES) SIMULATION MATRIX ({len(all_configs)} TOTAL SCENARIOS)")
    print(f"      ALREADY COMPLETED: {len(skipped)} | REMAINING TO RUN: {len(configs)}")
    print(f"      CONCURRENT WORKERS: {args.parallel} (RAM Safe for 32GB system)")
    print(f"      SUBSET SIZES: {args.k} | TIERS: {args.tiers} | HORIZON: {args.horizon}s")
    print(f"      DISPATCH: Pure Reactive (No Predictive Rebalancing)")
    print("=" * 80)
    for idx, c in enumerate(skipped, 1):
        print(f"  [COMPLETED] {c.name.ljust(35)} -> Day: {c.day.ljust(9)} Tier: cov{c.name.split('_')[1]} k={c.max_subset_size}")
    for idx, c in enumerate(configs, 1):
        print(f"  [TO RUN {idx:02d}/{len(configs)}] {c.name.ljust(35)} -> Day: {c.day.ljust(9)} Tier: cov{c.name.split('_')[1]} k={c.max_subset_size}")
    print("=" * 80)

    t0 = time.time()
    results = run_batch(configs, max_parallel=args.parallel)
    t1 = time.time()
    print(f"\n[ALL COMPLETE] Finished all {len(configs)} 100% demand simulations in {(t1 - t0)/60.0:.2f} minutes!")

