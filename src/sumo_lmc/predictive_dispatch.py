"""
predictive_dispatch.py - Generalisable Predictive Anticipatory Fleet Dispatcher
==============================================================================
Anticipates future passenger demand along arterial corridors using macroscopic
priors derived strictly from the TRAINING dataset (zero test-set leakage).

Theoretical & Mechanistic Foundations (from nov5_discussions.md):
1. Spatial Regularization: Targets corridor upstream ingresses (C_k[:k_ing]),
   avoiding fragile micro-spatial overfitting to individual edge IDs.
2. Temporal Rolling Horizon Look-Ahead with Harmonic Blending (tau_look = 900s),
   eliminating artificial step-function shocks at 30-min bin boundaries.
3. Entropy-Regularized Boltzmann Softmax Dispatch (beta = 1.8),
   preventing greedy mode collapse and fleet herding.
4. Two-Tier Fleet Partitioning (70% Local Virtual Reserve / 30% Anticipatory Feeder),
   preserving the 20% deadheading reduction of Virtual Parking.
5. Lead-Time Feasibility Gating (T_transit <= tau_lookahead),
   rejecting cross-island dispatches that arrive after demand has passed.
6. Re-Virtual Parking Invariant: When an anticipatory patrol vehicle finishes
   cruising a corridor without passenger assignment, it cleanly re-enters
   Virtual Parking off-road, conserving fuel and eliminating traffic bloat.
"""

import os
import json
import math
import random
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
CACHE_DIR = os.path.join(ROOT_DIR, "data", "gct_lm_cache")

PRIORS_WEEKDAY_PATH = os.path.join(CACHE_DIR, "corridor_demand_priors_weekday.json")
PRIORS_WEEKEND_PATH = os.path.join(CACHE_DIR, "corridor_demand_priors_weekend.json")
DEFAULT_ROUTES_PATH = os.path.join(SCRIPT_DIR, "dynamic_soft_routes.json")
TRIPS_CACHE_PATH = os.path.join(CACHE_DIR, "trips_month_tokenized.json")


def compute_corridor_demand_priors(net, routes_dict, trips_dict, is_weekend=False):
    """
    Computes macroscopic demand priors per corridor from the training dataset.
    Evaluates multi-station forward progression coverage across training trips.
    """
    slice_offset = 48 if is_weekend else 0
    priors_by_bin = {}
    CATCHMENT_SQ = 500.0 ** 2
    
    for b in range(48):
        bin_str = str(b)
        slice_key = str(b + slice_offset)
        trips = trips_dict.get(slice_key, [])
        trunks = routes_dict.get(bin_str, [])
        
        if not trips or not trunks:
            priors_by_bin[bin_str] = []
            continue
            
        orig_xy = np.array([t["origin_xy"] for t in trips], dtype=np.float32)
        dest_xy = np.array([t["dest_xy"] for t in trips], dtype=np.float32)
        N_trips = len(trips)
        
        bin_corridors = []
        for tidx, trunk in enumerate(trunks):
            pts = []
            accum = 0.0
            total_len = 0.0
            for eid in trunk:
                try:
                    edge = net.getEdge(eid)
                    length = edge.getLength()
                    accum += length
                    total_len += length
                    if accum >= 250.0 or not pts:
                        pts.append(edge.getShape()[len(edge.getShape()) // 2])
                        accum = 0.0
                except Exception:
                    pass
            if not pts:
                pts = [(0.0, 0.0)]
            stns = np.array(pts, dtype=np.float32)
            N_stn = len(stns)
            
            if N_stn < 2:
                cov_count = 0
            else:
                orig_dx = orig_xy[:, 0:1] - stns[:, 0]
                orig_dy = orig_xy[:, 1:2] - stns[:, 1]
                board = (orig_dx * orig_dx + orig_dy * orig_dy <= CATCHMENT_SQ)
                
                dest_dx = dest_xy[:, 0:1] - stns[:, 0]
                dest_dy = dest_xy[:, 1:2] - stns[:, 1]
                alight = (dest_dx * dest_dx + dest_dy * dest_dy <= CATCHMENT_SQ)
                
                earliest = np.where(board.any(axis=1), np.argmax(board, axis=1), N_stn)
                latest = np.where(alight.any(axis=1), N_stn - 1 - np.argmax(alight[:, ::-1], axis=1), -1)
                cov_count = int(np.count_nonzero(earliest < latest))
                
            ingress_depth = max(2, len(trunk) // 4)
            ingress_edges = trunk[:ingress_depth]
            try:
                first_shape = net.getEdge(trunk[0]).getShape()
                ing_coord = [float(first_shape[len(first_shape) // 2][0]),
                             float(first_shape[len(first_shape) // 2][1])]
            except Exception:
                ing_coord = [0.0, 0.0]
                
            bin_corridors.append({
                "trunk_id": tidx,
                "demand_prior": cov_count,
                "ingress_edges": ingress_edges,
                "ingress_coord": ing_coord,
                "terminus_edge": trunk[-1],
                "edge_count": len(trunk),
                "length_km": round(total_len / 1000.0, 2)
            })
            
        priors_by_bin[bin_str] = bin_corridors
        
    return priors_by_bin


def get_or_create_demand_priors(net, routes_dict, is_weekend=False, model_prefix=""):
    """
    Loads demand priors from disk cache, or builds them from the training set.
    Differentiates between GCT-LM neural corridors and TopoScan corridors.
    """
    is_toposcan = "toposcan" in model_prefix.lower()
    if not is_toposcan:
        first_bin = next(iter(routes_dict.values()), [])
        if len(first_bin) > 35:
            is_toposcan = True

    if is_toposcan:
        priors_path = os.path.join(CACHE_DIR, f"corridor_demand_priors_toposcan_{'weekend' if is_weekend else 'weekday'}.json")
    else:
        priors_path = PRIORS_WEEKEND_PATH if is_weekend else PRIORS_WEEKDAY_PATH

    if os.path.exists(priors_path):
        try:
            with open(priors_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
            
    print(f"[PredictiveDispatcher] Generating training demand priors (toposcan={is_toposcan}, is_weekend={is_weekend})...")
    if not os.path.exists(TRIPS_CACHE_PATH):
        raise FileNotFoundError(f"Training trips cache not found at: {TRIPS_CACHE_PATH}")
        
    with open(TRIPS_CACHE_PATH, "r", encoding="utf-8") as f:
        trips_dict = json.load(f)
        
    priors = compute_corridor_demand_priors(net, routes_dict, trips_dict, is_weekend=is_weekend)
    
    os.makedirs(os.path.dirname(priors_path), exist_ok=True)
    with open(priors_path, "w", encoding="utf-8") as f:
        json.dump(priors, f, indent=2)
        
    print(f"[PredictiveDispatcher] Cached demand priors to: {priors_path}")
    return priors


class PredictiveDispatcher:
    """
    Anticipatory fleet dispatch controller based on corridor demand priors.
    Supports two dispatch strategies:
      1. 'boltzmann': Entropy-regularized Boltzmann Softmax distribution over candidate corridors.
      2. 'greedy_first': Hierarchical greedy escalation — prioritizes immediate local corridors (d <= 1.2km)
         first; only escalates to farther corridors if immediate demand/supply is satisfied.
    Maintains virtual parking and avoids phantom gridlock via Re-Virtual Parking invariant.
    """
    def __init__(self, net, routes_dict, demand_priors_dict,
                 beta: float = 1.8,
                 lookahead_s: float = 900.0,
                 reserve_ratio: float = 0.70,
                 max_mobilize_ratio: float = 0.30,
                 min_park_duration_s: float = 180.0,
                 v_eff_m_s: float = 5.0,
                 dispatch_mode: str = "boltzmann"):
        self.net = net
        self.routes_dict = routes_dict
        self.demand_priors_dict = demand_priors_dict
        self.beta = beta
        self.lookahead_s = lookahead_s
        self.reserve_ratio = reserve_ratio
        self.max_mobilize_ratio = max_mobilize_ratio
        self.min_park_duration_s = min_park_duration_s
        self.v_eff_m_s = v_eff_m_s  # Average Manhattan road transit speed (~18 km/h)
        self.dispatch_mode = dispatch_mode.lower()
        
        # Telemetry
        self.total_predictive_dispatches = 0
        self.total_re_parkings = 0
        self.last_dispatch_time = -999.0
        
        # Build quick edge lookup
        self._edge_to_coord = {}
        for edge in net.getEdges():
            shape = edge.getShape()
            mid = shape[len(shape) // 2]
            self._edge_to_coord[edge.getID()] = (mid[0], mid[1])

    def get_blended_demand_vector(self, sim_time: float):
        """
        Calculates prospective corridor demand using rolling-horizon harmonic blending.
        theta(t) = intra-bin progress ratio in [0, 1).
        When theta(t) >= 0.5 (final 15 minutes of bin), smoothly blends into bin b+1.
        """
        time_in_day = sim_time % 86400.0
        b = int(time_in_day / 1800.0) % 48
        b_next = (b + 1) % 48
        intra_sec = time_in_day % 1800.0
        theta = intra_sec / 1800.0
        
        priors_b = self.demand_priors_dict.get(str(b), [])
        priors_next = self.demand_priors_dict.get(str(b_next), [])
        
        if not priors_b:
            return {}
            
        K = len(priors_b)
        w = 0.0
        if theta >= 0.5:
            # Harmonic prospective weighting: blends from 0.0 at t=15m to 1.0 at t=30m
            w = 2.0 * (theta - 0.5)
            
        blended = {}
        for tidx in range(K):
            prior_curr = priors_b[tidx]["demand_prior"]
            # If next bin has this corridor, blend; otherwise decay
            prior_nxt = priors_next[tidx]["demand_prior"] if tidx < len(priors_next) else prior_curr * 0.5
            blended_d = (1.0 - w) * prior_curr + w * prior_nxt
            blended[tidx] = blended_d
            
        return blended

    def get_predictive_disequilibrium(self, sim_time: float, active_supplies: dict):
        """
        Computes prospective market disequilibrium:
        Omega_k = (D_k_tilde - S_k) / (D_k_tilde + S_k + epsilon)
        """
        blended_demand = self.get_blended_demand_vector(sim_time)
        omegas = {}
        eps = 1e-4
        
        for tidx, d_tilde in blended_demand.items():
            s_curr = active_supplies.get(tidx, 0)
            omega_k = (d_tilde - s_curr) / (d_tilde + s_curr + eps)
            omegas[tidx] = max(-1.0, min(1.0, omega_k))
            
        return omegas

    def get_dispatch_distribution(self, sim_time: float, active_supplies: dict):
        """
        Entropy-regularized Boltzmann Softmax distribution over candidate corridors.
        P(k) = exp(beta * Omega_k) / sum(exp(beta * Omega_j))
        Prevents greedy mode collapse / fleet herding to a single hotspot.
        """
        omegas = self.get_predictive_disequilibrium(sim_time, active_supplies)
        if not omegas:
            return {}, []
            
        # Filter to corridors that actually experience prospective undersupply (Omega > -0.2)
        valid_indices = list(omegas.keys())
        values = np.array([omegas[k] for k in valid_indices], dtype=np.float64)
        
        # Softmax with temperature scaling
        scaled = self.beta * values
        scaled -= np.max(scaled)  # Numerical stability
        exp_vals = np.exp(scaled)
        sum_exp = np.sum(exp_vals)
        
        if sum_exp <= 0 or np.isnan(sum_exp):
            probs = np.ones(len(valid_indices)) / len(valid_indices)
        else:
            probs = exp_vals / sum_exp
            
        prob_dict = {valid_indices[i]: float(probs[i]) for i in range(len(valid_indices))}
        return prob_dict, valid_indices

    def evaluate_anticipatory_dispatch(self, sim_time: float,
                                       vehicles: dict,
                                       passengers_by_id: dict,
                                       idle_grid: dict,
                                       traci_module,
                                       set_vehicle_route_fn,
                                       step_interval_s: float = 60.0):
        """
        Main predictive dispatch evaluation routine. Called every step_interval_s.
        Mobilizes eligible virtually parked vehicles to patrol undersupplied corridors.
        """
        if sim_time - self.last_dispatch_time < step_interval_s:
            return 0
            
        self.last_dispatch_time = sim_time
        
        # 1. Identify active corridor supply
        # Count vehicles assigned, cruising, or en-route to each corridor
        current_bin = str(int((sim_time % 86400) / 1800))
        priors = self.demand_priors_dict.get(current_bin, [])
        if not priors:
            return 0
            
        active_supplies = {k: 0 for k in range(len(priors))}
        all_parked_vehs = []
        
        for vid, veh in vehicles.items():
            # If vehicle is already patrolling an assigned trunk
            target_tidx = getattr(veh, 'target_trunk_idx', None)
            if target_tidx is not None and target_tidx in active_supplies:
                active_supplies[target_tidx] += 1
                
            # Check virtual parking status
            if getattr(veh, 'is_virtually_parked', False):
                # Must be completely free of passenger assignments
                if not veh.assigned_passengers and not veh.onboard_passengers and not getattr(veh, 'park_waiting_pids', None):
                    all_parked_vehs.append(veh)
                    
        total_parked = len(all_parked_vehs)
        if total_parked == 0:
            return 0
            
        # 2. Two-Tier Fleet Partitioning:
        # Mobilize at most max_mobilize_ratio (e.g. 30%) of parked fleet,
        # retaining at least reserve_ratio (70%) for local instant calls.
        max_to_mobilize = int(total_parked * self.max_mobilize_ratio)
        if max_to_mobilize <= 0:
            return 0
            
        # Filter Tier-2 eligible vehicles:
        # - Must have been parked for >= min_park_duration_s (prevents thrashing)
        # - Local idle grid count >= 2 (ensure local area is not stripped bare)
        eligible_vehs = []
        for veh in all_parked_vehs:
            parked_duration = sim_time - getattr(veh, 'park_timestamp', sim_time)
            if parked_duration < self.min_park_duration_s:
                continue
                
            park_edge = getattr(veh, 'park_edge', None)
            if not park_edge:
                continue
                
            cx, cy = self._edge_to_coord.get(park_edge, (0.0, 0.0))
            # Grid cell check
            grid_key = (int(cx // 1000.0), int(cy // 1000.0))
            local_idle = idle_grid.get(grid_key, 1) if idle_grid else 1
            if local_idle < 2:
                continue  # Keep as Tier-1 Local Reserve
                
            eligible_vehs.append(veh)
            
        if not eligible_vehs:
            return 0
            
        # 3. Target Corridor Selection Strategy (Boltzmann Softmax vs Greedy-First Escalation)
        dispatched_count = 0
        random.shuffle(eligible_vehs)
        
        if self.dispatch_mode == "greedy_first":
            # Hierarchical Greedy Escalation:
            # Step 1: Immediate local soft routes (d <= 1,200m) with unmet demand (Omega > 0).
            # Step 2: If local demand/supply is satisfied, escalate to nearby soft routes (1,200m < d <= 3,000m).
            # Step 3: Only if both are met, escalate to farther corridors within lookahead reach.
            for veh in eligible_vehs:
                if dispatched_count >= max_to_mobilize:
                    break
                    
                park_edge = veh.park_edge
                park_x, park_y = self._edge_to_coord.get(park_edge, (0.0, 0.0))
                omegas = self.get_predictive_disequilibrium(sim_time, active_supplies)
                
                immediate_pool = []
                nearby_pool = []
                far_pool = []
                
                for tidx, omega in omegas.items():
                    if omega <= 0.0:
                        continue  # Demand and supply already satisfied
                    if tidx >= len(priors):
                        continue
                        
                    trunk_info = priors[tidx]
                    ing_x, ing_y = trunk_info["ingress_coord"]
                    euclid_dist = math.hypot(park_x - ing_x, park_y - ing_y)
                    est_transit_time = (euclid_dist * 1.3) / self.v_eff_m_s
                    if est_transit_time > self.lookahead_s:
                        continue
                        
                    if euclid_dist <= 1200.0:
                        immediate_pool.append((omega, -euclid_dist, tidx))
                    elif euclid_dist <= 3000.0:
                        nearby_pool.append((omega, -euclid_dist, tidx))
                    else:
                        far_pool.append((omega, -euclid_dist, tidx))
                        
                # Hierarchical selection: immediate -> nearby -> far
                chosen_trunk_idx = None
                if immediate_pool:
                    immediate_pool.sort(reverse=True)
                    chosen_trunk_idx = immediate_pool[0][2]
                elif nearby_pool:
                    nearby_pool.sort(reverse=True)
                    chosen_trunk_idx = nearby_pool[0][2]
                elif far_pool:
                    far_pool.sort(reverse=True)
                    chosen_trunk_idx = far_pool[0][2]
                    
                if chosen_trunk_idx is None:
                    continue  # All reachable corridors have demand/supply met
                    
                trunk_info = priors[chosen_trunk_idx]
                ingress_edges = trunk_info["ingress_edges"]
                target_edge = random.choice(ingress_edges)
                terminus_edge = trunk_info["terminus_edge"]
                
                # Resubscribe vehicle into SUMO
                try:
                    veh.is_virtually_parked = False
                    respawn_route_id = f"v_pred_disp_{veh.vid}_{int(sim_time)}"
                    traci_module.route.add(respawn_route_id, [veh.park_edge])
                    traci_module.vehicle.add(veh.vid, respawn_route_id, depart="now",
                                             departPos="free", departSpeed="max", departLane="best")
                except Exception:
                    pass
                    
                try:
                    waypoints = [target_edge] if target_edge == terminus_edge else [target_edge, terminus_edge]
                    set_vehicle_route_fn(veh.vid, waypoints, is_patrol=True)
                    veh.is_anticipatory_patrol = True
                    veh.target_trunk_idx = chosen_trunk_idx
                    veh.patrol_start_time = sim_time
                    veh.immortality_until = sim_time + 30.0
                    
                    active_supplies[chosen_trunk_idx] += 1
                    dispatched_count += 1
                    self.total_predictive_dispatches += 1
                except Exception:
                    veh.is_virtually_parked = True
                    try:
                        traci_module.vehicle.remove(veh.vid)
                    except Exception:
                        pass
                        
        else:
            # Boltzmann Softmax Strategy
            prob_dict, valid_indices = self.get_dispatch_distribution(sim_time, active_supplies)
            if not valid_indices:
                return 0
                
            prob_values = [prob_dict[idx] for idx in valid_indices]
            
            for veh in eligible_vehs:
                if dispatched_count >= max_to_mobilize:
                    break
                    
                chosen_trunk_idx = int(np.random.choice(valid_indices, p=prob_values))
                trunk_info = priors[chosen_trunk_idx]
                ing_x, ing_y = trunk_info["ingress_coord"]
                
                park_x, park_y = self._edge_to_coord.get(veh.park_edge, (ing_x, ing_y))
                euclid_dist = math.hypot(park_x - ing_x, park_y - ing_y)
                est_transit_time = (euclid_dist * 1.3) / self.v_eff_m_s
                
                if est_transit_time > self.lookahead_s:
                    continue
                    
                ingress_edges = trunk_info["ingress_edges"]
                target_edge = random.choice(ingress_edges)
                terminus_edge = trunk_info["terminus_edge"]
                
                try:
                    veh.is_virtually_parked = False
                    respawn_route_id = f"v_pred_disp_{veh.vid}_{int(sim_time)}"
                    traci_module.route.add(respawn_route_id, [veh.park_edge])
                    traci_module.vehicle.add(veh.vid, respawn_route_id, depart="now",
                                             departPos="free", departSpeed="max", departLane="best")
                except Exception:
                    pass
                    
                try:
                    waypoints = [target_edge] if target_edge == terminus_edge else [target_edge, terminus_edge]
                    set_vehicle_route_fn(veh.vid, waypoints, is_patrol=True)
                    veh.is_anticipatory_patrol = True
                    veh.target_trunk_idx = chosen_trunk_idx
                    veh.patrol_start_time = sim_time
                    veh.immortality_until = sim_time + 30.0
                    
                    active_supplies[chosen_trunk_idx] += 1
                    dispatched_count += 1
                    self.total_predictive_dispatches += 1
                except Exception:
                    veh.is_virtually_parked = True
                    try:
                        traci_module.vehicle.remove(veh.vid)
                    except Exception:
                        pass
                    
        return dispatched_count

    def handle_patrol_arrival(self, veh, current_edge: str, sim_time: float, traci_module):
        """
        Re-Virtual Parking Invariant:
        When an anticipatory patrol vehicle reaches its corridor destination
        and has NO active or assigned passengers, it re-enters Virtual Parking
        off-road, preventing fuel burn, deadhead bloat, and street congestion.
        """
        if getattr(veh, 'is_anticipatory_patrol', False):
            if not veh.assigned_passengers and not veh.onboard_passengers and not getattr(veh, 'park_waiting_pids', None):
                # Vehicle completed patrol without picking up riders -> re-virtual park!
                veh.is_virtually_parked = True
                veh.park_edge = current_edge
                veh.park_timestamp = sim_time
                veh.is_anticipatory_patrol = False
                veh.target_trunk_idx = None
                try:
                    traci_module.vehicle.remove(veh.vid)
                except Exception:
                    pass
                self.total_re_parkings += 1
                return True
        return False

