#!/usr/bin/env python3
"""
Stage 3: Core Multi-Seed 24-Hour Live SUMO Head-to-Head Benchmark Matrix.

Compares 5 non-confounded configurations across unseen February 2016 test days
and multiple random seeds under strict hardware limits (<= 3-4 workers, 9.5 GB
RAM gate, 1 thread per worker):
  1. no_corridor      (point-to-point pooling baseline)
  2. toposcan_matched (frequency baseline matched to GCT-LM corridor count M)
  3. markov_beam      (1st-order Markov transition matrix + constrained beam)
  4. gct_lm_1hop      (GCT-LM corridors with Stage-2 transfers disabled)
  5. gct_lm_transfer  (Full GCT-LM + Layer-2 Walking Transfers + Omega_k(t))
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
)

ALL_METHODS = (
    "no_corridor",
    "toposcan_matched",
    "markov_beam",
    "gct_lm_1hop",
    "gct_lm_transfer",
)

EXTRACTOR_PATH = REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "tools" / "extract_24hr_trips_feb.py"
INITIALIZER_PATH = REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "tools" / "initialize_24hr_state.py"
ENGINE_PATH = REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "tools" / "run_ridesharing_24hr_engine.py"


def parse_date_specs(dates_arg: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for part in dates_arg.split(","):
        item = part.strip()
        if not item:
            continue
        label, date_str = item.split(":", 1)
        out.append((label.strip(), date_str.strip()))
    return out


def parse_int_list(csv_arg: str) -> List[int]:
    return [int(x.strip()) for x in csv_arg.split(",") if x.strip()]


def day_tag_for_label(day_label: str) -> str:
    return "weekend" if day_label.strip().lower() in ("saturday", "sunday", "weekend") else "weekday"


def build_corridor_flags(method: str, day_tag: str, routes_dir: Path, tier: str = "cov100") -> List[str]:
    if method == "no_corridor":
        return ["--soft-routes-file", "none"]
    if method == "toposcan_matched":
        base = routes_dir / f"dynamic_soft_routes_toposcan_matched_{day_tag}"
        return [
            "--soft-routes-file", f"{base}.json",
            "--overlay-file", f"{base}_overlay.json",
            "--demand-index-file", f"{base}_demand_index.json",
        ]
    if method == "markov_beam":
        base = routes_dir / f"dynamic_soft_routes_markov_{day_tag}"
        return [
            "--soft-routes-file", f"{base}.json",
            "--overlay-file", f"{base}_overlay.json",
            "--demand-index-file", f"{base}_demand_index.json",
        ]
    if method in ("gct_lm_1hop", "gct_lm_transfer"):
        base = routes_dir / f"dynamic_soft_routes_{day_tag}_{tier}"
        flags = [
            "--soft-routes-file", f"{base}.json",
            "--overlay-file", f"{base}_overlay.json",
            "--demand-index-file", f"{base}_demand_index.json",
        ]
        if method == "gct_lm_1hop":
            flags.append("--disable-transfers")
        return flags
    raise ValueError(f"Unknown method '{method}'")


def build_data_prep_jobs(
    date_specs: List[Tuple[str, str]],
    data_dir: Path,
    logs_dir: Path,
    sample_rate: float,
    pct_tag: str,
    state_fleet_size: int,
    seed: int = 42,
) -> Tuple[List[Dict[str, Any]], Dict[Tuple[str, str], Path]]:
    jobs: List[Dict[str, Any]] = []
    state_paths: Dict[Tuple[str, str], Path] = {}
    dates_str = ",".join(f"{lbl}:{dt}" for lbl, dt in date_specs)

    csv_outputs = [str(data_dir / f"filtered_trips_{lbl}_{dt}_{pct_tag}.csv") for lbl, dt in date_specs]
    jobs.append({
        "job_id": f"extract_{pct_tag}_{'_'.join(lbl for lbl, _ in date_specs)}",
        "cmd": [
            sys.executable,
            str(EXTRACTOR_PATH),
            "--input-csv", str(REPO_ROOT / "data" / "yellow_tripdata_2016-02.csv"),
            "--dates", dates_str,
            "--sample-rate", str(sample_rate),
            "--seed", str(seed),
            "--boundary-json", str(REPO_ROOT / "configs" / "manhattan_boundary.json"),
            "--output-dir", str(data_dir),
        ],
        "log_path": str(logs_dir / f"extract_{pct_tag}.log"),
        "required_outputs": csv_outputs,
    })

    for lbl, dt in date_specs:
        in_csv = data_dir / f"filtered_trips_{lbl}_{dt}_{pct_tag}.csv"
        state_jsonl = data_dir / f"simulation_state_{lbl}_{dt}_{pct_tag}.jsonl"
        state_paths[(lbl, dt)] = state_jsonl
        jobs.append({
            "job_id": f"init_state_{lbl}_{dt}_{pct_tag}_v{state_fleet_size}",
            "cmd": [
                sys.executable,
                str(INITIALIZER_PATH),
                "--input-csv", str(in_csv),
                "--output-path", str(state_jsonl),
                "--net-xml", str(REPO_ROOT / "configs" / "manhattan_clean.net.xml"),
                "--lscc-edges", str(REPO_ROOT / "configs" / "lscc_edges.json"),
                "--num-vehicles", str(state_fleet_size),
                "--seed", str(seed),
                "--format", "jsonl",
            ],
            "log_path": str(logs_dir / f"init_state_{lbl}_{dt}_{pct_tag}.log"),
            "required_outputs": [str(state_jsonl)],
        })

    return jobs, state_paths


def build_stage3_sim_jobs(
    date_specs: List[Tuple[str, str]],
    methods: List[str],
    seeds: List[int],
    state_paths: Dict[Tuple[str, str], Path],
    routes_dir: Path,
    experiments_dir: Path,
    fleet_size: int,
    max_subset_size: int,
    horizon: Optional[int],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    jobs: List[Dict[str, Any]] = []
    run_entries: List[Dict[str, Any]] = []

    for lbl, dt in date_specs:
        day_tag = day_tag_for_label(lbl)
        day_title = lbl.capitalize()
        state_file = state_paths[(lbl, dt)]
        for method in methods:
            c_flags = build_corridor_flags(method, day_tag, routes_dir, tier="cov100")
            for seed in seeds:
                run_dir = experiments_dir / f"{lbl}_{dt}" / method / f"seed_{seed}"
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
                    "--dwell-time-s", "0.0",
                    "--seed", str(seed),
                    "--max-subset-size", str(max_subset_size),
                ]
                if horizon is not None:
                    cmd.extend(["--horizon", str(horizon)])

                summary_json = run_dir / f"simulation_summary_{method}.json"
                metrics_csv = run_dir / f"metrics_per_bin_{method}.csv"
                jobs.append({
                    "job_id": f"{lbl}_{dt}__{method}__seed_{seed}",
                    "cmd": cmd,
                    "log_path": str(run_dir / f"runner_{method}_seed_{seed}.log"),
                    "required_outputs": [str(summary_json), str(metrics_csv)],
                    "metadata": {
                        "suite": "stage3_core",
                        "method": method,
                        "day": day_title,
                        "date": dt,
                        "fleet_size": fleet_size,
                        "tier": "cov100",
                        "dwell_time_s": 0.0,
                        "max_subset_size": max_subset_size,
                        "seed": seed,
                    },
                })
                run_entries.append({
                    "suite": "stage3_core",
                    "method": method,
                    "day": day_title,
                    "fleet_size": fleet_size,
                    "tier": "cov100",
                    "dwell_time_s": 0.0,
                    "max_subset_size": max_subset_size,
                    "seed": seed,
                    "summary_json": str(summary_json),
                })
    return jobs, run_entries


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 3: Core Multi-Seed 24-Hr SUMO Benchmark Matrix")
    parser.add_argument("--dates", type=str, default="tuesday:2016-02-09,saturday:2016-02-13")
    parser.add_argument("--seeds", type=str, default="42,43,44")
    parser.add_argument("--methods", type=str, default="all", help="Comma-separated methods or 'all'")
    parser.add_argument("--fleet-size", type=int, default=300)
    parser.add_argument("--state-fleet-size", type=int, default=600)
    parser.add_argument("--max-subset-size", type=int, default=2, choices=[1, 2, 3, 4])
    parser.add_argument("--horizon", type=int, default=None, help="Optional sim horizon override in seconds")
    parser.add_argument("--max-workers", type=int, default=3, help="Concurrent SUMO workers")
    parser.add_argument("--cpu-affinity-cores", type=int, default=5, help="Logical CPU core affinity cap for workers")
    parser.add_argument("--ram-ceiling-gb", type=float, default=RAM_LAUNCH_CEILING_GB)
    parser.add_argument("--routes-dir", type=str, default=str(REPO_ROOT / "src" / "sumo_lmc"))
    parser.add_argument("--data-dir", type=str, default=str(REPO_ROOT / "experiments" / "eval_24hr_head_to_head" / "data"))
    parser.add_argument("--experiments-dir", type=str, default=str(REPO_ROOT / "paper" / "experiments" / "stage3_core_benchmark"))
    parser.add_argument("--tables-dir", type=str, default=str(REPO_ROOT / "paper" / "tables"))
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    parser.add_argument("--skip-prep", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    date_specs = parse_date_specs(args.dates)
    seeds = parse_int_list(args.seeds)
    methods = list(ALL_METHODS) if args.methods.strip().lower() == "all" else [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in ALL_METHODS:
            raise ValueError(f"Unsupported Stage 3 method '{m}'. Choices: {ALL_METHODS}")

    data_dir = Path(args.data_dir)
    experiments_dir = Path(args.experiments_dir)
    tables_dir = Path(args.tables_dir)
    routes_dir = Path(args.routes_dir)
    logs_dir = experiments_dir / "logs"
    store = StageStatusStore(args.status_file)

    prep_jobs, state_paths = build_data_prep_jobs(
        date_specs=date_specs,
        data_dir=data_dir,
        logs_dir=logs_dir,
        sample_rate=0.10,
        pct_tag="10pct",
        state_fleet_size=args.state_fleet_size,
        seed=42,
    )
    if not args.skip_prep:
        prep_res = run_job_queue(
            jobs=prep_jobs,
            stage_name="stage3_data_prep",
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

    sim_jobs, run_entries = build_stage3_sim_jobs(
        date_specs=date_specs,
        methods=methods,
        seeds=seeds,
        state_paths=state_paths,
        routes_dir=routes_dir,
        experiments_dir=experiments_dir,
        fleet_size=args.fleet_size,
        max_subset_size=args.max_subset_size,
        horizon=args.horizon,
    )
    eff_cores = max(1, int(args.cpu_affinity_cores))
    eff_cap = max(MAX_CONCURRENT_SUMO_WORKERS, eff_cores)
    hard_rss_cap = max(RAM_HARD_CEILING_GB, float(args.ram_ceiling_gb) + 2.0)
    sim_res = run_job_queue(
        jobs=sim_jobs,
        stage_name="stage3_sumo_benchmarks",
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

    if not args.dry_run:
        aggregate_experiment_summaries(
            run_entries=run_entries,
            output_csv=tables_dir / "stage3_sumo_benchmark_summary.csv",
            output_json=tables_dir / "stage3_sumo_benchmark_summary.json",
        )

    return 1 if any(r["status"] == "failed" for r in sim_res) else 0


if __name__ == "__main__":
    raise SystemExit(main())
