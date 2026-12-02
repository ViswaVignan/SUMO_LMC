import json
import numpy as np
import sumolib

net = sumolib.net.readNet("configs/manhattan_clean.net.xml")
edge_coords = {}
for e in net.getEdges():
    shape = e.getShape()
    if shape:
        mid_idx = len(shape) // 2
        edge_coords[e.getID()] = shape[mid_idx]

trips_file = "data/gct_lm_cache/trips_month_tokenized.json"
with open(trips_file) as f:
    trips_data = json.load(f)

def evaluate_tier_distribution(routes_path, day_offset):
    with open(routes_path) as f:
        routes = json.load(f)
        
    tier_counts = {60: [], 70: [], 80: [], 90: [], 100: []}
    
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
                
        if not orig_xs:
            continue
            
        orig_xs = np.array(orig_xs, dtype=np.float32)
        orig_ys = np.array(orig_ys, dtype=np.float32)
        dest_xs = np.array(dest_xs, dtype=np.float32)
        dest_ys = np.array(dest_ys, dtype=np.float32)
        
        corridors = routes.get(str(bin_id), [])
        cum_covered = set()
        step_covered = []
        
        for corr in corridors:
            corr_coords = [edge_coords[e] for e in corr if e in edge_coords]
            if len(corr_coords) < 3:
                step_covered.append(set())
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
        if max_trips == 0:
            for t in [60, 70, 80, 90, 100]:
                tier_counts[t].append(len(corridors))
            continue
            
        for pct in [60, 70, 80, 90]:
            target = max_trips * (pct / 100.0)
            # Find first corridor count reaching target
            count = len(corridors)
            for idx, cset in enumerate(step_covered):
                if len(cset) >= target:
                    count = idx + 1
                    break
            tier_counts[pct].append(count)
        tier_counts[100].append(len(corridors))
        
    return tier_counts

weekday_counts = evaluate_tier_distribution("src/sumo_lmc/dynamic_soft_routes_weekday_cov80.json", 0)
print("Weekday Corridors per Tier:")
for pct in [60, 70, 80, 90, 100]:
    arr = weekday_counts[pct]
    print(f"  Cov{pct:02d}%: min={min(arr)}, max={max(arr)}, mean={np.mean(arr):.1f} corridors")

weekend_counts = evaluate_tier_distribution("src/sumo_lmc/dynamic_soft_routes_weekend_cov80.json", 48)
print("\nWeekend Corridors per Tier:")
for pct in [60, 70, 80, 90, 100]:
    arr = weekend_counts[pct]
    print(f"  Cov{pct:02d}%: min={min(arr)}, max={max(arr)}, mean={np.mean(arr):.1f} corridors")

