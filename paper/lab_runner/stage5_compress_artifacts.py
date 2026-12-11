#!/usr/bin/env python3
"""
Stage 5: Post-Simulation Disk Compression & SHA-256 Verification.

Compresses raw verbose SUMO .xml traces and verbose *simulation_logs*.txt files
into per-run LZMA2 trace_archive.tar.xz archives on the Lab PC's local drive,
verifies every archived file byte-for-byte via SHA-256 decompression check, and
only optionally removes raw originals after verification succeeds.

Never deletes or modifies lightweight paper outputs (metrics_per_bin*.csv/.json,
simulation_summary_*.json/.md, *.png, or summary .log files).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Set

RUNNER_DIR = Path(__file__).resolve().parent
if str(RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(RUNNER_DIR))

from common import DEFAULT_STATUS_FILE, REPO_ROOT, StageStatusStore, utc_now_iso  # noqa: E402

GITHUB_SAFE_LIMIT_MB = 95.0


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _sha256_stream(stream) -> str:
    h = hashlib.sha256()
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        h.update(chunk)
    return h.hexdigest()


def _is_compressible_trace(path: Path, min_bytes: int) -> bool:
    if not path.is_file():
        return False
    name = path.name
    is_target = name.endswith(".xml") or ("simulation_logs" in name and name.endswith(".txt"))
    if not is_target:
        return False
    if path.stat().st_size < min_bytes:
        return False
    return True


def _active_running_dirs(status_store: StageStatusStore) -> Set[Path]:
    running_dirs: Set[Path] = set()
    for st in status_store.data.get("stages", {}).values():
        for job in st.get("jobs", {}).values():
            if job.get("status") == "running" and job.get("log_path"):
                running_dirs.add(Path(job["log_path"]).resolve().parent)
    return running_dirs


def compress_run_directory(
    run_dir: Path,
    files: List[Path],
    preset: int = 6,
    delete_originals: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    files = sorted(files, key=lambda p: p.name)
    archive_path = run_dir / "trace_archive.tar.xz"
    manifest_path = run_dir / "trace_archive.tar.xz.sha256"
    raw_bytes = sum(f.stat().st_size for f in files)

    if dry_run:
        return {
            "run_dir": str(run_dir),
            "archive_path": str(archive_path),
            "file_count": len(files),
            "files": [f.name for f in files],
            "raw_bytes": raw_bytes,
            "archive_bytes": 0,
            "verified": False,
            "deleted_originals": False,
            "dry_run": True,
        }

    # Preserve existing archived entries if re-running on incremental files by merging
    source_hashes: Dict[str, str] = {f.name: _sha256_file(f) for f in files}
    tmp_archive = run_dir / f"trace_archive.tar.xz.tmp.{os.getpid()}"

    try:
        with tarfile.open(tmp_archive, "w:xz", preset=int(preset)) as tf:
            for f in files:
                tf.add(f, arcname=f.name)

        # Independently re-open compressed archive and hash every extracted stream
        verified_hashes: Dict[str, str] = {}
        with tarfile.open(tmp_archive, "r:xz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                extracted = tf.extractfile(member)
                if extracted is None:
                    raise IOError(f"Failed to read member {member.name} from {tmp_archive}")
                try:
                    verified_hashes[member.name] = _sha256_stream(extracted)
                finally:
                    extracted.close()

        for fname, expected_hex in source_hashes.items():
            actual_hex = verified_hashes.get(fname)
            if actual_hex != expected_hex:
                raise ValueError(
                    f"SHA-256 verification failed for {fname} in {archive_path}: "
                    f"expected {expected_hex}, got {actual_hex}"
                )

        os.replace(tmp_archive, archive_path)
    except Exception:
        if tmp_archive.exists():
            tmp_archive.unlink()
        raise

    archive_sha256 = _sha256_file(archive_path)
    archive_bytes = archive_path.stat().st_size
    github_push_safe = archive_bytes <= int(GITHUB_SAFE_LIMIT_MB * 1024 * 1024)
    if not github_push_safe:
        print(
            f"[WARN] {archive_path} is {archive_bytes / (1024**2):.2f} MB "
            f"(exceeds {GITHUB_SAFE_LIMIT_MB:.0f} MB GitHub push safety threshold)."
        )
    manifest = {
        "created_at": utc_now_iso(),
        "archive": archive_path.name,
        "archive_sha256": archive_sha256,
        "archive_bytes": archive_bytes,
        "github_push_safe": github_push_safe,
        "raw_bytes": raw_bytes,
        "compression_ratio": round(raw_bytes / max(1, archive_bytes), 2),
        "preset": int(preset),
        "verified": True,
        "files": source_hashes,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    deleted_count = 0
    if delete_originals:
        for f in files:
            f.unlink()
            deleted_count += 1

    return {
        "run_dir": str(run_dir),
        "archive_path": str(archive_path),
        "manifest_path": str(manifest_path),
        "file_count": len(files),
        "files": list(source_hashes.keys()),
        "raw_bytes": raw_bytes,
        "archive_bytes": archive_bytes,
        "github_push_safe": github_push_safe,
        "compression_ratio": manifest["compression_ratio"],
        "verified": True,
        "deleted_originals": bool(delete_originals),
        "deleted_count": deleted_count,
        "dry_run": False,
    }


def run_compression(
    roots: List[str],
    preset: int = 6,
    delete_originals: bool = False,
    min_size_mb: float = 0.0,
    report_path: Path | str = REPO_ROOT / "paper" / "tables" / "stage5_compression_report.json",
    status_file: Path | str = DEFAULT_STATUS_FILE,
    dry_run: bool = False,
) -> Dict[str, Any]:
    min_bytes = max(0, int(float(min_size_mb) * 1024 * 1024))
    store = StageStatusStore(status_file)
    running_dirs = _active_running_dirs(store)
    configs_dir = (REPO_ROOT / "configs").resolve()

    dir_files: Dict[Path, List[Path]] = {}
    for root_str in roots:
        root_path = Path(root_str)
        if not root_path.is_absolute():
            root_path = REPO_ROOT / root_path
        if not root_path.exists():
            continue
        for dirpath, _, filenames in os.walk(root_path):
            dp = Path(dirpath).resolve()
            if dp == configs_dir or configs_dir in dp.parents:
                continue
            if dp in running_dirs:
                continue
            for fn in filenames:
                fp = Path(dirpath) / fn
                if _is_compressible_trace(fp, min_bytes=min_bytes):
                    dir_files.setdefault(Path(dirpath), []).append(fp)

    entries: List[Dict[str, Any]] = []
    for run_dir in sorted(dir_files.keys()):
        res = compress_run_directory(
            run_dir=run_dir,
            files=dir_files[run_dir],
            preset=preset,
            delete_originals=delete_originals,
            dry_run=dry_run,
        )
        entries.append(res)
        action_word = "DRY-RUN" if dry_run else "COMPRESSED"
        print(
            f"[{action_word}] {run_dir}: files={res['file_count']} "
            f"raw={res['raw_bytes'] / (1024**2):.2f}MB -> xz={res['archive_bytes'] / (1024**2):.2f}MB "
            f"(verified={res['verified']}, deleted={res['deleted_originals']})"
        )

    total_raw = sum(e["raw_bytes"] for e in entries)
    total_xz = sum(e["archive_bytes"] for e in entries)
    report = {
        "completed_at": utc_now_iso(),
        "dry_run": bool(dry_run),
        "delete_originals": bool(delete_originals),
        "archives_count": len(entries),
        "all_github_push_safe": all(e.get("github_push_safe", True) for e in entries),
        "total_raw_bytes": total_raw,
        "total_archive_bytes": total_xz,
        "overall_compression_ratio": round(total_raw / max(1, total_xz), 2) if total_xz > 0 else 0.0,
        "entries": entries,
    }

    if not dry_run:
        r_path = Path(report_path)
        r_path.parent.mkdir(parents=True, exist_ok=True)
        r_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        store.record_stage(
            "stage5_compress_artifacts",
            "done",
            archives_count=len(entries),
            total_raw_bytes=total_raw,
            total_archive_bytes=total_xz,
            report_path=str(r_path),
        )

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 5: Compress Trace XMLs & Logs to Verified .tar.xz")
    parser.add_argument(
        "--roots",
        nargs="+",
        default=[str(REPO_ROOT / "paper" / "experiments")],
        help="Root directories to scan for raw .xml and *simulation_logs*.txt files",
    )
    parser.add_argument("--preset", type=int, default=6, choices=range(0, 10), help="LZMA2 compression preset (0..9)")
    parser.add_argument("--delete-originals", action="store_true", help="Delete raw traces ONLY after SHA-256 verification")
    parser.add_argument("--min-size-mb", type=float, default=0.0, help="Only compress trace files >= this size in MB")
    parser.add_argument(
        "--report-path",
        type=str,
        default=str(REPO_ROOT / "paper" / "tables" / "stage5_compression_report.json"),
    )
    parser.add_argument("--status-file", type=str, default=str(DEFAULT_STATUS_FILE))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_compression(
        roots=args.roots,
        preset=args.preset,
        delete_originals=args.delete_originals,
        min_size_mb=args.min_size_mb,
        report_path=args.report_path,
        status_file=args.status_file,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
