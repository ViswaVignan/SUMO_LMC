"""
beam_search.py - Graph-Constrained Beam Search & Demand-Coverage Soft Route Extractor
Generates continuous arterial corridors conditioned on 48 time bins and day type (weekday/weekend).
Extracts soft routes based on Cumulative Passenger Demand Coverage (60%, 70%, 80%, 90%),
removes the 41-edge bottleneck (allows max_steps=120), and generates Transfer Overlay metadata.
"""

import os
import json
import torch
import numpy as np

from .dataset import BOS_TOKEN, EOS_TOKEN, PAD_TOKEN

def jaccard_overlap(trunk_a, trunk_b):
    set_a = set(trunk_a)
    set_b = set(trunk_b)
    intersection = len(set_a.intersection(set_b))
    union = len(set_a.union(set_b))
    if union == 0:
        return 0.0
    return intersection / union


class ConstrainedBeamSearchExtractor:
    def __init__(self, model, tokenizer, topo_mask, device="cpu"):
        self.model = model.to(device)
        self.model.eval()
        self.tokenizer = tokenizer
        self.topo_mask = topo_mask
        self.device = device
        self.net = tokenizer.net
        
        # Pre-cache edge coordinates (midpoints) for fast distance lookups
        self.edge_coords = {}
        for eid in self.tokenizer.lscc_edges:
            try:
                sumo_edge = self.net.getEdge(eid)
                shape = sumo_edge.getShape()
                mid = shape[len(shape) // 2]
                self.edge_coords[eid] = (float(mid[0]), float(mid[1]))
            except Exception:
                pass

    def get_path_length_km(self, edge_list):
        total_m = 0.0
        for eid in edge_list:
            try:
                total_m += self.net.getEdge(eid).getLength()
            except Exception:
                pass
        return total_m / 1000.0

    def extract_corridor(
        self,
        seed_edge: str,
        time_bin: int,
        day_type: int = 0,
        beam_width: int = 5,
        max_steps: int = 120,
        length_penalty: float = 0.7
    ):
        """
        Runs Graph-Constrained Beam Search starting from a seed edge.
        max_steps=120 allows generating borough-spanning 6-10 km corridors.
        """
        seed_token = self.tokenizer.edge2token.get(seed_edge)
        if not seed_token:
            return None
            
        beams = [(0.0, [seed_token])]
        completed = []
        
        for step in range(max_steps):
            new_candidates = []
            
            for score, tokens in beams:
                curr_token = tokens[-1]
                legal_next = self.topo_mask.get_legal_next_tokens(curr_token)
                
                # Filter out tokens that would cause loops or are special
                valid_next = [
                    t for t in legal_next 
                    if t not in (BOS_TOKEN, PAD_TOKEN) and t not in tokens
                ]
                
                if not valid_next:
                    completed.append((score / (len(tokens) ** length_penalty), tokens))
                    continue
                    
                # Model inference for next-step logits
                seq_tensor = torch.tensor([tokens], dtype=torch.long, device=self.device)
                bin_tensor = torch.tensor([time_bin], dtype=torch.long, device=self.device)
                day_tensor = torch.tensor([day_type], dtype=torch.long, device=self.device)
                
                with torch.no_grad():
                    logits = self.model(seq_tensor, bin_tensor, day_tensor)[0, -1, :]
                    
                legal_indices = torch.tensor(valid_next, dtype=torch.long, device=self.device)
                legal_logits = logits[legal_indices]
                log_probs = torch.log_softmax(legal_logits, dim=-1)
                
                top_k = min(beam_width, len(valid_next))
                top_probs, top_idx = torch.topk(log_probs, top_k)
                
                for lp, idx in zip(top_probs.tolist(), top_idx.tolist()):
                    next_t = valid_next[idx]
                    if next_t == EOS_TOKEN:
                        completed.append(((score + lp) / (len(tokens) ** length_penalty), tokens))
                    else:
                        new_candidates.append((score + lp, tokens + [next_t]))
                        
            if not new_candidates:
                break
                
            new_candidates.sort(key=lambda x: x[0] / (len(x[1]) ** length_penalty), reverse=True)
            beams = new_candidates[:beam_width]
            
        for score, tokens in beams:
            completed.append((score / (len(tokens) ** length_penalty), tokens))
            
        if not completed:
            return None
            
        completed.sort(key=lambda x: x[0], reverse=True)
        best_tokens = completed[0][1]
        best_edges = self.tokenizer.decode(best_tokens)
        return best_edges

    def _evaluate_corridor_coverage(self, corridor, trip_coords, catchment_radius_m=500.0):
        """
        Accurate vectorized corridor coverage evaluation with multi-station sampling.
        A trip is covered if:
        1. Origin is within catchment (500m) of an access edge e_i on the corridor.
        2. Destination is within catchment (500m) of a downstream egress edge e_j on the corridor.
        3. Forward progression along travel direction: i < j.
        """
        if not corridor or trip_coords is None:
            return set()
            
        corr_coords = []
        for eid in corridor:
            if eid in self.edge_coords:
                corr_coords.append(self.edge_coords[eid])
                
        if len(corr_coords) < 3:
            return set()
            
        corr_arr = np.array(corr_coords, dtype=np.float32)
        # Sample representative access/egress stations along corridor (every ~200-300m)
        step = max(1, len(corr_arr) // 12)
        station_coords = corr_arr[::step]
        num_stations = len(station_coords)
        
        orig_xs, orig_ys, dest_xs, dest_ys = trip_coords
        catchment_sq = catchment_radius_m ** 2
        
        # Distance from all origins to all stations: [N_trips, N_stations]
        dx_orig = orig_xs[:, None] - station_coords[:, 0][None, :]
        dy_orig = orig_ys[:, None] - station_coords[:, 1][None, :]
        d_orig_sq = dx_orig ** 2 + dy_orig ** 2
        
        # Distance from all dests to all stations: [N_trips, N_stations]
        dx_dest = dest_xs[:, None] - station_coords[:, 0][None, :]
        dy_dest = dest_ys[:, None] - station_coords[:, 1][None, :]
        d_dest_sq = dx_dest ** 2 + dy_dest ** 2
        
        can_board = d_orig_sq <= catchment_sq
        can_alight = d_dest_sq <= catchment_sq
        
        has_board = can_board.any(axis=1)
        earliest_board = np.where(has_board, np.argmax(can_board, axis=1), num_stations)
        
        has_alight = can_alight.any(axis=1)
        reversed_alight = can_alight[:, ::-1]
        latest_alight = np.where(has_alight, num_stations - 1 - np.argmax(reversed_alight, axis=1), -1)
        
        covered_mask = (earliest_board < latest_alight)
        covered_indices = set(np.where(covered_mask)[0])
        return covered_indices

    def build_transfer_overlay(self, corridors, max_walk_distance_m=400.0):
        """
        Builds the Dual Transfer Overlay Graph (Professor's Layer 2 formulation):
        Nodes: Corridors
        Edges: Transfer links (walking distance / crossing between corridors)
        """
        nodes_meta = []
        for idx, corridor in enumerate(corridors):
            nodes_meta.append({
                "trunk_id": idx,
                "first_edge": corridor[0],
                "last_edge": corridor[-1],
                "length_km": round(self.get_path_length_km(corridor), 2),
                "num_edges": len(corridor)
            })
            
        transfer_edges = []
        # Check pairwise transfer connections between corridors
        for i in range(len(corridors)):
            trunk_a = corridors[i]
            # Downstream segment of trunk A
            egress_candidates = trunk_a[len(trunk_a)//2:]
            
            for j in range(len(corridors)):
                if i == j:
                    continue
                trunk_b = corridors[j]
                access_candidates = trunk_b[:len(trunk_b)//2 + 1]
                
                best_dist = float("inf")
                best_pair = None
                
                for e_a in egress_candidates:
                    if e_a not in self.edge_coords:
                        continue
                    xa, ya = self.edge_coords[e_a]
                    for e_b in access_candidates:
                        if e_b not in self.edge_coords:
                            continue
                        xb, yb = self.edge_coords[e_b]
                        d = np.sqrt((xa - xb) ** 2 + (ya - yb) ** 2)
                        if d < best_dist:
                            best_dist = d
                            best_pair = (e_a, e_b)
                            
                if best_dist <= max_walk_distance_m and best_pair is not None:
                    transfer_edges.append({
                        "from_trunk": i,
                        "to_trunk": j,
                        "from_edge": best_pair[0],
                        "to_edge": best_pair[1],
                        "walk_distance_m": round(best_dist, 1),
                        "walk_time_s": round(best_dist / 1.2, 1)  # 1.2 m/s walk speed
                    })
                    
        return {
            "num_nodes": len(nodes_meta),
            "nodes": nodes_meta,
            "transfer_edges": transfer_edges
        }

    def generate_all_bins(
        self,
        tokenized_dict,
        min_length_km: float = 1.5,
        jaccard_threshold: float = 0.70,
        coverage_tiers: list = [0.60, 0.70, 0.80, 0.90],
        output_prefix: str = "src/sumo_lmc/dynamic_soft_routes"
    ):
        """
        Generates soft routes across all 48 time bins for Weekdays and Weekends.
        Iteratively extracts corridors to satisfy cumulative demand coverage tiers.
        """
        print("==========================================================================")
        print("    GRAPH-CONSTRAINED BEAM SEARCH DEMAND-COVERAGE EXTRACTION")
        print("    TIERS: 60%, 70%, 80%, 90% PASSENGER DEMAND COVERAGE")
        print("    TEMPORAL SCOPE: 48 BINS (WEEKDAY) + 48 BINS (WEEKEND)")
        print("==========================================================================")
        
        day_types = [
            (0, "weekday", 0),   # day_type, name, slice_offset
            (1, "weekend", 48)
        ]
        
        generated_datasets = {}
        for d_type, d_name, offset in day_types:
            for cov in coverage_tiers:
                generated_datasets[(d_name, cov)] = {}
            # Overlay metadata for 80% default
            generated_datasets[(d_name, "overlay")] = {}
            
        for d_type, d_name, offset in day_types:
            print(f"\n>>> PROCESSING {d_name.upper()} SCHEDULE (48 TIME BINS)...")
            
            for bin_id in range(48):
                slice_id = offset + bin_id
                trips_data = tokenized_dict.get(str(slice_id), tokenized_dict.get(slice_id, []))
                
                # 1. Prepare trip coordinates array for fast numpy coverage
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
                    np.array(dest_ys, dtype=np.float32)
                ) if num_trips > 0 else None
                
                # 2. Select top seeds (both density seeds + cross-town connectors)
                sorted_seeds = sorted(seed_counts.keys(), key=lambda t: seed_counts[t], reverse=True)
                candidate_seeds = [self.tokenizer.token2edge[t] for t in sorted_seeds[:60]]
                
                # If off-peak has fewer seeds, borrow from adjacent bins
                if len(candidate_seeds) < 15:
                    for delta in [-1, 1, -2, 2]:
                        adj_s = offset + ((bin_id + delta) % 48)
                        adj_trips = tokenized_dict.get(str(adj_s), [])
                        for item in adj_trips[:60]:
                            tokens = item["tokens"] if isinstance(item, dict) else item
                            if len(tokens) >= 3:
                                r_tok = tokens[1]
                                e_name = self.tokenizer.token2edge.get(r_tok)
                                if e_name and e_name not in candidate_seeds:
                                    candidate_seeds.append(e_name)
                                    if len(candidate_seeds) >= 30:
                                        break
                        if len(candidate_seeds) >= 30:
                            break
                            
                # 3. Beam Search Corridor Generation
                candidate_corridors = []
                seen_corridors = set()
                
                for seed_edge in candidate_seeds:
                    corridor = self.extract_corridor(seed_edge, time_bin=bin_id, day_type=d_type, max_steps=120)
                    if corridor:
                        corr_tuple = tuple(corridor)
                        if corr_tuple in seen_corridors:
                            continue
                        seen_corridors.add(corr_tuple)
                        
                        length_km = self.get_path_length_km(corridor)
                        if length_km >= min_length_km:
                            # Evaluate coverage
                            cov_set = self._evaluate_corridor_coverage(corridor, trip_coords) if trip_coords else set()
                            candidate_corridors.append({
                                "corridor": corridor,
                                "length_km": length_km,
                                "covered_trips": cov_set,
                                "coverage_count": len(cov_set)
                            })
                            
                # Sort candidate corridors by initial coverage and length
                candidate_corridors.sort(key=lambda x: (x["coverage_count"], x["length_km"]), reverse=True)
                
                # 4. Greedy Submodular Set Coverage Extraction
                selected_corridors = []
                cum_covered_trips = set()
                tier_corridors = {cov: [] for cov in coverage_tiers}
                tier_reached = {cov: False for cov in coverage_tiers}
                
                while candidate_corridors and len(selected_corridors) < 28:
                    best_cand = None
                    best_marginal = -1
                    best_idx = -1
                    
                    for idx, cand in enumerate(candidate_corridors):
                        # Jaccard redundancy filter against already selected
                        is_redundant = False
                        for existing in selected_corridors:
                            if jaccard_overlap(cand["corridor"], existing["corridor"]) > jaccard_threshold:
                                is_redundant = True
                                break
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
                    
                    cov_pct = (len(cum_covered_trips) / max(1, num_trips)) if num_trips > 0 else 1.0
                    
                    # Check coverage tiers
                    for cov in coverage_tiers:
                        if not tier_reached[cov]:
                            tier_corridors[cov].append(best_cand["corridor"])
                            if cov_pct >= cov:
                                tier_reached[cov] = True
                                
                    if all(tier_reached.values()):
                        break
                        
                # Fill any remaining unfilled tiers with the best extracted set
                for cov in coverage_tiers:
                    if not tier_reached[cov]:
                        tier_corridors[cov] = [c["corridor"] for c in selected_corridors]
                    generated_datasets[(d_name, cov)][str(bin_id)] = tier_corridors[cov]
                    
                # Build transfer overlay for 80% default tier
                default_80_corrs = tier_corridors[0.80] if 0.80 in tier_corridors else [c["corridor"] for c in selected_corridors]
                overlay_data = self.build_transfer_overlay(default_80_corrs)
                generated_datasets[(d_name, "overlay")][str(bin_id)] = overlay_data
                
                final_cov_pct = (len(cum_covered_trips) / max(1, num_trips) * 100) if num_trips > 0 else 100.0
                print(f"  {d_name.capitalize()} Bin {bin_id:02d}: Extracted {len(selected_corridors)} trunks (Cumulative Demand Coverage: {final_cov_pct:.1f}%)")
                
        # 5. Save all multi-tier JSON outputs
        saved_files = []
        for d_type, d_name, offset in day_types:
            for cov in coverage_tiers:
                pct_str = int(cov * 100)
                file_path = f"{output_prefix}_{d_name}_cov{pct_str}.json"
                with open(file_path, "w") as f:
                    json.dump(generated_datasets[(d_name, cov)], f, indent=2)
                saved_files.append(file_path)
                print(f"[Export] Saved: {file_path}")
                
            # Save transfer overlay JSON
            overlay_file = f"{output_prefix}_{d_name}_overlay.json"
            with open(overlay_file, "w") as f:
                json.dump(generated_datasets[(d_name, "overlay")], f, indent=2)
            saved_files.append(overlay_file)
            print(f"[Export] Saved Transfer Overlay: {overlay_file}")
            
        # Write production default dynamic_soft_routes.json (Weekday 80% coverage)
        default_prod_file = f"{output_prefix}.json"
        with open(default_prod_file, "w") as f:
            json.dump(generated_datasets[("weekday", 0.80)], f, indent=2)
        print(f"\n[Production Default] Linked dynamic_soft_routes.json -> Weekday 80% Coverage ({default_prod_file})")
        
        return generated_datasets
