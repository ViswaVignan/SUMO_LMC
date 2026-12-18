"""
Unit tests for Phase 1C-1:
  - Harmonized February trip extractor (1 trip = 1 request, polygon boundary, chronological)
  - Harmonized state initializer helpers (L_MAX_CAP=500m, midnight t_req, Dijkstra, A*, .jsonl streaming)
  - BoundedRouteCache LRU eviction & passenger heavy-field eviction
  - StreamingPassengerLoader (.jsonl O(1) buffering & legacy .json compatibility)
  - CorridorEquilibriumController (Rule A, Rule B saturation, Rule B+C asymmetric donor/deficit,
    zero herding, donor floor, 600s reachability gate, and bin-boundary lookahead)
  - TransferExecutionStateMachine & TransferTelemetry (full 2-vehicle lifecycle & Leg-2 stranded path)
"""

import csv
import os
import py_compile
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
H2H_TOOLS_DIR = os.path.join(PROJECT_ROOT, "experiments", "eval_24hr_head_to_head", "tools")
EXP_TOOLS_DIR = os.path.join(PROJECT_ROOT, "experiments", "tools")
for p in (SRC_DIR, H2H_TOOLS_DIR, EXP_TOOLS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import extract_24hr_trips_feb as ext_feb
import initialize_24hr_state as init_state
from sumo_lmc.equilibrium_balancer import (
    BoundedRouteCache,
    CorridorEquilibriumController,
    StreamingPassengerLoader,
    TransferExecutionStateMachine,
    TransferTelemetry,
    evict_passenger_heavy_fields,
)

PHASE1C_PART1_FILES = [
    os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tools/extract_24hr_trips_feb.py"),
    os.path.join(PROJECT_ROOT, "experiments/tools/extract_100pct_trips_feb.py"),
    os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tools/initialize_24hr_state.py"),
    os.path.join(PROJECT_ROOT, "experiments/tools/initialize_100pct_state.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/equilibrium_balancer.py"),
    os.path.abspath(__file__),
]


class TestPhase1CPart1(unittest.TestCase):
    def test_py_compile_phase1c_part1_files(self):
        for fpath in PHASE1C_PART1_FILES:
            self.assertTrue(os.path.exists(fpath), f"Missing file: {fpath}")
            py_compile.compile(fpath, doraise=True)

    def test_extractor_no_group_expansion_and_polygon_filter(self):
        boundary_json = os.path.join(PROJECT_ROOT, "configs", "manhattan_boundary.json")
        # Create synthetic CSV with:
        #   - 2 valid Manhattan rows on 2016-02-09 (one has passenger_count=4!) out of chronological order
        #   - 1 Brooklyn row on 2016-02-09 (must be filtered out)
        #   - 1 NJ row on 2016-02-09 (must be filtered out)
        #   - 1 Manhattan row on 2016-02-10 (wrong date, must be filtered out)
        #   - 1 Manhattan row on 2016-02-09 with passenger_count=0 (must be filtered out)
        rows = [
            ["2016-02-09 18:15:00", "4", "-73.9855", "40.7580", "-73.9754", "40.7870"],  # Times Sq -> UWS (4 pax = 1 req!)
            ["2016-02-09 08:05:00", "1", "-74.0090", "40.7074", "-73.9855", "40.7580"],  # Wall St -> Times Sq
            ["2016-02-09 09:00:00", "2", "-73.9857", "40.6928", "-73.9855", "40.7580"],  # Downtown Brooklyn -> Times Sq
            ["2016-02-09 10:00:00", "1", "-74.0324", "40.7440", "-73.9855", "40.7580"],  # Hoboken NJ -> Times Sq
            ["2016-02-10 12:00:00", "1", "-73.9855", "40.7580", "-74.0090", "40.7074"],  # Wrong date
            ["2016-02-09 11:00:00", "0", "-73.9855", "40.7580", "-74.0090", "40.7074"],  # Invalid pax_count=0
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_in = os.path.join(tmpdir, "raw.csv")
            with open(csv_in, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow([
                    "tpep_pickup_datetime", "passenger_count",
                    "pickup_longitude", "pickup_latitude",
                    "dropoff_longitude", "dropoff_latitude",
                ])
                w.writerows(rows)

            out_100 = os.path.join(tmpdir, "out100")
            files_100 = ext_feb.extract_days_from_csv(
                input_csv=csv_in,
                date_specs=[("tuesday", "2016-02-09")],
                boundary_json=boundary_json,
                output_dir=out_100,
                sample_rate=1.0,
                seed=42,
            )
            with open(files_100["tuesday"], "r", encoding="utf-8") as rf:
                extracted = list(csv.DictReader(rf))

            # Strictly 2 requests (NO 4x duplication for passenger_count=4!), sorted chronologically
            self.assertEqual(len(extracted), 2)
            self.assertEqual(extracted[0]["tpep_pickup_datetime"], "2016-02-09 08:05:00")
            self.assertEqual(extracted[1]["tpep_pickup_datetime"], "2016-02-09 18:15:00")
            self.assertEqual(extracted[1]["passenger_count"], "4")
            self.assertEqual(extracted[0]["request_id"], "0")
            self.assertEqual(extracted[1]["request_id"], "1")

            # Also verify 50% stratified sample preserves valid chronological rows
            out_50 = os.path.join(tmpdir, "out50")
            files_50 = ext_feb.extract_days_from_csv(
                input_csv=csv_in,
                date_specs=[("tuesday", "2016-02-09")],
                boundary_json=boundary_json,
                output_dir=out_50,
                sample_rate=0.5,
                seed=42,
            )
            self.assertTrue(os.path.exists(files_50["tuesday"]))

    def test_initializer_helpers_and_jsonl_streaming(self):
        self.assertEqual(init_state.L_MAX_CAP, 500.0)
        self.assertAlmostEqual(init_state.BETA_DECAY, 1.71, places=5)
        self.assertAlmostEqual(init_state.compute_t_req_from_midnight("2016-02-09 08:30:15"), 30615.0, places=5)

        # Synthetic 4-node graph: n0 ->(100)-> n1 ->(150)-> n2 ->(300)-> n3
        coords = {"n0": (0.0, 0.0), "n1": (100.0, 0.0), "n2": (250.0, 0.0), "n3": (550.0, 0.0)}
        adj = {
            "n0": [("n1", 100.0)],
            "n1": [("n2", 150.0)],
            "n2": [("n3", 300.0)],
            "n3": [],
        }
        scc = {"n0", "n1", "n2", "n3"}
        cache = {}
        stops = init_state.dijkstra_radius("n0", 260.0, adj, scc, max_nodes=10, cache=cache)
        self.assertEqual(stops["n0"], 0.0)  # includes src itself!
        self.assertEqual(stops["n1"], 100.0)
        self.assertEqual(stops["n2"], 250.0)
        self.assertNotIn("n3", stops)

        self.assertAlmostEqual(init_state.astar_distance("n0", "n3", adj, coords), 550.0, places=4)

        # JSONL & JSON streaming round-trip (intentionally passed unsorted to test sorting)
        sim_params = init_state.SIM_PARAMS
        vehicles = [{"id": "v0", "capacity": 4}]
        passengers = [
            {"id": "p2", "t_req": 90.0},
            {"id": "p0", "t_req": 10.0},
            {"id": "p1", "t_req": 45.0},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            p_jsonl = os.path.join(tmpdir, "state.jsonl")
            p_json = os.path.join(tmpdir, "state.json")
            init_state.write_state_jsonl(p_jsonl, sim_params, vehicles, passengers, seed=7)
            init_state.write_state_json(p_json, sim_params, vehicles, passengers)

            for path_use, expected_stream in ((p_jsonl, True), (p_json, False)):
                with StreamingPassengerLoader(path_use) as loader:
                    self.assertEqual(loader.is_streaming, expected_stream)
                    self.assertEqual(loader.total_passengers, 3)
                    self.assertEqual(len(loader.vehicles), 1)
                    b1 = loader.pop_arrivals_up_to(50.0)
                    self.assertEqual([p["id"] for p in b1], ["p0", "p1"])
                    self.assertTrue(loader.has_more())
                    b2 = loader.pop_arrivals_up_to(100.0)
                    self.assertEqual([p["id"] for p in b2], ["p2"])
                    self.assertFalse(loader.has_more())

    def test_bounded_lru_cache_and_passenger_eviction(self):
        rc = BoundedRouteCache(max_size=50)
        for i in range(50):
            rc[("a", f"n{i}")] = ([f"e{i}"], float(i), float(i))
        # Touch n0 so it becomes most recently used and n1 becomes LRU!
        _ = rc[("a", "n0")]
        for i in range(50, 100):
            rc[("a", f"n{i}")] = ([f"e{i}"], float(i), float(i))

        self.assertEqual(len(rc), 50)
        self.assertEqual(rc.stats()["evictions"], 50)
        self.assertNotIn(("a", "n1"), rc)
        self.assertIn(("a", "n99"), rc)

        p_raw = {
            "id": "p42",
            "t_req": 120.0,
            "S_p_pickup": ["n1", "n2"],
            "S_p_dropoff": ["n3", "n4"],
            "pickup_walk_dists": {"n1": 10.0},
            "dropoff_walk_dists": {"n3": 20.0},
            "_final_S_p_dropoff": ["n9"],
            "_final_dropoff_walk_dists": {"n9": 15.0},
        }
        reduced_cache = {"p42": {"stops": [1, 2, 3]}, "p99": {"stops": [4]}}
        evict_passenger_heavy_fields(p_raw, reduced_cache, "p42")
        self.assertEqual(p_raw, {"id": "p42", "t_req": 120.0})
        self.assertNotIn("p42", reduced_cache)
        self.assertIn("p99", reduced_cache)

    def test_equilibrium_controller_rules_a_b_c_and_bin_lookahead(self):
        edge_midpoints = {
            "e_k0": (0.0, 0.0),
            "e_k1": (500.0, 0.0),
            "e_k2": (1000.0, 0.0),
            "e_far": (20000.0, 0.0),  # > 600s ingress reachability gate
        }
        demand_index_data = {
            "bins": {
                "0": {
                    "bin_id": 0,
                    "raw_bin_trips": 100,
                    "raw_next_bin_trips": 200,
                    "corridors": [
                        {"trunk_id": 0, "normalized_share": 0.2, "next_bin_aligned_share": 0.5},
                        {"trunk_id": 1, "normalized_share": 0.8, "next_bin_aligned_share": 0.5},
                    ],
                }
            }
        }
        ctrl = CorridorEquilibriumController(
            demand_index_data=demand_index_data,
            edge_midpoints=edge_midpoints,
            kappa=0.35,
            theta_under=0.15,
            theta_donor=0.15,
            lookahead_start_s=900.0,
            max_ingress_time_s=600.0,
            default_speed_mps=8.33,
            min_park_duration_s=60.0,
            max_dispatches_per_step_ratio=0.50,
        )

        # 1. Bin-boundary lookahead check: at t=600 alpha=0 -> k=0 share 0.2*100 = 20; at t=1710 alpha=0.9 -> smooth shift
        d_early = ctrl.get_blended_demand_index(sim_time=600.0, num_trunks=2, fleet_scale_ref=100.0)
        d_late = ctrl.get_blended_demand_index(sim_time=1710.0, num_trunks=2, fleet_scale_ref=100.0)
        self.assertAlmostEqual(d_early[0], 20.0, places=3)
        # alpha=0.9, vol_ratio=2.0 -> 0.1*0.2 + 0.9*(0.5*2.0) = 0.92 -> * 100 = 92.0
        self.assertAlmostEqual(d_late[0], 92.0, places=3)

        # 2. Rule A: Zero movement when no corridor is undersupplied (all Omega <= 0.15)
        dispatches_a = ctrl.plan_rebalancing_dispatches(
            sim_time=100.0,
            omega_by_trunk={0: -0.6, 1: 0.05, 2: -0.2},
            eff_demand_by_trunk={0: 2.0, 1: 5.0, 2: 4.0},
            eff_supply_by_trunk={0: 8.0, 1: 4.5, 2: 6.0},
            donor_candidates=[{"vid": "v0", "xy": (0.0, 0.0), "park_duration_s": 120.0, "current_trunk": 0}],
            trunk_target_edges={0: "e_k0", 1: "e_k1", 2: "e_k2"},
            total_fleet_size=20,
        )
        self.assertEqual(dispatches_a, [])

        # 3. Rule B (Citywide saturation): All corridors busy/undersupplied -> 0 dispatches (never steal!)
        dispatches_sat = ctrl.plan_rebalancing_dispatches(
            sim_time=100.0,
            omega_by_trunk={0: 0.25, 1: 0.80, 2: 0.60},
            eff_demand_by_trunk={0: 5.0, 1: 9.0, 2: 8.0},
            eff_supply_by_trunk={0: 3.0, 1: 1.0, 2: 2.0},
            donor_candidates=[{"vid": "v0", "xy": (0.0, 0.0), "park_duration_s": 120.0, "current_trunk": 0}],
            trunk_target_edges={0: "e_k0", 1: "e_k1", 2: "e_k2"},
            total_fleet_size=20,
        )
        self.assertEqual(dispatches_sat, [])

        # 4. Rule B + C: Asymmetric donor->deficit, zero herding, donor floor Omega_j <= 0, and 600s gate!
        # Corridor 0 has D=1.0, S=10.0 (Omega=-0.818) with 8 donors -> max donors it can give without D > S is 9,
        # actually let's give Corridor 0 D=4.0, S=7.0 (Omega=-0.273) so it can donate at most 3 before Omega=0!
        # Put Deficits on Corridor 1 (D=4, S=0), Corridor 2 (D=3, S=0), Corridor 3 (far away > 600s, D=10, S=0).
        eff_d = {0: 4.0, 1: 4.0, 2: 3.0, 3: 10.0}
        eff_s = {0: 7.0, 1: 0.0, 2: 0.0, 3: 0.0}
        om = {k: (eff_d[k] - eff_s[k]) / (eff_d[k] + eff_s[k] + 1e-6) for k in eff_d}
        donors = [
            {"vid": f"v{i}", "xy": (100.0, 0.0), "park_duration_s": 120.0, "current_trunk": 0}
            for i in range(6)
        ]
        dispatches_bc = ctrl.plan_rebalancing_dispatches(
            sim_time=100.0,
            omega_by_trunk=om,
            eff_demand_by_trunk=eff_d,
            eff_supply_by_trunk=eff_s,
            donor_candidates=donors,
            trunk_target_edges={0: "e_k0", 1: "e_k1", 2: "e_k2", 3: "e_far"},
            total_fleet_size=20,
        )
        targets = [d["target_trunk"] for d in dispatches_bc]
        # Far Corridor 3 must be rejected by 600s reachability gate!
        self.assertNotIn(3, targets)
        # Donors must spread across BOTH Corridor 1 and Corridor 2 (no herding!)
        self.assertIn(1, targets)
        self.assertIn(2, targets)
        # Corridor 0 started at S=7, D=4 -> can donate at most 3 vehicles without going into deficit!
        self.assertLessEqual(len(dispatches_bc), 3)
        self.assertTrue(all("donor_trunk" in d for d in dispatches_bc))

        # 5. Diurnal intensity scaling: 3 AM night bin (100 trips) scales historical weight
        # to 0.05x vs evening peak bin (2000 trips) -> prevents phantom night rebalancing.
        ctrl_diurnal = CorridorEquilibriumController(
            demand_index_data={
                "bins": {
                    "6": {
                        "bin_id": 6, "raw_bin_trips": 100, "raw_next_bin_trips": 100,
                        "corridors": [{"trunk_id": 0, "normalized_share": 0.5, "next_bin_aligned_share": 0.5}],
                    },
                    "36": {
                        "bin_id": 36, "raw_bin_trips": 2000, "raw_next_bin_trips": 2000,
                        "corridors": [{"trunk_id": 0, "normalized_share": 0.5, "next_bin_aligned_share": 0.5}],
                    },
                }
            },
            edge_midpoints=edge_midpoints,
        )
        self.assertAlmostEqual(ctrl_diurnal.get_diurnal_intensity(6 * 1800.0 + 10.0), 0.05, places=6)
        self.assertAlmostEqual(ctrl_diurnal.get_diurnal_intensity(36 * 1800.0 + 10.0), 1.0, places=6)
        d_night = ctrl_diurnal.get_blended_demand_index(6 * 1800.0 + 10.0, num_trunks=1, fleet_scale_ref=200.0)
        d_peak = ctrl_diurnal.get_blended_demand_index(36 * 1800.0 + 10.0, num_trunks=1, fleet_scale_ref=200.0)
        self.assertAlmostEqual(d_night[0], 5.0, places=4)
        self.assertAlmostEqual(d_peak[0], 100.0, places=4)

    def test_transfer_execution_state_machine_full_lifecycle_and_stranded(self):
        telem = TransferTelemetry()
        sm = TransferExecutionStateMachine(telemetry=telem)

        # Happy path: 2-vehicle transfer completion
        p_raw = {
            "id": "p_xfer_1",
            "origin_node": "orig_n",
            "dest_node": "final_dest_n",
            "origin_xy": [0.0, 0.0],
            "dest_xy": [2000.0, 2000.0],
            "S_p_pickup": ["orig_n"],
            "S_p_dropoff": ["final_dest_n", "final_alt_n"],
            "pickup_walk_dists": {"orig_n": 0.0},
            "dropoff_walk_dists": {"final_dest_n": 0.0, "final_alt_n": 120.0},
        }
        plan = {
            "hop1_trunk": 0,
            "hop2_trunk": 1,
            "transfer_egress_edge": "e_xfer_out",
            "transfer_access_edge": "e_xfer_in",
            "walk_distance_m": 124.0,
            "walk_time_s": 100.0,
        }
        sm.initialize_leg1(
            p_raw=p_raw,
            transfer_plan=plan,
            transfer_egress_node="xfer_out_n",
            transfer_access_node="xfer_in_n",
            transfer_egress_xy=(1000.0, 0.0),
            transfer_access_xy=(1000.0, 124.0),
            origin_bin="8",
        )
        self.assertEqual(p_raw["transfer_stage"], "waiting_leg1")
        self.assertEqual(p_raw["S_p_dropoff"], ["xfer_out_n"])  # Vehicle A drops at hub, NOT final dest!

        sm.on_leg1_boarded(p_raw, sim_time=100.0)
        self.assertEqual(p_raw["transfer_stage"], "onboard_leg1")

        sm.on_leg1_deboarded(p_raw, sim_time=250.0)
        self.assertEqual(p_raw["transfer_stage"], "walking_transfer")
        self.assertEqual(p_raw["S_p_dropoff"], ["final_dest_n", "final_alt_n"])  # final dest restored!
        self.assertEqual(p_raw["S_p_pickup"], ["xfer_in_n"])  # Leg 2 boards at hub access!
        self.assertFalse(sm.check_walking_ready(p_raw, sim_time=300.0))  # needs 350.0s
        self.assertTrue(sm.check_walking_ready(p_raw, sim_time=350.0))
        self.assertEqual(p_raw["transfer_stage"], "waiting_leg2")
        self.assertEqual(p_raw["leg2_priority_weight"], 3.0)

        sm.on_leg2_boarded(p_raw, sim_time=395.0)
        self.assertEqual(p_raw["transfer_stage"], "onboard_leg2")
        sm.on_leg2_deboarded(p_raw, sim_time=600.0)
        self.assertEqual(p_raw["transfer_stage"], "walking_to_dropoff")

        # Stranded Leg-2 case
        p2_raw = {
            "id": "p_xfer_2",
            "dest_node": "fd2",
            "dest_xy": [0.0, 0.0],
            "S_p_dropoff": ["fd2"],
            "dropoff_walk_dists": {"fd2": 0.0},
        }
        sm.initialize_leg1(p2_raw, plan, "xo", "xi", (0.0, 0.0), (10.0, 0.0), "8")
        sm.on_leg1_boarded(p2_raw, 100.0)
        sm.on_leg1_deboarded(p2_raw, 200.0)
        sm.check_walking_ready(p2_raw, 300.0)
        sm.on_leg2_stranded(p2_raw, 900.0)
        self.assertEqual(p2_raw["transfer_stage"], "stranded_leg2")

        summary = telem.summary()
        self.assertEqual(summary["transfer_planned"], 2)
        self.assertEqual(summary["transfer_leg1_done"], 2)
        self.assertEqual(summary["transfer_completed_2hop"], 1)
        self.assertEqual(summary["transfer_leg2_stranded"], 1)
        self.assertAlmostEqual(summary["transfer_completion_rate_pct"], 50.0, places=2)
        self.assertAlmostEqual(summary["mean_transfer_walk_m"], 124.0, places=2)
        self.assertAlmostEqual(summary["mean_transfer_wait_s"], 45.0, places=2)

    def test_transfer_onboard_leg2_stranded_and_revert_unboarded_leg1(self):
        telem = TransferTelemetry()
        sm = TransferExecutionStateMachine(telemetry=telem)
        plan = {
            "hop1_trunk": 0,
            "hop2_trunk": 1,
            "transfer_walk_time_s": 10.0,
            "transfer_walk_distance_m": 12.0,
        }

        # Evacuated onboard_leg2 rider must be recorded as transfer_leg2_stranded
        p_onb = {
            "id": "p_onb_l2",
            "dest_node": "fd",
            "dest_xy": [100.0, 200.0],
            "S_p_dropoff": ["fd"],
            "dropoff_walk_dists": {"fd": 0.0},
        }
        sm.initialize_leg1(p_onb, plan, "xo", "xi", (0.0, 0.0), (10.0, 0.0), "8")
        sm.on_leg1_boarded(p_onb, 100.0)
        sm.on_leg1_deboarded(p_onb, 150.0)
        sm.check_walking_ready(p_onb, 165.0)
        sm.on_leg2_boarded(p_onb, 200.0)
        self.assertEqual(p_onb["transfer_stage"], "onboard_leg2")
        sm.on_leg2_stranded(p_onb, 6000.0)
        self.assertEqual(p_onb["transfer_stage"], "stranded_leg2")
        self.assertEqual(telem.transfer_leg2_stranded, 1)

        # Unboarded waiting_leg1 revert restores final dest and decrements transfer_planned
        p_rev = {
            "id": "p_rev",
            "dest_node": "orig_final_n",
            "dest_xy": [500.0, 600.0],
            "S_p_dropoff": ["orig_final_n"],
            "dropoff_walk_dists": {"orig_final_n": 15.0},
        }
        sm.initialize_leg1(p_rev, plan, "xo", "xi", (0.0, 0.0), (10.0, 0.0), "8")
        self.assertEqual(telem.transfer_planned, 2)
        self.assertEqual(p_rev["S_p_dropoff"], ["xo"])
        self.assertTrue(sm.revert_unboarded_leg1(p_rev))
        self.assertEqual(p_rev["transfer_stage"], "none")
        self.assertEqual(p_rev["routing_mode"], "fallback")
        self.assertEqual(p_rev["dest_node"], "orig_final_n")
        self.assertEqual(p_rev["S_p_dropoff"], ["orig_final_n"])
        self.assertNotIn("transfer_plan", p_rev)
        self.assertEqual(telem.transfer_planned, 1)


if __name__ == "__main__":
    unittest.main()
