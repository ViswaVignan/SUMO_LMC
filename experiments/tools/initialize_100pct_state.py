#!/usr/bin/env python3
"""
initialize_100pct_state.py — Harmonized Large-Scale State Initializer Wrapper
Delegates cleanly to initialize_24hr_state.py with fleet size 4,000 and streaming
.jsonl output so 10%, 50%, and 100% scales share identical L_MAX_CAP=500m,
BETA_DECAY=1.71, strict LSCC snapping, and exact A* network T_ideal.
"""

import os
import sys
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
H2H_TOOLS_DIR = os.path.join(PROJECT_ROOT, "experiments", "eval_24hr_head_to_head", "tools")
if H2H_TOOLS_DIR not in sys.path:
    sys.path.insert(0, H2H_TOOLS_DIR)

from initialize_24hr_state import (
    DEFAULT_LSCC_FILE,
    DEFAULT_MAX_SNAP_DISTANCE_M,
    DEFAULT_MAX_STOP_NODES,
    DEFAULT_NET_XML,
    initialize_single_day_state,
)

DEFAULT_100PCT_DIR = os.path.join(PROJECT_ROOT, "paper", "experiments", "data_100pct")


def main():
    parser = argparse.ArgumentParser(description="Initialize Large-Scale (100% / 50%) Streaming State")
    parser.add_argument("--input-csv", type=str, default=None, help="Filtered trip CSV path (defaults to Tues+Sat)")
    parser.add_argument("--output-path", type=str, default=None, help="Output .jsonl path")
    parser.add_argument("--net-xml", type=str, default=DEFAULT_NET_XML)
    parser.add_argument("--lscc-edges", type=str, default=DEFAULT_LSCC_FILE)
    parser.add_argument("--num-vehicles", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--format", dest="out_format", default="jsonl", choices=["jsonl", "json", "both"])
    parser.add_argument("--max-stop-nodes", type=int, default=DEFAULT_MAX_STOP_NODES)
    parser.add_argument("--max-snap-distance-m", type=float, default=DEFAULT_MAX_SNAP_DISTANCE_M)
    args = parser.parse_args()

    if args.input_csv:
        out_path = args.output_path or os.path.join(DEFAULT_100PCT_DIR, "simulation_state_100pct.jsonl")
        initialize_single_day_state(
            input_csv=args.input_csv,
            output_path=out_path,
            net_xml=args.net_xml,
            lscc_edges=args.lscc_edges,
            num_vehicles=args.num_vehicles,
            seed=args.seed,
            out_format=args.out_format,
            max_stop_nodes=args.max_stop_nodes,
            max_snap_distance_m=args.max_snap_distance_m,
        )
        return

    for day_key, date_str in (("tuesday", "2016-02-09"), ("saturday", "2016-02-13")):
        csv_p = os.path.join(DEFAULT_100PCT_DIR, f"filtered_trips_{day_key}_{date_str}_100pct.csv")
        if not os.path.exists(csv_p):
            print(f"[SKIP] Missing 100% CSV: {csv_p}")
            continue
        out_p = os.path.join(DEFAULT_100PCT_DIR, f"simulation_state_{day_key}_100pct.jsonl")
        initialize_single_day_state(
            input_csv=csv_p,
            output_path=out_p,
            net_xml=args.net_xml,
            lscc_edges=args.lscc_edges,
            num_vehicles=args.num_vehicles,
            seed=args.seed,
            out_format=args.out_format,
            max_stop_nodes=args.max_stop_nodes,
            max_snap_distance_m=args.max_snap_distance_m,
        )


if __name__ == "__main__":
    main()
