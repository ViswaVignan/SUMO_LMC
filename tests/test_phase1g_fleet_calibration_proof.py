"""
Phase 1G Verification Tests: Little's Law & Spatial Scaling Proof + Fleet Calibration Analyzer.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import py_compile
import sys
import tempfile
import types
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER_DIR = REPO_ROOT / "paper" / "lab_runner"
SRC_DIR = REPO_ROOT / "src"
for p in (str(RUNNER_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import analyze_fleet_calibration as afc  # noqa: E402
from sumo_lmc.telemetry_streams import DetailedTelemetryStreams  # noqa: E402


class TestPhase1GFleetCalibrationProof(unittest.TestCase):
    def test_py_compile_analyzer_and_test(self):
        py_compile.compile(str(RUNNER_DIR / "analyze_fleet_calibration.py"), doraise=True)
        py_compile.compile(str(Path(__file__)), doraise=True)

    def test_littles_law_and_spatial_scaling_laws(self):
        # Halving effective speed in SUMO vs kinematic model must exactly double N_min.
        n_kinematic = afc.compute_littles_law_lower_bound(
            demand_rate_req_s=6.0,
            mean_trip_dist_m=5000.0,
            empty_vkt_ratio=0.15,
            eff_speed_m_s=8.0,
            loaded_occupancy=1.8,
            service_rate_frac=0.90,
        )
        n_sumo_slow = afc.compute_littles_law_lower_bound(
            demand_rate_req_s=6.0,
            mean_trip_dist_m=5000.0,
            empty_vkt_ratio=0.15,
            eff_speed_m_s=4.0,
            loaded_occupancy=1.8,
            service_rate_frac=0.90,
        )
        self.assertAlmostEqual(n_sumo_slow / n_kinematic, 2.0, places=6)

        # Doubling loaded occupancy halves N_min.
        n_high_occ = afc.compute_littles_law_lower_bound(
            demand_rate_req_s=6.0,
            mean_trip_dist_m=5000.0,
            empty_vkt_ratio=0.15,
            eff_speed_m_s=4.0,
            loaded_occupancy=3.6,
            service_rate_frac=0.90,
        )
        self.assertAlmostEqual(n_sumo_slow / n_high_occ, 2.0, places=6)

        # Larson-Odoni 10% vs 100% spatial deadhead penalty = sqrt(10) ~= 3.162278
        self.assertAlmostEqual(afc.compute_spatial_deadhead_ratio(300.0, 3000.0), math.sqrt(10.0), places=6)

    def test_select_calibrated_fleet_size(self):
        rows = [
            {"fleet_size": 300, "method": "gct_lm_transfer", "service_rate_pct": 76.0},
            {"fleet_size": 450, "method": "gct_lm_transfer", "service_rate_pct": 89.4},
            {"fleet_size": 500, "method": "gct_lm_transfer", "service_rate_pct": 91.2},
            {"fleet_size": 550, "method": "gct_lm_transfer", "service_rate_pct": 94.0},
            {"fleet_size": 300, "method": "no_corridor", "service_rate_pct": 95.0},
        ]
        chosen = afc.select_calibrated_fleet_size(rows, method="gct_lm_transfer", target_service_pct=90.0)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["fleet_size"], 500)
        self.assertIsNone(afc.select_calibrated_fleet_size(rows, method="gct_lm_transfer", target_service_pct=99.0))

    def test_generate_fleet_calibration_proof_exports_and_night_bins(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            s3 = tmp / "s3"
            s4 = tmp / "s4"
            out = tmp / "tables"

            def _write_run(run_dir: Path, method: str, svc_pct: float, total_vkt: float, emp_vkt: float, pax_km: float, direct: int, xfer: int, fb: int, night_emp_frac: float):
                run_dir.mkdir(parents=True, exist_ok=True)
                summary = {
                    "model_prefix": method,
                    "day": "Tuesday",
                    "seed": 42,
                    "total_requests": 1000,
                    "completed_requests": int(round(10.0 * svc_pct)),
                    "rejected_requests": 1000 - int(round(10.0 * svc_pct)),
                    "evacuated_requests": 0,
                    "service_rate_pct": svc_pct,
                    "direct_completed": direct,
                    "transfer_2hop_completed": xfer,
                    "fallback_completed": fb,
                    "total_vkt_km": total_vkt,
                    "empty_vkt_km": emp_vkt,
                    "empty_vkt_pct": round(100.0 * emp_vkt / total_vkt, 2),
                    "pax_km": pax_km,
                    "veh_km_per_pax_km": round(total_vkt / pax_km, 3),
                    "mean_wait_s": 300.0,
                    "p95_wait_s": 600.0,
                    "mean_ivtt_s": 600.0,
                    "mean_detour_ratio": 1.8,
                    "total_teleports": 0,
                    "transfer_telemetry": {"transfer_leg1_done": xfer, "transfer_leg2_stranded": 0},
                }
                (run_dir / f"simulation_summary_{method}.json").write_text(json.dumps(summary), encoding="utf-8")
                with open(run_dir / f"metrics_per_bin_{method}.csv", "w", encoding="utf-8", newline="") as cf:
                    w = csv.writer(cf)
                    w.writerow(["bin_idx", "requested_pax", "completed_pax", "total_vkt_km", "empty_vkt_km", "pax_km"])
                    # Night bins (0..11) vs Peak bin (18)
                    w.writerow([2, 100, 92, 500.0, round(500.0 * night_emp_frac, 2), 450.0])
                    w.writerow([18, 300, 270, 1000.0, 150.0, 1200.0])

            # 300 vehicles in stage3
            _write_run(s3 / "tuesday_2016-02-09" / "gct_lm_1hop" / "seed_42", "gct_lm_1hop", 74.0, 2000.0, 440.0, 2000.0, 500, 0, 240, 0.30)
            _write_run(s3 / "tuesday_2016-02-09" / "gct_lm_transfer" / "seed_42", "gct_lm_transfer", 75.5, 2050.0, 450.0, 2100.0, 510, 45, 200, 0.31)
            # 450 & 500 vehicles in stage4
            _write_run(s4 / "fleet_scaling" / "tuesday_2016-02-09" / "gct_lm_1hop_f450_k2_s42", "gct_lm_1hop", 88.0, 2200.0, 420.0, 2400.0, 620, 0, 260, 0.25)
            _write_run(s4 / "fleet_scaling" / "tuesday_2016-02-09" / "gct_lm_transfer_f450_k2_s42", "gct_lm_transfer", 89.2, 2220.0, 415.0, 2450.0, 625, 52, 215, 0.25)
            _write_run(s4 / "fleet_scaling" / "tuesday_2016-02-09" / "gct_lm_1hop_f500_k2_s42", "gct_lm_1hop", 90.4, 2300.0, 410.0, 2550.0, 650, 0, 254, 0.24)
            _write_run(s4 / "fleet_scaling" / "tuesday_2016-02-09" / "gct_lm_transfer_f500_k2_s42", "gct_lm_transfer", 91.8, 2320.0, 405.0, 2600.0, 655, 60, 203, 0.23)

            payload = afc.generate_fleet_calibration_proof(
                stage3_dir=s3,
                stage4_dir=s4,
                out_dir=out,
                day_tag="tuesday_2016-02-09",
                seed=42,
                target_service_pct=90.0,
                stage3_fleet_size=300,
            )
            self.assertEqual(payload["calibrated_fleet_size"], 500)
            self.assertEqual(len(payload["rows"]), 6)
            self.assertTrue(all(chk["redflag2_transfer_ge_1hop"] for chk in payload["fleet_checks"]))
            self.assertTrue(all(chk["zero_evacuations"] for chk in payload["fleet_checks"]))
            self.assertEqual(payload["rows"][-1]["night_empty_vkt_pct"], 23.0)
            self.assertGreater(payload["rows"][-1]["littles_law_n_min_peak"], 0.0)
            self.assertTrue((out / "fleet_calibration_proof.csv").exists())
            self.assertTrue((out / "fleet_calibration_proof.json").exists())
            self.assertTrue((out / "fleet_calibration_proof.md").exists())

    def test_detailed_telemetry_streams_5_files_and_dedup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ts = DetailedTelemetryStreams(tmpdir, prefix="gct_test", vehicle_ids=["v1", "v2"])
            ts.record_vehicle_micro_vkt("v1", dist_km=1.2, n_onboard=2, has_assigned=False, is_rebalancing=False)
            ts.record_vehicle_micro_vkt("v2", dist_km=0.5, n_onboard=0, has_assigned=False, is_rebalancing=True)
            ts.record_vehicle_step_state("v1", "serving", occupancy=2)
            ts.record_vehicle_step_state("v2", "rebalancing", occupancy=0)
            ts.record_vehicle_event("v1", "board")
            ts.record_vehicle_event("v1", "drop", mode="direct")
            ts.record_vehicle_event("v2", "rebalance_dispatch")
            ts.record_corridor_step(
                bin_idx=0,
                num_trunks=2,
                trunk_lengths_km={0: 3.5, 1: 4.2},
                trunk_edge_counts={0: 12, 1: 15},
                hist_shares={0: 0.4, 1: 0.6},
                diurnal_intensity=0.8,
                live_demand={0: 3, 1: 1},
                eff_demand={0: 4.0, 1: 2.0},
                eff_supply={0: 2.0, 1: 5.0},
                trunk_omega={0: 0.3333, 1: -0.4286},
                trunk_p_match={0: 0.65, 1: 0.99},
                trunk_subsidies={0: 0.22, 1: 0.0},
                rebalance_in={0: 1},
                rebalance_out={1: 1},
                matched_counts={0: (2, 1, 0), 1: (1, 0, 1)},
                urn_suppressed_trunks=[],
            )
            ts.record_step_row([0.0, 0] + [0] * (len(ts.STEP_HEADERS) - 2))

            p = types.SimpleNamespace(
                raw={"id": "p1", "t_req": 10.0, "T_ideal": 100.0, "ideal_dist_m": 1000.0, "routing_mode": "direct", "origin_node": "no", "dest_node": "nd"},
                t_assigned=20.0, t_boarded=40.0, t_deboarded=140.0, t_completed=140.0, t_rejected=None,
                completed=True, rejected=False, assigned=True, assigned_vehicle="v1", leg2_vehicle_id=None,
                pickup_edge="ep", dropoff_edge="ed", dispatch_phase="phase1_direct", assigned_trunk_id=0,
                max_coriders=1, shared_dist_m=600.0, num_reassignments=0,
                omega_at_assign=0.3333, p_match_at_assign=0.65, pigouvian_subsidy_at_assign=0.22,
                pickup_walk_m=25.0, dropoff_walk_m=30.0, leg1_ivtt_s=0.0, total_ivtt_s=100.0, inveh_dist_m=1200.0,
            )
            ts.record_passenger(p, status="completed", completion_bin=0)
            ts.record_passenger(p, status="completed", completion_bin=0)  # must deduplicate
            ts.close(passengers=[p])

            self.assertTrue(Path(ts.corridor_bin_path).exists())
            self.assertTrue(Path(ts.vehicle_summary_path).exists())
            with open(ts.corridor_bin_path, "r", encoding="utf-8") as cf:
                c_rows = list(csv.DictReader(cf))
            self.assertEqual(len(c_rows), 2)
            self.assertEqual(c_rows[0]["rebalance_in_count"], "1")
            with open(ts.vehicle_summary_path, "r", encoding="utf-8") as vf:
                v_rows = {r["vid"]: r for r in csv.DictReader(vf)}
            self.assertAlmostEqual(float(v_rows["v1"]["shared_vkt_km"]), 1.2, places=3)
            self.assertAlmostEqual(float(v_rows["v2"]["empty_rebalance_vkt_km"]), 0.5, places=3)
            with gzip.open(ts.step_path, "rt", encoding="utf-8") as sf:
                s_rows = list(csv.DictReader(sf))
            self.assertEqual(len(s_rows), 1)
            with gzip.open(ts.vehicle_bin_path, "rt", encoding="utf-8") as vbf:
                vb_rows = list(csv.DictReader(vbf))
            self.assertEqual(len(vb_rows), 2)
            with gzip.open(ts.passenger_path, "rt", encoding="utf-8") as pf:
                p_rows = list(csv.DictReader(pf))
            self.assertEqual(len(p_rows), 1)
            self.assertAlmostEqual(float(p_rows[0]["spatial_detour_ratio"]), 1.2, places=3)
            self.assertEqual(p_rows[0]["max_coriders"], "1")


if __name__ == "__main__":
    unittest.main()
