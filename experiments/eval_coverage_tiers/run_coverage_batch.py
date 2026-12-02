#!/usr/bin/env python3
"""
run_coverage_batch.py — Coverage Tiers Sensitivity Benchmark (Cov60, Cov70, Cov80, Cov90)
========================================================================================
Runs 24-hour simulations across 60%, 70%, 80%, and 90% soft route coverage tiers for
both Weekday (Tuesday) and Weekend (Saturday) on unseen Feb 2016 test data.
"""

import os
import sys
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.append(os.path.join(PROJECT_ROOT, "experiments/tools"))

from run_experiment_batch import SimConfig, run_batch

TUES_STATE = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tuesday/simulation_state_tuesday.json")
SAT_STATE = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/saturday/simulation_state_saturday.json")
LMC_DIR = os.path.join(PROJECT_ROOT, "src/sumo_lmc")
RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")

def build_configs(day_filter: str = "all", horizon: int = 86400):
    configs = []
    
    # 1. Tuesday (Weekday) Tiers
    if day_filter in ["all", "tuesday", "weekday"]:
        for pct in [60, 70, 80, 90]:
            routes_file = os.path.join(LMC_DIR, f"dynamic_soft_routes_weekday_cov{pct}.json")
            overlay_file = os.path.join(LMC_DIR, f"dynamic_soft_routes_weekday_cov{pct}_overlay.json")
            configs.append(SimConfig(
                name=f"tuesday_cov{pct}",
                day="Tuesday",
                state_file=TUES_STATE,
                soft_routes_file=routes_file,
                overlay_file=overlay_file,
                results_dir=os.path.join(RESULTS_BASE, f"tuesday_cov{pct}"),
                prefix=f"cov{pct}",
                fleet_size=300,
                dispatch_mode="boltzmann",
                no_predictive=False,
                horizon=horizon
            ))

    # 2. Saturday (Weekend) Tiers
    if day_filter in ["all", "saturday", "weekend"]:
        for pct in [60, 70, 80, 90]:
            routes_file = os.path.join(LMC_DIR, f"dynamic_soft_routes_weekend_cov{pct}.json")
            overlay_file = os.path.join(LMC_DIR, f"dynamic_soft_routes_weekend_cov{pct}_overlay.json")
            configs.append(SimConfig(
                name=f"saturday_cov{pct}",
                day="Saturday",
                state_file=SAT_STATE,
                soft_routes_file=routes_file,
                overlay_file=overlay_file,
                results_dir=os.path.join(RESULTS_BASE, f"saturday_cov{pct}"),
                prefix=f"cov{pct}",
                fleet_size=300,
                dispatch_mode="boltzmann",
                no_predictive=False,
                horizon=horizon
            ))
            
    return configs

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", choices=["all", "tuesday", "saturday", "weekday", "weekend"], default="all")
    parser.add_argument("--horizon", type=int, default=86400)
    parser.add_argument("--max-parallel", type=int, default=4)
    args = parser.parse_args()
    
    cfgs = build_configs(day_filter=args.day, horizon=args.horizon)
    run_batch(cfgs, max_parallel=args.max_parallel)

