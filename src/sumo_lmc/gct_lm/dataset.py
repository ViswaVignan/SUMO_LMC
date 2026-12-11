"""
dataset.py - Spatial Tokenization & Month-Long Trajectory Dataset Builder
Extracts trips from NYC Taxi Jan 2016 (Weekday vs Weekend) with configurable
map-generic boundary polygon filtering, Winter Storm Jonas blizzard outlier removal,
5-core CPU cap, true arc-length edge midpoints, LSCC max-snap gating, and bounded-RAM
Algorithm-R reservoir sampling across 96 temporal slices (48 time bins x 2 day types).
"""

import os
import csv
import json
import multiprocessing
import numpy as np
import networkx as nx
import sumolib

try:
    from scipy.spatial import cKDTree
    _HAS_SCIPY_KDTREE = True
except Exception:
    cKDTree = None
    _HAS_SCIPY_KDTREE = False

from ..corridor_geometry import (
    compute_polyline_midpoint,
    load_boundary_config,
    points_in_polygon,
)

# Special tokens
PAD_TOKEN = 0
BOS_TOKEN = 1
EOS_TOKEN = 2
SPECIAL_TOKENS = ["[PAD]", "[BOS]", "[EOS]"]

# Legacy Manhattan bounding box kept only for external reference compatibility
MIN_LAT, MAX_LAT = 40.69, 40.88
MIN_LON, MAX_LON = -74.03, -73.90

# January 2016 Weekend Days (Jan 1 was Friday)
JAN_2016_WEEKEND_DAYS_ALL = {2, 3, 9, 10, 16, 17, 23, 24, 30, 31}
# Jan 23-24, 2016: Winter Storm Jonas travel ban (~78k trips vs ~410k normal)
JAN_2016_BLIZZARD_OUTLIER_DAYS = {23, 24}
JAN_2016_WEEKEND_DAYS = JAN_2016_WEEKEND_DAYS_ALL - JAN_2016_BLIZZARD_OUTLIER_DAYS

DEFAULT_BOUNDARY_JSON = os.path.join("configs", "manhattan_boundary.json")
MAX_CPU_WORKERS_HARD_CAP = 5


class SpatialTokenizer:
    """
    Bi-directional mapping between SUMO Edge IDs and integer Token IDs.
    """

    def __init__(self, lscc_edges_path: str, net_xml_path: str, max_snap_distance_m: float = 250.0):
        self.lscc_edges_path = lscc_edges_path
        self.net_xml_path = net_xml_path
        self.max_snap_distance_m = float(max_snap_distance_m) if max_snap_distance_m is not None else None

        with open(lscc_edges_path, "r", encoding="utf-8") as f:
            self.lscc_edges = json.load(f)

        self.edge_set = set(self.lscc_edges)

        self.token2edge = {PAD_TOKEN: "[PAD]", BOS_TOKEN: "[BOS]", EOS_TOKEN: "[EOS]"}
        self.edge2token = {"[PAD]": PAD_TOKEN, "[BOS]": BOS_TOKEN, "[EOS]": EOS_TOKEN}

        for idx, edge_id in enumerate(self.lscc_edges, start=3):
            self.token2edge[idx] = edge_id
            self.edge2token[edge_id] = idx

        self.vocab_size = len(self.token2edge)
        print(f"[Tokenizer] Vocab size: {self.vocab_size} (3 special + {len(self.lscc_edges)} LSCC edges)")

        print(f"[Tokenizer] Loading SUMO network from {net_xml_path}...")
        self.net = sumolib.net.readNet(net_xml_path)

        self._kdtree = None
        self._build_spatial_index()
        self._build_lscc_graph()

    def _build_spatial_index(self):
        edge_ids = []
        xs = []
        ys = []

        for eid in self.lscc_edges:
            sumo_edge = self.net.getEdge(eid)
            mid = compute_polyline_midpoint(sumo_edge.getShape())
            if mid is None:
                continue
            edge_ids.append(eid)
            xs.append(mid[0])
            ys.append(mid[1])

        self.indexed_edges = edge_ids
        self.edge_xs = np.array(xs, dtype=np.float64)
        self.edge_ys = np.array(ys, dtype=np.float64)
        if _HAS_SCIPY_KDTREE and len(self.indexed_edges) > 0:
            self._kdtree = cKDTree(np.column_stack((self.edge_xs, self.edge_ys)))
        print(f"[Tokenizer] Indexed {len(self.indexed_edges)} true-midpoint LSCC edges for spatial snapping.")

    def get_network_lon_lat_bbox(self):
        """Derives a map-generic lon/lat bounding polygon from the loaded SUMO network."""
        xmin, ymin, xmax, ymax = self.net.getBoundary()
        corners_xy = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
        corners_ll = [self.net.convertXY2LonLat(float(x), float(y)) for x, y in corners_xy]
        lons = [float(p[0]) for p in corners_ll]
        lats = [float(p[1]) for p in corners_ll]
        bbox = (min(lons), max(lons), min(lats), max(lats))
        poly = [[lons[0], lats[0]], [lons[1], lats[1]], [lons[2], lats[2]], [lons[3], lats[3]], [lons[0], lats[0]]]
        return bbox, poly

    def snap_gps_to_edge(self, lon: float, lat: float, max_snap_distance_m: float = None):
        """Converts GPS lon/lat to SUMO XY, then finds the nearest LSCC edge within max_snap_distance_m."""
        if not self.indexed_edges:
            return None, None
        limit_m = self.max_snap_distance_m if max_snap_distance_m is None else float(max_snap_distance_m)
        try:
            x, y = self.net.convertLonLat2XY(lon, lat)
            if self._kdtree is not None:
                dist, best_idx = self._kdtree.query([x, y], k=1)
                dist = float(dist)
                best_idx = int(best_idx)
            else:
                dx = self.edge_xs - x
                dy = self.edge_ys - y
                dist_sq = dx * dx + dy * dy
                best_idx = int(np.argmin(dist_sq))
                dist = float(np.sqrt(dist_sq[best_idx]))

            if limit_m is not None and dist > limit_m:
                return None, None
            return self.indexed_edges[best_idx], (float(x), float(y))
        except Exception:
            return None, None

    def _build_lscc_graph(self):
        """Builds a directed NetworkX graph over LSCC edges for path reconstruction."""
        print("[Tokenizer] Building directed edge connectivity graph...")
        self.graph = nx.DiGraph()

        for eid in self.lscc_edges:
            sumo_edge = self.net.getEdge(eid)
            self.graph.add_node(eid, length=float(sumo_edge.getLength()))

        for eid in self.lscc_edges:
            sumo_edge = self.net.getEdge(eid)
            for out_edge in sumo_edge.getOutgoing().keys():
                out_id = out_edge.getID()
                if out_id in self.edge_set:
                    self.graph.add_edge(eid, out_id, weight=float(out_edge.getLength()))

        print(f"[Tokenizer] LSCC Graph: {self.graph.number_of_nodes()} nodes, {self.graph.number_of_edges()} transitions.")

    def reconstruct_path(self, origin_edge: str, dest_edge: str):
        """Computes shortest-length path between origin and destination LSCC edges via bidirectional Dijkstra."""
        if origin_edge == dest_edge:
            return [origin_edge]
        try:
            _, path = nx.bidirectional_dijkstra(self.graph, source=origin_edge, target=dest_edge, weight="weight")
            return path
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    def encode(self, edge_list, add_special_tokens: bool = True):
        """Encodes an edge string list into integer token IDs."""
        tokens = []
        if add_special_tokens:
            tokens.append(BOS_TOKEN)
        for e in edge_list:
            if e in self.edge2token:
                tokens.append(self.edge2token[e])
        if add_special_tokens:
            tokens.append(EOS_TOKEN)
        return tokens

    def decode(self, token_list):
        """Decodes integer token IDs back to edge string IDs."""
        edges = []
        for t in token_list:
            if t in (PAD_TOKEN, BOS_TOKEN, EOS_TOKEN):
                continue
            if t in self.token2edge:
                edges.append(self.token2edge[t])
        return edges

    def save_vocab(self, out_path: str):
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({
                "token2edge": self.token2edge,
                "vocab_size": self.vocab_size,
            }, f, indent=2)
        print(f"[Tokenizer] Saved vocabulary to {out_path}")


# Worker state for bounded-CPU parallel path reconstruction
_GLOBAL_TOKENIZER = None


def _init_reconstruction_worker(lscc_edges_path: str, net_xml_path: str, max_snap_distance_m: float):
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"
    global _GLOBAL_TOKENIZER
    _GLOBAL_TOKENIZER = SpatialTokenizer(lscc_edges_path, net_xml_path, max_snap_distance_m=max_snap_distance_m)


def _reconstruct_slice_worker(args):
    slice_id, candidate_trips, max_trips, seed, max_snap_distance_m = args
    global _GLOBAL_TOKENIZER
    tokenizer = _GLOBAL_TOKENIZER

    rng = np.random.default_rng(int(seed) + int(slice_id))
    n_cand = len(candidate_trips)
    if n_cand == 0:
        return slice_id, []

    order = rng.permutation(n_cand)
    slice_records = []

    for idx in order:
        if len(slice_records) >= max_trips:
            break
        plon, plat, dlon, dlat = candidate_trips[int(idx)]
        orig_edge, orig_xy = tokenizer.snap_gps_to_edge(plon, plat, max_snap_distance_m=max_snap_distance_m)
        dest_edge, dest_xy = tokenizer.snap_gps_to_edge(dlon, dlat, max_snap_distance_m=max_snap_distance_m)
        if not orig_edge or not dest_edge or orig_edge == dest_edge:
            continue

        path = tokenizer.reconstruct_path(orig_edge, dest_edge)
        if path and 3 <= len(path) <= 80:
            tokens = tokenizer.encode(path, add_special_tokens=True)
            slice_records.append({
                "tokens": tokens,
                "origin_xy": orig_xy,
                "dest_xy": dest_xy,
            })

    return slice_id, slice_records


def _flush_polygon_batch(
    batch_rows,
    polygon_lon_lat,
    reservoirs,
    reservoir_cap,
    raw_slice_counts,
    rng,
):
    """Applies vectorized polygon checks on a candidate batch and updates Algorithm-R reservoirs."""
    if not batch_rows:
        return 0, 0

    arr_plon = np.array([r[1] for r in batch_rows], dtype=np.float64)
    arr_plat = np.array([r[2] for r in batch_rows], dtype=np.float64)
    arr_dlon = np.array([r[3] for r in batch_rows], dtype=np.float64)
    arr_dlat = np.array([r[4] for r in batch_rows], dtype=np.float64)

    in_poly = points_in_polygon(arr_plon, arr_plat, polygon_lon_lat) & points_in_polygon(
        arr_dlon, arr_dlat, polygon_lon_lat
    )

    kept_wkday = 0
    kept_wknd = 0
    for idx in np.where(in_poly)[0]:
        slice_id, plon, plat, dlon, dlat = batch_rows[int(idx)]
        cnt = raw_slice_counts[slice_id] + 1
        raw_slice_counts[slice_id] = cnt

        if slice_id < 48:
            kept_wkday += 1
        else:
            kept_wknd += 1

        res = reservoirs[slice_id]
        trip_tuple = (plon, plat, dlon, dlat)
        if len(res) < reservoir_cap:
            res.append(trip_tuple)
        else:
            j = int(rng.integers(0, cnt))
            if j < reservoir_cap:
                res[j] = trip_tuple

    return kept_wkday, kept_wknd


def extract_month_trips(
    csv_path: str,
    tokenizer: SpatialTokenizer,
    max_trips_per_slice: int = 2000,
    output_path: str = None,
    num_workers: int = None,
    boundary_json: str = DEFAULT_BOUNDARY_JSON,
    exclude_days: set = None,
    include_blizzard_days: bool = False,
    seed: int = 42,
    max_snap_distance_m: float = None,
):
    """
    Extracts trips from January 2016 into 96 temporal slices (0..47 weekday, 48..95 weekend),
    excluding Winter Storm Jonas blizzard outlier days {23, 24} by default and filtering by a
    map-generic boundary polygon using bounded-RAM reservoir sampling.
    """
    if exclude_days is not None:
        active_exclude_days = set(int(d) for d in exclude_days)
    elif include_blizzard_days:
        active_exclude_days = set()
    else:
        active_exclude_days = set(JAN_2016_BLIZZARD_OUTLIER_DAYS)

    # Resolve boundary polygon and max snap distance
    eff_snap_m = max_snap_distance_m
    if boundary_json and os.path.exists(boundary_json):
        bcfg = load_boundary_config(boundary_json)
        bbox = bcfg["bbox"]
        polygon_lon_lat = bcfg["polygon_lon_lat"]
        boundary_source = boundary_json
        if eff_snap_m is None:
            eff_snap_m = bcfg["max_snap_distance_m"]
    else:
        bbox, polygon_lon_lat = tokenizer.get_network_lon_lat_bbox()
        boundary_source = "net_xml_bbox"
        if eff_snap_m is None:
            eff_snap_m = tokenizer.max_snap_distance_m

    min_lon, max_lon, min_lat, max_lat = bbox

    eff_workers = min(max(1, int(num_workers) if num_workers is not None else 4), multiprocessing.cpu_count(), MAX_CPU_WORKERS_HARD_CAP)
    reservoir_cap = max(int(max_trips_per_slice) * 2, 4000)

    print("==========================================================================")
    print("    EXTRACTING FULL-MONTH NYC TAXI TRIPS (JANUARY 2016)")
    print("    SPLIT: 48 WEEKDAY BINS (0..47) + 48 WEEKEND BINS (48..95)")
    print(f"    BOUNDARY: {boundary_source} | EXCLUDED DAYS: {sorted(active_exclude_days) or 'None'}")
    print("==========================================================================")

    reservoirs = {s: [] for s in range(96)}
    raw_slice_counts = {s: 0 for s in range(96)}

    total_scanned = 0
    total_kept = 0
    weekday_count = 0
    weekend_count = 0
    excluded_outlier_count = 0

    rng = np.random.default_rng(int(seed))
    batch_rows = []
    BATCH_LIMIT = 50_000

    print(f"Streaming from: {csv_path} ...")
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_scanned += 1
            if total_scanned % 1_000_000 == 0:
                print(
                    f"  Scanned {total_scanned:,} rows | kept {total_kept:,} | "
                    f"excluded outliers {excluded_outlier_count:,}"
                )

            try:
                dt_str = row["tpep_pickup_datetime"]
                if not dt_str.startswith("2016-01-"):
                    continue
                day = int(dt_str[8:10])
                if not (1 <= day <= 31):
                    continue

                # Check excluded outlier days BEFORE day_type classification
                if day in active_exclude_days:
                    excluded_outlier_count += 1
                    continue

                plat = float(row["pickup_latitude"])
                plon = float(row["pickup_longitude"])
                dlat = float(row["dropoff_latitude"])
                dlon = float(row["dropoff_longitude"])

                # Fast tight bounding-box rejection before polygon batch check
                if not (min_lat <= plat <= max_lat and min_lon <= plon <= max_lon):
                    continue
                if not (min_lat <= dlat <= max_lat and min_lon <= dlon <= max_lon):
                    continue

                hour = int(dt_str[11:13])
                minute = int(dt_str[14:16])
                if not (0 <= hour <= 23 and 0 <= minute <= 59):
                    continue
                bin_id = (hour * 2) + (1 if minute >= 30 else 0)

                day_type = 1 if day in JAN_2016_WEEKEND_DAYS_ALL else 0
                slice_id = day_type * 48 + bin_id
                batch_rows.append((slice_id, plon, plat, dlon, dlat))

                if len(batch_rows) >= BATCH_LIMIT:
                    kw, kwe = _flush_polygon_batch(
                        batch_rows, polygon_lon_lat, reservoirs, reservoir_cap, raw_slice_counts, rng
                    )
                    weekday_count += kw
                    weekend_count += kwe
                    total_kept += kw + kwe
                    batch_rows.clear()
            except Exception:
                continue

    if batch_rows:
        kw, kwe = _flush_polygon_batch(
            batch_rows, polygon_lon_lat, reservoirs, reservoir_cap, raw_slice_counts, rng
        )
        weekday_count += kw
        weekend_count += kwe
        total_kept += kw + kwe
        batch_rows.clear()

    print(f"\nExtraction complete: Scanned {total_scanned:,} rows.")
    print(f"Excluded blizzard/outlier rows (days={sorted(active_exclude_days)}): {excluded_outlier_count:,}")
    print(f"Kept {total_kept:,} valid trips ({weekday_count:,} weekday, {weekend_count:,} weekend).")

    print(f"\n[Parallel Path Reconstruction] Dispatching 96 slices across {eff_workers} CPU workers (cap={MAX_CPU_WORKERS_HARD_CAP})...")
    tasks = [
        (s, reservoirs[s], max_trips_per_slice, seed, eff_snap_m)
        for s in range(96)
    ]

    tokenized_dataset = {}
    reconstructed_slice_counts = {}
    total_reconstructed = 0

    with multiprocessing.Pool(
        processes=eff_workers,
        initializer=_init_reconstruction_worker,
        initargs=(tokenizer.lscc_edges_path, tokenizer.net_xml_path, eff_snap_m),
    ) as pool:
        for slice_id, slice_records in pool.imap_unordered(_reconstruct_slice_worker, tasks):
            tokenized_dataset[str(slice_id)] = slice_records
            reconstructed_slice_counts[str(slice_id)] = len(slice_records)
            total_reconstructed += len(slice_records)
            dtype_label = "Weekday" if slice_id < 48 else "Weekend"
            b_label = slice_id % 48
            print(
                f"  Slice {slice_id:02d} ({dtype_label} Bin {b_label:02d}): "
                f"{len(slice_records)}/{raw_slice_counts[slice_id]:,} reconstructed"
            )

    print(f"\nTotal reconstructed & tokenized trips across all 96 slices: {total_reconstructed:,}")

    if output_path:
        out_abs = os.path.abspath(output_path)
        os.makedirs(os.path.dirname(out_abs), exist_ok=True)
        ordered_dataset = {str(s): tokenized_dataset.get(str(s), []) for s in range(96)}
        with open(out_abs, "w", encoding="utf-8") as f:
            json.dump(ordered_dataset, f)
        print(f"[Dataset] Saved tokenized dataset to {out_abs}")

        stem, _ = os.path.splitext(out_abs)
        meta_path = f"{stem}_metadata.json"
        metadata_payload = {
            "csv_path": csv_path,
            "boundary_source": boundary_source,
            "excluded_days": sorted(active_exclude_days),
            "include_blizzard_days": bool(include_blizzard_days),
            "max_snap_distance_m": eff_snap_m,
            "max_trips_per_slice": int(max_trips_per_slice),
            "reservoir_cap_per_slice": int(reservoir_cap),
            "seed": int(seed),
            "num_workers": int(eff_workers),
            "total_scanned_rows": int(total_scanned),
            "excluded_outlier_rows": int(excluded_outlier_count),
            "total_valid_in_boundary": int(total_kept),
            "weekday_kept_in_boundary": int(weekday_count),
            "weekend_kept_in_boundary": int(weekend_count),
            "total_reconstructed_samples": int(total_reconstructed),
            "raw_slice_counts": {str(s): int(raw_slice_counts[s]) for s in range(96)},
            "reconstructed_slice_counts": {str(s): int(reconstructed_slice_counts.get(str(s), 0)) for s in range(96)},
        }
        with open(meta_path, "w", encoding="utf-8") as mf:
            json.dump(metadata_payload, mf, indent=2)
        print(f"[Dataset] Saved extraction metadata to {meta_path}")

    return tokenized_dataset


def extract_7day_trips(csv_path, tokenizer, max_trips_per_bin=2000, output_path=None):
    return extract_month_trips(csv_path, tokenizer, max_trips_per_slice=max_trips_per_bin, output_path=output_path)
