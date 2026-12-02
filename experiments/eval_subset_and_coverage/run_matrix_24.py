#!/usr/bin/env python3
"""
run_matrix_24.py — Master 24-Simulation Matrix Runner
=====================================================
Executes the full 24-simulation experimental evaluation:
  - 6 Coverage Tiers: 60%, 70%, 80%, 90%, 95%, 100%
  - 2 Day Types: Tuesday (Weekday) & Saturday (Weekend)
  - 2 Alonso-Mora Subset Sizes: k=3 and k=4
  - Dispatch Strategy: Pure Reactive (--no-predictive-dispatch)
  - Fleet Size: 300 vehicles (10% trip capacity)

Allocates 8 parallel workers to dedicate physical Zen 5 cores on the AMD Ryzen 9 9900X,
completing all 24 simulations in 3 parallel waves of 8 processes.
"""

import os
import sys
import time
import json
import argparse
from typing import List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.append(os.path.join(PROJECT_ROOT, "experiments/tools"))

from run_experiment_batch import SimConfig, run_batch

RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")

def build_24_matrix(horizon: int = 86400, target_k: List[int] = [3, 4], target_tiers: List[int] = [60, 70, 80, 90, 95, 100]) -> List[SimConfig]:
    days = [
        ("tuesday", "Tuesday", os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/data/simulation_state_tuesday.json"), "weekday"),
        ("saturday", "Saturday", os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/data/simulation_state_saturday.json"), "weekend")
    ]
    
    configs = []
    # We group by subset size k, then interleave days across coverage tiers
    for k in target_k:
        for pct in target_tiers:
            for d_key, d_name, state_f, prefix in days:
                name = f"{d_key}_cov{pct}_k{k}"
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
                    fleet_size=300,
                    dispatch_mode="boltzmann",
                    no_predictive=True,
                    max_subset_size=k,
                    horizon=horizon
                )
                configs.append(cfg)
    return configs

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run 24-Simulation Matrix (k=3, k=4 across 6 Tiers)")
    parser.add_argument("--parallel", type=int, default=12, help="Max concurrent simulations (default: 12)")
    parser.add_argument("--horizon", type=int, default=86400, help="Simulation horizon (s) (default: 86400)")
    parser.add_argument("--k", type=int, nargs="+", default=[3, 4], help="Subset sizes to run (default: 3 4)")
    parser.add_argument("--tiers", type=int, nargs="+", default=[60, 70, 80, 90, 95, 100], help="Tiers to run (default: 60 70 80 90 95 100)")
    args = parser.parse_args()

    configs = build_24_matrix(horizon=args.horizon, target_k=args.k, target_tiers=args.tiers)
    print("=" * 80)
    print(f"      24-SIMULATION MATRIX INITIALIZED ({len(configs)} TOTAL SCENARIOS)")
    print(f"      CONCURRENT WORKERS: {args.parallel} (Dedicated Zen 5 Physical Cores)")
    print(f"      SUBSET SIZES: {args.k} | TIERS: {args.tiers} | HORIZON: {args.horizon}s")
    print(f"      DISPATCH: Pure Reactive (No Predictive Rebalancing)")
    print("=" * 80)
    for idx, c in enumerate(configs, 1):
        print(f"  [{idx:02d}/{len(configs)}] {c.name.ljust(25)} -> Day: {c.day.ljust(9)} Tier: {c.name.split('_')[1]} k={c.max_subset_size}")
    print("=" * 80)

    t0 = time.time()
    results = run_batch(configs, max_parallel=args.parallel)
    t1 = time.time()
    print(f"\n[ALL COMPLETE] Finished all {len(configs)} simulations in {(t1 - t0)/60.0:.2f} minutes!")

    # Auto-compile comparative benchmark report
    try:
        from compare_subset_and_coverage import generate_report
        generate_report()
    except Exception as e:
        print(f"[WARN] Failed to auto-generate comparative report: {e}")
