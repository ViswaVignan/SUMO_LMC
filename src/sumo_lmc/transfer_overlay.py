"""
transfer_overlay.py - Dual Transfer Overlay Graph & Multi-Hop Passenger Router
Implements the Professor's Layer-2 Hyper-Network Architecture:
  - Nodes: Arterial Soft Routes (GCT-LM Corridors)
  - Edges: Walking and Hub Transfer Links (impedance / difference between corridors)
Routes passengers across direct (1-hop) and transfer-enabled (2-hop) itineraries,
slashing the unpooled fallback pool and resolving the 99.85% no_vehicles_nearby bottleneck.
"""

import os
import json
import numpy as np
import sumolib

class TransferOverlayRouter:
    """
    High-performance spatial routing engine over the Dual Transfer Overlay Graph.
    """
    def __init__(
        self,
        routes_json_path: str = "src/sumo_lmc/dynamic_soft_routes.json",
        overlay_json_path: str = "src/sumo_lmc/dynamic_soft_routes_weekday_overlay.json",
        net_xml_path: str = "configs/manhattan_clean.net.xml",
        catchment_radius_m: float = 500.0,
        max_transfer_walk_m: float = 400.0
    ):
        self.routes_json_path = routes_json_path
        self.overlay_json_path = overlay_json_path
        self.net_xml_path = net_xml_path
        self.catchment_radius_m = catchment_radius_m
        self.max_transfer_walk_m = max_transfer_walk_m
        
        # Load routes
        if isinstance(routes_json_path, dict):
            self.routes_data = routes_json_path
        else:
            with open(routes_json_path, "r", encoding="utf-8") as f:
                self.routes_data = json.load(f)
            
        # Load transfer overlay
        self.overlay_data = {}
        if isinstance(overlay_json_path, dict):
            self.overlay_data = overlay_json_path
        elif isinstance(overlay_json_path, str) and os.path.exists(overlay_json_path):
            with open(overlay_json_path, "r", encoding="utf-8") as f:
                self.overlay_data = json.load(f)
                
        # Load SUMO network coordinates
        if isinstance(net_xml_path, sumolib.net.Net):
            self.net = net_xml_path
        else:
            print(f"[TransferOverlayRouter] Loading SUMO network from: {net_xml_path} ...")
            self.net = sumolib.net.readNet(net_xml_path)
        
        # Pre-cache edge midpoints
        self.edge_coords = {}
        for edge in self.net.getEdges():
            shape = edge.getShape()
            mid = shape[len(shape) // 2]
            self.edge_coords[edge.getID()] = (float(mid[0]), float(mid[1]))
            
        # Cache per-bin spatial indices
        self.bin_spatial_index = {}
        self._build_spatial_indices()
        print(f"[TransferOverlayRouter] Spatial indices built for all 48 time bins.")

    def _build_spatial_indices(self):
        """Pre-computes station coordinates and transfer lookup tables per bin."""
        for b_str in [str(i) for i in range(48)]:
            trunks = self.routes_data.get(b_str, [])
            trunk_stations = []
            trunk_edges_map = {}
            
            for t_idx, trunk in enumerate(trunks):
                coords = []
                for eid in trunk:
                    trunk_edges_map.setdefault(eid, set()).add(t_idx)
                    if eid in self.edge_coords:
                        coords.append(self.edge_coords[eid])
                if len(coords) >= 3:
                    arr = np.array(coords, dtype=np.float32)
                    step = max(1, len(arr) // 12)
                    trunk_stations.append((t_idx, arr[::step]))
                else:
                    trunk_stations.append((t_idx, np.empty((0, 2), dtype=np.float32)))
                    
            # Build transfer pairs map: from_trunk -> {to_trunk: best_transfer_edge}
            transfer_map = {}
            bin_overlay = self.overlay_data.get(b_str, {})
            for edge in bin_overlay.get("transfer_edges", []):
                u = edge["from_trunk"]
                v = edge["to_trunk"]
                if edge["walk_distance_m"] <= self.max_transfer_walk_m:
                    if u not in transfer_map:
                        transfer_map[u] = {}
                    if v not in transfer_map[u] or edge["walk_distance_m"] < transfer_map[u][v]["walk_distance_m"]:
                        transfer_map[u][v] = edge
                        
            self.bin_spatial_index[int(b_str)] = {
                "trunk_stations": trunk_stations,
                "trunk_edges_map": trunk_edges_map,
                "transfer_map": transfer_map,
                "num_trunks": len(trunks)
            }

    def route_passenger(self, origin_xy, dest_xy, time_bin: int):
        """
        Routes a single passenger request:
        1. Checks 1-Hop direct service along a single corridor.
        2. If not directly servable, queries the Dual Transfer Overlay Graph for 2-hop walking transfer.
        3. Returns routing decision dictionary.
        """
        bin_idx = int(time_bin) % 48
        index_data = self.bin_spatial_index.get(bin_idx)
        if not index_data:
            return {"mode": "fallback", "reason": "no_active_trunks"}
            
        ox, oy = origin_xy
        dx, dy = dest_xy
        catchment_sq = self.catchment_radius_m ** 2
        
        trunk_stations = index_data["trunk_stations"]
        transfer_map = index_data["transfer_map"]
        
        # 1. Evaluate Direct 1-Hop Feasibility
        best_direct = None
        best_direct_len = -1
        candidate_orig_trunks = []
        candidate_dest_trunks = []
        
        for t_idx, stations in trunk_stations:
            if len(stations) == 0:
                continue
            d_orig = (stations[:, 0] - ox) ** 2 + (stations[:, 1] - oy) ** 2
            d_dest = (stations[:, 0] - dx) ** 2 + (stations[:, 1] - dy) ** 2
            
            can_b = d_orig <= catchment_sq
            can_a = d_dest <= catchment_sq
            
            has_b = can_b.any()
            has_a = can_a.any()
            
            if has_b:
                candidate_orig_trunks.append(t_idx)
            if has_a:
                candidate_dest_trunks.append(t_idx)
                
            if has_b and has_a:
                earliest_b = np.argmax(can_b)
                reversed_a = can_a[::-1]
                latest_a = len(stations) - 1 - np.argmax(reversed_a)
                if earliest_b < latest_a:
                    ride_len = latest_a - earliest_b
                    if ride_len > best_direct_len:
                        best_direct_len = ride_len
                        best_direct = {
                            "mode": "direct",
                            "trunk_id": t_idx,
                            "board_station": earliest_b,
                            "alight_station": latest_a
                        }
                        
        if best_direct is not None:
            return best_direct
            
        # 2. Evaluate 2-Hop Walking Transfer over Layer 2 Transfer Graph
        best_transfer = None
        min_transfer_impedance = float("inf")
        
        for t_orig in candidate_orig_trunks:
            if t_orig not in transfer_map:
                continue
            out_transfers = transfer_map[t_orig]
            
            for t_dest in candidate_dest_trunks:
                if t_orig == t_dest:
                    continue
                if t_dest in out_transfers:
                    t_edge = out_transfers[t_dest]
                    walk_m = t_edge["walk_distance_m"]
                    walk_s = t_edge["walk_time_s"]
                    
                    # Generalized transfer impedance: walk time + 180s transfer penalty
                    impedance = walk_s + 180.0
                    if impedance < min_transfer_impedance:
                        min_transfer_impedance = impedance
                        best_transfer = {
                            "mode": "transfer",
                            "hop1_trunk": t_orig,
                            "hop2_trunk": t_dest,
                            "transfer_egress_edge": t_edge["from_edge"],
                            "transfer_access_edge": t_edge["to_edge"],
                            "transfer_walk_distance_m": walk_m,
                            "transfer_walk_time_s": walk_s
                        }
                        
        if best_transfer is not None:
            return best_transfer
            
        # 3. Fallback: unserviceable by softroutes without excessive detours
        return {"mode": "fallback", "reason": "outside_corridor_and_transfer_catchment"}

    def evaluate_reachability_census(self, trips_data, time_bin: int):
        """
        Runs comprehensive census across a population of trips for a given bin.
        Returns reachability breakdown: Direct vs. 2-Hop Transfer vs. Fallback.
        """
        total = len(trips_data)
        direct_count = 0
        transfer_count = 0
        fallback_count = 0
        
        for trip in trips_data:
            if "origin_xy" not in trip or "dest_xy" not in trip:
                fallback_count += 1
                continue
            res = self.route_passenger(trip["origin_xy"], trip["dest_xy"], time_bin)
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
            "direct_pct": round(direct_pct, 1),
            "transfer_trips": transfer_count,
            "transfer_pct": round(transfer_pct, 1),
            "total_softroute_serviced": direct_count + transfer_count,
            "total_softroute_pct": round(total_softroute_pct, 1),
            "fallback_trips": fallback_count,
            "fallback_pct": round((fallback_count / max(1, total)) * 100.0, 1)
        }

if __name__ == "__main__":
    router = TransferOverlayRouter()
    # Test sample trip: East Village (3200, 5000) to Upper West Side (2800, 9500)
    test_res = router.route_passenger((3200.0, 5000.0), (2800.0, 9500.0), time_bin=16)
    print("Test Routing Result:", test_res)

