#!/usr/bin/env python3
"""
extract_100pct_trips_feb.py — High-Performance 100% Demand Taxi Extractor (February 2016)
========================================================================================
Extracts 100% of all Manhattan taxi trips from the unseen test dataset:
  1. Tuesday, February 9, 2016 (Weekday Commuter Dynamics)
  2. Saturday, February 13, 2016 (Weekend Leisure / Nightlife Dynamics)

Uses DuckDB for ultra-fast multi-threaded projection and filtering.
"""

import os
import sys
import time
import duckdb
import pandas as pd
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "experiments/eval_100pct_fleet4000/data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

INPUT_CSV = os.path.join(DATA_DIR, "yellow_tripdata_2016-02.csv")

def extract_day(date_str: str, day_name: str):
    print(f"\n>>> [DuckDB] Extracting 100% trips for {day_name.upper()} ({date_str})...")
    out_csv = os.path.join(OUTPUT_DIR, f"filtered_trips_{day_name}_100pct.csv")
    if os.path.exists(out_csv):
        print(f"       Already exists: {out_csv} ({os.path.getsize(out_csv)/1024/1024:.1f} MB)")
        return out_csv
        
    con = duckdb.connect()
    con.execute("PRAGMA threads=8")
    query = f"""
    COPY (
        SELECT 
            tpep_pickup_datetime,
            passenger_count,
            pickup_longitude,
            pickup_latitude,
            dropoff_longitude,
            dropoff_latitude
        FROM '{INPUT_CSV}'
        WHERE CAST(tpep_pickup_datetime AS DATE) = '{date_str}'
          AND pickup_longitude BETWEEN -74.0200 AND -73.9100
          AND pickup_latitude BETWEEN 40.7000 AND 40.8800
          AND dropoff_longitude BETWEEN -74.0200 AND -73.9100
          AND dropoff_latitude BETWEEN 40.7000 AND 40.8800
          AND passenger_count > 0
        ORDER BY tpep_pickup_datetime
    ) TO '{out_csv}' (HEADER, DELIMITER ',')
    """
    t0 = time.time()
    con.execute(query)
    t1 = time.time()
    print(f"       Extracted {out_csv} in {t1 - t0:.2f}s ({os.path.getsize(out_csv)/1024/1024:.1f} MB)")
    return out_csv

if __name__ == "__main__":
    extract_day("2016-02-09", "tuesday")
    extract_day("2016-02-13", "saturday")

