"""
beam_search.py - Graph-Constrained Beam Search & Demand-Coverage Soft Route Extractor
Fixes BH-5 (prepends BOS_TOKEN so pos_embed indices match training, and normalizes
beam score strictly over road-token count), integrates map-generic station-indexed
Layer-2 transfer overlay construction, exports honest Normalized Arterial Coverage
Tiers alongside citywide coverage percentages, and computes spatially matched
demand-index metadata for unified Omega_k(t) equilibrium balancing.
"""

import os
import json
import numpy as np
import torch

from .dataset import BOS_TOKEN, EOS_TOKEN, PAD_TOKEN
from ..corridor_geometry import (
    DEFAULT_CATCHMENT_RADIUS_M,
    DEFAULT_MAX_TRANSFER_WALK_M,
    DEFAULT_STATION_SPACING_M,
    DEFAULT_WALK_SPEED_MPS,
    build_station_indexed_transfer_overlay,
    compute_corridor_demand_metadata,
    extract_edge_geometry_from_net,
    get_direct_coverage_indices,
    sample_corridor_stations,
)


def jaccard_overlap(trunk_a, trunk_b) -> float:
    set_a = set(trunk_a)
    set_b = set(trunk_b)
    union = len(set_a.union(set_b))
    if union == 0:
        return 0.0
    return len(set_a.intersection(set_b)) / union


def compute_length_normalized_score(
    score: float,
    num_tokens: int,
    length_penalty: float,
    has_bos: bool = True,
) -> float:
    """Normalizes cumulative log-probability strictly over generated road tokens (excluding BOS_TOKEN)."""
    road_len = max(1, int(num_tokens) - (1 if has_bos else 0))
    if length_penalty == 0.0:
        return float(score)
    return float(score) / (road_len ** float(length_penalty))


class ConstrainedBeamSearchExtractor:
    def __init__(self, model, tokenizer, topo_mask, device="cpu"):
        self.model = model.to(device)
        self.model.eval()
        self.tokenizer = tokenizer
        self.topo_mask = topo_mask
        self.device = device
        self.net = tokenizer.net

        # Pre-cache map-generic geometry from loaded SUMO network
        self.edge_lengths, self.edge_shapes, self.edge_midpoints = extract_edge_geometry_from_net(self.net)
        self.edge_coords = self.edge_midpoints

    def get_path_length_km(self, edge_list) -> float:
        total_m = sum(self.edge_lengths.get(eid, 0.0) for eid in edge_list)
        return total_m / 1000.0

    def extract_corridor(
        self,
        seed_edge: str,
        time_bin: int,
        day_type: int = 0,
        beam_width: int = 5,
        max_steps: int = 120,
        length_penalty: float = 0.7,
    ):
        """
        Runs batched Graph-Constrained Beam Search starting from [BOS_TOKEN, seed_token]
        so positional embeddings align identically with training sequences [BOS, e1, e2, ..., EOS].
        """
        seed_token = self.tokenizer.edge2token.get(seed_edge)
        if not seed_token:
            return None

        max_model_len = int(getattr(self.model, "max_len", 256))
        effective_max_steps = max(0, min(int(max_steps), max_model_len - 2))

        beams = [(0.0, [BOS_TOKEN, seed_token])]
        completed = []

        for _ in range(effective_max_steps):
            expandable = []
            for score, tokens in beams:
                curr_token = tokens[-1]
                legal_next = self.topo_mask.get_legal_next_tokens(curr_token)
                token_set = set(tokens)
                valid_next = [
                    t for t in legal_next
                    if t not in (BOS_TOKEN, PAD_TOKEN) and t not in token_set
                ]
                if not valid_next:
                    completed.append(
                        (compute_length_normalized_score(score, len(tokens), length_penalty, has_bos=True), tokens)
                    )
                else:
                    expandable.append((score, tokens, valid_next))

            if not expandable:
                break

            # Batched transformer forward pass across all active beams
            seq_batch = torch.tensor([item[1] for item in expandable], dtype=torch.long, device=self.device)
            n_beams = len(expandable)
            bin_tensor = torch.full((n_beams,), int(time_bin), dtype=torch.long, device=self.device)
            day_tensor = torch.full((n_beams,), int(day_type), dtype=torch.long, device=self.device)

            with torch.no_grad():
                batch_logits = self.model(seq_batch, bin_tensor, day_tensor)[:, -1, :]

            new_candidates = []
            for b_idx, (score, tokens, valid_next) in enumerate(expandable):
                logits_row = batch_logits[b_idx]
                legal_indices = torch.tensor(valid_next, dtype=torch.long, device=self.device)
                legal_logits = logits_row[legal_indices]
                log_probs = torch.log_softmax(legal_logits, dim=-1)

                top_k = min(beam_width, len(valid_next))
                top_probs, top_pos = torch.topk(log_probs, top_k)

                for lp, pos_i in zip(top_probs.tolist(), top_pos.tolist()):
                    next_t = valid_next[pos_i]
                    if next_t == EOS_TOKEN:
                        norm_s = compute_length_normalized_score(
                            score + lp, len(tokens), length_penalty, has_bos=True
                        )
                        completed.append((norm_s, tokens))
                    else:
                        new_candidates.append((score + lp, tokens + [next_t]))

            if not new_candidates:
                break

            new_candidates.sort(
                key=lambda x: compute_length_normalized_score(x[0], len(x[1]), length_penalty, has_bos=True),
                reverse=True,
            )
            beams = new_candidates[:beam_width]

        for score, tokens in beams:
            completed.append(
                (compute_length_normalized_score(score, len(tokens), length_penalty, has_bos=True), tokens)
            )

        if not completed:
            return None

        completed.sort(key=lambda x: x[0], reverse=True)
        best_tokens = completed[0][1]
        return self.tokenizer.decode(best_tokens)

    def _evaluate_corridor_coverage(
        self,
        corridor,
        trip_coords,
        catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
        station_spacing_m: float = DEFAULT_STATION_SPACING_M,
    ):
        """Strict multi-station forward-progression direct coverage using uniform ~250m stations."""
        if not corridor or trip_coords is None:
            return set()
        stations = sample_corridor_stations(
            corridor, self.edge_lengths, self.edge_midpoints, spacing_m=station_spacing_m
        )
        if len(stations) < 2:
            return set()
        orig_xs, orig_ys, dest_xs, dest_ys = trip_coords
        orig_xy = np.column_stack((orig_xs, orig_ys)).astype(np.float32)
        dest_xy = np.column_stack((dest_xs, dest_ys)).astype(np.float32)
        return get_direct_coverage_indices(stations, orig_xy, dest_xy, catchment_radius_m=catchment_radius_m)

    def build_transfer_overlay(
        self,
        corridors,
        max_walk_distance_m: float = DEFAULT_MAX_TRANSFER_WALK_M,
        walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
        station_spacing_m: float = DEFAULT_STATION_SPACING_M,
    ):
        """Builds map-generic station-indexed Layer-2 Transfer Overlay Graph."""
        return build_station_indexed_transfer_overlay(
            corridors=corridors,
            edge_lengths=self.edge_lengths,
            edge_midpoints=self.edge_midpoints,
            max_walk_distance_m=max_walk_distance_m,
            walk_speed_mps=walk_speed_mps,
            station_spacing_m=station_spacing_m,
        )

    def generate_all_bins(
        self,
        tokenized_dict,
        min_length_km: float = 1.5,
        jaccard_threshold: float = 0.70,
        coverage_tiers=(0.60, 0.70, 0.80, 0.90, 0.95, 1.00),
        output_prefix: str = "src/sumo_lmc/dynamic_soft_routes",
        length_penalty: float = 0.7,
        max_trunks: int = 28,
        raw_slice_counts: dict = None,
        catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
        station_spacing_m: float = DEFAULT_STATION_SPACING_M,
        write_default_prod: bool = True,
    ):
        """
        Generates soft routes across all 48 time bins for Weekdays and Weekends.
        Defines coverage tiers honestly as Normalized Arterial Coverage Tiers
        (% of max coverable corridor pool) while reporting absolute citywide coverage %.
        Exports routes, station-indexed Layer-2 overlays, and spatially aligned demand indices.
        """
        coverage_tiers = tuple(sorted(set(float(c) for c in coverage_tiers)))
        tier_pct_labels = [int(round(c * 100)) for c in coverage_tiers]

        print("==========================================================================")
        print("    GRAPH-CONSTRAINED BEAM SEARCH DEMAND-COVERAGE EXTRACTION")
        print(f"    NORMALIZED ARTERIAL TIERS: {tier_pct_labels}% (max_trunks={max_trunks}, gamma={length_penalty})")
        print("    TEMPORAL SCOPE: 48 BINS (WEEKDAY) + 48 BINS (WEEKEND)")
        print("==========================================================================")

        day_types = [
            (0, "weekday", 0),
            (1, "weekend", 48),
        ]

        generated_datasets = {}
        coverage_summary = {
            "definition": (
                "Normalized Arterial Coverage Tiers: fraction of max coverable corridor pool "
                f"(up to {max_trunks} trunks/bin). Absolute citywide 1-hop direct coverage is "
                "tracked alongside every tier."
            ),
            "max_trunks_per_bin": int(max_trunks),
            "length_penalty": float(length_penalty),
            "catchment_radius_m": float(catchment_radius_m),
            "station_spacing_m": float(station_spacing_m),
            "days": {},
        }

        for _, d_name, _ in day_types:
            coverage_summary["days"][d_name] = {
                str(int(round(cov * 100))): {"bins": {}, "aggregate": {}}
                for cov in coverage_tiers
            }
            for cov in coverage_tiers:
                generated_datasets[(d_name, cov)] = {}
                generated_datasets[(d_name, f"overlay_{cov}")] = {}

        os.makedirs(os.path.dirname(os.path.abspath(output_prefix)), exist_ok=True)

        for d_type, d_name, offset in day_types:
            print(f"\n>>> PROCESSING {d_name.upper()} SCHEDULE (48 TIME BINS)...")
            day_trips_by_bin = {}
            day_raw_counts = {}

            for bin_id in range(48):
                slice_id = offset + bin_id
                trips_data = tokenized_dict.get(str(slice_id), tokenized_dict.get(slice_id, []))
                day_trips_by_bin[str(bin_id)] = trips_data
                if raw_slice_counts is not None:
                    day_raw_counts[str(bin_id)] = int(
                        raw_slice_counts.get(str(slice_id), raw_slice_counts.get(slice_id, len(trips_data)))
                    )
                else:
                    day_raw_counts[str(bin_id)] = len(trips_data)

                valid_trips = []
                orig_xs, orig_ys, dest_xs, dest_ys = [], [], [], []
                seed_counts = {}

                for item in trips_data:
                    tokens = item["tokens"] if isinstance(item, dict) else item
                    if len(tokens) >= 3:
                        road_token = tokens[1]
                        seed_counts[road_token] = seed_counts.get(road_token, 0) + 1

                        if isinstance(item, dict) and "origin_xy" in item and item["origin_xy"] is not None:
                            ox, oy = item["origin_xy"]
                            dx, dy = item["dest_xy"]
                            orig_xs.append(ox)
                            orig_ys.append(oy)
                            dest_xs.append(dx)
                            dest_ys.append(dy)
                            valid_trips.append(item)

                num_trips = len(valid_trips)
                trip_coords = (
                    np.array(orig_xs, dtype=np.float32),
                    np.array(orig_ys, dtype=np.float32),
                    np.array(dest_xs, dtype=np.float32),
                    np.array(dest_ys, dtype=np.float32),
                ) if num_trips > 0 else None

                sorted_seeds = sorted(seed_counts.keys(), key=lambda t: seed_counts[t], reverse=True)
                candidate_seeds = [self.tokenizer.token2edge[t] for t in sorted_seeds[:60] if t in self.tokenizer.token2edge]

                if len(candidate_seeds) < 15:
                    for delta in (-1, 1, -2, 2):
                        adj_s = offset + ((bin_id + delta) % 48)
                        adj_trips = tokenized_dict.get(str(adj_s), tokenized_dict.get(adj_s, []))
                        for item in adj_trips[:60]:
                            tokens = item["tokens"] if isinstance(item, dict) else item
                            if len(tokens) >= 3:
                                e_name = self.tokenizer.token2edge.get(tokens[1])
                                if e_name and e_name not in candidate_seeds:
                                    candidate_seeds.append(e_name)
                                    if len(candidate_seeds) >= 30:
                                        break
                        if len(candidate_seeds) >= 30:
                            break

                candidate_corridors = []
                seen_corridors = set()
                for seed_edge in candidate_seeds:
                    corridor = self.extract_corridor(
                        seed_edge,
                        time_bin=bin_id,
                        day_type=d_type,
                        max_steps=120,
                        length_penalty=length_penalty,
                    )
                    if not corridor:
                        continue
                    corr_tuple = tuple(corridor)
                    if corr_tuple in seen_corridors:
                        continue
                    seen_corridors.add(corr_tuple)

                    length_km = self.get_path_length_km(corridor)
                    if length_km >= min_length_km:
                        cov_set = (
                            self._evaluate_corridor_coverage(
                                corridor,
                                trip_coords,
                                catchment_radius_m=catchment_radius_m,
                                station_spacing_m=station_spacing_m,
                            )
                            if trip_coords is not None
                            else set()
                        )
                        candidate_corridors.append({
                            "corridor": corridor,
                            "length_km": length_km,
                            "covered_trips": cov_set,
                            "coverage_count": len(cov_set),
                        })

                candidate_corridors.sort(key=lambda x: (x["coverage_count"], x["length_km"]), reverse=True)

                selected_corridors = []
                cum_covered_trips = set()
                step_covered_counts = []

                while candidate_corridors and len(selected_corridors) < max_trunks:
                    best_cand = None
                    best_marginal = -1
                    best_idx = -1

                    for idx, cand in enumerate(candidate_corridors):
                        is_redundant = any(
                            jaccard_overlap(cand["corridor"], existing["corridor"]) > jaccard_threshold
                            for existing in selected_corridors
                        )
                        if is_redundant:
                            continue

                        marginal = len(cand["covered_trips"] - cum_covered_trips)
                        if marginal > best_marginal:
                            best_marginal = marginal
                            best_cand = cand
                            best_idx = idx

                    if best_cand is None:
                        break

                    candidate_corridors.pop(best_idx)
                    selected_corridors.append(best_cand)
                    cum_covered_trips.update(best_cand["covered_trips"])
                    step_covered_counts.append(len(cum_covered_trips))

                all_trunks = [c["corridor"] for c in selected_corridors]
                max_coverable = len(cum_covered_trips)

                for cov in coverage_tiers:
                    pct_label = int(round(cov * 100))
                    if not all_trunks:
                        k_sel = 0
                        cov_at_k = 0
                    elif max_coverable == 0:
                        k_sel = len(all_trunks)
                        cov_at_k = 0
                    else:
                        target = cov * max_coverable
                        k_sel = len(all_trunks)
                        cov_at_k = step_covered_counts[-1]
                        for idx, c_cnt in enumerate(step_covered_counts):
                            if c_cnt >= target - 1e-9:
                                k_sel = idx + 1
                                cov_at_k = c_cnt
                                break

                    tier_trunks = all_trunks[:k_sel]
                    generated_datasets[(d_name, cov)][str(bin_id)] = tier_trunks
                    generated_datasets[(d_name, f"overlay_{cov}")][str(bin_id)] = self.build_transfer_overlay(
                        tier_trunks, station_spacing_m=station_spacing_m
                    )

                    norm_pct = (cov_at_k / max(1, max_coverable) * 100.0) if max_coverable > 0 else 100.0
                    abs_pct = (cov_at_k / max(1, num_trips) * 100.0) if num_trips > 0 else 0.0
                    coverage_summary["days"][d_name][str(pct_label)]["bins"][str(bin_id)] = {
                        "num_trunks": k_sel,
                        "normalized_arterial_cov_pct": round(norm_pct, 2),
                        "absolute_citywide_direct_cov_pct": round(abs_pct, 2),
                        "covered_trips": int(cov_at_k),
                        "total_sampled_trips": int(num_trips),
                        "max_coverable_trips": int(max_coverable),
                    }

                abs_pool_pct = (max_coverable / max(1, num_trips) * 100.0) if num_trips > 0 else 0.0
                print(
                    f"  {d_name.capitalize()} Bin {bin_id:02d}: {len(all_trunks)} max-pool trunks | "
                    f"Citywide 1-Hop Direct Pool: {abs_pool_pct:.1f}% ({max_coverable}/{num_trips})"
                )

            # Save tier files, overlays, and spatially aligned demand indices
            for cov in coverage_tiers:
                pct_str = int(round(cov * 100))
                pct_key = str(pct_str)
                bins_stats = coverage_summary["days"][d_name][pct_key]["bins"].values()
                coverage_summary["days"][d_name][pct_key]["aggregate"] = {
                    "mean_trunks_per_bin": round(float(np.mean([b["num_trunks"] for b in bins_stats])), 2),
                    "mean_normalized_arterial_cov_pct": round(
                        float(np.mean([b["normalized_arterial_cov_pct"] for b in bins_stats])), 2
                    ),
                    "mean_absolute_citywide_direct_cov_pct": round(
                        float(np.mean([b["absolute_citywide_direct_cov_pct"] for b in bins_stats])), 2
                    ),
                }

                routes_path = f"{output_prefix}_{d_name}_cov{pct_str}.json"
                with open(routes_path, "w", encoding="utf-8") as f:
                    json.dump(generated_datasets[(d_name, cov)], f, indent=2)
                print(f"[Export] Saved routes: {routes_path}")

                overlay_path = f"{output_prefix}_{d_name}_cov{pct_str}_overlay.json"
                with open(overlay_path, "w", encoding="utf-8") as f:
                    json.dump(generated_datasets[(d_name, f"overlay_{cov}")], f, indent=2)
                print(f"[Export] Saved overlay: {overlay_path}")

                demand_index = compute_corridor_demand_metadata(
                    routes_by_bin=generated_datasets[(d_name, cov)],
                    trips_by_bin=day_trips_by_bin,
                    edge_lengths=self.edge_lengths,
                    edge_midpoints=self.edge_midpoints,
                    raw_bin_counts=day_raw_counts,
                    catchment_radius_m=catchment_radius_m,
                    station_spacing_m=station_spacing_m,
                )
                generated_datasets[(d_name, f"demand_index_{cov}")] = demand_index
                demand_path = f"{output_prefix}_{d_name}_cov{pct_str}_demand_index.json"
                with open(demand_path, "w", encoding="utf-8") as f:
                    json.dump(demand_index, f, indent=2)
                print(f"[Export] Saved demand index: {demand_path}")

        summary_path = f"{output_prefix}_coverage_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(coverage_summary, f, indent=2)
        print(f"[Export] Saved honest coverage summary: {summary_path}")

        if write_default_prod:
            default_tier = max(coverage_tiers)
            with open(f"{output_prefix}.json", "w", encoding="utf-8") as f:
                json.dump(generated_datasets[("weekday", default_tier)], f, indent=2)
            with open(f"{output_prefix}_weekday_overlay.json", "w", encoding="utf-8") as f:
                json.dump(generated_datasets[("weekday", f"overlay_{default_tier}")], f, indent=2)
            with open(f"{output_prefix}_weekend_overlay.json", "w", encoding="utf-8") as f:
                json.dump(generated_datasets[("weekend", f"overlay_{default_tier}")], f, indent=2)
            with open(f"{output_prefix}_weekday_demand_index.json", "w", encoding="utf-8") as f:
                json.dump(generated_datasets[("weekday", f"demand_index_{default_tier}")], f, indent=2)
            with open(f"{output_prefix}_weekend_demand_index.json", "w", encoding="utf-8") as f:
                json.dump(generated_datasets[("weekend", f"demand_index_{default_tier}")], f, indent=2)
            default_pct = int(round(default_tier * 100))
            print(f"\n[Production Default] Linked {output_prefix}.json -> Weekday cov{default_pct} full pool.")

        generated_datasets["coverage_summary"] = coverage_summary
        return generated_datasets
