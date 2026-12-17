"""
run_pipeline.py - Master Execution, Ablation Suite & Verification Pipeline for GCT-LM (v5.0)
Orchestrates dataset extraction (January 2016 excluding Winter Storm Jonas blizzard outliers),
neural training across single or 5-row ablation configurations, batched BOS-aligned beam search
with Normalized Arterial Coverage Tiers, station-indexed Layer-2 overlay construction,
demand-index metadata export, and CSV/JSON ablation reporting.
"""

import os
import csv
import json
import argparse
import numpy as np
import torch

from .dataset import DEFAULT_BOUNDARY_JSON, SpatialTokenizer, extract_month_trips
from .topo_mask import TopologicalMask
from .model import ABLATION_CONFIGS, GCTLM
from .train import select_best_device, train_model
from .beam_search import ConstrainedBeamSearchExtractor
from .verify import verify_soft_routes, verify_transfer_overlay
from ..corridor_geometry import evaluate_bin_reachability, split_tokenized_dict


ABLATION_ORDER = [
    "full",
    "no_harmonic_time",
    "no_day_type",
    "context_l1",
    "no_length_penalty",
]


def _load_trips_and_metadata(
    csv_path: str,
    tokenizer: SpatialTokenizer,
    cache_dir: str,
    max_trips_per_slice: int,
    boundary_json: str,
    include_blizzard_days: bool,
    num_workers: int,
    seed: int,
    force_rebuild_cache: bool,
):
    cache_name = "trips_month_tokenized_with_blizzard.json" if include_blizzard_days else "trips_month_tokenized.json"
    trips_cache = os.path.join(cache_dir, cache_name)
    stem, _ = os.path.splitext(trips_cache)
    meta_cache = f"{stem}_metadata.json"

    if os.path.exists(trips_cache) and not force_rebuild_cache:
        print(f"[Dataset] Loading cached tokenized trips from {trips_cache}...")
        with open(trips_cache, "r", encoding="utf-8") as f:
            tokenized_dataset = json.load(f)
        metadata = {}
        if os.path.exists(meta_cache):
            with open(meta_cache, "r", encoding="utf-8") as mf:
                metadata = json.load(mf)
        return tokenized_dataset, metadata

    tokenized_dataset = extract_month_trips(
        csv_path=csv_path,
        tokenizer=tokenizer,
        max_trips_per_slice=max_trips_per_slice,
        output_path=trips_cache,
        num_workers=num_workers,
        boundary_json=boundary_json,
        include_blizzard_days=include_blizzard_days,
        seed=seed,
    )
    metadata = {}
    if os.path.exists(meta_cache):
        with open(meta_cache, "r", encoding="utf-8") as mf:
            metadata = json.load(mf)
    return tokenized_dataset, metadata


def _evaluate_corridor_set_offline(routes_by_bin, overlay_by_bin, tokenized_dataset, extractor, day_offset: int):
    """Computes physical geometry, 100% continuity check, and strict 1-hop/2-hop reachability."""
    lengths_km = []
    trunk_counts = []
    valid_trans = 0
    total_trans = 0
    bin_reaches = []

    net = extractor.net
    for b in range(48):
        b_str = str(b)
        trunks = routes_by_bin.get(b_str, [])
        trunk_counts.append(len(trunks))

        for trunk in trunks:
            lengths_km.append(extractor.get_path_length_km(trunk))
            for i in range(len(trunk) - 1):
                total_trans += 1
                try:
                    out_ids = {e.getID() for e in net.getEdge(trunk[i]).getOutgoing().keys()}
                    if trunk[i + 1] in out_ids:
                        valid_trans += 1
                except Exception:
                    pass

        slice_trips = tokenized_dataset.get(str(day_offset + b), [])
        orig_list = [t["origin_xy"] for t in slice_trips if isinstance(t, dict) and t.get("origin_xy")]
        dest_list = [t["dest_xy"] for t in slice_trips if isinstance(t, dict) and t.get("dest_xy")]
        if orig_list and trunks:
            r = evaluate_bin_reachability(
                corridors=trunks,
                overlay_bin=overlay_by_bin.get(b_str),
                orig_xy=np.array(orig_list, dtype=np.float32),
                dest_xy=np.array(dest_list, dtype=np.float32),
                edge_lengths=extractor.edge_lengths,
                edge_midpoints=extractor.edge_midpoints,
            )
            bin_reaches.append(r)

    return {
        "avg_trunks_per_bin": round(float(np.mean(trunk_counts)) if trunk_counts else 0.0, 2),
        "avg_length_km": round(float(np.mean(lengths_km)) if lengths_km else 0.0, 3),
        "continuity_pct": round((valid_trans / total_trans * 100.0) if total_trans > 0 else 100.0, 2),
        "direct_1hop_cov_pct": round(float(np.mean([r["direct_cov_pct"] for r in bin_reaches])) if bin_reaches else 0.0, 2),
        "transfer_2hop_boost_pct": round(float(np.mean([r["transfer_boost_pct"] for r in bin_reaches])) if bin_reaches else 0.0, 2),
        "total_2hop_reach_pct": round(float(np.mean([r["total_reach_pct"] for r in bin_reaches])) if bin_reaches else 0.0, 2),
    }


def _export_ablation_tables(rows, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "gct_lm_ablation_results.json")
    csv_path = os.path.join(out_dir, "gct_lm_ablation_results.csv")

    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(rows, jf, indent=2)

    fieldnames = [
        "ablation",
        "description",
        "length_penalty",
        "val_loss",
        "val_perplexity",
        "val_ppl_topo_masked",
        "val_top1_acc_topo_masked_pct",
        "val_illegal_prob_mass",
        "weekday_avg_trunks_per_bin",
        "weekday_avg_length_km",
        "weekday_continuity_pct",
        "weekday_direct_1hop_cov_pct",
        "weekday_transfer_2hop_boost_pct",
        "weekday_total_2hop_reach_pct",
        "weekend_direct_1hop_cov_pct",
        "weekend_total_2hop_reach_pct",
        "train_time_s",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})

    print(f"\n[Ablation Tables] Saved -> {json_path}")
    print(f"[Ablation Tables] Saved -> {csv_path}")


def run_gct_lm_pipeline(
    csv_path: str = "data/yellow_tripdata_2016-01.csv",
    net_xml: str = "configs/manhattan_clean.net.xml",
    lscc_edges: str = "configs/lscc_edges.json",
    boundary_json: str = DEFAULT_BOUNDARY_JSON,
    output_prefix: str = "src/sumo_lmc/dynamic_soft_routes",
    cache_dir: str = "data/gct_lm_cache",
    model_dir: str = "models/gct_lm",
    ablation_out_dir: str = "paper/tables",
    epochs: int = 5,
    max_trips_per_slice: int = 1800,
    batch_size: int = None,
    lr: float = 5e-4,
    seed: int = 42,
    split_seed: int = 42,
    num_workers: int = 4,
    num_threads: int = 5,
    ablation: str = "full",
    include_blizzard_days: bool = False,
    force_rebuild_cache: bool = False,
):
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(model_dir, exist_ok=True)

    device, eff_threads = select_best_device(num_threads)

    print("\n" + "=" * 80)
    print(f"      GCT-LM EXPERIMENTAL PIPELINE (v5.0) | Mode: {ablation} | Seed: {seed}")
    print("=" * 80)

    # 1. Spatial Tokenizer & Tokenized Dataset
    vocab_cache = os.path.join(cache_dir, "vocab.json")
    tokenizer = SpatialTokenizer(lscc_edges, net_xml)
    tokenizer.save_vocab(vocab_cache)

    tokenized_dataset, dataset_meta = _load_trips_and_metadata(
        csv_path=csv_path,
        tokenizer=tokenizer,
        cache_dir=cache_dir,
        max_trips_per_slice=max_trips_per_slice,
        boundary_json=boundary_json,
        include_blizzard_days=include_blizzard_days,
        num_workers=num_workers,
        seed=seed,
        force_rebuild_cache=force_rebuild_cache,
    )
    raw_slice_counts = dataset_meta.get("raw_slice_counts")

    total_samples = sum(len(trips) for k, trips in tokenized_dataset.items() if k != "metadata")
    assert total_samples > 0, "Gate 1 Failure: Extracted 0 trips!"
    print(f"[VERIFIED GATE 1]: {total_samples:,} reconstructed trajectories loaded across 96 slices.")

    # 2. Topological Transition Graph
    topo_cache = os.path.join(cache_dir, "topo_transitions.json")
    topo_mask = TopologicalMask(tokenizer, cache_path=topo_cache)
    road_tokens = range(3, tokenizer.vocab_size)
    has_out_degree = sum(1 for t in road_tokens if len(topo_mask.get_legal_next_tokens(t)) > 1)
    assert has_out_degree > 0, "Gate 2 Failure: Topological graph has 0 road transitions!"
    print(f"[VERIFIED GATE 2]: Topological mask verified ({tokenizer.vocab_size} tokens, threads={eff_threads}).")

    modes_to_run = list(ABLATION_ORDER) if ablation == "all" else [ablation]
    train_tokenized_dict, val_tokenized_dict = split_tokenized_dict(tokenized_dataset, split_seed=split_seed)
    ablation_rows = []
    full_checkpoint_path = None
    full_training_log = None

    for mode in modes_to_run:
        ab_cfg = ABLATION_CONFIGS[mode]
        gamma = float(ab_cfg["length_penalty"])

        if mode == "no_length_penalty" and full_checkpoint_path is not None:
            ckpt_path = full_checkpoint_path
            train_log = full_training_log
            print(f"\n>>> [ABLATION:{mode}] Reusing Full checkpoint ({ckpt_path}) with gamma={gamma}")
        else:
            train_mode_key = "full" if mode == "no_length_penalty" else mode
            ckpt_path, train_log = train_model(
                tokenized_dict=tokenized_dataset,
                vocab_size=tokenizer.vocab_size,
                epochs=epochs,
                batch_size=batch_size,
                lr=lr,
                save_dir=model_dir,
                num_threads=eff_threads,
                ablation=train_mode_key,
                topo_mask=topo_mask,
                seed=seed,
                split_seed=split_seed,
            )
            if train_mode_key == "full":
                full_checkpoint_path = ckpt_path
                full_training_log = train_log

        assert os.path.exists(ckpt_path), f"Gate 3 Failure: Missing checkpoint {ckpt_path}"
        checkpoint_data = torch.load(ckpt_path, map_location=device, weights_only=False)
        model = GCTLM.from_config(checkpoint_data["model_config"]).to(device)
        model.load_state_dict(checkpoint_data["model_state_dict"])

        extractor = ConstrainedBeamSearchExtractor(model, tokenizer, topo_mask, device=device)

        is_full_mode = mode == "full"
        mode_prefix = output_prefix if is_full_mode else os.path.join(cache_dir, f"ablation_{mode}", "soft_routes")
        tiers = (0.60, 0.70, 0.80, 0.90, 0.95, 1.00) if is_full_mode else (1.00,)

        generated = extractor.generate_all_bins(
            tokenized_dict=train_tokenized_dict,
            min_length_km=1.5,
            jaccard_threshold=0.70,
            coverage_tiers=tiers,
            output_prefix=mode_prefix,
            length_penalty=gamma,
            raw_slice_counts=raw_slice_counts,
            write_default_prod=is_full_mode,
        )

        # Evaluate strict out-of-sample offline metrics on held-out 10% validation trips
        wkday_routes = generated[("weekday", 1.0)]
        wkday_overlay = generated[("weekday", "overlay_1.0")]
        wknd_routes = generated[("weekend", 1.0)]
        wknd_overlay = generated[("weekend", "overlay_1.0")]

        wkday_stats = _evaluate_corridor_set_offline(wkday_routes, wkday_overlay, val_tokenized_dict, extractor, day_offset=0)
        wknd_stats = _evaluate_corridor_set_offline(wknd_routes, wknd_overlay, val_tokenized_dict, extractor, day_offset=48)

        ablation_rows.append({
            "ablation": mode,
            "description": ab_cfg["description"],
            "length_penalty": gamma,
            "val_loss": round(float(checkpoint_data.get("val_loss", 0.0)), 4),
            "val_perplexity": round(float(checkpoint_data.get("val_perplexity", 0.0)), 3),
            "val_ppl_topo_masked": round(float(checkpoint_data.get("val_ppl_topo_masked", 0.0)), 3),
            "val_top1_acc_topo_masked_pct": round(float(checkpoint_data.get("val_top1_acc_topo_masked_pct", 0.0)), 2),
            "val_illegal_prob_mass": round(float(checkpoint_data.get("val_illegal_prob_mass", 0.0)), 5),
            "weekday_avg_trunks_per_bin": wkday_stats["avg_trunks_per_bin"],
            "weekday_avg_length_km": wkday_stats["avg_length_km"],
            "weekday_continuity_pct": wkday_stats["continuity_pct"],
            "weekday_direct_1hop_cov_pct": wkday_stats["direct_1hop_cov_pct"],
            "weekday_transfer_2hop_boost_pct": wkday_stats["transfer_2hop_boost_pct"],
            "weekday_total_2hop_reach_pct": wkday_stats["total_2hop_reach_pct"],
            "weekend_direct_1hop_cov_pct": wknd_stats["direct_1hop_cov_pct"],
            "weekend_total_2hop_reach_pct": wknd_stats["total_2hop_reach_pct"],
            "train_time_s": round(float(train_log["metadata"].get("total_training_time_seconds", 0.0)), 2),
        })

        if is_full_mode:
            default_routes = f"{output_prefix}.json"
            default_overlay = f"{output_prefix}_weekday_overlay.json"
            assert os.path.exists(default_routes), f"Gate 5 Failure: {default_routes} missing!"
            routes_ok = verify_soft_routes(default_routes, net_xml)
            overlay_ok = verify_transfer_overlay(default_overlay, default_routes)
            if not (routes_ok and overlay_ok):
                print("[WARNING] Verification flagged issues in default Full GCT-LM routes or overlay.")

    if len(ablation_rows) > 1 or ablation == "all":
        _export_ablation_tables(ablation_rows, ablation_out_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run GCT-LM Training, Ablation & Extraction Pipeline (v5.0)")
    parser.add_argument(
        "--ablation",
        type=str,
        default="full",
        choices=list(ABLATION_CONFIGS.keys()) + ["all"],
        help="Run a single model configuration or 'all' for the 5-row ablation table.",
    )
    parser.add_argument("--epochs", type=int, default=5, help="Training epochs")
    parser.add_argument("--max_trips", "--max-trips", dest="max_trips", type=int, default=1800, help="Max trips per temporal slice")
    parser.add_argument("--batch-size", type=int, default=None, help="Training batch size (auto: 256 CUDA, 128 CPU)")
    parser.add_argument("--lr", type=float, default=5e-4, help="AdamW learning rate")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--split-seed", type=int, default=42, help="Validation split seed (kept constant across ablations)")
    parser.add_argument("--num-workers", type=int, default=4, help="Multiprocessing workers for dataset extraction (max 5)")
    parser.add_argument("--num-threads", type=int, default=5, help="PyTorch CPU threads cap (max 5)")
    parser.add_argument("--csv-path", type=str, default="data/yellow_tripdata_2016-01.csv")
    parser.add_argument("--net-xml", type=str, default="configs/manhattan_clean.net.xml")
    parser.add_argument("--lscc-edges", type=str, default="configs/lscc_edges.json")
    parser.add_argument("--boundary-json", type=str, default=DEFAULT_BOUNDARY_JSON)
    parser.add_argument("--include-blizzard-days", action="store_true", help="Include Jan 23-24, 2016 blizzard outlier days")
    parser.add_argument("--force-rebuild-cache", action="store_true", help="Rebuild tokenized dataset cache from CSV")
    parser.add_argument("--output-prefix", type=str, default="src/sumo_lmc/dynamic_soft_routes")
    parser.add_argument("--cache-dir", type=str, default="data/gct_lm_cache")
    parser.add_argument("--model-dir", type=str, default="models/gct_lm")
    parser.add_argument("--ablation-out-dir", type=str, default="paper/tables")
    args = parser.parse_args()

    run_gct_lm_pipeline(
        csv_path=args.csv_path,
        net_xml=args.net_xml,
        lscc_edges=args.lscc_edges,
        boundary_json=args.boundary_json,
        output_prefix=args.output_prefix,
        cache_dir=args.cache_dir,
        model_dir=args.model_dir,
        ablation_out_dir=args.ablation_out_dir,
        epochs=args.epochs,
        max_trips_per_slice=args.max_trips,
        batch_size=args.batch_size,
        lr=args.lr,
        seed=args.seed,
        split_seed=args.split_seed,
        num_workers=args.num_workers,
        num_threads=args.num_threads,
        ablation=args.ablation,
        include_blizzard_days=args.include_blizzard_days,
        force_rebuild_cache=args.force_rebuild_cache,
    )
