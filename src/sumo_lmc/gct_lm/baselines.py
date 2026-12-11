"""
baselines.py - Fair Non-Transformer Corridor Discovery Baselines
Implements:
  1. Markov1Baseline: 1st-Order time-binned empirical Markov chain with hierarchical
     smoothed backoff, constrained beam search (beam=5, gamma=0.7), exact 90/10
     validation perplexity vs uniform-legal branching ceiling, and greedy set cover.
  2. SpatialBPEBaseline: Non-neural incremental Byte-Pair Encoding adjacent-edge merging
     producing loop-free, 100%-contiguous corridors selected via greedy set cover.

Both baselines share identical greedy set-cover parameters (min_length_km=1.5,
jaccard_threshold=0.70, max_trunks=28) and identical Layer-2 overlay + demand-index
export via corridor_geometry.py.
"""

import os
import json
import math
import time
import argparse
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

try:
    import torch
except Exception:
    torch = None

try:
    import sumolib
except Exception:
    sumolib = None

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

PAD_TOKEN = 0
BOS_TOKEN = 1
EOS_TOKEN = 2


def _jaccard_overlap(trunk_a: Sequence[str], trunk_b: Sequence[str]) -> float:
    set_a = set(trunk_a)
    set_b = set(trunk_b)
    union = len(set_a | set_b)
    return (len(set_a & set_b) / union) if union > 0 else 0.0


def _split_train_val_indices(total_samples: int, split_seed: int = 42) -> Tuple[List[int], List[int]]:
    if total_samples < 2:
        return list(range(total_samples)), []
    val_size = min(total_samples - 1, max(1, int(0.10 * total_samples)))
    train_size = total_samples - val_size
    if torch is not None:
        perm = torch.randperm(total_samples, generator=torch.Generator().manual_seed(int(split_seed))).tolist()
    else:
        rng = np.random.default_rng(int(split_seed))
        perm = rng.permutation(total_samples).tolist()
    return perm[:train_size], perm[train_size:]


def select_corridors_greedy_set_cover(
    candidate_corridors: Sequence[Sequence[str]],
    orig_xy: Optional[np.ndarray],
    dest_xy: Optional[np.ndarray],
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    min_length_km: float = 1.5,
    jaccard_threshold: float = 0.70,
    max_trunks: int = 28,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
    station_spacing_m: float = DEFAULT_STATION_SPACING_M,
) -> Tuple[List[List[str]], float]:
    """
    Shared submodular greedy set-cover selector (identical rules to GCT-LM).
    """
    candidates = []
    seen: Set[Tuple[str, ...]] = set()
    has_trips = orig_xy is not None and dest_xy is not None and len(orig_xy) > 0

    for corr in candidate_corridors:
        corr_list = list(corr)
        corr_tup = tuple(corr_list)
        if not corr_list or corr_tup in seen:
            continue
        seen.add(corr_tup)

        length_km = sum(float(edge_lengths.get(eid, 0.0)) for eid in corr_list) / 1000.0
        if length_km < min_length_km:
            continue

        if has_trips:
            stns = sample_corridor_stations(
                corr_list, edge_lengths, edge_midpoints, spacing_m=station_spacing_m
            )
            cov_set = (
                get_direct_coverage_indices(stns, orig_xy, dest_xy, catchment_radius_m=catchment_radius_m)
                if len(stns) >= 2
                else set()
            )
        else:
            cov_set = set()

        candidates.append({
            "corridor": corr_list,
            "length_km": length_km,
            "covered_trips": cov_set,
            "coverage_count": len(cov_set),
        })

    candidates.sort(key=lambda x: (x["coverage_count"], x["length_km"]), reverse=True)

    selected: List[List[str]] = []
    cum_covered: Set[int] = set()

    while candidates and len(selected) < int(max_trunks):
        best_cand = None
        best_marginal = -1
        best_idx = -1

        for idx, cand in enumerate(candidates):
            if any(_jaccard_overlap(cand["corridor"], ex) > jaccard_threshold for ex in selected):
                continue
            marginal = len(cand["covered_trips"] - cum_covered)
            if marginal > best_marginal:
                best_marginal = marginal
                best_cand = cand
                best_idx = idx

        if best_cand is None:
            break

        candidates.pop(best_idx)
        selected.append(best_cand["corridor"])
        cum_covered.update(best_cand["covered_trips"])

    n_trips = len(orig_xy) if has_trips else 0
    cov_pct = (len(cum_covered) / max(1, n_trips) * 100.0) if n_trips > 0 else 0.0
    return selected, cov_pct


def export_baseline_artifacts(
    output_dir: str,
    prefix_name: str,
    weekday_routes: Dict[str, List[List[str]]],
    weekend_routes: Dict[str, List[List[str]]],
    tokenized_dict: dict,
    edge_lengths: Dict[str, float],
    edge_midpoints: Dict[str, Tuple[float, float]],
    raw_slice_counts: Optional[Dict[str, int]] = None,
    catchment_radius_m: float = DEFAULT_CATCHMENT_RADIUS_M,
    station_spacing_m: float = DEFAULT_STATION_SPACING_M,
    max_walk_distance_m: float = DEFAULT_MAX_TRANSFER_WALK_M,
    walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
) -> dict:
    """Writes routes, station-indexed Layer-2 overlays, and demand-index files for weekday & weekend."""
    os.makedirs(output_dir, exist_ok=True)
    prefix = os.path.join(output_dir, prefix_name)

    with open(f"{prefix}_weekday.json", "w", encoding="utf-8") as f:
        json.dump(weekday_routes, f, indent=2)
    with open(f"{prefix}_weekend.json", "w", encoding="utf-8") as f:
        json.dump(weekend_routes, f, indent=2)
    with open(f"{prefix}.json", "w", encoding="utf-8") as f:
        json.dump(weekday_routes, f, indent=2)

    weekday_overlay = {
        str(b): build_station_indexed_transfer_overlay(
            corridors=weekday_routes.get(str(b), []),
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            max_walk_distance_m=max_walk_distance_m,
            walk_speed_mps=walk_speed_mps,
            station_spacing_m=station_spacing_m,
        )
        for b in range(48)
    }
    weekend_overlay = {
        str(b): build_station_indexed_transfer_overlay(
            corridors=weekend_routes.get(str(b), []),
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            max_walk_distance_m=max_walk_distance_m,
            walk_speed_mps=walk_speed_mps,
            station_spacing_m=station_spacing_m,
        )
        for b in range(48)
    }

    with open(f"{prefix}_weekday_overlay.json", "w", encoding="utf-8") as f:
        json.dump(weekday_overlay, f, indent=2)
    with open(f"{prefix}_weekend_overlay.json", "w", encoding="utf-8") as f:
        json.dump(weekend_overlay, f, indent=2)
    with open(f"{prefix}_overlay.json", "w", encoding="utf-8") as f:
        json.dump(weekday_overlay, f, indent=2)

    wkday_trips = {str(b): tokenized_dict.get(str(b), tokenized_dict.get(b, [])) for b in range(48)}
    wknd_trips = {str(b): tokenized_dict.get(str(b + 48), tokenized_dict.get(b + 48, [])) for b in range(48)}

    wkday_raw = (
        {str(b): int(raw_slice_counts.get(str(b), len(wkday_trips[str(b)]))) for b in range(48)}
        if raw_slice_counts
        else None
    )
    wknd_raw = (
        {str(b): int(raw_slice_counts.get(str(b + 48), len(wknd_trips[str(b)]))) for b in range(48)}
        if raw_slice_counts
        else None
    )

    wkday_di = compute_corridor_demand_metadata(
        routes_by_bin=weekday_routes,
        trips_by_bin=wkday_trips,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
        raw_bin_counts=wkday_raw,
        catchment_radius_m=catchment_radius_m,
        station_spacing_m=station_spacing_m,
    )
    wknd_di = compute_corridor_demand_metadata(
        routes_by_bin=weekend_routes,
        trips_by_bin=wknd_trips,
        edge_lengths=edge_lengths,
        edge_midpoints=edge_midpoints,
        raw_bin_counts=wknd_raw,
        catchment_radius_m=catchment_radius_m,
        station_spacing_m=station_spacing_m,
    )

    with open(f"{prefix}_weekday_demand_index.json", "w", encoding="utf-8") as f:
        json.dump(wkday_di, f, indent=2)
    with open(f"{prefix}_weekend_demand_index.json", "w", encoding="utf-8") as f:
        json.dump(wknd_di, f, indent=2)

    return {
        "routes_file": f"{prefix}.json",
        "weekday_overlay_file": f"{prefix}_weekday_overlay.json",
        "weekend_overlay_file": f"{prefix}_weekend_overlay.json",
    }


def _collect_bin_xy_and_seeds(trips_data: Sequence, tokenized_dict: dict, offset: int, bin_id: int):
    orig_xs, orig_ys, dest_xs, dest_ys = [], [], [], []
    seed_counts: Dict[int, int] = {}

    for item in trips_data:
        tokens = item["tokens"] if isinstance(item, dict) else item
        if len(tokens) >= 3:
            r_tok = int(tokens[1])
            seed_counts[r_tok] = seed_counts.get(r_tok, 0) + 1
            if isinstance(item, dict) and item.get("origin_xy") is not None and item.get("dest_xy") is not None:
                orig_xs.append(item["origin_xy"][0])
                orig_ys.append(item["origin_xy"][1])
                dest_xs.append(item["dest_xy"][0])
                dest_ys.append(item["dest_xy"][1])

    orig_xy = np.column_stack((orig_xs, orig_ys)).astype(np.float32) if orig_xs else np.empty((0, 2), dtype=np.float32)
    dest_xy = np.column_stack((dest_xs, dest_ys)).astype(np.float32) if dest_xs else np.empty((0, 2), dtype=np.float32)

    sorted_seeds = sorted(seed_counts.keys(), key=lambda t: seed_counts[t], reverse=True)[:60]
    if len(sorted_seeds) < 15:
        for delta in (-1, 1, -2, 2):
            adj_s = offset + ((bin_id + delta) % 48)
            adj_trips = tokenized_dict.get(str(adj_s), tokenized_dict.get(adj_s, []))
            for item in adj_trips[:60]:
                tokens = item["tokens"] if isinstance(item, dict) else item
                if len(tokens) >= 3:
                    rt = int(tokens[1])
                    if rt not in sorted_seeds:
                        sorted_seeds.append(rt)
                        if len(sorted_seeds) >= 30:
                            break
            if len(sorted_seeds) >= 30:
                break

    return orig_xy, dest_xy, sorted_seeds


class Markov1Baseline:
    """
    1st-Order Empirical Time-Binned Markov Chain + Graph-Constrained Beam Search.
    Uses identical beam width, length penalty, top-60 seed budget, and greedy set cover
    as GCT-LM to isolate the value of deep multi-step context modeling.
    """

    def __init__(
        self,
        alpha_smooth: float = 0.1,
        lambda_day: float = 1.0,
        lambda_global: float = 0.5,
    ):
        self.alpha_smooth = float(alpha_smooth)
        self.lambda_day = float(lambda_day)
        self.lambda_global = float(lambda_global)

        self.slice_counts: Dict[Tuple[int, int], Dict[int, Counter]] = {}
        self.day_counts: Dict[int, Dict[int, Counter]] = {0: {}, 1: {}}
        self.global_counts: Dict[int, Counter] = {}
        self._val_samples: List[Tuple[List[int], int, int]] = []

    def fit(self, tokenized_dict: dict, split_seed: int = 42):
        samples: List[Tuple[List[int], int, int]] = []
        for key in sorted(k for k in tokenized_dict.keys() if k != "metadata"):
            slice_id = int(key)
            day_type = 1 if slice_id >= 48 else 0
            time_bin = slice_id - 48 if slice_id >= 48 else slice_id
            for item in tokenized_dict[key]:
                tokens = item["tokens"] if isinstance(item, dict) else item
                if len(tokens) >= 3:
                    samples.append(([int(t) for t in tokens], time_bin, day_type))

        train_idx, val_idx = _split_train_val_indices(len(samples), split_seed=split_seed)
        self._val_samples = [samples[i] for i in val_idx]

        self.slice_counts = {(d, b): defaultdict(Counter) for d in (0, 1) for b in range(48)}
        self.day_counts = {0: defaultdict(Counter), 1: defaultdict(Counter)}
        self.global_counts = defaultdict(Counter)

        for idx in train_idx:
            tokens, time_bin, day_type = samples[idx]
            slc = self.slice_counts[(day_type, time_bin)]
            day_c = self.day_counts[day_type]
            for pos in range(len(tokens) - 1):
                u = tokens[pos]
                v = tokens[pos + 1]
                if v == PAD_TOKEN or u < 3:
                    continue
                slc[u][v] += 1
                day_c[u][v] += 1
                self.global_counts[u][v] += 1

        return self

    def transition_log_probs(
        self,
        curr_token: int,
        valid_next_tokens: Sequence[int],
        time_bin: int,
        day_type: int,
    ) -> np.ndarray:
        """
        Computes exact normalized smoothed transition log-probabilities over valid_next_tokens
        via hierarchical backoff: slice(day_type, time_bin) -> day_type -> global -> uniform.
        """
        k = len(valid_next_tokens)
        if k == 0:
            return np.empty((0,), dtype=np.float64)

        c_glob = self.global_counts.get(curr_token)
        c_day = self.day_counts.get(day_type, {}).get(curr_token)
        c_slc = self.slice_counts.get((day_type, int(time_bin) % 48), {}).get(curr_token)

        g_vals = np.array([c_glob.get(v, 0) if c_glob else 0 for v in valid_next_tokens], dtype=np.float64)
        d_vals = np.array([c_day.get(v, 0) if c_day else 0 for v in valid_next_tokens], dtype=np.float64)
        s_vals = np.array([c_slc.get(v, 0) if c_slc else 0 for v in valid_next_tokens], dtype=np.float64)

        n_g = float(g_vals.sum())
        p_glob = (g_vals + self.alpha_smooth) / (n_g + self.alpha_smooth * float(k))

        n_d = float(d_vals.sum())
        p_day = (d_vals + self.lambda_global * p_glob) / (n_d + self.lambda_global)

        n_s = float(s_vals.sum())
        p_slice = (s_vals + self.lambda_day * p_day) / (n_s + self.lambda_day)

        p_slice = np.clip(p_slice, 1e-12, 1.0)
        p_slice /= float(p_slice.sum())
        return np.log(p_slice)

    def evaluate_validation(self, legal_transitions: Dict[int, Iterable[int]]) -> dict:
        """
        Evaluates 1st-order Markov perplexity vs the exact physical uniform-legal
        out-degree branching ceiling on the shared 10% validation split.
        """
        total_nll = 0.0
        total_uniform_nll = 0.0
        total_correct = 0
        total_trans = 0
        sum_out_degree = 0
        invalid_gt = 0

        for tokens, time_bin, day_type in self._val_samples:
            for pos in range(len(tokens) - 1):
                src = tokens[pos]
                tgt = tokens[pos + 1]
                if src < 3 or tgt == PAD_TOKEN:
                    continue
                legal = sorted(t for t in legal_transitions.get(src, ()) if t not in (PAD_TOKEN, BOS_TOKEN))
                if not legal or tgt not in legal:
                    invalid_gt += 1
                    continue

                log_probs = self.transition_log_probs(src, legal, time_bin=time_bin, day_type=day_type)
                tgt_idx = legal.index(tgt)
                total_nll -= float(log_probs[tgt_idx])
                total_uniform_nll += math.log(len(legal))
                sum_out_degree += len(legal)
                if legal[int(np.argmax(log_probs))] == tgt:
                    total_correct += 1
                total_trans += 1

        avg_loss = total_nll / max(1, total_trans)
        avg_uniform_loss = total_uniform_nll / max(1, total_trans)
        return {
            "val_road_transitions": total_trans,
            "invalid_gt_transitions": invalid_gt,
            "avg_legal_out_degree": round(sum_out_degree / max(1, total_trans), 3),
            "uniform_legal_val_loss": round(avg_uniform_loss, 5),
            "uniform_legal_val_ppl": round(math.exp(min(avg_uniform_loss, 20.0)), 3),
            "markov_val_loss": round(avg_loss, 5),
            "markov_val_ppl": round(math.exp(min(avg_loss, 20.0)), 3),
            "markov_val_top1_acc_pct": round(total_correct / max(1, total_trans) * 100.0, 2),
        }

    def extract_corridor(
        self,
        seed_token: int,
        time_bin: int,
        day_type: int,
        legal_transitions: Dict[int, Iterable[int]],
        token2edge: Dict[int, str],
        beam_width: int = 5,
        max_steps: int = 120,
        length_penalty: float = 0.7,
    ) -> Optional[List[str]]:
        if seed_token not in token2edge or seed_token < 3:
            return None

        def _norm(s: float, n_road_toks: int) -> float:
            if length_penalty == 0.0:
                return s
            return s / (max(1, n_road_toks) ** length_penalty)

        beams: List[Tuple[float, List[int]]] = [(0.0, [int(seed_token)])]
        completed: List[Tuple[float, List[int]]] = []

        for _ in range(int(max_steps)):
            new_candidates: List[Tuple[float, List[int]]] = []
            for score, tokens in beams:
                curr = tokens[-1]
                token_set = set(tokens)
                valid_next = sorted(
                    int(t) for t in legal_transitions.get(curr, ())
                    if t not in (BOS_TOKEN, PAD_TOKEN) and t not in token_set
                )
                if not valid_next:
                    completed.append((_norm(score, len(tokens)), tokens))
                    continue

                log_probs = self.transition_log_probs(curr, valid_next, time_bin=time_bin, day_type=day_type)
                top_k = min(int(beam_width), len(valid_next))
                top_order = np.argsort(log_probs)[::-1][:top_k]

                for idx in top_order:
                    next_t = valid_next[int(idx)]
                    lp = float(log_probs[int(idx)])
                    if next_t == EOS_TOKEN:
                        completed.append((_norm(score + lp, len(tokens)), tokens))
                    else:
                        new_candidates.append((score + lp, tokens + [next_t]))

            if not new_candidates:
                break
            new_candidates.sort(key=lambda x: _norm(x[0], len(x[1])), reverse=True)
            beams = new_candidates[:int(beam_width)]

        for score, tokens in beams:
            completed.append((_norm(score, len(tokens)), tokens))

        if not completed:
            return None
        completed.sort(key=lambda x: x[0], reverse=True)
        return [token2edge[t] for t in completed[0][1] if t in token2edge and t >= 3]

    def extract_all_bins(
        self,
        tokenized_dict: dict,
        token2edge: Dict[int, str],
        legal_transitions: Dict[int, Iterable[int]],
        edge_lengths: Dict[str, float],
        edge_midpoints: Dict[str, Tuple[float, float]],
        min_length_km: float = 1.5,
        jaccard_threshold: float = 0.70,
        max_trunks: int = 28,
        beam_width: int = 5,
        length_penalty: float = 0.7,
    ) -> Tuple[Dict[str, List[List[str]]], Dict[str, List[List[str]]]]:
        weekday_routes: Dict[str, List[List[str]]] = {}
        weekend_routes: Dict[str, List[List[str]]] = {}

        for day_type, offset, out_dict in ((0, 0, weekday_routes), (1, 48, weekend_routes)):
            for bin_id in range(48):
                slice_id = offset + bin_id
                trips_data = tokenized_dict.get(str(slice_id), tokenized_dict.get(slice_id, []))
                orig_xy, dest_xy, seed_tokens = _collect_bin_xy_and_seeds(
                    trips_data, tokenized_dict, offset=offset, bin_id=bin_id
                )

                raw_corrs = []
                for st in seed_tokens:
                    corr = self.extract_corridor(
                        seed_token=st,
                        time_bin=bin_id,
                        day_type=day_type,
                        legal_transitions=legal_transitions,
                        token2edge=token2edge,
                        beam_width=beam_width,
                        max_steps=120,
                        length_penalty=length_penalty,
                    )
                    if corr:
                        raw_corrs.append(corr)

                selected, _ = select_corridors_greedy_set_cover(
                    candidate_corridors=raw_corrs,
                    orig_xy=orig_xy,
                    dest_xy=dest_xy,
                    edge_lengths=edge_lengths,
                    edge_midpoints=edge_midpoints,
                    min_length_km=min_length_km,
                    jaccard_threshold=jaccard_threshold,
                    max_trunks=max_trunks,
                )
                out_dict[str(bin_id)] = selected

        return weekday_routes, weekend_routes


class SpatialBPEBaseline:
    """
    Non-neural Byte-Pair Encoding baseline iteratively merging the most frequent
    loop-free adjacent edge pairs per temporal slice, followed by identical greedy set cover.
    """

    def __init__(self, max_merges: int = 400, min_pair_freq: int = 3):
        self.max_merges = int(max_merges)
        self.min_pair_freq = int(min_pair_freq)

    @staticmethod
    def extract_slice_candidates(
        edge_paths: Sequence[Sequence[str]],
        edge_lengths: Dict[str, float],
        min_length_km: float = 1.5,
        max_merges: int = 400,
        min_pair_freq: int = 3,
    ) -> List[List[str]]:
        if not edge_paths:
            return []

        edge_to_sym: Dict[str, int] = {}
        sym_to_edges: Dict[int, Tuple[str, ...]] = {}
        sym_edge_sets: Dict[int, Set[str]] = {}
        seqs: List[List[int]] = []

        for path in edge_paths:
            seq = []
            for eid in path:
                sym = edge_to_sym.get(eid)
                if sym is None:
                    sym = len(edge_to_sym)
                    edge_to_sym[eid] = sym
                    sym_to_edges[sym] = (eid,)
                    sym_edge_sets[sym] = {eid}
                seq.append(sym)
            if len(seq) >= 2:
                seqs.append(seq)

        if not seqs:
            return []

        pair_counts: Counter = Counter()
        pair_to_seqs: Dict[Tuple[int, int], Set[int]] = defaultdict(set)
        for s_idx, seq in enumerate(seqs):
            for i in range(len(seq) - 1):
                pair = (seq[i], seq[i + 1])
                pair_counts[pair] += 1
                pair_to_seqs[pair].add(s_idx)

        next_sym_id = len(sym_to_edges)
        candidates: List[List[str]] = []
        seen_candidates: Set[Tuple[str, ...]] = set()
        blocked_pairs: Set[Tuple[int, int]] = set()

        for _ in range(int(max_merges)):
            best_pair = None
            best_freq = 0

            # Deterministic max frequency tie-breaking
            for pair, cnt in sorted(pair_counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1])):
                if cnt < int(min_pair_freq):
                    break
                if pair in blocked_pairs:
                    continue
                a, b = pair
                if not sym_edge_sets[a].isdisjoint(sym_edge_sets[b]):
                    blocked_pairs.add(pair)
                    continue
                best_pair = pair
                best_freq = cnt
                break

            if best_pair is None or best_freq < int(min_pair_freq):
                break

            a, b = best_pair
            new_sym = next_sym_id
            next_sym_id += 1
            merged_edges = sym_to_edges[a] + sym_to_edges[b]
            sym_to_edges[new_sym] = merged_edges
            sym_edge_sets[new_sym] = sym_edge_sets[a] | sym_edge_sets[b]

            length_km = sum(float(edge_lengths.get(e, 0.0)) for e in merged_edges) / 1000.0
            if length_km >= min_length_km and merged_edges not in seen_candidates:
                seen_candidates.add(merged_edges)
                candidates.append(list(merged_edges))

            affected_indices = list(pair_to_seqs.get(best_pair, ()))
            for s_idx in affected_indices:
                old_seq = seqs[s_idx]
                if len(old_seq) < 2:
                    continue

                # Decrement old pairs
                for i in range(len(old_seq) - 1):
                    p = (old_seq[i], old_seq[i + 1])
                    pair_counts[p] -= 1
                    if pair_counts[p] <= 0:
                        pair_counts.pop(p, None)
                    pair_to_seqs[p].discard(s_idx)

                # Non-overlapping left-to-right merge
                new_seq: List[int] = []
                i = 0
                n = len(old_seq)
                while i < n:
                    if i + 1 < n and old_seq[i] == a and old_seq[i + 1] == b:
                        new_seq.append(new_sym)
                        i += 2
                    else:
                        new_seq.append(old_seq[i])
                        i += 1
                seqs[s_idx] = new_seq

                # Increment new pairs
                for i in range(len(new_seq) - 1):
                    p = (new_seq[i], new_seq[i + 1])
                    pair_counts[p] += 1
                    pair_to_seqs[p].add(s_idx)

            pair_to_seqs.pop(best_pair, None)

        # Also include long raw edge paths if any
        for path in edge_paths:
            tup = tuple(path)
            if tup not in seen_candidates:
                l_km = sum(float(edge_lengths.get(e, 0.0)) for e in tup) / 1000.0
                if l_km >= min_length_km and len(set(tup)) == len(tup):
                    seen_candidates.add(tup)
                    candidates.append(list(tup))

        return candidates

    def extract_all_bins(
        self,
        tokenized_dict: dict,
        token2edge: Dict[int, str],
        edge_lengths: Dict[str, float],
        edge_midpoints: Dict[str, Tuple[float, float]],
        min_length_km: float = 1.5,
        jaccard_threshold: float = 0.70,
        max_trunks: int = 28,
    ) -> Tuple[Dict[str, List[List[str]]], Dict[str, List[List[str]]]]:
        weekday_routes: Dict[str, List[List[str]]] = {}
        weekend_routes: Dict[str, List[List[str]]] = {}

        for day_type, offset, out_dict in ((0, 0, weekday_routes), (1, 48, weekend_routes)):
            for bin_id in range(48):
                slice_id = offset + bin_id
                trips_data = tokenized_dict.get(str(slice_id), tokenized_dict.get(slice_id, []))
                orig_xy, dest_xy, _ = _collect_bin_xy_and_seeds(
                    trips_data, tokenized_dict, offset=offset, bin_id=bin_id
                )

                edge_paths = []
                for item in trips_data:
                    tokens = item["tokens"] if isinstance(item, dict) else item
                    edges = [token2edge[int(t)] for t in tokens[1:-1] if int(t) in token2edge]
                    if len(edges) >= 3:
                        edge_paths.append(edges)

                cands = self.extract_slice_candidates(
                    edge_paths=edge_paths,
                    edge_lengths=edge_lengths,
                    min_length_km=min_length_km,
                    max_merges=self.max_merges,
                    min_pair_freq=self.min_pair_freq,
                )
                selected, _ = select_corridors_greedy_set_cover(
                    candidate_corridors=cands,
                    orig_xy=orig_xy,
                    dest_xy=dest_xy,
                    edge_lengths=edge_lengths,
                    edge_midpoints=edge_midpoints,
                    min_length_km=min_length_km,
                    jaccard_threshold=jaccard_threshold,
                    max_trunks=max_trunks,
                )
                out_dict[str(bin_id)] = selected

        return weekday_routes, weekend_routes


def _build_transitions_from_net(net, edge2token: Dict[str, int], lscc_edges: Sequence[str]) -> Dict[int, Set[int]]:
    lscc_set = set(lscc_edges)
    transitions: Dict[int, Set[int]] = {t: set() for t in range(len(lscc_edges) + 3)}
    for eid in lscc_edges:
        u = edge2token[eid]
        transitions[u].add(EOS_TOKEN)
        for out_edge in net.getEdge(eid).getOutgoing().keys():
            out_id = out_edge.getID()
            if out_id in lscc_set:
                transitions[u].add(edge2token[out_id])
    return transitions


def main():
    parser = argparse.ArgumentParser(description="Run Markov-1 + Beam Search & Spatial-BPE Baselines")
    parser.add_argument("--method", type=str, default="all", choices=["markov", "spatial_bpe", "all"])
    parser.add_argument("--net-xml", type=str, default="configs/manhattan_clean.net.xml")
    parser.add_argument("--lscc-edges", type=str, default="configs/lscc_edges.json")
    parser.add_argument("--vocab-json", type=str, default="data/gct_lm_cache/vocab.json")
    parser.add_argument("--trips-json", type=str, default="data/gct_lm_cache/trips_month_tokenized.json")
    parser.add_argument("--topo-cache", type=str, default="data/gct_lm_cache/topo_transitions.json")
    parser.add_argument("--output-dir", type=str, default="src/sumo_lmc")
    parser.add_argument("--tables-dir", type=str, default="paper/tables")
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--max-trunks", type=int, default=28)
    parser.add_argument("--min-length-km", type=float, default=1.5)
    parser.add_argument("--max-merges", type=int, default=400)
    parser.add_argument("--min-pair-freq", type=int, default=3)
    args = parser.parse_args()

    if sumolib is None:
        raise ImportError("sumolib is required to run baselines CLI.")

    with open(args.vocab_json, "r", encoding="utf-8") as f:
        vocab = json.load(f)
    token2edge = {int(k): v for k, v in vocab["token2edge"].items() if int(k) >= 3}
    edge2token = {v: k for k, v in token2edge.items()}

    with open(args.trips_json, "r", encoding="utf-8") as f:
        tokenized_dict = json.load(f)

    stem, _ = os.path.splitext(args.trips_json)
    meta_path = f"{stem}_metadata.json"
    raw_slice_counts = {}
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as mf:
            raw_slice_counts = json.load(mf).get("raw_slice_counts", {})

    print(f"[Baselines] Reading SUMO net: {args.net_xml}")
    net = sumolib.net.readNet(args.net_xml)
    edge_lengths, _, edge_midpoints = extract_edge_geometry_from_net(net)

    if args.topo_cache and os.path.exists(args.topo_cache):
        with open(args.topo_cache, "r", encoding="utf-8") as tf:
            legal_transitions = {int(k): set(v) for k, v in json.load(tf).items()}
    else:
        with open(args.lscc_edges, "r", encoding="utf-8") as lf:
            lscc_edges = json.load(lf)
        legal_transitions = _build_transitions_from_net(net, edge2token, lscc_edges)

    if args.method in ("markov", "all"):
        t0 = time.time()
        print("\n>>> Running 1st-Order Markov + Constrained Beam Search Baseline...")
        mk = Markov1Baseline().fit(tokenized_dict, split_seed=args.split_seed)
        val_metrics = mk.evaluate_validation(legal_transitions)
        print(f"  [Markov-1 Validation] {val_metrics}")

        os.makedirs(args.tables_dir, exist_ok=True)
        with open(os.path.join(args.tables_dir, "markov_val_metrics.json"), "w", encoding="utf-8") as mf:
            json.dump(val_metrics, mf, indent=2)

        wkday_mk, wknd_mk = mk.extract_all_bins(
            tokenized_dict=tokenized_dict,
            token2edge=token2edge,
            legal_transitions=legal_transitions,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            min_length_km=args.min_length_km,
            max_trunks=args.max_trunks,
        )
        export_baseline_artifacts(
            output_dir=args.output_dir,
            prefix_name="dynamic_soft_routes_markov",
            weekday_routes=wkday_mk,
            weekend_routes=wknd_mk,
            tokenized_dict=tokenized_dict,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            raw_slice_counts=raw_slice_counts,
        )
        print(f"  Markov-1 baseline exported in {time.time() - t0:.2f}s.")

    if args.method in ("spatial_bpe", "all"):
        t0 = time.time()
        print("\n>>> Running Spatial-BPE Baseline...")
        bpe = SpatialBPEBaseline(max_merges=args.max_merges, min_pair_freq=args.min_pair_freq)
        wkday_bpe, wknd_bpe = bpe.extract_all_bins(
            tokenized_dict=tokenized_dict,
            token2edge=token2edge,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            min_length_km=args.min_length_km,
            max_trunks=args.max_trunks,
        )
        export_baseline_artifacts(
            output_dir=args.output_dir,
            prefix_name="dynamic_soft_routes_spatial_bpe",
            weekday_routes=wkday_bpe,
            weekend_routes=wknd_bpe,
            tokenized_dict=tokenized_dict,
            edge_lengths=edge_lengths,
            edge_midpoints=edge_midpoints,
            raw_slice_counts=raw_slice_counts,
        )
        print(f"  Spatial-BPE baseline exported in {time.time() - t0:.2f}s.")


if __name__ == "__main__":
    main()
