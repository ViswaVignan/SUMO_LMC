#!/usr/bin/env python3
"""
Stage 2: Fair Offline Baselines & Unified 5-Method Corridor Discovery Benchmark.

Executes:
  1. TopoScan (Full & Matched-M) extraction + Layer-2 overlays + demand index
  2. 1st-Order Markov + Beam Search & Spatial-BPE baseline extraction
  3. Unified 5-method offline benchmark comparison (strict all methods)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List

RUNNER_DIR = Path(__file__).resolve().parent
if str(RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(RUNNER_DIR))

from common import (  # noqa: E402
    DEFAULT_STATUS_FILE,
    MAX_CPU_CORES,
    RAM_LAUNCH_CEILING_GB,
    REPO_ROOT,
    StageStatusStore,
    run_job_queue,
)


def build_stage2_jobs(
    routes_dir: Path,
    tables_dir: Path,
    logs_dir: Path,
    num_workers: int,
    split_seed: int,
    matched_max_trunks: int,
) -> List[Dict[str, Any]]:
    eff_workers = min(max(1, int(num_workers)), MAX_CPU_CORES - 1)
    gct_wkday = routes_dir / "dynamic_soft_routes_weekday_cov100.json"
    gct_wknd = routes_dir / "dynamic_soft_routes_weekend_cov100.json"

    jobs: List[Dict[str, Any]] = [
        {
            "job_id": "toposcan_extract",
            "cmd": [
                sys.executable,
                "-m", "sumo_lmc.train_soft_routes",
                "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
                "--vocab-json", str(REPO_ROOT / "data" / "gct_lm_cache" / "vocab.json"),
                "--trips-json", str(REPO_ROOT / "data" / "gct_lm_cache" / "trips_month_tokenized.json"),
                "--output-dir", str(routes_dir),
                "--gct-weekday-json", str(gct_wkday),
                "--gct-weekend-json", str(gct_wknd),
                "--matched-max-trunks", str(matched_max_trunks),
                "--split-seed", str(split_seed),
                "--num-workers", str(eff_workers),
            ],
            "log_path": str(logs_dir / "stage2_toposcan_extract.log"),
            "required_outputs": [
                str(routes_dir / "dynamic_soft_routes_toposcan_weekday.json"),
                str(routes_dir / "dynamic_soft_routes_toposcan_matched_weekday.json"),
                str(routes_dir / "dynamic_soft_routes_toposcan_matched_weekend.json"),
                str(routes_dir / "dynamic_soft_routes_toposcan_matched_weekday_overlay.json"),
                str(routes_dir / "dynamic_soft_routes_toposcan_matched_weekday_demand_index.json"),
            ],
        },
        {
            "job_id": "markov_and_spatial_bpe",
            "cmd": [
                sys.executable,
                "-m", "sumo_lmc.gct_lm.baselines",
                "--method", "all",
                "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
                "--lscc-edges", str(REPO_ROOT / "configs" / "lscc_edges.json"),
                "--vocab-json", str(REPO_ROOT / "data" / "gct_lm_cache" / "vocab.json"),
                "--trips-json", str(REPO_ROOT / "data" / "gct_lm_cache" / "trips_month_tokenized.json"),
                "--topo-cache", str(REPO_ROOT / "data" / "gct_lm_cache" / "topo_transitions.json"),
                "--output-dir", str(routes_dir),
                "--tables-dir", str(tables_dir),
                "--split-seed", str(split_seed),
                "--max-trunks", str(matched_max_trunks),
            ],
            "log_path": str(logs_dir / "stage2_markov_and_bpe.log"),
            "required_outputs": [
                str(tables_dir / "markov_val_metrics.json"),
                str(routes_dir / "dynamic_soft_routes_markov_weekday.json"),
                str(routes_dir / "dynamic_soft_routes_markov_weekend.json"),
                str(routes_dir / "dynamic_soft_routes_markov_weekday_overlay.json"),
                str(routes_dir / "dynamic_soft_routes_markov_weekday_demand_index.json"),
                str(routes_dir / "dynamic_soft_routes_spatial_bpe_weekday.json"),
                str(routes_dir / "dynamic_soft_routes_spatial_bpe_weekend.json"),
            ],
        },
        {
            "job_id": "offline_5method_benchmark",
            "cmd": [
                sys.executable,
                "-m", "sumo_lmc.gct_lm.benchmark_comparison",
                "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
                "--trips-json", str(REPO_ROOT / "data" / "gct_lm_cache" / "trips_month_tokenized.json"),
                "--routes-dir", str(routes_dir),
                "--out-dir", str(tables_dir),
                "--eval-split", "val",
                "--split-seed", str(split_seed),
                "--strict-all-methods",
            ],
            "log_path": str(logs_dir / "stage2_offline_benchmark.log"),
            "required_outputs": [
                str(tables_dir / "offline_corridor_benchmark.csv"),
                str(tables_dir / "offline_corridor_benchmark.json"),
            ],
        },
    ]
    return jobs


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 2: Offline Baselines & 5-Method Benchmark")
    parser.add_argument("--routes-dir", type=str, default=str(REPO_ROOT / "src" / "sumo_lmc"))
    parser.add_argument("--tables-dir", type=str, default=str(REPO_ROOT / "paper" / "tables"))
    parser.add_argument("--logs-dir", type=str, default=str(REPO_ROOT / "paper" / "experiments" / "logs"))
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--matched-max-trunks", type=int, default=28)
    parser.add_argument("--ram-ceiling-gb", type=float, default=RAM_LAUNCH_CEILING_GB)
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    routes_dir = Path(args.routes_dir)
    tables_dir = Path(args.tables_dir)
    logs_dir = Path(args.logs_dir)
    store = StageStatusStore(args.status_file)

    jobs = build_stage2_jobs(
        routes_dir=routes_dir,
        tables_dir=tables_dir,
        logs_dir=logs_dir,
        num_workers=args.num_workers,
        split_seed=args.split_seed,
        matched_max_trunks=args.matched_max_trunks,
    )
    results = run_job_queue(
        jobs=jobs,
        stage_name="stage2_offline_baselines",
        status_store=store,
        max_workers=1,
        hard_worker_cap=1,
        ram_ceiling_gb=args.ram_ceiling_gb,
        per_worker_threads=MAX_CPU_CORES,
        dry_run=args.dry_run,
        force=args.force,
    )
    failed = [r for r in results if r["status"] == "failed"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
