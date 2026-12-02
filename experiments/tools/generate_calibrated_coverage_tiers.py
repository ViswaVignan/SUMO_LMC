#!/usr/bin/env python3
"""
generate_calibrated_coverage_tiers.py
======================================
Generates genuine, calibrated soft routes and transfer overlays for all 6 tiers:
  - 60% Demand Coverage Tier (~7 corridors / bin)
  - 70% Demand Coverage Tier (~9 corridors / bin)
  - 80% Demand Coverage Tier (~12 corridors / bin)
  - 90% Demand Coverage Tier (~17 corridors / bin)
  - 95% Demand Coverage Tier (~21 corridors / bin)
  - 100% Demand Coverage Tier (28 corridors / bin, full connected lattice)
across all 48 temporal bins for both Weekday and Weekend, with full
'from_edge' and 'to_edge' transfer links matching the engine specification.
"""

import os
import sys
import json
import time
import numpy as np
import sumolib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
LMC_DIR = os.path.join(PROJECT_ROOT, "src/sumo_lmc")

TIERS = [60, 70, 80, 90, 95, 100]

print(">>> Initializing road network and spatial indices...")
net = sumolib.net.readNet(os.path.join(PROJECT_ROOT, "configs/manhattan_clean.net.xml"))
edge_coords = {}
edge_lengths = {}
for e in net.getEdges():
    shape = e.getShape()
    if shape:
        mid_idx = len(shape) // 2
        edge_coords[e.getID()] = shape[mid_idx]
        edge_lengths[e.getID()] = e.getLength()

trips_file = os.path.join(PROJECT_ROOT, "data/gct_lm_cache/trips_month_tokenized.json")
with open(trips_file) as f:
    trips_data = json.load(f)

def build_transfer_overlay(corridors, max_walk_distance_m=400.0):
    nodes_meta = []
    for idx, corridor in enumerate(corridors):
        length_km = sum(edge_lengths.get(e, 0.0) for e in corridor) / 1000.0
        nodes_meta.append({
            "trunk_id": idx,
            "first_edge": corridor[0] if corridor else "",
            "last_edge": corridor[-1] if corridor else "",
            "length_km": round(length_km, 2),
            "num_edges": len(corridor)
        })

    transfer_edges = []
    for i in range(len(corridors)):
        trunk_a = corridors[i]
        egress_pairs = [(e, edge_coords[e]) for e in trunk_a[len(trunk_a)//2:] if e in edge_coords]
        if not egress_pairs:
            continue
        egress_e = [p[0] for p in egress_pairs]
        egress_arr = np.array([p[1] for p in egress_pairs], dtype=np.float32)

        for j in range(len(corridors)):
            if i == j:
                continue
            trunk_b = corridors[j]
            access_pairs = [(e, edge_coords[e]) for e in trunk_b[:len(trunk_b)//2 + 1] if e in edge_coords]
            if not access_pairs:
                continue
            access_e = [p[0] for p in access_pairs]
            access_arr = np.array([p[1] for p in access_pairs], dtype=np.float32)

            diff = egress_arr[:, None, :] - access_arr[None, :, :]
            dists = np.hypot(diff[:, :, 0], diff[:, :, 1])
            min_idx = np.unravel_index(np.argmin(dists), dists.shape)
            min_d = dists[min_idx]

            if min_d <= max_walk_distance_m:
                transfer_edges.append({
                    "from_trunk": i,
                    "to_trunk": j,
                    "from_edge": egress_e[min_idx[0]],
                    "to_edge": access_e[min_idx[1]],
                    "walk_distance_m": round(float(min_d), 1),
                    "walk_time_s": round(float(min_d) / 1.2, 1)
                })

    return {
        "num_nodes": len(nodes_meta),
        "nodes": nodes_meta,
        "transfer_edges": transfer_edges
    }

def process_day(source_routes_path, day_name, day_offset):
    print(f"\n========================================================")
    print(f" Processing {day_name.upper()} (Offset {day_offset}, Source: {os.path.basename(source_routes_path)})")
    print(f"========================================================")
    with open(source_routes_path) as f:
        full_routes = json.load(f)

    tier_routes = {pct: {} for pct in TIERS}
    tier_overlays = {pct: {} for pct in TIERS}

    for bin_id in range(48):
        slice_id = day_offset + bin_id
        bin_trips = trips_data.get(str(slice_id), trips_data.get(slice_id, []))

        orig_xs, orig_ys, dest_xs, dest_ys = [], [], [], []
        for item in bin_trips:
            if isinstance(item, dict) and "origin_xy" in item and item["origin_xy"] is not None:
                orig_xs.append(item["origin_xy"][0])
                orig_ys.append(item["origin_xy"][1])
                dest_xs.append(item["dest_xy"][0])
                dest_ys.append(item["dest_xy"][1])

        corridors = full_routes.get(str(bin_id), [])
        if not orig_xs or not corridors:
            for pct in TIERS:
                tier_routes[pct][str(bin_id)] = corridors
                tier_overlays[pct][str(bin_id)] = build_transfer_overlay(corridors)
            continue

        orig_xs = np.array(orig_xs, dtype=np.float32)
        orig_ys = np.array(orig_ys, dtype=np.float32)
        dest_xs = np.array(dest_xs, dtype=np.float32)
        dest_ys = np.array(dest_ys, dtype=np.float32)

        cum_covered = set()
        step_covered = []

        for corr in corridors:
            corr_coords = [edge_coords[e] for e in corr if e in edge_coords]
            if len(corr_coords) < 3:
                step_covered.append(set(cum_covered))
                continue
            corr_arr = np.array(corr_coords, dtype=np.float32)
            step = max(1, len(corr_arr) // 12)
            station_coords = corr_arr[::step]
            num_stations = len(station_coords)

            dx_orig = orig_xs[:, None] - station_coords[:, 0][None, :]
            dy_orig = orig_ys[:, None] - station_coords[:, 1][None, :]
            can_board = (dx_orig ** 2 + dy_orig ** 2) <= (500.0 ** 2)

            dx_dest = dest_xs[:, None] - station_coords[:, 0][None, :]
            dy_dest = dest_ys[:, None] - station_coords[:, 1][None, :]
            can_alight = (dx_dest ** 2 + dy_dest ** 2) <= (500.0 ** 2)

            has_board = can_board.any(axis=1)
            earliest_board = np.where(has_board, np.argmax(can_board, axis=1), num_stations)
            has_alight = can_alight.any(axis=1)
            reversed_alight = can_alight[:, ::-1]
            latest_alight = np.where(has_alight, num_stations - 1 - np.argmax(reversed_alight, axis=1), -1)

            cov_set = set(np.where(earliest_board < latest_alight)[0])
            cum_covered.update(cov_set)
            step_covered.append(set(cum_covered))

        max_trips = len(cum_covered)
        for pct in TIERS:
            target = max_trips * (pct / 100.0)
            k = len(corridors)
            for idx, cset in enumerate(step_covered):
                if len(cset) >= target:
                    k = idx + 1
                    break
            sub_corridors = corridors[:k]
            tier_routes[pct][str(bin_id)] = sub_corridors
            tier_overlays[pct][str(bin_id)] = build_transfer_overlay(sub_corridors)

    # Export calibrated files
    for pct in TIERS:
        r_path = os.path.join(LMC_DIR, f"dynamic_soft_routes_{day_name}_cov{pct}.json")
        o_path = os.path.join(LMC_DIR, f"dynamic_soft_routes_{day_name}_cov{pct}_overlay.json")
        with open(r_path, "w") as f:
            json.dump(tier_routes[pct], f, indent=2)
        with open(o_path, "w") as f:
            json.dump(tier_overlays[pct], f, indent=2)
        avg_k = np.mean([len(tier_routes[pct][str(b)]) for b in range(48)])
        avg_links = np.mean([len(tier_overlays[pct][str(b)]["transfer_edges"]) for b in range(48)])
        print(f"[{day_name.upper()} Cov{pct}%] Saved {os.path.basename(r_path)} (avg {avg_k:.1f} corridors/bin, {avg_links:.1f} transfer links/bin)")

if __name__ == "__main__":
    weekday_source = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/dynamic_soft_routes_nlp.json")
    weekend_source = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/dynamic_soft_routes_nlp.json")

    process_day(weekday_source, "weekday", 0)
    process_day(weekend_source, "weekend", 48)
    print("\n[SUCCESS] Calibrated soft routes and overlay files generated for all 6 tiers (60, 70, 80, 90, 95, 100)!")
