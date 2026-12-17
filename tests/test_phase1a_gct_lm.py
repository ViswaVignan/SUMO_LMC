"""
Unit & static verification tests for Phase 1A (GCT-LM fixes & map-generic corridor geometry).
Runs core NumPy/pure-Python tests on any machine (including laptop without torch/SUMO)
and executes full PyTorch/GCTLM/beam-search/TopoMask tests when torch/networkx/sumolib are installed.
"""

import ast
import importlib.util
import math
import os
import py_compile
import sys
import unittest

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from sumo_lmc.corridor_geometry import (
    DEFAULT_WALK_SPEED_MPS,
    build_station_indexed_transfer_overlay,
    compute_corridor_demand_metadata,
    compute_polyline_midpoint,
    evaluate_bin_reachability,
    evaluate_direct_coverage_mask,
    load_boundary_config,
    points_in_polygon,
    sample_corridor_stations,
    split_tokenized_dict,
)

HAS_TORCH = importlib.util.find_spec("torch") is not None
HAS_NX = importlib.util.find_spec("networkx") is not None
HAS_SUMOLIB = importlib.util.find_spec("sumolib") is not None

PHASE1A_FILES = [
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/corridor_geometry.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/__init__.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/model.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/topo_mask.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/dataset.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/beam_search.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/train.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/run_pipeline.py"),
    os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/verify.py"),
    os.path.abspath(__file__),
]


def _make_straight_corridor(prefix: str, coords_xy, seg_len_m: float = 100.0):
    """Creates synthetic corridor edges, lengths, and midpoints along given waypoints."""
    edges = []
    lengths = {}
    midpoints = {}
    for idx, (x, y) in enumerate(coords_xy):
        eid = f"{prefix}_e{idx}"
        edges.append(eid)
        lengths[eid] = float(seg_len_m)
        midpoints[eid] = (float(x), float(y))
    return edges, lengths, midpoints


class TestPhase1ACore(unittest.TestCase):
    def test_py_compile_all_phase1a_files(self):
        for fpath in PHASE1A_FILES:
            self.assertTrue(os.path.exists(fpath), f"Missing file: {fpath}")
            py_compile.compile(fpath, doraise=True)

    def test_harmonic_math_periodicity_and_midnight_continuity(self):
        # Verify the exact integer diurnal formula implemented in HarmonicTimeEmbedding (model.py)
        num_bins = 48
        num_harmonics = 16
        bins = np.arange(num_bins * 2, dtype=np.float64)[:, None]  # test b and b+48
        freqs = np.arange(1, num_harmonics + 1, dtype=np.float64)[None, :]
        angles = (2.0 * math.pi / float(num_bins)) * (bins * freqs)
        basis = np.empty((num_bins * 2, 2 * num_harmonics), dtype=np.float64)
        basis[:, 0::2] = np.sin(angles)
        basis[:, 1::2] = np.cos(angles)

        # Exact circular 24-hour periodicity: phi(b + 48) == phi(b)
        max_period_err = float(np.max(np.abs(basis[48:] - basis[:48])))
        self.assertLess(max_period_err, 1e-12)

        # Uniform circular step distance across midnight: ||phi(47) - phi(0)|| == ||phi(b) - phi(b+1)||
        adj_dists = [float(np.linalg.norm(basis[(b + 1) % 48] - basis[b])) for b in range(48)]
        midnight_dist = adj_dists[47]
        for d in adj_dists:
            self.assertAlmostEqual(d, midnight_dist, places=10)

        # Confirm model.py actually defines HarmonicTimeEmbedding with this exact num_bins periodicity
        with open(os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/model.py"), encoding="utf-8") as mf:
            model_src = mf.read()
        self.assertIn("2.0 * math.pi / float(self.num_bins)", model_src)
        self.assertNotIn("(num_bins * (d_model // 2))", model_src)

    def test_boundary_polygon_config(self):
        cfg_path = os.path.join(PROJECT_ROOT, "configs/manhattan_boundary.json")
        cfg = load_boundary_config(cfg_path)
        self.assertEqual(cfg["name"], "manhattan")
        self.assertEqual(cfg["max_snap_distance_m"], 250.0)

        # Times Square, Wall Street, Upper West Side (inside Manhattan)
        # Downtown Brooklyn, LIC Queens, Hoboken NJ (outside Manhattan)
        lons = np.array([-73.9855, -74.0090, -73.9754, -73.9857, -73.9442, -74.0324])
        lats = np.array([40.7580, 40.7074, 40.7870, 40.6928, 40.7447, 40.7440])
        inside = points_in_polygon(lons, lats, cfg["polygon_lon_lat"])
        self.assertListEqual(inside.tolist(), [True, True, True, False, False, False])

    def test_polyline_midpoint_and_station_sampling(self):
        # 2-point straight edge: old shape[len(shape)//2] returned endpoint (100, 0) instead of (50, 0)
        mid = compute_polyline_midpoint([(0.0, 0.0), (100.0, 0.0)])
        self.assertEqual(mid, (50.0, 0.0))

        # Corridor of 6 edges x 100m = 500m from edge 0 to edge 5
        coords = [(i * 100.0, 0.0) for i in range(6)]
        corridor, lengths, midpoints = _make_straight_corridor("c", coords, seg_len_m=100.0)
        stns = sample_corridor_stations(corridor, lengths, midpoints, spacing_m=250.0)
        # Station 0 at e0, then at e3 (accumulated 300m >= 250m), plus final terminus e5
        self.assertEqual([s["edge_id"] for s in stns], ["c_e0", "c_e3", "c_e5"])
        self.assertEqual([s["station_idx"] for s in stns], [0, 1, 2])
        self.assertGreaterEqual(stns[-1]["cum_dist_m"], 500.0)

    def test_direct_coverage_strict_forward_progression(self):
        coords = [(i * 250.0, 0.0) for i in range(6)]  # 0..1250m Eastward
        corridor, lengths, midpoints = _make_straight_corridor("east", coords, seg_len_m=250.0)
        stns = sample_corridor_stations(corridor, lengths, midpoints, spacing_m=250.0)

        orig_xy = np.array([
            [100.0, 50.0],    # Forward: West -> East
            [1150.0, 50.0],   # Backward: East -> West
            [500.0, 900.0],   # Out of 500m catchment
        ], dtype=np.float32)
        dest_xy = np.array([
            [1150.0, 50.0],
            [100.0, 50.0],
            [1000.0, 900.0],
        ], dtype=np.float32)

        covered, _, _ = evaluate_direct_coverage_mask(stns, orig_xy, dest_xy, catchment_radius_m=500.0)
        self.assertListEqual(covered.tolist(), [True, False, False])

    def test_station_indexed_transfer_overlay_and_2hop_reachability(self):
        # Corridor 0 (Northbound Ave along x=0, y=0..2000m every 250m)
        nb_coords = [(0.0, k * 250.0) for k in range(9)]
        nb_edges, nb_len, nb_mid = _make_straight_corridor("nb", nb_coords, seg_len_m=250.0)

        # Corridor 1 (Eastbound Crosstown along y=1000, x=100..2100m every 250m)
        eb_coords = [(100.0 + k * 250.0, 1000.0) for k in range(9)]
        eb_edges, eb_len, eb_mid = _make_straight_corridor("eb", eb_coords, seg_len_m=250.0)

        edge_lengths = {**nb_len, **eb_len}
        edge_midpoints = {**nb_mid, **eb_mid}
        corridors = [nb_edges, eb_edges]

        overlay = build_station_indexed_transfer_overlay(
            corridors=corridors,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            max_walk_distance_m=400.0,
            walk_speed_mps=DEFAULT_WALK_SPEED_MPS,
            station_spacing_m=250.0,
        )

        # Must find transfer NB -> EB near (0, 1000) <-> (100, 1000) with u_xfer > 0 and v_xfer < K-1
        nb_to_eb = [e for e in overlay["transfer_edges"] if e["from_trunk"] == 0 and e["to_trunk"] == 1]
        self.assertTrue(len(nb_to_eb) >= 1)
        hub = nb_to_eb[0]
        self.assertGreater(hub["from_station_idx"], 0)
        self.assertLess(hub["to_station_idx"], len(eb_edges) - 1)
        self.assertAlmostEqual(hub["walk_distance_m"], 100.0, places=1)
        self.assertAlmostEqual(hub["walk_time_s"], round(100.0 / DEFAULT_WALK_SPEED_MPS, 1), places=1)

        # Test trips:
        # 0: Valid 2-hop L-shaped trip: (0, 100) -> (1850, 1000) (forward on NB to y=1000, forward on EB to x=1850)
        # 1: Invalid Leg-1 backward: board near (0, 1600) (> hub y=1000) -> dest (1850, 1000)
        # 2: Invalid Leg-2 backward: board near (0, 100) -> dest (150, 1600) not reachable Eastward past v_xfer
        # 3: Excessive circuity U-turn: orig (50, 100) on NB? Wait: orig (0, 50) -> NB up to 1000 -> dest (120, 900)
        #    Direct dist ~858m -> max allowed 1.8 * 1.25 * 858 = 1930, so try short orig (0, 100) -> dest (100, 100) covered 1-hop;
        #    for U-turn, make corridor pair where travel >> 1.8x direct: orig (0, 50) -> NB up to y=1000 -> walk 100 -> EB back? (Wait EB goes east)
        orig_xy = np.array([
            [0.0, 100.0],
            [0.0, 1600.0],
            [0.0, 100.0],
        ], dtype=np.float32)
        dest_xy = np.array([
            [1850.0, 1000.0],
            [1850.0, 1000.0],
            [50.0, 1450.0],  # Wait: within 500m of NB(0, 1250)? Use y=1550 near EB? Use (60, 1600) no EB station
        ], dtype=np.float32)
        # Make trip 2 dest near NB? No, test Leg-2 backward by having EB hub near x=100 and placing dest west of it?
        # Even cleaner: place hub on Corridor B station 3 (x=850) -> dest at (600, 1000) would violate v_xfer < v_alight!
        # Let's add a second transfer test on an offset corridor for circuity & Leg-2 backward separately below.
        res = evaluate_bin_reachability(
            corridors=corridors,
            overlay_bin=overlay,
            orig_xy=orig_xy[:2],
            dest_xy=dest_xy[:2],
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
        )
        # Trip 0 succeeds via 2-hop transfer; Trip 1 is blocked (backward on Leg 1)
        self.assertEqual(res["direct_trips"], 0)
        self.assertEqual(res["transfer_trips"], 1)
        self.assertEqual(res["fallback_trips"], 1)

        # Dedicated test for Leg-2 backward rejection AND 1.8x circuity cap
        # Corridor A goes North (0,0)->(0,2000); Corridor B crosses Westward/Northward or starts West of hub:
        # Here Corridor C goes East (0, 1000) -> (2000, 1000) with hub at c_e4 (x=1000, u/v=4),
        # and A goes North (1000, 0) -> (1000, 2000) crossing C at (1000, 1000).
        a_coords = [(1000.0, k * 250.0) for k in range(9)]
        c_coords = [(k * 250.0, 1000.0) for k in range(9)]
        a_edges, a_len, a_mid = _make_straight_corridor("a", a_coords, seg_len_m=250.0)
        c_edges, c_len, c_mid = _make_straight_corridor("c", c_coords, seg_len_m=250.0)
        ov2 = build_station_indexed_transfer_overlay([a_edges, c_edges], {**a_len, **c_len}, {**a_mid, **c_mid})
        # Hub is at (1000, 1000): a_idx=4, c_idx=4.
        # Dest at (300, 1000) can alight on C at stations 0..3 (<4) -> violates v_xfer < v_alight!
        res_leg2_back = evaluate_bin_reachability(
            corridors=[a_edges, c_edges],
            overlay_bin=ov2,
            orig_xy=np.array([[1000.0, 100.0]], dtype=np.float32),
            dest_xy=np.array([[300.0, 1000.0]], dtype=np.float32),
            edge_lengths={**a_len, **c_len},
            edge_midpoints={**a_mid, **c_mid},
        )
        self.assertEqual(res_leg2_back["transfer_trips"], 0)

        # Test rational circuity cap: U-bend A goes North (0,0)->(0,2000), D goes South (100,2000)->(100,0)
        # Hub at y=2000 (station 8 -> station 0). Orig (0, 100) to Dest (100, 100) is outside 1-hop?
        # Wait: A and D are 100m apart so A doesn't cover D? No, wait: catchment=500m would cover A directly if same trunk.
        # Put Orig (0, 100) to Dest (700, 100) -> direct dist ~ 700m, U-turn travel = 1900 + 1900 > 1.8 * 1.25 * 700!
        # Let D start at (100, 2000) -> go south-east (100, 1750)..(700, 100): U-turn distance >> 1.8x direct.
        u1_coords = [(0.0, k * 250.0) for k in range(9)]  # (0,0) -> (0,2000)
        u2_coords = [(100.0 + k * 75.0, 2000.0 - k * 237.5) for k in range(9)]  # (100,2000) -> (700,100)
        u1_e, u1_l, u1_m = _make_straight_corridor("u1", u1_coords, seg_len_m=250.0)
        u2_e, u2_l, u2_m = _make_straight_corridor("u2", u2_coords, seg_len_m=250.0)
        ov_u = build_station_indexed_transfer_overlay([u1_e, u2_e], {**u1_l, **u2_l}, {**u1_m, **u2_m})
        res_u = evaluate_bin_reachability(
            corridors=[u1_e, u2_e],
            overlay_bin=ov_u,
            orig_xy=np.array([[0.0, 100.0]], dtype=np.float32),
            dest_xy=np.array([[700.0, 100.0]], dtype=np.float32),
            edge_lengths={**u1_l, **u2_l},
            edge_midpoints={**u1_m, **u2_m},
            max_circuity_ratio=1.8,
        )
        self.assertEqual(res_u["transfer_trips"], 0)

    def test_demand_index_metadata_rollover(self):
        # Bin 47 trunk order reversed relative to Bin 0 -> spatial matcher must still match correctly
        nb_coords = [(0.0, k * 250.0) for k in range(6)]
        sb_coords = [(3000.0, k * 250.0) for k in range(6)]
        nb_e, nb_l, nb_m = _make_straight_corridor("nb", nb_coords, seg_len_m=250.0)
        sb_e, sb_l, sb_m = _make_straight_corridor("sb", sb_coords, seg_len_m=250.0)

        routes_by_bin = {str(b): [nb_e, sb_e] for b in range(48)}
        routes_by_bin["0"] = [sb_e, nb_e]  # Reversed order at bin 0 (next bin after 47)

        trips_by_bin = {str(b): [] for b in range(48)}
        trips_by_bin["47"] = [{"origin_xy": (0.0, 100.0), "dest_xy": (0.0, 1100.0)}] * 4
        trips_by_bin["0"] = [{"origin_xy": (3000.0, 100.0), "dest_xy": (3000.0, 1100.0)}] * 6

        meta = compute_corridor_demand_metadata(
            routes_by_bin=routes_by_bin,
            trips_by_bin=trips_by_bin,
            edge_lengths={**nb_l, **sb_l},
            edge_midpoints={**nb_m, **sb_m},
            raw_bin_counts={"47": 400, "0": 600},
        )
        bin47_corrs = meta["bins"]["47"]["corridors"]
        # trunk 0 in bin 47 (nb_e) must match trunk 1 in bin 0 (nb_e), NOT index 0 (sb_e)
        self.assertEqual(bin47_corrs[0]["next_bin_matched_trunk_id"], 1)
        self.assertAlmostEqual(bin47_corrs[0]["next_bin_spatial_similarity"], 1.0, places=3)
        self.assertEqual(bin47_corrs[1]["next_bin_matched_trunk_id"], 0)
        self.assertAlmostEqual(bin47_corrs[1]["next_bin_aligned_expected_demand"], 600.0, places=1)

    def test_blizzard_days_excluded_not_misclassified(self):
        # Parse dataset.py constants safely even on environments without networkx/sumolib
        ds_path = os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/dataset.py")
        with open(ds_path, encoding="utf-8") as df:
            src = df.read()
        tree = ast.parse(src)
        assigns = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                assigns[node.targets[0].id] = node.value

        wknd_all = ast.literal_eval(assigns["JAN_2016_WEEKEND_DAYS_ALL"])
        blizzard = ast.literal_eval(assigns["JAN_2016_BLIZZARD_OUTLIER_DAYS"])
        self.assertEqual(blizzard, {23, 24})
        self.assertEqual(wknd_all - blizzard, {2, 3, 9, 10, 16, 17, 30, 31})
        # Verify exclusion happens before day_type classification
        idx_excl = src.index("if day in active_exclude_days:")
        idx_dtype = src.index("day_type = 1 if day in JAN_2016_WEEKEND_DAYS_ALL else 0")
        self.assertLess(idx_excl, idx_dtype)

    def test_bos_length_normalization(self):
        bs_path = os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/beam_search.py")
        with open(bs_path, encoding="utf-8") as bf:
            src = bf.read()
        self.assertIn("beams = [(0.0, [BOS_TOKEN, seed_token])]", src)
        tree = ast.parse(src)
        fn_node = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "compute_length_normalized_score"
        )
        ns = {}
        exec(compile(ast.Module(body=[fn_node], type_ignores=[]), bs_path, "exec"), ns)
        fn = ns["compute_length_normalized_score"]

        # [BOS, e1, e2] has 3 tokens -> road_len = 2 -> divide by 2**gamma
        self.assertAlmostEqual(fn(-4.0, 3, 0.7, has_bos=True), -4.0 / (2 ** 0.7), places=6)
        self.assertAlmostEqual(fn(-4.0, 3, 0.0, has_bos=True), -4.0, places=6)

    def test_canonical_split_and_topo_masked_no_nan(self):
        # Verify canonical integer slice order & disjoint 90/10 split
        tok_dict = {
            "10": [{"tokens": [1, 10, 11, 2], "id": i} for i in range(15)],
            "2": [{"tokens": [1, 3, 4, 2], "id": 100 + i} for i in range(15)],
        }
        tr_a, va_a = split_tokenized_dict(tok_dict, split_seed=42)
        tr_b, va_b = split_tokenized_dict(tok_dict, split_seed=42)
        self.assertEqual(tr_a, tr_b)
        self.assertEqual(va_a, va_b)
        tr_ids = {x["id"] for k in tr_a for x in tr_a[k]}
        va_ids = {x["id"] for k in va_a for x in va_a[k]}
        self.assertTrue(tr_ids.isdisjoint(va_ids))
        self.assertEqual(len(tr_ids) + len(va_ids), 30)
        self.assertEqual(len(va_ids), 3)

        # Bug 7 regression: (-inf) * 0.0 creates IEEE-754 NaN; masked_fill stays finite
        with open(os.path.join(PROJECT_ROOT, "src/sumo_lmc/gct_lm/train.py"), encoding="utf-8") as tf:
            train_src = tf.read()
        self.assertIn("c_log_probs.masked_fill(~gt_match[has_valid_gt], 0.0).sum(dim=1)", train_src)
        self.assertNotIn("(c_log_probs * gt_match[has_valid_gt].float())", train_src)

        c_log_probs = np.array([[-0.5, -1.2, -np.inf]], dtype=np.float64)
        gt_mask = np.array([[True, False, False]])
        safe_val = float(np.where(gt_mask, c_log_probs, 0.0).sum())
        self.assertTrue(math.isfinite(safe_val))
        self.assertAlmostEqual(safe_val, -0.5, places=6)


@unittest.skipUnless(HAS_TORCH, "PyTorch is not installed in this local environment")
class TestPhase1APyTorch(unittest.TestCase):
    def test_real_harmonic_time_embedding_and_ablations(self):
        import torch
        from sumo_lmc.gct_lm.model import ABLATION_CONFIGS, GCTLM, HarmonicTimeEmbedding

        emb = HarmonicTimeEmbedding(num_bins=48, d_model=64, num_harmonics=16)
        b0 = emb(torch.arange(48))
        b48 = emb(torch.arange(48, 96))
        self.assertLess(float((b48 - b0).abs().max().item()), 1e-6)

        # Equal neighbor spacing across midnight in the deterministic Fourier basis
        # (self.proj is an unconstrained learned linear map, so exact shift-invariance holds on harmonic_basis)
        hb = emb.harmonic_basis
        d_mid = float((hb[0] - hb[47]).norm().item())
        d_noon = float((hb[24] - hb[23]).norm().item())
        self.assertGreater(d_mid, 0.0)
        self.assertAlmostEqual(d_mid, d_noon, places=5)
        self.assertGreater(float((b0[0] - b0[47]).norm().item()), 0.0)

        input_ids = torch.tensor([
            [1, 5, 6, 7, 2],
            [1, 8, 9, 2, 0],
        ], dtype=torch.long)
        time_bins = torch.tensor([10, 47], dtype=torch.long)
        day_types = torch.tensor([0, 1], dtype=torch.long)

        for name in ("full", "no_harmonic_time", "no_day_type", "context_l1"):
            cfg = ABLATION_CONFIGS[name]
            model = GCTLM(
                vocab_size=32,
                d_model=32,
                n_heads=4,
                n_layers=2,
                d_ff=64,
                max_len=16,
                use_harmonic_time=cfg["use_harmonic_time"],
                use_day_type=cfg["use_day_type"],
                use_pos_embed=cfg["use_pos_embed"],
                context_window=cfg["context_window"],
            )
            model.train()
            loss = model.compute_loss(input_ids, time_bins, day_types)
            self.assertTrue(torch.isfinite(loss).item(), f"Non-finite loss for {name}")
            loss.backward()
            for pname, p in model.named_parameters():
                if p.grad is not None:
                    self.assertTrue(torch.isfinite(p.grad).all().item(), f"Non-finite grad in {name}:{pname}")

            # Config round-trip
            cloned = GCTLM.from_config(model.get_config())
            cloned.load_state_dict(model.state_dict())

        # Exact 1st-order Markov invariance for context_l1: changing pos 0 does not affect pos 2 prediction
        l1_cfg = ABLATION_CONFIGS["context_l1"]
        m_l1 = GCTLM(
            vocab_size=32,
            d_model=32,
            n_heads=4,
            n_layers=2,
            d_ff=64,
            max_len=16,
            use_harmonic_time=l1_cfg["use_harmonic_time"],
            use_day_type=l1_cfg["use_day_type"],
            use_pos_embed=l1_cfg["use_pos_embed"],
            context_window=l1_cfg["context_window"],
        )
        m_l1.eval()
        seq_a = torch.tensor([[1, 5, 6, 7, 2]], dtype=torch.long)
        seq_b = torch.tensor([[14, 5, 6, 7, 2]], dtype=torch.long)
        with torch.no_grad():
            out_a = m_l1(seq_a, torch.tensor([5]), torch.tensor([0]))[0, 2, :]
            out_b = m_l1(seq_b, torch.tensor([5]), torch.tensor([0]))[0, 2, :]
        self.assertTrue(torch.allclose(out_a, out_b, atol=1e-6))

    @unittest.skipUnless(HAS_NX and HAS_SUMOLIB, "networkx and sumolib required for beam search test")
    def test_beam_search_prepends_bos(self):
        import torch
        from sumo_lmc.gct_lm.beam_search import ConstrainedBeamSearchExtractor

        recorded_inputs = []

        class DummyModel(torch.nn.Module):
            max_len = 32

            def forward(self, seq, time_bins, day_types=None):
                recorded_inputs.append(seq.detach().cpu().tolist())
                return torch.zeros((seq.shape[0], seq.shape[1], 10), dtype=torch.float32)

        class DummyEdge:
            def __init__(self, eid):
                self._id = eid

            def getID(self):
                return self._id

            def getLength(self):
                return 100.0

            def getShape(self):
                return [(0.0, 0.0), (100.0, 0.0)]

        class DummyNet:
            def getEdges(self):
                return [DummyEdge("e1"), DummyEdge("e2")]

        class DummyTokenizer:
            vocab_size = 5
            lscc_edges = ["e1", "e2"]
            edge2token = {"[PAD]": 0, "[BOS]": 1, "[EOS]": 2, "e1": 3, "e2": 4}
            token2edge = {0: "[PAD]", 1: "[BOS]", 2: "[EOS]", 3: "e1", 4: "e2"}
            net = DummyNet()

            def decode(self, tokens):
                return [self.token2edge[t] for t in tokens if t >= 3]

        class DummyMask:
            def get_legal_next_tokens(self, tok):
                return {3: [4, 2], 4: [2]}.get(tok, [2])

        extractor = ConstrainedBeamSearchExtractor(DummyModel(), DummyTokenizer(), DummyMask(), device="cpu")
        edges = extractor.extract_corridor("e1", time_bin=8, day_type=0, beam_width=2, max_steps=5)
        self.assertTrue(len(recorded_inputs) >= 1)
        self.assertEqual(recorded_inputs[0][0], [1, 3])  # [BOS_TOKEN, seed_token]
        self.assertIn("e1", edges)


if __name__ == "__main__":
    unittest.main()
