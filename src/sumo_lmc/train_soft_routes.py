"""
train_soft_routes.py - Upgraded Dynamic TopoScan Trajectory Clustering
Extracts arterial soft routes across all 96 temporal slices (48 Weekday + 48 Weekend)
using the exact same month-long dataset (Jan 1-31, 2016, 150,681 trips) as GCT-LM.
Guarantees 100% SUMO road continuity, evaluates multi-station demand coverage,
and generates parallel TopoScan corridor sets for side-by-side scientific benchmarking.
"""

import os
import sys
import json
import time
import math
import multiprocessing
import numpy as np
import sumolib

# ==============================================================================
# PARAMETERS & CONFIGURATION
# ==============================================================================
ALPHA = 5                      # Minimum cluster support (occurrences)
MIN_TRUNK_LENGTH_KM = 1.5      # Minimum arterial length in kilometers
CATCHMENT_RADIUS_M = 500.0     # Catchment walking radius for demand evaluation
STATION_SPACING_M = 250.0      # Virtual station spacing along corridors
NUM_CPU_WORKERS = min(multiprocessing.cpu_count() - 8, 16)  # Cap at 16 workers, keep 8 free

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
NET_PATH = os.path.join(ROOT_DIR, "configs", "manhattan_clean.net.xml")
CACHE_DIR = os.path.join(ROOT_DIR, "data", "gct_lm_cache")
VOCAB_PATH = os.path.join(CACHE_DIR, "vocab.json")
TRIPS_PATH = os.path.join(CACHE_DIR, "trips_month_tokenized.json")

# Globals for worker processes
_net = None
_edge_lengths = {}
_edge_shapes = {}


def init_worker(net_path):
    global _net, _edge_lengths, _edge_shapes
    _net = sumolib.net.readNet(net_path)
    _edge_lengths = {e.getID(): e.getLength() for e in _net.getEdges()}
    _edge_shapes = {e.getID(): e.getShape() for e in _net.getEdges()}


def path_contains_seq(path, seq):
    """Checks if seq appears as a contiguous sub-sequence in path."""
    if not seq:
        return False
    slen = len(seq)
    plen = len(path)
    for i in range(plen - slen + 1):
        if path[i:i + slen] == seq:
            return True
    return False


def get_trunk_length_km(trunk):
    """Calculates physical corridor length along SUMO road geometry."""
    return sum(_edge_lengths.get(eid, 0.0) for eid in trunk) / 1000.0


def get_station_coords(trunk):
    """Samples virtual station coordinates along corridor every ~250m."""
    pts = []
    accum = 0.0
    for eid in trunk:
        shape = _edge_shapes.get(eid)
        length = _edge_lengths.get(eid, 0.0)
        accum += length
        if shape and (accum >= STATION_SPACING_M or not pts):
            pts.append(shape[len(shape) // 2])
            accum = 0.0
    if not pts:
        pts = [(0.0, 0.0)]
    return np.array(pts, dtype=np.float32)


def evaluate_corridor_coverage(stations_xy, orig_coords, dest_coords, catchment_sq):
    """Multi-station forward progression coverage check."""
    N_trips = len(orig_coords)
    N_stations = len(stations_xy)
    if N_stations < 2:
        return np.zeros(N_trips, dtype=bool)
    
    orig_dx = orig_coords[:, 0:1] - stations_xy[:, 0]
    orig_dy = orig_coords[:, 1:2] - stations_xy[:, 1]
    can_board = (orig_dx * orig_dx + orig_dy * orig_dy <= catchment_sq)
    
    dest_dx = dest_coords[:, 0:1] - stations_xy[:, 0]
    dest_dy = dest_coords[:, 1:2] - stations_xy[:, 1]
    can_alight = (dest_dx * dest_dx + dest_dy * dest_dy <= catchment_sq)
    
    earliest_board = np.where(can_board.any(axis=1), np.argmax(can_board, axis=1), N_stations)
    latest_alight = np.where(can_alight.any(axis=1), N_stations - 1 - np.argmax(can_alight[:, ::-1], axis=1), -1)
    
    return (earliest_board < latest_alight)


def process_slice(slice_data):
    """
    Executes TopoScan frequent sequence extension on a single temporal slice.
    """
    slice_id, trips, token2edge = slice_data
    
    if not trips:
        return slice_id, [], 0.0
    
    paths = [[token2edge[str(t)] for t in trip['tokens'][1:-1]] for trip in trips]
    orig_coords = np.array([t["origin_xy"] for t in trips], dtype=np.float32)
    dest_coords = np.array([t["dest_xy"] for t in trips], dtype=np.float32)
    catchment_sq = CATCHMENT_RADIUS_M ** 2
    
    # 1. Edge frequency counting
    active_paths = list(paths)
    edge_counts = {}
    for p in active_paths:
        for e in p:
            edge_counts[e] = edge_counts.get(e, 0) + 1
            
    excluded_seeds = set()
    raw_trunks = []
    trunk_supports = []
    
    # 2. Frequent sequence greedy extension
    while True:
        cands = {e: c for e, c in edge_counts.items() if e not in excluded_seeds and c >= ALPHA}
        if not cands:
            break
        tar_edge = max(cands, key=cands.get)
        excluded_seeds.add(tar_edge)
        
        TK = [tar_edge]
        C = [p for p in active_paths if tar_edge in p]
        
        extending = True
        while extending:
            in_counts = {}
            out_counts = {}
            slen = len(TK)
            for p in C:
                plen = len(p)
                for i in range(plen - slen + 1):
                    if p[i:i + slen] == TK:
                        if i > 0 and p[i - 1] not in TK:
                            in_counts[p[i - 1]] = in_counts.get(p[i - 1], 0) + 1
                        if i + slen < plen and p[i + slen] not in TK:
                            out_counts[p[i + slen]] = out_counts.get(p[i + slen], 0) + 1
                        break
                        
            best_in = max(in_counts, key=in_counts.get) if in_counts else None
            best_out = max(out_counts, key=out_counts.get) if out_counts else None
            
            best_edge = None
            insert_first = False
            
            if best_in and best_out:
                if in_counts[best_in] >= out_counts[best_out]:
                    best_edge = best_in
                    insert_first = True
                else:
                    best_edge = best_out
            elif best_in:
                best_edge = best_in
                insert_first = True
            elif best_out:
                best_edge = best_out
                
            if not best_edge:
                break
                
            cand_TK = [best_edge] + TK if insert_first else TK + [best_edge]
            cand_C = [p for p in C if path_contains_seq(p, cand_TK)]
            
            if len(cand_C) >= ALPHA:
                TK = cand_TK
                C = cand_C
            else:
                extending = False
                
        if get_trunk_length_km(TK) >= MIN_TRUNK_LENGTH_KM:
            raw_trunks.append(TK)
            trunk_supports.append(len(C))
            
    if not raw_trunks:
        return slice_id, [], 0.0
        
    # 3. Multi-station demand coverage evaluation
    coverage_masks = []
    for trunk in raw_trunks:
        stns = get_station_coords(trunk)
        mask = evaluate_corridor_coverage(stns, orig_coords, dest_coords, catchment_sq)
        coverage_masks.append(mask)
        
    # 4. Greedy Submodular Set Cover selection
    covered = np.zeros(len(trips), dtype=bool)
    selected_trunks = []
    
    # Cap candidate trunks to top-K or maximum achievable demand
    # GCT-LM extracts ~28 trunks/bin on average
    max_trunks = min(len(raw_trunks), 50)
    
    for _ in range(max_trunks):
        best_gain = 0
        best_idx = None
        for i, mask in enumerate(coverage_masks):
            if raw_trunks[i] in selected_trunks:
                continue
            gain = np.count_nonzero(mask & (~covered))
            if gain > best_gain:
                best_gain = gain
                best_idx = i
                
        if best_idx is None or best_gain == 0:
            break
            
        selected_trunks.append(raw_trunks[best_idx])
        covered = covered | coverage_masks[best_idx]
        
    final_cov_pct = np.count_nonzero(covered) / len(trips) * 100.0
    return slice_id, selected_trunks, final_cov_pct


def build_transfer_overlay_for_routes(routes_by_bin, net):
    """
    Constructs the Dual Transfer Overlay Graph (Space-P line graph)
    for a given set of routes.
    """
    overlay_by_bin = {}
    MAX_WALK_M = 400.0
    WALK_SPEED = 1.2
    
    for bin_str, trunks in routes_by_bin.items():
        if not trunks:
            overlay_by_bin[bin_str] = {"transfer_edges": [], "num_corridors": 0}
            continue
            
        trunk_coords = []
        for trunk in trunks:
            coords = []
            for eid in trunk:
                try:
                    edge = net.getEdge(eid)
                    shape = edge.getShape()
                    coords.append((shape[len(shape) // 2], eid))
                except Exception:
                    pass
            trunk_coords.append(coords)
            
        transfer_edges = []
        M = len(trunks)
        
        for i in range(M):
            for j in range(M):
                if i == j:
                    continue
                min_dist = float("inf")
                best_u_eid = None
                best_v_eid = None
                
                for (ux, uy), u_eid in trunk_coords[i]:
                    for (vx, vy), v_eid in trunk_coords[j]:
                        dist = math.hypot(ux - vx, uy - vy)
                        if dist < min_dist:
                            min_dist = dist
                            best_u_eid = u_eid
                            best_v_eid = v_eid
                            
                if min_dist <= MAX_WALK_M:
                    transfer_edges.append({
                        "from_trunk": i,
                        "to_trunk": j,
                        "from_edge": best_u_eid,
                        "to_edge": best_v_eid,
                        "walk_distance_m": round(min_dist, 1),
                        "walk_time_s": round(min_dist / WALK_SPEED, 1)
                    })
                    
        overlay_by_bin[bin_str] = {
            "num_corridors": M,
            "num_transfer_links": len(transfer_edges),
            "transfer_edges": transfer_edges
        }
        
    return overlay_by_bin


def main():
    print("==========================================================================")
    print("       UPGRADED TOPOSCAN CORRIDOR EXTRACTION (FULL MONTH DATASET)")
    print("==========================================================================")
    print(f"SUMO Network:    {NET_PATH}")
    print(f"Tokenized Trips: {TRIPS_PATH}")
    print(f"CPU Workers:     {NUM_CPU_WORKERS} parallel processes (reserved 8 cores)")
    print(f"Parameters:      ALPHA={ALPHA}, MIN_LENGTH={MIN_TRUNK_LENGTH_KM} km, CATCHMENT={CATCHMENT_RADIUS_M} m")
    
    # 1. Load Vocab and Trips
    print("\n[Step 1] Loading vocab and tokenized trip dataset...")
    with open(VOCAB_PATH, "r") as f:
        vocab = json.load(f)
    token2edge = vocab["token2edge"]
    
    with open(TRIPS_PATH, "r") as f:
        trips_by_slice = json.load(f)
        
    total_trips = sum(len(trips) for trips in trips_by_slice.values())
    print(f"Loaded {total_trips:,} trips across {len(trips_by_slice)} temporal slices.")
    
    # Prepare tasks for all 96 slices
    tasks = []
    for slice_id in range(96):
        trips = trips_by_slice.get(str(slice_id), [])
        tasks.append((slice_id, trips, token2edge))
        
    # 2. Run Multiprocessing TopoScan
    print(f"\n[Step 2] Dispatching 96 temporal slices to {NUM_CPU_WORKERS} CPU workers...")
    t0 = time.time()
    
    with multiprocessing.Pool(processes=NUM_CPU_WORKERS, initializer=init_worker, initargs=(NET_PATH,)) as pool:
        results = pool.map(process_slice, tasks)
        
    t1 = time.time()
    print(f"\nCompleted TopoScan trajectory clustering across all 96 slices in {t1 - t0:.2f} seconds!")
    
    # 3. Partition into Weekday and Weekend
    weekday_routes = {}
    weekend_routes = {}
    weekday_covs = []
    weekend_covs = []
    
    for slice_id, trunks, cov_pct in results:
        if slice_id < 48:
            weekday_routes[str(slice_id)] = trunks
            weekday_covs.append(cov_pct)
        else:
            weekend_bin = slice_id - 48
            weekend_routes[str(weekend_bin)] = trunks
            weekend_covs.append(cov_pct)
            
    # Compute summary stats
    all_weekday_trunks = [t for trunks in weekday_routes.values() for t in trunks]
    all_weekend_trunks = [t for trunks in weekend_routes.values() for t in trunks]
    
    print("\n--- TOPOSCAN EXTRACTION SUMMARY ---")
    print(f"Weekday Total Corridors: {len(all_weekday_trunks)} (~{len(all_weekday_trunks)/48:.1f} per bin)")
    print(f"Weekday Direct Coverage: {np.mean(weekday_covs):.2f}% (min: {min(weekday_covs):.1f}%, max: {max(weekday_covs):.1f}%)")
    print(f"Weekend Total Corridors: {len(all_weekend_trunks)} (~{len(all_weekend_trunks)/48:.1f} per bin)")
    print(f"Weekend Direct Coverage: {np.mean(weekend_covs):.2f}% (min: {min(weekend_covs):.1f}%, max: {max(weekend_covs):.1f}%)")
    
    # 4. Save Route Files
    weekday_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan_weekday.json")
    weekend_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan_weekend.json")
    default_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan.json")
    
    with open(weekday_out, "w") as f:
        json.dump(weekday_routes, f, indent=2)
    with open(weekend_out, "w") as f:
        json.dump(weekend_routes, f, indent=2)
    with open(default_out, "w") as f:
        json.dump(weekday_routes, f, indent=2)
        
    print(f"\n[Step 3] Saved TopoScan routes:")
    print(f"  -> {weekday_out}")
    print(f"  -> {weekend_out}")
    print(f"  -> {default_out}")
    
    # 5. Build Dual Transfer Overlay for TopoScan
    print("\n[Step 4] Generating Dual Transfer Overlay Graph for TopoScan...")
    net = sumolib.net.readNet(NET_PATH)
    weekday_overlay = build_transfer_overlay_for_routes(weekday_routes, net)
    weekend_overlay = build_transfer_overlay_for_routes(weekend_routes, net)
    
    weekday_overlay_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan_weekday_overlay.json")
    weekend_overlay_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan_weekend_overlay.json")
    default_overlay_out = os.path.join(SCRIPT_DIR, "dynamic_soft_routes_toposcan_overlay.json")
    
    with open(weekday_overlay_out, "w") as f:
        json.dump(weekday_overlay, f, indent=2)
    with open(weekend_overlay_out, "w") as f:
        json.dump(weekend_overlay, f, indent=2)
    with open(default_overlay_out, "w") as f:
        json.dump(weekday_overlay, f, indent=2)
        
    print(f"Saved TopoScan transfer overlay graphs to:")
    print(f"  -> {weekday_overlay_out}")
    print(f"  -> {weekend_overlay_out}")
    print(f"  -> {default_overlay_out}")
    print("\n>>> SUCCESS: TOPOSCAN FULL-MONTH RETRAINING COMPLETE!")


if __name__ == "__main__":
    main()
