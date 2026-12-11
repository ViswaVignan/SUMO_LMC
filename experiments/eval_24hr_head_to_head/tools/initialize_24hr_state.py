#!/usr/bin/env python3
"""
initialize_24hr_state.py — Harmonized 24-Hour Simulation State Initializer
=========================================================================
Unifies state generation across 10%, 50%, and 100% scales (fixes BH-9):
  - Request unit: 1 original taxi trip = 1 ride request (no multi-passenger cloning).
  - Shared constants everywhere: L_MAX_CAP = 500.0 m, BETA_DECAY = 1.71,
    WALK_BASELINE = 150.0 m, WALK_SPEED_MEAN = 1.24 m/s, W_MAX = 600.0 s.
  - Strict LSCC-only node snapping within max_snap_distance_m (250.0 m).
  - Network shortest-path A* T_ideal (no Euclidean shortcut) + ideal_dist_m stored.
  - t_req anchored strictly to 00:00:00 midnight of each trip's date.
  - Supports streaming .jsonl format (for low-RAM large-scale runs) and legacy .json.
"""

import os
import sys
import csv
import math
import heapq
import json
import argparse
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    import sumolib
except Exception:
    sumolib = None

try:
    from scipy.spatial import cKDTree
    _HAS_SCIPY_KDTREE = True
except Exception:
    cKDTree = None
    _HAS_SCIPY_KDTREE = False

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../../.."))
DATA_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../data"))

DEFAULT_NET_XML = os.path.join(PROJECT_ROOT, "configs", "manhattan_clean.net.xml")
DEFAULT_LSCC_FILE = os.path.join(PROJECT_ROOT, "configs", "lscc_edges.json")

# Harmonized simulation parameters across ALL scales
HORIZON_S = 86400
DELTA_T = 30
DEFAULT_NUM_VEHICLES = 300
VEHICLE_CAPACITY = 4
DELTA_MAX = 1000.0
COST_PER_KM = 1.0
SPEED_M_S = 8.33

SIM_PARAMS = {
    "delta_t": DELTA_T,
    "horizon": HORIZON_S,
    "weights": {
        "alpha": 1.0,
        "beta": 0.001,
        "gamma": 1.0,
        "mu": 1.5,
        "lambda": 50.0,
    },
}

BETA_DECAY = 1.71
L_MAX_CAP = 500.0
WALK_BASELINE = 150.0
L_IDEAL = 0.0
W_MAX = 600.0
WALK_SPEED_MEAN = 1.24
WALK_SPEED_STD = 0.10
WALK_SPEED_MIN = 0.80
DEFAULT_MAX_STOP_NODES = 15
DEFAULT_MAX_SNAP_DISTANCE_M = 250.0


def compute_t_req_from_midnight(dt_str: str) -> float:
    """Computes elapsed seconds since 00:00:00 of the trip's calendar date."""
    clean = dt_str.strip()
    if "." in clean:
        clean = clean.split(".", 1)[0]
    dt = datetime.strptime(clean, "%Y-%m-%d %H:%M:%S")
    return float(dt.hour * 3600 + dt.minute * 60 + dt.second)


def dijkstra_radius(
    src: str,
    radius: float,
    adj: Dict[str, List[Tuple[str, float]]],
    scc_nodes: set,
    max_nodes: int = DEFAULT_MAX_STOP_NODES,
    cache: Optional[dict] = None,
    cache_cap_radius: float = L_MAX_CAP,
) -> Dict[str, float]:
    """
    Returns {node_id: walk_dist_m} for up to max_nodes nearest drivable SCC stops
    within radius (including src itself at 0.0 m if src in scc_nodes).
    If cache dict is supplied, caches the sorted list of stops up to max(radius, cache_cap_radius)
    per src node so arbitrary radii <= cache_cap_radius are exact without redundant scans.
    """
    if cache is not None and src in cache and radius <= cache_cap_radius:
        stops: Dict[str, float] = {}
        for nid, d_val in cache[src]:
            if d_val <= radius + 1e-6:
                stops[nid] = d_val
                if len(stops) >= max_nodes:
                    break
        return stops

    query_radius = max(float(radius), float(cache_cap_radius)) if cache is not None else float(radius)
    dist = {src: 0.0}
    heap = [(0.0, src)]
    ordered_stops: List[Tuple[str, float]] = []

    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, float("inf")):
            continue
        if d > query_radius:
            break

        if u in scc_nodes:
            ordered_stops.append((u, round(d, 1)))
            if cache is None and len(ordered_stops) >= max_nodes:
                break

        for v, w in adj.get(u, ()):
            nd = d + w
            if nd <= query_radius and nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))

    if cache is not None and len(cache) < 200_000 and radius <= cache_cap_radius:
        cache[src] = ordered_stops
        return dijkstra_radius(
            src, radius, adj, scc_nodes, max_nodes=max_nodes, cache=cache, cache_cap_radius=cache_cap_radius
        )

    out: Dict[str, float] = {}
    for nid, d_val in ordered_stops:
        if d_val <= float(radius) + 1e-6:
            out[nid] = d_val
            if len(out) >= max_nodes:
                break
    return out


def astar_distance(
    src: str,
    dst: str,
    adj: Dict[str, List[Tuple[str, float]]],
    coords: Dict[str, Tuple[float, float]],
    cache: Optional[Dict[Tuple[str, str], float]] = None,
    max_cache_size: int = 500_000,
) -> float:
    """Computes shortest drivable network distance via Euclidean-guided A*."""
    if src == dst:
        return 0.0
    key = (src, dst)
    if cache is not None and key in cache:
        return cache[key]

    gx, gy = coords[dst]
    g_score = {src: 0.0}
    sx, sy = coords[src]
    heap = [(math.hypot(sx - gx, sy - gy), 0.0, src)]

    while heap:
        _, g, u = heapq.heappop(heap)
        if g > g_score.get(u, float("inf")):
            continue
        if u == dst:
            if cache is not None and len(cache) < max_cache_size:
                cache[key] = g
            return g

        for v, w in adj.get(u, ()):
            ng = g + w
            if ng < g_score.get(v, float("inf")):
                g_score[v] = ng
                vx, vy = coords[v]
                heapq.heappush(heap, (ng + math.hypot(vx - gx, vy - gy), ng, v))

    return float("inf")


class _NearestNodeIndex:
    """Wrapper using scipy cKDTree when available, with exact NumPy fallback."""

    def __init__(self, node_ids: List[str], coords_arr: np.ndarray):
        self.node_ids = node_ids
        self.coords_arr = np.asarray(coords_arr, dtype=np.float64)
        self._tree = cKDTree(self.coords_arr) if _HAS_SCIPY_KDTREE else None

    def query(self, x: float, y: float) -> Tuple[float, str]:
        if self._tree is not None:
            dist, idx = self._tree.query([x, y], k=1)
            return float(dist), self.node_ids[int(idx)]
        dx = self.coords_arr[:, 0] - x
        dy = self.coords_arr[:, 1] - y
        d2 = dx * dx + dy * dy
        idx = int(np.argmin(d2))
        return float(math.sqrt(float(d2[idx]))), self.node_ids[idx]


def load_network_and_graphs(net_xml: str, lscc_file: str):
    if sumolib is None:
        raise ImportError("sumolib is required to load SUMO network geometry.")

    print(f"[1/4] Loading SUMO network from '{net_xml}'...")
    net = sumolib.net.readNet(net_xml)

    with open(lscc_file, "r", encoding="utf-8") as f:
        lscc_edges_set = set(json.load(f))
    print(f"       Loaded LSCC: {len(lscc_edges_set):,} edges.")

    node_coords = {node.getID(): node.getCoord() for node in net.getNodes()}
    adj_walk: Dict[str, List[Tuple[str, float]]] = {nid: [] for nid in node_coords}
    adj_drive: Dict[str, List[Tuple[str, float]]] = {nid: [] for nid in node_coords}
    scc_nodes = set()

    for edge in net.getEdges():
        eid = edge.getID()
        if eid.startswith(":"):
            continue
        from_id = edge.getFromNode().getID()
        to_id = edge.getToNode().getID()
        length = float(edge.getLength())

        if edge.allows("pedestrian") or edge.allows("passenger"):
            adj_walk[from_id].append((to_id, length))
            adj_walk[to_id].append((from_id, length))

        if edge.allows("passenger") and eid in lscc_edges_set:
            adj_drive[from_id].append((to_id, length))
            scc_nodes.add(from_id)
            scc_nodes.add(to_id)

    print(f"       SCC drivable nodes: {len(scc_nodes):,} / {len(node_coords):,} total nodes.")
    return net, node_coords, adj_walk, adj_drive, scc_nodes


def generate_fleet(
    num_vehicles: int,
    node_coords: Dict[str, Tuple[float, float]],
    scc_nodes: set,
    adj_drive: Dict[str, List[Tuple[str, float]]],
    seed: int = 42,
) -> List[dict]:
    print(f"\n[3/4] Generating {num_vehicles:,} vehicles uniformly across drivable grid cells...")
    valid_nodes = sorted(scc_nodes)
    min_x = min(node_coords[n][0] for n in valid_nodes)
    min_y = min(node_coords[n][1] for n in valid_nodes)

    cells: Dict[Tuple[int, int], List[str]] = {}
    for n in valid_nodes:
        cx = int((node_coords[n][0] - min_x) // 500.0)
        cy = int((node_coords[n][1] - min_y) // 500.0)
        cells.setdefault((cx, cy), []).append(n)

    active_cells = sorted(cells.keys())
    rng = np.random.default_rng(int(seed))
    vehicles = []

    for v_idx in range(num_vehicles):
        c_idx = int(rng.integers(0, len(active_cells)))
        start_cell = active_cells[c_idx]
        cell_nodes = cells[start_cell]
        start_node = cell_nodes[int(rng.integers(0, len(cell_nodes)))]

        nbrs = adj_drive.get(start_node, [])
        route_nodes = [start_node, nbrs[0][0]] if nbrs else [start_node]
        sx, sy = node_coords[start_node]
        vehicles.append({
            "id": f"v{v_idx}",
            "label": f"veh_{start_cell}",
            "capacity": VEHICLE_CAPACITY,
            "delta_max": DELTA_MAX,
            "cost_per_km": COST_PER_KM,
            "speed_m_s": SPEED_M_S,
            "start_node": start_node,
            "start_xy": [round(float(sx), 1), round(float(sy), 1)],
            "base_route": route_nodes,
        })

    return vehicles


def write_state_jsonl(
    out_path: str,
    simulation_parameters: dict,
    vehicles: List[dict],
    passengers: List[dict],
    seed: int = 42,
    l_max_cap: float = L_MAX_CAP,
) -> str:
    """
    Writes line-delimited state file:
      Line 1: {"record_type": "header", "version": "2.0", "simulation_parameters", "vehicles", "total_passengers", ...}
      Lines 2..N+1: passenger dicts strictly sorted ascending by t_req.
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    sorted_pax = sorted(passengers, key=lambda p: float(p["t_req"]))
    header = {
        "record_type": "header",
        "version": "2.0",
        "seed": int(seed),
        "l_max_cap": float(l_max_cap),
        "total_passengers": len(sorted_pax),
        "simulation_parameters": simulation_parameters,
        "vehicles": vehicles,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(header) + "\n")
        for pax in sorted_pax:
            f.write(json.dumps(pax) + "\n")
    return out_path


def write_state_json(out_path: str, simulation_parameters: dict, vehicles: List[dict], passengers: List[dict]) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    sorted_pax = sorted(passengers, key=lambda p: float(p["t_req"]))
    payload = {
        "simulation_parameters": simulation_parameters,
        "vehicles": vehicles,
        "passengers": sorted_pax,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return out_path


def process_day(
    csv_file: str,
    net,
    node_coords: Dict[str, Tuple[float, float]],
    adj_walk: Dict[str, List[Tuple[str, float]]],
    adj_drive: Dict[str, List[Tuple[str, float]]],
    scc_nodes: set,
    node_index: _NearestNodeIndex,
    seed: int = 42,
    max_stop_nodes: int = DEFAULT_MAX_STOP_NODES,
    max_snap_distance_m: float = DEFAULT_MAX_SNAP_DISTANCE_M,
) -> List[dict]:
    print(f"\n[2/4] Processing passengers from '{csv_file}' (L_MAX_CAP={L_MAX_CAP}m, max_snap={max_snap_distance_m}m)...")
    rng = np.random.default_rng(int(seed))
    walk_cache: dict = {}
    astar_cache: Dict[Tuple[str, str], float] = {}

    passengers: List[dict] = []
    skipped_snap = 0
    skipped_route = 0
    total_rows = 0

    with open(csv_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            total_rows += 1
            try:
                t_req = compute_t_req_from_midnight(row["tpep_pickup_datetime"])
                if t_req < 0.0 or t_req > HORIZON_S:
                    continue

                plon = float(row["pickup_longitude"])
                plat = float(row["pickup_latitude"])
                dlon = float(row["dropoff_longitude"])
                dlat = float(row["dropoff_latitude"])

                px, py = net.convertLonLat2XY(plon, plat)
                dx, dy = net.convertLonLat2XY(dlon, dlat)

                p_dist_snap, origin_node = node_index.query(px, py)
                d_dist_snap, dest_node = node_index.query(dx, dy)
                if p_dist_snap > max_snap_distance_m or d_dist_snap > max_snap_distance_m:
                    skipped_snap += 1
                    continue

                p_walk = float(rng.uniform(0.1, 0.9999))
                d_miles = -math.log(1.0 - p_walk) / BETA_DECAY
                l_max_p = round(min(d_miles * 1609.34 + WALK_BASELINE, L_MAX_CAP), 1)
                walk_speed = round(max(WALK_SPEED_MIN, float(rng.normal(WALK_SPEED_MEAN, WALK_SPEED_STD))), 2)

                pickup_dists = dijkstra_radius(
                    origin_node, l_max_p, adj_walk, scc_nodes, max_nodes=max_stop_nodes, cache=walk_cache
                )
                dropoff_dists = dijkstra_radius(
                    dest_node, l_max_p, adj_walk, scc_nodes, max_nodes=max_stop_nodes, cache=walk_cache
                )
                if not pickup_dists or not dropoff_dists:
                    skipped_route += 1
                    continue

                path_dist = astar_distance(origin_node, dest_node, adj_drive, node_coords, cache=astar_cache)
                if math.isinf(path_dist) or path_dist < 50.0:
                    skipped_route += 1
                    continue

                t_ideal = round(path_dist / SPEED_M_S, 1)
                req_id = int(row.get("request_id", idx) or idx)
                pid_num = len(passengers)
                passengers.append({
                    "id": f"p{pid_num}",
                    "request_id": req_id,
                    "group_id": req_id,
                    "t_req": round(t_req, 1),
                    "origin_node": origin_node,
                    "dest_node": dest_node,
                    "origin_xy": [round(float(node_coords[origin_node][0]), 1), round(float(node_coords[origin_node][1]), 1)],
                    "dest_xy": [round(float(node_coords[dest_node][0]), 1), round(float(node_coords[dest_node][1]), 1)],
                    "l_max": l_max_p,
                    "l_ideal": L_IDEAL,
                    "W_max": W_MAX,
                    "walk_decay_P": round(p_walk, 3),
                    "walk_speed": walk_speed,
                    "S_p_pickup": list(pickup_dists.keys()),
                    "S_p_dropoff": list(dropoff_dists.keys()),
                    "pickup_walk_dists": pickup_dists,
                    "dropoff_walk_dists": dropoff_dists,
                    "T_ideal": t_ideal,
                    "ideal_dist_m": round(float(path_dist), 1),
                })

                if pid_num > 0 and pid_num % 25_000 == 0:
                    print(f"       Mapped {pid_num:,} / {total_rows:,} requests...")
            except (KeyError, TypeError, ValueError):
                continue

    passengers.sort(key=lambda p: (float(p["t_req"]), p["id"]))
    print(
        f"       Mapped {len(passengers):,} valid requests from {total_rows:,} rows "
        f"(skipped_snap={skipped_snap:,}, skipped_route={skipped_route:,})."
    )
    return passengers


def initialize_single_day_state(
    input_csv: str,
    output_path: str,
    net_xml: str = DEFAULT_NET_XML,
    lscc_edges: str = DEFAULT_LSCC_FILE,
    num_vehicles: int = DEFAULT_NUM_VEHICLES,
    seed: int = 42,
    out_format: str = "jsonl",
    max_stop_nodes: int = DEFAULT_MAX_STOP_NODES,
    max_snap_distance_m: float = DEFAULT_MAX_SNAP_DISTANCE_M,
) -> List[str]:
    net, node_coords, adj_walk, adj_drive, scc_nodes = load_network_and_graphs(net_xml, lscc_edges)
    kd_nodes = sorted(scc_nodes)
    kd_coords = np.array([node_coords[n] for n in kd_nodes], dtype=np.float64)
    node_index = _NearestNodeIndex(kd_nodes, kd_coords)

    vehicles = generate_fleet(num_vehicles, node_coords, scc_nodes, adj_drive, seed=seed)
    passengers = process_day(
        csv_file=input_csv,
        net=net,
        node_coords=node_coords,
        adj_walk=adj_walk,
        adj_drive=adj_drive,
        scc_nodes=scc_nodes,
        node_index=node_index,
        seed=seed,
        max_stop_nodes=max_stop_nodes,
        max_snap_distance_m=max_snap_distance_m,
    )

    stem, _ = os.path.splitext(output_path)
    written = []
    if out_format in ("jsonl", "both"):
        p_jsonl = output_path if output_path.endswith(".jsonl") else f"{stem}.jsonl"
        write_state_jsonl(p_jsonl, SIM_PARAMS, vehicles, passengers, seed=seed, l_max_cap=L_MAX_CAP)
        written.append(p_jsonl)
        print(f"[4/4] Saved streaming state -> {p_jsonl} ({os.path.getsize(p_jsonl) / (1024**2):.1f} MB)")
    if out_format in ("json", "both"):
        p_json = output_path if output_path.endswith(".json") else f"{stem}.json"
        write_state_json(p_json, SIM_PARAMS, vehicles, passengers)
        written.append(p_json)
        print(f"[4/4] Saved JSON state      -> {p_json} ({os.path.getsize(p_json) / (1024**2):.1f} MB)")
    return written


def main():
    parser = argparse.ArgumentParser(description="Harmonized 24-Hour Simulation State Initializer")
    parser.add_argument("--input-csv", type=str, default=None, help="Single input trip CSV (runs Tues+Sat defaults if omitted)")
    parser.add_argument("--output-path", type=str, default=None, help="Output state path (.jsonl/.json)")
    parser.add_argument("--net-xml", type=str, default=DEFAULT_NET_XML)
    parser.add_argument("--lscc-edges", type=str, default=DEFAULT_LSCC_FILE)
    parser.add_argument("--num-vehicles", type=int, default=DEFAULT_NUM_VEHICLES)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--format", dest="out_format", default="jsonl", choices=["jsonl", "json", "both"])
    parser.add_argument("--max-stop-nodes", type=int, default=DEFAULT_MAX_STOP_NODES)
    parser.add_argument("--max-snap-distance-m", type=float, default=DEFAULT_MAX_SNAP_DISTANCE_M)
    args = parser.parse_args()

    if args.input_csv:
        out_p = args.output_path or os.path.join(DATA_DIR, "simulation_state.jsonl")
        initialize_single_day_state(
            input_csv=args.input_csv,
            output_path=out_p,
            net_xml=args.net_xml,
            lscc_edges=args.lscc_edges,
            num_vehicles=args.num_vehicles,
            seed=args.seed,
            out_format=args.out_format,
            max_stop_nodes=args.max_stop_nodes,
            max_snap_distance_m=args.max_snap_distance_m,
        )
        return

    # Default Tuesday + Saturday pair
    net, node_coords, adj_walk, adj_drive, scc_nodes = load_network_and_graphs(args.net_xml, args.lscc_edges)
    kd_nodes = sorted(scc_nodes)
    node_index = _NearestNodeIndex(kd_nodes, np.array([node_coords[n] for n in kd_nodes], dtype=np.float64))
    vehicles = generate_fleet(args.num_vehicles, node_coords, scc_nodes, adj_drive, seed=args.seed)

    for day_key, date_str in (("tuesday", "2016-02-09"), ("saturday", "2016-02-13")):
        csv_p = os.path.join(DATA_DIR, f"filtered_trips_{day_key}_{date_str}.csv")
        if not os.path.exists(csv_p):
            print(f"[SKIP] Missing default CSV: {csv_p}")
            continue
        pax = process_day(
            csv_file=csv_p,
            net=net,
            node_coords=node_coords,
            adj_walk=adj_walk,
            adj_drive=adj_drive,
            scc_nodes=scc_nodes,
            node_index=node_index,
            seed=args.seed,
            max_stop_nodes=args.max_stop_nodes,
            max_snap_distance_m=args.max_snap_distance_m,
        )
        base_out = os.path.join(DATA_DIR, f"simulation_state_{day_key}")
        if args.out_format in ("jsonl", "both"):
            write_state_jsonl(f"{base_out}.jsonl", SIM_PARAMS, vehicles, pax, seed=args.seed, l_max_cap=L_MAX_CAP)
        if args.out_format in ("json", "both"):
            write_state_json(f"{base_out}.json", SIM_PARAMS, vehicles, pax)


if __name__ == "__main__":
    main()
