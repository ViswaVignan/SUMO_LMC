#!/usr/bin/env python3
"""
Download, verify, and decompress SUMO-LMC simulation artifacts into their exact
repository locations using SIMULATION_ARTIFACTS_MANIFEST.json.

Zero external Python dependencies (uses Python 3 standard library only:
urllib, tarfile, lzma, hashlib, concurrent.futures).

Usage examples:
  # Restore ALL simulation traces, states, and logs from GitHub Releases:
  python scripts/restore_simulation_artifacts.py

  # Restore only a specific campaign (e.g. eval_100pct_fleet4000):
  python scripts/restore_simulation_artifacts.py --category eval_100pct_fleet4000

  # Restore a single archive by substring match:
  python scripts/restore_simulation_artifacts.py --filter saturday_cov100_k4

  # Restore from already-downloaded local .tar.xz files (e.g. USB / manual download):
  python scripts/restore_simulation_artifacts.py --local-dir ./release_archives

  # Verify that all restored files exist with exact expected byte sizes:
  python scripts/restore_simulation_artifacts.py --verify-only

  # List all available archives and sizes without downloading:
  python scripts/restore_simulation_artifacts.py --list
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import pathlib
import sys
import tarfile
import time
import urllib.error
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "SIMULATION_ARTIFACTS_MANIFEST.json"
DEFAULT_CACHE_DIR = REPO_ROOT / "release_archives"


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def all_files_present_and_sized(entry: dict) -> bool:
    for fmeta in entry["files"]:
        p = REPO_ROOT / fmeta["path"]
        if not p.is_file() or p.stat().st_size != fmeta["raw_bytes"]:
            return False
    return True


def download_file(url: str, dest: pathlib.Path, expected_bytes: int, token: str | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    headers = {"User-Agent": "SUMO-LMC-Artifact-Restorer/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
                downloaded = 0
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
            if expected_bytes and tmp.stat().st_size != expected_bytes:
                raise IOError(
                    f"Incomplete download for {dest.name}: got {tmp.stat().st_size} bytes, expected {expected_bytes}"
                )
            if dest.exists():
                dest.unlink()
            tmp.rename(dest)
            return
        except Exception as exc:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            if attempt == 4:
                raise RuntimeError(f"Failed downloading {url} after 4 attempts: {exc}") from exc
            wait = 2 ** attempt
            print(f"  [RETRY {attempt}/3] {dest.name}: {exc} (waiting {wait}s)...", flush=True)
            time.sleep(wait)


def safe_extract_tar_xz(archive_path: pathlib.Path, repo_root: pathlib.Path) -> int:
    """Safely extract .tar.xz archive into repo_root preventing path traversal."""
    root_resolved = repo_root.resolve()
    count = 0
    with tarfile.open(archive_path, mode="r:xz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            target = (repo_root / member.name).resolve()
            try:
                target.relative_to(root_resolved)
            except ValueError as exc:
                raise RuntimeError(f"Unsafe path in archive {archive_path.name}: {member.name}") from exc
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(member)
            if src is None:
                continue
            with src, open(target, "wb") as out:
                while True:
                    buf = src.read(1024 * 1024)
                    if not buf:
                        break
                    out.write(buf)
            count += 1
    return count


def process_archive(
    entry: dict,
    cache_dir: pathlib.Path,
    local_only: bool,
    keep_archives: bool,
    force: bool,
    token: str | None,
) -> tuple[str, str]:
    name = entry["archive_name"]
    if not force and all_files_present_and_sized(entry):
        return name, "SKIPPED (already restored with exact sizes)"

    archive_path = cache_dir / name

    # Check if cached archive exists and matches SHA256
    need_download = True
    if archive_path.is_file() and archive_path.stat().st_size == entry["compressed_bytes"]:
        if sha256_file(archive_path) == entry["sha256"]:
            need_download = False
        else:
            print(f"  [WARN] Checksum mismatch for cached {name}; re-downloading...", flush=True)
            if local_only:
                raise RuntimeError(f"Local file corrupted (SHA256 mismatch): {archive_path}")

    if need_download:
        if local_only:
            raise FileNotFoundError(f"Archive not found in local dir: {archive_path}")
        print(
            f"[DOWNLOAD] {name} ({entry['compressed_bytes']/1e6:.2f} MB)...",
            flush=True,
        )
        download_file(entry["download_url"], archive_path, entry["compressed_bytes"], token=token)
        actual_sha = sha256_file(archive_path)
        if actual_sha != entry["sha256"]:
            archive_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"SHA256 mismatch after download for {name}: got {actual_sha}, expected {entry['sha256']}"
            )

    t0 = time.time()
    print(
        f"[EXTRACT ] {name} -> {entry['file_count']} file(s) ({entry['raw_bytes']/1e9:.3f} GB raw)...",
        flush=True,
    )
    extracted = safe_extract_tar_xz(archive_path, REPO_ROOT)

    # Verify extracted file sizes
    if not all_files_present_and_sized(entry):
        raise RuntimeError(f"Post-extraction size check failed for {name}")

    if not keep_archives and not local_only:
        archive_path.unlink(missing_ok=True)

    dt = time.time() - t0
    return name, f"OK ({extracted} file(s), {entry['raw_bytes']/1e9:.3f} GB restored in {dt:.1f}s)"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Restore compressed SUMO-LMC simulation traces, states, and logs into exact repo paths."
    )
    parser.add_argument("--manifest", type=pathlib.Path, default=MANIFEST_PATH, help="Path to manifest JSON")
    parser.add_argument("--category", action="append", help="Filter by category (repeatable, e.g. eval_100pct_fleet4000)")
    parser.add_argument("--filter", dest="substr", action="append", help="Filter archives containing substring (repeatable)")
    parser.add_argument("--local-dir", type=pathlib.Path, default=None, help="Read .tar.xz files from local directory instead of downloading")
    parser.add_argument("--cache-dir", type=pathlib.Path, default=DEFAULT_CACHE_DIR, help="Temp directory for downloaded .tar.xz archives")
    parser.add_argument("--keep-archives", action="store_true", help="Keep downloaded .tar.xz archives after extraction")
    parser.add_argument("--force", action="store_true", help="Re-extract even if target files already exist with matching size")
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 2), help="Parallel download/extract workers (default: 4)")
    parser.add_argument("--list", action="store_true", help="List archives in manifest and exit")
    parser.add_argument("--verify-only", action="store_true", help="Verify all target files exist with expected sizes and exit")
    args = parser.parse_args()

    if not args.manifest.is_file():
        print(f"ERROR: Manifest not found at {args.manifest}", file=sys.stderr)
        return 1

    with open(args.manifest, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    archives = manifest["archives"]
    if args.category:
        wanted = set(args.category)
        archives = [a for a in archives if a["category"] in wanted]
    if args.substr:
        archives = [
            a for a in archives
            if any(s.lower() in a["archive_name"].lower() for s in args.substr)
        ]

    if not archives:
        print("No archives matched your filters.", file=sys.stderr)
        return 1

    if args.list:
        print(f"Release: {manifest['release_url']}")
        print(f"{'Category':28s} {'Archive':58s} {'Comp MB':>9s} {'Raw GB':>8s} {'Files':>6s}")
        print("-" * 115)
        for a in archives:
            print(
                f"{a['category']:28s} {a['archive_name']:58s} "
                f"{a['compressed_bytes']/1e6:9.2f} {a['raw_bytes']/1e9:8.3f} {a['file_count']:6d}"
            )
        tot_c = sum(a["compressed_bytes"] for a in archives)
        tot_r = sum(a["raw_bytes"] for a in archives)
        tot_f = sum(a["file_count"] for a in archives)
        print("-" * 115)
        print(f"TOTAL ({len(archives)} archives): {tot_c/1e9:.3f} GB compressed -> {tot_r/1e9:.3f} GB raw ({tot_f} files)")
        return 0

    if args.verify_only:
        missing = 0
        mismatched = 0
        ok = 0
        for a in archives:
            for fm in a["files"]:
                p = REPO_ROOT / fm["path"]
                if not p.is_file():
                    print(f"[MISSING ] {fm['path']}")
                    missing += 1
                elif p.stat().st_size != fm["raw_bytes"]:
                    print(f"[SIZE ERR] {fm['path']} (got {p.stat().st_size}, expected {fm['raw_bytes']})")
                    mismatched += 1
                else:
                    ok += 1
        print(f"\nVerification summary: {ok} OK, {missing} missing, {mismatched} size mismatch.")
        return 0 if (missing == 0 and mismatched == 0) else 2

    tot_raw = sum(a["raw_bytes"] for a in archives)
    tot_comp = sum(a["compressed_bytes"] for a in archives)
    print(
        f"Restoring {len(archives)} archive(s): "
        f"{tot_comp/1e9:.3f} GB compressed -> {tot_raw/1e9:.3f} GB uncompressed "
        f"into {REPO_ROOT} (workers={args.workers})"
    )

    cache_dir = args.local_dir if args.local_dir is not None else args.cache_dir
    local_only = args.local_dir is not None
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    t0 = time.time()
    failures: list[tuple[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {
            pool.submit(
                process_archive, a, cache_dir, local_only, args.keep_archives, args.force, token
            ): a["archive_name"]
            for a in archives
        }
        for fut in concurrent.futures.as_completed(futs):
            aname = futs[fut]
            try:
                name, status = fut.result()
                print(f"[RESULT  ] {name}: {status}", flush=True)
            except Exception as exc:
                print(f"[FAILED  ] {aname}: {exc}", file=sys.stderr, flush=True)
                failures.append((aname, str(exc)))

    print(f"\nCompleted in {time.time() - t0:.1f}s with {len(failures)} failure(s).")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
