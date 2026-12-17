"""
corridor_geometry.py - Map-Generic Corridor Geometry, Station Sampling, Layer-2 Transfer
Overlay Construction, Strict Forward-Progression Reachability, and Demand-Index Alignment.

Single source of truth shared across dataset extraction, beam search, offline baselines,
transfer routing, and simulation triage. Pure Python + NumPy (no hard torch/sumolib
dependency at import time) with zero hardcoded city coordinates or edge IDs.
"""

import json
import math
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

try:
    import torch
except Exception:
    torch = None

try:
    from matplotlib.path import Path as MplPath
    _HAS_MPL_PATH = True
except Exception:
    MplPath = None
    _HAS_MPL_PATH = False


DEFAULT_CATCHMENT_RADIUS_M = 500.0
DEFAULT_STATION_SPACING_M = 250.0
DEFAULT_MAX_TRANSFER_WALK_M = 400.0
DEFAULT_WALK_SPEED_MPS = 1.24
DEFAULT_MAX_CIRCUITY_RATIO = 1.8


def load_boundary_config(boundary_json_path: str) -> dict:
    """
    Loads a boundary polygon JSON file and computes its bounding box.

    Returns a dictionary containing:
      - name
      - crs
      - max_snap_distance_m
      - polygon_lon_lat: List[[lon, lat], ...]
      - bbox: (min_lon, max_lon, min_lat, max_lat)
    """
    with open(boundary_json_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    poly = cfg.get("polygon_lon_lat", [])
    if len(poly) < 3:
        raise ValueError(f"Boundary polygon in {boundary_json_path} must contain at least 3 vertices.")

    lons = [float(p[0]) for p in poly]
    lats = [float(p[1]) for p in poly]
    bbox = (min(lons), max(lons), min(lats), max(lats))

    return {
        "name": cfg.get("name", "custom"),
        "crs": cfg.get("crs", "WGS84"),
        "max_snap_distance_m": float(cfg.get("max_snap_distance_m", 250.0)),
        "polygon_lon_lat": [[float(p[0]), float(p[1])] for p in poly],
        "bbox": bbox,
    }


def _ray_cast_points_in_polygon(lons: np.ndarray, lats: np.ndarray, polygon_lon_lat: Sequence[Sequence[float]]) -> np.ndarray:
    """Exact vectorized ray-casting point-in-polygon test in pure NumPy."""
    px = np.asarray(lons, dtype=np.float64)
    py = np.asarray(lats, dtype=np.float64)
    poly = np.asarray(polygon_lon_lat, dtype=np.float64)
    if poly.shape[0] < 3:
        return np.zeros(px.shape, dtype=bool)

    inside = np.zeros(px.shape, dtype=bool)
    n_verts = poly.shape[0]
    j = n_verts - 1
    for i in range(n_verts):
        xi, yi = poly[i, 0], poly[i, 1]
        xj, yj = poly[j, 0], poly[j, 1]
        cond_y = (yi > py) != (yj > py)
        denom = (yj - yi) if abs(yj - yi) > 1e-15 else (1e-15 if (yj - yi) >= 0 else -1e-15)
        x_intersect = (xj - xi) * (py - yi) / denom + xi
        cross = cond_y & (px < x_intersect)
        inside ^= cross
        j = i
    return inside


def points_in_polygon(
    lons: Sequence[float],
    lats: Sequence[float],
    polygon_lon_lat: Sequence[Sequence[float]],
) -> np.ndarray:
    """Vectorized containment test returning a boolean NumPy array."""
    lons_arr = np.asarray(lons, dtype=np.float64)
    lats_arr = np.asarray(lats, dtype=np.float64)
    if lons_arr.size == 0:
        return np.zeros(0, dtype=bool)

    if _HAS_MPL_PATH:
        coords = np.column_stack((lons_arr, lats_arr))
        return np.asarray(MplPath(polygon_lon_lat).contains_points(coords), dtype=bool)
    return _ray_cast_points_in_polygon(lons_arr, lats_arr, polygon_lon_lat)


def point_in_polygon_scalar(
    lon: float,
    lat: float,
    polygon_lon_lat: Sequence[Sequence[float]],
    bbox: Optional[Tuple[float, float, float, float]] = None,
) -> bool:
    """Fast scalar containment test with optional bounding-box early rejection."""
    if bbox is not None:
        min_lon, max_lon, min_lat, max_lat = bbox
        if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
            return False

    n = len(polygon_lon_lat)
    if n < 3:
        return False

    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon_lon_lat[i][0], polygon_lon_lat[i][1]
        xj, yj = polygon_lon_lat[j][0], polygon_lon_lat[j][1]
        if (yi > lat) != (yj > lat):
            denom = yj - yi
            if abs(denom) < 1e-15:
                denom = 1e-15 if denom >= 0 else -1e-15
            x_intersect = (xj - xi) * (lat - yi) / denom + xi
            if lon < x_intersect:
                inside = not inside
        j = i
    return inside


def compute_polyline_midpoint(shape: Sequence[Sequence[float]]) -> Optional[Tuple[float, float]]:
    """
    Computes the true 50% arc-length midpoint of a polyline shape.
    Fixes the shape[len(shape)//2] bug that returned an endpoint on 2-point edges.
    """
    if not shape:
        return None
    if len(shape) == 1:
        return (float(shape[0][0]), float(shape[0][1]))

    seg_lengths = []
    total_len = 0.0
    for idx in range(len(shape) - 1):
        x0, y0 = float(shape[idx][0]), float(shape[idx][1])
        x1, y1 = float(shape[idx + 1][0]), float(shape[idx + 1][1])
        seg_len = math.hypot(x1 - x0, y1 - y0)
        seg_lengths.append(seg_len)
        total_len += seg_len

    if total_len <= 1e-9:
        mid_i = len(shape) // 2
        return (float(shape[mid_i][0]), float(shape[mid_i][1]))

    target = 0.5 * total_len
    accum = 0.0
    for idx, seg_len in enumerate(seg_lengths):
        if accum + seg_len >= target and seg_len > 1e-9:
            ratio = (target - accum) / seg_len
            x0, y0 = float(shape[idx][0]), float(shape[idx][1])
            x1, y1 = float(shape[idx + 1][0]), float(shape[idx + 1][1])
            return (x0 + ratio * (x1 - x0), y0 + ratio * (y1 - y0))
        accum += seg_len

    return (float(shape[-1][0]), float(shape[-1][1]))


def extract_edge_geometry_from_net(net) -> Tuple[Dict[str, float], Dict[str, List[Tuple[float, float]]], Dict[str, Tuple[float, float]]]:
    """Extracts edge_lengths, edge_shapes, and true arc-length midpoints from a sumolib Net."""
    edge_lengths: Dict[str, float] = {}
    edge_shapes: Dict[str, List[Tuple[float, float]]] = {}
    edge_midpoints: Dict[str, Tuple[float, float]] = {}

    for edge in net.getEdges():
        eid = edge.getID()
        shape = edge.getShape()
        edge_lengths[eid] = float(edge.getLength())
        if shape:
            edge_shapes[eid] = [(float(pt[0]), float(pt[1])) for pt in shape]
            mid = compute_polyline_midpoint(shape)
            if mid is not None:
                edge_midpoints[eid] = mid

    return edge_lengths, edge_shapes, edge_midpoints


def sample_corridor_stations(
    corridor: Sequence[str],
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    spacing_m: float = DEFAULT_STATION_SPACING_M,
) -> List[dict]:
    """
    Samples ordered virtual stops along a corridor at uniform arc-length spacing (~250 m),
    always including the entry edge (station 0) and final terminus edge.
    """
    valid_edges: List[Tuple[int, str, float, Tuple[float, float]]] = []
    for edge_pos, eid in enumerate(corridor):
        if eid in edge_midpoints:
            length_m = float(edge_lengths.get(eid, 0.0))
            valid_edges.append((edge_pos, eid, length_m, edge_midpoints[eid]))

    if not valid_edges:
        return []

    stations: List[dict] = []
    cum_dist_m = 0.0
    since_last = 0.0
    last_emitted_edge_pos = -1

    for idx, (edge_pos, eid, length_m, (x, y)) in enumerate(valid_edges):
        if idx == 0:
            stations.append({
                "station_idx": len(stations),
                "edge_id": eid,
                "edge_pos": edge_pos,
                "x": float(x),
                "y": float(y),
                "cum_dist_m": 0.0,
            })
            last_emitted_edge_pos = edge_pos
            cum_dist_m += length_m
            continue

        cum_dist_m += length_m
        since_last += length_m
        if since_last >= spacing_m:
            stations.append({
                "station_idx": len(stations),
                "edge_id": eid,
                "edge_pos": edge_pos,
                "x": float(x),
                "y": float(y),
                "cum_dist_m": round(cum_dist_m, 2),
            })
            since_last = 0.0
            last_emitted_edge_pos = edge_pos

    # Always emit final terminus edge if not yet emitted
    final_edge_pos, final_eid, _, (fx, fy) = valid_edges[-1]
    if last_emitted_edge_pos != final_edge_pos:
        stations.append({
            "station_idx": len(stations),
            "edge_id": final_eid,
            "edge_pos": final_edge_pos,
            "x": float(fx),
            "y": float(fy),
            "cum_dist_m": round(cum_dist_m, 2),
        })

    return stations


def _stations_to_xy(stations: Sequence[dict]) -> np.ndarray:
    if not stations:
        return np.empty((0, 2), dtype=np.float32)
    return np.array([[s["x"], s["y"]] for s in stations], dtype=np.float32)


def evaluate_direct_coverage_mask(
    stations: Sequence[dict],
    orig_xy: np.ndarray,
    dest_xy: np.ndarray,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Vectorized 1-hop direct coverage check over ordered stations.
    Returns (covered_mask, earliest_board, latest_alight) where:
      - covered_mask[n] is True iff earliest_board[n] < latest_alight[n].
      - earliest_board[n] == len(stations) if unboardable.
      - latest_alight[n] == -1 if unalightable.
    """
    n_trips = len(orig_xy)
    k_stations = len(stations)
    if n_trips == 0 or k_stations < 2:
        return (
            np.zeros(n_trips, dtype=bool),
            np.full(n_trips, k_stations, dtype=np.int32),
            np.full(n_trips, -1, dtype=np.int32),
        )

    stn_xy = _stations_to_xy(stations)
    orig_arr = np.asarray(orig_xy, dtype=np.float32)
    dest_arr = np.asarray(dest_xy, dtype=np.float32)
    catchment_sq = float(catchment_radius_m) ** 2

    dx_o = orig_arr[:, 0:1] - stn_xy[:, 0][None, :]
    dy_o = orig_arr[:, 1:2] - stn_xy[:, 1][None, :]
    can_board = (dx_o * dx_o + dy_o * dy_o) <= catchment_sq

    dx_d = dest_arr[:, 0:1] - stn_xy[:, 0][None, :]
    dy_d = dest_arr[:, 1:2] - stn_xy[:, 1][None, :]
    can_alight = (dx_d * dx_d + dy_d * dy_d) <= catchment_sq

    has_board = can_board.any(axis=1)
    earliest_board = np.where(has_board, np.argmax(can_board, axis=1), k_stations).astype(np.int32)

    has_alight = can_alight.any(axis=1)
    latest_alight = np.where(has_alight, k_stations - 1 - np.argmax(can_alight[:, ::-1], axis=1), -1).astype(np.int32)

    covered_mask = earliest_board < latest_alight
    return covered_mask, earliest_board, latest_alight


def get_direct_coverage_indices(
    stations: Sequence[dict],
    orig_xy: np.ndarray,
    dest_xy: np.ndarray,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
) -> Set[int]:
    """Convenience wrapper returning covered trip indices as a Python set."""
    mask, _, _ = evaluate_direct_coverage_mask(stations, orig_xy, dest_xy, catchment_radius_m)
    return set(np.where(mask)[0].tolist())


def build_station_indexed_transfer_overlay(
    corridors: Sequence[Sequence[str]],
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    max_walk_distance_m: float = DEFAULT_MAX_TRANSFER_WALK_M,
    walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
    station_spacing_m: float = DEFAULT_STATION_SPACING_M,
    max_hubs_per_pair: int = 4,
    hub_suppression_stations: int = 2,
) -> dict:
    """
    Map-generic Layer-2 station-indexed transfer overlay builder.

    For every corridor pair (i, j) with i != j:
      - Restricts egress on i to u_xfer > 0 (upstream boarding stops exist)
      - Restricts access on j to v_xfer < K_j - 1 (downstream alighting stops exist)
      - Extracts up to max_hubs_per_pair separated local-minimum transfer hubs within
        max_walk_distance_m, preserving full station index and cumulative distance metadata.
    """
    nodes_meta: List[dict] = []
    all_stations: List[List[dict]] = []

    for trunk_id, corridor in enumerate(corridors):
        stations = sample_corridor_stations(
            corridor, edge_lengths, edge_midpoints, spacing_m=station_spacing_m
        )
        all_stations.append(stations)
        length_km = sum(float(edge_lengths.get(eid, 0.0)) for eid in corridor) / 1000.0
        nodes_meta.append({
            "trunk_id": trunk_id,
            "first_edge": corridor[0] if corridor else "",
            "last_edge": corridor[-1] if corridor else "",
            "length_km": round(length_km, 2),
            "num_edges": len(corridor),
            "num_stations": len(stations),
            "stations": stations,
        })

    transfer_edges: List[dict] = []
    num_corridors = len(corridors)
    eff_walk_speed = max(float(walk_speed_mps), 0.1)

    for i in range(num_corridors):
        stns_i = all_stations[i]
        if len(stns_i) < 2:
            continue
        egress_stns = stns_i[1:]  # u_xfer > 0
        egress_xy = _stations_to_xy(egress_stns)

        for j in range(num_corridors):
            if i == j:
                continue
            stns_j = all_stations[j]
            if len(stns_j) < 2:
                continue
            access_stns = stns_j[:-1]  # v_xfer < K_j - 1
            access_xy = _stations_to_xy(access_stns)

            diff = egress_xy[:, None, :] - access_xy[None, :, :]
            dists = np.hypot(diff[:, :, 0], diff[:, :, 1]).astype(np.float64)

            for _ in range(max_hubs_per_pair):
                flat_min = int(np.argmin(dists))
                ui, vj = np.unravel_index(flat_min, dists.shape)
                min_dist = float(dists[ui, vj])
                if not math.isfinite(min_dist) or min_dist > max_walk_distance_m:
                    break

                stn_u = egress_stns[ui]
                stn_v = access_stns[vj]
                transfer_edges.append({
                    "from_trunk": i,
                    "to_trunk": j,
                    "from_station_idx": int(stn_u["station_idx"]),
                    "to_station_idx": int(stn_v["station_idx"]),
                    "from_edge": stn_u["edge_id"],
                    "to_edge": stn_v["edge_id"],
                    "from_xy": [round(float(stn_u["x"]), 2), round(float(stn_u["y"]), 2)],
                    "to_xy": [round(float(stn_v["x"]), 2), round(float(stn_v["y"]), 2)],
                    "from_cum_dist_m": float(stn_u["cum_dist_m"]),
                    "to_cum_dist_m": float(stn_v["cum_dist_m"]),
                    "walk_distance_m": round(min_dist, 1),
                    "walk_time_s": round(min_dist / eff_walk_speed, 1),
                })

                # Non-maximum suppression around selected local minimum
                u_lo = max(0, ui - hub_suppression_stations)
                u_hi = min(dists.shape[0], ui + hub_suppression_stations + 1)
                v_lo = max(0, vj - hub_suppression_stations)
                v_hi = min(dists.shape[1], vj + hub_suppression_stations + 1)
                dists[u_lo:u_hi, v_lo:v_hi] = np.inf

    return {
        "version": "2.0",
        "station_spacing_m": float(station_spacing_m),
        "max_walk_distance_m": float(max_walk_distance_m),
        "walk_speed_mps": float(eff_walk_speed),
        "num_nodes": len(nodes_meta),
        "num_corridors": len(nodes_meta),
        "num_transfer_links": len(transfer_edges),
        "nodes": nodes_meta,
        "transfer_edges": transfer_edges,
    }


def evaluate_bin_reachability(
    corridors: Sequence[Sequence[str]],
    overlay_bin: Optional[dict],
    orig_xy: np.ndarray,
    dest_xy: np.ndarray,
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
    max_circuity_ratio: float = DEFAULT_MAX_CIRCUITY_RATIO,
    road_circuity_factor: float = 1.25,
) -> dict:
    """
    Evaluates strict 1-hop direct coverage and strict 2-hop transfer reachability:
      - 1-hop direct: earliest_board < latest_alight on corridor i
      - 2-hop transfer: exists hub (i, u_xfer) -> (j, v_xfer) such that:
          * earliest_board < u_xfer (forward progression on Leg 1)
          * v_xfer < latest_alight (forward progression on Leg 2)
          * (d_leg1 + d_leg2 + walk_m) <= max_circuity_ratio * max(d_direct * road_circuity_factor, 500)
    """
    orig_arr = np.asarray(orig_xy, dtype=np.float32)
    dest_arr = np.asarray(dest_xy, dtype=np.float32)
    n_trips = len(orig_arr)
    if n_trips == 0 or not corridors:
        return {
            "total_trips": n_trips,
            "direct_trips": 0,
            "transfer_trips": 0,
            "fallback_trips": n_trips,
            "direct_cov_pct": 0.0,
            "transfer_boost_pct": 0.0,
            "total_reach_pct": 0.0,
        }

    # Resolve per-trunk stations (preferring overlay stations if length matches)
    overlay_nodes = (overlay_bin or {}).get("nodes", [])
    trunk_stations: List[List[dict]] = []
    for t_idx, corr in enumerate(corridors):
        if t_idx < len(overlay_nodes) and overlay_nodes[t_idx].get("stations"):
            trunk_stations.append(overlay_nodes[t_idx]["stations"])
        else:
            trunk_stations.append(sample_corridor_stations(corr, edge_lengths, edge_midpoints))

    catchment_sq = float(catchment_radius_m) ** 2
    trip_direct_covered = np.zeros(n_trips, dtype=bool)
    can_board_list: List[np.ndarray] = []
    can_alight_list: List[np.ndarray] = []
    earliest_board_list: List[np.ndarray] = []
    latest_alight_list: List[np.ndarray] = []
    cum_dists_list: List[np.ndarray] = []
    d2_orig_list: List[np.ndarray] = []
    d2_dest_list: List[np.ndarray] = []

    for stns in trunk_stations:
        k_stns = len(stns)
        if k_stns < 2:
            empty_bool = np.zeros((n_trips, k_stns), dtype=bool)
            can_board_list.append(empty_bool)
            can_alight_list.append(empty_bool)
            earliest_board_list.append(np.full(n_trips, k_stns, dtype=np.int32))
            latest_alight_list.append(np.full(n_trips, -1, dtype=np.int32))
            cum_dists_list.append(np.array([float(s["cum_dist_m"]) for s in stns], dtype=np.float64))
            d2_orig_list.append(np.full((n_trips, k_stns), np.inf, dtype=np.float32))
            d2_dest_list.append(np.full((n_trips, k_stns), np.inf, dtype=np.float32))
            continue

        stn_xy = _stations_to_xy(stns)
        dx_o = orig_arr[:, 0:1] - stn_xy[:, 0][None, :]
        dy_o = orig_arr[:, 1:2] - stn_xy[:, 1][None, :]
        d2_o = dx_o * dx_o + dy_o * dy_o
        cb = d2_o <= catchment_sq

        dx_d = dest_arr[:, 0:1] - stn_xy[:, 0][None, :]
        dy_d = dest_arr[:, 1:2] - stn_xy[:, 1][None, :]
        d2_d = dx_d * dx_d + dy_d * dy_d
        ca = d2_d <= catchment_sq

        eb = np.where(cb.any(axis=1), np.argmax(cb, axis=1), k_stns).astype(np.int32)
        la = np.where(ca.any(axis=1), k_stns - 1 - np.argmax(ca[:, ::-1], axis=1), -1).astype(np.int32)
        trip_direct_covered |= (eb < la)

        can_board_list.append(cb)
        can_alight_list.append(ca)
        earliest_board_list.append(eb)
        latest_alight_list.append(la)
        cum_dists_list.append(np.array([float(s["cum_dist_m"]) for s in stns], dtype=np.float64))
        d2_orig_list.append(d2_o)
        d2_dest_list.append(d2_d)

    direct_trips = int(np.count_nonzero(trip_direct_covered))

    # Evaluate 2-hop transfers strictly on trips not covered by 1-hop
    trip_transfer_covered = np.zeros(n_trips, dtype=bool)
    transfer_edges = (overlay_bin or {}).get("transfer_edges", [])
    uncovered_indices = np.where(~trip_direct_covered)[0]

    if transfer_edges and len(uncovered_indices) > 0:
        direct_euclid = np.hypot(
            dest_arr[:, 0].astype(np.float64) - orig_arr[:, 0].astype(np.float64),
            dest_arr[:, 1].astype(np.float64) - orig_arr[:, 1].astype(np.float64),
        )
        max_allowed_dist = max_circuity_ratio * np.maximum(direct_euclid * road_circuity_factor, 500.0)

        for hub in transfer_edges:
            t_i = int(hub["from_trunk"])
            t_j = int(hub["to_trunk"])
            if t_i == t_j or t_i >= len(trunk_stations) or t_j >= len(trunk_stations):
                continue

            u_xfer = int(hub.get("from_station_idx", 0))
            v_xfer = int(hub.get("to_station_idx", len(trunk_stations[t_j])))
            if u_xfer <= 0 or u_xfer >= len(trunk_stations[t_i]):
                continue
            if v_xfer < 0 or v_xfer >= len(trunk_stations[t_j]) - 1:
                continue

            walk_m = float(hub.get("walk_distance_m", 0.0))

            # Filter uncovered trips satisfying strict Leg-1 & Leg-2 forward progression
            eb_i = earliest_board_list[t_i]
            la_j = latest_alight_list[t_j]
            cand_mask = (~trip_direct_covered) & (~trip_transfer_covered) & (eb_i < u_xfer) & (la_j > v_xfer)
            cand_trips = np.where(cand_mask)[0]
            if len(cand_trips) == 0:
                continue

            cb_i = can_board_list[t_i]
            ca_j = can_alight_list[t_j]
            d2_o_i = d2_orig_list[t_i]
            d2_d_j = d2_dest_list[t_j]
            cum_i = cum_dists_list[t_i]
            cum_j = cum_dists_list[t_j]

            for n_idx in cand_trips:
                # Choose boardable station < u_xfer closest to origin
                valid_b = np.where(cb_i[n_idx, :u_xfer])[0]
                if valid_b.size == 0:
                    continue
                u_board = int(valid_b[np.argmin(d2_o_i[n_idx, valid_b])])

                # Choose alightable station > v_xfer closest to destination
                valid_a_rel = np.where(ca_j[n_idx, v_xfer + 1:])[0]
                if valid_a_rel.size == 0:
                    continue
                valid_a = valid_a_rel + (v_xfer + 1)
                v_alight = int(valid_a[np.argmin(d2_d_j[n_idx, valid_a])])

                d_leg1 = max(0.0, float(cum_i[u_xfer] - cum_i[u_board]))
                d_leg2 = max(0.0, float(cum_j[v_alight] - cum_j[v_xfer]))
                total_travel_m = d_leg1 + d_leg2 + walk_m
                if total_travel_m <= max_allowed_dist[n_idx]:
                    trip_transfer_covered[n_idx] = True

    transfer_trips = int(np.count_nonzero(trip_transfer_covered))
    total_reached = direct_trips + transfer_trips
    fallback_trips = n_trips - total_reached

    return {
        "total_trips": n_trips,
        "direct_trips": direct_trips,
        "transfer_trips": transfer_trips,
        "fallback_trips": fallback_trips,
        "direct_cov_pct": direct_trips / n_trips * 100.0,
        "transfer_boost_pct": transfer_trips / n_trips * 100.0,
        "total_reach_pct": total_reached / n_trips * 100.0,
    }


def _extract_xy_arrays(trips_list: Sequence[dict]) -> Tuple[np.ndarray, np.ndarray]:
    orig_list = []
    dest_list = []
    for item in trips_list:
        if isinstance(item, dict) and item.get("origin_xy") is not None and item.get("dest_xy") is not None:
            orig_list.append(item["origin_xy"])
            dest_list.append(item["dest_xy"])
    if not orig_list:
        return np.empty((0, 2), dtype=np.float32), np.empty((0, 2), dtype=np.float32)
    return np.array(orig_list, dtype=np.float32), np.array(dest_list, dtype=np.float32)


def _compute_spatial_alignment_score(
    corridor_a: Sequence[str],
    stations_a_xy: np.ndarray,
    corridor_b: Sequence[str],
    stations_b_xy: np.ndarray,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
) -> float:
    """Blended edge Jaccard + bi-directional station catchment overlap in [0, 1]."""
    set_a = set(corridor_a)
    set_b = set(corridor_b)
    union = len(set_a | set_b)
    edge_jaccard = (len(set_a & set_b) / union) if union > 0 else 0.0

    if len(stations_a_xy) == 0 or len(stations_b_xy) == 0:
        station_overlap = 0.0
    else:
        diff = stations_a_xy[:, None, :] - stations_b_xy[None, :, :]
        dists = np.hypot(diff[:, :, 0], diff[:, :, 1])
        a_in_b = float(np.mean(np.min(dists, axis=1) <= catchment_radius_m))
        b_in_a = float(np.mean(np.min(dists, axis=0) <= catchment_radius_m))
        station_overlap = 0.5 * (a_in_b + b_in_a)

    return 0.5 * edge_jaccard + 0.5 * station_overlap


def compute_corridor_demand_metadata(
    routes_by_bin: Dict[str, List[List[str]]],
    trips_by_bin: Dict[str, List[dict]],
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    raw_bin_counts: Optional[Dict[str, int]] = None,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
    station_spacing_m: float = DEFAULT_STATION_SPACING_M,
) -> dict:
    """
    Computes spatially matched historical demand index metadata across all 48 bins
    for unified Omega_k(t) equilibrium balancing (eliminates raw list-index mismatch).
    """
    bin_stations: Dict[int, List[Tuple[List[dict], np.ndarray]]] = {}
    bin_xy: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    bin_scale: Dict[int, float] = {}
    bin_expected_demands: Dict[int, List[float]] = {}
    bin_cov_rates: Dict[int, List[float]] = {}
    bin_next_direct_demands: Dict[int, List[float]] = {}

    for b in range(48):
        b_str = str(b)
        trips = trips_by_bin.get(b_str, [])
        orig_xy, dest_xy = _extract_xy_arrays(trips)
        bin_xy[b] = (orig_xy, dest_xy)
        n_sampled = len(orig_xy)
        raw_cnt = 0
        if raw_bin_counts is not None:
            raw_cnt = int(raw_bin_counts.get(b_str, raw_bin_counts.get(b, 0)))
        bin_scale[b] = float(raw_cnt if raw_cnt > 0 else n_sampled)

        corrs = routes_by_bin.get(b_str, [])
        st_list = []
        for corr in corrs:
            stns = sample_corridor_stations(corr, edge_lengths, edge_midpoints, spacing_m=station_spacing_m)
            st_list.append((stns, _stations_to_xy(stns)))
        bin_stations[b] = st_list

    # Pass 1: Compute bin b expected demand & direct next-bin demand for every corridor
    for b in range(48):
        b_str = str(b)
        next_b = (b + 1) % 48
        orig_b, dest_b = bin_xy[b]
        orig_n, dest_n = bin_xy[next_b]
        n_b = max(1, len(orig_b))
        n_n = max(1, len(orig_n))

        exp_demands = []
        cov_rates = []
        next_direct_demands = []

        for stns, _ in bin_stations[b]:
            if len(orig_b) > 0 and len(stns) >= 2:
                mask_b, _, _ = evaluate_direct_coverage_mask(stns, orig_b, dest_b, catchment_radius_m)
                rate_b = float(np.count_nonzero(mask_b)) / n_b
            else:
                rate_b = 0.0

            if len(orig_n) > 0 and len(stns) >= 2:
                mask_n, _, _ = evaluate_direct_coverage_mask(stns, orig_n, dest_n, catchment_radius_m)
                rate_n = float(np.count_nonzero(mask_n)) / n_n
            else:
                rate_n = 0.0

            cov_rates.append(rate_b)
            exp_demands.append(rate_b * bin_scale[b])
            next_direct_demands.append(rate_n * bin_scale[next_b])

        bin_cov_rates[b] = cov_rates
        bin_expected_demands[b] = exp_demands
        bin_next_direct_demands[b] = next_direct_demands

    # Pass 2: Spatial alignment from bin b -> bin (b+1) % 48
    result_bins: Dict[str, dict] = {}
    for b in range(48):
        b_str = str(b)
        next_b = (b + 1) % 48
        corrs_b = routes_by_bin.get(b_str, [])
        corrs_next = routes_by_bin.get(str(next_b), [])

        tot_exp_b = sum(bin_expected_demands[b])
        tot_exp_next = sum(bin_expected_demands[next_b])
        corridor_entries = []

        for k, corr_b in enumerate(corrs_b):
            _, stn_xy_b = bin_stations[b][k]
            exp_b = bin_expected_demands[b][k]
            share_b = (exp_b / tot_exp_b) if tot_exp_b > 1e-9 else 0.0
            direct_next = bin_next_direct_demands[b][k]

            best_next_id = None
            best_sim = 0.0
            weighted_next_sum = 0.0
            sim_weight_sum = 0.0

            for m, corr_next in enumerate(corrs_next):
                _, stn_xy_next = bin_stations[next_b][m]
                sim = _compute_spatial_alignment_score(
                    corr_b, stn_xy_b, corr_next, stn_xy_next, catchment_radius_m=catchment_radius_m
                )
                if sim > best_sim:
                    best_sim = sim
                    best_next_id = m
                if sim > 0.1:
                    weighted_next_sum += sim * bin_expected_demands[next_b][m]
                    sim_weight_sum += sim

            if sim_weight_sum > 1e-9:
                aligned_next_exp = weighted_next_sum / sim_weight_sum
            else:
                aligned_next_exp = direct_next

            # Blend direct next-bin evaluation with spatially matched next-bin corridor demand
            blended_next_exp = 0.5 * direct_next + 0.5 * aligned_next_exp if sim_weight_sum > 1e-9 else direct_next
            aligned_next_share = (blended_next_exp / tot_exp_next) if tot_exp_next > 1e-9 else 0.0

            corridor_entries.append({
                "trunk_id": k,
                "first_edge": corr_b[0] if corr_b else "",
                "last_edge": corr_b[-1] if corr_b else "",
                "direct_coverage_rate": round(bin_cov_rates[b][k], 4),
                "expected_demand": round(exp_b, 2),
                "normalized_share": round(share_b, 5),
                "next_bin_direct_expected_demand": round(direct_next, 2),
                "next_bin_matched_trunk_id": best_next_id,
                "next_bin_spatial_similarity": round(best_sim, 4),
                "next_bin_aligned_expected_demand": round(blended_next_exp, 2),
                "next_bin_aligned_share": round(aligned_next_share, 5),
            })

        result_bins[b_str] = {
            "bin_id": b,
            "next_bin_id": next_b,
            "raw_bin_trips": int(bin_scale[b]),
            "raw_next_bin_trips": int(bin_scale[next_b]),
            "num_corridors": len(corrs_b),
            "total_corridor_expected_demand": round(tot_exp_b, 2),
            "corridors": corridor_entries,
        }

    return {
        "version": "1.0",
        "catchment_radius_m": float(catchment_radius_m),
        "station_spacing_m": float(station_spacing_m),
        "bins": result_bins,
    }


def split_train_val_indices(total_samples: int, split_seed: int = 42) -> Tuple[List[int], List[int]]:
    """
    Canonical deterministic 90/10 train/validation split shared across GCT-LM,
    TopoScan, Markov-1, Spatial-BPE, and out-of-sample offline evaluation.
    Uses PyTorch randperm when torch is installed to guarantee 100% parity with
    train.py (torch.utils.data.random_split), with pure NumPy fallback.
    """
    if total_samples < 2:
        return list(range(total_samples)), []
    val_size = min(total_samples - 1, max(1, int(0.10 * total_samples)))
    train_size = total_samples - val_size
    if torch is not None:
        perm = torch.randperm(total_samples, generator=torch.Generator().manual_seed(int(split_seed))).tolist()
    else:
        rng = np.random.default_rng(int(split_seed))
        perm = rng.permutation(total_samples).tolist()
    return perm[:train_size], perm[train_size:]


def split_tokenized_dict(tokenized_dict: dict, split_seed: int = 42) -> Tuple[dict, dict]:
    """
    Splits a 96-slice trajectory dictionary into disjoint (train_dict, val_dict)
    in canonical integer slice order ("0".."95"), filtering valid trajectories
    with len(tokens) >= 3 to match TrajectoryDataset exactly.
    """
    slice_keys = sorted((k for k in tokenized_dict.keys() if k != "metadata"), key=lambda k: int(k))
    flat_samples: List[Tuple[str, object]] = []
    train_dict: dict = {}
    val_dict: dict = {}

    for key in slice_keys:
        out_key = str(key)
        train_dict[out_key] = []
        val_dict[out_key] = []
        for item in tokenized_dict.get(key, []):
            tokens = item["tokens"] if isinstance(item, dict) else item
            if len(tokens) >= 3:
                flat_samples.append((out_key, item))

    train_idx, val_idx = split_train_val_indices(len(flat_samples), split_seed=split_seed)
    for idx in train_idx:
        out_key, item = flat_samples[idx]
        train_dict[out_key].append(item)
    for idx in val_idx:
        out_key, item = flat_samples[idx]
        val_dict[out_key].append(item)

    return train_dict, val_dict
