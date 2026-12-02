#!/usr/bin/env python3
"""
run_dispatch_comparison.py — Head-to-Head Dispatch Strategy & Ablation Benchmark
================================================================================
Compares:
  1. Reactive Baseline (No Predictive Dispatch)
  2. Current Model (Boltzmann Softmax Predictive Dispatch)
  3. Proposed Model (Greedy-First Local Escalation Predictive Dispatch)
across both Tuesday (Weekday) and Saturday (Weekend) on unseen Feb 2016 test data.
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.append(os.path.join(PROJECT_ROOT, "experiments/tools"))

from run_experiment_batch import SimConfig, run_batch

# Paths
TUES_STATE = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tuesday/simulation_state_tuesday.json")
SAT_STATE = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/saturday/simulation_state_saturday.json")

TUES_ROUTES = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekday_cov80.json")
SAT_ROUTES = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekend_cov80.json")

TUES_OVERLAY = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekday_overlay.json")
SAT_OVERLAY = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekend_overlay.json")

RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")

def build_configs(horizon: int = 86400):
    configs = [
        # 1. Tuesday Greedy-First (Hierarchical Local Escalation)
        SimConfig(
            name="tuesday_greedy_first",
            day="Tuesday",
            state_file=TUES_STATE,
            soft_routes_file=TUES_ROUTES,
            overlay_file=TUES_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "tuesday_greedy_first"),
            prefix="greedy_first",
            fleet_size=300,
            dispatch_mode="greedy_first",
            no_predictive=False,
            horizon=horizon
        ),
        # 2. Saturday Greedy-First (Hierarchical Local Escalation)
        SimConfig(
            name="saturday_greedy_first",
            day="Saturday",
            state_file=SAT_STATE,
            soft_routes_file=SAT_ROUTES,
            overlay_file=SAT_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "saturday_greedy_first"),
            prefix="greedy_first",
            fleet_size=300,
            dispatch_mode="greedy_first",
            no_predictive=False,
            horizon=horizon
        ),
        # 3. Tuesday Reactive Baseline (No Predictive Dispatch - Ablation)
        SimConfig(
            name="tuesday_reactive_off",
            day="Tuesday",
            state_file=TUES_STATE,
            soft_routes_file=TUES_ROUTES,
            overlay_file=TUES_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "tuesday_reactive_off"),
            prefix="reactive_off",
            fleet_size=300,
            dispatch_mode="boltzmann",
            no_predictive=True,
            horizon=horizon
        ),
        # 4. Saturday Reactive Baseline (No Predictive Dispatch - Ablation)
        SimConfig(
            name="saturday_reactive_off",
            day="Saturday",
            state_file=SAT_STATE,
            soft_routes_file=SAT_ROUTES,
            overlay_file=SAT_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "saturday_reactive_off"),
            prefix="reactive_off",
            fleet_size=300,
            dispatch_mode="boltzmann",
            no_predictive=True,
            horizon=horizon
        ),
    ]
    return configs

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=86400, help="Simulation horizon (default: 86400)")
    parser.add_argument("--max-parallel", type=int, default=4, help="Max parallel processes (default: 4)")
    args = parser.parse_args()
    
    cfgs = build_configs(horizon=args.horizon)
    run_batch(cfgs, max_parallel=args.max_parallel)

