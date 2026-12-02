#!/usr/bin/env python3
"""
Create (or reuse) a GitHub Release on ViswaVignan/SUMO_LMC and upload all compressed
.tar.xz archives listed in SIMULATION_ARTIFACTS_MANIFEST.json.

Requires a GitHub Personal Access Token (PAT) with `repo` (or `contents: write`) scope:
  PowerShell:
    $env:GITHUB_TOKEN = "ghp_your_token_here"
    python scripts/upload_simulation_release.py
"""

from __future__ import annotations

import getpass
import json
import os
import pathlib
import sys
import time
import requests

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "SIMULATION_ARTIFACTS_MANIFEST.json"
ARCHIVE_DIR = REPO_ROOT / "release_archives"


def get_or_create_release(owner: str, repo: str, tag: str, token: str, manifest: dict) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    api_base = f"https://api.github.com/repos/{owner}/{repo}"

    r = requests.get(f"{api_base}/releases/tags/{tag}", headers=headers, timeout=30)
    if r.status_code == 200:
        print(f"Found existing release '{tag}'.")
        return r.json()
    if r.status_code != 404:
        raise RuntimeError(f"GitHub API error checking release ({r.status_code}): {r.text}")

    s = manifest["summary"]
    body = (
        f"Compressed SUMO-LMC simulation traces (`.xml`), initial states (`.json`), "
        f"filtered trips (`.csv`), and large simulation logs (`simulation_logs_*.txt`).\n\n"
        f"- **Archives:** {s['archive_count']} `.tar.xz` files\n"
        f"- **Total Raw Size:** {s['total_raw_bytes']/1e9:.2f} GB ({s['total_files']} files)\n"
        f"- **Total Compressed Size:** {s['total_compressed_bytes']/1e9:.2f} GB "
        f"({s['overall_compression_ratio']}x compression)\n\n"
        f"### Restore on your laptop\n"
        f"```bash\n"
        f"python scripts/restore_simulation_artifacts.py\n"
        f"```\n"
        f"See `RESTORE_SIMULATION_ARTIFACTS.md` in the repository root for full instructions."
    )
    payload = {
        "tag_name": tag,
        "target_commitish": "main",
        "name": f"Simulation Traces, States & Logs ({tag})",
        "body": body,
        "draft": False,
        "prerelease": False,
    }
    r = requests.post(f"{api_base}/releases", headers=headers, json=payload, timeout=30)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Failed creating release ({r.status_code}): {r.text}")
    print(f"Created new release '{tag}': {r.json()['html_url']}")
    return r.json()


def upload_asset(upload_url_base: str, file_path: pathlib.Path, token: str, existing_assets: dict[str, dict], api_base: str) -> None:
    name = file_path.name
    size = file_path.stat().st_size

    if name in existing_assets:
        ex = existing_assets[name]
        if ex.get("size") == size and ex.get("state") == "uploaded":
            print(f"[SKIP  ] {name} ({size/1e6:.2f} MB) — already uploaded with matching size.", flush=True)
            return
        # Delete partial/mismatched asset before re-uploading
        del_headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }
        requests.delete(f"{api_base}/releases/assets/{ex['id']}", headers=del_headers, timeout=30)

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/x-xz" if name.endswith(".xz") else "application/json",
        "Content-Length": str(size),
    }

    for attempt in range(1, 4):
        t0 = time.time()
        print(f"[UPLOAD] {name} ({size/1e6:.2f} MB) [attempt {attempt}/3]...", flush=True)
        try:
            with open(file_path, "rb") as f:
                r = requests.post(
                    f"{upload_url_base}?name={name}",
                    headers=headers,
                    data=f,
                    timeout=600,
                )
            if r.status_code in (200, 201):
                dt = time.time() - t0
                mb_s = (size / 1e6) / dt if dt > 0 else 0
                print(f"[OK    ] {name} uploaded in {dt:.1f}s ({mb_s:.1f} MB/s)", flush=True)
                return
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        except Exception as exc:
            if attempt == 3:
                raise RuntimeError(f"Failed uploading {name}: {exc}") from exc
            print(f"  [RETRY ] {name}: {exc}", flush=True)
            time.sleep(5 * attempt)


def main() -> int:
    if not MANIFEST_PATH.is_file():
        print(f"ERROR: Run scripts/compress_simulation_artifacts.py first ({MANIFEST_PATH} missing).", file=sys.stderr)
        return 1

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        token = getpass.getpass("Enter GitHub Personal Access Token (repo scope): ").strip()
    if not token:
        print("ERROR: No GitHub token provided.", file=sys.stderr)
        return 1

    owner, repo = manifest["repository"].split("/", 1)
    tag = manifest["release_tag"]
    api_base = f"https://api.github.com/repos/{owner}/{repo}"

    release = get_or_create_release(owner, repo, tag, token, manifest)
    upload_url_base = release["upload_url"].split("{", 1)[0]
    existing_assets = {a["name"]: a for a in release.get("assets", [])}

    # Upload manifest + every archive
    files_to_upload = [MANIFEST_PATH] + [ARCHIVE_DIR / a["archive_name"] for a in manifest["archives"]]
    for fp in files_to_upload:
        if not fp.is_file():
            print(f"ERROR: Missing file to upload: {fp}", file=sys.stderr)
            return 1
        upload_asset(upload_url_base, fp, token, existing_assets, api_base)

    print(f"\nALL ASSETS UPLOADED! Release URL: {release['html_url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
