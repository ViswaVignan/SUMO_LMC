"""
train_soft_routes.py - Map-Generic TopoScan Baseline Corridor Extractor (Full & Matched-M)
Extracts arterial corridors across all 96 temporal slices (48 Weekday + 48 Weekend)
with hard <= 5 CPU worker cap, unified corridor_geometry.py station sampling and
Layer-2 station-indexed transfer overlay construction, plus spatially matched
demand-index metadata for both TopoScan (Full) and TopoScan (Matched-M).
"""

import os
import json
import time
import argparse
import multiprocessing
from typing import Dict, List, Optional

import numpy as np

try:
    import sumolib
except Exception:
    sumolib = None

try:
    from .corridor_geometry import (
        DEFAULT_CATCHMENT_RADIUS_M,
        DEFAULT_MAX_TRANSFER_WALK_M,
        DEFAULT_STATION_SPACING_M,
        DEFAULT_WALK_SPEED_MPS,
        build_station_indexed_transfer_overlay,
        compute_corridor_demand_metadata,
        evaluate_direct_coverage_mask,
        extract_edge_geometry_from_net,
        sample_corridor_stations,
        split_tokenized_dict,
    )
except ImportError:
    from corridor_geometry import (
        DEFAULT_CATCHMENT_RADIUS_M,
        DEFAULT_MAX_TRANSFER_WALK_M,
        DEFAULT_STATION_SPACING_M,
        DEFAULT_WALK_SPEED_MPS,
        build_station_indexed_transfer_overlay,
        compute_corridor_demand_metadata,
        evaluate_direct_coverage_mask,
        extract_edge_geometry_from_net,
        sample_corridor_stations,
        split_tokenized_dict,
    )

# ==============================================================================
# PARAMETERS & HARDWARE LIMITS
# ==============================================================================
ALPHA = 5
MIN_TRUNK_LENGTH_KM = 1.5
CATCHMENT_RADIUS_M = DEFAULT_CATCHMENT_RADIUS_M
STATION_SPACING_M = DEFAULT_STATION_SPACING_M
MAX_CPU_WORKERS_HARD_CAP = 5
DEFAULT_NUM_WORKERS = min(max(1, multiprocessing.cpu_count()), 4)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
NET_PATH = os.path.join(ROOT_DIR, "configs", "manhattan_clean.net.xml")
CACHE_DIR = os.path.join(ROOT_DIR, "data", "gct_lm_cache")
VOCAB_PATH = os.path.join(CACHE_DIR, "vocab.json")
TRIPS_PATH = os.path.join(CACHE_DIR, "trips_month_tokenized.json")

_edge_lengths: Dict[str, float] = {}
_edge_midpoints: Dict[str, tuple] = {}


def init_worker(net_path: str):
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"
    if sumolib is None:
        raise ImportError("sumolib is required to run TopoScan worker processes.")
    global _edge_lengths, _edge_midpoints
    net = sumolib.net.readNet(net_path)
    _edge_lengths, _, _edge_midpoints = extract_edge_geometry_from_net(net)


def path_contains_seq(path: List[str], seq: List[str]) -> bool:
    if not seq:
        return False
    slen = len(seq)
    plen = len(path)
    for i in range(plen - slen + 1):
        if path[i:i + slen] == seq:
            return True
    return False


def get_trunk_length_km(trunk: List[str], edge_lengths: Dict[str, float] = None) -> float:
    lens = edge_lengths if edge_lengths is not None else _edge_lengths
    return sum(lens.get(eid, 0.0) for eid in trunk) / 1000.0


def match_corridor_counts_per_bin(
    full_routes_by_bin: Dict[str, List[List[str]]],
    reference_routes_by_bin: Optional[Dict[str, List[List[str]]]] = None,
    fallback_max_trunks: int = 28,
) -> Dict[str, List[List[str]]]:
    """
    Constructs TopoScan (Matched-M) by matching each bin's corridor count M_b
    to a reference corridor set (e.g., GCT-LM) or fallback_max_trunks.
    Because greedy submodular set cover orders trunks by marginal coverage gain,
    prefix slicing full_routes_by_bin[b][:M_b] yields the top-M_b non-redundant corridors.
    """
    matched: Dict[str, List[List[str]]] = {}
    for b in range(48):
        b_str = str(b)
        trunks = list(full_routes_by_bin.get(b_str, []))
        if reference_routes_by_bin is not None and b_str in reference_routes_by_bin:
            target_m = len(reference_routes_by_bin[b_str])
        else:
            target_m = int(fallback_max_trunks)
        matched[b_str] = trunks[:max(0, target_m)]
    return matched


def process_slice(slice_data):
    """
    Executes TopoScan frequent contiguous sequence extension + greedy set cover
    for a single temporal slice (using shared station sampling & catchment check).
    """
    slice_id, trips, token2edge, alpha, min_length_km, catchment_radius_m, max_full_trunks = slice_data
    if not trips:
        return slice_id, [], 0.0

    paths = [[token2edge[str(t)] for t in trip["tokens"][1:-1] if str(t) in token2edge] for trip in trips]
    orig_coords = np.array([t["origin_xy"] for t in trips], dtype=np.float32)
    dest_coords = np.array([t["dest_xy"] for t in trips], dtype=np.float32)

    edge_counts: Dict[str, int] = {}
    for p in paths:
        for e in p:
            edge_counts[e] = edge_counts.get(e, 0) + 1

    excluded_seeds = set()
    raw_trunks: List[List[str]] = []

    while True:
        cands = {e: c for e, c in edge_counts.items() if e not in excluded_seeds and c >= alpha}
        if not cands:
            break
        tar_edge = max(cands, key=cands.get)
        excluded_seeds.add(tar_edge)

        TK = [tar_edge]
        C = [p for p in paths if tar_edge in p]

        while True:
            in_counts: Dict[str, int] = {}
            out_counts: Dict[str, int] = {}
            slen = len(TK)
            tk_set = set(TK)
            for p in C:
                plen = len(p)
                for i in range(plen - slen + 1):
                    if p[i:i + slen] == TK:
                        if i > 0 and p[i - 1] not in tk_set:
                            in_counts[p[i - 1]] = in_counts.get(p[i - 1], 0) + 1
                        if i + slen < plen and p[i + slen] not in tk_set:
                            out_counts[p[i + slen]] = out_counts.get(p[i + slen], 0) + 1
                        break

            best_in = max(in_counts, key=in_counts.get) if in_counts else None
            best_out = max(out_counts, key=out_counts.get) if out_counts else None

            best_edge = None
            insert_first = False
            if best_in and best_out:
                if in_counts[best_in] >= out_counts[best_out]:
                    best_edge = best_in
                    insert_first = True
                else:
                    best_edge = best_out
            elif best_in:
                best_edge = best_in
                insert_first = True
            elif best_out:
                best_edge = best_out

            if not best_edge:
                break

            cand_TK = [best_edge] + TK if insert_first else TK + [best_edge]
            cand_C = [p for p in C if path_contains_seq(p, cand_TK)]
            if len(cand_C) >= alpha:
                TK = cand_TK
                C = cand_C
            else:
                break

        if get_trunk_length_km(TK) >= min_length_km:
            raw_trunks.append(TK)

    if not raw_trunks:
        return slice_id, [], 0.0

    coverage_masks = []
    for trunk in raw_trunks:
        stns = sample_corridor_stations(trunk, _edge_lengths, _edge_midpoints, spacing_m=STATION_SPACING_M)
        mask, _, _ = evaluate_direct_coverage_mask(
            stns, orig_coords, dest_coords, catchment_radius_m=catchment_radius_m
        )
        coverage_masks.append(mask)

    covered = np.zeros(len(trips), dtype=bool)
    selected_trunks = []
    selected_indices = set()
    limit = min(len(raw_trunks), int(max_full_trunks))

    for _ in range(limit):
        best_gain = 0
        best_idx = None
        for i, mask in enumerate(coverage_masks):
            if i in selected_indices:
                continue
            gain = int(np.count_nonzero(mask & (~covered)))
            if gain > best_gain:
                best_gain = gain
                best_idx = i

        if best_idx is None or best_gain == 0:
            break

        selected_indices.add(best_idx)
        selected_trunks.append(raw_trunks[best_idx])
        covered |= coverage_masks[best_idx]

    final_cov_pct = float(np.count_nonzero(covered)) / max(1, len(trips)) * 100.0
    return slice_id, selected_trunks, final_cov_pct


def build_transfer_overlay_for_routes(
    routes_by_bin: Dict[str, List[List[str]]],
    net=None,
    edge_lengths: Optional[Dict[str, float]] = None,
    edge_midpoints: Optional[Dict[str, tuple]] = None,
    max_walk_distance_m: float = DEFAULT_MAX_TRANSFER_WALK_M,
    walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
    station_spacing_m: float = STATION_SPACING_M,
) -> Dict[str, dict]:
    """Builds station-indexed Layer-2 transfer overlays using corridor_geometry.py."""
    if edge_lengths is None or edge_midpoints is None:
        if net is None:
            raise ValueError("Must provide net or (edge_lengths, edge_midpoints).")
        edge_lengths, _, edge_midpoints = extract_edge_geometry_from_net(net)

    overlay_by_bin: Dict[str, dict] = {}
    for b in range(48):
        b_str = str(b)
        trunks = routes_by_bin.get(b_str, [])
        overlay_by_bin[b_str] = build_station_indexed_transfer_overlay(
            corridors=trunks,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            max_walk_distance_m=max_walk_distance_m,
            walk_speed_mps=walk_speed_mps,
            station_spacing_m=station_spacing_m,
        )
    return overlay_by_bin


def _export_toposcan_variant(
    prefix_name: str,
    output_dir: str,
    weekday_routes: Dict[str, List[List[str]]],
    weekend_routes: Dict[str, List[List[str]]],
    weekday_trips_by_bin: Dict[str, List[dict]],
    weekend_trips_by_bin: Dict[str, List[dict]],
    weekday_raw_counts: Optional[Dict[str, int]],
    weekend_raw_counts: Optional[Dict[str, int]],
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, tuple],
):
    os.makedirs(output_dir, exist_ok=True)
    weekday_out = os.path.join(output_dir, f"{prefix_name}_weekday.json")
    weekend_out = os.path.join(output_dir, f"{prefix_name}_weekend.json")
    default_out = os.path.join(output_dir, f"{prefix_name}.json")

    with open(weekday_out, "w", encoding="utf-8") as f:
        json.dump(weekday_routes, f, indent=2)
    with open(weekend_out, "w", encoding="utf-8") as f:
        json.dump(weekend_routes, f, indent=2)
    with open(default_out, "w", encoding="utf-8") as f:
        json.dump(weekday_routes, f, indent=2)

    weekday_overlay = build_transfer_overlay_for_routes(
        weekday_routes, edge_lengths=edge_lengths, edge_midpoints=edge_midpoints
    )
    weekend_overlay = build_transfer_overlay_for_routes(
        weekend_routes, edge_lengths=edge_lengths, edge_midpoints=edge_midpoints
    )

    wkday_ov_out = os.path.join(output_dir, f"{prefix_name}_weekday_overlay.json")
    wknd_ov_out = os.path.join(output_dir, f"{prefix_name}_weekend_overlay.json")
    def_ov_out = os.path.join(output_dir, f"{prefix_name}_overlay.json")
    with open(wkday_ov_out, "w", encoding="utf-8") as f:
        json.dump(weekday_overlay, f, indent=2)
    with open(wknd_ov_out, "w", encoding="utf-8") as f:
        json.dump(weekend_overlay, f, indent=2)
    with open(def_ov_out, "w", encoding="utf-8") as f:
        json.dump(weekday_overlay, f, indent=2)

    wkday_di = compute_corridor_demand_metadata(
        routes_by_bin=weekday_routes,
        trips_by_bin=weekday_trips_by_bin,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
        raw_bin_counts=weekday_raw_counts,
        catchment_radius_m=CATCHMENT_RADIUS_M,
        station_spacing_m=STATION_SPACING_M,
    )
    wknd_di = compute_corridor_demand_metadata(
        routes_by_bin=weekend_routes,
        trips_by_bin=weekend_trips_by_bin,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
        raw_bin_counts=weekend_raw_counts,
        catchment_radius_m=CATCHMENT_RADIUS_M,
        station_spacing_m=STATION_SPACING_M,
    )
    with open(os.path.join(output_dir, f"{prefix_name}_weekday_demand_index.json"), "w", encoding="utf-8") as f:
        json.dump(wkday_di, f, indent=2)
    with open(os.path.join(output_dir, f"{prefix_name}_weekend_demand_index.json"), "w", encoding="utf-8") as f:
        json.dump(wknd_di, f, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Extract TopoScan (Full & Matched-M) Corridors")
    parser.add_argument("--net-xml", type=str, default=NET_PATH)
    parser.add_argument("--vocab-json", type=str, default=VOCAB_PATH)
    parser.add_argument("--trips-json", type=str, default=TRIPS_PATH)
    parser.add_argument("--output-dir", type=str, default=SCRIPT_DIR)
    parser.add_argument("--gct-weekday-json", type=str, default=os.path.join(SCRIPT_DIR, "dynamic_soft_routes.json"))
    parser.add_argument(
        "--gct-weekend-json",
        type=str,
        default=os.path.join(SCRIPT_DIR, "dynamic_soft_routes_weekend_cov100.json"),
    )
    parser.add_argument("--matched-max-trunks", type=int, default=28)
    parser.add_argument("--max-full-trunks", type=int, default=50)
    parser.add_argument("--num-workers", type=int, default=DEFAULT_NUM_WORKERS)
    parser.add_argument("--alpha", type=int, default=ALPHA)
    parser.add_argument("--min-length-km", type=float, default=MIN_TRUNK_LENGTH_KM)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--use-full-data", action="store_true", help="Fit on 100% of trips instead of the 90% train split")
    args = parser.parse_args()

    if sumolib is None:
        raise ImportError("sumolib is required to run train_soft_routes.py.")

    eff_workers = min(max(1, int(args.num_workers)), multiprocessing.cpu_count(), MAX_CPU_WORKERS_HARD_CAP)

    print("==========================================================================")
    print("       TOPOSCAN CORRIDOR EXTRACTION (FULL & MATCHED-M BASELINES)")
    print("==========================================================================")
    print(f"SUMO Network:    {args.net_xml}")
    print(f"Tokenized Trips: {args.trips_json}")
    print(f"CPU Workers:     {eff_workers} (hard cap = {MAX_CPU_WORKERS_HARD_CAP})")
    print(f"Parameters:      ALPHA={args.alpha}, MIN_LENGTH={args.min_length_km} km, CATCHMENT={CATCHMENT_RADIUS_M} m")

    with open(args.vocab_json, "r", encoding="utf-8") as f:
        vocab = json.load(f)
    token2edge = {str(k): v for k, v in vocab["token2edge"].items()}

    with open(args.trips_json, "r", encoding="utf-8") as f:
        full_trips_by_slice = json.load(f)

    if args.use_full_data:
        trips_by_slice = full_trips_by_slice
    else:
        trips_by_slice, _ = split_tokenized_dict(full_trips_by_slice, split_seed=args.split_seed)

    stem, _ = os.path.splitext(args.trips_json)
    meta_path = f"{stem}_metadata.json"
    raw_slice_counts = {}
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as mf:
            raw_slice_counts = json.load(mf).get("raw_slice_counts", {})

    total_trips = sum(len(v) for k, v in trips_by_slice.items() if k != "metadata")
    split_tag = "100% full" if args.use_full_data else f"90% train split (seed={args.split_seed})"
    print(f"Loaded {total_trips:,} trips across 96 slices [{split_tag}].")

    tasks = []
    for slice_id in range(96):
        trips = trips_by_slice.get(str(slice_id), [])
        tasks.append((
            slice_id,
            trips,
            token2edge,
            int(args.alpha),
            float(args.min_length_km),
            CATCHMENT_RADIUS_M,
            int(args.max_full_trunks),
        ))

    t0 = time.time()
    with multiprocessing.Pool(processes=eff_workers, initializer=init_worker, initargs=(args.net_xml,)) as pool:
        results = pool.map(process_slice, tasks)
    print(f"\nCompleted TopoScan extraction across 96 slices in {time.time() - t0:.2f}s.")

    weekday_routes: Dict[str, List[List[str]]] = {}
    weekend_routes: Dict[str, List[List[str]]] = {}
    weekday_covs = []
    weekend_covs = []

    for slice_id, trunks, cov_pct in results:
        if slice_id < 48:
            weekday_routes[str(slice_id)] = trunks
            weekday_covs.append(cov_pct)
        else:
            weekend_routes[str(slice_id - 48)] = trunks
            weekend_covs.append(cov_pct)

    weekday_trips_by_bin = {str(b): trips_by_slice.get(str(b), []) for b in range(48)}
    weekend_trips_by_bin = {str(b): trips_by_slice.get(str(b + 48), []) for b in range(48)}
    weekday_raw = {str(b): int(raw_slice_counts.get(str(b), len(weekday_trips_by_bin[str(b)]))) for b in range(48)}
    weekend_raw = {str(b): int(raw_slice_counts.get(str(b + 48), len(weekend_trips_by_bin[str(b)]))) for b in range(48)}

    net = sumolib.net.readNet(args.net_xml)
    edge_lengths, _, edge_midpoints = extract_edge_geometry_from_net(net)

    print("\n--- TOPOSCAN (FULL) SUMMARY ---")
    wkday_n = sum(len(v) for v in weekday_routes.values())
    wknd_n = sum(len(v) for v in weekend_routes.values())
    print(f"Weekday: {wkday_n} corridors ({wkday_n / 48:.1f}/bin), mean direct cov {np.mean(weekday_covs):.2f}%")
    print(f"Weekend: {wknd_n} corridors ({wknd_n / 48:.1f}/bin), mean direct cov {np.mean(weekend_covs):.2f}%")

    _export_toposcan_variant(
        prefix_name="dynamic_soft_routes_toposcan",
        output_dir=args.output_dir,
        weekday_routes=weekday_routes,
        weekend_routes=weekend_routes,
        weekday_trips_by_bin=weekday_trips_by_bin,
        weekend_trips_by_bin=weekend_trips_by_bin,
        weekday_raw_counts=weekday_raw,
        weekend_raw_counts=weekend_raw,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
    )

    ref_wkday = None
    ref_wknd = None
    if args.gct_weekday_json and os.path.exists(args.gct_weekday_json):
        with open(args.gct_weekday_json, "r", encoding="utf-8") as f:
            ref_wkday = json.load(f)
    if args.gct_weekend_json and os.path.exists(args.gct_weekend_json):
        with open(args.gct_weekend_json, "r", encoding="utf-8") as f:
            ref_wknd = json.load(f)

    matched_wkday = match_corridor_counts_per_bin(weekday_routes, ref_wkday, fallback_max_trunks=args.matched_max_trunks)
    matched_wknd = match_corridor_counts_per_bin(weekend_routes, ref_wknd, fallback_max_trunks=args.matched_max_trunks)

    print("\n--- TOPOSCAN (MATCHED-M) SUMMARY ---")
    mw_n = sum(len(v) for v in matched_wkday.values())
    mwe_n = sum(len(v) for v in matched_wknd.values())
    print(f"Weekday Matched-M: {mw_n} corridors ({mw_n / 48:.1f}/bin)")
    print(f"Weekend Matched-M: {mwe_n} corridors ({mwe_n / 48:.1f}/bin)")

    _export_toposcan_variant(
        prefix_name="dynamic_soft_routes_toposcan_matched",
        output_dir=args.output_dir,
        weekday_routes=matched_wkday,
        weekend_routes=matched_wknd,
        weekday_trips_by_bin=weekday_trips_by_bin,
        weekend_trips_by_bin=weekend_trips_by_bin,
        weekday_raw_counts=weekday_raw,
        weekend_raw_counts=weekend_raw,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
    )
    print("\n>>> SUCCESS: TopoScan (Full & Matched-M), Layer-2 overlays & demand indices saved.")


if __name__ == "__main__":
    main()
