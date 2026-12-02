#!/usr/bin/env python3
"""
Parallel high-ratio compressor (.tar.xz / LZMA2) for SUMO-LMC simulation artifacts.

Compresses all large trace (.xml), state (.json), log (.txt), and filtered trip (.csv)
files across experiments/eval_* and the repository root into modular .tar.xz archives
under release_archives/ (gitignored) and generates SIMULATION_ARTIFACTS_MANIFEST.json.

Every tar member is stored with its exact POSIX relative path from the repository root,
so extracting into the repository root restores every file to its exact original location.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import pathlib
import sys
import tarfile
import time
from datetime import datetime, timezone

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "release_archives"
MANIFEST_PATH = REPO_ROOT / "SIMULATION_ARTIFACTS_MANIFEST.json"

REPO_OWNER = "ViswaVignan"
REPO_NAME = "SUMO_LMC"
RELEASE_TAG = "sim-artifacts-2026-12"


def rel_posix(p: pathlib.Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_archive_jobs() -> list[dict]:
    """Scan experiments/eval_* and repo root and group large artifacts into parallel jobs."""
    jobs: list[dict] = []
    covered: set[str] = set()

    def register_job(name: str, files: list[pathlib.Path], preset: int, category: str, description: str):
        uniq = sorted({p.resolve() for p in files if p.is_file()}, key=lambda x: rel_posix(x))
        if not uniq:
            return
        for p in uniq:
            covered.add(rel_posix(p))
        jobs.append({
            "archive_name": name,
            "files": [rel_posix(p) for p in uniq],
            "preset": preset,
            "category": category,
            "description": description,
        })

    exp_root = REPO_ROOT / "experiments"

    # 1. Campaign 6: eval_100pct_fleet4000 — 1 archive per scenario for XML traces (16 parallel jobs)
    c6 = exp_root / "eval_100pct_fleet4000"
    if c6.exists():
        results_dir = c6 / "results"
        if results_dir.exists():
            for scen_dir in sorted(results_dir.iterdir()):
                if not scen_dir.is_dir():
                    continue
                xmls = sorted(scen_dir.rglob("*.xml"))
                if xmls:
                    register_job(
                        name=f"eval_100pct_fleet4000_trace_{scen_dir.name}.tar.xz",
                        files=xmls,
                        preset=6,  # Benchmark-optimal for SUMO XML traces (~55x)
                        category="eval_100pct_fleet4000",
                        description=f"Full-scale 100% demand (4000 fleet) SUMO XML trace for {scen_dir.name}",
                    )
        # States & filtered trips for eval_100pct_fleet4000
        c6_data = []
        for p in c6.rglob("*"):
            if not p.is_file():
                continue
            rp = rel_posix(p)
            if rp in covered:
                continue
            name = p.name.lower()
            if (
                p.suffix.lower() == ".xml"
                or ("simulation_state" in name and p.suffix.lower() == ".json")
                or ("filtered_trips" in name and p.suffix.lower() == ".csv")
                or ("simulation_logs" in name and p.suffix.lower() == ".txt")
            ):
                c6_data.append(p)
        register_job(
            name="eval_100pct_fleet4000_states_and_trips.tar.xz",
            files=c6_data,
            preset=9,
            category="eval_100pct_fleet4000",
            description="Initial simulation state JSONs and filtered trip CSVs for eval_100pct_fleet4000",
        )

    # 2. Campaign 5: eval_subset_and_coverage — split into 4 archives by day & k for parallelism
    c5 = exp_root / "eval_subset_and_coverage"
    if c5.exists():
        buckets: dict[str, list[pathlib.Path]] = {
            "tuesday_k3": [],
            "tuesday_k4": [],
            "saturday_k3": [],
            "saturday_k4": [],
            "other": [],
        }
        for p in sorted(c5.rglob("*")):
            if not p.is_file():
                continue
            name = p.name.lower()
            if not (
                p.suffix.lower() == ".xml"
                or ("simulation_state" in name and p.suffix.lower() == ".json")
                or ("filtered_trips" in name and p.suffix.lower() == ".csv")
                or ("simulation_logs" in name and p.suffix.lower() == ".txt")
            ):
                continue
            rp_low = rel_posix(p).lower()
            if "tuesday" in rp_low and "_k3" in rp_low:
                buckets["tuesday_k3"].append(p)
            elif "tuesday" in rp_low and "_k4" in rp_low:
                buckets["tuesday_k4"].append(p)
            elif "saturday" in rp_low and "_k3" in rp_low:
                buckets["saturday_k3"].append(p)
            elif "saturday" in rp_low and "_k4" in rp_low:
                buckets["saturday_k4"].append(p)
            else:
                buckets["other"].append(p)
        for bname, bfiles in buckets.items():
            register_job(
                name=f"eval_subset_and_coverage_traces_{bname}.tar.xz",
                files=bfiles,
                preset=6,
                category="eval_subset_and_coverage",
                description=f"SUMO XML traces for eval_subset_and_coverage ({bname})",
            )

    # 3. Remaining eval_* campaigns
    for camp_dir in sorted(exp_root.glob("eval_*")):
        if not camp_dir.is_dir():
            continue
        if camp_dir.name in {"eval_100pct_fleet4000", "eval_subset_and_coverage"}:
            continue
        camp_files = []
        for p in sorted(camp_dir.rglob("*")):
            if not p.is_file():
                continue
            rp = rel_posix(p)
            if rp in covered:
                continue
            name = p.name.lower()
            if (
                p.suffix.lower() == ".xml"
                or ("simulation_state" in name and p.suffix.lower() == ".json")
                or ("filtered_trips" in name and p.suffix.lower() == ".csv")
                or ("simulation_logs" in name and p.suffix.lower() == ".txt")
            ):
                camp_files.append(p)
        if camp_files:
            # Use preset=6 for XML-heavy archives (faster & higher ratio on SUMO XML)
            xml_bytes = sum(p.stat().st_size for p in camp_files if p.suffix.lower() == ".xml")
            tot_bytes = sum(p.stat().st_size for p in camp_files)
            preset = 6 if (tot_bytes > 0 and xml_bytes / tot_bytes >= 0.5) else 9
            register_job(
                name=f"{camp_dir.name}_artifacts.tar.xz",
                files=camp_files,
                preset=preset,
                category=camp_dir.name,
                description=f"Large simulation traces, states, and logs for {camp_dir.name}",
            )

    # 4. Root simulation_logs_*.txt and root *.log files — split into 2 balanced buckets for parallel speed
    root_logs = sorted(
        [
            p for p in REPO_ROOT.iterdir()
            if p.is_file() and (p.name.startswith("simulation_logs_") or p.suffix.lower() == ".log")
        ],
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if root_logs:
        part1, part2 = [], []
        s1, s2 = 0, 0
        for p in root_logs:
            sz = p.stat().st_size
            if s1 <= s2:
                part1.append(p)
                s1 += sz
            else:
                part2.append(p)
                s2 += sz
        register_job(
            name="root_simulation_logs_part1.tar.xz",
            files=part1,
            preset=9,
            category="root_simulation_logs",
            description="Root-level simulation_logs_*.txt files (Part 1 of 2)",
        )
        register_job(
            name="root_simulation_logs_part2.tar.xz",
            files=part2,
            preset=9,
            category="root_simulation_logs",
            description="Root-level simulation_logs_*.txt files (Part 2 of 2)",
        )

    return jobs


def compress_one_job(job: dict) -> dict:
    archive_name = job["archive_name"]
    out_path = OUT_DIR / archive_name
    tmp_path = OUT_DIR / (archive_name + ".tmp")
    files_rel = job["files"]
    preset = job["preset"]

    raw_bytes = sum((REPO_ROOT / rf).stat().st_size for rf in files_rel)
    t0 = time.time()

    with tarfile.open(tmp_path, mode="w:xz", preset=preset, format=tarfile.PAX_FORMAT) as tf:
        for rf in files_rel:
            full = REPO_ROOT / rf
            tf.add(full, arcname=rf, recursive=False)

    if out_path.exists():
        out_path.unlink()
    tmp_path.rename(out_path)

    # Verify archive structure by reading headers
    with tarfile.open(out_path, mode="r:xz") as tf:
        members = [m.name for m in tf.getmembers()]
    if sorted(members) != sorted(files_rel):
        raise RuntimeError(
            f"Verification mismatch in {archive_name}: expected {len(files_rel)} files, got {len(members)}"
        )

    comp_bytes = out_path.stat().st_size
    digest = sha256_file(out_path)
    dt = time.time() - t0
    ratio = raw_bytes / comp_bytes if comp_bytes else 0.0

    print(
        f"[DONE] {archive_name:62s} | "
        f"{raw_bytes/1e9:6.3f} GB -> {comp_bytes/1e6:7.2f} MB ({ratio:5.1f}x) | "
        f"{len(files_rel):2d} file(s) | {dt:6.1f}s",
        flush=True,
    )

    return {
        "archive_name": archive_name,
        "category": job["category"],
        "description": job["description"],
        "compression": f"tar.xz (LZMA2 preset={preset})",
        "raw_bytes": raw_bytes,
        "compressed_bytes": comp_bytes,
        "compression_ratio": round(ratio, 2),
        "sha256": digest,
        "file_count": len(files_rel),
        "download_url": f"https://github.com/{REPO_OWNER}/{REPO_NAME}/releases/download/{RELEASE_TAG}/{archive_name}",
        "files": [
            {"path": rf, "raw_bytes": (REPO_ROOT / rf).stat().st_size}
            for rf in files_rel
        ],
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jobs = build_archive_jobs()

    total_raw = sum(
        (REPO_ROOT / rf).stat().st_size for j in jobs for rf in j["files"]
    )
    total_files = sum(len(j["files"]) for j in jobs)
    # Sort largest raw jobs first so stragglers start immediately
    jobs.sort(
        key=lambda j: sum((REPO_ROOT / rf).stat().st_size for rf in j["files"]),
        reverse=True,
    )

    max_workers = min(16, max(1, (os.cpu_count() or 4) - 4), len(jobs))
    print(
        f"Starting compression of {total_files} files ({total_raw/1e9:.3f} GB) "
        f"into {len(jobs)} .tar.xz archives using {max_workers} parallel workers...",
        flush=True,
    )

    t_start = time.time()
    results: list[dict] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as pool:
        future_map = {pool.submit(compress_one_job, j): j for j in jobs}
        for fut in concurrent.futures.as_completed(future_map):
            results.append(fut.result())

    results.sort(key=lambda r: (r["category"], r["archive_name"]))
    total_comp = sum(r["compressed_bytes"] for r in results)
    elapsed = time.time() - t_start

    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "repository": f"{REPO_OWNER}/{REPO_NAME}",
        "release_tag": RELEASE_TAG,
        "release_url": f"https://github.com/{REPO_OWNER}/{REPO_NAME}/releases/tag/{RELEASE_TAG}",
        "summary": {
            "archive_count": len(results),
            "total_files": total_files,
            "total_raw_bytes": total_raw,
            "total_compressed_bytes": total_comp,
            "overall_compression_ratio": round(total_raw / total_comp, 2) if total_comp else 0.0,
            "max_archive_bytes": max((r["compressed_bytes"] for r in results), default=0),
            "compression_wall_seconds": round(elapsed, 1),
        },
        "archives": results,
    }

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print("\n" + "=" * 90)
    print(
        f"ALL DONE in {elapsed:.1f}s! "
        f"{total_raw/1e9:.3f} GB -> {total_comp/1e9:.3f} GB "
        f"({total_raw/total_comp:.1f}x overall across {len(results)} archives)"
    )
    print(f"Largest archive: {manifest['summary']['max_archive_bytes']/1e6:.2f} MB (GitHub limit: 2048 MB)")
    print(f"Manifest written to: {MANIFEST_PATH}")
    print("=" * 90)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
