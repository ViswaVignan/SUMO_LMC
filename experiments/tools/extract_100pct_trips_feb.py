#!/usr/bin/env python3
"""
extract_100pct_trips_feb.py — Large-Scale 100% Demand Extractor Wrapper
Delegates cleanly to extract_24hr_trips_feb.py (sample_rate=1.0, config polygon,
1 trip = 1 request) so 10% and 100% scales share one identical spatial & request definition.
"""

import os
import sys
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
H2H_TOOLS_DIR = os.path.join(PROJECT_ROOT, "experiments", "eval_24hr_head_to_head", "tools")
if H2H_TOOLS_DIR not in sys.path:
    sys.path.insert(0, H2H_TOOLS_DIR)

from extract_24hr_trips_feb import (
    DEFAULT_BOUNDARY_JSON,
    DEFAULT_DATES_ARG,
    DEFAULT_INPUT_CSV,
    extract_days_from_csv,
    parse_date_specs,
)

DEFAULT_100PCT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "paper", "experiments", "data_100pct")


def main():
    parser = argparse.ArgumentParser(description="Extract 100% Unseen Test Trips (Harmonized)")
    parser.add_argument("--input-csv", type=str, default=DEFAULT_INPUT_CSV)
    parser.add_argument("--dates", type=str, default=DEFAULT_DATES_ARG)
    parser.add_argument("--boundary-json", type=str, default=DEFAULT_BOUNDARY_JSON)
    parser.add_argument("--output-dir", type=str, default=DEFAULT_100PCT_OUTPUT_DIR)
    args = parser.parse_args()

    extract_days_from_csv(
        input_csv=args.input_csv,
        date_specs=parse_date_specs(args.dates),
        boundary_json=args.boundary_json,
        output_dir=args.output_dir,
        sample_rate=1.0,
        seed=42,
    )


if __name__ == "__main__":
    main()
