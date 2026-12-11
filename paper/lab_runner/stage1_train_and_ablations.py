#!/usr/bin/env python3
"""
Stage 1: Train Bug-Fixed GCT-LM, Execute 5-Row Offline Ablations,
and Export Coverage Tiers + Station-Indexed Layer-2 Overlays.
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


def expected_stage1_outputs(output_prefix: Path, tables_dir: Path) -> List[str]:
    prefix_str = str(output_prefix)
    outs = [
        str(tables_dir / "gct_lm_ablation_results.csv"),
        str(tables_dir / "gct_lm_ablation_results.json"),
        f"{prefix_str}_coverage_summary.json",
        f"{prefix_str}.json",
        f"{prefix_str}_weekday_overlay.json",
        f"{prefix_str}_weekend_overlay.json",
        f"{prefix_str}_weekday_demand_index.json",
        f"{prefix_str}_weekend_demand_index.json",
    ]
    for day_tag in ("weekday", "weekend"):
        for pct in (60, 70, 80, 90, 100):
            outs.append(f"{prefix_str}_{day_tag}_cov{pct}.json")
            outs.append(f"{prefix_str}_{day_tag}_cov{pct}_overlay.json")
            outs.append(f"{prefix_str}_{day_tag}_cov{pct}_demand_index.json")
    return outs


def build_stage1_jobs(
    epochs: int,
    max_trips: int,
    seed: int,
    split_seed: int,
    num_workers: int,
    num_threads: int,
    output_prefix: Path,
    tables_dir: Path,
    logs_dir: Path,
    force_rebuild_cache: bool,
    include_blizzard_days: bool,
) -> List[Dict[str, Any]]:
    eff_workers = min(max(1, int(num_workers)), MAX_CPU_CORES - 1)
    eff_threads = min(max(1, int(num_threads)), MAX_CPU_CORES)
    cmd = [
        sys.executable,
        str(REPO_ROOT / "src" / "sumo_lmc" / "gct_lm" / "run_pipeline.py"),
        "--ablation", "all",
        "--epochs", str(epochs),
        "--max-trips", str(max_trips),
        "--seed", str(seed),
        "--split-seed", str(split_seed),
        "--num-workers", str(eff_workers),
        "--num-threads", str(eff_threads),
        "--csv-path", str(REPO_ROOT / "data" / "yellow_tripdata_2016-01.csv"),
        "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
        "--lscc-edges", str(REPO_ROOT / "configs" / "lscc_edges.json"),
        "--boundary-json", str(REPO_ROOT / "configs" / "manhattan_boundary.json"),
        "--output-prefix", str(output_prefix),
        "--cache-dir", str(REPO_ROOT / "data" / "gct_lm_cache"),
        "--model-dir", str(REPO_ROOT / "models" / "gct_lm"),
        "--ablation-out-dir", str(tables_dir),
    ]
    if force_rebuild_cache:
        cmd.append("--force-rebuild-cache")
    if include_blizzard_days:
        cmd.append("--include-blizzard-days")

    verify_cmd = [
        sys.executable,
        "-c",
        (
            "import sys; sys.path.insert(0, 'src'); "
            "from sumo_lmc.gct_lm.verify import verify_soft_routes, verify_transfer_overlay; "
            f"r='{output_prefix.as_posix()}.json'; "
            f"o='{output_prefix.as_posix()}_weekday_overlay.json'; "
            "n='configs/manhattan_clean.net.xml'; "
            "verify_soft_routes(r, n); "
            "ok = verify_transfer_overlay(r, o); "
            "sys.exit(0 if ok else 1)"
        ),
    ]

    return [
        {
            "job_id": "gct_lm_train_and_5row_ablation",
            "cmd": cmd,
            "log_path": str(logs_dir / "stage1_gct_lm_train_and_ablation.log"),
            "required_outputs": expected_stage1_outputs(output_prefix, tables_dir),
        },
        {
            "job_id": "gct_lm_verify_overlay_invariants",
            "cmd": verify_cmd,
            "log_path": str(logs_dir / "stage1_verify_overlay.log"),
            "required_outputs": [f"{output_prefix}_weekday_overlay.json"],
        },
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 1: GCT-LM Training, 5-Row Ablation & Overlay Export")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--max-trips", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--num-threads", type=int, default=5)
    parser.add_argument("--output-prefix", type=str, default=str(REPO_ROOT / "src" / "sumo_lmc" / "dynamic_soft_routes"))
    parser.add_argument("--tables-dir", type=str, default=str(REPO_ROOT / "paper" / "tables"))
    parser.add_argument("--logs-dir", type=str, default=str(REPO_ROOT / "paper" / "experiments" / "logs"))
    parser.add_argument("--force-rebuild-cache", action="store_true")
    parser.add_argument("--include-blizzard-days", action="store_true")
    parser.add_argument("--ram-ceiling-gb", type=float, default=RAM_LAUNCH_CEILING_GB)
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    store = StageStatusStore(args.status_file)
    jobs = build_stage1_jobs(
        epochs=args.epochs,
        max_trips=args.max_trips,
        seed=args.seed,
        split_seed=args.split_seed,
        num_workers=args.num_workers,
        num_threads=args.num_threads,
        output_prefix=Path(args.output_prefix),
        tables_dir=Path(args.tables_dir),
        logs_dir=Path(args.logs_dir),
        force_rebuild_cache=args.force_rebuild_cache,
        include_blizzard_days=args.include_blizzard_days,
    )
    results = run_job_queue(
        jobs=jobs,
        stage_name="stage1_train_and_ablations",
        status_store=store,
        max_workers=1,
        hard_worker_cap=1,
        ram_ceiling_gb=args.ram_ceiling_gb,
        per_worker_threads=min(MAX_CPU_CORES, max(1, int(args.num_threads))),
        dry_run=args.dry_run,
        force=args.force,
    )
    failed = [r for r in results if r["status"] == "failed"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
