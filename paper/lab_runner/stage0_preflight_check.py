#!/usr/bin/env python3
"""
Stage 0: Windows Lab PC Preflight Check & Verification Gate.

Verifies Python environment, CUDA GPU, SUMO/libsumo/sumolib binaries,
5-core CPU / 12-GB RAM headroom via psutil, static network configs,
raw 2016 NYC TLC CSV datasets, and offline unit tests before Stage 1+.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

RUNNER_DIR = Path(__file__).resolve().parent
if str(RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(RUNNER_DIR))

from common import (  # noqa: E402
    DEFAULT_STATUS_FILE,
    MAX_CPU_CORES,
    RAM_HARD_CEILING_GB,
    RAM_LAUNCH_CEILING_GB,
    REPO_ROOT,
    StageStatusStore,
    check_ram_gate,
    get_memory_snapshot,
    make_resource_limited_env,
    utc_now_iso,
)


def _check_module(mod_name: str) -> Dict[str, Any]:
    try:
        mod = importlib.import_module(mod_name)
        ver = getattr(mod, "__version__", "unknown")
        return {"ok": True, "version": str(ver)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_preflight(
    skip_data_check: bool = False,
    skip_gpu_check: bool = False,
    skip_sumo_check: bool = False,
    skip_tests: bool = False,
    report_path: Path | str = RUNNER_DIR / "preflight_report.json",
    status_file: Path | str = DEFAULT_STATUS_FILE,
) -> int:
    checks: List[Dict[str, Any]] = []
    critical_failures: List[str] = []

    def add_check(name: str, ok: bool, detail: str, critical: bool = True, skipped: bool = False) -> None:
        status = "SKIP" if skipped else ("PASS" if ok else ("FAIL" if critical else "WARN"))
        checks.append({"name": name, "status": status, "critical": critical, "detail": detail})
        if not ok and not skipped and critical:
            critical_failures.append(f"{name}: {detail}")

    # 1. Python & Host Hardware
    py_ok = sys.version_info >= (3, 10)
    add_check(
        "python_version",
        py_ok,
        f"{platform.python_version()} ({platform.system()} {platform.machine()})",
        critical=True,
    )

    cpu_cnt = os.cpu_count() or 1
    add_check(
        "cpu_budget_awareness",
        True,
        f"Host logical CPUs={cpu_cnt}; Lab runner enforces <= {MAX_CPU_CORES} cores.",
        critical=False,
    )

    psutil_res = _check_module("psutil")
    add_check(
        "psutil_installed",
        psutil_res["ok"],
        f"psutil=={psutil_res.get('version')}" if psutil_res["ok"] else psutil_res.get("error", "missing"),
        critical=True,
    )

    mem_snap = get_memory_snapshot()
    ram_ok, ram_msg = check_ram_gate(runner_rss_gb=0.0, ceiling_gb=RAM_LAUNCH_CEILING_GB, snapshot=mem_snap)
    add_check(
        "host_ram_headroom",
        ram_ok,
        f"{ram_msg} (host_used={mem_snap['used_gb']:.2f}/{mem_snap['total_gb']:.1f} GB, runner_ceiling={RAM_HARD_CEILING_GB:.1f} GB)",
        critical=False,
    )

    du = shutil.disk_usage(str(REPO_ROOT))
    free_gb = du.free / (1024.0 ** 3)
    add_check(
        "disk_free_space",
        free_gb >= 50.0,
        f"{free_gb:.1f} GB free at {REPO_ROOT}",
        critical=False,
    )

    # 2. Core Python Libraries & PyTorch CUDA
    for pkg in ("numpy", "scipy", "matplotlib"):
        res = _check_module(pkg)
        add_check(
            f"pkg_{pkg}",
            res["ok"],
            f"{pkg}=={res.get('version')}" if res["ok"] else res.get("error", "missing"),
            critical=(pkg == "numpy"),
        )

    if skip_gpu_check:
        add_check("torch_cuda_gpu", True, "Skipped by --skip-gpu-check", critical=True, skipped=True)
    else:
        torch_res = _check_module("torch")
        if not torch_res["ok"]:
            add_check("torch_cuda_gpu", False, f"PyTorch missing: {torch_res.get('error')}", critical=True)
        else:
            import torch  # type: ignore

            cuda_ok = bool(torch.cuda.is_available())
            if cuda_ok:
                gpu_name = torch.cuda.get_device_name(0)
                vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024.0 ** 3)
                detail = f"torch=={torch.__version__}, CUDA OK: {gpu_name} ({vram_gb:.1f} GB VRAM)"
            else:
                detail = f"torch=={torch.__version__}, CUDA unavailable (CPU fallback only)"
            add_check("torch_cuda_gpu", cuda_ok, detail, critical=True)

    # 3. SUMO / sumolib / libsumo
    if skip_sumo_check:
        add_check("sumo_libsumo", True, "Skipped by --skip-sumo-check", critical=True, skipped=True)
    else:
        sumo_home = os.environ.get("SUMO_HOME", "")
        sumo_bin = shutil.which("sumo")
        sl_res = _check_module("sumolib")
        ls_res = _check_module("libsumo")
        sumo_ok = sl_res["ok"] and ls_res["ok"] and (bool(sumo_home) or bool(sumo_bin))
        detail = (
            f"sumolib={'OK' if sl_res['ok'] else 'MISSING'}, "
            f"libsumo={'OK' if ls_res['ok'] else 'MISSING'}, "
            f"SUMO_HOME='{sumo_home}', sumo_bin='{sumo_bin or 'MISSING'}'"
        )
        add_check("sumo_libsumo", sumo_ok, detail, critical=True)

    # 4. Required Static Configs
    for rel_path in (
        "configs/manhattan_clean.net.xml",
        "configs/lscc_edges.json",
        "configs/manhattan_boundary.json",
    ):
        p = REPO_ROOT / rel_path
        exists = p.exists() and p.stat().st_size > 0
        size_mb = (p.stat().st_size / (1024.0 ** 2)) if exists else 0.0
        add_check(f"config_{p.name}", exists, f"{p} ({size_mb:.2f} MB)" if exists else f"Missing: {p}", critical=True)

    # 5. Raw NYC TLC CSV Datasets
    for rel_csv in (
        "data/yellow_tripdata_2016-01.csv",
        "data/yellow_tripdata_2016-02.csv",
    ):
        p = REPO_ROOT / rel_csv
        if skip_data_check:
            add_check(f"dataset_{p.name}", True, "Skipped by --skip-data-check", critical=True, skipped=True)
        else:
            exists = p.exists() and p.stat().st_size > 0
            size_gb = (p.stat().st_size / (1024.0 ** 3)) if exists else 0.0
            add_check(
                f"dataset_{p.name}",
                exists,
                f"{p} ({size_gb:.2f} GB)" if exists else f"Missing raw CSV on Lab PC: {p}",
                critical=True,
            )

    # 6. Local Automated Test Suite Verification
    if skip_tests:
        add_check("unit_test_suite", True, "Skipped by --skip-tests", critical=True, skipped=True)
    else:
        env = make_resource_limited_env(per_worker_threads=1)
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_phase1*.py"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        last_line = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-1] if (proc.stdout or proc.stderr) else ""
        add_check("unit_test_suite", proc.returncode == 0, f"rc={proc.returncode} | {last_line}", critical=True)

    report = {
        "checked_at": utc_now_iso(),
        "repo_root": str(REPO_ROOT),
        "overall_ok": len(critical_failures) == 0,
        "critical_failures": critical_failures,
        "memory_snapshot_gb": mem_snap,
        "checks": checks,
    }

    r_path = Path(report_path)
    r_path.parent.mkdir(parents=True, exist_ok=True)
    r_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    store = StageStatusStore(status_file)
    store.record_stage(
        "stage0_preflight",
        "done" if report["overall_ok"] else "failed",
        overall_ok=report["overall_ok"],
        report_path=str(r_path),
        critical_failures=critical_failures,
    )

    print("=" * 72)
    print("STAGE 0 PREFLIGHT CHECK SUMMARY")
    print("=" * 72)
    for item in checks:
        print(f"  [{item['status']:4s}] {item['name']:28s} : {item['detail']}")
    print("=" * 72)
    print(f"Report written to: {r_path}")
    print(f"Overall status   : {'READY FOR STAGE 1+' if report['overall_ok'] else 'BLOCKED'}")

    return 0 if report["overall_ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 0: Windows Lab PC Preflight Check")
    parser.add_argument("--skip-data-check", action="store_true", help="Skip checking raw 2016 CSV files in data/")
    parser.add_argument("--skip-gpu-check", action="store_true", help="Skip PyTorch/CUDA GPU verification")
    parser.add_argument("--skip-sumo-check", action="store_true", help="Skip SUMO/sumolib/libsumo verification")
    parser.add_argument("--skip-tests", action="store_true", help="Skip running tests/test_phase1*.py")
    parser.add_argument("--report-path", type=str, default=str(RUNNER_DIR / "preflight_report.json"))
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    args = parser.parse_args()

    return run_preflight(
        skip_data_check=args.skip_data_check,
        skip_gpu_check=args.skip_gpu_check,
        skip_sumo_check=args.skip_sumo_check,
        skip_tests=args.skip_tests,
        report_path=args.report_path,
        status_file=args.status_file,
    )


if __name__ == "__main__":
    raise SystemExit(main())
