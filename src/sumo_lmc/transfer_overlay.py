"""
transfer_overlay.py - Map-Generic Layer-2 Transfer Overlay Router (True Option B)
Fixes BH-1:
  - Lazy/optional sumolib loading; supports direct geometry dicts (edge_lengths, edge_midpoints).
  - Preserves ALL separated local-minimum hubs per (from_trunk, to_trunk) pair.
  - Enforces strict forward progression along both 1-hop direct and 2-hop Leg-1/Leg-2 transfers.
  - Enforces a rational circuity cap (<= 1.8x direct reference distance) and generalized impedance scoring.
"""

import os
import json
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

try:
    import sumolib
except Exception:
    sumolib = None

try:
    from .corridor_geometry import (
        DEFAULT_CATCHMENT_RADIUS_M,
        DEFAULT_MAX_CIRCUITY_RATIO,
        DEFAULT_MAX_TRANSFER_WALK_M,
        DEFAULT_STATION_SPACING_M,
        DEFAULT_WALK_SPEED_MPS,
        build_station_indexed_transfer_overlay,
        extract_edge_geometry_from_net,
        sample_corridor_stations,
    )
except ImportError:
    from corridor_geometry import (
        DEFAULT_CATCHMENT_RADIUS_M,
        DEFAULT_MAX_CIRCUITY_RATIO,
        DEFAULT_MAX_TRANSFER_WALK_M,
        DEFAULT_STATION_SPACING_M,
        DEFAULT_WALK_SPEED_MPS,
        build_station_indexed_transfer_overlay,
        extract_edge_geometry_from_net,
        sample_corridor_stations,
    )


class TransferOverlayRouter:
    """
    Map-generic 1-hop direct and 2-hop walking-transfer router over Layer-2 corridor overlays.
    """

    def __init__(
        self,
        routes_json_path="src/sumo_lmc/dynamic_soft_routes.json",
        overlay_json_path="src/sumo_lmc/dynamic_soft_routes_weekday_overlay.json",
        net_xml_path="configs/manhattan_clean.net.xml",
        edge_lengths: Optional[Dict[str, float]] = None,
        edge_midpoints: Optional[Dict[str, Tuple[float, float]]] = None,
        catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
        max_transfer_walk_m: float = DEFAULT_MAX_TRANSFER_WALK_M,
        walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
        station_spacing_m: float = DEFAULT_STATION_SPACING_M,
        max_circuity_ratio: float = DEFAULT_MAX_CIRCUITY_RATIO,
        avg_veh_speed_mps: float = 6.5,
        transfer_penalty_s: float = 180.0,
    ):
        self.routes_json_path = routes_json_path
        self.overlay_json_path = overlay_json_path
        self.net_xml_path = net_xml_path
        self.catchment_radius_m = float(catchment_radius_m)
        self.max_transfer_walk_m = float(max_transfer_walk_m)
        self.walk_speed_mps = max(float(walk_speed_mps), 0.1)
        self.station_spacing_m = float(station_spacing_m)
        self.max_circuity_ratio = float(max_circuity_ratio)
        self.avg_veh_speed_mps = max(float(avg_veh_speed_mps), 0.1)
        self.transfer_penalty_s = float(transfer_penalty_s)

        if isinstance(routes_json_path, dict):
            self.routes_data = routes_json_path
        else:
            with open(routes_json_path, "r", encoding="utf-8") as f:
                self.routes_data = json.load(f)

        self.overlay_data = {}
        if isinstance(overlay_json_path, dict):
            self.overlay_data = overlay_json_path
        elif isinstance(overlay_json_path, str) and overlay_json_path and os.path.exists(overlay_json_path):
            with open(overlay_json_path, "r", encoding="utf-8") as f:
                self.overlay_data = json.load(f)

        self.net = None
        if edge_lengths is not None and edge_midpoints is not None:
            self.edge_lengths = {str(k): float(v) for k, v in edge_lengths.items()}
            self.edge_midpoints = {str(k): (float(v[0]), float(v[1])) for k, v in edge_midpoints.items()}
        else:
            if sumolib is None:
                raise ImportError(
                    "sumolib is required when net_xml_path is used without pre-extracted edge_lengths/edge_midpoints."
                )
            if isinstance(net_xml_path, sumolib.net.Net):
                self.net = net_xml_path
            else:
                if not net_xml_path:
                    raise ValueError("Either net_xml_path or both edge_lengths and edge_midpoints must be provided.")
                self.net = sumolib.net.readNet(net_xml_path)
            self.edge_lengths, _, self.edge_midpoints = extract_edge_geometry_from_net(self.net)

        self.edge_coords = self.edge_midpoints
        self.bin_spatial_index: Dict[int, dict] = {}
        self._build_spatial_indices()

    def _build_spatial_indices(self):
        """Builds station coordinates, cumulative arc distances, and multi-hub transfer maps per bin."""
        for b in range(48):
            b_str = str(b)
            trunks = self.routes_data.get(b_str, self.routes_data.get(b, []))
            bin_overlay = self.overlay_data.get(b_str, self.overlay_data.get(b, {})) if self.overlay_data else {}

            if trunks and (not bin_overlay or "transfer_edges" not in bin_overlay):
                bin_overlay = build_station_indexed_transfer_overlay(
                    corridors=trunks,
                    edge_lengths=self.edge_lengths,
                    edge_midpoints=self.edge_midpoints,
                    max_walk_distance_m=self.max_transfer_walk_m,
                    walk_speed_mps=self.walk_speed_mps,
                    station_spacing_m=self.station_spacing_m,
                )

            overlay_nodes = bin_overlay.get("nodes", []) if isinstance(bin_overlay, dict) else []
            trunk_entries = []
            trunk_edges_map: Dict[str, set] = {}

            for t_idx, trunk in enumerate(trunks):
                for eid in trunk:
                    trunk_edges_map.setdefault(eid, set()).add(t_idx)

                stations = None
                if t_idx < len(overlay_nodes) and overlay_nodes[t_idx].get("stations"):
                    stations = overlay_nodes[t_idx]["stations"]
                else:
                    stations = sample_corridor_stations(
                        trunk, self.edge_lengths, self.edge_midpoints, spacing_m=self.station_spacing_m
                    )

                if len(stations) >= 2:
                    coords_xy = np.array([[s["x"], s["y"]] for s in stations], dtype=np.float32)
                    cum_dists = np.array([float(s["cum_dist_m"]) for s in stations], dtype=np.float64)
                else:
                    coords_xy = np.empty((0, 2), dtype=np.float32)
                    cum_dists = np.empty((0,), dtype=np.float64)

                trunk_entries.append({
                    "trunk_id": t_idx,
                    "stations": stations,
                    "coords_xy": coords_xy,
                    "cum_dists": cum_dists,
                    "num_stations": len(stations),
                })

            # Preserve ALL valid local-minimum hubs per (from_trunk, to_trunk) pair
            transfer_hubs_by_pair: Dict[Tuple[int, int], List[dict]] = {}
            for hub in (bin_overlay.get("transfer_edges", []) if isinstance(bin_overlay, dict) else []):
                u = int(hub["from_trunk"])
                v = int(hub["to_trunk"])
                if u == v or u < 0 or v < 0 or u >= len(trunk_entries) or v >= len(trunk_entries):
                    continue
                k_u = trunk_entries[u]["num_stations"]
                k_v = trunk_entries[v]["num_stations"]
                u_xfer = int(hub.get("from_station_idx", -1))
                v_xfer = int(hub.get("to_station_idx", -1))
                walk_m = float(hub.get("walk_distance_m", float("inf")))

                if walk_m <= self.max_transfer_walk_m and (0 < u_xfer < k_u) and (0 <= v_xfer < k_v - 1):
                    transfer_hubs_by_pair.setdefault((u, v), []).append(hub)

            self.bin_spatial_index[b] = {
                "trunks": trunk_entries,
                "trunk_edges_map": trunk_edges_map,
                "transfer_hubs_by_pair": transfer_hubs_by_pair,
                "num_trunks": len(trunks),
            }

    def route_passenger(
        self,
        origin_xy: Sequence[float],
        dest_xy: Sequence[float],
        time_bin: int,
        allow_transfers: bool = True,
        direct_ideal_distance_m: Optional[float] = None,
        road_circuity_factor: float = 1.25,
    ) -> dict:
        """
        Three-stage map-generic passenger triage:
          1. 1-Hop Direct Corridor (strict forward progression: board < alight)
          2. 2-Hop Layer-2 Walking Transfer (strict Leg-1 & Leg-2 progression + 1.8x circuity cap)
          3. Point-to-Point Fallback Pool
        """
        bin_idx = int(time_bin) % 48
        index_data = self.bin_spatial_index.get(bin_idx)
        if not index_data or index_data["num_trunks"] == 0:
            return {"mode": "fallback", "reason": "no_active_trunks"}

        ox, oy = float(origin_xy[0]), float(origin_xy[1])
        dx, dy = float(dest_xy[0]), float(dest_xy[1])
        catchment_sq = self.catchment_radius_m ** 2

        trunk_entries = index_data["trunks"]
        transfer_hubs_by_pair = index_data["transfer_hubs_by_pair"]

        per_trunk_cache = []
        cand_orig_trunks = []
        cand_dest_trunks = []

        best_direct = None
        best_direct_impedance = float("inf")

        for entry in trunk_entries:
            t_idx = entry["trunk_id"]
            k_stns = entry["num_stations"]
            if k_stns < 2:
                per_trunk_cache.append(None)
                continue

            coords = entry["coords_xy"]
            cum_dists = entry["cum_dists"]
            stns = entry["stations"]

            d2_orig = (coords[:, 0] - ox) ** 2 + (coords[:, 1] - oy) ** 2
            d2_dest = (coords[:, 0] - dx) ** 2 + (coords[:, 1] - dy) ** 2
            can_b = d2_orig <= catchment_sq
            can_a = d2_dest <= catchment_sq

            has_b = bool(can_b.any())
            has_a = bool(can_a.any())
            earliest_b = int(np.argmax(can_b)) if has_b else k_stns
            latest_a = int(k_stns - 1 - np.argmax(can_a[::-1])) if has_a else -1

            if has_b:
                cand_orig_trunks.append(t_idx)
            if has_a:
                cand_dest_trunks.append(t_idx)

            per_trunk_cache.append({
                "d2_orig": d2_orig,
                "d2_dest": d2_dest,
                "can_b": can_b,
                "can_a": can_a,
                "earliest_b": earliest_b,
                "latest_a": latest_a,
                "cum_dists": cum_dists,
                "stations": stns,
            })

            # Stage 1: 1-Hop Direct Evaluation (strict forward progression earliest_b < latest_a)
            if has_b and has_a and earliest_b < latest_a:
                valid_b = np.where(can_b)[0]
                valid_a = np.where(can_a)[0]
                u_best = int(valid_b[np.argmin(d2_orig[valid_b])])
                v_best = int(valid_a[np.argmin(d2_dest[valid_a])])

                if u_best >= v_best:
                    # Find valid pair (u < v) minimizing total access + egress walk distance
                    b_in = valid_b[:, None]
                    a_in = valid_a[None, :]
                    forward_pairs = b_in < a_in
                    walk_sum = np.sqrt(d2_orig[valid_b])[:, None] + np.sqrt(d2_dest[valid_a])[None, :]
                    walk_sum = np.where(forward_pairs, walk_sum, np.inf)
                    bi, ai = np.unravel_index(int(np.argmin(walk_sum)), walk_sum.shape)
                    u_best = int(valid_b[bi])
                    v_best = int(valid_a[ai])

                access_walk_m = float(math.sqrt(float(d2_orig[u_best])))
                egress_walk_m = float(math.sqrt(float(d2_dest[v_best])))
                ride_dist_m = max(0.0, float(cum_dists[v_best] - cum_dists[u_best]))
                impedance = (access_walk_m + egress_walk_m) / self.walk_speed_mps + ride_dist_m / self.avg_veh_speed_mps

                if impedance < best_direct_impedance:
                    best_direct_impedance = impedance
                    best_direct = {
                        "mode": "direct",
                        "trunk_id": t_idx,
                        "board_station": u_best,
                        "alight_station": v_best,
                        "board_station_idx": u_best,
                        "alight_station_idx": v_best,
                        "board_edge": stns[u_best]["edge_id"],
                        "alight_edge": stns[v_best]["edge_id"],
                        "access_walk_m": round(access_walk_m, 1),
                        "egress_walk_m": round(egress_walk_m, 1),
                        "ride_distance_m": round(ride_dist_m, 1),
                        "generalized_impedance_s": round(impedance, 2),
                    }

        if best_direct is not None:
            return best_direct

        if not allow_transfers:
            return {"mode": "fallback", "reason": "transfers_disabled_and_no_1hop_match"}

        # Stage 2: 2-Hop Layer-2 Walking Transfer
        direct_euclid = math.hypot(dx - ox, dy - oy)
        ref_dist = (
            float(direct_ideal_distance_m)
            if direct_ideal_distance_m is not None
            else (direct_euclid * float(road_circuity_factor))
        )
        max_allowed_dist = self.max_circuity_ratio * max(ref_dist, 500.0)

        best_transfer = None
        min_transfer_impedance = float("inf")

        for t_orig in cand_orig_trunks:
            c_orig = per_trunk_cache[t_orig]
            if c_orig is None:
                continue
            earliest_b = c_orig["earliest_b"]
            can_b = c_orig["can_b"]
            d2_orig = c_orig["d2_orig"]
            cum_orig = c_orig["cum_dists"]
            stns_orig = c_orig["stations"]

            for t_dest in cand_dest_trunks:
                if t_orig == t_dest:
                    continue
                hubs = transfer_hubs_by_pair.get((t_orig, t_dest))
                if not hubs:
                    continue

                c_dest = per_trunk_cache[t_dest]
                if c_dest is None:
                    continue
                latest_a = c_dest["latest_a"]
                can_a = c_dest["can_a"]
                d2_dest = c_dest["d2_dest"]
                cum_dest = c_dest["cum_dists"]
                stns_dest = c_dest["stations"]

                for hub in hubs:
                    u_xfer = int(hub["from_station_idx"])
                    v_xfer = int(hub["to_station_idx"])

                    # Strict forward progression on BOTH Leg 1 and Leg 2
                    if not (earliest_b < u_xfer and v_xfer < latest_a):
                        continue

                    valid_b = np.where(can_b[:u_xfer])[0]
                    valid_a_rel = np.where(can_a[v_xfer + 1:])[0]
                    if valid_b.size == 0 or valid_a_rel.size == 0:
                        continue

                    u_board = int(valid_b[np.argmin(d2_orig[valid_b])])
                    valid_a = valid_a_rel + (v_xfer + 1)
                    v_alight = int(valid_a[np.argmin(d2_dest[valid_a])])

                    d_leg1 = max(0.0, float(cum_orig[u_xfer] - cum_orig[u_board]))
                    d_leg2 = max(0.0, float(cum_dest[v_alight] - cum_dest[v_xfer]))
                    walk_xfer_m = float(hub["walk_distance_m"])

                    if (d_leg1 + d_leg2 + walk_xfer_m) > max_allowed_dist:
                        continue

                    access_walk_m = float(math.sqrt(float(d2_orig[u_board])))
                    egress_walk_m = float(math.sqrt(float(d2_dest[v_alight])))
                    walk_xfer_s = float(hub.get("walk_time_s", walk_xfer_m / self.walk_speed_mps))

                    impedance = (
                        (access_walk_m + egress_walk_m) / self.walk_speed_mps
                        + walk_xfer_s
                        + (d_leg1 + d_leg2) / self.avg_veh_speed_mps
                        + self.transfer_penalty_s
                    )

                    if impedance < min_transfer_impedance:
                        min_transfer_impedance = impedance
                        best_transfer = {
                            "mode": "transfer",
                            "hop1_trunk": t_orig,
                            "hop2_trunk": t_dest,
                            "board_station_idx": u_board,
                            "transfer_egress_station_idx": u_xfer,
                            "transfer_access_station_idx": v_xfer,
                            "alight_station_idx": v_alight,
                            "board_edge": stns_orig[u_board]["edge_id"],
                            "transfer_egress_edge": hub["from_edge"],
                            "transfer_access_edge": hub["to_edge"],
                            "alight_edge": stns_dest[v_alight]["edge_id"],
                            "transfer_walk_distance_m": round(walk_xfer_m, 1),
                            "transfer_walk_time_s": round(walk_xfer_s, 1),
                            "leg1_distance_m": round(d_leg1, 1),
                            "leg2_distance_m": round(d_leg2, 1),
                            "generalized_impedance_s": round(impedance, 2),
                        }

        if best_transfer is not None:
            return best_transfer

        return {"mode": "fallback", "reason": "outside_corridor_and_transfer_catchment"}

    def evaluate_reachability_census(self, trips_data: Sequence[dict], time_bin: int, allow_transfers: bool = True) -> dict:
        """Runs reachability census across a list of trip dicts for a given bin."""
        total = len(trips_data)
        direct_count = 0
        transfer_count = 0
        fallback_count = 0

        for trip in trips_data:
            if not isinstance(trip, dict) or trip.get("origin_xy") is None or trip.get("dest_xy") is None:
                fallback_count += 1
                continue
            res = self.route_passenger(
                trip["origin_xy"], trip["dest_xy"], time_bin=time_bin, allow_transfers=allow_transfers
            )
            if res["mode"] == "direct":
                direct_count += 1
            elif res["mode"] == "transfer":
                transfer_count += 1
            else:
                fallback_count += 1

        direct_pct = (direct_count / max(1, total)) * 100.0
        transfer_pct = (transfer_count / max(1, total)) * 100.0
        total_softroute_pct = direct_pct + transfer_pct

        return {
            "total_trips": total,
            "direct_trips": direct_count,
            "direct_pct": round(direct_pct, 2),
            "transfer_trips": transfer_count,
            "transfer_pct": round(transfer_pct, 2),
            "total_softroute_serviced": direct_count + transfer_count,
            "total_softroute_pct": round(total_softroute_pct, 2),
            "fallback_trips": fallback_count,
            "fallback_pct": round((fallback_count / max(1, total)) * 100.0, 2),
        }
