"""
Phase 1C-2 Integration & Static Audit Tests for run_ridesharing_24hr_engine.py.

Mocks sumolib and libsumo so engine data structures, static per-edge routes,
two-vehicle Layer-2 transfer lifecycles, curb dwell virtual parking, bounded
cache / heavy-field eviction, and TimeBinMetricsTracker + summary exports run
cleanly without requiring SUMO binaries on the local dev machine.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import py_compile
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock


REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE_PATH = REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "tools" / "run_ridesharing_24hr_engine.py"


def _load_engine_with_mocks(tmpdir: str):
    """Import run_ridesharing_24hr_engine.py cleanly under mocked sumolib/libsumo."""
    saved_modules = {k: sys.modules.get(k) for k in ("sumolib", "libsumo", "sumolib.net", "test_engine_mod")}
    saved_argv = list(sys.argv)

    mock_libsumo = types.ModuleType("libsumo")
    mock_libsumo.route = MagicMock()
    mock_libsumo.vehicle = MagicMock()
    mock_libsumo.simulation = MagicMock()
    mock_libsumo.edge = MagicMock()
    mock_libsumo.person = MagicMock()
    mock_libsumo.start = MagicMock()
    mock_libsumo.close = MagicMock()
    mock_libsumo.simulationStep = MagicMock()
    mock_libsumo.TraCIException = Exception

    mock_sumolib = types.ModuleType("sumolib")
    mock_sumolib_net = types.ModuleType("sumolib.net")
    mock_sumolib_net.readNet = MagicMock()
    mock_sumolib.net = mock_sumolib_net

    sys.modules["sumolib"] = mock_sumolib
    sys.modules["sumolib.net"] = mock_sumolib_net
    sys.modules["libsumo"] = mock_libsumo
    sys.argv = [
        str(ENGINE_PATH),
        "--results-dir", tmpdir,
        "--soft-routes-file", "none",
        "--model-prefix", "test_engine",
        "--day", "2016-02-01",
    ]

    try:
        spec = importlib.util.spec_from_file_location("test_engine_mod", str(ENGINE_PATH))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["test_engine_mod"] = mod
        spec.loader.exec_module(mod)
        return mod, mock_libsumo
    finally:
        sys.argv = saved_argv
        for name, orig in saved_modules.items():
            if orig is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = orig


class TestPhase1CPart2EngineIntegration(unittest.TestCase):
    def test_py_compile_engine(self):
        py_compile.compile(str(ENGINE_PATH), doraise=True)
        py_compile.compile(str(Path(__file__)), doraise=True)

    def test_static_audit_zero_leaks_and_required_features(self):
        text = ENGINE_PATH.read_text(encoding="utf-8")

        for forbidden in (
            "v_respawn_",
            "v_resume_",
            "PredictiveDispatcher",
            "ALLOWED_IDLE",
            "transfer_1hop_completed",
        ):
            self.assertNotIn(forbidden, text, f"Forbidden stale identifier found: {forbidden}")

        load_state_calls = [
            m.start() for m in re.finditer(r"(?<!def )load_state\(", text)
        ]
        self.assertEqual(load_state_calls, [], "Engine must stream via StreamingPassengerLoader, not call load_state()")

        for required in (
            "def ensure_static_edge_route(",
            "BoundedRouteCache(max_size=50_000)",
            "evict_passenger_heavy_fields",
            "StreamingPassengerLoader",
            "TransferOverlayRouter",
            "TransferExecutionStateMachine",
            "CorridorEquilibriumController",
            "--seed",
            "--dwell-time-s",
            "--disable-transfers",
            "--disable-rebalancing",
            "--demand-index-file",
            "--net-xml",
            "--lscc-edges",
            "sim_time: Optional[float] = None",
            "float(traci.simulation.getTime()) - HEATUP_SEC",
            '"--threads", "1"',
        ):
            self.assertIn(required, text, f"Missing required Phase 1C-2 feature: {required}")

        for header in (
            "transfer_2hop_completed",
            "total_vkt_km",
            "empty_vkt_km",
            "empty_vkt_pct",
            "pax_km",
            "veh_km_per_pax_km",
            "p95_in_veh_time_s",
            "mean_detour_ratio",
            "p95_detour_ratio",
            "transfer_leg1_done",
            "transfer_completed_2hop",
            "transfer_leg2_stranded",
            "mean_transfer_walk_m",
            "mean_transfer_wait_s",
            "mean_step_compute_ms",
            "teleports_in_bin",
            "slot_cost",
        ):
            self.assertIn(f'"{header}"', text, f"Missing TimeBinMetricsTracker header: {header}")

    def test_mocked_engine_runtime_transfers_dwell_static_routes_and_metrics(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            eng, mock_traci = _load_engine_with_mocks(tmpdir)
            eng.RESULTS_DIR = tmpdir
            eng.SUMMARY_MD_FILE = os.path.join(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.md")

            # Reset module state cleanly for deterministic testing
            eng._registered_edge_routes.clear()
            eng._logical_transfer_walkers.clear()
            eng._logical_walkers_to_pickup.clear()
            eng._logical_walkers_from_dropoff.clear()
            eng._reduced_choices_cache.clear()
            eng._transfer_telemetry = eng.TransferTelemetry()
            eng._transfer_sm = eng.TransferExecutionStateMachine(eng._transfer_telemetry)
            orig_dwell = eng.DWELL_TIME_S

            try:
                # 1. Static edge route reuse (prevents TraCI C++ route-table leaks)
                mock_traci.route.add.reset_mock()
                r1 = eng.ensure_static_edge_route("e1")
                r2 = eng.ensure_static_edge_route("e1")
                self.assertEqual(r1, "r_edge_e1")
                self.assertEqual(r2, "r_edge_e1")
                mock_traci.route.add.assert_called_once_with("r_edge_e1", ["e1"])

                # 2. Full 2-vehicle Layer-2 transfer lifecycle
                eng.DWELL_TIME_S = 0.0
                pid = "pax_xfer_1"
                raw = {
                    "id": pid,
                    "t_req": 100.0,
                    "T_ideal": 120.0,
                    "W_max": 600.0,
                    "dest_node": "n_d2",
                    "dest_xy": [100.0, 200.0],
                    "routing_mode": "transfer_2hop",
                    "pickup_walk_dists": {"n_p1": 35.0, "n_x2": 0.0},
                    "dropoff_walk_dists": {"n_d2": 45.0},
                    "S_p_pickup": ["n_p1"],
                    "S_p_dropoff": ["n_d2"],
                }
                plan = {
                    "hop1_trunk": 0,
                    "hop2_trunk": 1,
                    "leg1_pickup_node": "n_p1",
                    "leg1_dropoff_node": "n_x1",
                    "leg2_pickup_node": "n_x2",
                    "leg2_dropoff_node": "n_d2",
                    "transfer_walk_time_s": 20.0,
                    "transfer_walk_distance_m": 24.8,
                }
                eng._transfer_sm.initialize_leg1(
                    p_raw=raw,
                    transfer_plan=plan,
                    transfer_egress_node="n_x1",
                    transfer_access_node="n_x2",
                    transfer_egress_xy=(10.0, 20.0),
                    transfer_access_xy=(30.0, 20.0),
                    origin_bin="00:00-00:30",
                )
                eng._reduced_choices_cache[pid] = {"0": [{"choice": 1}]}

                p_xfer = eng.Passenger(
                    raw=raw,
                    assigned=True,
                    pickup_edge="e_p1",
                    dropoff_edge="e_x1",
                    pickup_node="n_p1",
                    dropoff_node="n_x1",
                    assigned_vehicle="veh_A",
                    logical_state="waiting_at_pickup",
                    pickup_ready_time=100.0,
                )
                veh_a = eng.VehicleState(
                    vid="veh_A", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    assigned_passengers=[pid],
                )
                veh_b = eng.VehicleState(
                    vid="veh_B", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                )
                vehicles = {"veh_A": veh_a, "veh_B": veh_b}
                passengers_by_id = {pid: p_xfer}

                # Leg 1 pickup on veh_A at t=110s
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_p1" if vid == "veh_A" else "e_other"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_p1", "e_x1"] if vid == "veh_A" else ["e_other"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 0
                boarded, dropped = eng.detect_pickups_and_dropoffs(
                    vehicles, passengers_by_id, sim_time=110.0, net=None, live_vids_set={"veh_A", "veh_B"}
                )
                self.assertEqual(boarded, [pid])
                self.assertEqual(dropped, [])
                self.assertEqual(p_xfer.raw["transfer_stage"], "onboard_leg1")
                self.assertEqual(p_xfer.t_boarded, 110.0)
                self.assertEqual(p_xfer.t_boarded_current_leg, 110.0)

                # Leg 1 deboard at transfer hub e_x1 at t=150s -> NOT completed
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_x1" if vid == "veh_A" else "e_other"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_p1", "e_x1"] if vid == "veh_A" else ["e_other"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 1
                boarded, dropped = eng.detect_pickups_and_dropoffs(
                    vehicles, passengers_by_id, sim_time=150.0, net=None, live_vids_set={"veh_A", "veh_B"}
                )
                self.assertEqual(dropped, [])
                self.assertFalse(p_xfer.completed)
                self.assertEqual(p_xfer.logical_state, "walking_transfer")
                self.assertEqual(p_xfer.leg1_ivtt_s, 40.0)
                self.assertNotIn(pid, eng._reduced_choices_cache)
                self.assertEqual(veh_a.leg1_dropped_count, 1)

                # Advance logical passengers past transfer walk (150 + 20 = 170s)
                arrivals, done_walks = eng.update_logical_passengers(passengers_by_id, sim_time=170.0)
                self.assertEqual(arrivals, 1)
                self.assertEqual(done_walks, [])
                self.assertEqual(p_xfer.logical_state, "waiting_leg2")
                self.assertEqual(p_xfer.raw["transfer_stage"], "waiting_leg2")
                self.assertEqual(p_xfer.wait_remaining, 600.0)

                # Assign Leg 2 to veh_B and pick up at t=180s
                p_xfer.assigned = True
                p_xfer.assigned_vehicle = "veh_B"
                p_xfer.pickup_edge = "e_x2"
                p_xfer.dropoff_edge = "e_d2"
                p_xfer.pickup_node = "n_x2"
                p_xfer.dropoff_node = "n_d2"
                veh_b.assigned_passengers.append(pid)

                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_x2" if vid == "veh_B" else "e_other"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_x2", "e_d2"] if vid == "veh_B" else ["e_other"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 0
                boarded, dropped = eng.detect_pickups_and_dropoffs(
                    vehicles, passengers_by_id, sim_time=180.0, net=None, live_vids_set={"veh_B"}
                )
                self.assertEqual(boarded, [pid])
                self.assertEqual(p_xfer.raw["transfer_stage"], "onboard_leg2")
                self.assertEqual(p_xfer.t_boarded, 110.0)
                self.assertEqual(p_xfer.t_boarded_current_leg, 180.0)

                # Final deboard at e_d2 at t=230s
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_d2" if vid == "veh_B" else "e_other"
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 1
                boarded, dropped = eng.detect_pickups_and_dropoffs(
                    vehicles, passengers_by_id, sim_time=230.0, net=None, live_vids_set={"veh_B"}
                )
                self.assertEqual(dropped, [pid])
                self.assertTrue(p_xfer.completed)
                self.assertEqual(p_xfer.logical_state, "completed")
                # IVTT = Leg1 (40s) + Leg2 (50s) = 90s (excludes 20s transfer walk & 10s Leg2 wait)
                self.assertEqual(p_xfer.total_ivtt_s, 90.0)
                self.assertEqual(eng._transfer_telemetry.summary()["transfer_completed_2hop"], 1)
                self.assertNotIn("S_p_pickup", p_xfer.raw)
                self.assertNotIn("pickup_walk_dists", p_xfer.raw)
                self.assertEqual(p_xfer.raw["T_ideal"], 120.0)

                # 3. Curb dwell time virtual parking (DWELL_TIME_S = 15.0)
                eng.DWELL_TIME_S = 15.0
                mock_traci.vehicle.remove.reset_mock()
                mock_traci.vehicle.add.reset_mock()
                pid_d = "pax_dwell_1"
                p_dwell = eng.Passenger(
                    raw={"id": pid_d, "t_req": 300.0, "T_ideal": 60.0, "routing_mode": "direct"},
                    assigned=True,
                    pickup_edge="e_curb",
                    dropoff_edge="e_end",
                    assigned_vehicle="v_dwell",
                    logical_state="waiting_at_pickup",
                    pickup_ready_time=300.0,
                )
                v_dwell = eng.VehicleState(
                    vid="v_dwell", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    assigned_passengers=[pid_d], current_route=["e_curb", "e_end"],
                )
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_curb"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_curb", "e_end"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 0

                boarded, _ = eng.detect_pickups_and_dropoffs(
                    {"v_dwell": v_dwell}, {pid_d: p_dwell}, sim_time=300.0, net=None, live_vids_set={"v_dwell"}
                )
                self.assertEqual(boarded, [])
                self.assertTrue(v_dwell.is_virtually_parked)
                self.assertTrue(v_dwell.park_is_dwell)
                self.assertEqual(v_dwell.park_resume_time, 315.0)
                mock_traci.vehicle.remove.assert_called_once_with("v_dwell")

                # Too early at t=310s -> still parked; stale-release must NOT drop a curb-dwelling rider
                p_dwell.t_assigned = 0.0
                self.assertEqual(
                    eng.release_stale_assignments({"v_dwell": v_dwell}, {pid_d: p_dwell}, sim_time=2000.0),
                    0,
                )
                self.assertTrue(p_dwell.assigned)
                self.assertEqual(p_dwell.dropoff_edge, "e_end")

                resumed_early = eng.update_virtually_parked_vehicles(
                    {"v_dwell": v_dwell}, {pid_d: p_dwell}, sim_time=310.0
                )
                self.assertEqual(resumed_early, [])
                self.assertTrue(v_dwell.is_virtually_parked)

                mock_traci.vehicle.changeTarget.reset_mock()
                mock_traci.vehicle.setVia.reset_mock()
                # Dwell expired at t=315s -> re-injected via static route and boards rider
                resumed_ok = eng.update_virtually_parked_vehicles(
                    {"v_dwell": v_dwell}, {pid_d: p_dwell}, sim_time=315.0
                )
                self.assertEqual(resumed_ok, [pid_d])
                self.assertFalse(v_dwell.is_virtually_parked)
                self.assertIn(pid_d, v_dwell.onboard_passengers)
                self.assertEqual(mock_traci.vehicle.add.call_args.args[1], "r_edge_e_curb")
                mock_traci.vehicle.changeTarget.assert_called_with("v_dwell", "e_end")

                # 4. HEATUP_SEC (900s) clock-skew guard in choose_best_assignments
                # Without subtracting HEATUP_SEC, traci.simulation.getTime() == 1800.0 would jump to bin "1".
                orig_routes = eng._dynamic_soft_routes
                orig_idx = eng._trunk_edge_index
                orig_eq = eng._equilibrium_controller
                orig_tr = eng._transfer_router
                try:
                    eng._dynamic_soft_routes = {"0": [["e_bin0"]], "1": [["e_bin1"]]}
                    eng._equilibrium_controller = None
                    eng._transfer_router = None
                    mock_traci.simulation.getTime.return_value = 1800.0
                    mock_traci.vehicle.getIDList.return_value = []
                    p_skew = eng.Passenger(
                        raw={"id": "p_skew", "t_req": 10.0, "T_ideal": 30.0},
                        wait_remaining=600.0,
                    )
                    eng.choose_best_assignments(
                        net=None,
                        node_coords={},
                        vehicles={},
                        active_passengers=[p_skew],
                        weights={"alpha": 1.0, "beta": 0.001, "gamma": 1.0, "mu": 1.5, "lambda": 50.0},
                        passengers_by_id={"p_skew": p_skew},
                        sim_time=None,
                    )
                    self.assertIn("e_bin0", eng._trunk_edge_index)
                    self.assertNotIn("e_bin1", eng._trunk_edge_index)
                finally:
                    eng._dynamic_soft_routes = orig_routes
                    eng._trunk_edge_index = orig_idx
                    eng._equilibrium_controller = orig_eq
                    eng._transfer_router = orig_tr

                # 5. TimeBinMetricsTracker + write_summary_md exports
                tracker = eng.TimeBinMetricsTracker(tmpdir, eng.MODEL_PREFIX, day_name=eng.DAY_NAME)
                tracker.record_step(
                    current_time=230.0,
                    delta_t=30.0,
                    p_new=[p_xfer],
                    n_assigned=1,
                    step_boarded=[pid],
                    step_dropped=[pid],
                    rejected_now=[],
                    evacuated_now=[],
                    passengers_by_id={pid: p_xfer},
                    assignments=[],
                    vehicles=vehicles,
                    live_vids={"veh_A"},
                    trunk_demand={0: 2.0, 1: 1.0},
                    trunk_supply={0: 2.0, 1: 1.0},
                    step_cost=12.5,
                    step_vkt_km=1.5,
                    step_empty_vkt_km=0.5,
                    step_pax_km=2.0,
                    step_compute_ms=8.2,
                    step_teleports=0,
                    transfer_telemetry=eng._transfer_telemetry,
                )
                tracker.close()

                self.assertTrue(os.path.exists(tracker.csv_file))
                self.assertTrue(os.path.exists(tracker.json_file))
                with open(tracker.csv_file, "r", encoding="utf-8") as cf:
                    rows = list(csv.DictReader(cf))
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["transfer_2hop_completed"], "1")
                self.assertEqual(float(rows[0]["veh_km_per_pax_km"]), 0.75)

                eng.write_summary_md(
                    12.5,
                    [p_xfer],
                    vehicles,
                    [],
                    physical_kpis={
                        "total_vkt_km": 1.5,
                        "empty_vkt_km": 0.5,
                        "pax_km": 2.0,
                        "mean_step_compute_ms": 8.2,
                        "total_teleports": 0,
                        "virtual_parking_share_pct": 10.0,
                    },
                )
                summary_json = os.path.join(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.json")
                self.assertTrue(os.path.exists(summary_json))
                self.assertTrue(os.path.exists(eng.SUMMARY_MD_FILE))
                summary_data = json.loads(Path(summary_json).read_text(encoding="utf-8"))
                self.assertEqual(summary_data["completed_requests"], 1)
                self.assertEqual(summary_data["transfer_2hop_completed"], 1)
                self.assertEqual(summary_data["veh_km_per_pax_km"], 0.75)
            finally:
                eng.DWELL_TIME_S = orig_dwell

    def test_post_run_forensic_bug_fixes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            eng, mock_traci = _load_engine_with_mocks(tmpdir)
            eng.RESULTS_DIR = tmpdir
            eng.SUMMARY_MD_FILE = os.path.join(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.md")
            eng._route_cache.clear()
            eng._reduced_choices_cache.clear()
            eng._transfer_telemetry = eng.TransferTelemetry()
            eng._transfer_sm = eng.TransferExecutionStateMachine(eng._transfer_telemetry)
            orig_dwell = eng.DWELL_TIME_S

            try:
                weights = {"alpha": 1.0, "beta": 0.001, "gamma": 1.0, "mu": 1.5, "lambda": 50.0}

                class _FakeRoute:
                    def __init__(self, edges, travelTime=30.0, length=300.0):
                        self.edges = edges
                        self.travelTime = travelTime
                        self.length = length

                # 1. Bug 1A/1C/5: disconnected segment rejected, onboard elapsed time enforced, subsidy lower bound safe
                def _find_route(src, dst, vType="DEFAULT_VEHTYPE", routingMode=1):
                    if dst == "e_disc" or src == "e_disc":
                        return _FakeRoute([], 0.0, 0.0)
                    if src == dst:
                        return _FakeRoute([src], 0.0, 0.0)
                    return _FakeRoute([src, dst], 60.0, 600.0)

                mock_traci.simulation.findRoute.side_effect = _find_route
                for nid, eid in (("n_p", "e_p"), ("n_d", "e_d"), ("n_disc", "e_disc"), ("n_o", "e_o"), ("n_od", "e_od")):
                    eng._node_to_edge_cache[(nid, "passenger")] = eid

                # Disconnected candidate must return None (never 0s/0m teleport)
                eng._route_cache.clear()
                v_emp = eng.VehicleState(vid="v_emp", capacity=4, delta_max=500.0, cost_per_km=1.0, speed_m_s=10.0, current_route=["e0", "e_tail"])
                p_disc = eng.Passenger(
                    raw={
                        "id": "p_disc", "t_req": 0.0, "T_ideal": 100.0, "W_max": 600.0,
                        "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_disc"],
                        "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_disc": 0.0},
                    },
                    wait_remaining=600.0,
                )
                self.assertIsNone(
                    eng.evaluate_subset(None, {}, v_emp, [p_disc], "e0", weights, {"p_disc": p_disc}, sim_time=100.0)
                )

                # Stale tail_edge removed & Pigouvian subsidy > 0 still evaluates cleanly
                eng._route_cache.clear()
                p_ok = eng.Passenger(
                    raw={
                        "id": "p_ok", "t_req": 0.0, "T_ideal": 100.0, "W_max": 600.0,
                        "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                        "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                    },
                    wait_remaining=600.0,
                )
                res_ok = eng.evaluate_subset(None, {}, v_emp, [p_ok], "e0", weights, {"p_ok": p_ok}, trunk_omega=0.8, sim_time=100.0)
                self.assertIsNotNone(res_ok)
                self.assertNotIn("e_tail", res_ok["route"])

                # Onboard elapsed ride time prevents infinite chaining (2360s already onboard + 60s seg_tt = 2420s > 2400s cap)
                eng._route_cache.clear()
                p_old_onb = eng.Passenger(
                    raw={"id": "p_onb", "t_req": 0.0, "T_ideal": 100.0},
                    assigned=True, pickup_edge="e_o", dropoff_edge="e_od",
                    pickup_node="n_o", dropoff_node="n_od",
                    t_boarded=100.0, t_boarded_current_leg=100.0,
                )
                v_busy = eng.VehicleState(
                    vid="v_busy", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0,
                    onboard_passengers=["p_onb"], current_route=["e0", "e_od"],
                )
                self.assertIsNone(
                    eng.evaluate_subset(
                        None, {}, v_busy, [p_ok], "e0", weights,
                        {"p_onb": p_old_onb, "p_ok": p_ok}, trunk_omega=0.8, sim_time=2460.0
                    )
                )

                # 2. Bug 1B: maybe_extend_vehicle skips healthy route and preserves dropoff-first planned_event_order
                eng.DWELL_TIME_S = 0.0
                p1 = eng.Passenger(raw={"id": "p1", "t_req": 0.0, "T_ideal": 100.0}, dropoff_edge="e_d1")
                p2 = eng.Passenger(raw={"id": "p2", "t_req": 0.0, "T_ideal": 100.0}, pickup_edge="e_p2", dropoff_edge="e_d2")
                pax_map = {"p1": p1, "p2": p2}
                v_ext = eng.VehicleState(
                    vid="v_ext", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    onboard_passengers=["p1"], assigned_passengers=["p2"],
                    planned_event_order=[("D", "p1"), ("P", "p2"), ("D", "p2")],
                )
                mock_traci.vehicle.changeTarget.reset_mock()
                mock_traci.vehicle.setVia.reset_mock()
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e0"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e0", "e_d1", "e_p2", "e_d2", "e4", "e5", "e6"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 0
                eng.maybe_extend_vehicle(None, [], v_ext, 100.0, pax_map, live_vids_set={"v_ext"})
                mock_traci.vehicle.changeTarget.assert_not_called()

                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e0", "e1"]
                eng.maybe_extend_vehicle(None, [], v_ext, 120.0, pax_map, live_vids_set={"v_ext"})
                mock_traci.vehicle.setVia.assert_called_with("v_ext", ["e_d1", "e_p2"])
                mock_traci.vehicle.changeTarget.assert_called_with("v_ext", "e_d2")

                # 3. Bug 2A: Leg-2 deadlock check uses t_boarded_current_leg + counts onboard_leg2 in transfer_leg2_stranded
                eng._transfer_telemetry = eng.TransferTelemetry()
                eng._transfer_sm = eng.TransferExecutionStateMachine(eng._transfer_telemetry)
                p_leg2_ok = eng.Passenger(
                    raw={"id": "p_l2_ok", "t_req": 0.0, "T_ideal": 100.0, "transfer_stage": "onboard_leg2"},
                    t_boarded=100.0, t_boarded_current_leg=5000.0,
                )
                p_leg2_stuck = eng.Passenger(
                    raw={"id": "p_l2_bad", "t_req": 0.0, "T_ideal": 100.0, "transfer_stage": "onboard_leg2"},
                    t_boarded=100.0, t_boarded_current_leg=100.0,
                )
                v_l2 = eng.VehicleState(
                    vid="v_l2", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    onboard_passengers=["p_l2_ok", "p_l2_bad"],
                )
                _, _, forced_rej = eng._rescue_stuck_vehicles_and_passengers(
                    None, {"v_l2": v_l2}, {"p_l2_ok": p_leg2_ok, "p_l2_bad": p_leg2_stuck},
                    sim_time=5600.0, live_vehicles={"v_l2"},
                )
                self.assertEqual([r.raw["id"] for r in forced_rej], ["p_l2_bad"])
                self.assertFalse(p_leg2_ok.rejected)
                self.assertEqual(eng._transfer_telemetry.transfer_leg2_stranded, 1)

                # 4. Bug 3: detect_pickups_and_dropoffs prevents same-step 0s instant teleport-drop on prior history
                p_inst = eng.Passenger(
                    raw={"id": "p_inst", "t_req": 0.0, "T_ideal": 60.0},
                    assigned=True, pickup_edge="e_pick", dropoff_edge="e_old_drop",
                    assigned_vehicle="v_inst", logical_state="waiting_at_pickup", pickup_ready_time=0.0,
                )
                v_inst = eng.VehicleState(
                    vid="v_inst", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    assigned_passengers=["p_inst"],
                )
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_pick"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_old_drop", "e_pick", "e_next"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 1
                b_ids, d_ids = eng.detect_pickups_and_dropoffs(
                    {"v_inst": v_inst}, {"p_inst": p_inst}, sim_time=200.0, net=None, live_vids_set={"v_inst"}
                )
                self.assertEqual(b_ids, ["p_inst"])
                self.assertEqual(d_ids, [])
                self.assertIn("p_inst", v_inst.onboard_passengers)
                self.assertFalse(p_inst.completed)

                # 5. Bug 4: Co-traveler curb dwell & multi-stop preservation on resume
                eng.DWELL_TIME_S = 15.0
                mock_traci.vehicle.remove.reset_mock()
                mock_traci.vehicle.setVia.reset_mock()
                mock_traci.vehicle.changeTarget.reset_mock()
                pc1 = eng.Passenger(
                    raw={"id": "pc1", "t_req": 0.0, "T_ideal": 60.0},
                    assigned=True, pickup_edge="e_shared", dropoff_edge="e_d_first",
                    assigned_vehicle="v_co", logical_state="waiting_at_pickup", pickup_ready_time=0.0,
                )
                pc2 = eng.Passenger(
                    raw={"id": "pc2", "t_req": 0.0, "T_ideal": 60.0},
                    assigned=True, pickup_edge="e_shared", dropoff_edge="e_d_second",
                    assigned_vehicle="v_co", logical_state="waiting_at_pickup", pickup_ready_time=0.0,
                )
                v_co = eng.VehicleState(
                    vid="v_co", capacity=4, delta_max=300.0, cost_per_km=1.0, speed_m_s=10.0,
                    assigned_passengers=["pc1", "pc2"],
                    planned_event_order=[("P", "pc1"), ("P", "pc2"), ("D", "pc1"), ("D", "pc2")],
                )
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_shared"
                mock_traci.vehicle.getRoute.side_effect = lambda vid: ["e_shared", "e_d_first", "e_d_second"]
                mock_traci.vehicle.getRouteIndex.side_effect = lambda vid: 0
                eng.detect_pickups_and_dropoffs(
                    {"v_co": v_co}, {"pc1": pc1, "pc2": pc2}, sim_time=300.0, net=None, live_vids_set={"v_co"}
                )
                self.assertEqual(v_co.park_waiting_pids, ["pc1", "pc2"])
                mock_traci.vehicle.remove.assert_called_once_with("v_co")

                resumed_co = eng.update_virtually_parked_vehicles(
                    {"v_co": v_co}, {"pc1": pc1, "pc2": pc2}, sim_time=315.0
                )
                self.assertEqual(resumed_co, ["pc1", "pc2"])
                mock_traci.vehicle.setVia.assert_called_with("v_co", ["e_d_first"])
                mock_traci.vehicle.changeTarget.assert_called_with("v_co", "e_d_second")

                # 6. Bug 6: Strict accounting conservation & medians exclude uncompleted riders
                p_done = eng.Passenger(raw={"id": "p_done", "t_req": 0.0, "T_ideal": 50.0, "routing_mode": "direct"}, completed=True, total_ivtt_s=100.0)
                p_rej = eng.Passenger(raw={"id": "p_rej", "t_req": 0.0, "T_ideal": 50.0}, rejected=True)
                p_pend = eng.Passenger(raw={"id": "p_pend", "t_req": 0.0, "T_ideal": 50.0})
                p_intransit = eng.Passenger(raw={"id": "p_tr", "t_req": 0.0, "T_ideal": 50.0}, assigned=True, total_ivtt_s=9999.0)
                eng.write_summary_md(1.0, [p_done, p_rej, p_pend, p_intransit], {}, [], physical_kpis={})
                sdata = json.loads(Path(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.json").read_text(encoding="utf-8"))
                self.assertEqual(sdata["completed_requests"], 1)
                self.assertEqual(sdata["rejected_requests"], 1)
                self.assertEqual(sdata["pending_requests"], 2)
                self.assertEqual(sdata["unfinished_in_transit"], 1)
                self.assertEqual(
                    sdata["completed_requests"] + sdata["rejected_requests"] + sdata["pending_requests"],
                    sdata["total_requests"],
                )
                self.assertEqual(sdata["mean_ivtt_s"], 100.0)
                self.assertEqual(sdata["median_ivtt_s"], 100.0)
                self.assertEqual(sdata["median_detour_ratio"], 2.0)

                # 7. Bug 2B: live transfer gate skips short (< 2500m) trips & starved hop2, and reverts waiting_leg1 before Phase-2 fallback
                orig_routes = eng._dynamic_soft_routes
                orig_idx = eng._trunk_edge_index
                orig_eq = eng._equilibrium_controller
                orig_tr = eng._transfer_router
                try:
                    class _FakeEdge:
                        def __init__(self, eid, ncoord):
                            self._eid = eid
                            self._c = ncoord
                        def getFromNode(self):
                            nc = self._c
                            class _N:
                                def getID(self_inner): return f"n_{self._eid}"
                                def getCoord(self_inner): return nc
                            return _N()
                        def getToNode(self):
                            return self.getFromNode()

                    class _FakeNet:
                        def getEdge(self, eid):
                            return _FakeEdge(eid, (0.0, 0.0))

                    class _DummyTransferRouter:
                        def route_passenger(self, origin_xy, dest_xy, time_bin, allow_transfers=True, direct_ideal_distance_m=None):
                            return {
                                "mode": "transfer",
                                "hop1_trunk": 0,
                                "hop2_trunk": 1,
                                "transfer_egress_edge": "e_x1",
                                "transfer_access_edge": "e_x2",
                                "walk_distance_m": 50.0,
                                "walk_time_s": 40.0,
                            }

                    eng._dynamic_soft_routes = {"0": [["e_t0"], ["e_t1"]]}
                    eng._trunk_edge_index_bin = None
                    eng._equilibrium_controller = None
                    eng._transfer_router = _DummyTransferRouter()
                    eng._transfer_telemetry = eng.TransferTelemetry()
                    eng._transfer_sm = eng.TransferExecutionStateMachine(eng._transfer_telemetry)
                    eng._edge_coord_cache["e_t0"] = (0.0, 0.0)
                    eng._node_to_edge_cache.update({
                        ("n_p", "passenger"): "e_p",
                        ("n_d", "passenger"): "e_d",
                        ("n_x1", "passenger"): "e_x1",
                        ("n_x2", "passenger"): "e_x2",
                    })

                    v_t0 = eng.VehicleState(vid="v_t0", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0)
                    mock_traci.vehicle.getIDList.return_value = ["v_t0"]
                    mock_traci.vehicle.getRoadID.side_effect = lambda vid: "e_t0"

                    # Short 1000m trip must bypass 2-hop transfer (MIN_LIVE_TRANSFER_DIST_M = 2500m)
                    p_short = eng.Passenger(
                        raw={
                            "id": "p_short", "t_req": 0.0, "T_ideal": 120.0, "W_max": 600.0,
                            "origin_xy": [0.0, 0.0], "dest_xy": [1000.0, 0.0], "ideal_dist_m": 1000.0,
                            "origin_node": "n_p", "dest_node": "n_d",
                            "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                            "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                        },
                        wait_remaining=600.0,
                    )
                    # Even a 4000m trip must skip 2-hop transfer when hop2_trunk (1) has 0 supply,
                    # and revert any stale waiting_leg1 before Phase-2 fallback assigns direct!
                    p_starved = eng.Passenger(
                        raw={
                            "id": "p_starved", "t_req": 0.0, "T_ideal": 480.0, "W_max": 600.0,
                            "origin_xy": [0.0, 0.0], "dest_xy": [4000.0, 0.0], "ideal_dist_m": 4000.0,
                            "origin_node": "n_p", "dest_node": "n_d",
                            "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                            "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                        },
                        wait_remaining=600.0,
                    )
                    eng._transfer_sm.initialize_leg1(
                        p_starved.raw,
                        {"hop1_trunk": 99, "hop2_trunk": 1, "walk_distance_m": 50.0, "walk_time_s": 40.0},
                        "n_x1", "n_x2", (10.0, 0.0), (20.0, 0.0), origin_bin="99",
                    )

                    assns = eng.choose_best_assignments(
                        net=_FakeNet(), node_coords={"n_e_x1": (0.0, 0.0), "n_e_x2": (0.0, 0.0)},
                        vehicles={"v_t0": v_t0},
                        active_passengers=[p_short, p_starved],
                        weights=weights,
                        passengers_by_id={"p_short": p_short, "p_starved": p_starved},
                        sim_time=10.0,
                    )
                    self.assertEqual(eng._transfer_telemetry.transfer_planned, 0)
                    self.assertEqual(p_short.raw["routing_mode"], "fallback")
                    self.assertEqual(p_starved.raw["routing_mode"], "fallback")
                    self.assertEqual(p_starved.raw["transfer_stage"], "none")
                    self.assertEqual(p_starved.raw["dest_node"], "n_d")
                    self.assertTrue(len(assns) >= 1)
                finally:
                    eng._dynamic_soft_routes = orig_routes
                    eng._trunk_edge_index = orig_idx
                    eng._equilibrium_controller = orig_eq
                    eng._transfer_router = orig_tr
            finally:
                eng.DWELL_TIME_S = orig_dwell
                mock_traci.simulation.findRoute.side_effect = None
                mock_traci.vehicle.getRoadID.side_effect = None

    def test_phase1h_diurnal_rebalance_spatial_detour_and_telemetry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            eng, mock_traci = _load_engine_with_mocks(tmpdir)
            eng.RESULTS_DIR = tmpdir
            eng.SUMMARY_MD_FILE = os.path.join(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.md")
            orig_routes = eng._dynamic_soft_routes
            orig_idx = eng._trunk_edge_index
            orig_pos = eng._trunk_edge_pos
            orig_bin = eng._trunk_edge_index_bin
            orig_eq = eng._equilibrium_controller
            orig_td = dict(eng._trunk_demand)
            orig_mids = dict(eng._edge_midpoints)

            try:
                # 1. Diurnal night gate + no full-trunk empty patrol on rebalance
                eng._dynamic_soft_routes = {
                    "0": [["e_oversup"]],
                    "36": [["e_s0", "e_mid", "e_end"], ["e_d_start", "e_d_mid", "e_d_end"]],
                }
                eng._edge_midpoints.update({
                    "e_oversup": (0.0, 0.0),
                    "e_s0": (0.0, 0.0),
                    "e_mid": (100.0, 0.0),
                    "e_end": (200.0, 0.0),
                    "e_d_start": (300.0, 0.0),
                    "e_d_mid": (400.0, 0.0),
                    "e_d_end": (500.0, 0.0),
                })
                eng._equilibrium_controller = eng.CorridorEquilibriumController(
                    routes_by_bin=eng._dynamic_soft_routes,
                    demand_index_data={
                        "bins": {
                            "0": {"bin_id": 0, "raw_bin_trips": 50, "raw_next_bin_trips": 50, "corridors": [{"trunk_id": 0, "normalized_share": 1.0, "next_bin_aligned_share": 1.0}]},
                            "36": {"bin_id": 36, "raw_bin_trips": 1000, "raw_next_bin_trips": 1000, "corridors": [
                                {"trunk_id": 0, "normalized_share": 0.1, "next_bin_aligned_share": 0.1},
                                {"trunk_id": 1, "normalized_share": 0.9, "next_bin_aligned_share": 0.9},
                            ]},
                        }
                    },
                    edge_midpoints=eng._edge_midpoints,
                )

                v_donor = eng.VehicleState(
                    vid="v_don", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0,
                    is_virtually_parked=True, park_edge="e_mid", park_timestamp=0.0,
                )
                v_donor2 = eng.VehicleState(
                    vid="v_don2", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0,
                    is_virtually_parked=True, park_edge="e_mid", park_timestamp=0.0,
                )
                # Night bin 0 with zero live demand & diurnal=0.05 -> suppressed (0 dispatches)
                eng._trunk_demand = {}
                self.assertEqual(
                    eng.run_equilibrium_rebalancing_step(None, {"v_don": v_donor, "v_don2": v_donor2}, set(), sim_time=100.0),
                    0,
                )

                # Peak bin 36 with active demand on trunk 1 -> donor dispatches ONLY to midpoint "e_d_mid" (never "e_d_end" patrol!)
                eng._trunk_demand = {0: 0, 1: 8}
                eng._trunk_edge_index_bin = None
                mock_traci.vehicle.add.reset_mock()
                mock_traci.vehicle.changeTarget.reset_mock()
                mock_traci.vehicle.setVia.reset_mock()
                mock_traci.vehicle.getRoute.return_value = ["e_mid", "e_d_mid"]
                class _FakeRoute:
                    def __init__(self, edges): self.edges = edges
                mock_traci.simulation.findRoute.side_effect = lambda src, dst, **kw: _FakeRoute([src, dst])
                dispatched = eng.run_equilibrium_rebalancing_step(
                    None, {"v_don": v_donor, "v_don2": v_donor2}, set(), sim_time=36 * 1800.0 + 100.0
                )
                self.assertGreaterEqual(dispatched, 1)
                mock_traci.vehicle.changeTarget.assert_called_with("v_don", "e_d_mid")
                mock_traci.vehicle.setVia.assert_called_with("v_don", [])

                # 2. _accumulate_micro_vkt + spatial detour + max_coriders + write_summary_md
                p_sp1 = eng.Passenger(raw={"id": "ps1", "t_req": 0.0, "T_ideal": 100.0, "ideal_dist_m": 1000.0, "routing_mode": "direct"}, completed=True, t_boarded=10.0, t_deboarded=110.0, total_ivtt_s=100.0)
                p_sp2 = eng.Passenger(raw={"id": "ps2", "t_req": 0.0, "T_ideal": 100.0, "ideal_dist_m": 1000.0, "routing_mode": "direct"}, completed=True, t_boarded=10.0, t_deboarded=110.0, total_ivtt_s=100.0)
                v_shr = eng.VehicleState(vid="v_shr", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0, onboard_passengers=["ps1", "ps2"])
                v_reb = eng.VehicleState(vid="v_reb", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0, is_rebalancing=True)
                mock_traci.vehicle.getSpeed.side_effect = lambda vid: 25.0 if vid == "v_shr" else 10.0
                ma = {"total_vkt_km": 0.0, "empty_vkt_km": 0.0, "pax_km": 0.0, "rebalance_vkt_km": 0.0, "patrol_vkt_km": 0.0, "shared_vkt_km": 0.0, "solo_vkt_km": 0.0, "rebalance_dispatches": 1}
                for _ in range(10):  # 10 * 5s * 25m/s = 1250m shared loaded distance -> spatial detour = 1.25x
                    eng._accumulate_micro_vkt({"v_shr": v_shr, "v_reb": v_reb}, {"ps1": p_sp1, "ps2": p_sp2}, ma, 5.0)
                self.assertAlmostEqual(p_sp1.inveh_dist_m, 1250.0, places=3)
                self.assertEqual(p_sp1.max_coriders, 1)
                self.assertAlmostEqual(ma["rebalance_vkt_km"], 0.5, places=4)
                self.assertAlmostEqual(ma["patrol_vkt_km"], 0.0, places=4)

                eng.write_summary_md(10.0, [p_sp1, p_sp2], {"v_shr": v_shr, "v_reb": v_reb}, [], physical_kpis=ma)
                sdata = json.loads(Path(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.json").read_text(encoding="utf-8"))
                self.assertAlmostEqual(sdata["mean_spatial_detour_ratio"], 1.25, places=3)
                self.assertAlmostEqual(sdata["median_spatial_detour_ratio"], 1.25, places=3)
                self.assertAlmostEqual(sdata["pct_shared_trips"], 100.0, places=2)
                self.assertAlmostEqual(sdata["rebalance_vkt_km"], 0.5, places=2)

                # 3. TimeBinMetricsTracker records true controller Omega & P_match maps
                tracker = eng.TimeBinMetricsTracker(tmpdir, eng.MODEL_PREFIX, day_name=eng.DAY_NAME)
                tracker.record_step(
                    current_time=10.0, delta_t=30.0, p_new=[p_sp1], n_assigned=1,
                    step_boarded=["ps1"], step_dropped=["ps1"], rejected_now=[], evacuated_now=[],
                    passengers_by_id={"ps1": p_sp1}, assignments=[], vehicles={}, live_vids=set(),
                    trunk_demand={0: 0}, trunk_supply={0: 10}, step_cost=1.0,
                    trunk_omega_map={0: 0.42}, trunk_p_match_map={0: 0.77},
                    step_rebalance_dispatches=1, step_rebalance_vkt_km=0.5,
                )
                tracker.close()
                with open(tracker.csv_file, "r", encoding="utf-8") as cf:
                    row = list(csv.DictReader(cf))[0]
                self.assertAlmostEqual(float(row["mean_omega"]), 0.42, places=4)
                self.assertAlmostEqual(float(row["mean_p_match"]), 0.77, places=4)
                self.assertAlmostEqual(float(row["mean_spatial_detour_ratio"]), 1.25, places=3)
                self.assertEqual(row["rebalance_dispatches"], "1")
            finally:
                eng._dynamic_soft_routes = orig_routes
                eng._trunk_edge_index = orig_idx
                eng._trunk_edge_pos = orig_pos
                eng._trunk_edge_index_bin = orig_bin
                eng._equilibrium_controller = orig_eq
                eng._trunk_demand = orig_td
                eng._edge_midpoints.clear()
                eng._edge_midpoints.update(orig_mids)
                mock_traci.simulation.findRoute.side_effect = None
                mock_traci.vehicle.getSpeed.side_effect = None
                mock_traci.vehicle.getRoute.side_effect = None
                mock_traci.vehicle.getRouteIndex.side_effect = None

    def test_redflag1_and_redflag2_fixes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            eng, mock_traci = _load_engine_with_mocks(tmpdir)
            eng.RESULTS_DIR = tmpdir
            eng._route_cache.clear()
            eng._reduced_choices_cache.clear()
            eng._transfer_telemetry = eng.TransferTelemetry()
            eng._transfer_sm = eng.TransferExecutionStateMachine(eng._transfer_telemetry)
            orig_routes = eng._dynamic_soft_routes
            orig_idx = eng._trunk_edge_index
            orig_pos = eng._trunk_edge_pos
            orig_bin = eng._trunk_edge_index_bin
            orig_eq = eng._equilibrium_controller
            orig_tr = eng._transfer_router

            try:
                weights = {"alpha": 1.0, "beta": 0.001, "gamma": 1.0, "mu": 1.5, "lambda": 50.0}

                class _FakeRoute:
                    def __init__(self, edges, travelTime=30.0, length=300.0):
                        self.edges = edges
                        self.travelTime = travelTime
                        self.length = length

                mock_traci.simulation.findRoute.side_effect = lambda src, dst, **kw: _FakeRoute(
                    [src] if src == dst else [src, dst], 30.0, 300.0
                )

                class _FakeEdge:
                    def __init__(self, eid, ncoord):
                        self._eid = eid
                        self._c = ncoord
                    def getFromNode(self):
                        nc = self._c
                        eid = self._eid
                        class _N:
                            def getID(self_inner): return f"n_{eid}"
                            def getCoord(self_inner): return nc
                        return _N()
                    def getToNode(self):
                        return self.getFromNode()

                edge_coords = {
                    "e_up_far": (-3000.0, 0.0),
                    "e_up": (-1500.0, 0.0),
                    "e_pax": (0.0, 0.0),
                    "e_down_close": (800.0, 0.0),
                    "e_down_far": (1500.0, 0.0),
                    "e_leg2_ok": (2300.0, 0.0),
                    "e_leg2_too_far": (2600.0, 0.0),
                    "e_t0_a": (0.0, 0.0),
                    "e_t0_b": (50.0, 0.0),
                    "e_t1_a": (100.0, 0.0),
                    "e_t1_b": (150.0, 0.0),
                    "e_d": (500.0, 0.0),
                    "e_x1": (200.0, 0.0),
                    "e_x2": (250.0, 0.0),
                }

                class _FakeNet:
                    def getEdge(self, eid):
                        return _FakeEdge(eid, edge_coords.get(eid, (0.0, 0.0)))

                eng._edge_coord_cache.clear()
                eng._node_to_edge_cache.update({
                    ("n_p", "passenger"): "e_pax",
                    ("n_d", "passenger"): "e_d",
                    ("n_x1", "passenger"): "e_x1",
                    ("n_x2", "passenger"): "e_x2",
                    ("n_e_x1", "passenger"): "e_x1",
                    ("n_e_x2", "passenger"): "e_x2",
                })
                eng._dynamic_soft_routes = {
                    "0": [
                        ["e_up_far", "e_up", "e_pax", "e_down_close", "e_down_far"],
                        ["e_t1_a", "e_t1_b"],
                    ]
                }
                eng._trunk_edge_index_bin = None
                eng._rebuild_trunk_edge_index("0")

                v_empty = eng.VehicleState(vid="v_empty", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0)
                p_same = eng.Passenger(
                    raw={
                        "id": "p_same", "t_req": 0.0, "T_ideal": 60.0, "W_max": 600.0,
                        "origin_xy": [0.0, 0.0], "dest_xy": [1000.0, 0.0],
                        "origin_node": "n_p", "dest_node": "n_d",
                        "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                        "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                    },
                    wait_remaining=600.0,
                )

                # Red Flag 1: Empty vehicle must never bypass the 2.0 km proximity clamp even on same trunk
                self.assertFalse(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_up_far", p_same))
                # Same trunk 1.5 km upstream -> allowed
                self.assertTrue(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_up", p_same))
                # Same trunk strictly downstream -> 1.0 km turnaround radius enforced
                self.assertFalse(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_down_far", p_same))
                self.assertTrue(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_down_close", p_same))

                # waiting_leg2 hub rescue gets 2.5 km empty radius
                p_leg2 = eng.Passenger(
                    raw=dict(p_same.raw, id="p_leg2", transfer_stage="waiting_leg2"),
                    wait_remaining=600.0,
                )
                self.assertTrue(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_leg2_ok", p_leg2))
                self.assertFalse(eng.passenger_feasible_for_vehicle(_FakeNet(), {}, v_empty, "e_leg2_too_far", p_leg2))

                # Red Flag 2: Strict 3-phase priority (Tier 1 1-hop direct -> Tier 2 2-hop transfer -> Tier 3 fallback)
                class _TieredRouter:
                    def route_passenger(self, origin_xy, dest_xy, time_bin, allow_transfers=True, direct_ideal_distance_m=None):
                        # dest_xy[0] == 500.0 represents direct trunk 0 demand; 4000.0 represents 2-hop transfer
                        if dest_xy[0] <= 1000.0:
                            return {"mode": "direct", "trunk_id": 0}
                        return {
                            "mode": "transfer",
                            "hop1_trunk": 0,
                            "hop2_trunk": 1,
                            "transfer_egress_edge": "e_x1",
                            "transfer_access_edge": "e_x2",
                            "walk_distance_m": 50.0,
                            "walk_time_s": 40.0,
                        }

                eng._dynamic_soft_routes = {
                    "0": [["e_t0_a", "e_t0_b", "e_d", "e_x1"], ["e_t1_a", "e_t1_b", "e_x2"]]
                }
                eng._trunk_edge_index_bin = None
                eng._rebuild_trunk_edge_index("0")
                eng._equilibrium_controller = None
                eng._transfer_router = _TieredRouter()
                eng._edge_coord_cache.clear()
                eng._edge_coord_cache.update({
                    "e_t0_a": (0.0, 0.0),
                    "e_t0_b": (50.0, 0.0),
                    "e_t1_a": (100.0, 0.0),
                    "e_t1_b": (150.0, 0.0),
                })

                # Scenario A: 1 vehicle on trunk 0 (cap=1), healthy trunk 1 supply (2 vehicles).
                # Alphabetically a_xfer < z_direct, but Tier 1 direct rider MUST get the sole trunk 0 vehicle.
                veh_map_a = {
                    "v_t0_a": eng.VehicleState(vid="v_t0_a", capacity=1, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                    "v_t1_a": eng.VehicleState(vid="v_t1_a", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                    "v_t1_b": eng.VehicleState(vid="v_t1_b", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                }
                mock_traci.vehicle.getIDList.return_value = list(veh_map_a.keys())
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: {
                    "v_t0_a": "e_t0_a", "v_t1_a": "e_t1_a", "v_t1_b": "e_t1_b"
                }[vid]

                a_xfer = eng.Passenger(
                    raw={
                        "id": "a_xfer", "t_req": 0.0, "T_ideal": 480.0, "W_max": 600.0,
                        "origin_xy": [0.0, 0.0], "dest_xy": [4000.0, 0.0], "ideal_dist_m": 4000.0,
                        "origin_node": "n_p", "dest_node": "n_d",
                        "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                        "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                    },
                    wait_remaining=600.0,
                )
                z_direct = eng.Passenger(
                    raw={
                        "id": "z_direct", "t_req": 0.0, "T_ideal": 60.0, "W_max": 600.0,
                        "origin_xy": [0.0, 0.0], "dest_xy": [500.0, 0.0], "ideal_dist_m": 500.0,
                        "origin_node": "n_p", "dest_node": "n_d",
                        "S_p_pickup": ["n_p"], "S_p_dropoff": ["n_d"],
                        "pickup_walk_dists": {"n_p": 0.0}, "dropoff_walk_dists": {"n_d": 0.0},
                    },
                    wait_remaining=600.0,
                )
                node_coords = {"n_e_x1": (200.0, 0.0), "n_e_x2": (250.0, 0.0), "n_d": (500.0, 0.0), "n_p": (0.0, 0.0)}
                assns_a = eng.choose_best_assignments(
                    net=_FakeNet(),
                    node_coords=node_coords,
                    vehicles=veh_map_a,
                    active_passengers=[a_xfer, z_direct],
                    weights=weights,
                    passengers_by_id={"a_xfer": a_xfer, "z_direct": z_direct},
                    sim_time=10.0,
                )
                assigned_pids_on_t0 = [cp.raw["id"] for vid, res in assns_a if vid == "v_t0_a" for cp in res["subset"]]
                self.assertEqual(assigned_pids_on_t0, ["z_direct"])
                self.assertEqual(z_direct.raw["routing_mode"], "direct")
                self.assertEqual(eng._transfer_telemetry.transfer_planned, 0)
                self.assertEqual(a_xfer.raw["routing_mode"], "fallback")
                self.assertIsNone(a_xfer.raw.get("transfer_stage"))

                # Scenario B: Surplus trunk 0 & trunk 1 idle capacity and no competing Tier-1 direct demand
                # -> Phase 2 (Tier 2) commits Leg-1 transfer cleanly!
                veh_map_b = {
                    "v_t0_a": eng.VehicleState(vid="v_t0_a", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                    "v_t0_b": eng.VehicleState(vid="v_t0_b", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                    "v_t1_a": eng.VehicleState(vid="v_t1_a", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                    "v_t1_b": eng.VehicleState(vid="v_t1_b", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0),
                }
                mock_traci.vehicle.getIDList.return_value = list(veh_map_b.keys())
                mock_traci.vehicle.getRoadID.side_effect = lambda vid: {
                    "v_t0_a": "e_t0_a", "v_t0_b": "e_t0_b", "v_t1_a": "e_t1_a", "v_t1_b": "e_t1_b"
                }[vid]
                a_xfer_b = eng.Passenger(raw=dict(a_xfer.raw, routing_mode=None), wait_remaining=600.0)
                assns_b = eng.choose_best_assignments(
                    net=_FakeNet(),
                    node_coords=node_coords,
                    vehicles=veh_map_b,
                    active_passengers=[a_xfer_b],
                    weights=weights,
                    passengers_by_id={"a_xfer": a_xfer_b},
                    sim_time=40.0,
                )
                self.assertEqual(len(assns_b), 1)
                self.assertEqual(a_xfer_b.raw["routing_mode"], "transfer_2hop")
                self.assertEqual(a_xfer_b.raw["transfer_stage"], "waiting_leg1")
                self.assertEqual(eng._transfer_telemetry.transfer_planned, 1)
            finally:
                eng._dynamic_soft_routes = orig_routes
                eng._trunk_edge_index = orig_idx
                eng._trunk_edge_pos = orig_pos
                eng._trunk_edge_index_bin = orig_bin
                eng._equilibrium_controller = orig_eq
                eng._transfer_router = orig_tr
                mock_traci.simulation.findRoute.side_effect = None
                mock_traci.vehicle.getRoadID.side_effect = None

    def test_phase1h_diurnal_rebalance_spatial_detour_and_telemetry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            eng, mock_traci = _load_engine_with_mocks(tmpdir)
            eng.RESULTS_DIR = tmpdir
            eng.SUMMARY_MD_FILE = os.path.join(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.md")
            orig_routes = eng._dynamic_soft_routes
            orig_idx = eng._trunk_edge_index
            orig_pos = eng._trunk_edge_pos
            orig_bin = eng._trunk_edge_index_bin
            orig_eq = eng._equilibrium_controller
            orig_td = dict(eng._trunk_demand)
            orig_mids = dict(eng._edge_midpoints)

            try:
                # 1. Diurnal night gate + no full-trunk empty patrol on rebalance
                eng._dynamic_soft_routes = {
                    "0": [["e_oversup"]],
                    "36": [["e_s0", "e_mid", "e_end"], ["e_d_start", "e_d_mid", "e_d_end"]],
                }
                eng._edge_midpoints.update({
                    "e_oversup": (0.0, 0.0),
                    "e_s0": (0.0, 0.0),
                    "e_mid": (100.0, 0.0),
                    "e_end": (200.0, 0.0),
                    "e_d_start": (300.0, 0.0),
                    "e_d_mid": (400.0, 0.0),
                    "e_d_end": (500.0, 0.0),
                })
                eng._equilibrium_controller = eng.CorridorEquilibriumController(
                    routes_by_bin=eng._dynamic_soft_routes,
                    demand_index_data={
                        "bins": {
                            "0": {"bin_id": 0, "raw_bin_trips": 50, "raw_next_bin_trips": 50, "corridors": [{"trunk_id": 0, "normalized_share": 1.0, "next_bin_aligned_share": 1.0}]},
                            "36": {"bin_id": 36, "raw_bin_trips": 1000, "raw_next_bin_trips": 1000, "corridors": [
                                {"trunk_id": 0, "normalized_share": 0.1, "next_bin_aligned_share": 0.1},
                                {"trunk_id": 1, "normalized_share": 0.9, "next_bin_aligned_share": 0.9},
                            ]},
                        }
                    },
                    edge_midpoints=eng._edge_midpoints,
                )

                v_donor = eng.VehicleState(
                    vid="v_don", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0,
                    is_virtually_parked=True, park_edge="e_mid", park_timestamp=0.0,
                )
                v_donor2 = eng.VehicleState(
                    vid="v_don2", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0,
                    is_virtually_parked=True, park_edge="e_mid", park_timestamp=0.0,
                )
                # Night bin 0 with zero live demand & diurnal=0.05 -> suppressed (0 dispatches)
                eng._trunk_demand = {}
                self.assertEqual(
                    eng.run_equilibrium_rebalancing_step(None, {"v_don": v_donor, "v_don2": v_donor2}, set(), sim_time=100.0),
                    0,
                )

                # Peak bin 36 with active demand on trunk 1 -> donor dispatches ONLY to midpoint "e_d_mid" (never "e_d_end" patrol!)
                eng._trunk_demand = {0: 0, 1: 8}
                eng._trunk_edge_index_bin = None
                mock_traci.vehicle.add.reset_mock()
                mock_traci.vehicle.changeTarget.reset_mock()
                mock_traci.vehicle.setVia.reset_mock()
                mock_traci.vehicle.getRoute.return_value = ["e_mid", "e_d_mid"]
                class _FakeRoute:
                    def __init__(self, edges): self.edges = edges
                mock_traci.simulation.findRoute.side_effect = lambda src, dst, **kw: _FakeRoute([src, dst])
                dispatched = eng.run_equilibrium_rebalancing_step(
                    None, {"v_don": v_donor, "v_don2": v_donor2}, set(), sim_time=36 * 1800.0 + 100.0
                )
                self.assertGreaterEqual(dispatched, 1)
                mock_traci.vehicle.changeTarget.assert_called_with("v_don", "e_d_mid")
                mock_traci.vehicle.setVia.assert_called_with("v_don", [])

                # 2. _accumulate_micro_vkt + spatial detour + max_coriders + write_summary_md
                p_sp1 = eng.Passenger(raw={"id": "ps1", "t_req": 0.0, "T_ideal": 100.0, "ideal_dist_m": 1000.0, "routing_mode": "direct"}, completed=True, t_boarded=10.0, t_deboarded=110.0, total_ivtt_s=100.0)
                p_sp2 = eng.Passenger(raw={"id": "ps2", "t_req": 0.0, "T_ideal": 100.0, "ideal_dist_m": 1000.0, "routing_mode": "direct"}, completed=True, t_boarded=10.0, t_deboarded=110.0, total_ivtt_s=100.0)
                v_shr = eng.VehicleState(vid="v_shr", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0, onboard_passengers=["ps1", "ps2"])
                v_reb = eng.VehicleState(vid="v_reb", capacity=4, delta_max=5000.0, cost_per_km=1.0, speed_m_s=10.0, is_rebalancing=True)
                mock_traci.vehicle.getSpeed.side_effect = lambda vid: 25.0 if vid == "v_shr" else 10.0
                ma = {"total_vkt_km": 0.0, "empty_vkt_km": 0.0, "pax_km": 0.0, "rebalance_vkt_km": 0.0, "patrol_vkt_km": 0.0, "shared_vkt_km": 0.0, "solo_vkt_km": 0.0, "rebalance_dispatches": 1}
                for _ in range(10):  # 10 * 5s * 25m/s = 1250m shared loaded distance -> spatial detour = 1.25x
                    eng._accumulate_micro_vkt({"v_shr": v_shr, "v_reb": v_reb}, {"ps1": p_sp1, "ps2": p_sp2}, ma, 5.0)
                self.assertAlmostEqual(p_sp1.inveh_dist_m, 1250.0, places=3)
                self.assertEqual(p_sp1.max_coriders, 1)
                self.assertAlmostEqual(ma["rebalance_vkt_km"], 0.5, places=4)
                self.assertAlmostEqual(ma["patrol_vkt_km"], 0.0, places=4)

                eng.write_summary_md(10.0, [p_sp1, p_sp2], {"v_shr": v_shr, "v_reb": v_reb}, [], physical_kpis=ma)
                sdata = json.loads(Path(tmpdir, f"simulation_summary_{eng.MODEL_PREFIX}.json").read_text(encoding="utf-8"))
                self.assertAlmostEqual(sdata["mean_spatial_detour_ratio"], 1.25, places=3)
                self.assertAlmostEqual(sdata["median_spatial_detour_ratio"], 1.25, places=3)
                self.assertAlmostEqual(sdata["pct_shared_trips"], 100.0, places=2)
                self.assertAlmostEqual(sdata["rebalance_vkt_km"], 0.5, places=2)

                # 3. TimeBinMetricsTracker records true controller Omega & P_match maps
                tracker = eng.TimeBinMetricsTracker(tmpdir, eng.MODEL_PREFIX, day_name=eng.DAY_NAME)
                tracker.record_step(
                    current_time=10.0, delta_t=30.0, p_new=[p_sp1], n_assigned=1,
                    step_boarded=["ps1"], step_dropped=["ps1"], rejected_now=[], evacuated_now=[],
                    passengers_by_id={"ps1": p_sp1}, assignments=[], vehicles={}, live_vids=set(),
                    trunk_demand={0: 0}, trunk_supply={0: 10}, step_cost=1.0,
                    trunk_omega_map={0: 0.42}, trunk_p_match_map={0: 0.77},
                    step_rebalance_dispatches=1, step_rebalance_vkt_km=0.5,
                )
                tracker.close()
                with open(tracker.csv_file, "r", encoding="utf-8") as cf:
                    row = list(csv.DictReader(cf))[0]
                self.assertAlmostEqual(float(row["mean_omega"]), 0.42, places=4)
                self.assertAlmostEqual(float(row["mean_p_match"]), 0.77, places=4)
                self.assertAlmostEqual(float(row["mean_spatial_detour_ratio"]), 1.25, places=3)
                self.assertEqual(row["rebalance_dispatches"], "1")
            finally:
                eng._dynamic_soft_routes = orig_routes
                eng._trunk_edge_index = orig_idx
                eng._trunk_edge_pos = orig_pos
                eng._trunk_edge_index_bin = orig_bin
                eng._equilibrium_controller = orig_eq
                eng._trunk_demand = orig_td
                eng._edge_midpoints.clear()
                eng._edge_midpoints.update(orig_mids)
                mock_traci.simulation.findRoute.side_effect = None
                mock_traci.vehicle.getSpeed.side_effect = None


if __name__ == "__main__":
    unittest.main()
