"""
Shared resource guards, resumable job queue, streaming log launcher,
and physical ITS KPI aggregator for the Windows Lab PC runner suite.

Hardware Limits Enforced (To-do/02_lab_pc_execution_spec.md):
  - Maximum 5 CPU cores across all active processes/threads
  - 9.5 GB system/job RAM launch ceiling (12.0 GB hard ceiling, 2.5 GB OS headroom)
  - Direct-to-disk streaming log files (minimal RSS overhead)
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:
    import psutil
except ImportError:  # pragma: no cover - optional fallback if psutil unavailable
    psutil = None


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATUS_FILE = REPO_ROOT / "paper" / "lab_runner" / "stage_status.json"

MAX_CPU_CORES = 5
MAX_CONCURRENT_SUMO_WORKERS = 4
RAM_LAUNCH_CEILING_GB = 9.5
RAM_MIN_AVAILABLE_GB = 2.5
RAM_HARD_CEILING_GB = 12.0

PRIMARY_KPI_KEYS: Tuple[str, ...] = (
    "service_rate_pct",
    "completed_requests",
    "rejected_requests",
    "evacuated_requests",
    "total_vkt_km",
    "empty_vkt_km",
    "empty_vkt_pct",
    "pax_km",
    "veh_km_per_pax_km",
    "mean_wait_s",
    "median_wait_s",
    "p95_wait_s",
    "mean_ivtt_s",
    "median_ivtt_s",
    "p95_ivtt_s",
    "mean_detour_ratio",
    "median_detour_ratio",
    "p95_detour_ratio",
    "mean_spatial_detour_ratio",
    "median_spatial_detour_ratio",
    "p95_spatial_detour_ratio",
    "pct_shared_trips",
    "rebalance_vkt_km",
    "rebalance_dispatches",
    "mean_walk_m",
    "direct_completed",
    "transfer_2hop_completed",
    "fallback_completed",
    "transfer_leg1_done",
    "transfer_completed_2hop",
    "transfer_leg2_stranded",
    "mean_transfer_walk_m",
    "mean_transfer_wait_s",
    "mean_step_compute_ms",
    "total_teleports",
    "virtual_parking_share_pct",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_resource_limited_env(
    per_worker_threads: int = 1,
    max_total_threads: int = MAX_CPU_CORES,
    extra_env: Optional[Dict[str, str]] = None,
    hash_seed: int = 42,
) -> Dict[str, str]:
    """Builds an environment dictionary strictly enforcing <= max_total_threads."""
    capped = max(1, min(int(per_worker_threads), int(max_total_threads), MAX_CPU_CORES))
    env = os.environ.copy()
    t_str = str(capped)
    env["OMP_NUM_THREADS"] = t_str
    env["MKL_NUM_THREADS"] = t_str
    env["OPENBLAS_NUM_THREADS"] = t_str
    env["NUMEXPR_NUM_THREADS"] = t_str
    env["VECLIB_MAXIMUM_THREADS"] = t_str
    env["TORCH_NUM_THREADS"] = t_str
    env["PYTHONHASHSEED"] = str(int(hash_seed))
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    src_dir = str(REPO_ROOT / "src")
    existing_pp = env.get("PYTHONPATH", "")
    if existing_pp:
        parts = existing_pp.split(os.pathsep)
        if src_dir not in parts:
            env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing_pp}"
    else:
        env["PYTHONPATH"] = src_dir

    if extra_env:
        env.update(extra_env)
    return env


def get_memory_snapshot() -> Dict[str, float]:
    """Returns current host memory metrics in GB using psutil."""
    if psutil is None:
        return {"total_gb": 16.0, "used_gb": 0.0, "available_gb": 16.0, "percent": 0.0, "psutil_available": 0.0}
    vm = psutil.virtual_memory()
    gb = 1024.0 ** 3
    return {
        "total_gb": round(float(vm.total) / gb, 3),
        "used_gb": round(float(vm.used) / gb, 3),
        "available_gb": round(float(vm.available) / gb, 3),
        "percent": round(float(vm.percent), 2),
        "psutil_available": 1.0,
    }


def apply_cpu_affinity(pid: int, max_cores: int = MAX_CPU_CORES) -> Optional[List[int]]:
    """
    Pins OS CPU affinity of a process tree root to at most `max_cores` logical cores
    (default 5) on Windows/Linux so background users keep the remaining cores free.
    """
    if psutil is None:
        return None
    try:
        proc = psutil.Process(pid)
        avail_cpus = os.cpu_count() or 1
        target = list(range(max(1, min(int(max_cores), avail_cpus))))
        proc.cpu_affinity(target)
        return target
    except Exception:
        return None


def check_ram_gate(
    runner_rss_gb: float = 0.0,
    ceiling_gb: float = RAM_LAUNCH_CEILING_GB,
    min_avail_gb: float = RAM_MIN_AVAILABLE_GB,
    snapshot: Optional[Dict[str, float]] = None,
) -> Tuple[bool, str]:
    """
    Shared-PC RAM gate: blocks launching a new concurrent worker whenever our runner's
    own active RSS (`runner_rss_gb`) exceeds `ceiling_gb` (default 9.5 GB) OR the
    shared host's free available RAM drops below `min_avail_gb` (default 2.5 GB).
    Does NOT falsely block when other Lab PC users occupy memory on the 32 GB host.
    """
    snap = snapshot if snapshot is not None else get_memory_snapshot()
    avail_gb = float(snap.get("available_gb", 16.0))
    total_gb = float(snap.get("total_gb", 32.0))
    if float(runner_rss_gb) > float(ceiling_gb):
        return (
            False,
            f"RAM gate BLOCKED: runner_rss={runner_rss_gb:.2f} GB > ceiling={ceiling_gb:.2f} GB",
        )
    if avail_gb < float(min_avail_gb):
        return (
            False,
            f"RAM gate BLOCKED: host_avail={avail_gb:.2f} GB < min_avail={min_avail_gb:.2f} GB (total={total_gb:.1f} GB)",
        )
    return (
        True,
        f"RAM gate OK: runner_rss={runner_rss_gb:.2f} GB <= {ceiling_gb:.2f} GB, host_avail={avail_gb:.2f} GB",
    )


def _sample_process_tree_rss_mb(pid: int) -> float:
    if psutil is None:
        return 0.0
    try:
        proc = psutil.Process(pid)
        total_bytes = proc.memory_info().rss
        for child in proc.children(recursive=True):
            try:
                total_bytes += child.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return float(total_bytes) / (1024.0 * 1024.0)
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
        return 0.0


class StageStatusStore:
    """Atomic JSON status tracker for resumable Stage 0..5 orchestration."""

    def __init__(self, status_path: Path | str = DEFAULT_STATUS_FILE):
        self.path = Path(status_path)
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    raw.setdefault("stages", {})
                    return raw
            except (json.JSONDecodeError, OSError):
                pass
        return {
            "schema_version": "1.0",
            "hardware_limits": {
                "max_cpu_cores": MAX_CPU_CORES,
                "ram_launch_ceiling_gb": RAM_LAUNCH_CEILING_GB,
                "ram_hard_ceiling_gb": RAM_HARD_CEILING_GB,
            },
            "updated_at": utc_now_iso(),
            "stages": {},
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = utc_now_iso()
        tmp_path = self.path.with_name(f"{self.path.name}.tmp.{os.getpid()}")
        tmp_path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        os.replace(tmp_path, self.path)

    def _ensure_stage(self, stage: str) -> Dict[str, Any]:
        stages = self.data.setdefault("stages", {})
        st = stages.setdefault(stage, {"status": "pending", "updated_at": utc_now_iso(), "jobs": {}})
        st.setdefault("jobs", {})
        return st

    def mark_job(self, stage: str, job_id: str, status: str, **meta: Any) -> None:
        st = self._ensure_stage(stage)
        prev = st["jobs"].get(job_id, {})
        prev.update(meta)
        prev["status"] = status
        prev["updated_at"] = utc_now_iso()
        st["jobs"][job_id] = prev
        self.save()

    def is_job_done(
        self,
        stage: str,
        job_id: str,
        required_outputs: Sequence[Path | str] = (),
    ) -> bool:
        st = self.data.get("stages", {}).get(stage, {})
        job = st.get("jobs", {}).get(job_id)
        if not job or job.get("status") != "done":
            return False
        for req in required_outputs:
            p = Path(req)
            if not p.exists() or p.stat().st_size == 0:
                return False
        return True

    def record_stage(self, stage: str, status: str, **meta: Any) -> None:
        st = self._ensure_stage(stage)
        st["status"] = status
        st["updated_at"] = utc_now_iso()
        for k, v in meta.items():
            if k != "jobs":
                st[k] = v
        self.save()

    def get_summary(self) -> Dict[str, Any]:
        return dict(self.data)


def run_monitored_command(
    cmd: Sequence[str],
    cwd: Path | str = REPO_ROOT,
    env: Optional[Dict[str, str]] = None,
    log_path: Optional[Path | str] = None,
    dry_run: bool = False,
    poll_interval_s: float = 1.0,
    cpu_affinity_cores: int = MAX_CPU_CORES,
) -> Dict[str, Any]:
    """
    Executes a single subprocess, streaming stdout/stderr directly to log_path
    and monitoring peak process-tree RSS via psutil.
    """
    cmd_list = [str(c) for c in cmd]
    if dry_run:
        return {
            "returncode": 0,
            "duration_s": 0.0,
            "peak_rss_mb": 0.0,
            "cmd": cmd_list,
            "log_path": str(log_path) if log_path else None,
            "dry_run": True,
        }

    t0 = time.perf_counter()
    peak_rss_mb = 0.0
    log_file_handle = None
    try:
        if log_path is not None:
            lp = Path(log_path)
            lp.parent.mkdir(parents=True, exist_ok=True)
            log_file_handle = open(lp, "w", encoding="utf-8")
            log_file_handle.write(f"# CMD: {' '.join(cmd_list)}\n")
            log_file_handle.write(f"# STARTED: {utc_now_iso()}\n\n")
            log_file_handle.flush()

        proc = subprocess.Popen(
            cmd_list,
            cwd=str(cwd),
            env=env,
            stdout=log_file_handle if log_file_handle is not None else subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        apply_cpu_affinity(proc.pid, max(1, int(cpu_affinity_cores)))
        while proc.poll() is None:
            peak_rss_mb = max(peak_rss_mb, _sample_process_tree_rss_mb(proc.pid))
            time.sleep(max(0.1, float(poll_interval_s)))
        peak_rss_mb = max(peak_rss_mb, _sample_process_tree_rss_mb(proc.pid))
        rc = proc.returncode
        if log_file_handle is None and proc.stdout is not None:
            _ = proc.stdout.read()
    finally:
        if log_file_handle is not None:
            log_file_handle.write(f"\n# FINISHED: {utc_now_iso()} | peak_rss_mb={peak_rss_mb:.1f}\n")
            log_file_handle.close()

    return {
        "returncode": int(rc),
        "duration_s": round(time.perf_counter() - t0, 2),
        "peak_rss_mb": round(peak_rss_mb, 2),
        "cmd": cmd_list,
        "log_path": str(log_path) if log_path else None,
        "dry_run": False,
    }


def _all_outputs_exist(required_outputs: Sequence[Path | str]) -> bool:
    for req in required_outputs:
        p = Path(req)
        if not p.exists() or p.stat().st_size == 0:
            return False
    return True


def run_job_queue(
    jobs: Sequence[Dict[str, Any]],
    stage_name: str,
    status_store: StageStatusStore,
    max_workers: int = 3,
    hard_worker_cap: int = MAX_CONCURRENT_SUMO_WORKERS,
    ram_ceiling_gb: float = RAM_LAUNCH_CEILING_GB,
    ram_min_avail_gb: float = RAM_MIN_AVAILABLE_GB,
    hard_rss_ceiling_gb: float = RAM_HARD_CEILING_GB,
    per_worker_threads: int = 1,
    dry_run: bool = False,
    force: bool = False,
    poll_interval_s: float = 1.0,
    cpu_affinity_cores: int = MAX_CPU_CORES,
) -> List[Dict[str, Any]]:
    """
    Runs a bounded, RAM-gated, resumable queue of subprocess jobs.

    Each job dict supports:
      - job_id (str)
      - cmd (list[str])
      - log_path (Path|str)
      - required_outputs (list[Path|str], optional)
      - cwd (Path|str, optional)
      - metadata (dict, optional)
    """
    eff_cores = max(1, int(cpu_affinity_cores))
    eff_workers = min(max(1, int(max_workers)), int(hard_worker_cap), eff_cores)
    eff_threads = max(1, min(int(per_worker_threads), eff_cores // eff_workers if eff_workers > 1 else eff_cores))

    results: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []

    for job in jobs:
        jid = str(job["job_id"])
        req_outs = [str(p) for p in job.get("required_outputs", ())]
        if not force and status_store.is_job_done(stage_name, jid, req_outs):
            print(f"[SKIP] {stage_name}/{jid}: outputs already verified.")
            results.append({
                "job_id": jid,
                "status": "skipped",
                "returncode": 0,
                "duration_s": 0.0,
                "peak_rss_mb": 0.0,
                "cmd": [str(c) for c in job["cmd"]],
                "log_path": str(job.get("log_path", "")),
                "metadata": job.get("metadata", {}),
            })
        else:
            pending.append(job)

    if dry_run:
        for job in pending:
            jid = str(job["job_id"])
            cmd_str = " ".join(str(c) for c in job["cmd"])
            print(f"[DRY-RUN] {stage_name}/{jid}: {cmd_str}")
            results.append({
                "job_id": jid,
                "status": "dry_run",
                "returncode": 0,
                "duration_s": 0.0,
                "peak_rss_mb": 0.0,
                "cmd": [str(c) for c in job["cmd"]],
                "log_path": str(job.get("log_path", "")),
                "metadata": job.get("metadata", {}),
            })
        return results

    if not pending:
        return results

    apply_cpu_affinity(os.getpid(), eff_cores)
    status_store.record_stage(stage_name, "running", effective_workers=eff_workers)
    env = make_resource_limited_env(per_worker_threads=eff_threads, max_total_threads=MAX_CPU_CORES)
    active: List[Dict[str, Any]] = []
    queue = list(pending)
    any_failed = False

    while queue or active:
        # 1. Poll active workers & measure live runner RSS
        still_active: List[Dict[str, Any]] = []
        for slot in active:
            proc = slot["proc"]
            cur_rss_mb = _sample_process_tree_rss_mb(proc.pid)
            slot["current_rss_mb"] = cur_rss_mb
            slot["peak_rss_mb"] = max(slot["peak_rss_mb"], cur_rss_mb)
            rc = proc.poll()
            if rc is None:
                still_active.append(slot)
                continue

            slot["log_fh"].write(f"\n# FINISHED: {utc_now_iso()} | rc={rc} | peak_rss_mb={slot['peak_rss_mb']:.1f}\n")
            slot["log_fh"].close()
            dur = round(time.perf_counter() - slot["t0"], 2)
            req_outs = [str(p) for p in slot["job"].get("required_outputs", ())]
            ok = (rc == 0) and _all_outputs_exist(req_outs)
            status_label = "done" if ok else "failed"
            if not ok:
                any_failed = True

            jid = slot["job_id"]
            status_store.mark_job(
                stage_name,
                jid,
                status_label,
                returncode=int(rc),
                duration_s=dur,
                peak_rss_mb=round(slot["peak_rss_mb"], 2),
                log_path=str(slot["log_path"]),
                required_outputs=req_outs,
            )
            print(
                f"[{'DONE' if ok else 'FAIL'}] {stage_name}/{jid} rc={rc} "
                f"dur={dur:.1f}s peak_rss={slot['peak_rss_mb']:.1f}MB"
            )
            results.append({
                "job_id": jid,
                "status": status_label,
                "returncode": int(rc),
                "duration_s": dur,
                "peak_rss_mb": round(slot["peak_rss_mb"], 2),
                "cmd": slot["cmd"],
                "log_path": str(slot["log_path"]),
                "metadata": slot["job"].get("metadata", {}),
            })
        active = still_active

        # 1b. Hard 12 GB Watchdog: abort largest worker if total runner RSS exceeds hard ceiling
        active_runner_rss_gb = sum(s.get("current_rss_mb", 0.0) for s in active) / 1024.0
        if active and active_runner_rss_gb > float(hard_rss_ceiling_gb):
            victim = max(active, key=lambda s: s.get("current_rss_mb", 0.0))
            active.remove(victim)
            v_proc = victim["proc"]
            try:
                v_proc.terminate()
                v_proc.wait(timeout=5.0)
            except Exception:
                try:
                    v_proc.kill()
                except Exception:
                    pass
            msg = (
                f"[RAM-WATCHDOG] Terminated {stage_name}/{victim['job_id']} — "
                f"runner_rss={active_runner_rss_gb:.2f} GB > hard_ceiling={hard_rss_ceiling_gb:.2f} GB"
            )
            victim["log_fh"].write(f"\n{msg}\n")
            victim["log_fh"].close()
            dur = round(time.perf_counter() - victim["t0"], 2)
            any_failed = True
            status_store.mark_job(
                stage_name,
                victim["job_id"],
                "failed",
                returncode=-9,
                duration_s=dur,
                peak_rss_mb=round(victim["peak_rss_mb"], 2),
                failure_reason="exceeded_hard_ram_ceiling",
                log_path=str(victim["log_path"]),
            )
            print(msg)
            results.append({
                "job_id": victim["job_id"],
                "status": "failed",
                "returncode": -9,
                "duration_s": dur,
                "peak_rss_mb": round(victim["peak_rss_mb"], 2),
                "cmd": victim["cmd"],
                "log_path": str(victim["log_path"]),
                "metadata": victim["job"].get("metadata", {}),
            })
            active_runner_rss_gb = sum(s.get("current_rss_mb", 0.0) for s in active) / 1024.0

        # 2. Launch new workers if under worker cap & RAM gate permits
        while queue and len(active) < eff_workers:
            active_runner_rss_gb = sum(s.get("current_rss_mb", 0.0) for s in active) / 1024.0
            ram_ok, ram_msg = check_ram_gate(
                runner_rss_gb=active_runner_rss_gb,
                ceiling_gb=ram_ceiling_gb,
                min_avail_gb=ram_min_avail_gb,
            )
            if not ram_ok:
                if active:
                    # Wait for running workers to free memory rather than failing prematurely
                    print(f"[WAIT] {ram_msg} (active={len(active)})")
                    break
                # Wait briefly once when idle in case OS cache/previous run is draining
                time.sleep(min(2.0, float(poll_interval_s)))
                ram_ok, ram_msg = check_ram_gate(
                    runner_rss_gb=0.0,
                    ceiling_gb=ram_ceiling_gb,
                    min_avail_gb=ram_min_avail_gb,
                )
                if not ram_ok:
                    raise MemoryError(f"{stage_name}: cannot launch job — {ram_msg}")

            job = queue.pop(0)
            jid = str(job["job_id"])
            cmd = [str(c) for c in job["cmd"]]
            cwd = str(job.get("cwd", REPO_ROOT))
            log_path = Path(job["log_path"])
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_fh = open(log_path, "w", encoding="utf-8")
            log_fh.write(f"# JOB: {stage_name}/{jid}\n# CMD: {' '.join(cmd)}\n# STARTED: {utc_now_iso()}\n\n")
            log_fh.flush()

            status_store.mark_job(
                stage_name,
                jid,
                "running",
                log_path=str(log_path),
                cmd=cmd,
            )
            print(f"[LAUNCH] {stage_name}/{jid} ({ram_msg})")
            job_env = env
            job_seed = job.get("metadata", {}).get("seed")
            if job_seed is not None:
                job_env = dict(env)
                job_env["PYTHONHASHSEED"] = str(int(job_seed))
            proc = subprocess.Popen(
                cmd,
                cwd=cwd,
                env=job_env,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            apply_cpu_affinity(proc.pid, eff_cores)
            init_rss_mb = _sample_process_tree_rss_mb(proc.pid)
            active.append({
                "job_id": jid,
                "job": job,
                "cmd": cmd,
                "log_path": log_path,
                "log_fh": log_fh,
                "proc": proc,
                "t0": time.perf_counter(),
                "current_rss_mb": init_rss_mb,
                "peak_rss_mb": init_rss_mb,
            })

        if active or queue:
            time.sleep(max(0.05, float(poll_interval_s)))

    status_store.record_stage(stage_name, "failed" if any_failed else "done")
    return results


def aggregate_experiment_summaries(
    run_entries: Iterable[Dict[str, Any]],
    output_csv: Path | str,
    output_json: Path | str,
) -> List[Dict[str, Any]]:
    """
    Aggregates simulation_summary_*.json files across seeds into mean +/- std
    conference-ready CSV & JSON tables.
    """
    groups: Dict[Tuple[Any, ...], Dict[str, Any]] = {}

    for entry in run_entries:
        summary_path = Path(entry["summary_json"])
        if not summary_path.exists():
            continue
        try:
            payload = json.loads(summary_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        group_meta = {
            "suite": str(entry.get("suite", "default")),
            "method": str(entry.get("method", payload.get("model_prefix", "unknown"))),
            "day": str(entry.get("day", payload.get("day", "unknown"))),
            "fleet_size": entry.get("fleet_size", ""),
            "tier": str(entry.get("tier", "cov100")),
            "dwell_time_s": float(entry.get("dwell_time_s", payload.get("dwell_time_s", 0.0))),
            "max_subset_size": int(entry.get("max_subset_size", 2)),
        }
        gkey = tuple(group_meta.values())
        grp = groups.setdefault(gkey, {"meta": group_meta, "runs": [], "seeds": []})
        grp["runs"].append(payload)
        grp["seeds"].append(entry.get("seed", payload.get("seed")))

    rows: List[Dict[str, Any]] = []
    for gkey in sorted(groups.keys(), key=lambda x: tuple(str(v) for v in x)):
        grp = groups[gkey]
        row: Dict[str, Any] = dict(grp["meta"])
        row["n_runs"] = len(grp["runs"])
        row["seeds"] = ",".join(str(s) for s in grp["seeds"])

        for kpi in PRIMARY_KPI_KEYS:
            vals: List[float] = []
            for r in grp["runs"]:
                if kpi in r and r[kpi] is not None:
                    vals.append(float(r[kpi]))
                elif isinstance(r.get("transfer_telemetry"), dict) and kpi in r["transfer_telemetry"]:
                    vals.append(float(r["transfer_telemetry"][kpi]))
            if vals:
                arr = np.asarray(vals, dtype=np.float64)
                mean_v = float(np.mean(arr))
                std_v = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
                row[f"{kpi}_mean"] = round(mean_v, 4)
                row[f"{kpi}_std"] = round(std_v, 4)
            else:
                row[f"{kpi}_mean"] = ""
                row[f"{kpi}_std"] = ""
        rows.append(row)

    out_csv = Path(output_csv)
    out_json = Path(output_json)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    meta_cols = ["suite", "method", "day", "fleet_size", "tier", "dwell_time_s", "max_subset_size", "n_runs", "seeds"]
    kpi_cols = [f"{k}_{stat}" for k in PRIMARY_KPI_KEYS for stat in ("mean", "std")]
    fieldnames = meta_cols + kpi_cols

    with open(out_csv, "w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)

    out_json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows
