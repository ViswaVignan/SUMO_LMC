import json
import numpy as np

trips_file = "data/gct_lm_cache/trips_month_tokenized.json"
with open(trips_file) as f:
    trips_data = json.load(f)

routes_file = "src/sumo_lmc/dynamic_soft_routes_weekday_cov80.json"
with open(routes_file) as f:
    routes = json.load(f)

# Load node coords
import sumolib
net = sumolib.net.readNet("configs/manhattan_clean.net.xml")
edge_coords = {}
for e in net.getEdges():
    shape = e.getShape()
    if shape:
        mid_idx = len(shape) // 2
        edge_coords[e.getID()] = shape[mid_idx]

bin_id = 18
bin_trips = trips_data[str(bin_id)]
orig_xs, orig_ys, dest_xs, dest_ys = [], [], [], []
for item in bin_trips:
    if "origin_xy" in item and item["origin_xy"] is not None:
        orig_xs.append(item["origin_xy"][0])
        orig_ys.append(item["origin_xy"][1])
        dest_xs.append(item["dest_xy"][0])
        dest_ys.append(item["dest_xy"][1])

orig_xs = np.array(orig_xs, dtype=np.float32)
orig_ys = np.array(orig_ys, dtype=np.float32)
dest_xs = np.array(dest_xs, dtype=np.float32)
dest_ys = np.array(dest_ys, dtype=np.float32)
n_trips = len(orig_xs)

corridors = routes[str(bin_id)]
cum_covered = set()
for c_idx, corr in enumerate(corridors):
    corr_coords = [edge_coords[e] for e in corr if e in edge_coords]
    if len(corr_coords) < 3:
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
    print(f"Corridor {c_idx+1:02d}: +{len(cov_set - (cum_covered - cov_set))} new trips, Total={len(cum_covered)}/{n_trips} ({len(cum_covered)/n_trips*100:.1f}%)")

