#!/usr/bin/env python3
"""
file2.py — Dynamic TraCI simulation engine for the Last Mile Assignment Model

This version adds the missing pickup/dropoff transition logic that was
preventing passengers from ever being marked as onboard or completed.

Key changes from previous draft
-------------------------------
1. New function: detect_pickups_and_dropoffs()
   At every delta_t step, for every vehicle in the simulation:
   - If the vehicle's current edge matches an assigned passenger's
     pickup_edge, transition that passenger from `assigned_passengers`
     to `onboard_passengers`. (ghost-passenger boarding)
   - If the vehicle's current edge matches an onboard passenger's
     dropoff_edge, remove them from `onboard_passengers` and mark
     `Passenger.completed = True` with a timestamp.

2. Verbose print statements throughout the main loop so the operator
   can watch every batch's: new arrivals, active pool, rejections,
   assignments, boardings, and dropoffs in real time.

3. Immortality / route-extension logic is unchanged — the trace XML
   confirmed it works (vehicles stay alive past horizon).

4. Greedy assignment / cost evaluation / subset sampling unchanged.

5. The Passenger dataclass gains two fields: `completed` and
   `t_completed`, used by the new transition logic and the summary.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Set
import xml.etree.ElementTree as ET

import sumolib

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))

USE_GUI = False

if USE_GUI:
    import traci
else:
    import libsumo as traci


import argparse
_parser = argparse.ArgumentParser(description="24-Hour Last Mile Simulation Engine")
_parser.add_argument("--state-file", default=None, help="Path to simulation_state.jsonl or .json")
_parser.add_argument("--soft-routes-file", default=None, help="Path to dynamic_soft_routes.json or 'none' for No-Corridor baseline")
_parser.add_argument("--overlay-file", default=None, help="Path to dynamic_soft_routes_overlay.json")
_parser.add_argument("--demand-index-file", default=None, help="Path to *_demand_index.json metadata")
_parser.add_argument("--net-xml", default=None, help="Map-generic SUMO .net.xml path override")
_parser.add_argument("--lscc-edges", default=None, help="Map-generic LSCC edges JSON path override")
_parser.add_argument("--results-dir", default=None, help="Directory to save results")
_parser.add_argument("--prefix", default="nlp", help="Model prefix (nlp, toposcan, markov, spatial_bpe, no_corridor)")
_parser.add_argument("--day", default="Tuesday", help="Day name (Tuesday or Saturday)")
_parser.add_argument("--horizon", type=int, default=None, help="Override simulation horizon (s)")
_parser.add_argument("--fleet-size", type=int, default=None, help="Override fleet size (e.g. 300 for 10 percent capacity)")
_parser.add_argument("--dispatch-mode", default="boltzmann", choices=["boltzmann", "greedy_first"], help="Dispatch strategy: boltzmann or greedy_first")
_parser.add_argument("--no-predictive-dispatch", action="store_true", help="Deprecated no-op flag retained for CLI compatibility")
_parser.add_argument("--disable-transfers", action="store_true", help="Disable Stage-2 Layer-2 transfers (1-hop ablation)")
_parser.add_argument("--disable-rebalancing", action="store_true", help="Disable Omega_k(t) empty vehicle rebalancing")
_parser.add_argument("--dwell-time-s", type=float, default=0.0, help="Curb boarding/deboarding dwell time per stop (s)")
_parser.add_argument("--seed", type=int, default=42, help="Random seed for Python, NumPy, and SUMO")
_parser.add_argument("--max-subset-size", type=int, default=2, choices=[1, 2, 3, 4], help="Maximum pooling subset size k (default: 2)")
_args, _ = _parser.parse_known_args()

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(_SCRIPT_DIR, "../../.."))
_SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np
from sumo_lmc.equilibrium_balancer import (
    BoundedRouteCache,
    CorridorEquilibriumController,
    StreamingPassengerLoader,
    TransferExecutionStateMachine,
    TransferTelemetry,
    evict_passenger_heavy_fields,
)
from sumo_lmc.transfer_overlay import TransferOverlayRouter
from sumo_lmc.corridor_geometry import extract_edge_geometry_from_net
from sumo_lmc.telemetry_streams import DetailedTelemetryStreams

MODEL_PREFIX = _args.prefix
DAY_NAME = _args.day
OVERRIDE_HORIZON = _args.horizon
OVERRIDE_FLEET_SIZE = _args.fleet_size
RANDOM_SEED = int(_args.seed)
DWELL_TIME_S = max(0.0, float(_args.dwell_time_s))
DISABLE_TRANSFERS = bool(_args.disable_transfers)
DISABLE_REBALANCING = bool(_args.disable_rebalancing)

STATE_FILE = os.path.abspath(_args.state_file) if _args.state_file else os.path.join(_SCRIPT_DIR, f"simulation_state_{MODEL_PREFIX}.json")
NET_FILE = os.path.abspath(_args.net_xml) if _args.net_xml else os.path.join(PROJECT_ROOT, "configs/manhattan_clean.net.xml")
LSCC_FILE = os.path.abspath(_args.lscc_edges) if _args.lscc_edges else os.path.join(PROJECT_ROOT, "configs/lscc_edges.json")
if _args.soft_routes_file is not None and _args.soft_routes_file.strip().lower() in ("none", ""):
    SOFT_ROUTES_FILE = None
elif _args.soft_routes_file:
    SOFT_ROUTES_FILE = os.path.abspath(_args.soft_routes_file)
else:
    SOFT_ROUTES_FILE = os.path.join(_SCRIPT_DIR, f"dynamic_soft_routes_{MODEL_PREFIX}.json")
DEMAND_INDEX_FILE = os.path.abspath(_args.demand_index_file) if _args.demand_index_file else None
RESULTS_DIR = os.path.abspath(_args.results_dir) if _args.results_dir else os.path.join(_SCRIPT_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

_dynamic_soft_routes = {}
_dynamic_transfer_overlay = {}
_transfer_router: Optional[TransferOverlayRouter] = None
_equilibrium_controller: Optional[CorridorEquilibriumController] = None
_transfer_telemetry = TransferTelemetry()
_transfer_sm = TransferExecutionStateMachine(_transfer_telemetry)
_edge_lengths: Dict[str, float] = {}
_edge_midpoints: Dict[str, Tuple[float, float]] = {}
_logical_transfer_walkers: Dict[str, float] = {}
_registered_edge_routes: Set[str] = set()
_FALLBACK_SAFE_EDGE = None   # Populated at init from _far_edge_candidates; replaces hardcoded edge IDs

# ── Virtual / Logical Passenger Model Toggle ─────────────────────────────────
# When False, passengers are tracked entirely in Python memory using a
# state machine (walking_to_pickup → waiting_at_pickup → onboard →
# walking_to_dropoff → completed) instead of spawning TraCI person entities.
# This eliminates SUMO pedestrian physics bottlenecks while maintaining
# accurate timing using pre-computed network walking distances.
# When True, the legacy traci.person.add() physical walking model is used.
USE_PHYSICAL_PASSENGERS = False
WALKING_SPEED_M_S = 1.24  # Harmonized pedestrian walking speed (m/s)

# ── Trunk Edge Index: edge_id → set of trunk indices for O(1) lookup ──
# Rebuilt every time the 30-min bin changes. Allows instant answers to:
#   "Is this vehicle/passenger on an active soft route trunk?"
_trunk_edge_index: Dict[str, Set[int]] = {}   # edge_id → {trunk_idx, ...}
_trunk_edge_pos: Dict[Tuple[int, str], int] = {}  # (trunk_idx, edge_id) → earliest edge position along trunk
_trunk_edge_index_bin: str = ""                # which bin the index was built for

EMPTY_VEHICLE_MAX_PICKUP_M = 2000.0
EMPTY_VEHICLE_DOWNSTREAM_MAX_PICKUP_M = 1000.0
LEG2_RESCUE_MAX_PICKUP_M = 2500.0
SIGNALIZED_PICKUP_SPEED_MPS = 5.0

TRUNK_PROXIMITY_M = 500.0  # metres — vehicles within this distance of a trunk edge count as "on trunk"

# ── V3 Game-Theoretic Constants ──────────────────────────────────────────────
# These implement the economic models from soft_routes_architecture_v3.tex
VOT = 0.50              # Value of Time ($/second) — driver's time cost
C_OP = 0.30             # Operating cost ($/km) — fuel + wear per km
CATCHMENT_RADIUS_M = 500.0  # Spatial Catchment Buffer radius (metres) for passenger walk flexibility
PIGOUVIAN_BASE = 2.0    # Base surge bonus scaling factor ($)
PIGOUVIAN_EXPO = 2.0    # Exponent for surge bonus curve (quadratic scaling)

# ── V3 Per-Trunk Supply/Demand State ─────────────────────────────────────────
# Rebuilt every step: tracks real-time D_i and S_i for each trunk index
_trunk_demand: Dict[int, int] = {}   # trunk_idx → count of unassigned passengers in catchment
_trunk_supply: Dict[int, int] = {}   # trunk_idx → count of vehicles on/approaching trunk

# ── Streamed Fine-Grained Telemetry State ────────────────────────────────────
_telemetry_streams: Optional[DetailedTelemetryStreams] = None
_last_trunk_eff_demand: Dict[int, float] = {}
_last_trunk_eff_supply: Dict[int, float] = {}
_last_trunk_omega: Dict[int, float] = {}
_last_trunk_p_match: Dict[int, float] = {}
_last_trunk_subsidies: Dict[int, float] = {}
_last_urn_suppressed: List[int] = []
_last_matched_by_trunk: Dict[int, Tuple[int, int, int]] = {}
_last_phase_counts: Dict[str, int] = {
    "phase1_direct": 0,
    "phase1_leg2": 0,
    "phase2_xfer": 0,
    "phase3_fallback": 0,
    "rescue": 0,
}
_last_rebalance_in: Dict[int, int] = {}
_last_rebalance_out: Dict[int, int] = {}
_last_rebalance_dispatches: int = 0
_last_stale_releases: int = 0


def _emit_terminal_passenger(p: "Passenger", sim_time: float, status: str) -> None:
    """Flush a passenger's complete telemetry row to disk before raw field eviction."""
    if _telemetry_streams is None:
        return
    cbin = min(47, max(0, int((sim_time % 86400) // 1800)))
    _telemetry_streams.record_passenger(p, status=status, completion_bin=cbin)


def _accumulate_micro_vkt(
    vehicles: Dict[str, "VehicleState"],
    passengers_by_id: Dict[str, "Passenger"],
    metrics_accum: Optional[Dict[str, Any]],
    micro_dt: float,
) -> Tuple[float, float, float]:
    """Accumulate fleet VKT, empty/rebalance/patrol breakdown, co-rider stats & spatial distance."""
    step_vkt_km = 0.0
    step_empty_vkt_km = 0.0
    step_pax_km = 0.0

    for _vid, _veh in vehicles.items():
        if getattr(_veh, "is_virtually_parked", False):
            continue
        try:
            dist_m = max(0.0, float(traci.vehicle.getSpeed(_vid))) * micro_dt
        except Exception:
            dist_m = 0.0
        dist_km = dist_m / 1000.0
        step_vkt_km += dist_km

        n_onb = len(_veh.onboard_passengers)
        is_reb = bool(getattr(_veh, "is_rebalancing", False))
        has_asgn = bool(_veh.assigned_passengers)

        if metrics_accum is not None:
            metrics_accum["total_vkt_km"] += dist_km
            if n_onb == 0:
                metrics_accum["empty_vkt_km"] += dist_km
                if is_reb:
                    metrics_accum["rebalance_vkt_km"] = metrics_accum.get("rebalance_vkt_km", 0.0) + dist_km
                elif not has_asgn:
                    metrics_accum["patrol_vkt_km"] = metrics_accum.get("patrol_vkt_km", 0.0) + dist_km
            else:
                metrics_accum["pax_km"] += dist_km * n_onb
                if n_onb >= 2:
                    metrics_accum["shared_vkt_km"] = metrics_accum.get("shared_vkt_km", 0.0) + dist_km
                else:
                    metrics_accum["solo_vkt_km"] = metrics_accum.get("solo_vkt_km", 0.0) + dist_km

        if n_onb == 0:
            step_empty_vkt_km += dist_km
        else:
            step_pax_km += dist_km * n_onb
            coriders = max(0, n_onb - 1)
            for _pid in _veh.onboard_passengers:
                _p = passengers_by_id.get(_pid)
                if _p is not None:
                    _p.inveh_dist_m += dist_m
                    if coriders > _p.max_coriders:
                        _p.max_coriders = coriders
                    if n_onb >= 2:
                        _p.shared_dist_m += dist_m

        if _telemetry_streams is not None:
            _telemetry_streams.record_vehicle_micro_vkt(
                _vid, dist_km, n_onb, has_asgn, is_reb
            )

    return step_vkt_km, step_empty_vkt_km, step_pax_km


def compute_market_disequilibrium(demand: int, supply: int) -> float:
    """
    Market Disequilibrium Index Ω_i = (D_i - S_i) / (D_i + S_i)
    
    Bounded on [-1, 1]:
      Ω → +1: Extreme undersupply (max stress, demand >> supply)
      Ω → -1: Severe oversupply (dead zone, supply >> demand)
      Ω =  0: Perfect equilibrium (no intervention needed)
    
    Returns 0.0 if both D and S are zero (no activity on this trunk).
    """
    total = demand + supply
    if total == 0:
        return 0.0
    return (demand - supply) / total


def compute_urn_ball_match_probability(demand: int, supply: int) -> float:
    """
    Urn-Ball (Cobb-Douglas) matching function:
      P(match) = 1 - e^(-D / (S + 1))
    
    Models the probability that a vehicle on this trunk will successfully
    match with a passenger. As supply increases, the probability drops
    logarithmically, achieving a natural Wardrop User Equilibrium.
    """
    if demand <= 0:
        return 0.0
    return 1.0 - math.exp(-demand / (supply + 1))


def compute_gtc(travel_time: float, distance_m: float) -> float:
    """
    Generalized Travel Cost (GTC):
      GTC = VoT × TravelTime + C_op × Distance_km
    
    Incorporates localized traffic congestion by weighting time alongside
    distance. Vehicles will prefer slightly longer but faster freeways
    over congested gridlock.
    """
    return VOT * travel_time + C_OP * (distance_m / 1000.0)


def compute_pigouvian_subsidy(omega: float) -> float:
    """
    Pigouvian Subsidy B(Ω_i) — Surge Pricing Bonus.
    
    Solves the Principal-Agent problem: compensates the driver for the
    positive externality of balancing the network.
    
    B(Ω) = PIGOUVIAN_BASE × max(0, Ω)^PIGOUVIAN_EXPO
    
    Only active when Ω > 0 (route is stressed / undersupplied).
    When Ω ≤ 0 (oversupplied or balanced), B = 0 — no subsidy needed.
    """
    if omega <= 0.0:
        return 0.0
    return PIGOUVIAN_BASE * (omega ** PIGOUVIAN_EXPO)

def _rebuild_trunk_edge_index(current_bin: str):
    """Rebuild the inverted edge→trunk index when the 30-min bin changes."""
    global _trunk_edge_index, _trunk_edge_pos, _trunk_edge_index_bin
    if current_bin == _trunk_edge_index_bin:
        return  # already up to date
    _trunk_edge_index = {}
    _trunk_edge_pos = {}
    trunks = _dynamic_soft_routes.get(current_bin, [])
    for trunk_idx, trunk in enumerate(trunks):
        for edge_pos, edge_id in enumerate(trunk):
            _trunk_edge_index.setdefault(edge_id, set()).add(trunk_idx)
            _trunk_edge_pos.setdefault((trunk_idx, edge_id), edge_pos)
    _trunk_edge_index_bin = current_bin

HEATUP_SEC = 900.0  # 15-minute physical fleet warm-up to proactively distribute vehicles

# Timestamped output files so each run is preserved
from datetime import datetime as _dt
_RUN_STAMP = _dt.now().strftime("%Y%m%d_%H%M%S")
TRACE_XML_FILE = os.path.join(RESULTS_DIR, f"simulation_trace_{MODEL_PREFIX}_{_RUN_STAMP}.xml")
SUMMARY_MD_FILE = os.path.join(RESULTS_DIR, f"simulation_summary_{MODEL_PREFIX}_{_RUN_STAMP}.md")

N_SUBSETS_DEFAULT = 100
MAX_STOP_CHOICES_PER_TYPE = 2
MAX_EXACT_SUBSET_SIZE  = _args.max_subset_size if hasattr(_args, "max_subset_size") and _args.max_subset_size is not None else 2
print(f"[CONFIG] Engine MAX_EXACT_SUBSET_SIZE={MAX_EXACT_SUBSET_SIZE}, SEED={RANDOM_SEED}, DWELL={DWELL_TIME_S}s, DISABLE_TRANSFERS={DISABLE_TRANSFERS}")

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

_log_file = None
def log_detail(*args, **kwargs):
    if _log_file is not None:
        print(*args, file=_log_file, **kwargs)

_route_cache = BoundedRouteCache(max_size=50_000)
_node_to_edge_cache: Dict[str, str] = {}
_reduced_choices_cache: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
_blacklisted_edges: set = set()


def ensure_static_edge_route(edge_id: str) -> str:
    """Reusable static per-edge TraCI route ID (prevents C++ route-table memory leaks)."""
    r_id = f"r_edge_{edge_id}"
    if edge_id not in _registered_edge_routes:
        try:
            traci.route.add(r_id, [edge_id])
        except Exception:
            pass
        _registered_edge_routes.add(edge_id)
    return r_id




# ============================================================
# DATA CLASSES
# ============================================================

@dataclass
class Passenger:
    raw: Dict[str, Any]
    assigned: bool = False
    rejected: bool = False
    completed: bool = False              # NEW: dropped off successfully
    evacuated: bool = False              # NEW: aborted mid-ride
    wait_remaining: float = 0.0
    pickup_edge: Optional[str] = None
    dropoff_edge: Optional[str] = None
    pickup_node: Optional[str] = None
    dropoff_node: Optional[str] = None
    assigned_vehicle: Optional[str] = None
    pickup_time_est: Optional[float] = None
    t_assigned: Optional[float] = None    # NEW: when assigned (sim seconds)
    t_pickup_veh_arrived: Optional[float] = None # NEW: when vehicle arrived at pickup edge
    t_boarded: Optional[float] = None     # NEW: when boarded
    t_deboarded: Optional[float] = None   # NEW: when dropped off at curb (pure in-vehicle time ends)
    t_completed: Optional[float] = None   # NEW: when finished walking to final destination
    rejection_reason: Optional[str] = None
    fail_reason: str = "no_vehicles_nearby"  # Tracks why they were ignored in recent steps
    # ── Logical Passenger Model fields ────────────────────────────────────
    # These track the passenger's state purely in Python memory when
    # USE_PHYSICAL_PASSENGERS is False, bypassing TraCI pedestrian physics.
    is_logical: bool = not USE_PHYSICAL_PASSENGERS
    logical_state: str = "inactive"      # Values: "inactive", "walking_to_pickup",
                                          #   "waiting_at_pickup", "onboard",
                                          #   "walking_transfer", "waiting_leg2",
                                          #   "walking_to_dropoff", "completed"
    pickup_ready_time: Optional[float] = None   # sim time when passenger arrives at pickup edge
    dropoff_complete_time: Optional[float] = None  # sim time when passenger finishes walking to final dest
    t_boarded_leg1: Optional[float] = None
    t_boarded_current_leg: Optional[float] = None
    leg1_ivtt_s: float = 0.0
    total_ivtt_s: float = 0.0
    total_walk_m: float = 0.0
    inveh_dist_m: float = 0.0
    shared_dist_m: float = 0.0
    max_coriders: int = 0
    num_reassignments: int = 0
    dispatch_phase: Optional[str] = None
    assigned_trunk_id: Optional[int] = None
    leg2_vehicle_id: Optional[str] = None
    omega_at_assign: Optional[float] = None
    p_match_at_assign: Optional[float] = None
    pigouvian_subsidy_at_assign: Optional[float] = None
    pickup_walk_m: float = 0.0
    dropoff_walk_m: float = 0.0
    t_rejected: Optional[float] = None

    @property
    def group_id(self) -> int:
        """Group ID from the original taxi trip. Passengers sharing the same
        group_id came from the same CSV row (same pickup, same destination)."""
        return int(self.raw.get("group_id", -1))


@dataclass
class VehicleState:
    vid: str
    capacity: int
    delta_max: float
    cost_per_km: float
    speed_m_s: float
    delta_used: float = 0.0
    onboard_passengers: List[str] = field(default_factory=list)
    assigned_passengers: List[str] = field(default_factory=list)
    completed_passengers: List[str] = field(default_factory=list)
    evacuated_passengers: List[str] = field(default_factory=list)
    current_route: List[str] = field(default_factory=list)
    planned_route: List[str] = field(default_factory=list)
    immortality_until: float = 0.0
    current_destination: Optional[str] = None
    last_road_id: Optional[str] = None   # edge at previous step, for traversal detection
    active_bin: Optional[str] = None     # used for seamless trunk switching (locking vehicle to bin)
    is_virtually_parked: bool = False    # pulled off-road at pickup curb waiting for walking passenger
    park_edge: Optional[str] = None      # edge where vehicle is parked off-road
    park_resume_time: Optional[float] = None # sim time when vehicle should respawn and board passenger
    park_waiting_pids: List[str] = field(default_factory=list) # passenger IDs being waited for
    park_timestamp: float = 0.0
    rebalance_target_trunk: Optional[int] = None
    is_rebalancing: bool = False
    park_is_dwell: bool = False
    leg1_dropped_count: int = 0
    planned_event_order: List[Tuple[str, str]] = field(default_factory=list)
    last_route_index: int = -1
    last_route_sig: Tuple[str, str, int] = ("", "", 0)


def _reset_route_tracking(veh: VehicleState) -> None:
    veh.last_route_index = -1
    veh.last_route_sig = ("", "", 0)


def _build_ordered_waypoints(
    veh: VehicleState,
    passengers_by_id: Dict[str, Passenger],
    exclude_edge: Optional[str] = None,
) -> List[str]:
    """
    Constructs the ordered stop edge sequence for *veh* from veh.planned_event_order,
    dropping stale/completed events and ensuring onboard dropoffs precede any newly
    appended pickups.
    """
    need_pickup: Dict[str, Passenger] = {}
    for pid in veh.assigned_passengers:
        p = passengers_by_id.get(pid)
        if p is not None and not p.completed and not p.rejected and p.pickup_edge:
            need_pickup[pid] = p

    need_dropoff: Dict[str, Passenger] = {}
    for pid in list(veh.onboard_passengers) + list(veh.assigned_passengers):
        p = passengers_by_id.get(pid)
        if p is not None and not p.completed and not p.rejected and p.dropoff_edge:
            need_dropoff[pid] = p

    filtered_order: List[Tuple[str, str]] = []
    seen_events: Set[Tuple[str, str]] = set()
    picked_or_onboard: Set[str] = set(veh.onboard_passengers)

    for et, pid in list(getattr(veh, "planned_event_order", ()) or ()):
        if (et, pid) in seen_events:
            continue
        if et == "P" and pid in need_pickup:
            filtered_order.append(("P", pid))
            seen_events.add(("P", pid))
            picked_or_onboard.add(pid)
        elif et == "D" and pid in need_dropoff:
            if pid in need_pickup and pid not in picked_or_onboard:
                continue
            filtered_order.append(("D", pid))
            seen_events.add(("D", pid))

    # Append missing pending stops safely: onboard dropoffs first, then new pickups, then dropoffs
    for pid in veh.onboard_passengers:
        if pid in need_dropoff and ("D", pid) not in seen_events:
            filtered_order.append(("D", pid))
            seen_events.add(("D", pid))
    for pid in veh.assigned_passengers:
        if pid in need_pickup and ("P", pid) not in seen_events:
            filtered_order.append(("P", pid))
            seen_events.add(("P", pid))
    for pid in veh.assigned_passengers:
        if pid in need_dropoff and ("D", pid) not in seen_events:
            filtered_order.append(("D", pid))
            seen_events.add(("D", pid))

    veh.planned_event_order = filtered_order

    waypoints: List[str] = []
    for et, pid in filtered_order:
        p = need_pickup.get(pid) if et == "P" else need_dropoff.get(pid)
        if p is None:
            continue
        edge = p.pickup_edge if et == "P" else p.dropoff_edge
        if not edge or edge.startswith(":"):
            continue
        if not waypoints or waypoints[-1] != edge:
            waypoints.append(edge)

    while waypoints and exclude_edge and waypoints[0] == exclude_edge:
        waypoints.pop(0)
    return waypoints


def _waypoints_covered_in_order(remaining: Sequence[str], waypoints: Sequence[str]) -> bool:
    """Returns True if every edge in *waypoints* appears in *remaining* in the exact relative order."""
    if not waypoints:
        return True
    pos = 0
    rem_len = len(remaining)
    for w in waypoints:
        found = False
        while pos < rem_len:
            if remaining[pos] == w:
                found = True
                pos += 1
                break
            pos += 1
        if not found:
            return False
    return True


# ============================================================
# I/O
# ============================================================

def load_state(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_network(net_path: str):
    net = sumolib.net.readNet(net_path)
    node_coords = {n.getID(): n.getCoord() for n in net.getNodes()}
    
    # Load LSCC (Largest Strongly Connected Component) if available
    lscc_file = LSCC_FILE
    lscc_edges = set()
    import os
    if os.path.exists(lscc_file):
        import json
        with open(lscc_file, "r") as f:
            lscc_edges = set(json.load(f))
        print(f"  [INIT] Loaded {len(lscc_edges)} edges from LSCC graph.")
    else:
        print(f"  [WARN] {lscc_file} not found! Falling back to raw net edges.")
        
    real_edges = []
    for e in net.getEdges():
        eid = e.getID()
        if eid.startswith(":"):
            continue
        if lscc_edges and eid not in lscc_edges:
            continue
        real_edges.append(e)
        
    return net, node_coords, real_edges


def start_sumo():
    binary = "sumo-gui" if USE_GUI else "sumo"
    cmd = [
        binary,
        "-n", NET_FILE,
        "--step-length", "1",
        "--collision.action", "warn",
        "--time-to-teleport", "150",
        "--no-step-log", "true",
        "--duration-log.disable", "true",
        "--device.rerouting.probability", "1",
        "--device.rerouting.period", "60",
        "--device.rerouting.adaptation-interval", "30",
        "--routing-algorithm", "astar",
        "--seed", str(RANDOM_SEED),
        "--threads", "1",
        # ── Pedestrian support ──
        # Use nonInteracting to prevent pedestrians from getting jammed, 
        # colliding with vehicles, or being teleported/evicted.
        "--pedestrian.model", "nonInteracting",
    ]
    traci.start(cmd)
    
    # Pre-fetch all valid edges known to the active TraCI simulation
    global _live_traci_edges
    _live_traci_edges = set(traci.edge.getIDList())
    print(f"  [INIT] TraCI loaded with {len(_live_traci_edges)} active edges.")


# ============================================================
# NETWORK / ROUTING HELPERS
# ============================================================

_edge_scc = None
_live_traci_edges = None

def get_edge_scc(net, vclass="passenger") -> set:
    global _edge_scc
    if _edge_scc is not None:
        return _edge_scc
        
    import os
    import json
    if vclass == "passenger" and os.path.exists(LSCC_FILE):
        with open(LSCC_FILE, "r") as f:
            _edge_scc = set(json.load(f))
        print(f"  [INIT] Loaded Edge-Level SCC from JSON: {len(_edge_scc)} fully connected edges.")
        return _edge_scc
        
    # Build directed graph of actual drivable edge connections
    graph = {}
    for edge in net.getEdges():
        eid = edge.getID()
        if eid.startswith(":") or not edge.allows(vclass):
            continue
        graph[eid] = []
        for out_edge in edge.getOutgoing().keys():
            oid = out_edge.getID()
            if not oid.startswith(":") and out_edge.allows(vclass):
                graph[eid].append(oid)
                
    # Kosaraju's Algorithm for SCC
    import sys
    sys.setrecursionlimit(200000)
    visited = set()
    finish_stack = []
    
    def dfs1(u):
        visited.add(u)
        for v in graph.get(u, []):
            if v not in visited:
                dfs1(v)
        finish_stack.append(u)
        
    for u in graph:
        if u not in visited:
            dfs1(u)
            
    rev_graph = {u: [] for u in graph}
    for u in graph:
        for v in graph[u]:
            rev_graph[v].append(u)
            
    visited.clear()
    largest_scc = set()
    
    def dfs2(u, scc):
        visited.add(u)
        scc.add(u)
        for v in rev_graph.get(u, []):
            if v not in visited:
                dfs2(v, scc)
                
    while finish_stack:
        u = finish_stack.pop()
        if u not in visited:
            scc = set()
            dfs2(u, scc)
            if len(scc) > len(largest_scc):
                largest_scc = scc
                
    _edge_scc = largest_scc
    print(f"  [INIT] Edge-Level SCC found: {len(largest_scc)} fully connected edges.")
    return _edge_scc


def node_to_edge(net, node_id: str, vclass: str = "passenger") -> str:
    """Match grid_final: simple edge lookup. SCC filter only for vehicles."""
    cached = _node_to_edge_cache.get((node_id, vclass))
    if cached is not None:
        return cached
    node = net.getNode(node_id)
    if node is None:
        raise KeyError(f"Unknown node_id: {node_id}")
        
    # For vehicles, restrict to the strongly connected component
    valid_edges = get_edge_scc(net, vclass) if vclass == "passenger" else None
        
    allowed_vclasses = ["pedestrian", "passenger"] if vclass == "pedestrian" else [vclass]
    
    def _is_allowed(e):
        eid = e.getID()
        if eid.startswith(":"): return False
        if _live_traci_edges is not None and eid not in _live_traci_edges: return False
        return any(e.allows(vc) for vc in allowed_vclasses)
        
    outgoing = [e for e in node.getOutgoing() if _is_allowed(e)]
    if valid_edges is not None:
        outgoing = [e for e in outgoing if e.getID() in valid_edges and e.getID() not in _blacklisted_edges]
    else:
        outgoing = [e for e in outgoing if e.getID() not in _blacklisted_edges]
        
    if outgoing:
        result = outgoing[0].getID()
        _node_to_edge_cache[(node_id, vclass)] = result
        return result
        
    incoming = [e for e in node.getIncoming() if _is_allowed(e)]
    if valid_edges is not None:
        incoming = [e for e in incoming if e.getID() in valid_edges and e.getID() not in _blacklisted_edges]
    else:
        incoming = [e for e in incoming if e.getID() not in _blacklisted_edges]
        
    if incoming:
        result = incoming[0].getID()
        _node_to_edge_cache[(node_id, vclass)] = result
        return result
        
    raise ValueError(f"No usable edge attached to node {node_id}")


def euclid(node_coords: Dict[str, Tuple[float, float]], a: str, b: str) -> float:
    """Fallback Euclidean distance (only used if network distance unavailable)."""
    ax, ay = node_coords[a]
    bx, by = node_coords[b]
    return math.hypot(ax - bx, ay - by)


def network_walk_distance(passenger_raw: Dict, node_id: str, walk_type: str) -> float:
    """
    Look up the pre-computed network walking distance from the passenger's
    origin/destination to a feasible stop node.

    walk_type: 'pickup' or 'dropoff'
    Returns distance in metres.  Falls back to 0.0 if the node isn't in
    the pre-computed dict (shouldn't happen if the node is in S_p_*).
    """
    if walk_type == "pickup":
        dists = passenger_raw.get("pickup_walk_dists", {})
    else:
        dists = passenger_raw.get("dropoff_walk_dists", {})
    return float(dists.get(node_id, 0.0))


def find_route_cached(start_edge: str, end_edge: str) -> Tuple[List[str], float, float]:
    key = (start_edge, end_edge)
    cached = _route_cache.get(key)
    
    # We clear the cache externally every macro step so it respects live traffic,
    # but cache it within the step to prevent TraCI bottlenecking.
    if cached is not None:
        return cached

    # Single-threaded: no lock needed (libsumo is not thread-safe anyway)
    # Use ROUTING_MODE_AGGREGATED (1) to use the live traffic weights (A* congestion device)
    # instead of the empty network weights.
    stage = traci.simulation.findRoute(start_edge, end_edge, vType="DEFAULT_VEHTYPE", routingMode=1)
    edges = list(stage.edges)
    length = float(getattr(stage, "length", 0.0))
    # Use the actual live traffic travel time from SUMO, instead of assuming empty roads!
    tt = float(getattr(stage, "travelTime", length / 8.33))
    
    _route_cache[key] = (edges, tt, length)
    return edges, tt, length


def stitch_route_through_waypoints(start_edge: str, waypoint_edges: List[str]) -> Tuple[List[str], float, float]:
    if not waypoint_edges:
        return [start_edge], 0.0, 0.0
    full_route = [start_edge]
    total_tt = 0.0
    total_len = 0.0
    cursor = start_edge
    for target in waypoint_edges:
        seg_edges, seg_tt, seg_len = find_route_cached(cursor, target)
        if not seg_edges:
            return [], float("inf"), float("inf")
        if full_route[-1] == seg_edges[0]:
            full_route.extend(seg_edges[1:])
        else:
            full_route.extend(seg_edges)
        total_tt += seg_tt
        total_len += seg_len
        cursor = target
    compact = []
    for e in full_route:
        if not compact or compact[-1] != e:
            compact.append(e)
    return compact, total_tt, total_len


def route_length_for_sequence(edge_seq: List[str]) -> float:
    if len(edge_seq) <= 1:
        return 0.0
    total = 0.0
    for a, b in zip(edge_seq[:-1], edge_seq[1:]):
        _, _, seg_len = find_route_cached(a, b)
        total += seg_len
    return total


def build_connected_route_from_node_sequence(net, node_seq: List[str]) -> List[str]:
    if not node_seq:
        return []

    # Find the first node in the sequence that maps to a valid edge
    start_edge = None
    for node in node_seq:
        edge = node_to_edge(net, node)
        if edge is not None:
            start_edge = edge
            break

    # Find the last node in the sequence that maps to a valid edge
    end_edge = None
    for node in reversed(node_seq):
        edge = node_to_edge(net, node)
        if edge is not None:
            end_edge = edge
            break

    if start_edge is None or end_edge is None:
        raise RuntimeError(f"Cannot find valid start/end edges in sequence of length {len(node_seq)}")
        
    # Ask TraCI to find a valid route from start to end
    route_edges, _, _ = find_route_cached(start_edge, end_edge)
    
    if not route_edges:
        raise RuntimeError(f"Cannot stitch connected route between {start_edge} and {end_edge}")
        
    return route_edges


def get_live_remaining_route(veh_id: str) -> List[str]:
    route = list(traci.vehicle.getRoute(veh_id))
    route_index = traci.vehicle.getRouteIndex(veh_id)
    current_edge = traci.vehicle.getRoadID(veh_id)
    if route_index is None or route_index < 0 or route_index >= len(route):
        return [current_edge]
    remaining = route[route_index:]
    
    # Filter out any internal edges from the remaining route to prevent
    # them from leaking into the assignment logic and breaking findRoute.
    remaining = [e for e in remaining if not e.startswith(":")]
    
    if not remaining or remaining[0] != current_edge:
        # Only prepend current_edge if it's a normal edge
        if not current_edge.startswith(":"):
            remaining = [current_edge] + [e for e in remaining if e != current_edge]
    compact = []
    for e in remaining:
        if not compact or compact[-1] != e:
            compact.append(e)
    return compact if compact else [current_edge]


def set_vehicle_route(veh_id: str, waypoints: List[str], is_patrol: bool = False):
    """
    Route a vehicle through a sequence of waypoints (pickup/dropoff edges).
    
    Uses setVia + changeTarget + rerouteTraveltime to let SUMO's internal router
    figure out the microscopic lane-level movements. If we used setRoute with an 
    exact sequence of edges, vehicles would perform emergency stops and get stuck 
    forever if they were in the wrong lane to make a turn at an intersection.
    """
    if not waypoints:
        return

    current_edge = traci.vehicle.getRoadID(veh_id)

    # Clean the waypoints: remove internal edges, current edge, and consecutive duplicates
    clean_waypoints = []
    for w in waypoints:
        if not w.startswith(":") and w != current_edge:
            if not clean_waypoints or clean_waypoints[-1] != w:
                clean_waypoints.append(w)

    if not clean_waypoints:
        return

    if is_patrol:
        target = clean_waypoints[-1]
        vias = clean_waypoints[:-1]
    else:
        # Instead of adding a random tail edge which might be unreachable and requires expensive topological
        # checks, we just set the target to the last passenger drop-off edge.
        # To prevent the vehicle from despawning when it arrives, we add a STOP_PARKING command at the target.
        target = clean_waypoints[-1]
        vias = clean_waypoints[:-1]

    try:
        # Cancel the existing parking stop to prevent changeTarget errors
        try:
            for s in traci.vehicle.getStops(veh_id):
                edge = getattr(s, 'edgeId', getattr(s, 'edge', ''))
                if edge:
                    destPos = getattr(s, 'destPos', getattr(s, 'endPos', 1.0))
                    lane = getattr(s, 'lane', '')
                    lane_idx = int(lane.split('_')[-1]) if '_' in lane else 0
                    
                    # Try canceling as a parking stop (flags=2)
                    try:
                        traci.vehicle.setStop(veh_id, edge, pos=destPos, laneIndex=lane_idx, duration=0, flags=2)
                    except Exception: pass
                    
                    # Try canceling as a normal stop (flags=0)
                    try:
                        traci.vehicle.setStop(veh_id, edge, pos=destPos, laneIndex=lane_idx, duration=0, flags=0)
                    except Exception: pass
        except Exception: pass

        # Resume vehicle in case it was parked (via setStop) or idling
        try:
            traci.vehicle.resume(veh_id)
        except Exception:
            pass
        traci.vehicle.setSpeed(veh_id, -1)  # -1 = hand back to SUMO default
        if vias:
            traci.vehicle.setVia(veh_id, vias)
        else:
            traci.vehicle.setVia(veh_id, [])
        traci.vehicle.changeTarget(veh_id, target)
        traci.vehicle.rerouteTraveltime(veh_id)
        # Parking stop removed to prevent gridlock.
        # Continuous route extension in the micro-step loop prevents despawning instead.
    except traci.TraCIException as e:
        error_msg = str(e)
        
        # If routing failed, we raise an Exception so the simulation can evacuate the vehicle 
        # instead of parking it indefinitely.
        if "is not known" in error_msg:
            import re
            m = re.search(r"edge '([^']+)' is not known", error_msg)
            if m:
                bad_edge = m.group(1)
                _blacklisted_edges.add(bad_edge)
                # Invalidate node cache to force re-evaluation
                global _node_to_edge_cache
                _node_to_edge_cache = {k: v for k, v in _node_to_edge_cache.items() if v != bad_edge}
                # CRITICAL: Also clear passenger choices cache, because if the bad edge is cached there, it will keep failing!
                global _reduced_choices_cache
                _reduced_choices_cache.clear()
                log_detail(f"  [DIAGNOSTICS] Edge '{bad_edge}' is present in sumolib (from node_to_edge) but rejected by TraCI. Check if it is a macro-edge, pedestrian-only, or altered by SUMO load options.")
        log_detail(f"  [WARN] Failed to setVia for {veh_id}. Error: {e} | Attempted clean waypoints: {clean_waypoints}")
        raise Exception(f"RoutingFailedError: {error_msg}") from e

def _build_group_index(candidate_pool: List[Passenger]) -> Dict[tuple, List[Passenger]]:
    """
    Build a mapping from (origin_node, dest_node) → list of passengers.
    This naturally groups all passengers requesting trips between the same O-D pair.
    """
    groups: Dict[tuple, List[Passenger]] = {}
    for p in candidate_pool:
        key = (p.raw["origin_node"], p.raw["dest_node"])
        groups.setdefault(key, []).append(p)
    return groups


def sample_subsets(candidate_pool: List[Passenger], remaining_cap: int,
                   n_subsets: int = N_SUBSETS_DEFAULT) -> List[List[Passenger]]:
    """
    Generate candidate subsets for evaluation.

    Strategy (priority order)
    -------------------------
    1. **Same-trip groups (FIRST PRIORITY)**: Passengers that share the same
       group_id came from the same original taxi trip — they have identical
       pickup and destination.  These are inserted as deterministic seeds
       BEFORE anything else, because their detour cost is zero and they
       represent real co-traveling demand.  Groups larger than remaining
       capacity are trimmed to fit.

    2. Deterministic seeds: for each group size k from max_k down to 1,
       insert the top-k nearest candidates as a guaranteed evaluation point.

    3. Random samples: drawn with weights proportional to k so that larger
       groups are sampled more often than singletons.
    """
    if not candidate_pool or remaining_cap <= 0:
        return []
    subsets: List[List[Passenger]] = []
    seen: set = set()
    max_k = min(remaining_cap, len(candidate_pool), MAX_EXACT_SUBSET_SIZE)

    # ── 1. FIRST PRIORITY: same-trip group seeds ─────────────────────────────
    # Passengers with the same group_id share origin AND destination.
    # Insert each group (trimmed to remaining_cap) as a guaranteed subset.
    group_index = _build_group_index(candidate_pool)
    for gid, members in sorted(group_index.items()):
        if len(members) < 2:
            continue  # only interesting when 2+ passengers share a trip
        # Trim to vehicle capacity and MAX_EXACT_SUBSET_SIZE
        group_subset = members[:min(remaining_cap, MAX_EXACT_SUBSET_SIZE)]
        key = tuple(sorted(p.raw["id"] for p in group_subset))
        if key not in seen:
            seen.add(key)
            subsets.append(group_subset)
        # If the group is larger than max_k, also try sub-slices
        if len(members) > len(group_subset):
            for start in range(1, len(members) - len(group_subset) + 1):
                sub = members[start:start + len(group_subset)]
                sub_key = tuple(sorted(p.raw["id"] for p in sub))
                if sub_key not in seen:
                    seen.add(sub_key)
                    subsets.append(sub)

    # ── 2. Deterministic seeds (one per group size, largest first) ──────────
    for k in range(max_k, 0, -1):
        chosen = candidate_pool[:k]
        key = tuple(sorted(p.raw["id"] for p in chosen))
        if key not in seen:
            seen.add(key)
            subsets.append(chosen)

    # ── 3. Random samples biased toward larger k ─────────────────────────────
    k_range   = list(range(1, max_k + 1))
    k_weights = list(range(1, max_k + 1))   # weight k by its own value: 1,2,3,4
    for _ in range(n_subsets):
        k = random.choices(k_range, weights=k_weights, k=1)[0]
        if len(candidate_pool) < k:
            k = len(candidate_pool)
        chosen = random.sample(candidate_pool, k)
        key = tuple(sorted(p.raw["id"] for p in chosen))
        if key not in seen:
            seen.add(key)
            subsets.append(chosen)
    return subsets


# Pre-computed edge coordinate cache for fast feasibility checks
_edge_coord_cache: Dict[str, Tuple[float, float]] = {}

def _get_edge_coord(net, edge_id: str) -> Tuple[float, float]:
    """Get the from-node coordinate of an edge, with caching."""
    cached = _edge_coord_cache.get(edge_id)
    if cached is not None:
        return cached
    coord = net.getEdge(edge_id).getFromNode().getCoord()
    _edge_coord_cache[edge_id] = coord
    return coord

def passenger_feasible_for_vehicle(net, node_coords, vehicle, current_edge: str, passenger: Passenger) -> bool:
    # ── TRUNK-AWARE & PROXIMITY-CLAMPED FEASIBILITY FILTER ──────────────────
    # Empty vehicles NEVER bypass the 2.0 km pickup proximity clamp (2.5 km for
    # mid-transfer waiting_leg2 hub rescue). If an empty vehicle shares a directed
    # trunk with the passenger and is strictly downstream on all shared trunks,
    # tighten the turnaround radius to 1.0 km.
    if not vehicle.assigned_passengers and not vehicle.onboard_passengers:
        try:
            px, py = passenger.raw["origin_xy"]
            vx, vy = _get_edge_coord(net, current_edge)
            dist_sq = (px - vx)**2 + (py - vy)**2

            is_leg2 = (passenger.raw.get("transfer_stage") == "waiting_leg2")
            max_r = LEG2_RESCUE_MAX_PICKUP_M if is_leg2 else EMPTY_VEHICLE_MAX_PICKUP_M
            if dist_sq > max_r ** 2:
                return False

            if not is_leg2 and dist_sq > EMPTY_VEHICLE_DOWNSTREAM_MAX_PICKUP_M ** 2:
                veh_trunks = _trunk_edge_index.get(current_edge, set())
                if veh_trunks:
                    pax_edges = []
                    pax_trunks = set()
                    for node in passenger.raw.get("S_p_pickup", []):
                        try:
                            pedge = node_to_edge(net, node)
                            if pedge and pedge in _trunk_edge_index:
                                pax_edges.append(pedge)
                                pax_trunks.update(_trunk_edge_index[pedge])
                        except Exception:
                            pass
                    shared = veh_trunks & pax_trunks
                    if shared:
                        all_downstream = True
                        for t_idx in shared:
                            v_pos = _trunk_edge_pos.get((t_idx, current_edge))
                            p_positions = [
                                _trunk_edge_pos[(t_idx, pe)]
                                for pe in pax_edges
                                if (t_idx, pe) in _trunk_edge_pos
                            ]
                            if v_pos is None or not p_positions or v_pos <= max(p_positions):
                                all_downstream = False
                                break
                        if all_downstream:
                            return False
        except Exception:
            pass
        return True

    try:
        px, py = passenger.raw["origin_xy"]
        delta_max_sq = (vehicle.delta_max * 1.2) ** 2  # squared threshold avoids sqrt
        
        # Check squared Euclidean distance from the passenger to route edges
        if vehicle.current_route:
            feasible = False
            for edge_id in vehicle.current_route:
                nx, ny = _get_edge_coord(net, edge_id)
                dx = px - nx
                dy = py - ny
                if dx * dx + dy * dy <= delta_max_sq:
                    feasible = True
                    break
            if not feasible:
                return False
            return True
    except Exception:
        pass

    # If the vehicle has no current route (or Euclidean check failed without returning),
    # assume feasible to let evaluate_subset perform the topological verification.
    return True

# Decay constant (must match file1.py's value from Yang & Diez-Roux [16])
BETA_DECAY = 1.71
MILES_PER_METRE = 1.0 / 1609.34
_BETA_TIMES_MPM = BETA_DECAY * MILES_PER_METRE  # pre-computed constant


def build_reduced_stop_choices(net, node_coords, passenger: Passenger) -> Dict[str, List[Dict[str, Any]]]:
    pid = passenger.raw["id"]
    cached = _reduced_choices_cache.get(pid)
    if cached is not None:
        return cached

    pickup_choices = []
    for node in passenger.raw["S_p_pickup"]:
        try:
            edge = node_to_edge(net, node)
            if not edge:
                continue
            # Use pre-computed network walking distance instead of Euclidean
            walk_pick = network_walk_distance(passenger.raw, node, "pickup")
            # Pre-compute discomfort so we never call math.exp during recursion
            pick_discomfort = 1.0 - math.exp(-_BETA_TIMES_MPM * walk_pick)
            pickup_choices.append({"node": node, "edge": edge, "walk_pick": walk_pick,
                                   "pick_discomfort": pick_discomfort})
        except Exception:
            pass
    drop_choices = []
    for node in passenger.raw["S_p_dropoff"]:
        try:
            edge = node_to_edge(net, node)
            if not edge:
                continue
            walk_drop = network_walk_distance(passenger.raw, node, "dropoff")
            drop_discomfort = 1.0 - math.exp(-_BETA_TIMES_MPM * walk_drop)
            drop_choices.append({"node": node, "edge": edge, "walk_drop": walk_drop,
                                 "drop_discomfort": drop_discomfort})
        except Exception:
            pass
    pickup_choices.sort(key=lambda x: x["walk_pick"])
    drop_choices.sort(key=lambda x: x["walk_drop"])
    result = {
        "pickup": pickup_choices[:MAX_STOP_CHOICES_PER_TYPE],
        "dropoff": drop_choices[:MAX_STOP_CHOICES_PER_TYPE],
    }
    _reduced_choices_cache[pid] = result
    return result


def compute_subset_cost(weights, vehicle, subset, assignment, t_in_veh, delta_new, trunk_omega=0.0):
    """Per PDF objective with decay-based walking penalty and V3 Pigouvian Subsidy:

       cost = γ·C^km_v·δ_v(t)  +  α·Σ walk_penalty  +  β·Σ trip_excess  +  μ·(Cap - n)  -  B(Ω_i)

    V3 Addition: Pigouvian Subsidy B(Ω_i)
    --------------------------------------
    Solves the Principal-Agent problem. If the trunk is stressed (Ω > 0),
    the platform issues a monetary subsidy B that is subtracted from the
    physical cost, making it rational for the driver to accept longer detours
    to undersupplied routes.

    Walking penalty (decay model)
    -----------------------------
    Each leg (pickup walk, dropoff walk) is evaluated independently using
    the distance decay function from the paper:

        discomfort_leg = 1 - e^(-β · d_walk_leg_miles)

    The per-passenger walk penalty is the sum of pickup and dropoff
    discomfort values, giving a range of [0, 2] per passenger.

    This keeps the walk penalty in the same order of magnitude as the
    other cost terms (unused capacity = 1.5-4.5, detour = 0-1).

    delta_new is in metres; cost_per_km converts to km-based operating cost.
    """
    alpha = float(weights["alpha"])
    beta  = float(weights["beta"])
    gamma = float(weights["gamma"])
    mu    = float(weights["mu"])

    walking_term = 0.0
    trip_term    = 0.0

    for p in subset:
        pid    = p.raw["id"]
        walk_pick = float(assignment[pid].get("walk_pick", 0.0))
        walk_drop = float(assignment[pid].get("walk_drop", 0.0))

        # Per-leg decay discomfort: range [0, 1] each
        pick_miles = walk_pick * MILES_PER_METRE
        drop_miles = walk_drop * MILES_PER_METRE
        pick_discomfort = 1.0 - math.exp(-BETA_DECAY * pick_miles)
        drop_discomfort = 1.0 - math.exp(-BETA_DECAY * drop_miles)
        walking_term += pick_discomfort + drop_discomfort

        # Trip duration excess (unchanged)
        trip_term += max(0.0, t_in_veh[pid] - float(p.raw["T_ideal"]))

    # PDF: γ · C^km_v · δ_v(t)  — delta_new in metres → divide by 1000 for km
    vehicle_detour_cost = gamma * vehicle.cost_per_km * (delta_new / 1000.0)

    # Occupancy encouragement (PDF §5): + μ·(Cap − n) penalises unused capacity.
    # In the minimiser, a LARGER penalty for fewer passengers drives the greedy
    # to prefer multi-passenger subsets over singletons.
    unused_capacity_penalty = mu * (vehicle.capacity - len(subset))

    # V3 Pigouvian Subsidy: subtract surge bonus for stressed routes
    # This "pays" the driver to accept physically longer detours to serve
    # undersupplied corridors, aligning their selfish incentives with the
    # platform's global supply-demand balancing objective.
    subsidy = compute_pigouvian_subsidy(trunk_omega)

    return vehicle_detour_cost + alpha * walking_term + beta * trip_term + unused_capacity_penalty - subsidy


def evaluate_subset(net, node_coords, vehicle: VehicleState, subset: List[Passenger], current_edge: str, weights: Dict[str, float], passengers_by_id: Dict[str, Passenger], trunk_omega: float = 0.0, sim_time: Optional[float] = None) -> Optional[dict]:
    if not subset:
        return None
    current_live_remaining_route = vehicle.current_route if vehicle.current_route else [current_edge]
    if not current_live_remaining_route or current_live_remaining_route[0] != current_edge:
        current_live_remaining_route = [current_edge] + [e for e in current_live_remaining_route if e != current_edge]

    # ── Pre-compute all constants ONCE outside the recursion ──────────────
    new_pids = [p.raw["id"] for p in subset]
    existing_assigned = list(vehicle.assigned_passengers)
    existing_onboard = list(vehicle.onboard_passengers)
    # Order onboard dropoffs first so branch search explores serving existing riders first
    all_pids = existing_onboard + existing_assigned + new_pids
    n_subset = len(all_pids)

    reduced_choices = {}
    for pid in new_pids:
        choices = build_reduced_stop_choices(net, node_coords, passengers_by_id[pid])
        if not choices["pickup"] or not choices["dropoff"]:
            return None
        reduced_choices[pid] = choices

    for pid in existing_assigned:
        p = passengers_by_id[pid]
        reduced_choices[pid] = {
            "pickup": [{"node": p.pickup_node, "edge": p.pickup_edge, "walk_pick": 0.0, "pick_discomfort": 0.0}],
            "dropoff": [{"node": p.dropoff_node, "edge": p.dropoff_edge, "walk_drop": 0.0, "drop_discomfort": 0.0}]
        }

    for pid in existing_onboard:
        p = passengers_by_id[pid]
        reduced_choices[pid] = {
            "pickup": [],
            "dropoff": [{"node": p.dropoff_node, "edge": p.dropoff_edge, "walk_drop": 0.0, "drop_discomfort": 0.0}]
        }

    # Pre-cast weights to float once (was 233M float() casts)
    w_alpha = float(weights["alpha"])
    w_beta  = float(weights["beta"])
    w_gamma = float(weights["gamma"])
    w_mu    = float(weights["mu"])

    # Pre-compute per-passenger T_ideal (use leg-appropriate horizon for 2-hop transfer legs)
    t_ideal: Dict[str, float] = {}
    for pid in all_pids:
        p_obj = passengers_by_id[pid]
        full_t_ideal = float(p_obj.raw["T_ideal"])
        t_stage = p_obj.raw.get("transfer_stage")
        if t_stage in ("waiting_leg1", "onboard_leg1", "waiting_leg2", "onboard_leg2"):
            try:
                ox, oy = p_obj.raw["origin_xy"]
                dx, dy = p_obj.raw["dest_xy"]
                leg_dist = math.hypot(float(dx) - float(ox), float(dy) - float(oy))
                t_ideal[pid] = min(full_t_ideal, max(120.0, (1.3 * leg_dist) / 8.33))
            except Exception:
                t_ideal[pid] = full_t_ideal
        else:
            t_ideal[pid] = full_t_ideal
    pids = all_pids

    # Never anchor to a stale tail edge from prior trips/heat-up
    tail_edge = None
    is_empty = not existing_assigned and not existing_onboard
    if is_empty:
        current_live_len = 0.0
    else:
        existing_wps = _build_ordered_waypoints(vehicle, passengers_by_id, exclude_edge=current_edge)
        if existing_wps:
            _, _, current_live_len = stitch_route_through_waypoints(current_edge, existing_wps)
        else:
            current_live_len = route_length_for_sequence(current_live_remaining_route)

    # Fixed cost component: μ·(Cap − n) and Pigouvian subsidy (constant per trunk evaluation)
    fixed_cost = w_mu * (vehicle.capacity - n_subset)
    subsidy = compute_pigouvian_subsidy(trunk_omega)

    # Detour budget
    detour_budget = vehicle.delta_max - vehicle.delta_used
    tail_tx, tail_ty = None, None

    # ── Mutable backtracking state ────────────────────────────────────────
    assignment = {}
    pickup_time_accum = {}
    t_in_veh_final = {}
    event_order = []
    picked = set(existing_onboard)
    dropped = set()
    onboard = set(existing_onboard)

    for pid in existing_onboard:
        p = passengers_by_id[pid]
        assignment[pid] = {
            "pickup_node": p.pickup_node, "pickup_edge": p.pickup_edge,
            "dropoff_node": None, "dropoff_edge": None,
            "walk_pick": 0.0, "walk_drop": 0.0, "d_walk": 0.0
        }
        leg_start = p.t_boarded_current_leg if p.t_boarded_current_leg is not None else p.t_boarded
        if sim_time is not None and leg_start is not None:
            pickup_time_accum[pid] = max(0.0, float(sim_time) - float(leg_start))
        else:
            pickup_time_accum[pid] = 0.0

    best = None
    best_cost = float("inf")

    def recurse(cursor_edge, path_len_so_far, path_time_so_far, walk_discomfort_accum):
        nonlocal best, best_cost

        if len(dropped) == n_subset:
            # ── Leaf: all passengers picked up and dropped off ────────────
            proposed_len = path_len_so_far
            if is_empty:
                max_ideal_dist = max(t_ideal[pid] * vehicle.speed_m_s for pid in pids)
                delta_cost = max(0.0, proposed_len - max_ideal_dist)
                delta_new = 0.0
            else:
                delta_new = max(0.0, proposed_len - current_live_len)
                if delta_new > detour_budget:
                    return
                delta_cost = delta_new

            trip_term = 0.0
            for pid in pids:
                max_allowed_ride = min(2400.0, max(600.0, t_ideal[pid] * 2.5))
                if t_in_veh_final[pid] > max_allowed_ride:
                    return None

                excess = t_in_veh_final[pid] - t_ideal[pid]
                if excess > 0.0:
                    trip_term += excess

                if "pickup_eta" in assignment[pid]:
                    trip_term += assignment[pid]["pickup_eta"]

            vehicle_detour_cost = w_gamma * vehicle.cost_per_km * (delta_cost * 0.001)
            pure_cost = vehicle_detour_cost + w_alpha * walk_discomfort_accum + w_beta * trip_term + fixed_cost
            cost = pure_cost - subsidy

            if cost < best_cost:
                final_route, _, _ = stitch_route_through_waypoints(
                    current_edge,
                    [assignment[pid]["pickup_edge"] if et == "P" else assignment[pid]["dropoff_edge"]
                     for et, pid in event_order]
                )
                best_cost = cost
                best = {
                    "subset": subset,
                    "route": final_route or [current_edge],
                    "delta_new": delta_new,
                    "cost": cost,
                    "pure_cost": pure_cost,
                    "event_order": list(event_order),
                    "stop_assignment": {pid: dict(v) for pid, v in assignment.items()},
                    "t_in_veh": dict(t_in_veh_final),
                }
            return

        if tail_tx is not None:
            try:
                cx, cy = _get_edge_coord(net, cursor_edge)
                lb_remaining_dist = math.hypot(tail_tx - cx, tail_ty - cy)
                if path_len_so_far + lb_remaining_dist > current_live_len + detour_budget:
                    return
            except Exception:
                pass

        # ── Lower bound cost pruning (accounts for Pigouvian subsidy!) ───
        lb_trip_term = 0.0
        for onb in onboard:
            excess = pickup_time_accum[onb] - t_ideal[onb]
            if excess > 0.0:
                lb_trip_term += excess

        if fixed_cost + w_alpha * walk_discomfort_accum + w_beta * lb_trip_term - subsidy >= best_cost:
            return

        # ── Generate next events ──────────────────────────────────────────
        for pid in pids:
            if pid not in picked:
                # ── PICKUP ────────────────────────────────────────────────
                for pick_choice in reduced_choices[pid]["pickup"]:
                    if pid in assignment:
                        continue
                    next_edge = pick_choice["edge"]
                    seg_edges, seg_tt, seg_len = find_route_cached(cursor_edge, next_edge)
                    if not seg_edges:
                        continue

                    new_walk_discomfort = walk_discomfort_accum + pick_choice["pick_discomfort"]

                    # ── Check Wait Timeout Constraint ─────────────────────────
                    arrival_time = path_time_so_far + seg_tt
                    if arrival_time > passengers_by_id[pid].wait_remaining:
                        continue

                    # ── Mutate state (backtracking) ───────────────────────
                    assignment[pid] = {
                        "pickup_node": pick_choice["node"],
                        "pickup_edge": pick_choice["edge"],
                        "dropoff_node": None,
                        "dropoff_edge": None,
                        "walk_pick": pick_choice["walk_pick"],
                        "walk_drop": 0.0,
                        "d_walk": pick_choice["walk_pick"],
                        "pickup_eta": arrival_time,
                    }
                    old_accums = {}
                    for onb in onboard:
                        old_accums[onb] = pickup_time_accum[onb]
                        pickup_time_accum[onb] += seg_tt
                    pickup_time_accum[pid] = 0.0
                    picked.add(pid)
                    onboard.add(pid)
                    event_order.append(("P", pid))

                    recurse(next_edge, path_len_so_far + seg_len, path_time_so_far + seg_tt, new_walk_discomfort)

                    event_order.pop()
                    onboard.discard(pid)
                    picked.discard(pid)
                    del pickup_time_accum[pid]
                    for onb, old_val in old_accums.items():
                        pickup_time_accum[onb] = old_val
                    del assignment[pid]

            elif pid not in dropped:
                # ── DROPOFF ───────────────────────────────────────────────
                for drop_choice in reduced_choices[pid]["dropoff"]:
                    next_edge = drop_choice["edge"]
                    seg_edges, seg_tt, seg_len = find_route_cached(cursor_edge, next_edge)
                    if not seg_edges:
                        continue

                    new_walk_discomfort = walk_discomfort_accum + drop_choice["drop_discomfort"]

                    # ── Mutate state ──────────────────────────────────────
                    # Save only the fields we're about to overwrite (avoid full dict copy)
                    _saved_dropoff_node = assignment[pid].get("dropoff_node")
                    _saved_dropoff_edge = assignment[pid].get("dropoff_edge")
                    _saved_walk_drop = assignment[pid].get("walk_drop", 0.0)
                    _saved_d_walk = assignment[pid].get("d_walk", 0.0)
                    # Mutate in place instead of creating a new dict
                    assignment[pid]["dropoff_node"] = drop_choice["node"]
                    assignment[pid]["dropoff_edge"] = drop_choice["edge"]
                    assignment[pid]["walk_drop"] = drop_choice["walk_drop"]
                    assignment[pid]["d_walk"] = assignment[pid]["walk_pick"] + drop_choice["walk_drop"]
                    old_accums = {}
                    for onb in onboard:
                        old_accums[onb] = pickup_time_accum[onb]
                        pickup_time_accum[onb] += seg_tt
                    # Finalize in-vehicle time for this passenger
                    t_in_veh_final[pid] = pickup_time_accum[pid]
                    old_pickup_accum = pickup_time_accum.pop(pid)
                    onboard.discard(pid)
                    dropped.add(pid)
                    event_order.append(("D", pid))

                    recurse(next_edge, path_len_so_far + seg_len, path_time_so_far + seg_tt, new_walk_discomfort)

                    # ── Undo mutations ────────────────────────────────────
                    event_order.pop()
                    dropped.discard(pid)
                    onboard.add(pid)
                    pickup_time_accum[pid] = old_pickup_accum
                    for onb, old_val in old_accums.items():
                        pickup_time_accum[onb] = old_val
                    # Restore the saved fields
                    assignment[pid]["dropoff_node"] = _saved_dropoff_node
                    assignment[pid]["dropoff_edge"] = _saved_dropoff_edge
                    assignment[pid]["walk_drop"] = _saved_walk_drop
                    assignment[pid]["d_walk"] = _saved_d_walk
                    t_in_veh_final.pop(pid, None)

    recurse(cursor_edge=current_edge, path_len_so_far=0.0, path_time_so_far=0.0, walk_discomfort_accum=0.0)
    return best


MIN_LIVE_TRANSFER_DIST_M = 2500.0


def choose_best_assignments(net, node_coords, vehicles, active_passengers,
                            weights, passengers_by_id: Dict[str, "Passenger"],
                            sim_time: Optional[float] = None):
    """
    V3 Game-Theoretic Assignment Engine with Spatial Catchment Areas.

    Architecture:
      1. Compute per-trunk supply (S_i) and demand (D_i) using Catchment Buffers
      2. Calculate Market Disequilibrium Index Ω_i for each trunk
      3. Use Urn-Ball matching to filter oversaturated trunks
      4. For each trunk: evaluate vehicle-passenger assignments using GTC
         and pass trunk_omega to evaluate_subset for Pigouvian subsidy
      5. Fallback: proximity-based search for dead-zone passengers

    The Pigouvian Subsidy B(Ω_i) is applied inside evaluate_subset's cost
    function, making stressed routes appear "cheaper" to the dispatcher
    and solving the Principal-Agent incentive misalignment.
    """
    available = {p.raw["id"]: p for p in active_passengers
                 if not p.assigned and not p.rejected}
    if not available:
        return []

    # ── Rebuild trunk edge index for current 30-min bin ──
    import time as _time
    current_time = float(sim_time) if sim_time is not None else max(0.0, float(traci.simulation.getTime()) - HEATUP_SEC)
    current_bin = str(int((current_time % 86400) / 1800))
    _rebuild_trunk_edge_index(current_bin)
    active_trunks = _dynamic_soft_routes.get(current_bin, [])

    assignments = []
    live_vids = set(traci.vehicle.getIDList())

    # ── Pre-fetch all vehicle positions and edges in one pass ──
    VEH_GRID_CELL = 500.0
    vehicle_positions: Dict[str, Tuple[str, float, float]] = {}
    vehicle_grid: Dict[Tuple[int, int], List[str]] = {}
    vehicle_trunk_map: Dict[str, Set[int]] = {}  # vid → set of trunk indices

    for vid, veh in vehicles.items():
        if vid not in live_vids and not getattr(veh, 'is_virtually_parked', False):
            continue
        # Do not dispatch brand new passengers to vehicles virtually parked waiting for walkers at curb
        if getattr(veh, 'is_virtually_parked', False) and (getattr(veh, 'park_waiting_pids', None) or veh.assigned_passengers or veh.onboard_passengers):
            continue
            
        # ── V3 Seamless Trunk Switching ──
        # Vehicles serving active trips should not abruptly switch trunks.
        has_work = len(veh.assigned_passengers) > 0 or len(veh.onboard_passengers) > 0
        if has_work:
            if getattr(veh, 'active_bin', None) is None:
                veh.active_bin = current_bin
            if veh.active_bin != current_bin:
                # Vehicle is finishing trips from a previous 30-min bin.
                # Do not map it to the NEW trunks yet.
                continue
        else:
            veh.active_bin = None
            
        try:
            if getattr(veh, 'is_virtually_parked', False):
                edge = veh.park_edge
            else:
                edge = traci.vehicle.getRoadID(vid)
            if not edge or edge.startswith(":"):
                normal_edges = [e for e in veh.current_route if not e.startswith(":")]
                if normal_edges:
                    edge = normal_edges[0]
                else:
                    continue
            ex, ey = _get_edge_coord(net, edge)
            vehicle_positions[vid] = (edge, ex, ey)
            cell = (int(ex // VEH_GRID_CELL), int(ey // VEH_GRID_CELL))
            vehicle_grid.setdefault(cell, []).append(vid)

            # Map this vehicle to its trunk(s) — check current edge AND route edges
            trunks_for_veh = set()
            if edge in _trunk_edge_index:
                trunks_for_veh.update(_trunk_edge_index[edge])
            # Also check a few upcoming route edges for vehicles approaching a trunk
            for re in veh.current_route[:10]:
                if re in _trunk_edge_index:
                    trunks_for_veh.update(_trunk_edge_index[re])
            if trunks_for_veh:
                vehicle_trunk_map[vid] = trunks_for_veh
        except Exception:
            continue

    # Build vehicle records for unified all-vehicle effective supply
    vehicle_records = []
    trunk_cap_vids: Dict[int, int] = {}
    for vid, veh in vehicles.items():
        if vid not in live_vids and not getattr(veh, "is_virtually_parked", False):
            continue
        t_set = vehicle_trunk_map.get(vid, set())
        vehicle_records.append({
            "vid": vid,
            "capacity": veh.capacity,
            "onboard_count": len(veh.onboard_passengers),
            "assigned_count": len(veh.assigned_passengers),
            "trunks": t_set,
            "rebalance_target_trunk": getattr(veh, "rebalance_target_trunk", None),
            "is_virtually_parked": getattr(veh, "is_virtually_parked", False),
        })
        if (veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)) > 0:
            for tidx in t_set:
                trunk_cap_vids[tidx] = trunk_cap_vids.get(tidx, 0) + 1

    global _trunk_demand, _trunk_supply
    num_active_trunks = len(active_trunks)
    eff_supply: Dict[int, float] = {}
    if _equilibrium_controller is not None and num_active_trunks > 0:
        eff_supply = _equilibrium_controller.compute_effective_supply(vehicle_records, num_active_trunks)
    else:
        for v_rec in vehicle_records:
            for tidx in v_rec["trunks"]:
                eff_supply[tidx] = eff_supply.get(tidx, 0.0) + 1.0

    # ── Strict 3-Tier Triage: Tier 1 (1-Hop Direct) -> Tier 2 (2-Hop Transfer) -> Tier 3 (Reserve Fallback) ──
    direct_trunk_passengers: Dict[int, List[Passenger]] = {}
    transfer_candidates_by_hop1: Dict[int, List[Tuple[Passenger, dict, str, str]]] = {}
    fallback_passengers: List[Passenger] = []
    planned_hop2_load: Dict[int, int] = {}

    for pid in sorted(available.keys()):
        p = available[pid]
        t_stage = p.raw.get("transfer_stage")
        if t_stage == "walking_transfer":
            continue

        # Case A: Leg-2 transfer passenger ready at hub (priority in Phase 1 + cross-bin safe)
        if t_stage == "waiting_leg2":
            plan = p.raw.get("transfer_plan", {})
            hop2 = plan.get("hop2_trunk")
            orig_bin = plan.get("origin_bin")
            if active_trunks and orig_bin == current_bin and hop2 is not None and 0 <= int(hop2) < num_active_trunks:
                direct_trunk_passengers.setdefault(int(hop2), []).append(p)
            elif _transfer_router is not None and active_trunks:
                res_l2 = _transfer_router.route_passenger(
                    p.raw["origin_xy"], p.raw["dest_xy"], time_bin=int(current_bin), allow_transfers=False
                )
                if res_l2["mode"] == "direct":
                    direct_trunk_passengers.setdefault(int(res_l2["trunk_id"]), []).append(p)
                else:
                    fallback_passengers.append(p)
            else:
                fallback_passengers.append(p)
            continue

        # Case B: Always revert unboarded waiting_leg1 before fresh triage so no stale
        # Leg-1 plan enters Phase 1 alongside direct 1-hop riders.
        if t_stage == "waiting_leg1":
            _transfer_sm.revert_unboarded_leg1(p.raw)
            _reduced_choices_cache.pop(pid, None)

        # Case C: Fresh passenger triage
        if not active_trunks or _transfer_router is None:
            p.raw["routing_mode"] = "fallback"
            fallback_passengers.append(p)
            continue

        try:
            ox, oy = p.raw["origin_xy"]
            dx, dy = p.raw["dest_xy"]
        except (KeyError, TypeError):
            p.raw["routing_mode"] = "fallback"
            fallback_passengers.append(p)
            continue

        res = _transfer_router.route_passenger(
            origin_xy=(ox, oy),
            dest_xy=(dx, dy),
            time_bin=int(current_bin),
            allow_transfers=(not DISABLE_TRANSFERS),
            direct_ideal_distance_m=p.raw.get("ideal_dist_m"),
        )

        if res["mode"] == "direct":
            p.raw["routing_mode"] = "direct"
            direct_trunk_passengers.setdefault(int(res["trunk_id"]), []).append(p)
        elif res["mode"] == "transfer" and not DISABLE_TRANSFERS:
            hop1 = int(res["hop1_trunk"])
            trip_dist_m = float(p.raw.get("ideal_dist_m") or math.hypot(float(dx) - float(ox), float(dy) - float(oy)))
            egress_edge = res.get("transfer_egress_edge", "")
            access_edge = res.get("transfer_access_edge", "")
            egress_node = access_node = None
            valid_hub = False
            if trip_dist_m >= MIN_LIVE_TRANSFER_DIST_M and (0 <= hop1 < num_active_trunks):
                try:
                    egress_node = net.getEdge(egress_edge).getToNode().getID()
                    access_node = net.getEdge(access_edge).getFromNode().getID()
                    e_check = node_to_edge(net, egress_node)
                    a_check = node_to_edge(net, access_node)
                    valid_hub = (
                        e_check is not None
                        and a_check is not None
                        and egress_node != p.raw.get("origin_node")
                        and access_node != p.raw.get("dest_node")
                    )
                except Exception:
                    egress_node = access_node = None
                    valid_hub = False

            p.raw["routing_mode"] = "fallback"
            if valid_hub:
                transfer_candidates_by_hop1.setdefault(hop1, []).append((p, res, egress_node, access_node))
            else:
                fallback_passengers.append(p)
        else:
            p.raw["routing_mode"] = "fallback"
            fallback_passengers.append(p)

    # ── Per-Trunk Demand, Effective Supply & Unified Omega_k(t) Equilibrium ──
    _trunk_demand = {tidx: len(pax_list) for tidx, pax_list in direct_trunk_passengers.items()}

    trunk_omega: Dict[int, float] = {}
    trunk_match_prob: Dict[int, float] = {}
    eff_demand_map: Dict[int, float] = {}

    if _equilibrium_controller is not None and num_active_trunks > 0:
        _trunk_supply = {k: round(v, 3) for k, v in eff_supply.items() if v > 0}
        eff_demand_map, trunk_omega = _equilibrium_controller.compute_equilibrium_indices(
            sim_time=current_time,
            live_demand_by_trunk={k: float(v) for k, v in _trunk_demand.items()},
            effective_supply_by_trunk=eff_supply,
            num_trunks=num_active_trunks,
            total_fleet_size=max(1, len(vehicles)),
        )
        for tidx in range(num_active_trunks):
            trunk_match_prob[tidx] = compute_urn_ball_match_probability(
                _trunk_demand.get(tidx, 0), int(round(eff_supply.get(tidx, 0.0)))
            )
    else:
        _trunk_supply = {k: int(round(v)) for k, v in eff_supply.items() if v > 0}
        for tidx in sorted(set(list(_trunk_demand.keys()) + list(_trunk_supply.keys()))):
            d_i = _trunk_demand.get(tidx, 0)
            s_i = _trunk_supply.get(tidx, 0)
            eff_demand_map[tidx] = float(d_i)
            trunk_omega[tidx] = compute_market_disequilibrium(d_i, s_i)
            trunk_match_prob[tidx] = compute_urn_ball_match_probability(d_i, s_i)

    global _last_trunk_eff_demand, _last_trunk_eff_supply, _last_trunk_omega
    global _last_trunk_p_match, _last_trunk_subsidies, _last_urn_suppressed
    global _last_matched_by_trunk, _last_phase_counts
    _last_trunk_eff_demand = dict(eff_demand_map)
    _last_trunk_eff_supply = {k: float(v) for k, v in eff_supply.items()}
    _last_trunk_omega = dict(trunk_omega)
    _last_trunk_p_match = dict(trunk_match_prob)
    _last_trunk_subsidies = {k: compute_pigouvian_subsidy(om) for k, om in trunk_omega.items()}
    _last_urn_suppressed = []
    _last_matched_by_trunk = {}
    _last_phase_counts = {
        "phase1_direct": 0,
        "phase1_leg2": 0,
        "phase2_xfer": 0,
        "phase3_fallback": 0,
        "rescue": 0,
    }

    assignments = []
    locally_assigned_vids = set()
    phase1_assigned_counts: Dict[str, int] = {}

    # ── Phase 1 (Tier 1): 1-Hop Soft-Route Direct + Priority waiting_leg2 ──
    for trunk_idx in sorted(direct_trunk_passengers.keys()):
        t_passengers = direct_trunk_passengers[trunk_idx]
        omega_i = trunk_omega.get(trunk_idx, 0.0)
        p_match = trunk_match_prob.get(trunk_idx, 0.0)
        has_leg2 = any(p.raw.get("transfer_stage") == "waiting_leg2" for p in t_passengers)

        # V3 Urn-Ball filter (never suppress mid-journey Leg-2 transfer riders)
        if p_match < 0.05 and omega_i < -0.5 and not has_leg2:
            _last_urn_suppressed.append(trunk_idx)
            for p in t_passengers:
                if p.raw["id"] in available:
                    fallback_passengers.append(p)
            continue

        # Get vehicles on this trunk (deterministic sorted order)
        trunk_vids = sorted(
            vid for vid, t_set in vehicle_trunk_map.items()
            if trunk_idx in t_set and vid in vehicle_positions
        )
        if not trunk_vids:
            for p in t_passengers:
                if p.raw["id"] in available:
                    fallback_passengers.append(p)
            continue

        # Build per-vehicle candidate lists with V3 GTC-based scoring
        trunk_veh_candidates: Dict[str, List[Tuple[float, Passenger]]] = {}
        for p in t_passengers:
            pid = p.raw["id"]
            if pid not in available:
                continue
            try:
                px, py = p.raw["origin_xy"]
            except (KeyError, TypeError):
                continue

            is_leg2 = (p.raw.get("transfer_stage") == "waiting_leg2")
            for vid in trunk_vids:
                if vid not in vehicle_positions:
                    continue
                veh = vehicles[vid]
                remaining_cap = veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)
                if remaining_cap <= 0:
                    continue
                _, vx, vy = vehicle_positions[vid]
                dsq = (px - vx) ** 2 + (py - vy) ** 2
                is_empty = (not veh.assigned_passengers and not veh.onboard_passengers)
                if is_empty:
                    max_reach = min(
                        LEG2_RESCUE_MAX_PICKUP_M if is_leg2 else EMPTY_VEHICLE_MAX_PICKUP_M,
                        p.wait_remaining * SIGNALIZED_PICKUP_SPEED_MPS,
                    )
                    if dsq > max_reach ** 2:
                        continue
                elif dsq > (p.wait_remaining * veh.speed_m_s) ** 2:
                    continue
                if not passenger_feasible_for_vehicle(net, node_coords, veh,
                                                       vehicle_positions[vid][0], p):
                    continue
                # V3: Use Generalized Travel Cost instead of pure distance
                dist_m = math.sqrt(dsq)
                travel_time_est = dist_m / veh.speed_m_s
                gtc = compute_gtc(travel_time_est, dist_m)
                trunk_veh_candidates.setdefault(vid, []).append((gtc, p))

        # Sequential evaluation (sorted vid order for bit-for-bit determinism)
        for vid in sorted(trunk_veh_candidates.keys()):
            cand_list = trunk_veh_candidates[vid]
            if vid in locally_assigned_vids:
                continue
                
            veh = vehicles[vid]
            current_edge = vehicle_positions[vid][0]
            remaining_cap = veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)
            if remaining_cap <= 0:
                continue

            cand_list = [(gtc_val, cp) for gtc_val, cp in cand_list if cp.raw["id"] in available]
            if not cand_list:
                continue

            cand_list.sort(key=lambda x: (x[0], x[1].raw["id"]))
            group_index = _build_group_index([cp for _, cp in cand_list])
            multi_gids = {gid for gid, members in group_index.items() if len(members) >= 2}

            def _sort_key(item):
                gtc_val, cp = item
                is_leg2 = 1 if cp.raw.get("transfer_stage") == "waiting_leg2" else 0
                key = (cp.raw["origin_node"], cp.raw["dest_node"])
                is_multi = 1 if key in multi_gids else 0
                return (-is_leg2, -is_multi, gtc_val, cp.raw["id"])

            cand_list.sort(key=_sort_key)

            search_capacity = min(MAX_EXACT_SUBSET_SIZE, remaining_cap)

            top_n = max(1, 6 * search_capacity)
            candidate_pool = [cp for _, cp in cand_list[:top_n]]
            subsets = sample_subsets(candidate_pool, search_capacity, N_SUBSETS_DEFAULT)
            best = None
            for subset in subsets:
                # V3: Pass trunk_omega and sim_time to evaluate_subset
                result = evaluate_subset(net, node_coords, veh, subset,
                                         current_edge, weights, passengers_by_id,
                                         trunk_omega=omega_i, sim_time=current_time)
                if result is None:
                    continue
                if best is None or result["cost"] < best["cost"]:
                    best = result
            if best is None:
                continue

            # Check that all passengers in this subset are still available
            subset_still_available = all(cp.raw["id"] in available for cp in best["subset"])
            if not subset_still_available:
                continue
                
            assignments.append((vid, best))
            locally_assigned_vids.add(vid)
            phase1_assigned_counts[vid] = len(best["subset"])
            sub_i = compute_pigouvian_subsidy(omega_i)
            dm, l1m, l2m = _last_matched_by_trunk.get(trunk_idx, (0, 0, 0))
            for cp in best["subset"]:
                cp.assigned_trunk_id = trunk_idx
                cp.omega_at_assign = omega_i
                cp.p_match_at_assign = p_match
                cp.pigouvian_subsidy_at_assign = sub_i
                if cp.raw.get("transfer_stage") == "waiting_leg2":
                    cp.dispatch_phase = "phase1_leg2"
                    _last_phase_counts["phase1_leg2"] += 1
                    l2m += 1
                else:
                    cp.dispatch_phase = "phase1_direct"
                    _last_phase_counts["phase1_direct"] += 1
                    dm += 1
                available.pop(cp.raw["id"], None)
            _last_matched_by_trunk[trunk_idx] = (dm, l1m, l2m)

    # ── Phase 2 (Tier 2): Layer-2 2-Hop Soft-Route Transfers (Strictly Secondary) ──
    # Only riders NOT covered by a single 1-hop soft route enter Phase 2, using
    # strictly post-Phase-1 remaining trunk capacity and preferring pooled hop-1 vehicles.
    if not DISABLE_TRANSFERS and transfer_candidates_by_hop1 and _transfer_sm is not None:
        post_p1_records = []
        post_p1_cap_vids: Dict[int, int] = {}
        post_p1_idle_vids: Dict[int, int] = {}
        for v_rec in vehicle_records:
            r_vid = v_rec["vid"]
            p1_cnt = phase1_assigned_counts.get(r_vid, 0)
            r_cap = max(1, int(v_rec["capacity"]))
            r_onb = int(v_rec["onboard_count"])
            r_asgn = int(v_rec["assigned_count"]) + p1_cnt
            rem_after_p1 = max(0, r_cap - r_onb - r_asgn)
            post_rec = dict(v_rec)
            post_rec["assigned_count"] = r_asgn
            post_p1_records.append(post_rec)
            if r_vid not in locally_assigned_vids and rem_after_p1 > 0:
                for tidx in v_rec["trunks"]:
                    post_p1_cap_vids[tidx] = post_p1_cap_vids.get(tidx, 0) + 1
                    if r_onb == 0 and r_asgn == 0:
                        post_p1_idle_vids[tidx] = post_p1_idle_vids.get(tidx, 0) + 1

        post_p1_eff_supply: Dict[int, float] = {}
        if _equilibrium_controller is not None and num_active_trunks > 0:
            post_p1_eff_supply = _equilibrium_controller.compute_effective_supply(
                post_p1_records, num_active_trunks
            )
        else:
            for v_rec in post_p1_records:
                if (v_rec["capacity"] - v_rec["onboard_count"] - v_rec["assigned_count"]) > 0:
                    for tidx in v_rec["trunks"]:
                        post_p1_eff_supply[tidx] = post_p1_eff_supply.get(tidx, 0.0) + 1.0

        for hop1 in sorted(transfer_candidates_by_hop1.keys()):
            avail_hop1_vids = sorted(
                vid for vid, t_set in vehicle_trunk_map.items()
                if hop1 in t_set
                and vid in vehicle_positions
                and vid not in locally_assigned_vids
                and (vehicles[vid].capacity - len(vehicles[vid].assigned_passengers) - len(vehicles[vid].onboard_passengers)) > 0
            )
            if not avail_hop1_vids:
                continue

            cands = sorted(
                transfer_candidates_by_hop1[hop1],
                key=lambda item: (item[0].wait_remaining, item[0].raw["id"]),
            )
            for p, res, egress_node, access_node in cands:
                pid = p.raw["id"]
                if pid not in available:
                    continue
                hop2 = int(res["hop2_trunk"])
                hop2_sup = post_p1_eff_supply.get(hop2, 0.0)
                if (
                    post_p1_cap_vids.get(hop2, 0) < 1
                    or hop2_sup < 1.5
                    or planned_hop2_load.get(hop2, 0) >= max(1, int(hop2_sup))
                ):
                    continue

                try:
                    px, py = p.raw["origin_xy"]
                except (KeyError, TypeError):
                    continue

                hop1_veh_cands: List[Tuple[int, float, str]] = []
                for vid in avail_hop1_vids:
                    if vid in locally_assigned_vids:
                        continue
                    veh = vehicles[vid]
                    remaining_cap = veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)
                    if remaining_cap <= 0:
                        continue
                    is_empty = (not veh.assigned_passengers and not veh.onboard_passengers)
                    if is_empty:
                        if post_p1_idle_vids.get(hop1, 0) < 2 and trunk_omega.get(hop1, 0.0) > 0.0:
                            continue
                    current_edge, vx, vy = vehicle_positions[vid]
                    dsq = (px - vx) ** 2 + (py - vy) ** 2
                    if is_empty:
                        max_reach = min(EMPTY_VEHICLE_MAX_PICKUP_M, p.wait_remaining * SIGNALIZED_PICKUP_SPEED_MPS)
                        if dsq > max_reach ** 2:
                            continue
                    elif dsq > (p.wait_remaining * veh.speed_m_s) ** 2:
                        continue
                    if not passenger_feasible_for_vehicle(net, node_coords, veh, current_edge, p):
                        continue
                    dist_m = math.sqrt(dsq)
                    gtc = compute_gtc(dist_m / veh.speed_m_s, dist_m)
                    hop1_veh_cands.append((1 if is_empty else 0, gtc, vid))

                if not hop1_veh_cands:
                    continue

                hop1_veh_cands.sort()
                _transfer_sm.initialize_leg1(
                    p_raw=p.raw,
                    transfer_plan=res,
                    transfer_egress_node=egress_node,
                    transfer_access_node=access_node,
                    transfer_egress_xy=node_coords[egress_node],
                    transfer_access_xy=node_coords[access_node],
                    origin_bin=current_bin,
                )
                _reduced_choices_cache.pop(pid, None)

                best_choice = None
                omega_h1 = trunk_omega.get(hop1, 0.0)
                for is_empty_rank, _, vid in hop1_veh_cands[:5]:
                    veh = vehicles[vid]
                    current_edge = vehicle_positions[vid][0]
                    result = evaluate_subset(
                        net, node_coords, veh, [p],
                        current_edge, weights, passengers_by_id,
                        trunk_omega=omega_h1, sim_time=current_time,
                    )
                    if result is None:
                        continue
                    cand_key = (is_empty_rank, result["cost"], vid)
                    if best_choice is None or cand_key < best_choice[0]:
                        best_choice = (cand_key, vid, result, is_empty_rank)

                if best_choice is not None:
                    _, best_vid, best_res, was_empty = best_choice
                    p.dispatch_phase = "phase2_xfer"
                    p.assigned_trunk_id = hop1
                    p.omega_at_assign = omega_h1
                    p.p_match_at_assign = trunk_match_prob.get(hop1, 0.0)
                    p.pigouvian_subsidy_at_assign = compute_pigouvian_subsidy(omega_h1)
                    _last_phase_counts["phase2_xfer"] += 1
                    dm, l1m, l2m = _last_matched_by_trunk.get(hop1, (0, 0, 0))
                    _last_matched_by_trunk[hop1] = (dm, l1m + 1, l2m)
                    assignments.append((best_vid, best_res))
                    locally_assigned_vids.add(best_vid)
                    available.pop(pid, None)
                    planned_hop2_load[hop2] = planned_hop2_load.get(hop2, 0) + 1
                    if was_empty:
                        for tidx in vehicle_trunk_map.get(best_vid, ()):
                            post_p1_idle_vids[tidx] = max(0, post_p1_idle_vids.get(tidx, 0) - 1)
                else:
                    _transfer_sm.revert_unboarded_leg1(p.raw)
                    _reduced_choices_cache.pop(pid, None)

    # ── Phase 3 (Tier 3): Reserve / Proximity Fallback for Unserved Riders ──
    MAX_VEHICLES_PER_PASSENGER = 5
    expand_cells = 5

    # Safety sweep: ensure no unboarded waiting_leg1 remains before fallback delivers to true final dest.
    for _rem_pid in sorted(available.keys()):
        _rem_p = available[_rem_pid]
        if _rem_p.raw.get("transfer_stage") == "waiting_leg1":
            if _transfer_sm.revert_unboarded_leg1(_rem_p.raw):
                _reduced_choices_cache.pop(_rem_pid, None)

    ordered_fallback = sorted(
        (p for p in available.values() if p.raw.get("transfer_stage") != "walking_transfer"),
        key=lambda p: (0 if p.raw.get("transfer_stage") == "waiting_leg2" else 1, p.wait_remaining, p.raw["id"]),
    )

    for p in ordered_fallback:
        pid = p.raw["id"]
        if pid not in available:
            continue
        try:
            px, py = p.raw["origin_xy"]
        except (KeyError, TypeError):
            continue

        pcx = int(px // VEH_GRID_CELL)
        pcy = int(py // VEH_GRID_CELL)
        is_leg2 = (p.raw.get("transfer_stage") == "waiting_leg2")

        nearby: List[Tuple[float, str]] = []
        for dx in range(-expand_cells, expand_cells + 1):
            for dy in range(-expand_cells, expand_cells + 1):
                for vid in vehicle_grid.get((pcx + dx, pcy + dy), []):
                    veh = vehicles[vid]
                    remaining_cap = veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)
                    if remaining_cap <= 0:
                        continue
                    _, vx, vy = vehicle_positions[vid]
                    dsq = (px - vx) ** 2 + (py - vy) ** 2
                    is_empty = (not veh.assigned_passengers and not veh.onboard_passengers)
                    if is_empty:
                        max_reach = min(
                            LEG2_RESCUE_MAX_PICKUP_M if is_leg2 else EMPTY_VEHICLE_MAX_PICKUP_M,
                            p.wait_remaining * SIGNALIZED_PICKUP_SPEED_MPS,
                        )
                        if dsq > max_reach ** 2:
                            continue
                    elif dsq > (p.wait_remaining * veh.speed_m_s) ** 2:
                        continue
                    nearby.append((dsq, vid))

        nearby.sort()
        for dsq, vid in nearby[:MAX_VEHICLES_PER_PASSENGER]:
            if vid in locally_assigned_vids:
                continue
                
            veh = vehicles[vid]
            current_edge = vehicle_positions[vid][0]
            if not passenger_feasible_for_vehicle(net, node_coords, veh, current_edge, p):
                continue
            remaining_cap = veh.capacity - len(veh.assigned_passengers) - len(veh.onboard_passengers)
            if remaining_cap <= 0:
                continue

            # Dead-zone / Tier-3 reserve passengers: omega=0 (no subsidy, standard cost)
            result = evaluate_subset(net, node_coords, veh, [p],
                                     current_edge, weights, passengers_by_id,
                                     trunk_omega=0.0, sim_time=current_time)
            if result is not None:
                if not is_leg2:
                    p.raw["routing_mode"] = "fallback"
                    p.assigned_trunk_id = None
                p.dispatch_phase = "phase3_fallback"
                p.omega_at_assign = 0.0
                p.p_match_at_assign = 0.0
                p.pigouvian_subsidy_at_assign = 0.0
                _last_phase_counts["phase3_fallback"] += 1
                assignments.append((vid, result))
                locally_assigned_vids.add(vid)
                available.pop(pid, None)
                break

    return assignments


# ============================================================
# RESCUE PASS: 5km dispatch for passengers about to timeout
# ============================================================
# This is a lightweight O(stranded × idle_vehicles) scan that only fires
# for passengers whose wait_remaining is critically low.

RESCUE_WAIT_THRESHOLD = 180.0   # seconds remaining before timeout
RESCUE_RADIUS_SQ = 5000.0 ** 2  # 5km squared

def rescue_stranded_passengers(net, node_coords, vehicles, stranded_passengers,
                               weights, passengers_by_id, sim_time: Optional[float] = None):
    """
    For passengers about to timeout, find the nearest idle vehicle within 2km
    and assign them directly (single-passenger, no subset search needed).
    """
    if not stranded_passengers:
        return []

    # Build list of idle vehicles with their positions
    live_vids = set(traci.vehicle.getIDList())
    idle_vehicles = []
    for vid, veh in vehicles.items():
        if vid not in live_vids and not getattr(veh, 'is_virtually_parked', False):
            continue
        if getattr(veh, 'is_virtually_parked', False) and getattr(veh, 'park_waiting_pids', None):
            continue
        if veh.onboard_passengers or veh.assigned_passengers:
            continue
        if veh.capacity <= 0:
            continue
        try:
            if getattr(veh, 'is_virtually_parked', False):
                edge = veh.park_edge
            else:
                edge = traci.vehicle.getRoadID(vid)
            if not edge or edge.startswith(":"):
                continue
            ex, ey = _get_edge_coord(net, edge)
            idle_vehicles.append((vid, veh, edge, ex, ey))
        except Exception:
            continue

    if not idle_vehicles:
        return []

    assignments = []
    used_vids = set()

    for p in stranded_passengers:
        if p.assigned or p.rejected:
            continue
        try:
            px, py = p.raw["origin_xy"]
        except (KeyError, TypeError):
            continue

        # Find nearest idle vehicle that can physically arrive in time (within 2 km clamp)
        is_leg2 = (p.raw.get("transfer_stage") == "waiting_leg2")
        max_rescue_m = min(
            LEG2_RESCUE_MAX_PICKUP_M if is_leg2 else EMPTY_VEHICLE_MAX_PICKUP_M,
            p.wait_remaining * SIGNALIZED_PICKUP_SPEED_MPS,
        )
        best_dist_sq = float('inf')
        best_match = None
        for vid, veh, edge, vx, vy in idle_vehicles:
            if vid in used_vids:
                continue
            dsq = (px - vx) ** 2 + (py - vy) ** 2
            if dsq > max_rescue_m ** 2:
                continue
            if dsq < best_dist_sq:
                best_dist_sq = dsq
                best_match = (vid, veh, edge)

        if best_match is None:
            continue

        vid, veh, current_edge = best_match
        used_vids.add(vid)

        # Simple single-passenger evaluation
        result = evaluate_subset(net, node_coords, veh, [p],
                                 current_edge, weights, passengers_by_id,
                                 sim_time=sim_time)
        if result is not None:
            assignments.append((vid, result))

    return assignments


# ============================================================
# **NEW**: BOARDING + DROPOFF DETECTION (the missing logic)
# ============================================================

# ============================================================
# **NEW**: STALE ASSIGNMENT RELEASE
# ============================================================

# Stale-assignment timeout aligned with W_max (10 minutes)
STALE_ASSIGNMENT_TIMEOUT_S = 600.0


def release_stale_assignments(vehicles: Dict[str, VehicleState],
                              passengers_by_id: Dict[str, Passenger],
                              sim_time: float) -> int:
    """
    Releases assigned passengers if they remain unboarded beyond STALE_ASSIGNMENT_TIMEOUT_S
    (outside active curb dwell) and debits their waited time against wait_remaining.
    """
    released = 0
    for vid, veh in vehicles.items():
        park_waiting = set(getattr(veh, "park_waiting_pids", ()) or ())
        for pid in list(veh.assigned_passengers):
            if getattr(veh, "is_virtually_parked", False) and pid in park_waiting:
                continue
            p = passengers_by_id.get(pid)
            if p is None or p.rejected or p.completed:
                veh.assigned_passengers.remove(pid)
                veh.planned_event_order = [ev for ev in veh.planned_event_order if ev[1] != pid]
                continue
            if p.t_assigned is None:
                continue
            wait_since_assigned = sim_time - p.t_assigned
            if wait_since_assigned > STALE_ASSIGNMENT_TIMEOUT_S:
                # Release back to pool and debit elapsed assigned wait so stale riders cannot loop past W_max
                veh.assigned_passengers.remove(pid)
                veh.planned_event_order = [ev for ev in veh.planned_event_order if ev[1] != pid]
                if hasattr(veh, "park_waiting_pids") and pid in veh.park_waiting_pids:
                    veh.park_waiting_pids.remove(pid)
                p.assigned = False
                p.assigned_vehicle = None
                p.pickup_edge = None
                p.dropoff_edge = None
                p.pickup_node = None
                p.dropoff_node = None
                p.t_assigned = None
                p.wait_remaining = max(0.0, p.wait_remaining - wait_since_assigned)
                p.num_reassignments += 1
                released += 1
                if _telemetry_streams is not None:
                    _telemetry_streams.record_vehicle_event(vid, "stale_release")
                remove_pickup_walker(pid)
                log_detail(f"  [RELEASE] t={sim_time:6.0f}s  "
                      f"vehicle={vid:5s}  passenger={pid:6s}  "
                      f"(stuck for {wait_since_assigned:.0f}s, freeing capacity)")
    global _last_stale_releases
    _last_stale_releases = released
    return released


def _board_passenger_on_vehicle(veh: VehicleState, p: Passenger, sim_time: float) -> None:
    """Commits boarding transition for Leg-1, Leg-2 transfer, or single-hop passengers."""
    pid = p.raw["id"]
    if pid in veh.assigned_passengers:
        veh.assigned_passengers.remove(pid)
    if pid not in veh.onboard_passengers:
        veh.onboard_passengers.append(pid)

    t_stage = p.raw.get("transfer_stage")
    if t_stage == "waiting_leg1":
        _transfer_sm.on_leg1_boarded(p.raw, sim_time)
        p.raw["_leg1_vehicle"] = veh.vid
        p.t_boarded = sim_time
        p.t_boarded_leg1 = sim_time
        p.t_boarded_current_leg = sim_time
    elif t_stage == "waiting_leg2":
        _transfer_sm.on_leg2_boarded(p.raw, sim_time)
        p.leg2_vehicle_id = veh.vid
        if p.t_boarded is None:
            p.t_boarded = sim_time
        p.t_boarded_current_leg = sim_time
    else:
        p.t_boarded = sim_time
        p.t_boarded_current_leg = sim_time

    if p.pickup_node:
        p_walk = network_walk_distance(p.raw, p.pickup_node, "pickup")
        p.pickup_walk_m += p_walk
        p.total_walk_m += p_walk
    if _telemetry_streams is not None:
        _telemetry_streams.record_vehicle_event(veh.vid, "board")
    if p.is_logical:
        p.logical_state = "onboard"
    remove_pickup_walker(pid)


def _handle_passenger_deboard(net, veh: VehicleState, p: Passenger, sim_time: float) -> Tuple[bool, bool]:
    """
    Handles passenger deboarding at stop arrival:
      - onboard_leg1: transitions passenger to walking_transfer at transfer hub (NOT completed!).
      - onboard_leg2 / single-hop: records completion, dropoff walk, and evicts heavy cache.
    Returns (counted_as_final_dropoff, needs_dwell).
    """
    pid = p.raw["id"]
    if pid in veh.onboard_passengers:
        veh.onboard_passengers.remove(pid)

    start_leg_t = p.t_boarded_current_leg if p.t_boarded_current_leg is not None else (p.t_boarded or sim_time)
    leg_ivtt = max(0.0, sim_time - start_leg_t)

    if p.raw.get("transfer_stage") == "onboard_leg1":
        p.leg1_ivtt_s = leg_ivtt
        p.total_ivtt_s += leg_ivtt
        veh.leg1_dropped_count += 1
        _transfer_sm.on_leg1_deboarded(p.raw, sim_time)
        _reduced_choices_cache.pop(pid, None)

        p.assigned = False
        p.assigned_vehicle = None
        p.pickup_edge = None
        p.dropoff_edge = None
        p.pickup_node = None
        p.dropoff_node = None
        p.t_assigned = None
        p.t_boarded_current_leg = None
        p.logical_state = "walking_transfer"
        _logical_transfer_walkers[pid] = float(p.raw.get("t_transfer_ready", sim_time))

        log_detail(
            f"  [XFER-L1-DROP] t={sim_time:6.0f}s vehicle={veh.vid:5s} passenger={pid:6s} "
            f"walk_ready={p.raw.get('t_transfer_ready', sim_time):.1f}s"
        )
        if _telemetry_streams is not None:
            _telemetry_streams.record_vehicle_event(veh.vid, "drop", mode="xfer_leg1")
        return False, (DWELL_TIME_S > 0.0)

    # Final Leg-2 or single-hop deboard
    p.total_ivtt_s += leg_ivtt
    is_leg2_fin = (p.raw.get("transfer_stage") == "onboard_leg2")
    if is_leg2_fin:
        _transfer_sm.on_leg2_deboarded(p.raw, sim_time)
        plan = p.raw.get("transfer_plan", {})
        p.total_walk_m += float(plan.get("transfer_walk_distance_m", plan.get("walk_distance_m", 0.0)))

    veh.completed_passengers.append(pid)
    p.t_deboarded = sim_time
    if p.dropoff_node:
        d_walk = network_walk_distance(p.raw, p.dropoff_node, "dropoff")
        p.dropoff_walk_m += d_walk
        p.total_walk_m += d_walk
    if _telemetry_streams is not None:
        v_mode = "xfer_leg2" if is_leg2_fin else (p.raw.get("routing_mode") or "direct")
        _telemetry_streams.record_vehicle_event(veh.vid, "drop", mode=v_mode)

    walk_spawned = spawn_walking_from_dropoff(net, p, sim_time) if net is not None else False
    if not walk_spawned:
        p.completed = True
        p.t_completed = sim_time
        if p.is_logical:
            p.logical_state = "completed"
        _emit_terminal_passenger(p, sim_time, status="completed")
        evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
        log_detail(
            f"  [DROP]   t={sim_time:6.0f}s  vehicle={veh.vid:5s}  passenger={pid:6s}  "
            f"edge={p.dropoff_edge}  in_veh_time={p.total_ivtt_s:.0f}s"
            f"{'  (logical)' if p.is_logical else ''}"
        )
    else:
        log_detail(
            f"  [DEBOARD] t={sim_time:6.0f}s vehicle={veh.vid:5s} passenger={pid:6s} "
            f"edge={p.dropoff_edge} in_veh_time={p.total_ivtt_s:.0f}s (Walking to final dest...)"
        )
    return True, (DWELL_TIME_S > 0.0)


def update_virtually_parked_vehicles(vehicles: Dict[str, VehicleState],
                                     passengers_by_id: Dict[str, Passenger],
                                     sim_time: float) -> List[str]:
    """
    Resumes vehicles virtually parked at curb (waiting for walking riders or stop dwell)
    using reusable static per-edge TraCI route IDs (r_edge_{eid}) and re-applies the
    ordered stop sequence via set_vehicle_route so intermediate dropoffs are never truncated.
    """
    boarded_pids = []
    for vid, veh in list(vehicles.items()):
        if not getattr(veh, 'is_virtually_parked', False):
            continue

        resume_time = getattr(veh, 'park_resume_time', None)
        waiting_pids = list(getattr(veh, 'park_waiting_pids', []))

        can_resume = False
        if resume_time is not None and sim_time >= resume_time:
            can_resume = True
        elif waiting_pids and not getattr(veh, 'park_is_dwell', False):
            can_resume = all(
                (passengers_by_id.get(p_id) and (
                    passengers_by_id[p_id].logical_state in ("waiting_at_pickup", "waiting_leg2") or
                    passengers_by_id[p_id].raw.get("transfer_stage") == "waiting_leg2" or
                    (passengers_by_id[p_id].pickup_ready_time is not None and sim_time >= passengers_by_id[p_id].pickup_ready_time)
                ))
                for p_id in waiting_pids
            )

        if can_resume:
            park_edge = getattr(veh, 'park_edge', None) or (veh.current_route[0] if veh.current_route else _FALLBACK_SAFE_EDGE)

            # Commit curb boardings before computing remaining stops
            for p_id in waiting_pids:
                p = passengers_by_id.get(p_id)
                if (
                    p
                    and not p.completed
                    and not p.rejected
                    and p.assigned
                    and p.assigned_vehicle == vid
                    and p_id in veh.assigned_passengers
                ):
                    _board_passenger_on_vehicle(veh, p, sim_time)
                    boarded_pids.append(p_id)
                    log_detail(
                        f"  [BOARD-RESUME] t={sim_time:6.0f}s vehicle={vid:5s} passenger={p_id:6s} "
                        f"boarded after virtual parking/dwell at edge={park_edge}"
                    )
            veh.park_waiting_pids = []

            # Stay virtually parked with 0 empty VKT if no stops remain
            if not veh.onboard_passengers and not veh.assigned_passengers:
                veh.park_is_dwell = False
                veh.park_resume_time = None
                veh.park_timestamp = sim_time
                veh.planned_event_order = []
                veh.delta_used = 0.0
                _reset_route_tracking(veh)
                continue

            ordered_waypoints = _build_ordered_waypoints(veh, passengers_by_id, exclude_edge=park_edge)

            r_id = ensure_static_edge_route(park_edge)
            try:
                traci.vehicle.add(vid, r_id, depart="now", departPos="free", departSpeed="max", departLane="best")
                if ordered_waypoints:
                    set_vehicle_route(vid, ordered_waypoints)
                    try:
                        live_route = list(traci.vehicle.getRoute(vid))
                        if live_route:
                            veh.current_route = live_route
                            veh.planned_route = list(live_route)
                    except Exception:
                        veh.current_route = [park_edge] + ordered_waypoints
                        veh.planned_route = list(veh.current_route)
                else:
                    veh.current_route = [park_edge]
                    veh.planned_route = [park_edge]
                _reset_route_tracking(veh)
            except Exception as e:
                log_detail(f"  [WARN] Failed to re-inject virtually parked vehicle {vid}: {e}")

            veh.is_virtually_parked = False
            veh.park_resume_time = None
            veh.park_is_dwell = False

    return boarded_pids


def detect_pickups_and_dropoffs(vehicles: Dict[str, VehicleState],
                                passengers_by_id: Dict[str, Passenger],
                                sim_time: float,
                                net=None,
                                live_vids_set: Optional[Set[str]] = None) -> Tuple[List[str], List[str]]:
    """
    For every vehicle currently in TraCI:
      - Tracks exact edges newly traversed since the previous micro-step via
        veh.last_route_index (no stale 100-edge lookback window).
      - Pulls into curb virtual parking when DWELL_TIME_S > 0 or waiting for walking
        riders (co-travelers matched on the same step join park_waiting_pids).
      - Blocks instant 0-second teleport drops on newly boarded riders unless the
        dropoff edge occurs downstream in the same micro-step.

    Returns (boardings_this_step, dropoffs_this_step).
    """
    FALLBACK_LOOKBACK = 12
    boarded_pids = []
    dropped_pids = []
    live_vehicles = live_vids_set if live_vids_set is not None else set(traci.vehicle.getIDList())

    for vid, veh in vehicles.items():
        if vid not in live_vehicles:
            continue

        if not veh.assigned_passengers and not veh.onboard_passengers and not getattr(veh, "evacuate_needed", False):
            continue

        if getattr(veh, "evacuate_needed", False):
            veh.evacuate_needed = False
            for pid in list(veh.onboard_passengers):
                p = passengers_by_id.get(pid)
                if p and not p.completed and not p.rejected:
                    veh.onboard_passengers.remove(pid)
                    veh.evacuated_passengers.append(pid)
                    p.evacuated = True
                    p.rejected = True
                    p.rejection_reason = "routing_failure_onboard"
                    if p.raw.get("transfer_stage") in ("waiting_leg2", "walking_transfer", "onboard_leg2"):
                        _transfer_sm.on_leg2_stranded(p.raw, sim_time)
                    evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                    log_detail(f"  [EVAC-DROP] t={sim_time:6.0f}s vehicle={vid:5s} passenger={pid:6s}")
            for pid in list(veh.assigned_passengers):
                p = passengers_by_id.get(pid)
                if p and not p.completed and not p.rejected:
                    veh.assigned_passengers.remove(pid)
                    p.assigned = False
                    p.assigned_vehicle = None
                    p.rejected = True
                    p.rejection_reason = "routing_failure_assigned"
                    if p.raw.get("transfer_stage") in ("waiting_leg2", "walking_transfer", "onboard_leg2"):
                        _transfer_sm.on_leg2_stranded(p.raw, sim_time)
                    evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                    log_detail(f"  [EVAC-REJECT] t={sim_time:6.0f}s vehicle={vid:5s} passenger={pid:6s}")
            veh.planned_event_order = []
            _reset_route_tracking(veh)
            try:
                safe_edge = random.choice(_far_edge_candidates)[2] if _far_edge_candidates else _FALLBACK_SAFE_EDGE
                traci.vehicle.changeTarget(vid, safe_edge)
                traci.vehicle.resume(vid)
            except Exception:
                pass
            continue

        try:
            current_edge = traci.vehicle.getRoadID(vid)
            route = list(traci.vehicle.getRoute(vid))
            route_index = traci.vehicle.getRouteIndex(vid)
        except Exception:
            continue
        if not current_edge or current_edge.startswith(":"):
            continue

        # ── Build exact ordered edges traversed since the previous step ──────
        route_sig = (route[0], route[-1], len(route)) if route else ("", "", 0)
        if route_index is not None and route_index >= 0 and route:
            if route_sig == veh.last_route_sig and 0 <= veh.last_route_index <= route_index:
                lb_start = veh.last_route_index
            else:
                lb_start = max(0, route_index - FALLBACK_LOOKBACK)
            step_edges = [
                e for e in route[lb_start : min(len(route), route_index + 1)]
                if not e.startswith(":")
            ]
        else:
            step_edges = []

        if not step_edges or step_edges[-1] != current_edge:
            step_edges.append(current_edge)

        traversed: Set[str] = set(step_edges)
        first_pos: Dict[str, int] = {}
        for idx_e, eid in enumerate(step_edges):
            if eid not in first_pos:
                first_pos[eid] = idx_e

        veh.last_route_sig = route_sig
        veh.last_route_index = route_index if (route_index is not None and route_index >= 0) else -1
        veh.last_road_id = current_edge

        # ---- check pickups (board ready riders or park/dwell all co-travelers) ----
        vehicle_pulled_over = False
        newly_boarded_pos: Dict[str, int] = {}
        park_candidates: List[Tuple[Passenger, bool]] = []

        for pid in list(veh.assigned_passengers):
            p = passengers_by_id.get(pid)
            if p is None or p.completed or p.rejected or p.pickup_edge is None:
                continue
            if p.pickup_edge not in traversed:
                continue

            if p.t_pickup_veh_arrived is None:
                p.t_pickup_veh_arrived = sim_time

            is_ready = (
                (p.logical_state in ("waiting_at_pickup", "waiting_leg2"))
                or (p.raw.get("transfer_stage") == "waiting_leg2")
                or (p.pickup_ready_time is not None and sim_time >= p.pickup_ready_time)
            )

            if is_ready and DWELL_TIME_S <= 0.0:
                _board_passenger_on_vehicle(veh, p, sim_time)
                boarded_pids.append(pid)
                newly_boarded_pos[pid] = first_pos.get(p.pickup_edge, len(step_edges) - 1)
                log_detail(
                    f"  [BOARD]  t={sim_time:6.0f}s  vehicle={vid:5s}  passenger={pid:6s}  "
                    f"edge={p.pickup_edge}{'  (logical)' if p.is_logical else ''}"
                )
            else:
                park_candidates.append((p, is_ready))

        if park_candidates:
            veh.is_virtually_parked = True
            veh.park_edge = current_edge
            veh.park_timestamp = sim_time
            if not hasattr(veh, "park_waiting_pids") or veh.park_waiting_pids is None:
                veh.park_waiting_pids = []
            max_resume = getattr(veh, "park_resume_time", 0.0) or 0.0
            all_ready = True
            for p_cand, cand_ready in park_candidates:
                cpid = p_cand.raw["id"]
                if cpid not in veh.park_waiting_pids:
                    veh.park_waiting_pids.append(cpid)
                if cand_ready:
                    max_resume = max(max_resume, sim_time + DWELL_TIME_S)
                    log_detail(
                        f"  [DWELL-PICKUP] t={sim_time:6.0f}s vehicle={vid:5s} edge={p_cand.pickup_edge} "
                        f"dwell={DWELL_TIME_S:.1f}s passenger={cpid}"
                    )
                else:
                    all_ready = False
                    ready_t = p_cand.pickup_ready_time if p_cand.pickup_ready_time is not None else sim_time
                    max_resume = max(max_resume, ready_t + DWELL_TIME_S)
                    wait_sec = ready_t - sim_time
                    log_detail(
                        f"  [VIRTUAL-PARK] t={sim_time:6.0f}s vehicle={vid:5s} pulled off-road at "
                        f"{current_edge}, waiting {wait_sec:.1f}s for passenger={cpid}"
                    )
            veh.park_resume_time = max_resume
            veh.park_is_dwell = all_ready and (DWELL_TIME_S > 0.0)
            try:
                traci.vehicle.remove(vid)
            except Exception:
                pass
            vehicle_pulled_over = True

        if vehicle_pulled_over:
            continue

        # ---- check dropoffs ----
        needs_dropoff_dwell = False
        for pid in list(veh.onboard_passengers):
            p = passengers_by_id.get(pid)
            if p is None or p.completed or p.rejected or p.dropoff_edge is None:
                continue
            if p.dropoff_edge not in traversed:
                continue
            # Never instant-drop on the same micro-step as boarding unless dropoff appears strictly after pickup
            if pid in newly_boarded_pos:
                b_pos = newly_boarded_pos[pid]
                if not any(step_edges[idx] == p.dropoff_edge for idx in range(b_pos + 1, len(step_edges))):
                    continue
            counted_final, needs_dwell = _handle_passenger_deboard(net, veh, p, sim_time)
            if counted_final:
                dropped_pids.append(pid)
            if needs_dwell:
                needs_dropoff_dwell = True

        if needs_dropoff_dwell and (veh.onboard_passengers or veh.assigned_passengers):
            veh.is_virtually_parked = True
            veh.park_edge = current_edge
            veh.park_timestamp = sim_time
            veh.park_resume_time = sim_time + DWELL_TIME_S
            veh.park_is_dwell = True
            try:
                traci.vehicle.remove(vid)
            except Exception:
                pass

    return boarded_pids, dropped_pids

def _rescue_stuck_vehicles_and_passengers(net, vehicles: Dict[str, VehicleState], 
                                          passengers_by_id: Dict[str, Passenger], 
                                          sim_time: float, live_vehicles: set,
                                          cooldown_mode: bool = False) -> Tuple[List[str], List[str], List[Passenger]]:
    """
    Actively detect and rescue vehicles that are trapped in microscopic routing errors
    (e.g., "No connection" warnings) or permanent traffic jams.
    If a vehicle fails to reach a passenger's dropoff after a long time, we organically
    drop the passenger at the vehicle's current safe location and let them walk the rest.
    """
    forced_boardings = []
    forced_dropoffs = []
    forced_rejections = []

    for vid in list(vehicles.keys()):
        veh = vehicles[vid]
        
        # If it is successfully driving, clear any pending respawn timers
        if vid in live_vehicles:
            veh._respawn_time = 0.0
            
        if vid not in live_vehicles:
            # If vehicle is virtually parked, it's alive and healthy in virtual parking!
            if getattr(veh, 'is_virtually_parked', False):
                continue

            # Check if it's waiting in the depart queue
            try:
                traci.vehicle.getRouteID(vid)
                continue  # Still known to SUMO (waiting to depart)
            except Exception:
                pass

            # Vehicle vanished from SUMO (reached destination, teleported, or despawned)
            if cooldown_mode and not veh.onboard_passengers and not veh.assigned_passengers:
                del vehicles[vid]
                continue

            # Safe edge determination
            safe_edge = getattr(veh, 'last_road_id', None)
            if not safe_edge or safe_edge.startswith(":"):
                safe_edge = getattr(veh, 'park_edge', None) or (veh.current_route[-1] if veh.current_route else (_far_edge_candidates[0][2] if _far_edge_candidates else _FALLBACK_SAFE_EDGE))

            # Deboard any remaining onboard passengers safely
            for pid in list(veh.onboard_passengers):
                p = passengers_by_id.get(pid)
                if p and not p.completed and not p.rejected:
                    counted_final, _ = _handle_passenger_deboard(net, veh, p, sim_time)
                    if counted_final:
                        forced_dropoffs.append(pid)
                        log_detail(f"  [RESCUE-DROP] t={sim_time:6.0f}s vehicle={vid:5s} passenger={pid:6s} deboarded at edge={safe_edge}")

            # Reset any unboarded assigned passengers so they can be reassigned
            for pid in list(veh.assigned_passengers):
                p = passengers_by_id.get(pid)
                if p and not p.completed and not p.rejected:
                    p.assigned = False
                    p.assigned_vehicle = None
            veh.assigned_passengers = []

            # Put vehicle safely into Virtual Parking to maintain 100% fleet availability!
            veh.is_virtually_parked = True
            veh.park_edge = safe_edge
            veh.current_route = [safe_edge]
            veh.planned_route = [safe_edge]
            veh.planned_event_order = []
            _reset_route_tracking(veh)
            veh.immortality_until = 0.0
            veh._respawn_time = 0.0
            veh.delta_used = 0.0
            log_detail(f"  [RESCUE-PARK] t={sim_time:6.0f}s vehicle={vid:5s} safely preserved in virtual parking at edge={safe_edge}")
            continue
        
        current_edge = traci.vehicle.getRoadID(vid)
        
        # If the vehicle is deadlocked inside an intersection (edge starts with ':'), 
        # we still want to evaluate timeouts! We just need a valid non-internal edge to drop them on.
        safe_drop_edge = current_edge
        if not current_edge or current_edge.startswith(":"):
            safe_drop_edge = getattr(veh, 'last_road_id', None) or _FALLBACK_SAFE_EDGE
            if safe_drop_edge.startswith(":"):
                safe_drop_edge = _FALLBACK_SAFE_EDGE

        # 1. Rescue Onboard Passengers (measure current leg duration so Leg-2 riders retain full budget)
        for pid in list(veh.onboard_passengers):
            p = passengers_by_id.get(pid)
            if not p or p.completed or p.rejected:
                continue

            leg_start = p.t_boarded_current_leg if p.t_boarded_current_leg is not None else p.t_boarded
            time_in_car = sim_time - (leg_start if leg_start is not None else sim_time)
            max_allowed_time = 5400.0

            if time_in_car > max_allowed_time:
                veh.onboard_passengers.remove(pid)
                veh.evacuated_passengers.append(pid)
                p.evacuated = True
                p.rejected = True
                p.t_rejected = sim_time
                p.rejection_reason = "deadlock_timeout_onboard"
                forced_rejections.append(p)
                if p.raw.get("transfer_stage") in ("waiting_leg2", "walking_transfer", "onboard_leg2"):
                    _transfer_sm.on_leg2_stranded(p.raw, sim_time)
                _emit_terminal_passenger(p, sim_time, status="evacuated")
                evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)

                log_detail(f"  [RESCUE-EVAC] t={sim_time:6.0f}s vehicle={vid:5s} passenger={pid:6s} "
                           f"edge={safe_drop_edge} (Evacuated due to deadlock)")

        # 2. Rescue Assigned Passengers (Pickup failure)
        for pid in list(veh.assigned_passengers):
            p = passengers_by_id.get(pid)
            if not p or p.completed or p.rejected:
                continue

            time_waiting = sim_time - (p.t_assigned or float(p.raw["t_req"]))
            if time_waiting > 5400.0:
                veh.assigned_passengers.remove(pid)
                p.assigned = False
                p.assigned_vehicle = None
                p.rejected = True
                p.t_rejected = sim_time
                p.rejection_reason = "vehicle_deadlocked_before_pickup"
                forced_rejections.append(p)
                if p.raw.get("transfer_stage") in ("waiting_leg2", "walking_transfer", "onboard_leg2"):
                    _transfer_sm.on_leg2_stranded(p.raw, sim_time)
                _emit_terminal_passenger(p, sim_time, status="rejected")
                evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                log_detail(f"  [RESCUE-REJECT] t={sim_time:6.0f}s vehicle={vid:5s} passenger={pid:6s} "
                           f"(Vehicle deadlocked, passenger gave up)")

    return forced_boardings, forced_dropoffs, forced_rejections


# ============================================================
# LOGICAL PASSENGER STATE TRACKING
# ============================================================

# Global tracking for logical passengers whose state is managed in Python memory
# (used when USE_PHYSICAL_PASSENGERS = False).
_logical_walkers_to_pickup: Dict[str, float] = {}     # pid → pickup_ready_time
_logical_walkers_from_dropoff: Dict[str, float] = {}   # pid → dropoff_complete_time


def update_logical_passengers(passengers_by_id: Dict[str, Passenger],
                              sim_time: float) -> Tuple[int, List[str]]:
    """
    Advance the logical passenger state machine. Called at every simulation
    micro-step when USE_PHYSICAL_PASSENGERS is False.

    State transitions:
      walking_to_pickup  →  waiting_at_pickup    (when sim_time ≥ pickup_ready_time)
      walking_to_dropoff →  completed            (when sim_time ≥ dropoff_complete_time)

    Returns (pickup_arrivals, dropoff_completed_pids).
    """
    pickup_arrivals = 0
    dropoff_completed_pids: List[str] = []

    # ── Walking-to-pickup transitions ──
    for pid in list(_logical_walkers_to_pickup.keys()):
        ready_time = _logical_walkers_to_pickup[pid]
        if sim_time >= ready_time:
            p = passengers_by_id.get(pid)
            if p and p.logical_state == "walking_to_pickup":
                p.logical_state = "waiting_at_pickup"
                p.pickup_ready_time = ready_time
                pickup_arrivals += 1
                log_detail(f"  [LOGICAL] t={sim_time:6.0f}s  passenger={pid:6s}  "
                           f"walking_to_pickup → waiting_at_pickup")
            del _logical_walkers_to_pickup[pid]

    # ── Walking-transfer transitions (Leg 1 -> Leg 2 hub arrival) ──
    for pid in list(_logical_transfer_walkers.keys()):
        ready_time = _logical_transfer_walkers[pid]
        if sim_time >= ready_time:
            p = passengers_by_id.get(pid)
            if p and not p.completed and not p.rejected:
                if _transfer_sm.check_walking_ready(p.raw, sim_time, leg2_w_max=float(p.raw.get("W_max", 600.0))):
                    p.logical_state = "waiting_leg2"
                    p.wait_remaining = float(p.raw.get("W_max", 600.0))
                    p.pickup_ready_time = ready_time
                    p.assigned = False
                    p.assigned_vehicle = None
                    pickup_arrivals += 1
                    log_detail(f"  [XFER-WALK-DONE] t={sim_time:6.0f}s passenger={pid:6s} ready at Leg-2 hub")
            del _logical_transfer_walkers[pid]

    # ── Walking-from-dropoff transitions ──
    for pid in list(_logical_walkers_from_dropoff.keys()):
        complete_time = _logical_walkers_from_dropoff[pid]
        if sim_time >= complete_time:
            p = passengers_by_id.get(pid)
            if p and p.logical_state == "walking_to_dropoff":
                p.logical_state = "completed"
                p.completed = True
                p.t_completed = sim_time
                p.dropoff_complete_time = complete_time
                dropoff_completed_pids.append(pid)
                _emit_terminal_passenger(p, sim_time, status="completed")
                evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                log_detail(f"  [LOGICAL] t={sim_time:6.0f}s  passenger={pid:6s}  "
                           f"walking_to_dropoff → completed  "
                           f"trip_time={sim_time - float(p.raw['t_req']):.0f}s")
            del _logical_walkers_from_dropoff[pid]

    return pickup_arrivals, dropoff_completed_pids


# ============================================================
# PHYSICAL WALKING MODEL (traci.person)
# ============================================================

# Global tracking for walking person entities
# Key = person_id (e.g. "walk_p42_pickup"), Value = passenger_id (e.g. "p42")
_walkers_to_pickup: Dict[str, str] = {}    # currently walking to pickup
_walkers_from_dropoff: Dict[str, str] = {} # currently walking from dropoff


def _compute_walking_edges(net, from_edge: str, to_edge: str) -> List[str]:
    """
    Compute a valid walking route (list of edges) from from_edge to to_edge.
    Uses traci.simulation.findRoute with pedestrian vClass for proper
    pedestrian routing.  Falls back to vehicle routing if no ped route found.
    """
    try:
        # Try pedestrian routing via findIntermodalRoute
        stages = traci.simulation.findIntermodalRoute(
            from_edge, to_edge, modes="", pType="", vType="",
            walkFactor=1.0,
        )
        # Collect all edges from walking stages
        walk_edges = []
        for stage in stages:
            for e in stage.edges:
                if not e.startswith(":"):
                    if not walk_edges or walk_edges[-1] != e:
                        walk_edges.append(e)
        if walk_edges:
            return walk_edges
    except Exception:
        pass



    # Last resort: return empty (caller will skip spawning)
    return []


def spawn_walking_to_pickup(net, passenger: "Passenger", sim_time: float):
    """
    Handle passenger walking from origin to assigned pickup edge.

    - If USE_PHYSICAL_PASSENGERS is True:  spawns a traci.person entity.
    - If USE_PHYSICAL_PASSENGERS is False: calculates pickup_ready_time
      using network walking distance and registers the passenger in the
      logical state machine.
    """
    pid = passenger.raw["id"]

    # ── Logical passenger model ──────────────────────────────────────────
    if not USE_PHYSICAL_PASSENGERS:
        # Calculate network walking distance from origin to pickup
        walk_dist = network_walk_distance(passenger.raw, passenger.pickup_node, "pickup")
        walk_time = walk_dist / WALKING_SPEED_M_S if walk_dist > 0 else 0.0
        passenger.pickup_ready_time = sim_time + walk_time
        passenger.logical_state = "walking_to_pickup"

        if walk_time > 0.0:
            _logical_walkers_to_pickup[pid] = passenger.pickup_ready_time
        else:
            # Zero walk distance: immediately ready
            passenger.logical_state = "waiting_at_pickup"

        log_detail(f"  [LOGICAL-SPAWN] t={sim_time:6.0f}s  passenger={pid:6s}  "
                   f"walk_dist={walk_dist:.1f}m  walk_time={walk_time:.1f}s  "
                   f"state={passenger.logical_state}")
        return

    # ── Physical passenger model (legacy traci.person) ───────────────────
    person_id = f"walk_{pid}_pickup"

    # Don't double-spawn (use dict lookup instead of TraCI call)
    if person_id in _walkers_to_pickup:
        return

    origin_edge = node_to_edge(net, passenger.raw["origin_node"], vclass="pedestrian")
    pickup_edge = passenger.pickup_edge

    if origin_edge is None or pickup_edge is None:
        return

    # Skip zero-walk cases (origin == pickup): no physical walking needed
    if origin_edge == pickup_edge:
        return

    try:
        walk_edges = _compute_walking_edges(net, origin_edge, pickup_edge)

        # Safety: only spawn if we got a valid multi-edge route
        if not walk_edges or len(walk_edges) < 1:
            return

        # Create person and add walking stage
        walk_speed = float(passenger.raw.get("walk_speed", 1.24))
        traci.person.add(person_id, origin_edge, pos=0.0, depart=sim_time + HEATUP_SEC,
                         typeID="DEFAULT_PEDTYPE")
        traci.person.setSpeed(person_id, walk_speed)
        traci.person.appendWalkingStage(person_id, walk_edges, arrivalPos=-1)

        _walkers_to_pickup[person_id] = pid

    except traci.TraCIException as e:
        # Non-fatal: the ghost tracking still works without the person entity
        # Clean up if person was partially added
        try:
            traci.person.remove(person_id)
        except Exception:
            pass
    except Exception as e:
        try:
            traci.person.remove(person_id)
        except Exception:
            pass


def spawn_walking_from_dropoff(net, passenger: "Passenger", sim_time: float) -> bool:
    """
    Handle passenger walking from dropoff edge to final destination.

    - If USE_PHYSICAL_PASSENGERS is True:  spawns a traci.person entity.
    - If USE_PHYSICAL_PASSENGERS is False: calculates dropoff_complete_time
      using network walking distance and registers the passenger in the
      logical state machine.

    Returns True if a walk was successfully spawned/registered, False otherwise.
    """
    pid = passenger.raw["id"]

    # ── Logical passenger model ──────────────────────────────────────────
    if not USE_PHYSICAL_PASSENGERS:
        walk_dist = network_walk_distance(passenger.raw, passenger.dropoff_node, "dropoff")
        walk_time = walk_dist / WALKING_SPEED_M_S if walk_dist > 0 else 0.0

        if walk_time <= 0.0:
            # No walk needed: instantly completed
            return False

        passenger.dropoff_complete_time = sim_time + walk_time
        passenger.logical_state = "walking_to_dropoff"
        _logical_walkers_from_dropoff[pid] = passenger.dropoff_complete_time

        log_detail(f"  [LOGICAL-DROPWALK] t={sim_time:6.0f}s  passenger={pid:6s}  "
                   f"walk_dist={walk_dist:.1f}m  walk_time={walk_time:.1f}s")
        return True

    # ── Physical passenger model (legacy traci.person) ───────────────────
    person_id = f"walk_{pid}_dropoff"

    dropoff_edge = passenger.dropoff_edge
    dest_edge = node_to_edge(net, passenger.raw["dest_node"], vclass="pedestrian")

    if dropoff_edge is None or dest_edge is None:
        return False

    # If dropoff == destination, no walk needed
    if dropoff_edge == dest_edge:
        return False

    try:
        walk_edges = _compute_walking_edges(net, dropoff_edge, dest_edge)

        # Skip if no valid route found
        if not walk_edges:
            return False

        walk_speed = float(passenger.raw.get("walk_speed", 1.24))
        traci.person.add(person_id, dropoff_edge, pos=0.0, depart=sim_time + HEATUP_SEC,
                         typeID="DEFAULT_PEDTYPE")
        traci.person.setSpeed(person_id, walk_speed)
        traci.person.appendWalkingStage(person_id, walk_edges, arrivalPos=-1)

        _walkers_from_dropoff[person_id] = pid
        return True

    except traci.TraCIException:
        # Non-fatal: dropoff walking is purely visual; clean up
        try:
            traci.person.remove(person_id)
        except Exception:
            pass
        return False
    except Exception:
        try:
            traci.person.remove(person_id)
        except Exception:
            pass
        return False


def cleanup_arrived_walkers(passengers_by_id: Dict[str, "Passenger"], sim_time: float) -> Tuple[int, List[str]]:
    """
    Remove walker entries for persons that have finished their walking
    stage. Returns count of pickup walkers cleaned up, and a list of passenger
    IDs who successfully finished their dropoff walk.

    When USE_PHYSICAL_PASSENGERS is False, logical walkers are handled by
    update_logical_passengers() instead, so this function only processes
    physical TraCI person entities.
    """
    # ── Logical passenger model: delegate to update_logical_passengers ──
    if not USE_PHYSICAL_PASSENGERS:
        pickup_arrivals, dropoff_pids = update_logical_passengers(passengers_by_id, sim_time)
        return pickup_arrivals, dropoff_pids

    # ── Physical passenger model ─────────────────────────────────────────
    try:
        live_persons = set(traci.person.getIDList())
    except Exception:
        live_persons = set()

    pickup_cleaned = 0
    for person_id in list(_walkers_to_pickup.keys()):
        if person_id not in live_persons:
            del _walkers_to_pickup[person_id]
            pickup_cleaned += 1

    dropped_pids = []
    for person_id, pid in list(_walkers_from_dropoff.items()):
        if person_id not in live_persons:
            del _walkers_from_dropoff[person_id]
            p = passengers_by_id.get(pid)
            if p and not p.completed:
                p.completed = True
                p.t_completed = sim_time
                dropped_pids.append(pid)
                _emit_terminal_passenger(p, sim_time, status="completed")
                evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                log_detail(f"  [DROP]   t={sim_time:6.0f}s  passenger={pid:6s}  (Arrived at true dest)  trip_time={sim_time - float(p.raw['t_req']):.0f}s")

    return pickup_cleaned, dropped_pids


def remove_pickup_walker(passenger_id: str):
    """
    Remove the walking-to-pickup person entity for a passenger (called
    when boarding is detected, regardless of whether the person entity
    has arrived at the pickup edge yet — the ghost tracking is authoritative).

    For logical passengers, simply removes from the logical tracking dict.
    """
    if not USE_PHYSICAL_PASSENGERS:
        _logical_walkers_to_pickup.pop(passenger_id, None)
        return

    person_id = f"walk_{passenger_id}_pickup"
    try:
        if person_id in _walkers_to_pickup:
            del _walkers_to_pickup[person_id]
        live_persons = set(traci.person.getIDList())
        if person_id in live_persons:
            traci.person.remove(person_id)
    except Exception:
        pass


# ============================================================
# IMMORTALITY (unchanged — proven to work in trace)
# ============================================================

# ── Pre-computed idle-vehicle spatial grid for O(1) density lookups ────────
# Cell size matches the density-check radius (800m) so a 3×3 neighbourhood
# lookup covers the full circle without iterating over the entire fleet.
_IDLE_GRID_CELL = 800.0

def build_idle_vehicle_grid(net, vehicles: Dict[str, VehicleState],
                            live_vids: Set[str]) -> Dict[Tuple[int,int], int]:
    """
    Build a grid counting idle (empty, no assignments) vehicles per cell.
    Called ONCE per simulation step — O(n) where n = fleet size.
    Returns {(cx, cy): count}.
    """
    grid: Dict[Tuple[int,int], int] = {}
    for vid, veh in vehicles.items():
        if vid not in live_vids:
            continue
        if veh.onboard_passengers or veh.assigned_passengers:
            continue  # not idle
        try:
            edge = traci.vehicle.getRoadID(vid)
            if not edge or edge.startswith(":"):
                continue
            ex, ey = _get_edge_coord(net, edge)
            cell = (int(ex // _IDLE_GRID_CELL), int(ey // _IDLE_GRID_CELL))
            grid[cell] = grid.get(cell, 0) + 1
        except Exception:
            pass
    return grid


def _count_idle_nearby(idle_grid: Dict[Tuple[int,int], int],
                       cx: float, cy: float, own_vid_counted: bool = True) -> int:
    """
    Count idle vehicles in the 3×3 neighbourhood of (cx, cy).
    Runs in O(9) — constant time regardless of fleet size.
    Subtract 1 if the querying vehicle itself is idle and was counted.
    """
    cell_x = int(cx // _IDLE_GRID_CELL)
    cell_y = int(cy // _IDLE_GRID_CELL)
    total = 0
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            total += idle_grid.get((cell_x + dx, cell_y + dy), 0)
    # Subtract self (the vehicle asking is itself idle and in the grid)
    if own_vid_counted:
        total -= 1
    return total


def maybe_extend_vehicle(net, real_edges, veh: VehicleState, sim_time: float,
                         passengers_by_id: Dict[str, Passenger],
                         cooldown_mode: bool = False,
                         live_vids_set: Optional[Set[str]] = None,
                         idle_grid: Optional[Dict[Tuple[int,int], int]] = None):
    if getattr(veh, 'is_virtually_parked', False):
        if veh.assigned_passengers or veh.onboard_passengers or getattr(veh, 'park_waiting_pids', None):
            return
    if live_vids_set is not None:
        if veh.vid not in live_vids_set:
            return
    elif veh.vid not in traci.vehicle.getIDList():
        return
    try:
        if getattr(veh, 'is_virtually_parked', False):
            current_edge = veh.park_edge
            route = [veh.park_edge]
            idx = 0
            remaining = [veh.park_edge]
        else:
            route = list(traci.vehicle.getRoute(veh.vid))
            idx = traci.vehicle.getRouteIndex(veh.vid)
            current_edge = traci.vehicle.getRoadID(veh.vid)
            if idx < 0 or not route:
                return
            remaining = route[idx:]
            if not remaining or remaining[0] != current_edge:
                remaining = [current_edge] + [e for e in remaining if e != current_edge]
        ordered_waypoints = _build_ordered_waypoints(veh, passengers_by_id, exclude_edge=current_edge)

        if ordered_waypoints:
            needs_reroute = (len(remaining) <= 5) or (not _waypoints_covered_in_order(remaining, ordered_waypoints))
            if not needs_reroute or sim_time < veh.immortality_until:
                return

            try:
                set_vehicle_route(veh.vid, ordered_waypoints)
                actual_route = list(traci.vehicle.getRoute(veh.vid))
                veh.current_route = actual_route
                veh.planned_route = actual_route
                _reset_route_tracking(veh)
                log_detail(
                    f"  [EXTEND-STOPS] t={sim_time:6.0f}s  vehicle={veh.vid:5s}  "
                    f"preserving ordered waypoints ({len(ordered_waypoints)} stops)"
                )
            except Exception as e:
                if "RoutingFailedError" in str(e):
                    veh.evacuate_needed = True
                log_detail(f"  [WARN] maybe_extend_vehicle failed routing for {veh.vid}: {e}")

            veh.immortality_until = sim_time + 10.0
            return

        if len(remaining) <= 50 and sim_time >= veh.immortality_until:
            # Rule D (Clean Terminus Re-Parking & Zero Empty Cruising):
            if getattr(veh, "rebalance_target_trunk", None) is not None and len(remaining) > 2 and not cooldown_mode:
                veh.immortality_until = sim_time + 10.0
                return

            veh.is_virtually_parked = True
            veh.park_edge = current_edge
            veh.park_timestamp = sim_time
            veh.park_is_dwell = False
            veh.is_rebalancing = False
            veh.rebalance_target_trunk = None
            veh.planned_event_order = []
            _reset_route_tracking(veh)
            try:
                traci.vehicle.remove(veh.vid)
            except Exception:
                pass
            veh.immortality_until = sim_time + 10.0
            veh.delta_used = 0.0
            return
    except Exception:
        return


def run_equilibrium_rebalancing_step(
    net,
    vehicles: Dict[str, VehicleState],
    live_vids_now: Set[str],
    sim_time: float,
) -> int:
    """
    Unified asymmetric Omega_k(t) corridor balancing pass using spatially aligned
    corridor demand indices and true all-vehicle supply:
      - Suppresses phantom off-peak rebalancing when live corridor demand == 0.
      - Moves 0 vehicles if no corridor is undersupplied (Rule A).
      - Pulls idle/parked donors strictly from oversupplied corridors or off-corridor idle (Rule B).
      - Routes donor directly to corridor staging midpoint and parks there (no full-trunk empty patrol).
    """
    global _last_rebalance_in, _last_rebalance_out, _last_rebalance_dispatches
    _last_rebalance_in = {}
    _last_rebalance_out = {}
    _last_rebalance_dispatches = 0

    if DISABLE_REBALANCING or _equilibrium_controller is None:
        return 0

    if sum(_trunk_demand.values()) == 0 and _equilibrium_controller.get_diurnal_intensity(sim_time) < 0.25:
        return 0

    current_bin = str(int((sim_time % 86400) / 1800))
    _rebuild_trunk_edge_index(current_bin)
    active_trunks = _dynamic_soft_routes.get(current_bin, [])
    num_trunks = len(active_trunks)
    if num_trunks == 0:
        return 0

    vehicle_records = []
    donor_candidates = []

    for vid, veh in vehicles.items():
        is_parked = bool(getattr(veh, "is_virtually_parked", False))
        if vid not in live_vids_now and not is_parked:
            continue

        trunks_for_veh: Set[int] = set()
        edge = None
        if is_parked:
            edge = veh.park_edge
            if edge and edge in _trunk_edge_index:
                trunks_for_veh.update(_trunk_edge_index[edge])
        else:
            try:
                edge = traci.vehicle.getRoadID(vid)
            except Exception:
                edge = None
            if edge and not edge.startswith(":") and edge in _trunk_edge_index:
                trunks_for_veh.update(_trunk_edge_index[edge])
            for re in veh.current_route[:10]:
                if re in _trunk_edge_index:
                    trunks_for_veh.update(_trunk_edge_index[re])

        vehicle_records.append({
            "vid": vid,
            "capacity": veh.capacity,
            "onboard_count": len(veh.onboard_passengers),
            "assigned_count": len(veh.assigned_passengers),
            "trunks": trunks_for_veh,
            "rebalance_target_trunk": getattr(veh, "rebalance_target_trunk", None),
            "is_virtually_parked": is_parked,
        })

        if (
            is_parked
            and edge
            and not veh.onboard_passengers
            and not veh.assigned_passengers
            and not getattr(veh, "park_waiting_pids", None)
            and not getattr(veh, "park_is_dwell", False)
            and not getattr(veh, "is_rebalancing", False)
        ):
            xy = _edge_midpoints.get(edge)
            if xy is None:
                try:
                    xy = _get_edge_coord(net, edge)
                except Exception:
                    continue
            t_cand = _trunk_edge_index.get(edge)
            curr_trunk = min(t_cand) if t_cand else None
            donor_candidates.append({
                "vid": vid,
                "park_edge": edge,
                "xy": xy,
                "park_duration_s": max(0.0, sim_time - float(getattr(veh, "park_timestamp", 0.0))),
                "current_trunk": curr_trunk,
                "speed_mps": veh.speed_m_s,
            })

    if not donor_candidates:
        return 0

    eff_supply = _equilibrium_controller.compute_effective_supply(vehicle_records, num_trunks)
    eff_demand, omega_map = _equilibrium_controller.compute_equilibrium_indices(
        sim_time=sim_time,
        live_demand_by_trunk={k: float(v) for k, v in _trunk_demand.items()},
        effective_supply_by_trunk=eff_supply,
        num_trunks=num_trunks,
        total_fleet_size=max(1, len(vehicles)),
    )

    trunk_target_edges = {
        tidx: trunk[len(trunk) // 2]
        for tidx, trunk in enumerate(active_trunks)
        if trunk
    }
    dispatches = _equilibrium_controller.plan_rebalancing_dispatches(
        sim_time=sim_time,
        omega_by_trunk=omega_map,
        eff_demand_by_trunk=eff_demand,
        eff_supply_by_trunk=eff_supply,
        donor_candidates=donor_candidates,
        trunk_target_edges=trunk_target_edges,
        total_fleet_size=max(1, len(vehicles)),
    )

    dispatched_count = 0
    for d in dispatches:
        vid = d["vid"]
        veh = vehicles.get(vid)
        if veh is None or not getattr(veh, "is_virtually_parked", False):
            continue
        tidx = int(d["target_trunk"])
        from_tidx = d.get("from_trunk")
        target_edge = d["target_edge"]
        waypoints = [target_edge]
        park_edge = getattr(veh, "park_edge", None) or _FALLBACK_SAFE_EDGE
        if not park_edge:
            continue

        try:
            r_id = ensure_static_edge_route(park_edge)
            traci.vehicle.add(vid, r_id, depart="now", departPos="free", departSpeed="max", departLane="best")
            set_vehicle_route(vid, waypoints, is_patrol=False)
            veh.current_route = list(traci.vehicle.getRoute(vid))
            veh.planned_route = list(veh.current_route)
            veh.is_virtually_parked = False
            veh.park_is_dwell = False
            veh.is_rebalancing = True
            veh.rebalance_target_trunk = tidx
            veh.delta_used = 0.0
            veh.immortality_until = sim_time + 10.0
            dispatched_count += 1
            _last_rebalance_in[tidx] = _last_rebalance_in.get(tidx, 0) + 1
            if from_tidx is not None:
                _last_rebalance_out[int(from_tidx)] = _last_rebalance_out.get(int(from_tidx), 0) + 1
            if _telemetry_streams is not None:
                _telemetry_streams.record_vehicle_event(vid, "rebalance_dispatch")
        except Exception as e:
            try:
                traci.vehicle.remove(vid)
            except Exception:
                pass
            veh.is_virtually_parked = True
            veh.is_rebalancing = False
            veh.rebalance_target_trunk = None
            log_detail(f"  [WARN] Equilibrium rebalance dispatch failed for {vid}: {e}")

    _last_rebalance_dispatches = dispatched_count
    return dispatched_count


# ============================================================
# POST-HORIZON COOLDOWN: deliver all assigned / onboard passengers
# ============================================================

def _route_vehicle_to_pending_stops(net, real_edges, vid: str,
                                     veh: VehicleState,
                                     passengers_by_id: Dict[str, Passenger],
                                     sim_time: float):
    """
    Build a new route for *vid* that visits, in order:
      1. pickup edges of any still-assigned (not-yet-boarded) passengers
      2. dropoff edges of all onboard passengers (including those just picked up)
    Then append a short tail so SUMO doesn't delete the vehicle prematurely.
    """
    if vid not in traci.vehicle.getIDList():
        return
    try:
        current_edge = traci.vehicle.getRoadID(vid)
    except Exception:
        return
    if not current_edge or current_edge.startswith(":"):
        return

    waypoints = _build_ordered_waypoints(veh, passengers_by_id, exclude_edge=current_edge)
    if not waypoints:
        return

    stitched, _, _ = stitch_route_through_waypoints(current_edge, waypoints)
    if stitched:
        try:
            set_vehicle_route(vid, waypoints)
            veh.current_route = list(stitched)
            veh.planned_route = list(stitched)
            _reset_route_tracking(veh)
        except Exception:
            pass


def run_cooldown_phase(net, real_edges, vehicles: Dict[str, VehicleState],
                       passengers_by_id: Dict[str, Passenger],
                       delta_t: int, horizon: int,
                       trace_writer, step_stats: list,
                       system_cost_total: float,
                       weights: Dict[str, float],
                       total_boardings: int,
                       total_dropoffs: int,
                       node_coords: Optional[Dict[str, Tuple[float, float]]] = None,
                       metrics_accum: Optional[dict] = None) -> Tuple[float, int, int]:
    """
    Continue the simulation past the main window to deliver every
    assigned, onboard, and mid-transfer passenger cleanly.
    """
    def _remaining() -> Tuple[int, int, int, int]:
        onb = sum(len(v.onboard_passengers) for v in vehicles.values())
        asgn = sum(len(v.assigned_passengers) for v in vehicles.values())
        walking = len(_walkers_from_dropoff) + len(_logical_walkers_from_dropoff)
        xfer_pending = sum(
            1 for p in passengers_by_id.values()
            if not p.completed and not p.rejected
            and p.raw.get("transfer_stage") in ("walking_transfer", "waiting_leg2")
        )
        return onb, asgn, walking, xfer_pending

    onboard_left, assigned_left, walking_left, xfer_left = _remaining()
    if onboard_left == 0 and assigned_left == 0 and walking_left == 0 and xfer_left == 0:
        return system_cost_total, total_boardings, total_dropoffs

    print("\n" + "=" * 72)
    print("  [COOLDOWN] Post-horizon delivery phase")
    print(f"  Passengers still onboard : {onboard_left}")
    print(f"  Passengers still assigned: {assigned_left}")
    print(f"  Passengers walking to dst: {walking_left}")
    print(f"  Mid-transfer (Leg 2)     : {xfer_left}")
    print("=" * 72)

    max_extra_time = 5400.0
    current_time = float(horizon)
    extra_elapsed = 0.0

    for vid, veh in vehicles.items():
        _route_vehicle_to_pending_stops(net, real_edges, vid, veh,
                                         passengers_by_id, current_time)
        veh.immortality_until = 0.0

    MICRO_DT = 5.0
    n_micro = int(delta_t / MICRO_DT)

    while extra_elapsed < max_extra_time:
        onboard_left, assigned_left, walking_left, xfer_left = _remaining()
        if onboard_left == 0 and assigned_left == 0 and walking_left == 0 and xfer_left == 0:
            print(f"  [COOLDOWN] All passengers delivered at t={current_time:.0f}s "
                  f"(+{extra_elapsed:.0f}s past horizon)")
            break

        step_boarded_pids = []
        step_dropped_pids = []
        step_completed_pids = []

        for _mi in range(n_micro):
            _cd_micro_time = current_time + (_mi + 1) * MICRO_DT
            traci.simulationStep(HEATUP_SEC + _cd_micro_time)
            if metrics_accum is not None:
                try:
                    metrics_accum["teleports"] += int(traci.simulation.getStartingTeleportNumber())
                except Exception:
                    pass
                _accumulate_micro_vkt(vehicles, passengers_by_id, metrics_accum, MICRO_DT)

            if not USE_PHYSICAL_PASSENGERS:
                _, _cd_drop_completed = update_logical_passengers(passengers_by_id, _cd_micro_time)
                step_completed_pids.extend(_cd_drop_completed)
            _cd_vp_boarded = update_virtually_parked_vehicles(vehicles, passengers_by_id, _cd_micro_time)
            step_boarded_pids.extend(_cd_vp_boarded)
            _b, _d = detect_pickups_and_dropoffs(
                vehicles, passengers_by_id,
                _cd_micro_time, net=net
            )
            step_boarded_pids.extend(_b)
            step_dropped_pids.extend(_d)

        _live_post_micro = set(traci.vehicle.getIDList())
        _rb, _rd, _rr = _rescue_stuck_vehicles_and_passengers(net, vehicles, passengers_by_id,
                                                              current_time + delta_t, _live_post_micro,
                                                              cooldown_mode=True)
        step_boarded_pids.extend(_rb)
        step_dropped_pids.extend(_rd)
        rejected_now = _rr

        if USE_PHYSICAL_PASSENGERS:
            _, arrived_pids = cleanup_arrived_walkers(passengers_by_id, current_time + delta_t)
            step_completed_pids.extend(arrived_pids)

        current_time += delta_t
        extra_elapsed += delta_t
        total_boardings += len(step_boarded_pids)
        total_dropoffs += len(step_dropped_pids)

        # Allow mid-transfer waiting_leg2 passengers to board a vehicle during cooldown
        if node_coords is not None:
            leg2_waiting = [
                p for p in passengers_by_id.values()
                if not p.completed and not p.rejected and not p.assigned
                and p.raw.get("transfer_stage") == "waiting_leg2"
            ]
            for p in leg2_waiting:
                p.wait_remaining -= delta_t
                if p.wait_remaining <= 0.0:
                    p.rejected = True
                    p.t_rejected = current_time
                    p.rejection_reason = "transfer_leg2_stranded"
                    _transfer_sm.on_leg2_stranded(p.raw, current_time)
                    _emit_terminal_passenger(p, current_time, status="rejected")
                    evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, p.raw["id"])
                    rejected_now.append(p)
            active_leg2 = [p for p in leg2_waiting if not p.rejected]
            if active_leg2:
                _route_cache.clear()
                cd_assignments = rescue_stranded_passengers(
                    net, node_coords, vehicles, active_leg2, weights, passengers_by_id, sim_time=current_time
                )
                for vid, best in cd_assignments:
                    veh = vehicles[vid]
                    waypoints = []
                    for et, pid in best["event_order"]:
                        w_edge = best["stop_assignment"][pid]["pickup_edge" if et == "P" else "dropoff_edge"]
                        if not waypoints or waypoints[-1] != w_edge:
                            waypoints.append(w_edge)
                    try:
                        if getattr(veh, "is_virtually_parked", False):
                            r_id = ensure_static_edge_route(veh.park_edge)
                            traci.vehicle.add(vid, r_id, depart="now", departPos="free", departSpeed="max", departLane="best")
                        set_vehicle_route(vid, waypoints)
                        veh.is_virtually_parked = False
                        veh.park_is_dwell = False
                        veh.current_route = list(best["route"])
                        veh.planned_route = list(best["route"])
                        veh.planned_event_order = list(best["event_order"])
                        _reset_route_tracking(veh)
                        veh.delta_used += float(best["delta_new"])
                        for p in best["subset"]:
                            pid = p.raw["id"]
                            p.assigned = True
                            p.assigned_vehicle = vid
                            p.pickup_edge = best["stop_assignment"][pid]["pickup_edge"]
                            p.dropoff_edge = best["stop_assignment"][pid]["dropoff_edge"]
                            p.pickup_node = best["stop_assignment"][pid]["pickup_node"]
                            p.dropoff_node = best["stop_assignment"][pid]["dropoff_node"]
                            p.t_assigned = current_time
                            if pid not in veh.assigned_passengers:
                                veh.assigned_passengers.append(pid)
                            spawn_walking_to_pickup(net, p, current_time)
                    except Exception:
                        pass

        # Every macro-step (delta_t): keep vehicles with work alive
        live_vids = set(traci.vehicle.getIDList())
        for vid, veh in vehicles.items():
            if vid in live_vids:
                has_work = (len(veh.onboard_passengers) > 0 or
                            len(veh.assigned_passengers) > 0)
                if has_work:
                    maybe_extend_vehicle(net, real_edges, veh, current_time,
                                         passengers_by_id,
                                         cooldown_mode=True)

        # Re-route ONLY vehicles whose work state (number of boarded/assigned passengers)
        # has changed. Constantly calling setRoute() every 30 seconds ruins SUMO's lane-change
        # models and causes vehicles to get stuck or drastically slow down.
        if "last_work_state" not in locals():
            last_work_state = {}
            for _vid, _veh in vehicles.items():
                last_work_state[_vid] = (len(_veh.onboard_passengers), len(_veh.assigned_passengers))
                
        for vid, veh in vehicles.items():
            if vid not in live_vids:
                continue
            current_state = (len(veh.onboard_passengers), len(veh.assigned_passengers))
            has_work = current_state[0] > 0 or current_state[1] > 0
            
            if has_work:
                if current_state != last_work_state.get(vid):
                    _route_vehicle_to_pending_stops(net, real_edges, vid, veh,
                                                     passengers_by_id, current_time)
                    last_work_state[vid] = current_state
                veh.immortality_until = current_time + 2.0
            else:
                # Vehicle is idle during COOLDOWN. Virtually park it immediately to prevent despawning!
                if not getattr(veh, 'is_virtually_parked', False):
                    veh.is_virtually_parked = True
                    try:
                        pe = traci.vehicle.getRoadID(vid)
                        if not pe or pe.startswith(":"):
                            pe = veh.current_route[0] if veh.current_route else _FALLBACK_SAFE_EDGE
                        veh.park_edge = pe
                        traci.vehicle.remove(vid)
                    except Exception: pass

        # Per-step operating cost (same formula as main loop)
        for _vid, _veh in vehicles.items():
            if _vid in live_vids:
                try:
                    actual_speed = max(0.0, traci.vehicle.getSpeed(_vid))
                except Exception:
                    actual_speed = _veh.speed_m_s
                step_dist_km = actual_speed * delta_t / 1000.0
                system_cost_total += float(weights["gamma"]) * _veh.cost_per_km * step_dist_km

        # Summary line
        onboard_now = sum(len(v.onboard_passengers) for v in vehicles.values())
        assigned_now = sum(len(v.assigned_passengers) for v in vehicles.values())
        completed_now = sum(len(v.completed_passengers) for v in vehicles.values())
        
        tracked_live_cd = set(vid for vid in vehicles if vid in live_vids or getattr(vehicles[vid], 'is_virtually_parked', False))
        serving_count = sum(1 for v in vehicles.values() if v.vid in tracked_live_cd and (v.onboard_passengers or v.assigned_passengers))
        idle_count = len(tracked_live_cd) - serving_count
        
        summary_line = (
            f"[COOLDOWN t={current_time:6.0f}s] "
            f"board={len(step_boarded_pids):2d}  drop={len(step_dropped_pids):2d}  "
            f"| fleet={len(tracked_live_cd)} (serve={serving_count} idle={idle_count}) "
            f"| pax={onboard_now}on,{assigned_now}pn,{completed_now}dn"
        )
        print(summary_line)
        log_detail(summary_line)

        # Record in streaming trace
        append_step_trace(trace_writer, current_time, [], [],
                          rejected_now, [], vehicles,
                          step_boarded_pids, step_dropped_pids, passengers_by_id, live_vids)
        step_stats.append({
            "time": current_time,
            "new": 0,
            "active": 0,
            "rejected": 0,
            "assigned": 0,
            "boarded": len(step_boarded_pids),
            "dropped": len(step_dropped_pids)
        })
    else:
        # Safety cap reached
        onboard_left, assigned_left, walking_left, xfer_left = _remaining()
        if onboard_left > 0 or assigned_left > 0 or walking_left > 0 or xfer_left > 0:
            print(f"\n  [COOLDOWN] Safety cap reached ({max_extra_time:.0f}s extra). "
                  f"Ending simulation with {onboard_left} onboard, {assigned_left} assigned, "
                  f"{walking_left} walking, and {xfer_left} mid-transfer passengers unfinished.")
            # We no longer force-complete them. They remain incomplete, reflecting true simulation constraints.

    return system_cost_total, total_boardings, total_dropoffs


# ============================================================
# TRACE / SUMMARY OUTPUT
# ============================================================

class StreamingTraceWriter:
    """Writes simulation steps directly to disk as XML elements, using < 1 MB RAM."""
    def __init__(self, filepath, metadata_dict):
        self.filepath = filepath
        self.file = open(filepath, "w", encoding="utf-8")
        self.file.write('<?xml version="1.0" encoding="utf-8"?>\n<simulation_trace>\n')
        meta_str = " ".join(f'{k}="{v}"' for k, v in metadata_dict.items())
        self.file.write(f'  <metadata {meta_str}/>\n')
        self.file.flush()

    def write_step(self, step_elem):
        ET.indent(step_elem, space="  ", level=1)
        raw_xml = ET.tostring(step_elem, encoding="unicode")
        self.file.write(raw_xml)
        self.file.write("\n")
        self.file.flush()

    def close(self):
        self.file.write('</simulation_trace>\n')
        self.file.close()


class TimeBinMetricsTracker:
    """Accumulates comprehensive per-30-minute physical ITS + transfer metrics and writes metrics_per_bin.csv."""
    def __init__(self, output_dir, prefix, day_name=""):
        self.output_dir = output_dir
        self.prefix = prefix
        self.day_name = day_name
        self.csv_file = os.path.join(output_dir, f"metrics_per_bin_{prefix}.csv")
        self.json_file = os.path.join(output_dir, f"metrics_per_bin_{prefix}.json")
        self.active_bin = -1
        self.bin_stats = {}
        self._prev_xfer_leg1 = 0
        self._prev_xfer_comp = 0
        self._prev_xfer_strand = 0
        self._prev_xfer_walk_idx = 0
        self._prev_xfer_wait_idx = 0
        self._last_transfer_telem = None
        self.headers = [
            "bin_idx", "time_slot", "day", "model",
            "requested_pax", "assigned_pax", "boarded_pax", "completed_pax",
            "direct_completed", "transfer_2hop_completed", "fallback_completed",
            "rejected_pax", "evacuated_pax", "service_rate_pct", "rejection_rate_pct",
            "mean_pickup_wait_s", "median_pickup_wait_s", "p95_pickup_wait_s",
            "mean_assign_latency_s", "mean_in_veh_time_s", "p95_in_veh_time_s",
            "mean_detour_ratio", "p95_detour_ratio",
            "mean_walk_dist_m", "mean_detour_m",
            "total_vkt_km", "empty_vkt_km", "empty_vkt_pct", "pax_km", "veh_km_per_pax_km",
            "transfer_leg1_done", "transfer_completed_2hop", "transfer_leg2_stranded",
            "mean_transfer_walk_m", "mean_transfer_wait_s",
            "serving_pct", "dispatch_pct", "patrol_pct", "parked_pct",
            "total_deadhead_pct", "mean_occupancy", "mean_omega", "mean_p_match",
            "stressed_trunks", "balanced_trunks", "oversupplied_trunks",
            "mean_step_compute_ms", "teleports_in_bin", "slot_cost",
            "p10_omega", "p50_omega", "p90_omega",
            "p10_p_match", "p50_p_match",
            "median_in_veh_time_s", "median_detour_ratio",
            "mean_spatial_detour_ratio", "median_spatial_detour_ratio", "p95_spatial_detour_ratio",
            "rebalance_dispatches", "rebalance_vkt_km", "patrol_vkt_km",
            "shared_vkt_pct", "solo_vkt_pct", "pct_shared_trips",
        ]
        with open(self.csv_file, "w", encoding="utf-8") as f:
            f.write(",".join(self.headers) + "\n")
        self._init_bin_accumulators(0)

    def _init_bin_accumulators(self, bin_idx):
        h_start = (bin_idx * 30) // 60
        m_start = (bin_idx * 30) % 60
        h_end = ((bin_idx + 1) * 30) // 60
        m_end = ((bin_idx + 1) * 30) % 60
        slot_str = f"{h_start:02d}:{m_start:02d} - {h_end:02d}:{m_end:02d}"
        self.current_acc = {
            "bin_idx": bin_idx,
            "time_slot": slot_str,
            "req_count": 0, "assn_count": 0, "board_count": 0, "drop_count": 0,
            "direct_count": 0, "transfer_count": 0, "fallback_count": 0,
            "rej_count": 0, "evac_count": 0,
            "waits": [], "trips": [], "detour_ratios": [], "spatial_detour_ratios": [],
            "shared_dropped_count": 0,
            "latencies": [], "walks": [], "detours": [],
            "vkt_km": 0.0, "empty_vkt_km": 0.0, "pax_km": 0.0,
            "rebalance_vkt_km": 0.0, "patrol_vkt_km": 0.0,
            "shared_vkt_km": 0.0, "solo_vkt_km": 0.0, "rebalance_dispatches": 0,
            "compute_ms": [], "teleports": 0,
            "fleet_steps": {"serve": 0, "disp": 0, "patrol": 0, "park": 0},
            "occupancies": [], "omegas": [], "p_matches": [],
            "slot_cost": 0.0
        }
        self.active_bin = bin_idx

    def record_step(self, current_time, delta_t, p_new, n_assigned, step_boarded, step_dropped,
                    rejected_now, evacuated_now, passengers_by_id, assignments,
                    vehicles, live_vids, trunk_demand, trunk_supply, step_cost,
                    step_vkt_km: float = 0.0, step_empty_vkt_km: float = 0.0,
                    step_pax_km: float = 0.0, step_compute_ms: float = 0.0,
                    step_teleports: int = 0, transfer_telemetry=None,
                    step_rebalance_vkt_km: float = 0.0, step_patrol_vkt_km: float = 0.0,
                    step_shared_vkt_km: float = 0.0, step_solo_vkt_km: float = 0.0,
                    step_rebalance_dispatches: int = 0,
                    trunk_omega_map: Optional[Dict[int, float]] = None,
                    trunk_p_match_map: Optional[Dict[int, float]] = None):
        bin_idx = 47 if (86400.0 <= current_time < 86460.0 and self.active_bin == 47) else int((current_time % 86400) // 1800)
        if bin_idx != self.active_bin and self.active_bin >= 0:
            self._finalize_bin(self.active_bin)
            self._init_bin_accumulators(bin_idx)
            import gc
            gc.collect()

        acc = self.current_acc
        acc["req_count"] += len(p_new)
        acc["assn_count"] += n_assigned
        acc["board_count"] += len(step_boarded)
        acc["drop_count"] += len(step_dropped)
        acc["rej_count"] += len(rejected_now)
        acc["evac_count"] += len(evacuated_now)
        acc["slot_cost"] += float(step_cost)
        acc["vkt_km"] += float(step_vkt_km)
        acc["empty_vkt_km"] += float(step_empty_vkt_km)
        acc["pax_km"] += float(step_pax_km)
        acc["rebalance_vkt_km"] += float(step_rebalance_vkt_km)
        acc["patrol_vkt_km"] += float(step_patrol_vkt_km)
        acc["shared_vkt_km"] += float(step_shared_vkt_km)
        acc["solo_vkt_km"] += float(step_solo_vkt_km)
        acc["rebalance_dispatches"] += int(step_rebalance_dispatches)
        acc["teleports"] += int(step_teleports)
        if step_compute_ms > 0.0:
            acc["compute_ms"].append(float(step_compute_ms))
        if transfer_telemetry is not None:
            self._last_transfer_telem = transfer_telemetry

        for pid in step_boarded:
            p = passengers_by_id.get(pid)
            if p and p.t_boarded is not None and p.raw.get("transfer_stage") != "onboard_leg2":
                acc["waits"].append(p.t_boarded - float(p.raw["t_req"]))

        for pid in step_dropped:
            p = passengers_by_id.get(pid)
            if p:
                mode = p.raw.get("routing_mode", "direct")
                if mode == "direct":
                    acc["direct_count"] += 1
                elif mode in ("transfer_2hop", "transfer_1hop", "transfer"):
                    acc["transfer_count"] += 1
                elif mode == "fallback":
                    acc["fallback_count"] += 1
                if int(getattr(p, "max_coriders", 0) or 0) >= 1 or float(getattr(p, "shared_dist_m", 0.0) or 0.0) > 0.0:
                    acc["shared_dropped_count"] += 1
                ivtt = p.total_ivtt_s if p.total_ivtt_s > 0.0 else (
                    ((p.t_deboarded if p.t_deboarded is not None else current_time) - p.t_boarded)
                    if p.t_boarded is not None else 0.0
                )
                if ivtt > 0.0:
                    acc["trips"].append(ivtt)
                    t_ideal = float(p.raw.get("T_ideal", 0.0) or 0.0)
                    if t_ideal > 0.0:
                        acc["detour_ratios"].append(ivtt / t_ideal)
                ideal_dist = float(p.raw.get("ideal_dist_m", 0.0) or 0.0)
                inveh_dist = float(getattr(p, "inveh_dist_m", 0.0) or 0.0)
                if ideal_dist > 1.0 and inveh_dist > 0.0:
                    acc["spatial_detour_ratios"].append(inveh_dist / ideal_dist)

        for vid, best in assignments:
            for p in best.get("subset", []):
                pid = p.raw["id"]
                if p.t_assigned is not None:
                    acc["latencies"].append(p.t_assigned - float(p.raw["t_req"]))
                stop_info = best.get("stop_assignment", {}).get(pid, {})
                acc["walks"].append(float(stop_info.get("d_walk", 0.0)))
            d_val = float(best.get("delta_new", 0.0))
            if d_val > 0.0:
                acc["detours"].append(d_val)

        for vid, veh in vehicles.items():
            if getattr(veh, "is_virtually_parked", False):
                acc["fleet_steps"]["park"] += 1
            elif vid in live_vids:
                oc = len(veh.onboard_passengers)
                if oc > 0:
                    acc["occupancies"].append(oc)
                    acc["fleet_steps"]["serve"] += 1
                elif veh.assigned_passengers:
                    acc["fleet_steps"]["disp"] += 1
                else:
                    try:
                        spd = traci.vehicle.getSpeed(vid)
                        if spd < 0.1:
                            acc["fleet_steps"]["park"] += 1
                        else:
                            acc["fleet_steps"]["patrol"] += 1
                    except Exception:
                        acc["fleet_steps"]["patrol"] += 1

        if trunk_omega_map:
            acc["omegas"].extend(float(v) for v in trunk_omega_map.values())
            if trunk_p_match_map:
                acc["p_matches"].extend(float(v) for v in trunk_p_match_map.values())
            elif trunk_demand or trunk_supply:
                for tidx in trunk_omega_map.keys():
                    acc["p_matches"].append(compute_urn_ball_match_probability(
                        trunk_demand.get(tidx, 0), trunk_supply.get(tidx, 0)
                    ))
        elif trunk_demand or trunk_supply:
            all_trunks = set(list(trunk_demand.keys()) + list(trunk_supply.keys()))
            for tidx in all_trunks:
                d = trunk_demand.get(tidx, 0)
                s = trunk_supply.get(tidx, 0)
                acc["omegas"].append(compute_market_disequilibrium(d, s))
                acc["p_matches"].append(compute_urn_ball_match_probability(d, s))

    def _finalize_bin(self, bin_idx):
        acc = self.current_acc
        import numpy as np

        waits, trips, latencies = acc["waits"], acc["trips"], acc["latencies"]
        walks, detours, omegas, p_matches = acc["walks"], acc["detours"], acc["omegas"], acc["p_matches"]
        detour_ratios = acc["detour_ratios"]
        sp_ratios = acc["spatial_detour_ratios"]

        m_wait = float(np.mean(waits)) if waits else 0.0
        med_wait = float(np.median(waits)) if waits else 0.0
        p95_wait = float(np.percentile(waits, 95)) if waits else 0.0
        m_trip = float(np.mean(trips)) if trips else 0.0
        med_trip = float(np.median(trips)) if trips else 0.0
        p95_trip = float(np.percentile(trips, 95)) if trips else 0.0
        m_dr = float(np.mean(detour_ratios)) if detour_ratios else 0.0
        med_dr = float(np.median(detour_ratios)) if detour_ratios else 0.0
        p95_dr = float(np.percentile(detour_ratios, 95)) if detour_ratios else 0.0
        m_sdr = float(np.mean(sp_ratios)) if sp_ratios else 0.0
        med_sdr = float(np.median(sp_ratios)) if sp_ratios else 0.0
        p95_sdr = float(np.percentile(sp_ratios, 95)) if sp_ratios else 0.0
        m_lat = float(np.mean(latencies)) if latencies else 0.0
        m_walk = float(np.mean(walks)) if walks else 0.0
        m_detour = float(np.mean(detours)) if detours else 0.0
        m_cmp_ms = float(np.mean(acc["compute_ms"])) if acc["compute_ms"] else 0.0

        tot_vkt = acc["vkt_km"]
        emp_vkt = acc["empty_vkt_km"]
        pax_km = acc["pax_km"]
        emp_pct = (emp_vkt / tot_vkt * 100.0) if tot_vkt > 1e-9 else 0.0
        vkm_per_pkm = (tot_vkt / pax_km) if pax_km > 1e-9 else 0.0
        loaded_vkt = max(0.0, tot_vkt - emp_vkt)
        shared_vkt_pct = (acc["shared_vkt_km"] / loaded_vkt * 100.0) if loaded_vkt > 1e-9 else 0.0
        solo_vkt_pct = (acc["solo_vkt_km"] / loaded_vkt * 100.0) if loaded_vkt > 1e-9 else 0.0

        xfer_l1 = 0
        xfer_comp = 0
        xfer_strand = 0
        m_xfer_walk = 0.0
        m_xfer_wait = 0.0
        if self._last_transfer_telem is not None:
            tt = self._last_transfer_telem
            xfer_l1 = max(0, tt.transfer_leg1_done - self._prev_xfer_leg1)
            xfer_comp = max(0, tt.transfer_completed_2hop - self._prev_xfer_comp)
            xfer_strand = max(0, tt.transfer_leg2_stranded - self._prev_xfer_strand)
            new_walks = tt.transfer_walks_m[self._prev_xfer_walk_idx:]
            new_waits = tt.transfer_waits_s[self._prev_xfer_wait_idx:]
            if new_walks:
                m_xfer_walk = float(np.mean(new_walks))
            if new_waits:
                m_xfer_wait = float(np.mean(new_waits))
            self._prev_xfer_leg1 = tt.transfer_leg1_done
            self._prev_xfer_comp = tt.transfer_completed_2hop
            self._prev_xfer_strand = tt.transfer_leg2_stranded
            self._prev_xfer_walk_idx = len(tt.transfer_walks_m)
            self._prev_xfer_wait_idx = len(tt.transfer_waits_s)

        fs = acc["fleet_steps"]
        total_veh_steps = sum(fs.values())
        if total_veh_steps > 0:
            srv_pct = round(fs["serve"] / total_veh_steps * 100, 2)
            dsp_pct = round(fs["disp"] / total_veh_steps * 100, 2)
            pat_pct = round(fs["patrol"] / total_veh_steps * 100, 2)
            prk_pct = round(fs["park"] / total_veh_steps * 100, 2)
        else:
            srv_pct, dsp_pct, pat_pct, prk_pct = 0.0, 0.0, 0.0, 0.0
        dh_pct = round(dsp_pct + pat_pct, 2)

        m_occ = float(np.mean(acc["occupancies"])) if acc["occupancies"] else 0.0
        m_omega = float(np.mean(omegas)) if omegas else 0.0
        p10_om = float(np.percentile(omegas, 10)) if omegas else 0.0
        p50_om = float(np.percentile(omegas, 50)) if omegas else 0.0
        p90_om = float(np.percentile(omegas, 90)) if omegas else 0.0
        m_pmatch = float(np.mean(p_matches)) if p_matches else 0.0
        p10_pm = float(np.percentile(p_matches, 10)) if p_matches else 0.0
        p50_pm = float(np.percentile(p_matches, 50)) if p_matches else 0.0

        str_count = sum(1 for o in omegas if o > 0.3)
        bal_count = sum(1 for o in omegas if -0.3 <= o <= 0.3)
        ovr_count = sum(1 for o in omegas if o < -0.3)

        req = acc["req_count"]
        comp = acc["drop_count"]
        rej = acc["rej_count"]
        svc_rate = round(comp / req * 100, 2) if req > 0 else 100.0
        rej_rate = round(rej / req * 100, 2) if req > 0 else 0.0
        pct_shared_trips = (acc["shared_dropped_count"] / comp * 100.0) if comp > 0 else 0.0

        row_dict = {
            "bin_idx": bin_idx,
            "time_slot": acc["time_slot"],
            "day": self.day_name,
            "model": self.prefix,
            "requested_pax": req,
            "assigned_pax": acc["assn_count"],
            "boarded_pax": acc["board_count"],
            "completed_pax": comp,
            "direct_completed": acc["direct_count"],
            "transfer_2hop_completed": acc["transfer_count"],
            "fallback_completed": acc["fallback_count"],
            "rejected_pax": rej,
            "evacuated_pax": acc["evac_count"],
            "service_rate_pct": svc_rate,
            "rejection_rate_pct": rej_rate,
            "mean_pickup_wait_s": round(m_wait, 1),
            "median_pickup_wait_s": round(med_wait, 1),
            "p95_pickup_wait_s": round(p95_wait, 1),
            "mean_assign_latency_s": round(m_lat, 1),
            "mean_in_veh_time_s": round(m_trip, 1),
            "p95_in_veh_time_s": round(p95_trip, 1),
            "mean_detour_ratio": round(m_dr, 3),
            "p95_detour_ratio": round(p95_dr, 3),
            "mean_walk_dist_m": round(m_walk, 1),
            "mean_detour_m": round(m_detour, 1),
            "total_vkt_km": round(tot_vkt, 2),
            "empty_vkt_km": round(emp_vkt, 2),
            "empty_vkt_pct": round(emp_pct, 2),
            "pax_km": round(pax_km, 2),
            "veh_km_per_pax_km": round(vkm_per_pkm, 3),
            "transfer_leg1_done": xfer_l1,
            "transfer_completed_2hop": xfer_comp,
            "transfer_leg2_stranded": xfer_strand,
            "mean_transfer_walk_m": round(m_xfer_walk, 1),
            "mean_transfer_wait_s": round(m_xfer_wait, 1),
            "serving_pct": srv_pct,
            "dispatch_pct": dsp_pct,
            "patrol_pct": pat_pct,
            "parked_pct": prk_pct,
            "total_deadhead_pct": dh_pct,
            "mean_occupancy": round(m_occ, 2),
            "mean_omega": round(m_omega, 4),
            "mean_p_match": round(m_pmatch, 4),
            "stressed_trunks": str_count,
            "balanced_trunks": bal_count,
            "oversupplied_trunks": ovr_count,
            "mean_step_compute_ms": round(m_cmp_ms, 2),
            "teleports_in_bin": int(acc["teleports"]),
            "slot_cost": round(acc["slot_cost"], 2),
            "p10_omega": round(p10_om, 4),
            "p50_omega": round(p50_om, 4),
            "p90_omega": round(p90_om, 4),
            "p10_p_match": round(p10_pm, 4),
            "p50_p_match": round(p50_pm, 4),
            "median_in_veh_time_s": round(med_trip, 1),
            "median_detour_ratio": round(med_dr, 3),
            "mean_spatial_detour_ratio": round(m_sdr, 3),
            "median_spatial_detour_ratio": round(med_sdr, 3),
            "p95_spatial_detour_ratio": round(p95_sdr, 3),
            "rebalance_dispatches": int(acc["rebalance_dispatches"]),
            "rebalance_vkt_km": round(acc["rebalance_vkt_km"], 2),
            "patrol_vkt_km": round(acc["patrol_vkt_km"], 2),
            "shared_vkt_pct": round(shared_vkt_pct, 2),
            "solo_vkt_pct": round(solo_vkt_pct, 2),
            "pct_shared_trips": round(pct_shared_trips, 2),
        }
        self.bin_stats[bin_idx] = row_dict

        with open(self.csv_file, "a", encoding="utf-8") as f:
            f.write(",".join(str(row_dict[h]) for h in self.headers) + "\n")

        with open(self.json_file, "w", encoding="utf-8") as f:
            json.dump(self.bin_stats, f, indent=2)

        print("\n" + "=" * 80)
        print(f" [BIN {bin_idx:02d}/48 | {acc['time_slot']}] {self.day_name.upper()} ({self.prefix.upper()})")
        print(f"  Req: {req:4d} | Done: {comp:4d} | Svc%: {svc_rate:5.1f}% | Rej: {rej:2d} ({rej_rate:.1f}%) | Xfer2Hop: {xfer_comp}")
        print(f"  Wait: Mean {m_wait:5.1f}s, P95 {p95_wait:5.1f}s | IVTT Mean {m_trip:5.1f}s | Detour {m_dr:.2f}x")
        print(f"  VKT: Total {tot_vkt:6.1f}km, Empty {emp_pct:4.1f}% | VehKm/PaxKm {vkm_per_pkm:.3f} | Park {prk_pct:4.1f}%")
        print(f"  Engine: {m_cmp_ms:.1f}ms/step | Teleports: {acc['teleports']} | Omega={m_omega:+.4f}")
        print("=" * 80 + "\n", flush=True)

    def close(self):
        if self.active_bin in self.bin_stats:
            pass
        elif self.active_bin >= 0:
            self._finalize_bin(self.active_bin)


def append_step_trace(writer: StreamingTraceWriter, step_time, new_passengers, active_passengers,
                      rejected_passengers, assignments, vehicles,
                      boarded_pids, dropped_pids, passengers_by_id, live_vids=None):
    if live_vids is None:
        live_vids = set()
    step = ET.Element("step", time=str(step_time))
    ET.SubElement(step, "new_passengers", count=str(len(new_passengers)))
    ET.SubElement(step, "active_passengers", count=str(len(active_passengers)))
    rej_el = ET.SubElement(step, "rejected_passengers", count=str(len(rejected_passengers)))
    for p in rejected_passengers:
        ET.SubElement(rej_el, "passenger", id=str(p.raw["id"]), reason=str(p.rejection_reason))
    ET.SubElement(step, "boardings", count=str(len(boarded_pids)))
    ET.SubElement(step, "dropoffs", count=str(len(dropped_pids)))
    
    if boarded_pids:
        b_el = ET.SubElement(step, "true_boardings")
        for pid in boarded_pids:
            p = passengers_by_id[pid]
            wait_time = (p.t_boarded or step_time) - float(p.raw["t_req"])
            ET.SubElement(b_el, "passenger", id=pid, true_wait_time=f"{wait_time:.1f}")

    if dropped_pids:
        d_el = ET.SubElement(step, "true_dropoffs")
        for pid in dropped_pids:
            p = passengers_by_id[pid]
            t_in_veh = (p.t_deboarded or step_time) - (p.t_boarded or step_time)
            ET.SubElement(d_el, "passenger", id=pid, true_in_veh_time=f"{t_in_veh:.1f}")

    if _trunk_demand or _trunk_supply:
        trunks_el = ET.SubElement(step, "trunks")
        all_trunk_ids = set(list(_trunk_demand.keys()) + list(_trunk_supply.keys()))
        for tidx in sorted(all_trunk_ids):
            d_i = _trunk_demand.get(tidx, 0)
            s_i = _trunk_supply.get(tidx, 0)
            omega_i = compute_market_disequilibrium(d_i, s_i)
            p_match = compute_urn_ball_match_probability(d_i, s_i)
            ET.SubElement(trunks_el, "trunk",
                          id=str(tidx),
                          demand=str(d_i),
                          supply=str(s_i),
                          omega=f"{omega_i:+.4f}",
                          p_match=f"{p_match:.4f}")

    if not USE_PHYSICAL_PASSENGERS:
        active_logical = [p for p in passengers_by_id.values()
                         if p.is_logical and p.logical_state not in ("inactive", "completed")
                         and not p.rejected]
        if active_logical:
            logical_el = ET.SubElement(step, "logical_passengers")
            for p in active_logical:
                pid = p.raw["id"]
                wait_elapsed = step_time - float(p.raw["t_req"]) if p.t_boarded is None else 0.0
                attrs = {
                    "id": pid,
                    "logical_state": p.logical_state,
                    "wait_time_elapsed": f"{wait_elapsed:.1f}",
                }
                if p.assigned_vehicle:
                    attrs["assigned_vid"] = p.assigned_vehicle
                ET.SubElement(logical_el, "passenger", **attrs)

    vehicles_el = ET.SubElement(step, "vehicles")
    for vid, veh in vehicles.items():
        is_virtually_parked = getattr(veh, 'is_virtually_parked', False)
        is_live = vid in live_vids or is_virtually_parked
        if not is_live:
            status = "vanished"
        elif is_virtually_parked:
            status = "parked"
        elif veh.onboard_passengers:
            status = "dropping_off"
        elif veh.assigned_passengers:
            status = "picking_up"
        else:
            status = "idle"
        ET.SubElement(
            vehicles_el, "vehicle",
            id=vid,
            is_alive="1" if is_live else "0",
            status=status,
            delta_used=f"{veh.delta_used:.3f}",
            assigned_count=str(len(veh.assigned_passengers)),
            onboard_count=str(len(veh.onboard_passengers)),
            completed_count=str(len(veh.completed_passengers)),
            route_len=str(len(veh.current_route)),
        )

    if assignments:
        assn_el = ET.SubElement(step, "assignments")
        for vid, best in assignments:
            a_el = ET.SubElement(
                assn_el, "assignment",
                vehicle=vid,
                subset_size=str(len(best["subset"])),
                cost=f"{best['cost']:.6f}",
                delta_new=f"{best['delta_new']:.3f}",
            )
            for p in best["subset"]:
                pid = p.raw["id"]
                p_el = ET.SubElement(a_el, "passenger", id=pid)
                ET.SubElement(p_el, "pickup",
                              node=str(best["stop_assignment"][pid]["pickup_node"]),
                              edge=str(best["stop_assignment"][pid]["pickup_edge"]))
                ET.SubElement(p_el, "dropoff",
                              node=str(best["stop_assignment"][pid]["dropoff_node"]),
                              edge=str(best["stop_assignment"][pid]["dropoff_edge"]))
                ET.SubElement(p_el, "walk", d_walk=f"{best['stop_assignment'][pid]['d_walk']:.3f}")
                ET.SubElement(p_el, "in_vehicle_time", t_in_veh=f"{best['t_in_veh'][pid]:.3f}")

    writer.write_step(step)


def write_summary_md(system_cost_total, passengers, vehicles, step_stats, physical_kpis: Optional[dict] = None):
    total_requests = len(passengers)
    served = sum(1 for p in passengers if p.assigned or p.completed)
    completed = sum(1 for p in passengers if p.completed)
    rejected = sum(1 for p in passengers if p.rejected)
    evacuated = sum(1 for p in passengers if getattr(p, 'evacuated', False))
    unfinished_in_transit = sum(1 for p in passengers if p.assigned and not p.completed and not p.rejected)
    pending = max(0, total_requests - completed - rejected)
    service_rate_pct = (completed / total_requests * 100.0) if total_requests > 0 else 0.0

    waits = [p.t_boarded - float(p.raw["t_req"]) for p in passengers if p.t_boarded is not None]
    trips = [
        (p.total_ivtt_s if p.total_ivtt_s > 0.0 else (p.t_deboarded - p.t_boarded))
        for p in passengers
        if p.completed and (p.total_ivtt_s > 0.0 or (p.t_deboarded is not None and p.t_boarded is not None))
    ]
    journeys = [p.t_completed - float(p.raw["t_req"]) for p in passengers if p.completed and p.t_completed is not None]
    detour_ratios = [
        (p.total_ivtt_s / float(p.raw["T_ideal"]))
        for p in passengers
        if p.completed and p.total_ivtt_s > 0.0 and float(p.raw.get("T_ideal", 0.0) or 0.0) > 0.0
    ]
    spatial_detour_ratios = [
        (float(getattr(p, "inveh_dist_m", 0.0)) / float(p.raw["ideal_dist_m"]))
        for p in passengers
        if p.completed
        and float(getattr(p, "inveh_dist_m", 0.0) or 0.0) > 0.0
        and float(p.raw.get("ideal_dist_m", 0.0) or 0.0) > 1.0
    ]
    shared_completed = sum(
        1
        for p in passengers
        if p.completed and (
            int(getattr(p, "max_coriders", 0) or 0) >= 1
            or float(getattr(p, "shared_dist_m", 0.0) or 0.0) > 0.0
        )
    )
    pct_shared_trips = (shared_completed / completed * 100.0) if completed > 0 else 0.0
    walks_m = [p.total_walk_m for p in passengers if p.completed]

    n_direct = sum(1 for p in passengers if p.completed and p.raw.get("routing_mode") == "direct")
    n_transfer = sum(1 for p in passengers if p.completed and p.raw.get("routing_mode") in ("transfer_2hop", "transfer_1hop", "transfer"))
    n_fallback = sum(1 for p in passengers if p.completed and p.raw.get("routing_mode") == "fallback")
    n_other = max(0, completed - (n_direct + n_transfer + n_fallback))

    kpis = dict(physical_kpis or {})
    total_vkt = float(kpis.get("total_vkt_km", 0.0))
    empty_vkt = float(kpis.get("empty_vkt_km", 0.0))
    pax_km = float(kpis.get("pax_km", 0.0))
    rebalance_vkt = float(kpis.get("rebalance_vkt_km", 0.0))
    patrol_vkt = float(kpis.get("patrol_vkt_km", 0.0))
    shared_vkt = float(kpis.get("shared_vkt_km", 0.0))
    solo_vkt = float(kpis.get("solo_vkt_km", 0.0))
    rebalance_dispatches = int(kpis.get("rebalance_dispatches", 0))
    empty_vkt_pct = (empty_vkt / total_vkt * 100.0) if total_vkt > 1e-9 else 0.0
    vkm_per_pkm = (total_vkt / pax_km) if pax_km > 1e-9 else 0.0
    xfer_summary = _transfer_telemetry.summary()

    summary_payload = {
        "model_prefix": MODEL_PREFIX,
        "day": DAY_NAME,
        "seed": RANDOM_SEED,
        "dwell_time_s": DWELL_TIME_S,
        "disable_transfers": DISABLE_TRANSFERS,
        "soft_routes_file": SOFT_ROUTES_FILE,
        "total_requests": total_requests,
        "assigned_requests": served,
        "completed_requests": completed,
        "rejected_requests": rejected,
        "evacuated_requests": evacuated,
        "pending_requests": pending,
        "unfinished_in_transit": unfinished_in_transit,
        "service_rate_pct": round(service_rate_pct, 2),
        "direct_completed": n_direct,
        "transfer_2hop_completed": n_transfer,
        "fallback_completed": n_fallback,
        "total_vkt_km": round(total_vkt, 2),
        "empty_vkt_km": round(empty_vkt, 2),
        "empty_vkt_pct": round(empty_vkt_pct, 2),
        "rebalance_vkt_km": round(rebalance_vkt, 2),
        "patrol_vkt_km": round(patrol_vkt, 2),
        "shared_vkt_km": round(shared_vkt, 2),
        "solo_vkt_km": round(solo_vkt, 2),
        "rebalance_dispatches": rebalance_dispatches,
        "pax_km": round(pax_km, 2),
        "veh_km_per_pax_km": round(vkm_per_pkm, 3),
        "pct_shared_trips": round(pct_shared_trips, 2),
        "mean_wait_s": round(float(np.mean(waits)), 2) if waits else 0.0,
        "median_wait_s": round(float(np.median(waits)), 2) if waits else 0.0,
        "p95_wait_s": round(float(np.percentile(waits, 95)), 2) if waits else 0.0,
        "mean_ivtt_s": round(float(np.mean(trips)), 2) if trips else 0.0,
        "median_ivtt_s": round(float(np.median(trips)), 2) if trips else 0.0,
        "p95_ivtt_s": round(float(np.percentile(trips, 95)), 2) if trips else 0.0,
        "mean_journey_s": round(float(np.mean(journeys)), 2) if journeys else 0.0,
        "mean_detour_ratio": round(float(np.mean(detour_ratios)), 3) if detour_ratios else 0.0,
        "median_detour_ratio": round(float(np.median(detour_ratios)), 3) if detour_ratios else 0.0,
        "p95_detour_ratio": round(float(np.percentile(detour_ratios, 95)), 3) if detour_ratios else 0.0,
        "mean_spatial_detour_ratio": round(float(np.mean(spatial_detour_ratios)), 3) if spatial_detour_ratios else 0.0,
        "median_spatial_detour_ratio": round(float(np.median(spatial_detour_ratios)), 3) if spatial_detour_ratios else 0.0,
        "p95_spatial_detour_ratio": round(float(np.percentile(spatial_detour_ratios, 95)), 3) if spatial_detour_ratios else 0.0,
        "mean_walk_m": round(float(np.mean(walks_m)), 1) if walks_m else 0.0,
        "mean_step_compute_ms": round(float(kpis.get("mean_step_compute_ms", 0.0)), 2),
        "total_teleports": int(kpis.get("total_teleports", 0)),
        "virtual_parking_share_pct": round(float(kpis.get("virtual_parking_share_pct", 0.0)), 2),
        "transfer_telemetry": xfer_summary,
        "route_cache_stats": _route_cache.stats(),
        "weighted_system_cost_diagnostic": round(float(system_cost_total), 3),
    }

    summary_json_path = os.path.join(RESULTS_DIR, f"simulation_summary_{MODEL_PREFIX}.json")
    with open(summary_json_path, "w", encoding="utf-8") as jf:
        json.dump(summary_payload, jf, indent=2)

    with open(SUMMARY_MD_FILE, "w", encoding="utf-8") as f:
        f.write(f"# Simulation Summary ({MODEL_PREFIX} | {DAY_NAME} | seed={RANDOM_SEED})\n\n")
        f.write("## Primary Physical ITS Metrics\n")
        f.write(f"- Total Requests: {total_requests}\n")
        f.write(f"- Completed Requests: {completed} ({service_rate_pct:.2f}% service rate)\n")
        f.write(f"- Rejected Requests: {rejected} | Evacuated: {evacuated} | Pending: {pending} (In-Transit: {unfinished_in_transit})\n")
        f.write(f"- Total Fleet VKT: {total_vkt:.2f} km | Empty VKT: {empty_vkt:.2f} km ({empty_vkt_pct:.2f}%)\n")
        f.write(f"- Passenger-km: {pax_km:.2f} km | Veh-km / Pax-km: {vkm_per_pkm:.3f}\n")
        f.write(f"- Wait Time: Mean {summary_payload['mean_wait_s']:.1f}s | Median {summary_payload['median_wait_s']:.1f}s | P95 {summary_payload['p95_wait_s']:.1f}s\n")
        f.write(f"- In-Vehicle Travel Time: Mean {summary_payload['mean_ivtt_s']:.1f}s | Median {summary_payload['median_ivtt_s']:.1f}s | P95 {summary_payload['p95_ivtt_s']:.1f}s\n")
        f.write(f"- Time Detour Ratio (IVTT/T_ideal): Mean {summary_payload['mean_detour_ratio']:.3f}x | Median {summary_payload['median_detour_ratio']:.3f}x | P95 {summary_payload['p95_detour_ratio']:.3f}x\n")
        f.write(f"- Spatial Detour Ratio (d_inveh/d_ideal): Mean {summary_payload['mean_spatial_detour_ratio']:.3f}x | Median {summary_payload['median_spatial_detour_ratio']:.3f}x | P95 {summary_payload['p95_spatial_detour_ratio']:.3f}x\n")
        f.write(f"- Shared Trips: {summary_payload['pct_shared_trips']:.1f}% | Rebalance VKT: {summary_payload['rebalance_vkt_km']:.2f} km ({summary_payload['rebalance_dispatches']} disp) | Patrol VKT: {summary_payload['patrol_vkt_km']:.2f} km\n")
        f.write(f"- Mean Walk Distance: {summary_payload['mean_walk_m']:.1f} m\n")
        f.write(f"- Mean Dispatch Compute Time / 30s step: {summary_payload['mean_step_compute_ms']:.2f} ms\n")
        f.write(f"- Total SUMO Teleports: {summary_payload['total_teleports']}\n")
        f.write(f"- Virtual Parking Share: {summary_payload['virtual_parking_share_pct']:.2f}%\n")
        f.write(f"- Curb Dwell Time Setting: {DWELL_TIME_S:.1f} s | Transfers Disabled: {DISABLE_TRANSFERS}\n\n")

        f.write("## Layer-2 Transfer & Routing Breakdown (Completed)\n")
        f.write(f"- Direct 1-Hop Corridor: {n_direct} ({n_direct / max(1, completed) * 100:.1f}%)\n")
        f.write(f"- Layer-2 2-Hop Transfer: {n_transfer} ({n_transfer / max(1, completed) * 100:.1f}%)\n")
        f.write(f"- Point-to-Point Fallback: {n_fallback} ({n_fallback / max(1, completed) * 100:.1f}%)\n")
        if n_other > 0:
            f.write(f"- Other: {n_other}\n")
        f.write(
            f"- Transfer Telemetry: planned={xfer_summary['transfer_planned']}, "
            f"leg1_done={xfer_summary['transfer_leg1_done']}, "
            f"completed_2hop={xfer_summary['transfer_completed_2hop']}, "
            f"leg2_stranded={xfer_summary['transfer_leg2_stranded']}, "
            f"mean_xfer_walk={xfer_summary['mean_transfer_walk_m']:.1f}m, "
            f"mean_xfer_wait={xfer_summary['mean_transfer_wait_s']:.1f}s\n\n"
        )

        if rejected > 0:
            reasons = {}
            for p in passengers:
                if p.rejected:
                    reason = p.rejection_reason or "unknown"
                    reasons[reason] = reasons.get(reason, 0) + 1
            f.write("### Rejection Reasons\n")
            for r, count in reasons.items():
                f.write(f"- {r}: {count}\n")
            f.write("\n")

        f.write(f"- Diagnostic Weighted Cost (secondary): {system_cost_total:.3f}\n")
        if step_stats:
            f.write("\n## First 20 Step Statistics\n\n")
            for s in step_stats[:20]:
                f.write(f"- t={s['time']}: new={s['new']}, active={s['active']}, "
                        f"rejected={s['rejected']}, assigned={s['assigned']}, "
                        f"boarded={s['boarded']}, dropped={s['dropped']}\n")


_high_demand_edges: List[str] = []

# ============================================================
# MAIN LOOP
# ============================================================

def main():
    print("=" * 72)
    print(f"  SUMO_LMC 24hr Engine | Model={MODEL_PREFIX} | Day={DAY_NAME} | Seed={RANDOM_SEED}")
    print("=" * 72)

    passenger_loader = StreamingPassengerLoader(STATE_FILE)
    net, node_coords, real_edges = build_network(NET_FILE)
    global _edge_lengths, _edge_midpoints
    _edge_lengths, _, _edge_midpoints = extract_edge_geometry_from_net(net)

    params = passenger_loader.simulation_parameters
    delta_t = int(params.get("delta_t", 30))
    horizon = int(OVERRIDE_HORIZON) if OVERRIDE_HORIZON is not None else int(params.get("horizon", 86400))
    weights = params.get("weights", {"alpha": 1.0, "beta": 0.001, "gamma": 1.0, "mu": 1.5, "lambda": 50.0})

    veh_specs = passenger_loader.vehicles
    if OVERRIDE_FLEET_SIZE is not None:
        if OVERRIDE_FLEET_SIZE > len(veh_specs):
            raise ValueError(
                f"Requested --fleet-size {OVERRIDE_FLEET_SIZE} exceeds available vehicles "
                f"({len(veh_specs)}) in {STATE_FILE}. Re-initialize state with --num-vehicles >= {OVERRIDE_FLEET_SIZE}."
            )
        veh_specs = veh_specs[:OVERRIDE_FLEET_SIZE]
        print(f"  [OVERRIDE] Fleet size capped to: {len(veh_specs)} vehicles")

    vehicles: Dict[str, VehicleState] = {}
    for v in veh_specs:
        veh = VehicleState(
            vid=v["id"],
            capacity=int(v["capacity"]),
            delta_max=float(v["delta_max"]),
            cost_per_km=float(v["cost_per_km"]),
            speed_m_s=float(v["speed_m_s"]),
        )
        veh._respawn_time = 0.01
        vehicles[v["id"]] = veh

    passengers: List[Passenger] = []
    passengers_by_id: Dict[str, Passenger] = {}
    active_pids: Set[str] = set()

    print(
        f"  state={STATE_FILE} (streaming={passenger_loader.is_streaming}, "
        f"total_requests={passenger_loader.total_passengers:,}), fleet={len(vehicles)}"
    )
    print(f"  delta_t={delta_t}s, horizon={horizon}s, weights={weights}")

    start_sumo()

    global _dynamic_soft_routes, _dynamic_transfer_overlay, _transfer_router, _equilibrium_controller
    is_weekend_day = (DAY_NAME.lower() in ["saturday", "sunday", "weekend"])
    day_tag = "weekend" if is_weekend_day else "weekday"

    if SOFT_ROUTES_FILE is None:
        _dynamic_soft_routes = {}
        _dynamic_transfer_overlay = {}
        _transfer_router = None
        _equilibrium_controller = None
        print("  [INIT] Soft routes DISABLED (--soft-routes-file none): Point-to-Point Pooling baseline.")
    else:
        try:
            with open(SOFT_ROUTES_FILE, "r", encoding="utf-8") as f:
                _dynamic_soft_routes = json.load(f)
            print(f"  [INIT] Loaded soft routes ({len(_dynamic_soft_routes)} bins) from '{SOFT_ROUTES_FILE}'.")
        except Exception as e:
            _dynamic_soft_routes = {}
            log_detail(f"  [WARN] Could not load {SOFT_ROUTES_FILE}: {e}")

        is_topo = ("toposcan" in MODEL_PREFIX.lower() or "toposcan" in SOFT_ROUTES_FILE.lower())
        if _args.overlay_file and os.path.exists(_args.overlay_file):
            overlay_file = os.path.abspath(_args.overlay_file)
        else:
            stem_sr, _ = os.path.splitext(SOFT_ROUTES_FILE)
            candidates = [
                f"{stem_sr}_overlay.json",
                f"{stem_sr}_{day_tag}_overlay.json",
                os.path.join(os.path.dirname(SOFT_ROUTES_FILE), "dynamic_soft_routes_overlay.json"),
                os.path.join(PROJECT_ROOT, f"src/sumo_lmc/dynamic_soft_routes_{'toposcan_' if is_topo else ''}{day_tag}_overlay.json"),
            ]
            overlay_file = next((c for c in candidates if os.path.exists(c)), "")

        if overlay_file:
            try:
                with open(overlay_file, "r", encoding="utf-8") as f:
                    _dynamic_transfer_overlay = json.load(f)
                print(f"  [INIT] Loaded transfer overlay ({len(_dynamic_transfer_overlay)} bins) from '{overlay_file}'.")
            except Exception as e:
                _dynamic_transfer_overlay = {}
                log_detail(f"  [WARN] Could not load transfer overlay {overlay_file}: {e}")

        _transfer_router = TransferOverlayRouter(
            routes_json_path=_dynamic_soft_routes,
            overlay_json_path=_dynamic_transfer_overlay,
            net_xml_path=None,
            edge_lengths=_edge_lengths,
            edge_midpoints=_edge_midpoints,
            catchment_radius_m=CATCHMENT_RADIUS_M,
            walk_speed_mps=WALKING_SPEED_M_S,
        )

        # Load spatially matched demand index metadata for unified Omega_k(t) equilibrium balancing
        demand_index_data = {}
        if DEMAND_INDEX_FILE and os.path.exists(DEMAND_INDEX_FILE):
            di_file = DEMAND_INDEX_FILE
        else:
            stem_sr, _ = os.path.splitext(SOFT_ROUTES_FILE)
            di_cands = [
                f"{stem_sr}_demand_index.json",
                f"{stem_sr}_{day_tag}_demand_index.json",
                os.path.join(os.path.dirname(SOFT_ROUTES_FILE), f"dynamic_soft_routes_{day_tag}_demand_index.json"),
            ]
            di_file = next((c for c in di_cands if os.path.exists(c)), "")

        if di_file:
            try:
                with open(di_file, "r", encoding="utf-8") as df:
                    demand_index_data = json.load(df)
                print(f"  [INIT] Loaded corridor demand index from '{di_file}'.")
            except Exception as e:
                log_detail(f"  [WARN] Could not load demand index {di_file}: {e}")

        _equilibrium_controller = CorridorEquilibriumController(
            routes_by_bin=_dynamic_soft_routes,
            demand_index_data=demand_index_data,
            edge_midpoints=_edge_midpoints,
        )

    # Derive initial vehicle spawn edges strictly from offline Bin-0 trunks or uniform LSCC edges (zero future leakage)
    global _high_demand_edges
    _high_demand_edges = []
    init_edges = []
    if _dynamic_soft_routes:
        for trunk in _dynamic_soft_routes.get("0", []):
            for eid in trunk:
                if eid in _edge_midpoints:
                    init_edges.append(eid)
    if not init_edges:
        init_edges = [e if isinstance(e, str) else e.getID() for e in real_edges]
    seen_init = set()
    top_edges = []
    for eid in init_edges:
        if eid not in seen_init:
            seen_init.add(eid)
            top_edges.append(eid)
            if len(top_edges) >= 1000:
                break
    for eid in top_edges:
        if eid in _edge_midpoints:
            tx, ty = _edge_midpoints[eid]
            _high_demand_edges.append((tx, ty, eid))
    print(f"  [INIT] Initial spawn anchor pool: {len(top_edges)} LSCC edges.")


    print("\n  [INIT] Finding far-edge candidates for route stitching...")
    global _far_edge_candidates, _FALLBACK_SAFE_EDGE
    _far_edge_candidates = []
    # Pick a random subset to serve as far tail edges to keep initial routes long
    import random as _random
    _sample_edges = _random.sample(real_edges, min(200, len(real_edges)))
    for edge in _sample_edges:
        try:
            eid = edge if isinstance(edge, str) else edge.getID()
            _far_edge_candidates.append((0, 0, eid))
        except Exception:
            pass
    # Set the dynamic fallback safe edge (replaces hardcoded edge ID)
    if _far_edge_candidates:
        _FALLBACK_SAFE_EDGE = _far_edge_candidates[0][2]
    else:
        # Last resort: pick the first real edge from the SCC
        _FALLBACK_SAFE_EDGE = real_edges[0].getID() if hasattr(real_edges[0], 'getID') else real_edges[0]
    print(f"  [INIT] Fallback safe edge set to: {_FALLBACK_SAFE_EDGE}")

    # spawn vehicles
    print(f"\n[SPAWN] adding {len(vehicles)} vehicles to SUMO aligned with demand trunks...")
    for vid in vehicles:
        try:
            # Spawn the vehicle uniformly across the historical high-demand trunks
            safe_edge = random.choice(top_edges) if top_edges else random.choice(real_edges)
            start_edge = safe_edge if isinstance(safe_edge, str) else safe_edge.getID()
            
            # Pick a far edge to act as a long initial journey, preventing immediate despawn
            end_edge = _random.choice(_far_edge_candidates)[2] if _far_edge_candidates else start_edge
            
            route_id = f"route_{vid}"
            r_edges = [start_edge]
            
            try:
                if start_edge != end_edge:
                    route = traci.simulation.findRoute(start_edge, end_edge, vType="DEFAULT_VEHTYPE")
                    if route and route.edges:
                        r_edges = list(route.edges)
            except Exception:
                pass
                
            traci.route.add(route_id, r_edges)
            
            traci.vehicle.add(vid, route_id, depart="0", departPos="free", departSpeed="max", departLane="best")

            # We do NOT park vehicles. They will drive continuously.
            # The dynamic route extension inside the HEAT-UP loop will append new edges 
            # whenever they get close to the end, ensuring they never run out of route and despawn.
            
        except traci.TraCIException as e:
            log_detail(f"  [WARN] could not add vehicle {vid}: {e}")

    traci.simulationStep()

    if HEATUP_SEC > 0:
        import random as _random
        print(f"\n[HEAT-UP] Running {HEATUP_SEC}s physical fleet warm-up to distribute vehicles...")
        heat_time = 0.0
        MICRO_DT_HEAT = 5.0
        heat_edges = _high_demand_edges if _high_demand_edges else real_edges[:500]
        while heat_time < HEATUP_SEC:
            live_now = traci.vehicle.getIDList()
            for vid in live_now:
                try:
                    current_edge = traci.vehicle.getRoadID(vid)
                    if current_edge.startswith(":") or current_edge == "":
                        continue
                        
                    route = traci.vehicle.getRoute(vid)
                    idx = traci.vehicle.getRouteIndex(vid)
                    if idx < 0 or idx >= len(route):
                        continue
                        
                    if len(route) - idx < 20:
                        # Vehicle is approaching the end of its route. Extend it dynamically!
                        target_choice = _random.choice(heat_edges)
                        target = target_choice[2] if isinstance(target_choice, tuple) else (target_choice.getID() if hasattr(target_choice, 'getID') else target_choice)
                        curr_target = route[-1]
                        if curr_target != target:
                            traci.vehicle.changeTarget(vid, target)
                            traci.vehicle.rerouteTraveltime(vid)

                except traci.TraCIException as e:
                    log_detail(f"  [WARN] HEAT-UP changeTarget failed for {vid}: {e}")
                except Exception as e:
                    log_detail(f"  [WARN] HEAT-UP route extension failed for {vid}: {e}")
            heat_time += MICRO_DT_HEAT
            traci.simulationStep(heat_time)
            
            # --- Telemetry: Track Attrition in Heat-Up ---
            teleport_count = traci.simulation.getStartingTeleportNumber()
            if teleport_count > 0:
                teleported_vids = traci.simulation.getStartingTeleportIDList()
                log_detail(f"  [CRITICAL-TELEPORT] HEAT-UP t={heat_time:6.0f}s {teleport_count} vehicles teleporting: {teleported_vids}")
            
            arrived_vids = traci.simulation.getArrivedIDList()
            if arrived_vids:
                log_detail(f"  [CRITICAL-DESPAWN] HEAT-UP t={heat_time:6.0f}s {len(arrived_vids)} vehicles reached destination and despawned: {arrived_vids}")
            
            # Print status every 30s so the operator sees the fleet moving into position
            if heat_time % delta_t == 0:
                live_vids = traci.vehicle.getIDList()
                parked = 0
                for _v in live_vids:
                    try:
                        if traci.vehicle.getSpeed(_v) < 0.1:
                            parked += 1
                    except: pass
                print(f"[HEAT-UP t={heat_time:6.0f}s] fleet={len(live_vids)} (moving={len(live_vids)-parked} parked={parked}) | distributing to hotspots...")
                
        print(f"[HEAT-UP] Fleet successfully distributed. SUMO internal time is {heat_time}s.\n")

    _init_live_vids = set(traci.vehicle.getIDList())
    for vid, veh in vehicles.items():
        if vid in _init_live_vids:
            try:
                veh.current_route = get_live_remaining_route(vid)
                veh.planned_route = list(veh.current_route)
            except Exception:
                pass


    trace_writer = StreamingTraceWriter(TRACE_XML_FILE, {
        "seed": str(RANDOM_SEED),
        "source_state": STATE_FILE,
        "network": NET_FILE,
        "passenger_model": "logical" if not USE_PHYSICAL_PASSENGERS else "physical"
    })
    bin_tracker = TimeBinMetricsTracker(RESULTS_DIR, MODEL_PREFIX, DAY_NAME)
    global _telemetry_streams
    _telemetry_streams = DetailedTelemetryStreams(RESULTS_DIR, MODEL_PREFIX, list(vehicles.keys()))
    step_stats = []
    system_cost_total = 0.0
    prev_step_cost = 0.0
    current_time = 0.0
    total_boardings = 0
    total_dropoffs = 0

    print(f"\n[LOOP]  beginning rolling-horizon simulation")
    print("-" * 72)

    # Pre-compute loop-invariant values
    MICRO_DT = 5.0  # 5-second micro-steps → 6 checks per delta_t
    n_micro = int(delta_t / MICRO_DT)
    _gamma_dt = float(weights["gamma"]) * delta_t * 0.001

    import time as _time
    metrics_accum = {
        "total_vkt_km": 0.0,
        "empty_vkt_km": 0.0,
        "pax_km": 0.0,
        "rebalance_vkt_km": 0.0,
        "patrol_vkt_km": 0.0,
        "shared_vkt_km": 0.0,
        "solo_vkt_km": 0.0,
        "rebalance_dispatches": 0,
        "teleports": 0,
        "compute_ms": [],
        "parked_steps": 0,
        "total_veh_steps": 0,
    }
    evacuated_pids_seen: Set[str] = set()

    while current_time <= horizon:
        _t0 = _time.time()
        step_boarded_pids = []
        step_dropped_pids = []
        step_completed_pids = []
        step_vkt_km = 0.0
        step_empty_vkt_km = 0.0
        step_pax_km = 0.0
        step_teleports = 0
        _reb_vkt_before = metrics_accum["rebalance_vkt_km"]
        _pat_vkt_before = metrics_accum["patrol_vkt_km"]
        _shr_vkt_before = metrics_accum["shared_vkt_km"]
        _sol_vkt_before = metrics_accum["solo_vkt_km"]

        for _mi in range(n_micro):
            _micro_time = current_time + (_mi + 1) * MICRO_DT

            _micro_live_pre = traci.vehicle.getIDList()
            for vid in _micro_live_pre:
                veh = vehicles.get(vid)
                if not veh:
                    continue
                if not veh.onboard_passengers and not veh.assigned_passengers:
                    if not getattr(veh, 'is_virtually_parked', False):
                        try:
                            route = traci.vehicle.getRoute(vid)
                            idx = traci.vehicle.getRouteIndex(vid)
                            if len(route) - idx <= 1:
                                veh.is_virtually_parked = True
                                veh.park_edge = route[-1]
                                veh.park_timestamp = _micro_time
                                veh.is_rebalancing = False
                                veh.rebalance_target_trunk = None
                                veh.planned_event_order = []
                                _reset_route_tracking(veh)
                                try:
                                    traci.vehicle.remove(vid)
                                except Exception:
                                    pass
                        except Exception:
                            pass

            traci.simulationStep(HEATUP_SEC + _micro_time)

            # Accumulate VKT & Teleports per micro-step
            teleport_count = int(traci.simulation.getStartingTeleportNumber())
            if teleport_count > 0:
                step_teleports += teleport_count
                metrics_accum["teleports"] += teleport_count
                teleported_vids = traci.simulation.getStartingTeleportIDList()
                for _tvid in teleported_vids:
                    _telemetry_streams.record_vehicle_event(_tvid, "teleport")
                log_detail(f"[CRITICAL-TELEPORT] t={_micro_time:6.0f}s {teleport_count} vehicles teleporting: {teleported_vids}")

            _mv_vkt, _mv_emp, _mv_pkm = _accumulate_micro_vkt(
                vehicles, passengers_by_id, metrics_accum, MICRO_DT
            )
            step_vkt_km += _mv_vkt
            step_empty_vkt_km += _mv_emp
            step_pax_km += _mv_pkm

            arrived_vids = traci.simulation.getArrivedIDList()
            if arrived_vids:
                for a_vid in arrived_vids:
                    a_veh = vehicles.get(a_vid)
                    if not a_veh:
                        continue

                    dest_edge = getattr(a_veh, 'last_road_id', None)
                    if not dest_edge or dest_edge.startswith(":"):
                        if a_veh.current_route:
                            dest_edge = a_veh.current_route[-1]
                        elif a_veh.planned_route:
                            dest_edge = a_veh.planned_route[-1]
                        else:
                            dest_edge = _FALLBACK_SAFE_EDGE

                    for pid in list(a_veh.onboard_passengers):
                        p = passengers_by_id.get(pid)
                        if p is None or p.completed or p.rejected:
                            continue
                        counted_final, _ = _handle_passenger_deboard(net, a_veh, p, _micro_time)
                        if counted_final:
                            step_dropped_pids.append(pid)
                        if p.completed:
                            active_pids.discard(pid)

                    for pid in list(a_veh.assigned_passengers):
                        p = passengers_by_id.get(pid)
                        if p and not p.completed and not p.rejected:
                            p.assigned = False
                            p.assigned_vehicle = None
                        remove_pickup_walker(pid)
                    a_veh.assigned_passengers = []

                    a_veh.is_virtually_parked = True
                    a_veh.park_edge = dest_edge
                    a_veh.park_timestamp = _micro_time
                    a_veh.park_is_dwell = False
                    a_veh.is_rebalancing = False
                    a_veh.rebalance_target_trunk = None
                    a_veh.current_route = [dest_edge]
                    a_veh.planned_route = [dest_edge]
                    a_veh.planned_event_order = []
                    _reset_route_tracking(a_veh)
                    a_veh.immortality_until = 0.0
                    a_veh._respawn_time = 0.0
                    a_veh.delta_used = 0.0
                    log_detail(f"  [VIRTUAL-PARK-ARRIVED] t={_micro_time:6.0f}s vehicle={a_vid:5s} safely parked at dest={dest_edge}")

            if not USE_PHYSICAL_PASSENGERS:
                _, _drop_completed = update_logical_passengers(passengers_by_id, _micro_time)
                step_completed_pids.extend(_drop_completed)
                for _cpid in _drop_completed:
                    active_pids.discard(_cpid)

            _vp_boarded = update_virtually_parked_vehicles(vehicles, passengers_by_id, _micro_time)
            step_boarded_pids.extend(_vp_boarded)

            _micro_live = set(traci.vehicle.getIDList())
            _b, _d = detect_pickups_and_dropoffs(
                vehicles, passengers_by_id,
                _micro_time, net=net, live_vids_set=_micro_live
            )
            step_boarded_pids.extend(_b)
            step_dropped_pids.extend(_d)
            for _dpid in _d:
                _dp = passengers_by_id.get(_dpid)
                if _dp and (_dp.completed or _dp.rejected):
                    active_pids.discard(_dpid)

        _live_post_micro = set(traci.vehicle.getIDList())
        _rb, _rd, _rr = _rescue_stuck_vehicles_and_passengers(
            net, vehicles, passengers_by_id, current_time + delta_t, _live_post_micro
        )
        step_boarded_pids.extend(_rb)
        step_dropped_pids.extend(_rd)
        rejected_now = _rr
        for _rp in rejected_now:
            active_pids.discard(_rp.raw["id"])

        if USE_PHYSICAL_PASSENGERS:
            _, arrived_pids = cleanup_arrived_walkers(passengers_by_id, current_time + delta_t)
            step_completed_pids.extend(arrived_pids)
            for _cpid in arrived_pids:
                _cp = passengers_by_id.get(_cpid)
                if _cp:
                    evict_passenger_heavy_fields(_cp.raw, _reduced_choices_cache, _cpid)
                active_pids.discard(_cpid)

        _t1 = _time.time()
        print(f"  [TIMING] micro-steps: {_t1-_t0:.1f}s", flush=True)

        current_time += delta_t
        live_vids_now = set(traci.vehicle.getIDList())

        for vid, veh in vehicles.items():
            if vid in live_vids_now:
                try:
                    veh.current_route = get_live_remaining_route(vid)
                except Exception:
                    pass

        _t2 = _time.time()
        print(f"  [TIMING] route refresh: {_t2-_t1:.1f}s", flush=True)

        for _vid, _veh in vehicles.items():
            if _vid in live_vids_now:
                try:
                    actual_speed = max(0.0, traci.vehicle.getSpeed(_vid))
                except Exception:
                    actual_speed = _veh.speed_m_s
                system_cost_total += _gamma_dt * _veh.cost_per_km * actual_speed

        total_boardings += len(step_boarded_pids)
        total_dropoffs += len(step_dropped_pids)

        # ----- Streaming passenger arrival ingestion & O(active) timeout update -----
        raw_arrivals = passenger_loader.pop_arrivals_up_to(current_time)
        p_new: List[Passenger] = []
        p_new_ids: Set[str] = set()
        for p_raw in raw_arrivals:
            p_obj = Passenger(raw=p_raw, wait_remaining=float(p_raw.get("W_max", 600.0)))
            passengers.append(p_obj)
            pid = p_raw["id"]
            passengers_by_id[pid] = p_obj
            active_pids.add(pid)
            p_new.append(p_obj)
            p_new_ids.add(pid)

        for pid in sorted(list(active_pids)):
            p = passengers_by_id[pid]
            if p.completed or p.rejected:
                active_pids.discard(pid)
                continue
            if pid in p_new_ids:
                continue

            t_stage = p.raw.get("transfer_stage")
            if p.logical_state in ("onboard", "walking_transfer", "walking_to_dropoff"):
                continue
            if t_stage in ("onboard_leg1", "onboard_leg2", "walking_transfer"):
                continue
            if p.t_deboarded is not None:
                continue

            if not p.assigned:
                p.wait_remaining -= delta_t

            if p.wait_remaining <= 0:
                p.rejected = True
                p.t_rejected = current_time
                if t_stage == "waiting_leg2":
                    p.rejection_reason = "transfer_leg2_stranded"
                    _transfer_sm.on_leg2_stranded(p.raw, current_time)
                else:
                    p.rejection_reason = "timeout_assigned" if p.assigned else (p.fail_reason or "timeout_unassigned")
                rejected_now.append(p)
                system_cost_total += float(weights["lambda"])

                if p.assigned and p.assigned_vehicle:
                    v = vehicles.get(p.assigned_vehicle)
                    if v and pid in v.assigned_passengers:
                        v.assigned_passengers.remove(pid)
                        log_detail(f"  [TIMEOUT] Passenger {pid} timed out while waiting for vehicle {p.assigned_vehicle}.")

                _emit_terminal_passenger(p, current_time, status="rejected")
                p.assigned = False
                p.assigned_vehicle = None
                evict_passenger_heavy_fields(p.raw, _reduced_choices_cache, pid)
                active_pids.discard(pid)

        p_active = [
            passengers_by_id[pid]
            for pid in sorted(active_pids)
            if not passengers_by_id[pid].assigned
            and not passengers_by_id[pid].rejected
            and not passengers_by_id[pid].completed
            and passengers_by_id[pid].raw.get("transfer_stage") != "walking_transfer"
        ]

        _t_dispatch_start = _time.perf_counter()

        # ----- Immortality / Terminus Re-Parking + Unified Omega_k(t) Rebalancing -----
        for vid, veh in vehicles.items():
            maybe_extend_vehicle(net, real_edges, veh, current_time, passengers_by_id,
                                 live_vids_set=live_vids_now, idle_grid=None)
        run_equilibrium_rebalancing_step(net, vehicles, live_vids_now, current_time)

        _t3 = _time.time()
        print(f"  [TIMING] immortality: {_t3-_t2:.1f}s", flush=True)

        _route_cache.clear()
        release_stale_assignments(vehicles, passengers_by_id, current_time)

        assignments = choose_best_assignments(
            net=net, node_coords=node_coords,
            vehicles=vehicles, active_passengers=p_active, weights=weights,
            passengers_by_id=passengers_by_id,
            sim_time=current_time,
        )

        _t4 = _time.time()
        print(f"  [TIMING] assignment: {_t4-_t3:.1f}s  (active={len(p_active)})", flush=True)

        for vid, best in assignments:
            veh = vehicles[vid]
            route_set = False

            waypoints = []
            for et, pid in best["event_order"]:
                w_edge = best["stop_assignment"][pid]["pickup_edge" if et == "P" else "dropoff_edge"]
                if not waypoints or waypoints[-1] != w_edge:
                    waypoints.append(w_edge)

            try:
                if getattr(veh, 'is_virtually_parked', False):
                    r_id = ensure_static_edge_route(veh.park_edge)
                    traci.vehicle.add(vid, r_id, depart="now", departPos="free", departSpeed="max", departLane="best")

                set_vehicle_route(vid, waypoints)
                veh.is_virtually_parked = False
                veh.park_is_dwell = False
                veh.is_rebalancing = False
                veh.rebalance_target_trunk = None
                route_set = True
            except traci.TraCIException as e:
                log_detail(f"  [WARN] setVia failed for {vid}: {e}. Retrying with live edge...")
                try:
                    live_edge = traci.vehicle.getRoadID(vid)
                    if live_edge and not live_edge.startswith(":") and waypoints:
                        set_vehicle_route(vid, waypoints)
                        seg, _, _ = stitch_route_through_waypoints(live_edge, waypoints)
                        if seg:
                            best = dict(best)
                            best["route"] = seg
                            veh.is_virtually_parked = False
                            veh.park_is_dwell = False
                            veh.is_rebalancing = False
                            veh.rebalance_target_trunk = None
                            route_set = True
                except Exception as e2:
                    log_detail(f"  [WARN] Retry setRoute exception for {vid}: {e2}. Skipping assignment.")

            if not route_set:
                continue

            veh.current_route = list(best["route"])
            veh.planned_route = list(best["route"])
            veh.planned_event_order = list(best["event_order"])
            _reset_route_tracking(veh)
            veh.delta_used += float(best["delta_new"])

            for p in best["subset"]:
                pid = p.raw["id"]
                p.assigned = True
                p.assigned_vehicle = vid
                p.pickup_edge = best["stop_assignment"][pid]["pickup_edge"]
                p.dropoff_edge = best["stop_assignment"][pid]["dropoff_edge"]
                p.pickup_node = best["stop_assignment"][pid]["pickup_node"]
                p.dropoff_node = best["stop_assignment"][pid]["dropoff_node"]
                p.t_assigned = current_time
                p.dropoff_time_est = float(best["t_in_veh"][pid])
                p.dispatch_phase = "rescue"
                _last_phase_counts["rescue"] += 1
                if pid not in veh.assigned_passengers:
                    veh.assigned_passengers.append(pid)
                spawn_walking_to_pickup(net, p, current_time)

            log_detail(f"  [ASSIGN] t={current_time:6.0f}s  vehicle={vid:5s}  "
                  f"subset={[p.raw['id'] for p in best['subset']]}  "
                  f"cost={best['cost']:.3f}  pure_cost={best.get('pure_cost', best['cost']):.3f}  delta_new={best['delta_new']:.1f}m")

            system_cost_total += float(best.get("pure_cost", best["cost"]))

        # ----- rescue pass: dispatch for passengers about to timeout -----
        stranded = [
            p for p in p_active
            if not p.assigned and not p.rejected and p.wait_remaining <= RESCUE_WAIT_THRESHOLD
        ]
        stranded.sort(key=lambda p: (0 if p.raw.get("transfer_stage") == "waiting_leg2" else 1, p.wait_remaining, p.raw["id"]))
        rescue_assignments = rescue_stranded_passengers(
            net, node_coords, vehicles, stranded, weights, passengers_by_id, sim_time=current_time
        )

        for vid, best in rescue_assignments:
            veh = vehicles[vid]
            waypoints = []
            for et, pid in best["event_order"]:
                w_edge = best["stop_assignment"][pid]["pickup_edge" if et == "P" else "dropoff_edge"]
                if not waypoints or waypoints[-1] != w_edge:
                    waypoints.append(w_edge)
            try:
                if getattr(veh, 'is_virtually_parked', False):
                    r_id = ensure_static_edge_route(veh.park_edge)
                    traci.vehicle.add(vid, r_id, depart="now", departPos="free", departSpeed="max", departLane="best")
                set_vehicle_route(vid, waypoints)
                veh.is_virtually_parked = False
                veh.park_is_dwell = False
                veh.is_rebalancing = False
                veh.rebalance_target_trunk = None
            except Exception as e:
                log_detail(f"  [WARN] Rescue route failed for {vid}: {e}")
                continue
            veh.current_route = list(best["route"])
            veh.planned_route = list(best["route"])
            veh.planned_event_order = list(best["event_order"])
            _reset_route_tracking(veh)
            veh.delta_used += float(best["delta_new"])
            for p in best["subset"]:
                pid = p.raw["id"]
                p.assigned = True
                p.assigned_vehicle = vid
                p.pickup_edge = best["stop_assignment"][pid]["pickup_edge"]
                p.dropoff_edge = best["stop_assignment"][pid]["dropoff_edge"]
                p.pickup_node = best["stop_assignment"][pid]["pickup_node"]
                p.dropoff_node = best["stop_assignment"][pid]["dropoff_node"]
                p.t_assigned = current_time
                p.dropoff_time_est = float(best["t_in_veh"][pid])
                p.dispatch_phase = "rescue"
                _last_phase_counts["rescue"] += 1
                if pid not in veh.assigned_passengers:
                    veh.assigned_passengers.append(pid)
                spawn_walking_to_pickup(net, p, current_time)
            log_detail(f"  [RESCUE] t={current_time:6.0f}s  vehicle={vid:5s}  "
                  f"subset={[p.raw['id'] for p in best['subset']]}  "
                  f"cost={best['cost']:.3f}  pure_cost={best.get('pure_cost', best['cost']):.3f}")
            system_cost_total += float(best.get("pure_cost", best["cost"]))

        step_compute_ms = (_time.perf_counter() - _t_dispatch_start) * 1000.0
        metrics_accum["compute_ms"].append(step_compute_ms)

        assignments = assignments + rescue_assignments

        # ----- per-step summary line -----
        n_assigned_now = sum(len(best["subset"]) for _, best in assignments)
        total_onboard = sum(len(v.onboard_passengers) for v in vehicles.values())
        total_assigned_pending = sum(len(v.assigned_passengers) for v in vehicles.values())
        total_completed = sum(len(v.completed_passengers) for v in vehicles.values())

        tracked_live = [vid for vid in vehicles if vid in live_vids_now or getattr(vehicles[vid], 'is_virtually_parked', False)]
        serving_count = 0
        parked_count = 0
        step_solo_cnt = 0
        step_shared_cnt = 0
        step_pickup_empty_cnt = 0
        step_rebal_cnt = 0
        step_patrol_cnt = 0
        step_dwell_cnt = 0
        step_parked_idle_cnt = 0

        for vid in tracked_live:
            v = vehicles.get(vid)
            if v and getattr(v, 'is_virtually_parked', False):
                parked_count += 1
                if getattr(v, 'park_is_dwell', False) or getattr(v, 'park_waiting_pids', None):
                    step_dwell_cnt += 1
                    _telemetry_streams.record_vehicle_step_state(vid, "dwell")
                else:
                    step_parked_idle_cnt += 1
                    _telemetry_streams.record_vehicle_step_state(vid, "parked_idle")
            elif v and v.onboard_passengers:
                occ_v = len(v.onboard_passengers)
                serving_count += 1
                if occ_v >= 2:
                    step_shared_cnt += 1
                else:
                    step_solo_cnt += 1
                _telemetry_streams.record_vehicle_step_state(vid, "serving", occupancy=occ_v)
            elif v and v.assigned_passengers:
                serving_count += 1
                step_pickup_empty_cnt += 1
                _telemetry_streams.record_vehicle_step_state(vid, "dispatch_pickup")
            elif v and getattr(v, 'is_rebalancing', False):
                step_rebal_cnt += 1
                _telemetry_streams.record_vehicle_step_state(vid, "rebalancing")
            else:
                try:
                    if vid in live_vids_now and traci.vehicle.getSpeed(vid) < 0.1:
                        parked_count += 1
                        step_parked_idle_cnt += 1
                        _telemetry_streams.record_vehicle_step_state(vid, "parked_idle")
                    else:
                        step_patrol_cnt += 1
                        _telemetry_streams.record_vehicle_step_state(vid, "patrol")
                except Exception:
                    step_patrol_cnt += 1
                    _telemetry_streams.record_vehicle_step_state(vid, "patrol")

        metrics_accum["parked_steps"] += parked_count
        metrics_accum["total_veh_steps"] += max(1, len(tracked_live))
        metrics_accum["rebalance_dispatches"] += int(_last_rebalance_dispatches)
        idle_count = len(tracked_live) - serving_count - parked_count

        summary_line = (
            f"[t={current_time:6.0f}s] new={len(p_new):3d}  "
            f"active={len(p_active):3d}  rej={len(rejected_now):2d}  "
            f"assn={n_assigned_now:2d}  board={len(step_boarded_pids):2d}  drop={len(step_dropped_pids):2d}  "
            f"| fleet={len(tracked_live)} (serve={serving_count} idle={idle_count} park={parked_count}) "
            f"| pax={total_onboard}on,{total_assigned_pending}pn,{total_completed}dn"
        )
        all_omegas = list(_last_trunk_omega.values())
        if not all_omegas and (_trunk_demand or _trunk_supply):
            for tidx in set(list(_trunk_demand.keys()) + list(_trunk_supply.keys())):
                all_omegas.append(compute_market_disequilibrium(_trunk_demand.get(tidx, 0), _trunk_supply.get(tidx, 0)))
        stressed_count = sum(1 for o in all_omegas if o > 0.3)
        balanced_count = sum(1 for o in all_omegas if -0.3 <= o <= 0.3)
        oversupplied_count = sum(1 for o in all_omegas if o < -0.3)
        if all_omegas:
            summary_line += (
                f" | Ω[{min(all_omegas):+.2f},{max(all_omegas):+.2f}] "
                f"str={stressed_count} bal={balanced_count} ovr={oversupplied_count}"
            )
        print(summary_line)
        log_detail(summary_line)

        step_stats.append({
            "time": current_time,
            "new": len(p_new),
            "active": len(p_active),
            "rejected": len(rejected_now),
            "assigned": n_assigned_now,
            "boarded": len(step_boarded_pids),
            "dropped": len(step_dropped_pids),
        })

        append_step_trace(trace_writer, current_time, p_new, p_active,
                          rejected_now, assignments, vehicles,
                          step_boarded_pids, step_dropped_pids, passengers_by_id, live_vids_now)

        step_cost_now = max(0.0, system_cost_total - prev_step_cost)
        prev_step_cost = system_cost_total
        evacuated_now = [
            pid for v in vehicles.values()
            for pid in v.evacuated_passengers
            if pid not in evacuated_pids_seen
        ]
        evacuated_pids_seen.update(evacuated_now)
        _step_bin_idx = 47 if (86400.0 <= current_time < 86460.0) else int((current_time % 86400) // 1800)
        _active_trunks_step = _dynamic_soft_routes.get(str(_step_bin_idx), [])
        _num_trunks_step = len(_active_trunks_step)
        _diurnal_step = _equilibrium_controller.get_diurnal_intensity(current_time) if _equilibrium_controller else 1.0
        _trunk_lens_km = {
            k: sum(_edge_lengths.get(e, 0.0) for e in trk) / 1000.0
            for k, trk in enumerate(_active_trunks_step)
        }
        _trunk_ecounts = {k: len(trk) for k, trk in enumerate(_active_trunks_step)}
        _hist_shares = {}
        if _equilibrium_controller is not None:
            _bmeta = ((_equilibrium_controller.demand_index_data or {}).get("bins", {}) or {}).get(str(_step_bin_idx), {}) or {}
            for k, centry in enumerate(_bmeta.get("corridors", []) or []):
                _hist_shares[k] = float(centry.get("normalized_share", 0.0) or 0.0)

        _telemetry_streams.record_corridor_step(
            bin_idx=_step_bin_idx,
            num_trunks=_num_trunks_step,
            trunk_lengths_km=_trunk_lens_km,
            trunk_edge_counts=_trunk_ecounts,
            hist_shares=_hist_shares,
            diurnal_intensity=_diurnal_step,
            live_demand=_trunk_demand,
            eff_demand=_last_trunk_eff_demand,
            eff_supply=_last_trunk_eff_supply,
            trunk_omega=_last_trunk_omega,
            trunk_p_match=_last_trunk_p_match,
            trunk_subsidies=_last_trunk_subsidies,
            rebalance_in=_last_rebalance_in,
            rebalance_out=_last_rebalance_out,
            matched_counts=_last_matched_by_trunk,
            urn_suppressed_trunks=_last_urn_suppressed,
        )
        _rc_stats = _route_cache.stats()
        _rc_total = max(1, int(_rc_stats.get("hits", 0)) + int(_rc_stats.get("misses", 0)))
        _rc_hit_pct = float(_rc_stats.get("hits", 0)) / _rc_total * 100.0
        _all_pm = list(_last_trunk_p_match.values())
        _w_leg2_cnt = sum(1 for _pid in active_pids if passengers_by_id[_pid].raw.get("transfer_stage") == "waiting_leg2")
        _walk_xfer_cnt = sum(1 for _pid in active_pids if passengers_by_id[_pid].raw.get("transfer_stage") == "walking_transfer")
        _telemetry_streams.record_step_row([
            round(current_time, 1),
            _step_bin_idx,
            len(p_new),
            len(p_active),
            _w_leg2_cnt,
            _walk_xfer_cnt,
            _last_phase_counts["phase1_direct"],
            _last_phase_counts["phase1_leg2"],
            _last_phase_counts["phase2_xfer"],
            _last_phase_counts["phase3_fallback"],
            _last_phase_counts["rescue"],
            int(_last_stale_releases),
            int(_last_rebalance_dispatches),
            len(live_vids_now),
            step_parked_idle_cnt,
            step_dwell_cnt,
            serving_count,
            step_solo_cnt,
            step_shared_cnt,
            step_pickup_empty_cnt,
            step_rebal_cnt,
            step_patrol_cnt,
            round(step_vkt_km, 4),
            round(step_empty_vkt_km, 4),
            round(step_pax_km, 4),
            int(step_teleports),
            round(float(np.mean(all_omegas)), 4) if all_omegas else 0.0,
            round(min(all_omegas), 4) if all_omegas else 0.0,
            round(max(all_omegas), 4) if all_omegas else 0.0,
            round(float(np.mean(_all_pm)), 4) if _all_pm else 0.0,
            stressed_count,
            balanced_count,
            oversupplied_count,
            round(step_compute_ms, 2),
            round(_rc_hit_pct, 2),
        ])

        bin_tracker.record_step(
            current_time=current_time,
            delta_t=delta_t,
            p_new=p_new,
            n_assigned=n_assigned_now,
            step_boarded=step_boarded_pids,
            step_dropped=step_dropped_pids,
            rejected_now=rejected_now,
            evacuated_now=evacuated_now,
            passengers_by_id=passengers_by_id,
            assignments=assignments,
            vehicles=vehicles,
            live_vids=live_vids_now,
            trunk_demand=_trunk_demand,
            trunk_supply=_trunk_supply,
            step_cost=step_cost_now,
            step_vkt_km=step_vkt_km,
            step_empty_vkt_km=step_empty_vkt_km,
            step_pax_km=step_pax_km,
            step_compute_ms=step_compute_ms,
            step_teleports=step_teleports,
            transfer_telemetry=_transfer_telemetry,
            step_rebalance_vkt_km=metrics_accum["rebalance_vkt_km"] - _reb_vkt_before,
            step_patrol_vkt_km=metrics_accum["patrol_vkt_km"] - _pat_vkt_before,
            step_shared_vkt_km=metrics_accum["shared_vkt_km"] - _shr_vkt_before,
            step_solo_vkt_km=metrics_accum["solo_vkt_km"] - _sol_vkt_before,
            step_rebalance_dispatches=int(_last_rebalance_dispatches),
            trunk_omega_map=_last_trunk_omega,
            trunk_p_match_map=_last_trunk_p_match,
        )

    # ----- post-horizon cooldown: deliver all assigned / onboard / mid-transfer passengers -----
    system_cost_total, total_boardings, total_dropoffs = run_cooldown_phase(
        net=net, real_edges=real_edges,
        vehicles=vehicles, passengers_by_id=passengers_by_id,
        delta_t=delta_t, horizon=horizon,
        trace_writer=trace_writer, step_stats=step_stats,
        system_cost_total=system_cost_total,
        weights=weights,
        total_boardings=total_boardings,
        total_dropoffs=total_dropoffs,
        node_coords=node_coords,
        metrics_accum=metrics_accum,
    )

    # ----- shutdown + summary -----
    passenger_loader.close()
    trace_writer.close()
    bin_tracker.close()
    if _telemetry_streams is not None:
        _telemetry_streams.close(passengers=passengers)

    physical_kpis = {
        "total_vkt_km": metrics_accum["total_vkt_km"],
        "empty_vkt_km": metrics_accum["empty_vkt_km"],
        "pax_km": metrics_accum["pax_km"],
        "rebalance_vkt_km": metrics_accum["rebalance_vkt_km"],
        "patrol_vkt_km": metrics_accum["patrol_vkt_km"],
        "shared_vkt_km": metrics_accum["shared_vkt_km"],
        "solo_vkt_km": metrics_accum["solo_vkt_km"],
        "rebalance_dispatches": metrics_accum["rebalance_dispatches"],
        "total_teleports": metrics_accum["teleports"],
        "mean_step_compute_ms": float(np.mean(metrics_accum["compute_ms"])) if metrics_accum["compute_ms"] else 0.0,
        "virtual_parking_share_pct": (
            metrics_accum["parked_steps"] / max(1, metrics_accum["total_veh_steps"]) * 100.0
        ),
    }
    write_summary_md(system_cost_total, passengers, vehicles, step_stats, physical_kpis=physical_kpis)

    served = sum(1 for p in passengers if p.assigned or p.completed)
    completed = sum(1 for p in passengers if p.completed)
    rejected = sum(1 for p in passengers if p.rejected)
    evacuated = sum(1 for p in passengers if getattr(p, 'evacuated', False))
    pending = max(0, len(passengers) - completed - rejected)

    print("\n" + "=" * 72)
    print("Simulation complete.")
    print(f"  Requests Completed    : {completed} / {len(passengers)} ({completed / max(1, len(passengers)) * 100:.2f}%)")
    print(f"  Passengers Assigned   : {served} | Rejected: {rejected} | Evacuated: {evacuated} | Pending: {pending}")
    print(f"  Total VKT / Empty VKT : {physical_kpis['total_vkt_km']:.2f} km / {physical_kpis['empty_vkt_km']:.2f} km")
    print(f"  Transfer 2-Hop Summary: {_transfer_telemetry.summary()}")
    print(f"  Route Cache Stats     : {_route_cache.stats()}")
    print(f"  Trace XML written to  : {TRACE_XML_FILE}")
    print(f"  Summary written to    : {SUMMARY_MD_FILE}")
    print(f"  Per-bin CSV written to: {bin_tracker.csv_file}")
    print("=" * 72)

    try:
        import subprocess
        analyze_script = os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tools/analyze_24hr_run.py")
        if os.path.exists(analyze_script):
            print("\n[POST-PROCESS] Generating 6-panel diurnal curves & macro periods summary...")
            subprocess.run([sys.executable, analyze_script, "--csv", bin_tracker.csv_file, "--out", RESULTS_DIR, "--prefix", MODEL_PREFIX, "--day", DAY_NAME], check=False)
    except Exception as e:
        print(f"  [WARN] Could not auto-generate charts: {e}")

    traci.close()


if __name__ == "__main__":
    import sys
    import time

    start_time = time.time()

    log_filename = os.path.join(RESULTS_DIR, f"simulation_logs_{MODEL_PREFIX}_{_RUN_STAMP}.txt")
    _log_file = open(log_filename, "w", encoding="utf-8")
    
    # Redirect stderr to capture SUMO/TraCI warnings in the log file instead of the terminal
    import os
    os.dup2(_log_file.fileno(), sys.stderr.fileno())

    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted by user.", file=sys.stderr)
        try:
            traci.close()
        except Exception:
            pass
    except Exception:
        try:
            traci.close()
        except Exception:
            pass
        raise
    finally:
        if _log_file:
            _log_file.close()

        end_time = time.time()

        print("=" * 72)
        print("Simulation complete!")
        print(f"Detailed logs saved to    : {log_filename}")
        print(f"Total script execution time: {end_time - start_time:.2f} seconds")
        print("=" * 72)
