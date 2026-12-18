#!/usr/bin/env python3
"""
Stage 4: RAM Dry-Run, Sensitivity Matrix & Large-Scale Head-to-Head.

Suites (--suite):
  - ram_dry_run   : Strictly 1 worker at --scale-pct / --scale-fleet for
                    --dry-run-horizon seconds; measures peak RSS vs 12 GB ceiling.
  - fleet_scaling : 300 / 400 / 500 vehicles (gct_lm_transfer vs toposcan_matched).
  - coverage_tiers: Normalized arterial coverage tiers cov60..cov100 (gct_lm_transfer).
  - subset_k      : Pooling subset sizes k=2, 3, 4 (gct_lm_transfer).
  - dwell_time    : Curb dwell 0s vs 15s (gct_lm_transfer vs no_corridor).
  - large_scale   : Strictly 1 worker 24-hr head-to-head (gct_lm_transfer vs toposcan_matched).
  - all           : Runs all 10%-scale sensitivity suites + large_scale (after dry-run check).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

RUNNER_DIR = Path(__file__).resolve().parent
if str(RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(RUNNER_DIR))

from common import (  # noqa: E402
    DEFAULT_STATUS_FILE,
    MAX_CONCURRENT_SUMO_WORKERS,
    RAM_HARD_CEILING_GB,
    RAM_LAUNCH_CEILING_GB,
    REPO_ROOT,
    StageStatusStore,
    aggregate_experiment_summaries,
    run_job_queue,
    utc_now_iso,
)
from stage3_sumo_benchmarks import (  # noqa: E402
    ENGINE_PATH,
    build_corridor_flags,
    build_data_prep_jobs,
    day_tag_for_label,
    parse_date_specs,
    parse_int_list,
)


SUITES = ("all", "ram_dry_run", "fleet_scaling", "coverage_tiers", "subset_k", "dwell_time", "large_scale")


def _make_engine_job(
    suite: str,
    job_id: str,
    state_file: Path,
    routes_dir: Path,
    experiments_dir: Path,
    method: str,
    day_label: str,
    date_str: str,
    seed: int,
    fleet_size: int,
    tier: str = "cov100",
    dwell_time_s: float = 0.0,
    max_subset_size: int = 2,
    horizon: Optional[int] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    day_tag = day_tag_for_label(day_label)
    day_title = day_label.capitalize()
    c_flags = build_corridor_flags(method, day_tag, routes_dir, tier=tier)
    run_dir = experiments_dir / suite / f"{day_label}_{date_str}" / job_id
    cmd = [
        sys.executable,
        str(ENGINE_PATH),
        "--state-file", str(state_file),
        *c_flags,
        "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
        "--lscc-edges", str(REPO_ROOT / "configs" / "lscc_edges.json"),
        "--results-dir", str(run_dir),
        "--prefix", method,
        "--day", day_title,
        "--fleet-size", str(fleet_size),
        "--dispatch-mode", "boltzmann",
        "--dwell-time-s", str(dwell_time_s),
        "--seed", str(seed),
        "--max-subset-size", str(max_subset_size),
    ]
    if horizon is not None:
        cmd.extend(["--horizon", str(horizon)])

    summary_json = run_dir / f"simulation_summary_{method}.json"
    metrics_csv = run_dir / f"metrics_per_bin_{method}.csv"

    job = {
        "job_id": job_id,
        "cmd": cmd,
        "log_path": str(run_dir / f"runner_{job_id}.log"),
        "required_outputs": [str(summary_json), str(metrics_csv)],
        "metadata": {
            "suite": suite,
            "method": method,
            "day": day_title,
            "fleet_size": fleet_size,
            "tier": tier,
            "dwell_time_s": dwell_time_s,
            "max_subset_size": max_subset_size,
            "seed": seed,
        },
    }
    entry = {
        "suite": suite,
        "method": method,
        "day": day_title,
        "fleet_size": fleet_size,
        "tier": tier,
        "dwell_time_s": dwell_time_s,
        "max_subset_size": max_subset_size,
        "seed": seed,
        "summary_json": str(summary_json),
    }
    return job, entry


def build_stage4_plans(
    suite: str,
    day_label: str,
    date_str: str,
    seeds: List[int],
    state_10pct: Path,
    state_scale: Path,
    routes_dir: Path,
    experiments_dir: Path,
    dry_run_horizon: int,
    scale_fleet: int,
    horizon_override: Optional[int],
    fleet_sizes: Sequence[int] = (300, 350, 400, 500),
    fleet_subset_size: int = 2,
    base_fleet_size: int = 300,
    fleet_methods: Sequence[str] = ("gct_lm_transfer", "toposcan_matched"),
) -> Dict[str, Any]:
    active_suites = (
        ["fleet_scaling", "coverage_tiers", "subset_k", "dwell_time"]
        if suite == "all"
        else [suite]
    )
    ten_pct_jobs: List[Dict[str, Any]] = []
    scale_jobs: List[Dict[str, Any]] = []
    dry_jobs: List[Dict[str, Any]] = []
    run_entries: List[Dict[str, Any]] = []

    if "ram_dry_run" in active_suites:
        for seed in seeds[:1]:
            job, _ = _make_engine_job(
                suite="ram_dry_run",
                job_id=f"dryrun_gct_lm_f{scale_fleet}_h{dry_run_horizon}_s{seed}",
                state_file=state_scale,
                routes_dir=routes_dir,
                experiments_dir=experiments_dir,
                method="gct_lm_transfer",
                day_label=day_label,
                date_str=date_str,
                seed=seed,
                fleet_size=scale_fleet,
                horizon=dry_run_horizon,
            )
            dry_jobs.append(job)

    if "fleet_scaling" in active_suites:
        for fleet in fleet_sizes:
            for method in fleet_methods:
                for seed in seeds:
                    job, entry = _make_engine_job(
                        suite="fleet_scaling",
                        job_id=f"{method}_f{fleet}_k{fleet_subset_size}_s{seed}",
                        state_file=state_10pct,
                        routes_dir=routes_dir,
                        experiments_dir=experiments_dir,
                        method=method,
                        day_label=day_label,
                        date_str=date_str,
                        seed=seed,
                        fleet_size=int(fleet),
                        max_subset_size=int(fleet_subset_size),
                        horizon=horizon_override,
                    )
                    ten_pct_jobs.append(job)
                    run_entries.append(entry)

    if "coverage_tiers" in active_suites:
        for cov in (60, 70, 80, 90, 100):
            tier = f"cov{cov}"
            for seed in seeds:
                job, entry = _make_engine_job(
                    suite="coverage_tiers",
                    job_id=f"gct_lm_{tier}_f{base_fleet_size}_s{seed}",
                    state_file=state_10pct,
                    routes_dir=routes_dir,
                    experiments_dir=experiments_dir,
                    method="gct_lm_transfer",
                    day_label=day_label,
                    date_str=date_str,
                    seed=seed,
                    fleet_size=int(base_fleet_size),
                    tier=tier,
                    horizon=horizon_override,
                )
                ten_pct_jobs.append(job)
                run_entries.append(entry)

    if "subset_k" in active_suites:
        for k_val in (2, 3, 4):
            for seed in seeds:
                job, entry = _make_engine_job(
                    suite="subset_k",
                    job_id=f"gct_lm_k{k_val}_f{base_fleet_size}_s{seed}",
                    state_file=state_10pct,
                    routes_dir=routes_dir,
                    experiments_dir=experiments_dir,
                    method="gct_lm_transfer",
                    day_label=day_label,
                    date_str=date_str,
                    seed=seed,
                    fleet_size=int(base_fleet_size),
                    max_subset_size=k_val,
                    horizon=horizon_override,
                )
                ten_pct_jobs.append(job)
                run_entries.append(entry)

    if "dwell_time" in active_suites:
        for dwell in (0.0, 15.0):
            for method in ("gct_lm_transfer", "no_corridor"):
                for seed in seeds:
                    job, entry = _make_engine_job(
                        suite="dwell_time",
                        job_id=f"{method}_dwell{int(dwell)}_f{base_fleet_size}_s{seed}",
                        state_file=state_10pct,
                        routes_dir=routes_dir,
                        experiments_dir=experiments_dir,
                        method=method,
                        day_label=day_label,
                        date_str=date_str,
                        seed=seed,
                        fleet_size=int(base_fleet_size),
                        dwell_time_s=dwell,
                        horizon=horizon_override,
                    )
                    ten_pct_jobs.append(job)
                    run_entries.append(entry)

    if "large_scale" in active_suites:
        for method in ("gct_lm_transfer", "toposcan_matched"):
            for seed in seeds[:1]:
                job, entry = _make_engine_job(
                    suite="large_scale",
                    job_id=f"{method}_f{scale_fleet}_s{seed}",
                    state_file=state_scale,
                    routes_dir=routes_dir,
                    experiments_dir=experiments_dir,
                    method=method,
                    day_label=day_label,
                    date_str=date_str,
                    seed=seed,
                    fleet_size=scale_fleet,
                    horizon=horizon_override,
                )
                scale_jobs.append(job)
                run_entries.append(entry)

    return {
        "dry_jobs": dry_jobs,
        "ten_pct_jobs": ten_pct_jobs,
        "scale_jobs": scale_jobs,
        "run_entries": run_entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 4: Sensitivity Studies, RAM Dry-Run & Large-Scale Suite")
    parser.add_argument("--suite", type=str, default="all", choices=SUITES)
    parser.add_argument("--day", type=str, default="tuesday:2016-02-09", help="Single 'label:YYYY-MM-DD' target day")
    parser.add_argument("--seeds", type=str, default="42")
    parser.add_argument("--dry-run-horizon", type=int, default=1800, help="Horizon (s) for ram_dry_run")
    parser.add_argument("--fleet-sizes", type=str, default="300,350,400,500", help="Fleet sizes for 10%% fleet_scaling calibration")
    parser.add_argument("--fleet-subset-size", type=int, default=2, choices=[1, 2, 3, 4], help="Max pooling k for fleet_scaling")
    parser.add_argument("--base-fleet", type=int, default=300, help="Calibrated 10%% fleet size used by coverage_tiers, subset_k, and dwell_time")
    parser.add_argument("--fleet-methods", type=str, default="gct_lm_transfer,toposcan_matched", help="Comma-separated methods for fleet_scaling")
    parser.add_argument("--scale-pct", type=int, default=100, choices=[100], help="Full-demand runs strictly use 100%% demand")
    parser.add_argument("--scale-fleet", type=int, default=4000, help="Full-demand fleet size once calibrated (e.g. 3000, 4000, 4500)")
    parser.add_argument("--horizon", type=int, default=None, help="Optional sim horizon override in seconds")
    parser.add_argument("--max-workers", type=int, default=3, help="Workers for 10%% sensitivity")
    parser.add_argument("--cpu-affinity-cores", type=int, default=5, help="Logical CPU core affinity cap for workers")
    parser.add_argument("--ram-ceiling-gb", type=float, default=RAM_LAUNCH_CEILING_GB)
    parser.add_argument("--routes-dir", type=str, default=str(REPO_ROOT / "src" / "sumo_lmc"))
    parser.add_argument("--data-dir", type=str, default=str(REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "data"))
    parser.add_argument("--experiments-dir", type=str, default=str(REPO_ROOT / "paper" / "experiments" / "stage4_sensitivity"))
    parser.add_argument("--tables-dir", type=str, default=str(REPO_ROOT / "paper" / "tables"))
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    parser.add_argument("--skip-prep", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    date_specs = parse_date_specs(args.day)
    day_label, date_str = date_specs[0]
    seeds = parse_int_list(args.seeds)
    fleet_sizes = parse_int_list(args.fleet_sizes)
    fleet_methods = [m.strip() for m in args.fleet_methods.split(",") if m.strip()]

    data_dir = Path(args.data_dir)
    experiments_dir = Path(args.experiments_dir)
    tables_dir = Path(args.tables_dir)
    routes_dir = Path(args.routes_dir)
    logs_dir = experiments_dir / "logs"
    store = StageStatusStore(args.status_file)

    pct_tag = f"{args.scale_pct}pct"
    need_10pct = args.suite in ("all", "fleet_scaling", "coverage_tiers", "subset_k", "dwell_time")
    need_scale = args.suite in ("ram_dry_run", "large_scale")

    prep_jobs: List[Dict[str, Any]] = []
    state_10pct = data_dir / f"simulation_state_{day_label}_{date_str}_10pct.jsonl"
    state_scale = data_dir / f"simulation_state_{day_label}_{date_str}_{pct_tag}.jsonl"

    if need_10pct:
        j10, p10 = build_data_prep_jobs(
            date_specs=[(day_label, date_str)],
            data_dir=data_dir,
            logs_dir=logs_dir,
            sample_rate=0.10,
            pct_tag="10pct",
            state_fleet_size=max(600, max(fleet_sizes), int(args.base_fleet)),
            seed=42,
        )
        state_10pct = p10[(day_label, date_str)]
        prep_jobs.extend(j10)

    if need_scale:
        js, ps = build_data_prep_jobs(
            date_specs=[(day_label, date_str)],
            data_dir=data_dir,
            logs_dir=logs_dir,
            sample_rate=float(args.scale_pct) / 100.0,
            pct_tag=pct_tag,
            state_fleet_size=args.scale_fleet,
            seed=42,
        )
        state_scale = ps[(day_label, date_str)]
        prep_jobs.extend(js)

    if not args.skip_prep and prep_jobs:
        prep_res = run_job_queue(
            jobs=prep_jobs,
            stage_name="stage4_data_prep",
            status_store=store,
            max_workers=1,
            hard_worker_cap=1,
            ram_ceiling_gb=args.ram_ceiling_gb,
            per_worker_threads=1,
            dry_run=args.dry_run,
            force=args.force,
        )
        if any(r["status"] == "failed" for r in prep_res):
            return 1

    plans = build_stage4_plans(
        suite=args.suite,
        day_label=day_label,
        date_str=date_str,
        seeds=seeds,
        state_10pct=state_10pct,
        state_scale=state_scale,
        routes_dir=routes_dir,
        experiments_dir=experiments_dir,
        dry_run_horizon=args.dry_run_horizon,
        scale_fleet=args.scale_fleet,
        horizon_override=args.horizon,
        fleet_sizes=fleet_sizes,
        fleet_subset_size=args.fleet_subset_size,
        base_fleet_size=int(args.base_fleet),
        fleet_methods=fleet_methods,
    )

    all_results: List[Dict[str, Any]] = []

    if plans["dry_jobs"]:
        dry_res = run_job_queue(
            jobs=plans["dry_jobs"],
            stage_name="stage4_ram_dry_run",
            status_store=store,
            max_workers=1,
            hard_worker_cap=1,
            ram_ceiling_gb=RAM_HARD_CEILING_GB - 1.0,
            per_worker_threads=1,
            dry_run=args.dry_run,
            force=args.force,
        )
        all_results.extend(dry_res)
        if not args.dry_run:
            max_rss_mb = max((float(r.get("peak_rss_mb", 0.0)) for r in dry_res), default=0.0)
            peak_gb = max_rss_mb / 1024.0
            safe = (peak_gb <= 10.5) and all(r["status"] != "failed" for r in dry_res)
            dry_report = {
                "checked_at": utc_now_iso(),
                "scale_pct": args.scale_pct,
                "scale_fleet": args.scale_fleet,
                "dry_run_horizon_s": args.dry_run_horizon,
                "peak_rss_mb": round(max_rss_mb, 2),
                "peak_rss_gb": round(peak_gb, 3),
                "ram_hard_ceiling_gb": RAM_HARD_CEILING_GB,
                "headroom_under_12gb_gb": round(RAM_HARD_CEILING_GB - peak_gb, 3),
                "safe_for_full_24hr_run": safe,
                "status": "ok_within_12gb_budget" if safe else "near_or_above_10_5gb_soft_guard",
            }
            tables_dir.mkdir(parents=True, exist_ok=True)
            (tables_dir / "stage4_ram_dry_run_report.json").write_text(
                json.dumps(dry_report, indent=2), encoding="utf-8"
            )
            print(f"[RAM DRY-RUN] Peak RSS={peak_gb:.2f} GB | Status={dry_report['status']}")

    if plans["ten_pct_jobs"]:
        eff_cores = max(1, int(args.cpu_affinity_cores))
        eff_cap = max(MAX_CONCURRENT_SUMO_WORKERS, eff_cores)
        hard_rss_cap = max(RAM_HARD_CEILING_GB, float(args.ram_ceiling_gb) + 2.0)
        ten_res = run_job_queue(
            jobs=plans["ten_pct_jobs"],
            stage_name="stage4_sensitivity_10pct",
            status_store=store,
            max_workers=min(max(1, int(args.max_workers)), eff_cap),
            hard_worker_cap=eff_cap,
            ram_ceiling_gb=args.ram_ceiling_gb,
            hard_rss_ceiling_gb=hard_rss_cap,
            per_worker_threads=1,
            dry_run=args.dry_run,
            force=args.force,
            cpu_affinity_cores=eff_cores,
        )
        all_results.extend(ten_res)

    if plans["scale_jobs"]:
        # Concurrent large-scale execution bounded by RAM gate & CPU affinity
        scale_res = run_job_queue(
            jobs=plans["scale_jobs"],
            stage_name="stage4_large_scale",
            status_store=store,
            max_workers=min(max(1, int(args.max_workers)), MAX_CONCURRENT_SUMO_WORKERS),
            hard_worker_cap=MAX_CONCURRENT_SUMO_WORKERS,
            ram_ceiling_gb=RAM_HARD_CEILING_GB - 0.5,
            per_worker_threads=1,
            dry_run=args.dry_run,
            force=args.force,
        )
        all_results.extend(scale_res)

    if not args.dry_run and plans["run_entries"]:
        aggregate_experiment_summaries(
            run_entries=plans["run_entries"],
            output_csv=tables_dir / "stage4_sensitivity_summary.csv",
            output_json=tables_dir / "stage4_sensitivity_summary.json",
        )

    return 1 if any(r["status"] == "failed" for r in all_results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
