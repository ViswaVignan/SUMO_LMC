#!/usr/bin/env python3
"""
initialize_100pct_state.py — Ultra-Fast 100% Demand & 4,000 Vehicle State Initializer
=====================================================================================
Generates RAM-compact 24-hour simulation state JSONs for 100% passenger demand:
  - Tuesday (Feb 9, 2016): ~325k taxi trips
  - Saturday (Feb 13, 2016): ~399k taxi trips
  - Fleet Size: 4,000 vehicles

Uses node-level Dijkstra caching to project hundreds of thousands of trips in minutes.
"""

import os
import sys
import math
import heapq
import random
import json
import time
import pandas as pd
import numpy as np
import sumolib
from scipy.spatial import cKDTree

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
DATA_DIR = os.path.join(PROJECT_ROOT, "experiments/eval_100pct_fleet4000/data")
os.makedirs(DATA_DIR, exist_ok=True)

SUMO_NET_XML = os.path.join(PROJECT_ROOT, "configs/manhattan_clean.net.xml")
LSCC_FILE = os.path.join(PROJECT_ROOT, "configs/lscc_edges.json")

HORIZON_S = 86400
DELTA_T = 30
NUM_VEHICLES = 4000  # Full-scale fleet for 100% demand
VEHICLE_CAPACITY = 4
DELTA_MAX = 1000.0
BETA_DECAY = 1.0
WALK_BASELINE = 100.0
L_MAX_CAP = 800.0
WALK_SPEED_MEAN = 1.25
WALK_SPEED_STD = 0.15
WALK_SPEED_MIN = 0.50
RANDOM_SEED = 42

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

def build_graph(net_xml, lscc_json):
    print(f"\n[1/4] Building drivable SCC pedestrian and vehicle networks...")
    net = sumolib.net.readNet(net_xml)
    with open(lscc_json) as f:
        lscc_edges = set(json.load(f))
        
    node_coords = {}
    for node in net.getNodes():
        node_coords[node.getID()] = node.getCoord()
        
    adj_walk = {nid: [] for nid in node_coords}
    adj_drive = {nid: [] for nid in node_coords}
    scc_nodes = set()
    
    for edge in net.getEdges():
        eid = edge.getID()
        if eid.startswith(":"):
            continue
        from_id = edge.getFromNode().getID()
        to_id = edge.getToNode().getID()
        length = edge.getLength()
        
        if edge.allows("pedestrian") or edge.allows("passenger"):
            adj_walk[from_id].append((to_id, length))
            adj_walk[to_id].append((from_id, length))
            
        if edge.allows("passenger") and eid in lscc_edges:
            adj_drive[from_id].append((to_id, length))
            scc_nodes.add(from_id)
            scc_nodes.add(to_id)
            
    print(f"       SCC drivable nodes: {len(scc_nodes):,} / {len(node_coords):,} total nodes.")
    return net, node_coords, adj_walk, adj_drive, scc_nodes

_dijkstra_cache = {}
def dijkstra_radius(src, radius, adj, scc_nodes, max_nodes=15):
    key = (src, int(radius // 100))
    if key in _dijkstra_cache:
        return _dijkstra_cache[key]
        
    dist = {src: 0.0}
    heap = [(0.0, src)]
    valid_stops = {}
    
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, float("inf")):
            continue
        if d > radius:
            break
        if u != src and u in scc_nodes:
            valid_stops[u] = round(d, 1)
            if len(valid_stops) >= max_nodes:
                break
        for v, w in adj.get(u, []):
            nd = d + w
            if nd <= radius and nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
                
    if len(_dijkstra_cache) < 200_000:
        _dijkstra_cache[key] = valid_stops
    return valid_stops

def process_day_100pct(day_name, csv_file, net, node_coords, adj_walk, adj_drive, scc_nodes, kd_tree, kd_nodes):
    out_file = os.path.join(DATA_DIR, f"simulation_state_{day_name}_100pct.json")
    if os.path.exists(out_file):
        print(f"\n[SKIP] State file already exists: {out_file} ({os.path.getsize(out_file)/1024/1024:.1f} MB)")
        return out_file
        
    print(f"\n[2/4] Processing 100% demand for {day_name.upper()} from {csv_file}...")
    df = pd.read_csv(csv_file, parse_dates=["tpep_pickup_datetime"])
    t_zero = df["tpep_pickup_datetime"].min()
    print(f"       Anchor t=0: {t_zero} | Total records: {len(df):,}")
    
    # Pre-project coordinates
    lons = df["pickup_longitude"].values
    lats = df["pickup_latitude"].values
    d_lons = df["dropoff_longitude"].values
    d_lats = df["dropoff_latitude"].values
    pax_counts = df["passenger_count"].values
    dtimes = df["tpep_pickup_datetime"].values
    
    # Vectorized UTM conversion
    px_arr = np.empty(len(df), dtype=np.float32)
    py_arr = np.empty(len(df), dtype=np.float32)
    dx_arr = np.empty(len(df), dtype=np.float32)
    dy_arr = np.empty(len(df), dtype=np.float32)
    
    for i in range(len(df)):
        px, py = net.convertLonLat2XY(lons[i], lats[i])
        dx, dy = net.convertLonLat2XY(d_lons[i], d_lats[i])
        px_arr[i] = px
        py_arr[i] = py
        dx_arr[i] = dx
        dy_arr[i] = dy
        
    print("       Finding nearest network nodes via KD-Tree...")
    _, p_indices = kd_tree.query(np.column_stack((px_arr, py_arr)))
    _, d_indices = kd_tree.query(np.column_stack((dx_arr, dy_arr)))
    
    passengers = []
    t_reqs = (df["tpep_pickup_datetime"] - t_zero).dt.total_seconds().values
    
    t0 = time.time()
    for i in range(len(df)):
        t_req = t_reqs[i]
        if t_req < 0 or t_req > HORIZON_S:
            continue
            
        orig_node = kd_nodes[p_indices[i]]
        dest_node = kd_nodes[d_indices[i]]
        
        # Approximate ideal travel time from Manhattan Euclidean distance
        dist_m = math.hypot(dx_arr[i] - px_arr[i], dy_arr[i] - py_arr[i])
        t_ideal = round(max(60.0, dist_m / 8.0), 1)  # ~8 m/s (~29 km/h) Manhattan traffic speed
        
        P_walk = random.uniform(0.1, 1.0)
        d_miles = -math.log(1.0 - P_walk) / BETA_DECAY
        l_max_p = round(min(d_miles * 1609.34 + WALK_BASELINE, L_MAX_CAP), 1)
        walk_speed = round(max(WALK_SPEED_MIN, random.gauss(WALK_SPEED_MEAN, WALK_SPEED_STD)), 2)
        
        pickup_dists = dijkstra_radius(orig_node, l_max_p, adj_walk, scc_nodes, max_nodes=10)
        dropoff_dists = dijkstra_radius(dest_node, l_max_p, adj_walk, scc_nodes, max_nodes=10)
        
        s_p_pickup = list(pickup_dists.keys()) if pickup_dists else [orig_node]
        s_p_dropoff = list(dropoff_dists.keys()) if dropoff_dists else [dest_node]
        
        pax_obj = {
            "id": f"p{i}",
            "group_id": i,
            "t_req": round(float(t_req), 1),
            "origin_node": orig_node,
            "dest_node": dest_node,
            "origin_xy": [round(node_coords[orig_node][0], 1), round(node_coords[orig_node][1], 1)],
            "dest_xy": [round(node_coords[dest_node][0], 1), round(node_coords[dest_node][1], 1)],
            "l_max": l_max_p,
            "l_ideal": 0.0,
            "W_max": 600.0,
            "walk_decay_P": round(P_walk, 3),
            "walk_speed": walk_speed,
            "S_p_pickup": s_p_pickup,
            "S_p_dropoff": s_p_dropoff,
            "pickup_walk_dists": pickup_dists,
            "dropoff_walk_dists": dropoff_dists,
            "T_ideal": t_ideal
        }
        passengers.append(pax_obj)
        
    t1 = time.time()
    print(f"       Processed {len(passengers):,} passengers in {t1 - t0:.2f}s!")
    
    # Generate 4,000 vehicles evenly distributed across SCC nodes
    print(f"\n[3/4] Generating {NUM_VEHICLES:,} initial vehicle fleet states...")
    scc_list = sorted(list(scc_nodes))
    vehicles = []
    for vid in range(NUM_VEHICLES):
        init_node = scc_list[vid % len(scc_list)]
        sx, sy = node_coords[init_node]
        nbrs = adj_drive.get(init_node, [])
        route_nodes = [init_node, nbrs[0][0]] if nbrs else [init_node]
        veh_obj = {
            "id": f"v{vid}",
            "label": f"veh_{vid}",
            "capacity": VEHICLE_CAPACITY,
            "delta_max": DELTA_MAX,
            "cost_per_km": 1.0,
            "speed_m_s": 8.33,
            "start_node": init_node,
            "start_xy": [round(sx, 1), round(sy, 1)],
            "base_route": route_nodes
        }
        vehicles.append(veh_obj)
        
    state = {
        "simulation_parameters": {
            "delta_t": DELTA_T,
            "horizon": HORIZON_S,
            "weights": {
                "alpha": 1.0,
                "beta": 0.001,
                "gamma": 1.0,
                "mu": 1.5,
                "lambda": 50.0
            }
        },
        "vehicles": vehicles,
        "passengers": passengers
    }
    
    print(f"\n[4/4] Writing state JSON to: {out_file}...")
    with open(out_file, "w") as f:
        json.dump(state, f)
    print(f"[SUCCESS] Saved {out_file} ({os.path.getsize(out_file)/1024/1024:.1f} MB)")
    return out_file

if __name__ == "__main__":
    net, node_coords, adj_walk, adj_drive, scc_nodes = build_graph(SUMO_NET_XML, LSCC_FILE)
    kd_nodes = list(node_coords.keys())
    kd_coords = np.array([node_coords[n] for n in kd_nodes])
    kd_tree = cKDTree(kd_coords)
    
    tuesday_csv = os.path.join(DATA_DIR, "filtered_trips_tuesday_100pct.csv")
    saturday_csv = os.path.join(DATA_DIR, "filtered_trips_saturday_100pct.csv")
    
    process_day_100pct("tuesday", tuesday_csv, net, node_coords, adj_walk, adj_drive, scc_nodes, kd_tree, kd_nodes)
    process_day_100pct("saturday", saturday_csv, net, node_coords, adj_walk, adj_drive, scc_nodes, kd_tree, kd_nodes)

