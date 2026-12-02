#!/usr/bin/env python3
"""
run_fleet_batch.py — Fleet Scaling Elasticity Benchmark (300 vs 400 vs 500 Vehicles)
=====================================================================================
Runs 24-hour simulations varying fleet size on the 10% demand sample across both
Tuesday (Weekday) and Saturday (Weekend) on unseen Feb 2016 test data.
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

TUES_ROUTES = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekday_cov80.json")
SAT_ROUTES = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekend_cov80.json")

TUES_OVERLAY = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekday_cov80_overlay.json")
SAT_OVERLAY = os.path.join(PROJECT_ROOT, "src/sumo_lmc/dynamic_soft_routes_weekend_cov80_overlay.json")

RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")

def build_configs(horizon: int = 86400):
    configs = [
        # Tuesday 400 & 500
        SimConfig(
            name="tuesday_fleet400",
            day="Tuesday",
            state_file=TUES_STATE,
            soft_routes_file=TUES_ROUTES,
            overlay_file=TUES_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "tuesday_fleet400"),
            prefix="fleet400",
            fleet_size=400,
            dispatch_mode="boltzmann",
            no_predictive=False,
            horizon=horizon
        ),
        SimConfig(
            name="tuesday_fleet500",
            day="Tuesday",
            state_file=TUES_STATE,
            soft_routes_file=TUES_ROUTES,
            overlay_file=TUES_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "tuesday_fleet500"),
            prefix="fleet500",
            fleet_size=500,
            dispatch_mode="boltzmann",
            no_predictive=False,
            horizon=horizon
        ),
        # Saturday 400 & 500
        SimConfig(
            name="saturday_fleet400",
            day="Saturday",
            state_file=SAT_STATE,
            soft_routes_file=SAT_ROUTES,
            overlay_file=SAT_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "saturday_fleet400"),
            prefix="fleet400",
            fleet_size=400,
            dispatch_mode="boltzmann",
            no_predictive=False,
            horizon=horizon
        ),
        SimConfig(
            name="saturday_fleet500",
            day="Saturday",
            state_file=SAT_STATE,
            soft_routes_file=SAT_ROUTES,
            overlay_file=SAT_OVERLAY,
            results_dir=os.path.join(RESULTS_BASE, "saturday_fleet500"),
            prefix="fleet500",
            fleet_size=500,
            dispatch_mode="boltzmann",
            no_predictive=False,
            horizon=horizon
        ),
    ]
    return configs

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=86400)
    parser.add_argument("--max-parallel", type=int, default=4)
    args = parser.parse_args()
    
    cfgs = build_configs(horizon=args.horizon)
    run_batch(cfgs, max_parallel=args.max_parallel)

