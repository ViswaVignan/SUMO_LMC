"""
Unit tests for Phase 1B (Map-generic Layer-2 TransferOverlayRouter, TopoScan Matched-M,
Markov-1 + Constrained Beam Search, Spatial-BPE, and Unified 5-Method Offline Benchmark).
All tests execute purely with Python + NumPy without requiring PyTorch or SUMO installed.
"""

import csv
import json
import os
import py_compile
import sys
import tempfile
import unittest

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from sumo_lmc.corridor_geometry import (
    build_station_indexed_transfer_overlay,
    evaluate_bin_reachability,
)
from sumo_lmc.transfer_overlay import TransferOverlayRouter
from sumo_lmc import train_soft_routes
from sumo_lmc.gct_lm.baselines import (
    EOS_TOKEN,
    Markov1Baseline,
    SpatialBPEBaseline,
    export_baseline_artifacts,
    select_corridors_greedy_set_cover,
)
from sumo_lmc.gct_lm.benchmark_comparison import (
    audit_routes_from_geometry,
    evaluate_empirical_reachability_from_geometry,
    export_benchmark_tables,
)

PHASE1B_FILES = [
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/transfer_overlay.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/train_soft_routes.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/baselines.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/benchmark_comparison.py"),
    os.path.abspath(__file__),
]


def _make_straight_corridor(prefix: str, coords_xy, seg_len_m: float = 250.0):
    edges = []
    lengths = {}
    midpoints = {}
    for idx, (x, y) in enumerate(coords_xy):
        eid = f"{prefix}_e{idx}"
        edges.append(eid)
        lengths[eid] = float(seg_len_m)
        midpoints[eid] = (float(x), float(y))
    return edges, lengths, midpoints


class TestPhase1B(unittest.TestCase):
    def test_py_compile_all_phase1b_files(self):
        for fpath in PHASE1B_FILES:
            self.assertTrue(os.path.exists(fpath), f"Missing file: {fpath}")
            py_compile.compile(fpath, doraise=True)

    def test_transfer_overlay_router_direct_transfer_and_disable_flag(self):
        # Corridor 0 (Northbound x=0, y=0..2000m)
        nb_e, nb_l, nb_m = _make_straight_corridor("nb", [(0.0, k * 250.0) for k in range(9)])
        # Corridor 1 (Eastbound y=1000, x=100..2100m)
        eb_e, eb_l, eb_m = _make_straight_corridor("eb", [(100.0 + k * 250.0, 1000.0) for k in range(9)])

        edge_lengths = {**nb_l, **eb_l}
        edge_midpoints = {**nb_m, **eb_m}
        routes_dict = {str(b): ([nb_e, eb_e] if b == 8 else []) for b in range(48)}
        overlay_dict = {
            str(b): build_station_indexed_transfer_overlay(routes_dict[str(b)], edge_lengths, edge_midpoints)
            for b in range(48)
        }

        router = TransferOverlayRouter(
            routes_json_path=routes_dict,
            overlay_json_path=overlay_dict,
            net_xml_path=None,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
        )

        # 1. Direct 1-hop forward vs backward
        res_dir = router.route_passenger((0.0, 100.0), (0.0, 1750.0), time_bin=8)
        self.assertEqual(res_dir["mode"], "direct")
        self.assertEqual(res_dir["trunk_id"], 0)
        self.assertLess(res_dir["board_station_idx"], res_dir["alight_station_idx"])

        res_back = router.route_passenger((0.0, 1750.0), (0.0, 100.0), time_bin=8)
        self.assertEqual(res_back["mode"], "fallback")

        # 2. Valid 2-hop transfer vs allow_transfers=False
        res_xf = router.route_passenger((0.0, 100.0), (1850.0, 1000.0), time_bin=8, allow_transfers=True)
        self.assertEqual(res_xf["mode"], "transfer")
        self.assertEqual(res_xf["hop1_trunk"], 0)
        self.assertEqual(res_xf["hop2_trunk"], 1)
        self.assertLess(res_xf["board_station_idx"], res_xf["transfer_egress_station_idx"])
        self.assertLess(res_xf["transfer_access_station_idx"], res_xf["alight_station_idx"])

        res_no_xf = router.route_passenger((0.0, 100.0), (1850.0, 1000.0), time_bin=8, allow_transfers=False)
        self.assertEqual(res_no_xf["mode"], "fallback")

        # 3. Leg-1 backward rejected
        res_l1_back = router.route_passenger((0.0, 1600.0), (1850.0, 1000.0), time_bin=8)
        self.assertEqual(res_l1_back["mode"], "fallback")

        # 4. Census agreement with corridor_geometry.evaluate_bin_reachability
        trips = [
            {"origin_xy": (0.0, 100.0), "dest_xy": (0.0, 1750.0)},     # direct
            {"origin_xy": (0.0, 100.0), "dest_xy": (1850.0, 1000.0)},  # transfer
            {"origin_xy": (0.0, 1600.0), "dest_xy": (1850.0, 1000.0)}, # Leg-1 backward -> fallback
        ]
        census = router.evaluate_reachability_census(trips, time_bin=8, allow_transfers=True)
        geom_reach = evaluate_bin_reachability(
            corridors=[nb_e, eb_e],
            overlay_bin=overlay_dict["8"],
            orig_xy=np.array([t["origin_xy"] for t in trips], dtype=np.float32),
            dest_xy=np.array([t["dest_xy"] for t in trips], dtype=np.float32),
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
        )
        self.assertEqual(census["direct_trips"], geom_reach["direct_trips"])
        self.assertEqual(census["transfer_trips"], geom_reach["transfer_trips"])
        self.assertEqual(census["fallback_trips"], geom_reach["fallback_trips"])

        # 5. Multi-hub preservation: weaving corridors meet near y=750 (Hub 1) and y=2250 (Hub 2)
        #    Passenger boarding at y=1250 (past Hub 1!) must still transfer at Hub 2.
        w1_coords = [(0.0, k * 250.0) for k in range(13)]  # y=0..3000 along x=0
        # w2 crosses near y=750, swings out to x=1500 at y=1500, comes back near x=100,y=2250, then continues East!
        w2_coords = [
            (100.0, 500.0), (100.0, 750.0), (900.0, 1000.0), (1500.0, 1500.0),
            (900.0, 2000.0), (100.0, 2250.0), (900.0, 2500.0), (1700.0, 2750.0), (2500.0, 3000.0)
        ]
        w1_e, w1_l, w1_m = _make_straight_corridor("w1", w1_coords)
        w2_e, w2_l, w2_m = _make_straight_corridor("w2", w2_coords, seg_len_m=800.0)
        w_len = {**w1_l, **w2_l}
        w_mid = {**w1_m, **w2_m}
        w_ov = build_station_indexed_transfer_overlay([w1_e, w2_e], w_len, w_mid, max_walk_distance_m=400.0)
        pair_hubs = [h for h in w_ov["transfer_edges"] if h["from_trunk"] == 0 and h["to_trunk"] == 1]
        self.assertGreaterEqual(len(pair_hubs), 2)

        w_router = TransferOverlayRouter(
            routes_json_path={"0": [w1_e, w2_e]},
            overlay_json_path={"0": w_ov},
            net_xml_path=None,
            edge_lengths=w_len,
            edge_midpoints=w_mid,
        )
        # Board w1 at y=1500 (past Hub 1 y=750!), dest at w2 terminus (2500, 3000) via Hub 2 at (0,2250)->(100,2250)
        res_hub2 = w_router.route_passenger((0.0, 1500.0), (2500.0, 3000.0), time_bin=0)
        self.assertEqual(res_hub2["mode"], "transfer")
        self.assertGreaterEqual(res_hub2["transfer_egress_station_idx"], 8)

    def test_markov1_baseline_probabilities_validation_and_beam_search(self):
        # Directed 10-edge chain e0..e9 with extra branch edge b0..b2
        # e0..e9 each 250m (total 2.5km >= 1.5km)
        coords = [(k * 250.0, 0.0) for k in range(10)]
        edges, lengths, midpoints = _make_straight_corridor("m", coords, seg_len_m=250.0)
        branch_e, branch_l, branch_m = _make_straight_corridor("br", [(1000.0, 250.0), (1000.0, 500.0)], seg_len_m=250.0)
        edge_lengths = {**lengths, **branch_l}
        edge_midpoints = {**midpoints, **branch_m}

        all_edges = edges + branch_e
        token2edge = {3 + i: eid for i, eid in enumerate(all_edges)}
        edge2token = {eid: 3 + i for i, eid in enumerate(all_edges)}

        legal_transitions = {t: {EOS_TOKEN} for t in token2edge}
        for i in range(len(edges) - 1):
            legal_transitions[edge2token[edges[i]]].add(edge2token[edges[i + 1]])
        # Junction branches out from m_e3 to br_e0 as alternative low-freq turn
        legal_transitions[edge2token["m_e3"]].add(edge2token["br_e0"])
        legal_transitions[edge2token["br_e0"]].add(edge2token["br_e1"])

        main_tokens = [1] + [edge2token[e] for e in edges] + [EOS_TOKEN]
        alt_tokens = [1] + [edge2token[e] for e in edges[:4]] + [edge2token["br_e0"], edge2token["br_e1"], EOS_TOKEN]

        tokenized_dict = {str(s): [] for s in range(96)}
        for b in (8, 9, 56):
            for _ in range(25):
                tokenized_dict[str(b)].append({
                    "tokens": list(main_tokens),
                    "origin_xy": (50.0, 0.0),
                    "dest_xy": (2200.0, 0.0),
                })
            for _ in range(3):
                tokenized_dict[str(b)].append({
                    "tokens": list(alt_tokens),
                    "origin_xy": (50.0, 0.0),
                    "dest_xy": (1000.0, 500.0),
                })

        mk = Markov1Baseline().fit(tokenized_dict, split_seed=42)
        valid_next = sorted(legal_transitions[edge2token["m_e3"]])
        log_probs = mk.transition_log_probs(edge2token["m_e3"], valid_next, time_bin=8, day_type=0)
        probs = np.exp(log_probs)
        self.assertAlmostEqual(float(probs.sum()), 1.0, places=6)
        self.assertTrue(np.all(np.isfinite(log_probs)))

        val_metrics = mk.evaluate_validation(legal_transitions)
        self.assertGreater(val_metrics["val_road_transitions"], 0)
        self.assertLess(val_metrics["markov_val_ppl"], val_metrics["uniform_legal_val_ppl"])

        corr = mk.extract_corridor(
            seed_token=edge2token["m_e0"],
            time_bin=8,
            day_type=0,
            legal_transitions=legal_transitions,
            token2edge=token2edge,
            beam_width=5,
            max_steps=20,
            length_penalty=0.7,
        )
        self.assertIsNotNone(corr)
        self.assertEqual(len(corr), len(set(corr)))  # loop-free
        for i in range(len(corr) - 1):
            self.assertIn(edge2token[corr[i + 1]], legal_transitions[edge2token[corr[i]]])
        self.assertGreaterEqual(sum(edge_lengths[e] for e in corr) / 1000.0, 1.5)

        wkday_r, wknd_r = mk.extract_all_bins(
            tokenized_dict=tokenized_dict,
            token2edge=token2edge,
            legal_transitions=legal_transitions,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            min_length_km=1.5,
        )
        self.assertTrue(len(wkday_r["8"]) >= 1)
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_baseline_artifacts(
                output_dir=tmpdir,
                prefix_name="dynamic_soft_routes_markov",
                weekday_routes=wkday_r,
                weekend_routes=wknd_r,
                tokenized_dict=tokenized_dict,
                edge_lengths=edge_lengths,
                edge_midpoints=edge_midpoints,
            )
            self.assertTrue(os.path.exists(res["routes_file"]))
            self.assertTrue(os.path.exists(res["weekday_overlay_file"]))

    def test_spatial_bpe_incremental_merges_and_continuity(self):
        # Overlapping repeat edge case + normal corridor paths
        coords = [(k * 250.0, 0.0) for k in range(8)]
        edges, edge_lengths, edge_midpoints = _make_straight_corridor("bpe", coords, seg_len_m=250.0)
        valid_adj = {(edges[i], edges[i + 1]) for i in range(len(edges) - 1)}

        paths = (
            [list(edges) for _ in range(10)]
            + [["bpe_e0", "bpe_e0", "bpe_e0"] for _ in range(4)]
            + [[f"u_e{i}" for i in range(8)]]  # 1-off unique trip (freq=1 < min_pair_freq=3)
        )
        u_lengths = {**edge_lengths, **{f"u_e{i}": 250.0 for i in range(8)}}
        cands = SpatialBPEBaseline.extract_slice_candidates(
            edge_paths=paths,
            edge_lengths=u_lengths,
            min_length_km=1.5,
            max_merges=50,
            min_pair_freq=3,
        )
        self.assertTrue(len(cands) >= 1)
        # Bug 8 regression: unique 1-off raw trips must NOT be dumped directly as BPE candidates
        self.assertNotIn([f"u_e{i}" for i in range(8)], cands)
        for corr in cands:
            self.assertEqual(len(corr), len(set(corr)))  # strictly loop-free
            self.assertGreaterEqual(sum(u_lengths[e] for e in corr) / 1000.0, 1.5)
            for i in range(len(corr) - 1):
                self.assertIn((corr[i], corr[i + 1]), valid_adj)

        # Greedy set cover avoids redundant duplicates
        selected, _ = select_corridors_greedy_set_cover(
            candidate_corridors=cands + [cands[0]],
            orig_xy=np.array([[50.0, 0.0]] * 5, dtype=np.float32),
            dest_xy=np.array([[1700.0, 0.0]] * 5, dtype=np.float32),
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            min_length_km=1.5,
            jaccard_threshold=0.70,
            max_trunks=5,
        )
        self.assertEqual(len(selected), 1)

    def test_toposcan_matched_m_and_cpu_cap(self):
        self.assertEqual(train_soft_routes.MAX_CPU_WORKERS_HARD_CAP, 5)
        self.assertLessEqual(train_soft_routes.DEFAULT_NUM_WORKERS, 5)

        full_routes = {str(b): [[f"e{i}"] for i in range(10)] for b in range(48)}
        ref_routes = {str(b): [[f"ref{i}"] for i in range(3 if b % 2 == 0 else 6)] for b in range(48)}
        matched = train_soft_routes.match_corridor_counts_per_bin(full_routes, ref_routes)
        for b in range(48):
            expected_len = 3 if b % 2 == 0 else 6
            self.assertEqual(len(matched[str(b)]), expected_len)
            self.assertEqual(matched[str(b)], full_routes[str(b)][:expected_len])

        matched_fallback = train_soft_routes.match_corridor_counts_per_bin(full_routes, None, fallback_max_trunks=4)
        self.assertEqual(len(matched_fallback["0"]), 4)

    def test_benchmark_comparison_dynamic_counts_and_csv_export(self):
        bench_path = os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/benchmark_comparison.py")
        with open(bench_path, encoding="utf-8") as bf:
            src = bf.read()
        self.assertNotIn("150681", src)
        self.assertNotIn("75,340", src)
        self.assertNotIn("75,341", src)
        self.assertIn('default="val"', src)

        nb_e, nb_l, nb_m = _make_straight_corridor("nb", [(0.0, k * 250.0) for k in range(8)])
        outgoing = {nb_e[i]: {nb_e[i + 1]} for i in range(len(nb_e) - 1)}
        routes_dict = {str(b): ([nb_e] if b == 8 else []) for b in range(48)}
        overlay_dict = {"8": build_station_indexed_transfer_overlay([nb_e], nb_l, nb_m)}
        trips_by_slice = {
            "8": [{"origin_xy": (0.0, 50.0), "dest_xy": (0.0, 1650.0)}] * 4,
            "56": [{"origin_xy": (0.0, 50.0), "dest_xy": (0.0, 1650.0)}] * 2,
        }

        audit = audit_routes_from_geometry(routes_dict, nb_l, outgoing_map=outgoing)
        self.assertEqual(audit["continuity_pct"], 100.0)
        self.assertEqual(audit["total_trunks"], 1)

        reach_wk = evaluate_empirical_reachability_from_geometry(
            routes_dict, overlay_dict, trips_by_slice, nb_l, nb_m, is_weekend=False
        )
        self.assertEqual(reach_wk["evaluated_trips"], 4)
        self.assertEqual(reach_wk["avg_direct_cov_pct"], 100.0)

        with tempfile.TemporaryDirectory() as tmpdir:
            row = {
                "method_key": "gct_lm",
                "display_name": "GCT-LM (Proposed)",
                "day_type": "weekday",
                "evaluated_trips": reach_wk["evaluated_trips"],
                "total_trunks": audit["total_trunks"],
                "avg_trunks_per_bin": audit["avg_trunks_per_bin"],
                "active_bins": audit["active_bins"],
                "continuity_pct": audit["continuity_pct"],
                "avg_length_km": audit["avg_length_km"],
                "max_length_km": audit["max_length_km"],
                "avg_edge_depth": audit["avg_edge_depth"],
                "unique_edges_covered": audit["unique_edges_covered"],
                "avg_transfer_links_per_bin": reach_wk["avg_transfer_links_per_bin"],
                "avg_direct_cov_pct": reach_wk["avg_direct_cov_pct"],
                "avg_transfer_boost_pct": reach_wk["avg_transfer_boost_pct"],
                "avg_total_reach_pct": reach_wk["avg_total_reach_pct"],
            }
            json_p, csv_p = export_benchmark_tables([row], out_dir=tmpdir)
            self.assertTrue(os.path.exists(json_p))
            self.assertTrue(os.path.exists(csv_p))
            with open(csv_p, encoding="utf-8") as cf:
                rows_read = list(csv.DictReader(cf))
            self.assertEqual(len(rows_read), 1)
            self.assertEqual(rows_read[0]["method_key"], "gct_lm")


if __name__ == "__main__":
    unittest.main()
