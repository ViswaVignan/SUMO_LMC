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

                mock_traci.vehicle.setRoute.reset_mock()
                # Dwell expired at t=315s -> re-injected via static route and boards rider
                resumed_ok = eng.update_virtually_parked_vehicles(
                    {"v_dwell": v_dwell}, {pid_d: p_dwell}, sim_time=315.0
                )
                self.assertEqual(resumed_ok, [pid_d])
                self.assertFalse(v_dwell.is_virtually_parked)
                self.assertIn(pid_d, v_dwell.onboard_passengers)
                self.assertEqual(mock_traci.vehicle.add.call_args.args[1], "r_edge_e_curb")
                mock_traci.vehicle.setRoute.assert_called_with("v_dwell", ["e_curb", "e_end"])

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


if __name__ == "__main__":
    unittest.main()
