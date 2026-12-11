#!/usr/bin/env python3
"""
extract_24hr_trips_feb.py — Harmonized Unseen Test Trip Extractor (February 2016)
=================================================================================
Fixes BH-9 parameter and unit drift:
  - Request unit is strictly 1 original taxi trip = 1 ride request (no group_id splitting).
  - Map-generic polygon filtering via configs/manhattan_boundary.json and corridor_geometry.
  - Pure stdlib csv + numpy batched polygon checks (< 50 MB RAM, no pandas/DuckDB required).
  - Supports arbitrary --sample-rate (10%, 50%, 100%) and arbitrary --dates lists.
"""

import os
import sys
import csv
import argparse
from typing import Dict, List, Sequence, Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../../.."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from sumo_lmc.corridor_geometry import load_boundary_config, points_in_polygon

DEFAULT_INPUT_CSV = os.path.join(PROJECT_ROOT, "data", "yellow_tripdata_2016-02.csv")
DEFAULT_BOUNDARY_JSON = os.path.join(PROJECT_ROOT, "configs", "manhattan_boundary.json")
DEFAULT_OUTPUT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../data"))
DEFAULT_DATES_ARG = "tuesday:2016-02-09,saturday:2016-02-13"

OUTPUT_COLUMNS = [
    "tpep_pickup_datetime",
    "passenger_count",
    "pickup_longitude",
    "pickup_latitude",
    "dropoff_longitude",
    "dropoff_latitude",
    "request_id",
    "group_id",
]


def parse_date_specs(dates_arg: str) -> List[Tuple[str, str]]:
    """Parses comma-separated 'label:YYYY-MM-DD' specs."""
    specs: List[Tuple[str, str]] = []
    for part in dates_arg.split(","):
        item = part.strip()
        if not item:
            continue
        if ":" not in item:
            raise ValueError(f"Invalid date spec '{item}'. Expected 'label:YYYY-MM-DD'.")
        label, date_str = item.split(":", 1)
        specs.append((label.strip(), date_str.strip()))
    if not specs:
        raise ValueError("No valid date specs supplied.")
    return specs


def _flush_batch(batch_rows, polygon_lon_lat, binned_by_date: Dict[str, List[List[tuple]]]):
    if not batch_rows:
        return 0
    arr_plon = np.array([r[3] for r in batch_rows], dtype=np.float64)
    arr_plat = np.array([r[4] for r in batch_rows], dtype=np.float64)
    arr_dlon = np.array([r[5] for r in batch_rows], dtype=np.float64)
    arr_dlat = np.array([r[6] for r in batch_rows], dtype=np.float64)

    mask = points_in_polygon(arr_plon, arr_plat, polygon_lon_lat) & points_in_polygon(
        arr_dlon, arr_dlat, polygon_lon_lat
    )
    kept = 0
    for idx in np.where(mask)[0]:
        date_str, bin_id, dt_str, plon, plat, dlon, dlat, pax_cnt = batch_rows[int(idx)]
        binned_by_date[date_str][bin_id].append((dt_str, pax_cnt, plon, plat, dlon, dlat))
        kept += 1
    return kept


def extract_days_from_csv(
    input_csv: str,
    date_specs: Sequence[Tuple[str, str]],
    boundary_json: str = DEFAULT_BOUNDARY_JSON,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    sample_rate: float = 0.10,
    seed: int = 42,
    batch_limit: int = 50_000,
) -> Dict[str, str]:
    """
    Streams input_csv, filters target dates against boundary_json polygon, applies
    optional 48-bin stratified sampling, and writes chronological 1-trip-per-row CSVs.
    """
    os.makedirs(output_dir, exist_ok=True)
    bcfg = load_boundary_config(boundary_json)
    polygon = bcfg["polygon_lon_lat"]
    min_lon, max_lon, min_lat, max_lat = bcfg["bbox"]

    target_dates = {date_str: label for label, date_str in date_specs}
    binned_by_date: Dict[str, List[List[tuple]]] = {
        date_str: [[] for _ in range(48)] for _, date_str in date_specs
    }

    print("=" * 75)
    print(" HARMONIZED TEST TRIP EXTRACTOR (1 TAXI TRIP = 1 REQUEST)")
    print(f" Input: {input_csv} | Boundary: {boundary_json}")
    print(f" Dates: {list(date_specs)} | Sample rate: {sample_rate * 100:.1f}% | Seed: {seed}")
    print("=" * 75)

    total_scanned = 0
    total_valid = 0
    batch_rows = []

    with open(input_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_scanned += 1
            if total_scanned % 1_000_000 == 0:
                print(f"  Scanned {total_scanned:,} rows | kept {total_valid:,} valid trips...")

            try:
                dt_str = row["tpep_pickup_datetime"].strip()
                if len(dt_str) < 16:
                    continue
                date_str = dt_str[:10]
                if date_str not in target_dates:
                    continue

                pax_raw = row.get("passenger_count", "1")
                pax_cnt = int(float(pax_raw)) if pax_raw != "" else 1
                if pax_cnt <= 0:
                    continue

                plat = float(row["pickup_latitude"])
                plon = float(row["pickup_longitude"])
                dlat = float(row["dropoff_latitude"])
                dlon = float(row["dropoff_longitude"])

                if not (min_lat <= plat <= max_lat and min_lon <= plon <= max_lon):
                    continue
                if not (min_lat <= dlat <= max_lat and min_lon <= dlon <= max_lon):
                    continue

                hour = int(dt_str[11:13])
                minute = int(dt_str[14:16])
                if not (0 <= hour <= 23 and 0 <= minute <= 59):
                    continue
                bin_id = (hour * 2) + (1 if minute >= 30 else 0)

                batch_rows.append((date_str, bin_id, dt_str, plon, plat, dlon, dlat, pax_cnt))
                if len(batch_rows) >= batch_limit:
                    total_valid += _flush_batch(batch_rows, polygon, binned_by_date)
                    batch_rows.clear()
            except (KeyError, TypeError, ValueError):
                continue

    if batch_rows:
        total_valid += _flush_batch(batch_rows, polygon, binned_by_date)
        batch_rows.clear()

    print(f"\nScan complete: {total_scanned:,} total rows -> {total_valid:,} in-boundary trips.")

    pct_tag = f"{int(round(sample_rate * 100))}pct"
    written_files: Dict[str, str] = {}

    for label, date_str in date_specs:
        bins = binned_by_date[date_str]
        full_day_cnt = sum(len(b) for b in bins)
        selected_rows: List[tuple] = []

        if sample_rate >= 1.0:
            for b_rows in bins:
                selected_rows.extend(b_rows)
        elif sample_rate > 0.0:
            for bin_id, b_rows in enumerate(bins):
                if not b_rows:
                    continue
                rng = np.random.default_rng(int(seed) + bin_id)
                n_keep = min(len(b_rows), max(1, int(round(len(b_rows) * sample_rate))))
                chosen_idx = rng.choice(len(b_rows), size=n_keep, replace=False)
                for ci in np.sort(chosen_idx):
                    selected_rows.append(b_rows[int(ci)])

        selected_rows.sort(key=lambda r: r[0])

        out_tagged = os.path.join(output_dir, f"filtered_trips_{label}_{date_str}_{pct_tag}.csv")
        with open(out_tagged, "w", newline="", encoding="utf-8") as out_f:
            writer = csv.writer(out_f)
            writer.writerow(OUTPUT_COLUMNS)
            for req_id, (dt_str, pax_cnt, plon, plat, dlon, dlat) in enumerate(selected_rows):
                writer.writerow([dt_str, pax_cnt, plon, plat, dlon, dlat, req_id, req_id])

        written_files[label] = out_tagged
        if abs(sample_rate - 0.10) < 1e-6:
            compat_csv = os.path.join(output_dir, f"filtered_trips_{label}_{date_str}.csv")
            with open(compat_csv, "w", newline="", encoding="utf-8") as cf:
                writer = csv.writer(cf)
                writer.writerow(OUTPUT_COLUMNS)
                for req_id, (dt_str, pax_cnt, plon, plat, dlon, dlat) in enumerate(selected_rows):
                    writer.writerow([dt_str, pax_cnt, plon, plat, dlon, dlat, req_id, req_id])

        print(
            f"  [{label} | {date_str}] 100% pool={full_day_cnt:,} -> kept={len(selected_rows):,} "
            f"requests -> {out_tagged}"
        )

    return written_files


def main():
    parser = argparse.ArgumentParser(description="Harmonized Test Trip Extractor (1 Trip = 1 Request)")
    parser.add_argument("--input-csv", type=str, default=DEFAULT_INPUT_CSV)
    parser.add_argument("--dates", type=str, default=DEFAULT_DATES_ARG)
    parser.add_argument("--sample-rate", type=float, default=0.10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--boundary-json", type=str, default=DEFAULT_BOUNDARY_JSON)
    parser.add_argument("--output-dir", type=str, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    extract_days_from_csv(
        input_csv=args.input_csv,
        date_specs=parse_date_specs(args.dates),
        boundary_json=args.boundary_json,
        output_dir=args.output_dir,
        sample_rate=args.sample_rate,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
