"""
equilibrium_balancer.py - Verified Pure-Python Engine Core Controllers
Implements:
  1. BoundedRouteCache (50k LRU cap; fixes RAM leak #1)
  2. evict_passenger_heavy_fields (prunes p.raw & _reduced_choices_cache; fixes RAM leak #2)
  3. StreamingPassengerLoader (sliding-window .jsonl & legacy .json reader; fixes RAM leak #3)
  4. CorridorEquilibriumController (Unified asymmetric Omega_k(t) dynamic balancing; BH-14)
  5. TransferExecutionStateMachine & TransferTelemetry (2-vehicle walking transfer lifecycle; BH-1)
"""

import json
import math
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ==============================================================================
# 1 & 2. BOUNDED LRU ROUTE CACHE & PASSENGER MEMORY EVICTION (RAM LEAK FIXES)
# ==============================================================================

class BoundedRouteCache:
    """Dict-compatible OrderedDict LRU cache bounding in-memory SUMO route tuples."""

    def __init__(self, max_size: int = 50_000):
        self.max_size = max(1, int(max_size))
        self._data: OrderedDict = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: Any) -> bool:
        return key in self._data

    def __getitem__(self, key: Any) -> Any:
        if key not in self._data:
            self.misses += 1
            raise KeyError(key)
        self.hits += 1
        self._data.move_to_end(key, last=True)
        return self._data[key]

    def __setitem__(self, key: Any, value: Any) -> None:
        if key in self._data:
            self._data.move_to_end(key, last=True)
        self._data[key] = value
        while len(self._data) > self.max_size:
            self._data.popitem(last=False)
            self.evictions += 1

    def get(self, key: Any, default: Any = None) -> Any:
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key, last=True)
            return self._data[key]
        self.misses += 1
        return default

    def pop(self, key: Any, default: Any = None) -> Any:
        return self._data.pop(key, default)

    def clear(self) -> None:
        self._data.clear()

    def stats(self) -> dict:
        return {
            "size": len(self._data),
            "max_size": self.max_size,
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
        }


_HEAVY_PASSENGER_KEYS = (
    "S_p_pickup",
    "S_p_dropoff",
    "pickup_walk_dists",
    "dropoff_walk_dists",
    "_final_S_p_dropoff",
    "_final_dropoff_walk_dists",
)


def evict_passenger_heavy_fields(
    p_raw: dict,
    reduced_choices_cache: Optional[dict],
    pid: str,
) -> None:
    """Frees large stop-list and walk-distance dicts once a request completes or rejects."""
    if reduced_choices_cache is not None:
        reduced_choices_cache.pop(pid, None)
    if p_raw:
        for k in _HEAVY_PASSENGER_KEYS:
            p_raw.pop(k, None)


# ==============================================================================
# 3. STREAMING .JSONL / LEGACY .JSON PASSENGER LOADER (RAM LEAK FIX #3)
# ==============================================================================

class StreamingPassengerLoader:
    """
    Streams passenger records sorted by t_req from .jsonl (O(1) memory overhead)
    or loads legacy single-file .json seamlessly behind one uniform API.
    """

    def __init__(self, state_path: str):
        self.state_path = state_path
        self.simulation_parameters: dict = {}
        self.vehicles: List[dict] = []
        self.total_passengers: int = 0
        self.is_streaming: bool = state_path.lower().endswith(".jsonl")

        self._file = None
        self._next_pax: Optional[dict] = None
        self._legacy_passengers: List[dict] = []
        self._legacy_cursor: int = 0

        if self.is_streaming:
            self._file = open(state_path, "r", encoding="utf-8")
            header_line = self._file.readline()
            if not header_line:
                raise ValueError(f"Empty JSONL state file: {state_path}")
            header = json.loads(header_line)
            self.simulation_parameters = header.get("simulation_parameters", {})
            self.vehicles = header.get("vehicles", [])
            self.total_passengers = int(header.get("total_passengers", 0))
            self._advance_jsonl()
        else:
            with open(state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.simulation_parameters = data.get("simulation_parameters", {})
            self.vehicles = data.get("vehicles", [])
            pax = data.get("passengers", [])
            pax.sort(key=lambda p: float(p["t_req"]))
            self._legacy_passengers = pax
            self.total_passengers = len(pax)

    def _advance_jsonl(self) -> None:
        if self._file is None:
            self._next_pax = None
            return
        while True:
            line = self._file.readline()
            if not line:
                self._next_pax = None
                self.close()
                return
            stripped = line.strip()
            if not stripped:
                continue
            self._next_pax = json.loads(stripped)
            return

    def has_more(self) -> bool:
        if self.is_streaming:
            return self._next_pax is not None
        return self._legacy_cursor < len(self._legacy_passengers)

    def pop_arrivals_up_to(self, sim_time: float) -> List[dict]:
        """Pops all buffered/streamed passengers with t_req <= sim_time in chronological order."""
        arrivals: List[dict] = []
        if self.is_streaming:
            while self._next_pax is not None and float(self._next_pax["t_req"]) <= sim_time:
                arrivals.append(self._next_pax)
                self._advance_jsonl()
        else:
            n = len(self._legacy_passengers)
            while self._legacy_cursor < n and float(self._legacy_passengers[self._legacy_cursor]["t_req"]) <= sim_time:
                arrivals.append(self._legacy_passengers[self._legacy_cursor])
                self._legacy_cursor += 1
        return arrivals

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self) -> "StreamingPassengerLoader":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


# ==============================================================================
# 4. UNIFIED ASYMMETRIC OMEGA_k(t) EQUILIBRIUM CONTROLLER (BH-14)
# ==============================================================================

class CorridorEquilibriumController:
    """
    Unified dynamic corridor equilibrium controller built directly on soft-route
    corridors and their spatially aligned historical demand indices.
      - Rule A: Zero movement when no corridor is undersupplied (U(t) == empty).
      - Rule B: Never steal vehicles from busy/balanced corridors; pull only from
                oversupplied donors O(t) (or off-corridor idle) down to Omega_j -> 0.
      - Rule C: Reachability-gated (<= max_ingress_time_s) with instant working-supply
                updates after each dispatch to prevent herding.
    """

    def __init__(
        self,
        routes_by_bin: Optional[Dict[str, list]] = None,
        demand_index_data: Optional[dict] = None,
        edge_midpoints: Optional[Dict[str, Tuple[float, float]]] = None,
        kappa: float = 0.35,
        theta_under: float = 0.15,
        theta_donor: float = 0.15,
        epsilon: float = 1e-6,
        lookahead_start_s: float = 900.0,
        max_ingress_time_s: float = 600.0,
        default_speed_mps: float = 8.33,
        min_park_duration_s: float = 60.0,
        max_dispatches_per_step_ratio: float = 0.25,
    ):
        self.routes_by_bin = routes_by_bin or {}
        self.demand_index_data = demand_index_data or {}
        self.edge_midpoints = edge_midpoints or {}
        self.kappa = float(kappa)
        self.theta_under = float(theta_under)
        self.theta_donor = float(theta_donor)
        self.epsilon = float(epsilon)
        self.lookahead_start_s = float(lookahead_start_s)
        self.max_ingress_time_s = float(max_ingress_time_s)
        self.default_speed_mps = float(default_speed_mps)
        self.min_park_duration_s = float(min_park_duration_s)
        self.max_dispatches_per_step_ratio = float(max_dispatches_per_step_ratio)
        bins_meta = (self.demand_index_data or {}).get("bins", {}) or {}
        self._max_bin_trips = max(
            (float((b or {}).get("raw_bin_trips", 0) or 0) for b in bins_meta.values()),
            default=0.0,
        )

    def get_diurnal_intensity(self, sim_time: float) -> float:
        """Normalized [0.05, 1.0] temporal demand intensity relative to peak bin trips."""
        if self._max_bin_trips <= 0.0:
            return 1.0
        bin_id = int(sim_time // 1800.0) % 48
        bins_meta = self.demand_index_data.get("bins", {}) or {}
        bin_meta = bins_meta.get(str(bin_id), {}) or {}
        raw_now = float(bin_meta.get("raw_bin_trips", 0) or 0)
        return min(1.0, max(0.05, raw_now / self._max_bin_trips))

    def get_blended_demand_index(
        self,
        sim_time: float,
        num_trunks: int,
        fleet_scale_ref: float,
    ) -> Dict[int, float]:
        """
        Smoothly blends D_hat(b, k) -> spatially matched D_hat_next(b, k) across the
        trailing half of each 30-min bin, scaled by true diurnal intensity.
        """
        if num_trunks <= 0:
            return {}

        bin_id = int(sim_time // 1800.0) % 48
        t_in_bin = float(sim_time) % 1800.0
        denom = max(1.0, 1800.0 - self.lookahead_start_s)
        alpha = min(1.0, max(0.0, (t_in_bin - self.lookahead_start_s) / denom))

        diurnal_scale = self.get_diurnal_intensity(sim_time)
        eff_ref = float(fleet_scale_ref) * diurnal_scale

        bins_meta = self.demand_index_data.get("bins", {})
        bin_meta = bins_meta.get(str(bin_id), {})
        corridors_meta = bin_meta.get("corridors", [])

        if not corridors_meta:
            uniform_val = eff_ref / float(num_trunks)
            return {k: uniform_val for k in range(num_trunks)}

        raw_now = float(bin_meta.get("raw_bin_trips", 1) or 1)
        raw_next = float(bin_meta.get("raw_next_bin_trips", raw_now) or raw_now)
        vol_ratio = min(3.0, max(0.3, raw_next / max(1.0, raw_now)))

        result: Dict[int, float] = {}
        fallback_share = 1.0 / float(num_trunks)
        for k in range(num_trunks):
            if k < len(corridors_meta):
                entry = corridors_meta[k]
                share_now = float(entry.get("normalized_share", fallback_share))
                share_next = float(entry.get("next_bin_aligned_share", share_now)) * vol_ratio
                blended = (1.0 - alpha) * share_now + alpha * share_next
            else:
                blended = fallback_share
            result[k] = eff_ref * blended
        return result

    def compute_effective_supply(
        self,
        vehicle_records: Sequence[dict],
        num_trunks: int,
    ) -> Dict[int, float]:
        """
        True all-vehicle effective supply S_k^eff(t): counts parked, idle,
        rebalancing-en-route, and remaining-seat active vehicles on each corridor.
        """
        supply = {k: 0.0 for k in range(num_trunks)}
        if num_trunks <= 0:
            return supply

        for veh in vehicle_records:
            target = veh.get("rebalance_target_trunk")
            if target is not None:
                t_int = int(target)
                if 0 <= t_int < num_trunks:
                    supply[t_int] += 1.0
                continue

            trunks = [int(t) for t in veh.get("trunks", ()) if 0 <= int(t) < num_trunks]
            if not trunks:
                continue

            onb = int(veh.get("onboard_count", 0))
            asgn = int(veh.get("assigned_count", 0))
            cap = max(1, int(veh.get("capacity", 4)))

            if onb == 0 and asgn == 0:
                contrib = 1.0 / float(len(trunks))
            else:
                rem = max(0, cap - onb - asgn)
                if rem <= 0:
                    continue
                contrib = (float(rem) / float(cap)) / float(len(trunks))

            for t_int in trunks:
                supply[t_int] += contrib

        return supply

    def compute_equilibrium_indices(
        self,
        sim_time: float,
        live_demand_by_trunk: Dict[int, float],
        effective_supply_by_trunk: Dict[int, float],
        num_trunks: int,
        total_fleet_size: int,
    ) -> Tuple[Dict[int, float], Dict[int, float]]:
        """
        Computes:
          D_k^eff(t) = D_k^live(t) + kappa * D_hat_k^index(t)
          Omega_k(t) = (D_k^eff(t) - S_k^eff(t)) / (D_k^eff(t) + S_k^eff(t) + eps)
        """
        fleet_scale_ref = 0.5 * float(max(1, total_fleet_size))
        blended_index = self.get_blended_demand_index(sim_time, num_trunks, fleet_scale_ref)

        eff_demand: Dict[int, float] = {}
        omega_by_trunk: Dict[int, float] = {}

        for k in range(num_trunks):
            d_eff = max(0.0, float(live_demand_by_trunk.get(k, 0.0)) + self.kappa * blended_index.get(k, 0.0))
            s_eff = max(0.0, float(effective_supply_by_trunk.get(k, 0.0)))
            omega = (d_eff - s_eff) / (d_eff + s_eff + self.epsilon)
            eff_demand[k] = d_eff
            omega_by_trunk[k] = max(-1.0, min(1.0, omega))

        return eff_demand, omega_by_trunk

    def plan_rebalancing_dispatches(
        self,
        sim_time: float,
        omega_by_trunk: Dict[int, float],
        eff_demand_by_trunk: Dict[int, float],
        eff_supply_by_trunk: Dict[int, float],
        donor_candidates: Sequence[dict],
        trunk_target_edges: Dict[int, str],
        total_fleet_size: int,
    ) -> List[dict]:
        """
        Asymmetric donor-to-deficit balancing:
          - If no corridor has Omega > theta_under: returns [] (zero empty VKT).
          - Donors come strictly from off-corridor idle vehicles or oversupplied corridors
            with Omega < -theta_donor (never draining a donor past Omega = 0).
          - Updates working supply & Omega immediately per assignment (zero herding).
        """
        active_deficits = [k for k, om in omega_by_trunk.items() if om > self.theta_under and k in trunk_target_edges]
        if not active_deficits:
            return []

        work_d = {int(k): float(v) for k, v in eff_demand_by_trunk.items()}
        work_s = {int(k): float(v) for k, v in eff_supply_by_trunk.items()}
        work_omega = {int(k): float(v) for k, v in omega_by_trunk.items()}

        eligible_donors: List[dict] = []
        for cand in donor_candidates:
            if float(cand.get("park_duration_s", 0.0)) < self.min_park_duration_s:
                continue
            j = cand.get("current_trunk")
            if j is None or work_omega.get(int(j), 0.0) < -self.theta_donor:
                eligible_donors.append(cand)

        if not eligible_donors:
            return []

        max_dispatches = max(1, int(total_fleet_size * self.max_dispatches_per_step_ratio))
        used_vids = set()
        blocked_deficits = set()
        dispatches: List[dict] = []

        for _ in range(max_dispatches):
            deficit_cands = [
                k for k, om in work_omega.items()
                if om > self.theta_under and k in trunk_target_edges and k not in blocked_deficits
            ]
            if not deficit_cands:
                break

            k_star = max(deficit_cands, key=lambda k: work_omega[k])
            target_edge = trunk_target_edges[k_star]
            target_xy = self.edge_midpoints.get(target_edge)

            best_donor = None
            best_score = None
            best_ingress_s = 0.0

            for cand in eligible_donors:
                vid = cand["vid"]
                if vid in used_vids:
                    continue

                j = cand.get("current_trunk")
                if j is not None:
                    j = int(j)
                    # Donor must currently be oversupplied AND stay non-undersupplied after giving 1 vehicle
                    if work_omega.get(j, 0.0) >= 0.0:
                        continue
                    s_after = max(0.0, work_s.get(j, 0.0) - 1.0)
                    d_j = work_d.get(j, 0.0)
                    omega_after = (d_j - s_after) / (d_j + s_after + self.epsilon)
                    if omega_after > 0.0:
                        continue

                vx, vy = cand.get("xy", (0.0, 0.0))
                speed = max(1.0, float(cand.get("speed_mps", self.default_speed_mps)))
                if target_xy is not None:
                    dist_m = math.hypot(float(target_xy[0]) - float(vx), float(target_xy[1]) - float(vy))
                    est_ingress_s = (1.25 * dist_m) / speed
                    if est_ingress_s > self.max_ingress_time_s:
                        continue
                else:
                    est_ingress_s = 0.0

                donor_omega = -1.0 if j is None else work_omega.get(j, 0.0)
                score = (est_ingress_s, donor_omega)
                if best_score is None or score < best_score:
                    best_score = score
                    best_donor = cand
                    best_ingress_s = est_ingress_s

            if best_donor is None:
                blocked_deficits.add(k_star)
                continue

            vid = best_donor["vid"]
            j = best_donor.get("current_trunk")
            j_int = int(j) if j is not None else None
            used_vids.add(vid)

            dispatches.append({
                "vid": vid,
                "from_trunk": j_int,
                "donor_trunk": j_int,
                "target_trunk": int(k_star),
                "target_edge": target_edge,
                "est_ingress_s": round(best_ingress_s, 1),
                "target_omega_before": round(work_omega[k_star], 4),
            })

            # Immediate real-time supply & Omega update (prevents herding)
            work_s[k_star] = work_s.get(k_star, 0.0) + 1.0
            d_star = work_d.get(k_star, 0.0)
            work_omega[k_star] = (d_star - work_s[k_star]) / (d_star + work_s[k_star] + self.epsilon)

            if j_int is not None:
                work_s[j_int] = max(0.0, work_s.get(j_int, 0.0) - 1.0)
                d_j = work_d.get(j_int, 0.0)
                work_omega[j_int] = (d_j - work_s[j_int]) / (d_j + work_s[j_int] + self.epsilon)

        return dispatches


# ==============================================================================
# 5. TRUE 2-VEHICLE LAYER-2 TRANSFER EXECUTION STATE MACHINE (BH-1)
# ==============================================================================

@dataclass
class TransferTelemetry:
    """Explicit Layer-2 multi-hop transfer telemetry counters and distributions."""

    transfer_planned: int = 0
    transfer_leg1_done: int = 0
    transfer_completed_2hop: int = 0
    transfer_leg2_stranded: int = 0
    transfer_walks_m: List[float] = field(default_factory=list)
    transfer_waits_s: List[float] = field(default_factory=list)

    def summary(self) -> dict:
        n_walks = len(self.transfer_walks_m)
        n_waits = len(self.transfer_waits_s)
        denom = max(1, self.transfer_completed_2hop + self.transfer_leg2_stranded)
        return {
            "transfer_planned": int(self.transfer_planned),
            "transfer_leg1_done": int(self.transfer_leg1_done),
            "transfer_completed_2hop": int(self.transfer_completed_2hop),
            "transfer_leg2_stranded": int(self.transfer_leg2_stranded),
            "transfer_completion_rate_pct": round(self.transfer_completed_2hop / denom * 100.0, 2)
            if (self.transfer_completed_2hop + self.transfer_leg2_stranded) > 0
            else 0.0,
            "mean_transfer_walk_m": round(sum(self.transfer_walks_m) / n_walks, 2) if n_walks else 0.0,
            "mean_transfer_wait_s": round(sum(self.transfer_waits_s) / n_waits, 2) if n_waits else 0.0,
        }


class TransferExecutionStateMachine:
    """
    Manages the full 2-vehicle transfer passenger lifecycle inside SUMO:
      waiting_leg1 -> onboard_leg1 -> (Veh A drops at transfer_egress)
      -> walking_transfer -> waiting_leg2 (priority + cross-bin safe)
      -> onboard_leg2 -> walking_to_dropoff -> completed
    """

    def __init__(self, telemetry: Optional[TransferTelemetry] = None):
        self.telemetry = telemetry if telemetry is not None else TransferTelemetry()

    def initialize_leg1(
        self,
        p_raw: dict,
        transfer_plan: dict,
        transfer_egress_node: str,
        transfer_access_node: str,
        transfer_egress_xy: Tuple[float, float],
        transfer_access_xy: Tuple[float, float],
        origin_bin: str,
    ) -> None:
        """Locks Leg-1 destination to transfer_egress_node while stashing true final destination."""
        if "_final_dest_node" not in p_raw:
            p_raw["_final_dest_node"] = p_raw.get("dest_node")
            p_raw["_final_dest_xy"] = list(p_raw.get("dest_xy", (0.0, 0.0)))
            p_raw["_final_S_p_dropoff"] = list(p_raw.get("S_p_dropoff", []))
            p_raw["_final_dropoff_walk_dists"] = dict(p_raw.get("dropoff_walk_dists", {}))

        plan = dict(transfer_plan)
        plan["origin_bin"] = str(origin_bin)
        plan["transfer_egress_node"] = transfer_egress_node
        plan["transfer_access_node"] = transfer_access_node
        plan["transfer_egress_xy"] = [float(transfer_egress_xy[0]), float(transfer_egress_xy[1])]
        plan["transfer_access_xy"] = [float(transfer_access_xy[0]), float(transfer_access_xy[1])]

        p_raw["transfer_plan"] = plan
        p_raw["routing_mode"] = "transfer_2hop"
        p_raw["transfer_stage"] = "waiting_leg1"
        p_raw["leg2_priority_weight"] = 1.0

        # Redirect Vehicle A exclusively to the intermediate transfer hub on Leg 1
        p_raw["dest_node"] = transfer_egress_node
        p_raw["dest_xy"] = list(plan["transfer_egress_xy"])
        p_raw["S_p_dropoff"] = [transfer_egress_node]
        p_raw["dropoff_walk_dists"] = {transfer_egress_node: 0.0}

        self.telemetry.transfer_planned += 1

    @staticmethod
    def on_leg1_boarded(p_raw: dict, sim_time: float) -> None:
        if p_raw.get("transfer_stage") == "waiting_leg1":
            p_raw["transfer_stage"] = "onboard_leg1"
            p_raw["t_leg1_boarded"] = float(sim_time)

    def on_leg1_deboarded(self, p_raw: dict, sim_time: float) -> None:
        """
        Deboards passenger at transfer hub without completing the trip;
        restores true final dropoff targets and sets Leg-2 pickup at transfer_access_node.
        """
        plan = p_raw.get("transfer_plan", {})
        walk_s = max(0.0, float(plan.get("transfer_walk_time_s", plan.get("walk_time_s", 0.0))))

        p_raw["transfer_stage"] = "walking_transfer"
        p_raw["t_leg1_deboarded"] = float(sim_time)
        p_raw["t_transfer_ready"] = float(sim_time) + walk_s

        # Restore original final destination stops for Leg 2
        if "_final_dest_node" in p_raw:
            p_raw["dest_node"] = p_raw.pop("_final_dest_node")
            p_raw["dest_xy"] = p_raw.pop("_final_dest_xy")
            p_raw["S_p_dropoff"] = p_raw.pop("_final_S_p_dropoff")
            p_raw["dropoff_walk_dists"] = p_raw.pop("_final_dropoff_walk_dists")

        # Update Leg-2 origin stops to the hub access node on hop2_trunk
        access_node = plan.get("transfer_access_node")
        if access_node:
            p_raw["origin_node"] = access_node
            p_raw["origin_xy"] = list(plan.get("transfer_access_xy", p_raw.get("origin_xy", [0.0, 0.0])))
            p_raw["S_p_pickup"] = [access_node]
            p_raw["pickup_walk_dists"] = {access_node: 0.0}

        self.telemetry.transfer_leg1_done += 1

    @staticmethod
    def check_walking_ready(p_raw: dict, sim_time: float, leg2_w_max: float = 600.0) -> bool:
        """Transitions walking_transfer -> waiting_leg2 once walk_time_s elapses."""
        if p_raw.get("transfer_stage") != "walking_transfer":
            return False
        if float(sim_time) < float(p_raw.get("t_transfer_ready", float("inf"))):
            return False
        p_raw["transfer_stage"] = "waiting_leg2"
        p_raw["leg2_priority_weight"] = 3.0
        p_raw["leg2_wait_budget_s"] = float(leg2_w_max)
        return True

    @staticmethod
    def on_leg2_boarded(p_raw: dict, sim_time: float) -> None:
        if p_raw.get("transfer_stage") == "waiting_leg2":
            p_raw["transfer_stage"] = "onboard_leg2"
            ready_t = float(p_raw.get("t_transfer_ready", sim_time))
            wait_s = max(0.0, float(sim_time) - ready_t)
            p_raw["t_leg2_boarded"] = float(sim_time)
            p_raw["transfer_wait_s"] = wait_s

    def on_leg2_deboarded(self, p_raw: dict, sim_time: float) -> None:
        if p_raw.get("transfer_stage") == "onboard_leg2":
            p_raw["transfer_stage"] = "walking_to_dropoff"
            p_raw["t_leg2_deboarded"] = float(sim_time)
            plan = p_raw.get("transfer_plan", {})
            self.telemetry.transfer_completed_2hop += 1
            walk_m = float(plan.get("transfer_walk_distance_m", plan.get("walk_distance_m", 0.0)))
            self.telemetry.transfer_walks_m.append(walk_m)
            self.telemetry.transfer_waits_s.append(float(p_raw.get("transfer_wait_s", 0.0)))

    def on_leg2_stranded(self, p_raw: dict, sim_time: float) -> None:
        if p_raw.get("transfer_stage") in ("waiting_leg2", "walking_transfer", "onboard_leg2"):
            p_raw["transfer_stage"] = "stranded_leg2"
            p_raw["t_leg2_stranded"] = float(sim_time)
            self.telemetry.transfer_leg2_stranded += 1

    def revert_unboarded_leg1(self, p_raw: dict) -> bool:
        """
        Reverts an unboarded waiting_leg1 passenger back to direct/fallback routing,
        restoring their true final destination fields and adjusting planned telemetry.
        """
        if p_raw.get("transfer_stage") != "waiting_leg1":
            return False
        if "_final_dest_node" in p_raw:
            p_raw["dest_node"] = p_raw.pop("_final_dest_node")
            p_raw["dest_xy"] = p_raw.pop("_final_dest_xy")
            p_raw["S_p_dropoff"] = p_raw.pop("_final_S_p_dropoff")
            p_raw["dropoff_walk_dists"] = p_raw.pop("_final_dropoff_walk_dists")
        p_raw["transfer_stage"] = "none"
        p_raw["routing_mode"] = "fallback"
        p_raw.pop("transfer_plan", None)
        self.telemetry.transfer_planned = max(0, self.telemetry.transfer_planned - 1)
        return True
