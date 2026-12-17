"""
benchmark_comparison.py - Unified 5-Method Offline Corridor Discovery Evaluator
Compares:
  1. TopoScan (Full)
  2. TopoScan (Matched-M)
  3. Spatial-BPE
  4. 1st-Order Markov + Constrained Beam Search
  5. GCT-LM (Proposed)

Under one identical, map-generic protocol (corridor_geometry.py):
  - Physical topology checks (100% continuity, length, edge depth, unique coverage)
  - Strict forward-progression 1-hop direct coverage & 2-hop Layer-2 transfer reachability
    with 1.8x circuity cap and zero hardcoded dataset numbers.
  - Exports machine-readable paper/tables/offline_corridor_benchmark.{csv,json}.
"""

import os
import csv
import json
import argparse
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    import sumolib
except Exception:
    sumolib = None

from ..corridor_geometry import (
    DEFAULT_CATCHMENT_RADIUS_M,
    DEFAULT_MAX_CIRCUITY_RATIO,
    evaluate_bin_reachability,
    extract_edge_geometry_from_net,
    split_tokenized_dict,
)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LMC_DIR = os.path.dirname(SCRIPT_DIR)
ROOT_DIR = os.path.dirname(os.path.dirname(LMC_DIR))

DEFAULT_NET_PATH = os.path.join(ROOT_DIR, "configs", "manhattan_clean.net.xml")
DEFAULT_TRIPS_PATH = os.path.join(ROOT_DIR, "data", "gct_lm_cache", "trips_month_tokenized.json")
DEFAULT_TABLES_DIR = os.path.join(ROOT_DIR, "paper", "tables")


def get_default_method_specs(routes_dir: str) -> List[dict]:
    return [
        {
            "method_key": "toposcan_full",
            "display_name": "TopoScan (Full)",
            "weekday_routes": os.path.join(routes_dir, "dynamic_soft_routes_toposcan.json"),
            "weekday_overlay": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_weekday_overlay.json"),
            "weekend_routes": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_weekend.json"),
            "weekend_overlay": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_weekend_overlay.json"),
        },
        {
            "method_key": "toposcan_matched",
            "display_name": "TopoScan (Matched-M)",
            "weekday_routes": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_matched.json"),
            "weekday_overlay": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_matched_weekday_overlay.json"),
            "weekend_routes": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_matched_weekend.json"),
            "weekend_overlay": os.path.join(routes_dir, "dynamic_soft_routes_toposcan_matched_weekend_overlay.json"),
        },
        {
            "method_key": "spatial_bpe",
            "display_name": "Spatial-BPE",
            "weekday_routes": os.path.join(routes_dir, "dynamic_soft_routes_spatial_bpe.json"),
            "weekday_overlay": os.path.join(routes_dir, "dynamic_soft_routes_spatial_bpe_weekday_overlay.json"),
            "weekend_routes": os.path.join(routes_dir, "dynamic_soft_routes_spatial_bpe_weekend.json"),
            "weekend_overlay": os.path.join(routes_dir, "dynamic_soft_routes_spatial_bpe_weekend_overlay.json"),
        },
        {
            "method_key": "markov_beam",
            "display_name": "1st-Order Markov + Beam",
            "weekday_routes": os.path.join(routes_dir, "dynamic_soft_routes_markov.json"),
            "weekday_overlay": os.path.join(routes_dir, "dynamic_soft_routes_markov_weekday_overlay.json"),
            "weekend_routes": os.path.join(routes_dir, "dynamic_soft_routes_markov_weekend.json"),
            "weekend_overlay": os.path.join(routes_dir, "dynamic_soft_routes_markov_weekend_overlay.json"),
        },
        {
            "method_key": "gct_lm",
            "display_name": "GCT-LM (Proposed)",
            "weekday_routes": os.path.join(routes_dir, "dynamic_soft_routes.json"),
            "weekday_overlay": os.path.join(routes_dir, "dynamic_soft_routes_weekday_overlay.json"),
            "weekend_routes": os.path.join(routes_dir, "dynamic_soft_routes_weekend_cov100.json"),
            "weekend_overlay": os.path.join(routes_dir, "dynamic_soft_routes_weekend_overlay.json"),
        },
    ]


def audit_routes_from_geometry(
    routes_dict: dict,
    edge_lengths: Dict[str, float],
    outgoing_map: Optional[Dict[str, set]] = None,
    net=None,
) -> dict:
    """Audits corridor counts, physical lengths, edge depth, and topological continuity."""
    total_trunks = 0
    total_edges = 0
    total_transitions = 0
    valid_transitions = 0
    lengths_km = []
    edge_counts = []
    bin_counts = {}
    unique_edges = set()

    for b in range(48):
        b_str = str(b)
        trunks = routes_dict.get(b_str, [])
        bin_counts[b] = len(trunks)

        for trunk in trunks:
            total_trunks += 1
            edge_counts.append(len(trunk))
            total_edges += len(trunk)
            unique_edges.update(trunk)

            t_len = sum(float(edge_lengths.get(eid, 0.0)) for eid in trunk)
            lengths_km.append(t_len / 1000.0)

            for i in range(len(trunk) - 1):
                total_transitions += 1
                u_id, v_id = trunk[i], trunk[i + 1]
                if outgoing_map is not None:
                    if v_id in outgoing_map.get(u_id, ()):
                        valid_transitions += 1
                elif net is not None:
                    try:
                        out_ids = {e.getID() for e in net.getEdge(u_id).getOutgoing().keys()}
                        if v_id in out_ids:
                            valid_transitions += 1
                    except Exception:
                        pass

    if outgoing_map is None and net is None:
        continuity = None
    else:
        continuity = (valid_transitions / total_transitions * 100.0) if total_transitions > 0 else 100.0

    active_bins = sum(1 for c in bin_counts.values() if c > 0)

    return {
        "total_trunks": total_trunks,
        "avg_trunks_per_bin": round(total_trunks / 48.0, 2),
        "active_bins": active_bins,
        "continuity_pct": round(continuity, 2) if continuity is not None else 0.0,
        "valid_transitions": valid_transitions,
        "total_transitions": total_transitions,
        "avg_length_km": round(float(np.mean(lengths_km)) if lengths_km else 0.0, 3),
        "min_length_km": round(float(min(lengths_km)) if lengths_km else 0.0, 3),
        "max_length_km": round(float(max(lengths_km)) if lengths_km else 0.0, 3),
        "avg_edge_depth": round(float(np.mean(edge_counts)) if edge_counts else 0.0, 2),
        "max_edge_depth": int(max(edge_counts)) if edge_counts else 0,
        "unique_edges_covered": len(unique_edges),
    }


def evaluate_empirical_reachability_from_geometry(
    routes_dict: dict,
    overlay_dict: Optional[dict],
    trips_by_slice: dict,
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    is_weekend: bool = False,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
    max_circuity_ratio: float = DEFAULT_MAX_CIRCUITY_RATIO,
) -> dict:
    """
    Evaluates strict 1-hop direct coverage and strict 2-hop transfer reachability across
    48 bins using corridor_geometry.evaluate_bin_reachability (no omitted progression checks).
    """
    slice_offset = 48 if is_weekend else 0
    bin_results = {}
    link_counts = []
    total_eval_trips = 0

    for bin_id in range(48):
        b_str = str(bin_id)
        slice_key = str(bin_id + slice_offset)
        trips = trips_by_slice.get(slice_key, [])
        trunks = routes_dict.get(b_str, [])
        bin_overlay = overlay_dict.get(b_str, {}) if overlay_dict else {}
        link_counts.append(len(bin_overlay.get("transfer_edges", [])))

        if not trips:
            continue

        orig_list = [t["origin_xy"] for t in trips if isinstance(t, dict) and t.get("origin_xy") is not None]
        dest_list = [t["dest_xy"] for t in trips if isinstance(t, dict) and t.get("dest_xy") is not None]
        if not orig_list or not dest_list:
            continue

        orig_xy = np.array(orig_list, dtype=np.float32)
        dest_xy = np.array(dest_list, dtype=np.float32)
        total_eval_trips += len(orig_xy)

        res = evaluate_bin_reachability(
            corridors=trunks,
            overlay_bin=bin_overlay,
            orig_xy=orig_xy,
            dest_xy=dest_xy,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            catchment_radius_m=catchment_radius_m,
            max_circuity_ratio=max_circuity_ratio,
        )
        bin_results[b_str] = res

    if not bin_results:
        return {
            "evaluated_trips": 0,
            "avg_transfer_links_per_bin": round(float(np.mean(link_counts)) if link_counts else 0.0, 1),
            "avg_direct_cov_pct": 0.0,
            "avg_transfer_boost_pct": 0.0,
            "avg_total_reach_pct": 0.0,
            "bin_results": {},
        }

    return {
        "evaluated_trips": total_eval_trips,
        "avg_transfer_links_per_bin": round(float(np.mean(link_counts)) if link_counts else 0.0, 1),
        "avg_direct_cov_pct": round(float(np.mean([r["direct_cov_pct"] for r in bin_results.values()])), 2),
        "avg_transfer_boost_pct": round(float(np.mean([r["transfer_boost_pct"] for r in bin_results.values()])), 2),
        "avg_total_reach_pct": round(float(np.mean([r["total_reach_pct"] for r in bin_results.values()])), 2),
        "bin_results": bin_results,
    }


def export_benchmark_tables(method_summaries: List[dict], out_dir: str) -> Tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "offline_corridor_benchmark.json")
    csv_path = os.path.join(out_dir, "offline_corridor_benchmark.csv")

    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(method_summaries, jf, indent=2)

    fieldnames = [
        "method_key",
        "display_name",
        "day_type",
        "eval_split",
        "evaluated_trips",
        "total_trunks",
        "avg_trunks_per_bin",
        "active_bins",
        "continuity_pct",
        "avg_length_km",
        "max_length_km",
        "avg_edge_depth",
        "unique_edges_covered",
        "avg_transfer_links_per_bin",
        "avg_direct_cov_pct",
        "avg_transfer_boost_pct",
        "avg_total_reach_pct",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for entry in method_summaries:
            writer.writerow({k: entry.get(k, "") for k in fieldnames})

    return json_path, csv_path


def run_benchmark(
    net_xml: str = DEFAULT_NET_PATH,
    trips_json: str = DEFAULT_TRIPS_PATH,
    routes_dir: str = LMC_DIR,
    out_dir: str = DEFAULT_TABLES_DIR,
    strict_all_methods: bool = False,
    eval_split: str = "val",
    split_seed: int = 42,
):
    if sumolib is None:
        raise ImportError("sumolib is required to run offline benchmark comparison CLI.")

    print("=" * 95)
    print(f"       UNIFIED 5-METHOD OFFLINE CORRIDOR BENCHMARK (SPLIT={eval_split.upper()})")
    print("=" * 95)

    print(f"[Init] Loading SUMO network: {net_xml}")
    net = sumolib.net.readNet(net_xml)
    edge_lengths, _, edge_midpoints = extract_edge_geometry_from_net(net)

    print(f"[Init] Loading tokenized trips: {trips_json}")
    with open(trips_json, "r", encoding="utf-8") as f:
        raw_trips_data = json.load(f)

    if eval_split == "val":
        _, trips_data = split_tokenized_dict(raw_trips_data, split_seed=split_seed)
    else:
        trips_data = raw_trips_data

    weekday_trip_cnt = sum(len(trips_data.get(str(b), [])) for b in range(48))
    weekend_trip_cnt = sum(len(trips_data.get(str(b + 48), [])) for b in range(48))
    print(f"[Init] Trips census ({eval_split}): {weekday_trip_cnt:,} weekday + {weekend_trip_cnt:,} weekend = {weekday_trip_cnt + weekend_trip_cnt:,} total.")

    specs = get_default_method_specs(routes_dir)
    flat_rows: List[dict] = []

    for spec in specs:
        wk_r_path = spec["weekday_routes"]
        if not os.path.exists(wk_r_path):
            msg = f"[SKIP] Missing {spec['display_name']} routes file: {wk_r_path}"
            if strict_all_methods:
                raise FileNotFoundError(msg)
            print(msg)
            continue

        for day_label, is_wknd in (("weekday", False), ("weekend", True)):
            r_path = spec[f"{day_label}_routes"]
            ov_path = spec[f"{day_label}_overlay"]
            if not os.path.exists(r_path):
                if strict_all_methods:
                    raise FileNotFoundError(f"Missing {day_label} routes for {spec['display_name']}: {r_path}")
                continue

            with open(r_path, "r", encoding="utf-8") as rf:
                routes_dict = json.load(rf)
            overlay_dict = {}
            if ov_path and os.path.exists(ov_path):
                with open(ov_path, "r", encoding="utf-8") as of:
                    overlay_dict = json.load(of)

            audit = audit_routes_from_geometry(routes_dict, edge_lengths, net=net)
            reach = evaluate_empirical_reachability_from_geometry(
                routes_dict=routes_dict,
                overlay_dict=overlay_dict,
                trips_by_slice=trips_data,
                edge_lengths=edge_lengths,
                edge_midpoints=edge_midpoints,
                is_weekend=is_wknd,
            )

            flat_rows.append({
                "method_key": spec["method_key"],
                "display_name": spec["display_name"],
                "day_type": day_label,
                "eval_split": eval_split,
                "evaluated_trips": reach["evaluated_trips"],
                "total_trunks": audit["total_trunks"],
                "avg_trunks_per_bin": audit["avg_trunks_per_bin"],
                "active_bins": audit["active_bins"],
                "continuity_pct": audit["continuity_pct"],
                "avg_length_km": audit["avg_length_km"],
                "max_length_km": audit["max_length_km"],
                "avg_edge_depth": audit["avg_edge_depth"],
                "unique_edges_covered": audit["unique_edges_covered"],
                "avg_transfer_links_per_bin": reach["avg_transfer_links_per_bin"],
                "avg_direct_cov_pct": reach["avg_direct_cov_pct"],
                "avg_transfer_boost_pct": reach["avg_transfer_boost_pct"],
                "avg_total_reach_pct": reach["avg_total_reach_pct"],
            })

    if not flat_rows:
        raise RuntimeError("No valid corridor route files found to benchmark.")

    for day_label in ("weekday", "weekend"):
        day_rows = [r for r in flat_rows if r["day_type"] == day_label]
        if not day_rows:
            continue
        print(f"\n--- {day_label.upper()} BENCHMARK ({day_rows[0]['evaluated_trips']:,} trips) ---")
        header = f"{'Method':<25} | {'Trunks/Bin':>10} | {'Cont%':>6} | {'Len(km)':>8} | {'1-Hop%':>7} | {'2-Hop+%':>7} | {'Total%':>7}"
        print(header)
        print("-" * len(header))
        for r in day_rows:
            print(
                f"{r['display_name']:<25} | {r['avg_trunks_per_bin']:>10.1f} | {r['continuity_pct']:>6.1f} | "
                f"{r['avg_length_km']:>8.2f} | {r['avg_direct_cov_pct']:>7.2f} | "
                f"{r['avg_transfer_boost_pct']:>7.2f} | {r['avg_total_reach_pct']:>7.2f}"
            )

    json_path, csv_path = export_benchmark_tables(flat_rows, out_dir=out_dir)
    print(f"\n[Export] Saved JSON -> {json_path}")
    print(f"[Export] Saved CSV  -> {csv_path}")
    return flat_rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Unified 5-Method Offline Corridor Benchmark")
    parser.add_argument("--net-xml", type=str, default=DEFAULT_NET_PATH)
    parser.add_argument("--trips-json", type=str, default=DEFAULT_TRIPS_PATH)
    parser.add_argument("--routes-dir", type=str, default=LMC_DIR)
    parser.add_argument("--out-dir", type=str, default=DEFAULT_TABLES_DIR)
    parser.add_argument("--strict-all-methods", action="store_true")
    parser.add_argument("--eval-split", type=str, default="val", choices=["val", "all"])
    parser.add_argument("--split-seed", type=int, default=42)
    args = parser.parse_args()

    run_benchmark(
        net_xml=args.net_xml,
        trips_json=args.trips_json,
        routes_dir=args.routes_dir,
        out_dir=args.out_dir,
        strict_all_methods=args.strict_all_methods,
        eval_split=args.eval_split,
        split_seed=args.split_seed,
    )
