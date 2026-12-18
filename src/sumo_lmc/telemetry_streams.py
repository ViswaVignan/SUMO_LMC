"""
Disk-Streamed Fine-Grained Simulation Telemetry Writers (O(1) RAM).

Streams per-corridor-bin, per-step, per-vehicle-bin, per-vehicle-summary, and
per-passenger CSV / gzip-CSV records straight to disk so full distributions and
irrecoverable dispatch-time state (controller Omega_k(t), P_match, Pigouvian
subsidy, dispatch phase, co-rider overlap, and true spatial detour) are
preserved with negligible RAM overhead even at 100% Manhattan demand.
"""

from __future__ import annotations

import csv
import gzip
import math
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _pct(sorted_vals: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile (0 <= q <= 100) without NumPy dependency."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return float(sorted_vals[0])
    pos = (q / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo]) * (1.0 - frac) + float(sorted_vals[hi]) * frac


def _format_bin_slot(bin_idx: int) -> str:
    h_start = (bin_idx * 30) // 60
    m_start = (bin_idx * 30) % 60
    h_end = ((bin_idx + 1) * 30) // 60
    m_end = ((bin_idx + 1) * 30) % 60
    return f"{h_start:02d}:{m_start:02d} - {h_end:02d}:{m_end:02d}"


class DetailedTelemetryStreams:
    """Manages 5 streamed disk outputs alongside metrics_per_bin."""

    CORRIDOR_BIN_HEADERS: Tuple[str, ...] = (
        "bin_idx", "time_slot", "trunk_idx", "trunk_length_km", "trunk_edge_count",
        "historical_demand_share", "diurnal_intensity_factor",
        "mean_live_demand", "max_live_demand", "mean_eff_demand", "mean_eff_supply", "min_eff_supply",
        "mean_omega", "p10_omega", "p50_omega", "p90_omega", "min_omega", "max_omega",
        "mean_p_match", "p10_p_match", "p50_p_match", "min_p_match", "mean_pigouvian_subsidy",
        "pct_steps_undersupplied", "pct_steps_balanced", "pct_steps_oversupplied",
        "rebalance_in_count", "rebalance_out_count",
        "direct_matched_pax", "xfer_leg1_matched_pax", "xfer_leg2_matched_pax",
        "urn_ball_suppressed_steps",
    )

    STEP_HEADERS: Tuple[str, ...] = (
        "sim_time", "bin_idx",
        "new_requests", "waiting_pool_size", "waiting_leg2_count", "walking_transfer_count",
        "assigned_phase1_direct", "assigned_phase1_leg2", "assigned_phase2_xfer",
        "assigned_phase3_fallback", "assigned_rescue", "stale_releases", "rebalance_dispatches",
        "active_vehicles_on_road", "virtually_parked_idle", "virtually_parked_dwell",
        "vehicles_serving", "vehicles_solo", "vehicles_shared",
        "vehicles_pickup_empty", "vehicles_rebalancing", "vehicles_patrol",
        "step_total_vkt_km", "step_empty_vkt_km", "step_pax_km", "step_teleports",
        "mean_omega", "min_omega", "max_omega", "mean_p_match",
        "stressed_trunks", "balanced_trunks", "oversupplied_trunks",
        "step_compute_ms", "route_cache_hit_rate_pct",
    )

    VEHICLE_BIN_HEADERS: Tuple[str, ...] = (
        "bin_idx", "vid",
        "total_vkt_km", "loaded_vkt_km", "shared_vkt_km", "solo_vkt_km",
        "empty_pickup_vkt_km", "empty_rebalance_vkt_km", "empty_patrol_vkt_km", "pax_km",
        "pax_boarded", "pax_dropped", "stale_releases", "rebalance_dispatches",
        "serving_steps", "solo_steps", "shared_steps", "dispatch_pickup_steps",
        "rebalance_steps", "patrol_steps", "dwell_steps", "parked_idle_steps",
        "mean_occupancy", "max_occupancy",
    )

    VEHICLE_SUMMARY_HEADERS: Tuple[str, ...] = (
        "vid",
        "total_vkt_km", "loaded_vkt_km", "shared_vkt_km", "solo_vkt_km",
        "empty_pickup_vkt_km", "empty_rebalance_vkt_km", "empty_patrol_vkt_km",
        "empty_vkt_pct", "pax_km",
        "pax_served", "direct_served", "xfer_leg1_served", "xfer_leg2_served", "fallback_served",
        "stale_releases", "rebalance_dispatches", "teleports_count",
        "serving_steps", "solo_steps", "shared_steps", "occ2_steps", "occ3_steps", "occ4_steps",
        "dispatch_pickup_steps", "rebalance_steps", "patrol_steps", "dwell_steps", "parked_idle_steps",
        "utilization_pct", "mean_loaded_occupancy", "max_occupancy_seen",
    )

    PASSENGER_HEADERS: Tuple[str, ...] = (
        "pid", "origin_bin", "completion_bin", "status", "rejection_reason",
        "t_req", "t_assigned", "t_boarded", "t_dropped",
        "t_leg1_deboarded", "t_leg2_ready", "t_leg2_boarded", "t_rejected",
        "routing_mode", "dispatch_phase", "trunk_id", "hop2_trunk", "vehicle_id", "leg2_vehicle_id",
        "origin_node", "dest_node", "pickup_edge", "dropoff_edge",
        "transfer_egress_node", "transfer_access_node",
        "max_coriders", "shared_dist_m", "num_reassignments",
        "omega_at_assign", "p_match_at_assign", "pigouvian_subsidy_at_assign",
        "pickup_walk_m", "dropoff_walk_m", "transfer_walk_m",
        "wait_s", "assign_latency_s", "leg1_ivtt_s", "leg2_ivtt_s", "ivtt_s",
        "transfer_wait_s", "total_journey_s", "t_ideal_s", "ideal_dist_m", "inveh_dist_m",
        "spatial_detour_ratio", "time_detour_ratio",
    )

    def __init__(self, output_dir: str, prefix: str, vehicle_ids: Sequence[str]):
        os.makedirs(output_dir, exist_ok=True)
        self.output_dir = output_dir
        self.prefix = prefix
        self.vehicle_ids = sorted(str(v) for v in vehicle_ids)
        self.active_bin = 0
        self._closed = False
        self._written_pids: set[str] = set()

        self.corridor_bin_path = os.path.join(output_dir, f"corridor_bin_telemetry_{prefix}.csv")
        self.step_path = os.path.join(output_dir, f"step_telemetry_{prefix}.csv.gz")
        self.vehicle_bin_path = os.path.join(output_dir, f"vehicle_bin_telemetry_{prefix}.csv.gz")
        self.vehicle_summary_path = os.path.join(output_dir, f"vehicle_summary_{prefix}.csv")
        self.passenger_path = os.path.join(output_dir, f"passenger_telemetry_{prefix}.csv.gz")

        self._corr_f = open(self.corridor_bin_path, "w", encoding="utf-8", newline="")
        self._corr_w = csv.writer(self._corr_f)
        self._corr_w.writerow(self.CORRIDOR_BIN_HEADERS)

        self._step_f = gzip.open(self.step_path, "wt", encoding="utf-8", newline="", compresslevel=3)
        self._step_w = csv.writer(self._step_f)
        self._step_w.writerow(self.STEP_HEADERS)

        self._vbin_f = gzip.open(self.vehicle_bin_path, "wt", encoding="utf-8", newline="", compresslevel=3)
        self._vbin_w = csv.writer(self._vbin_f)
        self._vbin_w.writerow(self.VEHICLE_BIN_HEADERS)

        self._pax_f = gzip.open(self.passenger_path, "wt", encoding="utf-8", newline="", compresslevel=3)
        self._pax_w = csv.writer(self._pax_f)
        self._pax_w.writerow(self.PASSENGER_HEADERS)

        self._veh_tot: Dict[str, Dict[str, Any]] = {vid: self._new_veh_tot_acc() for vid in self.vehicle_ids}
        self._veh_bin: Dict[str, Dict[str, Any]] = {vid: self._new_veh_bin_acc() for vid in self.vehicle_ids}
        self._corr_bin: Dict[int, Dict[str, Any]] = {}

    @staticmethod
    def _new_veh_tot_acc() -> Dict[str, Any]:
        return {
            "total_vkt_km": 0.0, "loaded_vkt_km": 0.0, "shared_vkt_km": 0.0, "solo_vkt_km": 0.0,
            "empty_pickup_vkt_km": 0.0, "empty_rebalance_vkt_km": 0.0, "empty_patrol_vkt_km": 0.0,
            "pax_km": 0.0,
            "pax_served": 0, "direct_served": 0, "xfer_leg1_served": 0,
            "xfer_leg2_served": 0, "fallback_served": 0,
            "stale_releases": 0, "rebalance_dispatches": 0, "teleports_count": 0,
            "serving_steps": 0, "solo_steps": 0, "shared_steps": 0,
            "occ2_steps": 0, "occ3_steps": 0, "occ4_steps": 0,
            "dispatch_pickup_steps": 0, "rebalance_steps": 0, "patrol_steps": 0,
            "dwell_steps": 0, "parked_idle_steps": 0,
            "occ_sum_serving": 0, "max_occupancy_seen": 0,
        }

    @staticmethod
    def _new_veh_bin_acc() -> Dict[str, Any]:
        return {
            "total_vkt_km": 0.0, "loaded_vkt_km": 0.0, "shared_vkt_km": 0.0, "solo_vkt_km": 0.0,
            "empty_pickup_vkt_km": 0.0, "empty_rebalance_vkt_km": 0.0, "empty_patrol_vkt_km": 0.0,
            "pax_km": 0.0,
            "pax_boarded": 0, "pax_dropped": 0, "stale_releases": 0, "rebalance_dispatches": 0,
            "serving_steps": 0, "solo_steps": 0, "shared_steps": 0,
            "dispatch_pickup_steps": 0, "rebalance_steps": 0, "patrol_steps": 0,
            "dwell_steps": 0, "parked_idle_steps": 0,
            "occ_sum_serving": 0, "max_occupancy": 0,
        }

    def _ensure_vid(self, vid: str) -> None:
        if vid not in self._veh_tot:
            self.vehicle_ids.append(vid)
            self.vehicle_ids.sort()
            self._veh_tot[vid] = self._new_veh_tot_acc()
        if vid not in self._veh_bin:
            self._veh_bin[vid] = self._new_veh_bin_acc()

    def ensure_bin(self, bin_idx: int) -> None:
        if bin_idx != self.active_bin:
            self._flush_bin(self.active_bin)
            self.active_bin = bin_idx

    def record_vehicle_micro_vkt(
        self,
        vid: str,
        dist_km: float,
        n_onboard: int,
        has_assigned: bool,
        is_rebalancing: bool,
    ) -> None:
        if dist_km <= 0.0:
            return
        self._ensure_vid(vid)
        for acc in (self._veh_tot[vid], self._veh_bin[vid]):
            acc["total_vkt_km"] += dist_km
            if n_onboard > 0:
                acc["loaded_vkt_km"] += dist_km
                acc["pax_km"] += dist_km * n_onboard
                if n_onboard >= 2:
                    acc["shared_vkt_km"] += dist_km
                else:
                    acc["solo_vkt_km"] += dist_km
            elif is_rebalancing:
                acc["empty_rebalance_vkt_km"] += dist_km
            elif has_assigned:
                acc["empty_pickup_vkt_km"] += dist_km
            else:
                acc["empty_patrol_vkt_km"] += dist_km

    def record_vehicle_event(
        self,
        vid: str,
        event: str,
        mode: str = "",
        count: int = 1,
    ) -> None:
        if not vid:
            return
        self._ensure_vid(vid)
        vt = self._veh_tot[vid]
        vb = self._veh_bin[vid]
        if event == "board":
            vb["pax_boarded"] += count
        elif event == "drop":
            vb["pax_dropped"] += count
            vt["pax_served"] += count
            if mode == "direct":
                vt["direct_served"] += count
            elif mode == "xfer_leg1":
                vt["xfer_leg1_served"] += count
            elif mode in ("xfer_leg2", "transfer_2hop", "transfer"):
                vt["xfer_leg2_served"] += count
            elif mode == "fallback":
                vt["fallback_served"] += count
        elif event == "stale_release":
            vt["stale_releases"] += count
            vb["stale_releases"] += count
        elif event == "rebalance_dispatch":
            vt["rebalance_dispatches"] += count
            vb["rebalance_dispatches"] += count
        elif event == "teleport":
            vt["teleports_count"] += count

    def record_vehicle_step_state(self, vid: str, state: str, occupancy: int = 0) -> None:
        self._ensure_vid(vid)
        vt = self._veh_tot[vid]
        vb = self._veh_bin[vid]
        if state == "serving":
            vt["serving_steps"] += 1
            vb["serving_steps"] += 1
            vt["occ_sum_serving"] += occupancy
            vb["occ_sum_serving"] += occupancy
            if occupancy > vt["max_occupancy_seen"]:
                vt["max_occupancy_seen"] = occupancy
            if occupancy > vb["max_occupancy"]:
                vb["max_occupancy"] = occupancy
            if occupancy >= 2:
                vt["shared_steps"] += 1
                vb["shared_steps"] += 1
                if occupancy == 2:
                    vt["occ2_steps"] += 1
                elif occupancy == 3:
                    vt["occ3_steps"] += 1
                else:
                    vt["occ4_steps"] += 1
            else:
                vt["solo_steps"] += 1
                vb["solo_steps"] += 1
        elif state == "dispatch_pickup":
            vt["dispatch_pickup_steps"] += 1
            vb["dispatch_pickup_steps"] += 1
        elif state == "rebalancing":
            vt["rebalance_steps"] += 1
            vb["rebalance_steps"] += 1
        elif state == "patrol":
            vt["patrol_steps"] += 1
            vb["patrol_steps"] += 1
        elif state == "dwell":
            vt["dwell_steps"] += 1
            vb["dwell_steps"] += 1
        elif state == "parked_idle":
            vt["parked_idle_steps"] += 1
            vb["parked_idle_steps"] += 1

    def record_corridor_step(
        self,
        bin_idx: int,
        num_trunks: int,
        trunk_lengths_km: Dict[int, float],
        trunk_edge_counts: Dict[int, int],
        hist_shares: Dict[int, float],
        diurnal_intensity: float,
        live_demand: Dict[int, int],
        eff_demand: Dict[int, float],
        eff_supply: Dict[int, float],
        trunk_omega: Dict[int, float],
        trunk_p_match: Dict[int, float],
        trunk_subsidies: Dict[int, float],
        rebalance_in: Dict[int, int],
        rebalance_out: Dict[int, int],
        matched_counts: Dict[int, Tuple[int, int, int]],
        urn_suppressed_trunks: Sequence[int],
    ) -> None:
        self.ensure_bin(bin_idx)
        suppressed_set = set(urn_suppressed_trunks)
        all_trunks = sorted(
            set(range(num_trunks))
            | set(live_demand.keys())
            | set(eff_demand.keys())
            | set(eff_supply.keys())
            | set(trunk_omega.keys())
        )
        for tidx in all_trunks:
            acc = self._corr_bin.get(tidx)
            if acc is None:
                acc = {
                    "trunk_length_km": float(trunk_lengths_km.get(tidx, 0.0)),
                    "trunk_edge_count": int(trunk_edge_counts.get(tidx, 0)),
                    "hist_share": float(hist_shares.get(tidx, 0.0)),
                    "diurnal_sum": 0.0,
                    "steps": 0,
                    "live_d_sum": 0.0, "live_d_max": 0,
                    "eff_d_sum": 0.0, "eff_s_sum": 0.0, "eff_s_min": float("inf"),
                    "omegas": [], "p_matches": [], "subsidy_sum": 0.0,
                    "under_steps": 0, "bal_steps": 0, "over_steps": 0,
                    "reb_in": 0, "reb_out": 0,
                    "direct_m": 0, "leg1_m": 0, "leg2_m": 0,
                    "urn_suppressed": 0,
                }
                self._corr_bin[tidx] = acc
            acc["steps"] += 1
            acc["diurnal_sum"] += float(diurnal_intensity)
            ld = int(live_demand.get(tidx, 0))
            ed = float(eff_demand.get(tidx, float(ld)))
            es = float(eff_supply.get(tidx, 0.0))
            om = float(trunk_omega.get(tidx, 0.0))
            pm = float(trunk_p_match.get(tidx, 0.0))
            sub = float(trunk_subsidies.get(tidx, 0.0))
            acc["live_d_sum"] += ld
            if ld > acc["live_d_max"]:
                acc["live_d_max"] = ld
            acc["eff_d_sum"] += ed
            acc["eff_s_sum"] += es
            if es < acc["eff_s_min"]:
                acc["eff_s_min"] = es
            acc["omegas"].append(om)
            acc["p_matches"].append(pm)
            acc["subsidy_sum"] += sub
            if om > 0.15:
                acc["under_steps"] += 1
            elif om < -0.15:
                acc["over_steps"] += 1
            else:
                acc["bal_steps"] += 1
            acc["reb_in"] += int(rebalance_in.get(tidx, 0))
            acc["reb_out"] += int(rebalance_out.get(tidx, 0))
            dm, l1m, l2m = matched_counts.get(tidx, (0, 0, 0))
            acc["direct_m"] += int(dm)
            acc["leg1_m"] += int(l1m)
            acc["leg2_m"] += int(l2m)
            if tidx in suppressed_set:
                acc["urn_suppressed"] += 1

    def record_step_row(self, row: Sequence[Any]) -> None:
        if self._closed:
            return
        self._step_w.writerow(row)

    def record_passenger(self, p: Any, status: str, completion_bin: int) -> None:
        if self._closed:
            return
        pid = str(p.raw.get("id", ""))
        if not pid or pid in self._written_pids:
            return
        self._written_pids.add(pid)
        setattr(p, "_telemetry_written", True)

        t_req = float(p.raw.get("t_req", 0.0) or 0.0)
        origin_bin = min(47, max(0, int(t_req // 1800.0)))
        t_ideal = float(p.raw.get("T_ideal", 0.0) or 0.0)
        ideal_dist = float(p.raw.get("ideal_dist_m", 0.0) or 0.0)
        inveh_dist = float(getattr(p, "inveh_dist_m", 0.0) or 0.0)
        ivtt_s = float(getattr(p, "total_ivtt_s", 0.0) or 0.0)
        if ivtt_s <= 0.0 and p.t_boarded is not None:
            end_t = p.t_deboarded if p.t_deboarded is not None else p.t_completed
            if end_t is not None:
                ivtt_s = max(0.0, float(end_t) - float(p.t_boarded))

        spatial_detour = (inveh_dist / ideal_dist) if (ideal_dist > 1.0 and inveh_dist > 0.0) else 0.0
        time_detour = (ivtt_s / t_ideal) if (t_ideal > 0.0 and ivtt_s > 0.0) else 0.0
        wait_s = (
            max(0.0, float(p.t_boarded) - t_req)
            if p.t_boarded is not None
            else (max(0.0, float(p.t_rejected) - t_req) if getattr(p, "t_rejected", None) is not None else "")
        )
        assign_lat = (
            max(0.0, float(p.t_assigned) - t_req)
            if p.t_assigned is not None
            else ""
        )
        total_journey = (
            max(0.0, float(p.t_completed) - t_req)
            if p.t_completed is not None
            else ""
        )

        plan = p.raw.get("transfer_plan") or {}
        t_leg1_deb = p.raw.get("t_leg1_deboarded", "")
        t_leg2_rdy = p.raw.get("t_transfer_ready", "")
        t_leg2_brd = p.raw.get("t_leg2_boarded", "")
        xfer_walk_m = float(plan.get("transfer_walk_distance_m", plan.get("walk_distance_m", 0.0)) or 0.0)
        xfer_wait_s = float(p.raw.get("transfer_wait_s", 0.0) or 0.0)
        leg1_ivtt = float(getattr(p, "leg1_ivtt_s", 0.0) or 0.0)
        leg2_ivtt = max(0.0, ivtt_s - leg1_ivtt) if (leg1_ivtt > 0.0 and ivtt_s > 0.0) else 0.0

        self._pax_w.writerow([
            pid,
            origin_bin,
            completion_bin,
            status,
            getattr(p, "rejection_reason", "") or "",
            round(t_req, 1),
            round(p.t_assigned, 1) if p.t_assigned is not None else "",
            round(p.t_boarded, 1) if p.t_boarded is not None else "",
            round(p.t_deboarded, 1) if p.t_deboarded is not None else "",
            round(float(t_leg1_deb), 1) if t_leg1_deb != "" else "",
            round(float(t_leg2_rdy), 1) if t_leg2_rdy != "" else "",
            round(float(t_leg2_brd), 1) if t_leg2_brd != "" else "",
            round(float(p.t_rejected), 1) if getattr(p, "t_rejected", None) is not None else "",
            p.raw.get("routing_mode", "") or "",
            getattr(p, "dispatch_phase", "") or "",
            getattr(p, "assigned_trunk_id", "") if getattr(p, "assigned_trunk_id", None) is not None else "",
            plan.get("hop2_trunk", ""),
            p.assigned_vehicle or p.raw.get("_leg1_vehicle", "") or "",
            getattr(p, "leg2_vehicle_id", "") or "",
            p.raw.get("origin_node", ""),
            p.raw.get("dest_node", ""),
            p.pickup_edge or "",
            p.dropoff_edge or "",
            plan.get("transfer_egress_node", ""),
            plan.get("transfer_access_node", ""),
            int(getattr(p, "max_coriders", 0) or 0),
            round(float(getattr(p, "shared_dist_m", 0.0) or 0.0), 1),
            int(getattr(p, "num_reassignments", 0) or 0),
            round(float(getattr(p, "omega_at_assign", 0.0)), 4) if getattr(p, "omega_at_assign", None) is not None else "",
            round(float(getattr(p, "p_match_at_assign", 0.0)), 4) if getattr(p, "p_match_at_assign", None) is not None else "",
            round(float(getattr(p, "pigouvian_subsidy_at_assign", 0.0)), 3) if getattr(p, "pigouvian_subsidy_at_assign", None) is not None else "",
            round(float(getattr(p, "pickup_walk_m", 0.0) or 0.0), 1),
            round(float(getattr(p, "dropoff_walk_m", 0.0) or 0.0), 1),
            round(xfer_walk_m, 1) if xfer_walk_m > 0.0 else 0.0,
            round(wait_s, 1) if wait_s != "" else "",
            round(assign_lat, 1) if assign_lat != "" else "",
            round(leg1_ivtt, 1),
            round(leg2_ivtt, 1),
            round(ivtt_s, 1),
            round(xfer_wait_s, 1),
            round(total_journey, 1) if total_journey != "" else "",
            round(t_ideal, 1),
            round(ideal_dist, 1),
            round(inveh_dist, 1),
            round(spatial_detour, 3) if spatial_detour > 0.0 else "",
            round(time_detour, 3) if time_detour > 0.0 else "",
        ])

    def _flush_bin(self, bin_idx: int) -> None:
        if self._closed or bin_idx < 0:
            return
        slot_str = _format_bin_slot(bin_idx)
        for tidx in sorted(self._corr_bin.keys()):
            acc = self._corr_bin[tidx]
            steps = max(1, acc["steps"])
            om_s = sorted(acc["omegas"])
            pm_s = sorted(acc["p_matches"])
            self._corr_w.writerow([
                bin_idx, slot_str, tidx,
                round(acc["trunk_length_km"], 3),
                acc["trunk_edge_count"],
                round(acc["hist_share"], 5),
                round(acc["diurnal_sum"] / steps, 4),
                round(acc["live_d_sum"] / steps, 3),
                acc["live_d_max"],
                round(acc["eff_d_sum"] / steps, 3),
                round(acc["eff_s_sum"] / steps, 3),
                round(acc["eff_s_min"], 3) if acc["eff_s_min"] < float("inf") else 0.0,
                round(sum(om_s) / len(om_s), 4) if om_s else 0.0,
                round(_pct(om_s, 10.0), 4),
                round(_pct(om_s, 50.0), 4),
                round(_pct(om_s, 90.0), 4),
                round(om_s[0], 4) if om_s else 0.0,
                round(om_s[-1], 4) if om_s else 0.0,
                round(sum(pm_s) / len(pm_s), 4) if pm_s else 0.0,
                round(_pct(pm_s, 10.0), 4),
                round(_pct(pm_s, 50.0), 4),
                round(pm_s[0], 4) if pm_s else 0.0,
                round(acc["subsidy_sum"] / steps, 3),
                round(acc["under_steps"] / steps * 100.0, 2),
                round(acc["bal_steps"] / steps * 100.0, 2),
                round(acc["over_steps"] / steps * 100.0, 2),
                acc["reb_in"],
                acc["reb_out"],
                acc["direct_m"],
                acc["leg1_m"],
                acc["leg2_m"],
                acc["urn_suppressed"],
            ])
        self._corr_bin.clear()
        self._corr_f.flush()

        for vid in self.vehicle_ids:
            vb = self._veh_bin[vid]
            m_occ = (vb["occ_sum_serving"] / vb["serving_steps"]) if vb["serving_steps"] > 0 else 0.0
            self._vbin_w.writerow([
                bin_idx, vid,
                round(vb["total_vkt_km"], 3),
                round(vb["loaded_vkt_km"], 3),
                round(vb["shared_vkt_km"], 3),
                round(vb["solo_vkt_km"], 3),
                round(vb["empty_pickup_vkt_km"], 3),
                round(vb["empty_rebalance_vkt_km"], 3),
                round(vb["empty_patrol_vkt_km"], 3),
                round(vb["pax_km"], 3),
                vb["pax_boarded"],
                vb["pax_dropped"],
                vb["stale_releases"],
                vb["rebalance_dispatches"],
                vb["serving_steps"],
                vb["solo_steps"],
                vb["shared_steps"],
                vb["dispatch_pickup_steps"],
                vb["rebalance_steps"],
                vb["patrol_steps"],
                vb["dwell_steps"],
                vb["parked_idle_steps"],
                round(m_occ, 3),
                vb["max_occupancy"],
            ])
            self._veh_bin[vid] = self._new_veh_bin_acc()
        self._vbin_f.flush()
        self._step_f.flush()
        self._pax_f.flush()

    def close(self, passengers: Sequence[Any] = ()) -> None:
        if self._closed:
            return
        for p in passengers:
            pid = str(p.raw.get("id", ""))
            if not pid or pid in self._written_pids:
                continue
            if p.completed:
                st = "completed"
            elif p.rejected:
                st = "rejected"
            elif p.assigned or p.t_boarded is not None:
                st = "in_transit_pending"
            else:
                st = "pending"
            self.record_passenger(p, status=st, completion_bin=self.active_bin)

        self._flush_bin(self.active_bin)

        with open(self.vehicle_summary_path, "w", encoding="utf-8", newline="") as vf:
            vw = csv.writer(vf)
            vw.writerow(self.VEHICLE_SUMMARY_HEADERS)
            for vid in self.vehicle_ids:
                vt = self._veh_tot[vid]
                tot_vkt = vt["total_vkt_km"]
                loaded_vkt = vt["loaded_vkt_km"]
                emp_vkt = vt["empty_pickup_vkt_km"] + vt["empty_rebalance_vkt_km"] + vt["empty_patrol_vkt_km"]
                emp_pct = (emp_vkt / tot_vkt * 100.0) if tot_vkt > 1e-9 else 0.0
                tot_steps = (
                    vt["serving_steps"] + vt["dispatch_pickup_steps"]
                    + vt["rebalance_steps"] + vt["patrol_steps"]
                    + vt["dwell_steps"] + vt["parked_idle_steps"]
                )
                util_pct = (
                    (vt["serving_steps"] + vt["dispatch_pickup_steps"]) / tot_steps * 100.0
                    if tot_steps > 0 else 0.0
                )
                mean_occ = (vt["pax_km"] / loaded_vkt) if loaded_vkt > 1e-9 else (
                    (vt["occ_sum_serving"] / vt["serving_steps"]) if vt["serving_steps"] > 0 else 0.0
                )
                vw.writerow([
                    vid,
                    round(tot_vkt, 3),
                    round(loaded_vkt, 3),
                    round(vt["shared_vkt_km"], 3),
                    round(vt["solo_vkt_km"], 3),
                    round(vt["empty_pickup_vkt_km"], 3),
                    round(vt["empty_rebalance_vkt_km"], 3),
                    round(vt["empty_patrol_vkt_km"], 3),
                    round(emp_pct, 2),
                    round(vt["pax_km"], 3),
                    vt["pax_served"],
                    vt["direct_served"],
                    vt["xfer_leg1_served"],
                    vt["xfer_leg2_served"],
                    vt["fallback_served"],
                    vt["stale_releases"],
                    vt["rebalance_dispatches"],
                    vt["teleports_count"],
                    vt["serving_steps"],
                    vt["solo_steps"],
                    vt["shared_steps"],
                    vt["occ2_steps"],
                    vt["occ3_steps"],
                    vt["occ4_steps"],
                    vt["dispatch_pickup_steps"],
                    vt["rebalance_steps"],
                    vt["patrol_steps"],
                    vt["dwell_steps"],
                    vt["parked_idle_steps"],
                    round(util_pct, 2),
                    round(mean_occ, 3),
                    vt["max_occupancy_seen"],
                ])

        self._corr_f.close()
        self._step_f.close()
        self._vbin_f.close()
        self._pax_f.close()
        self._closed = True
