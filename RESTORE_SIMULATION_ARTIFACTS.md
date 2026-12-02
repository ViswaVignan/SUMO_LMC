# Restoring Compressed Simulation Traces, States, and Logs

This repository (`ViswaVignan/SUMO_LMC`) uses a **hybrid Git + GitHub Releases** layout so that the Git repository stays lightweight while **all 79.55 GB** of raw SUMO simulation traces (`.xml`), large simulation state snapshots (`.json`), filtered trip tables (`.csv`), and root console logs (`simulation_logs_*.txt`) are preserved at **61.6x LZMA2 compression (1.291 GB total)** across 27 verified `.tar.xz` archives.

---

## Instructions for AI Assistant / Chatbot (Personal Laptop)

When the user asks you to restore, download, or decompress the simulation artifacts after running `git pull`:

1. **Check working directory & disk space first:**
   - Ensure you are in the repository root (`SUMO_LMC` / `RideSharing`), where `SIMULATION_ARTIFACTS_MANIFEST.json` and `scripts/restore_simulation_artifacts.py` exist.
   - Restoring **all 27 archives** requires **~81 GB of free disk space** (79.55 GB uncompressed + ~1.3 GB temporary download cache; archives are automatically deleted after verified extraction unless `--keep-archives` is passed).
   - If disk space is tight, ask the user which campaign(s) they want and use `--category` or `--filter` (see below).

2. **Run the zero-dependency restoration script (Python 3 standard library only):**
   ```bash
   python scripts/restore_simulation_artifacts.py
   ```
   - This reads `SIMULATION_ARTIFACTS_MANIFEST.json`, downloads each `.tar.xz` from GitHub Release **`sim-artifacts-2026-12`**, verifies every archive's **SHA256 checksum**, decompresses in parallel, places every file into its **exact original repository path**, verifies every extracted file's exact byte size, and cleans up the `.tar.xz` temp files.
   - It is **idempotent and resumable**: any files already restored with matching sizes are automatically skipped.

3. **Verify restoration completed cleanly:**
   ```bash
   python scripts/restore_simulation_artifacts.py --verify-only
   ```
   - Expected success output: `Verification summary: 171 OK, 0 missing, 0 size mismatch.` (exit code `0`).

4. **Do NOT commit the decompressed files back to Git:**
   - `.gitignore` already excludes `*.xml`, `*simulation_state*.json`, `*simulation_logs*.txt`, `experiments/**/filtered_trips_*.csv`, and `release_archives/`.

---

## What Is Already in Git vs. What Needs Restoration

| Artifact Type | Location | Storage |
| --- | --- | --- |
| Source code, scripts, notebooks, visualizer, configs | `src/`, `scripts/`, `configs/`, `experiments/*/tools/` | **Already in Git** (`git pull`) |
| Experiment summaries, comparison reports, plots | `SIMULATIONS_PAST_4_DAYS.md`, `experiments/eval_*/**/*.md`, `*.png` | **Already in Git** (`git pull`) |
| Per-bin metrics tables | `experiments/eval_*/**/metrics_per_bin*.csv` & `.json` | **Already in Git** (`git pull`) |
| Per-run experiment `.log` files (61 files, 55.3 MB) | `experiments/eval_*/**/*.log`, `experiments/tools/*.log` | **Already in Git** (`git pull`) |
| SUMO trajectory trace `.xml` files (85 files, 74.6 GB) | `experiments/eval_*/**/*.xml` | **GitHub Release `sim-artifacts-2026-12`** |
| Large `simulation_state*.json` & `filtered_trips*.csv` (14 files, 1.5 GB) | `experiments/eval_100pct_fleet4000/`, `experiments/eval_24hr_head_to_head/` | **GitHub Release `sim-artifacts-2026-12`** |
| Root & 24hr `simulation_logs_*.txt` files (72 files, 3.4 GB) | Repo root & `experiments/eval_24hr_head_to_head/` | **GitHub Release `sim-artifacts-2026-12`** |

---

## Selective & Offline Restoration Commands

```bash
# 1. List all 27 archives with sizes and categories (no download):
python scripts/restore_simulation_artifacts.py --list

# 2. Restore ONLY a specific campaign (repeatable --category):
python scripts/restore_simulation_artifacts.py --category eval_100pct_fleet4000
python scripts/restore_simulation_artifacts.py --category eval_subset_and_coverage --category eval_24hr_head_to_head

# 3. Restore ONLY specific scenario(s) by substring match:
python scripts/restore_simulation_artifacts.py --filter saturday_cov100_k4
python scripts/restore_simulation_artifacts.py --filter states_and_trips

# 4. Restore from locally downloaded .tar.xz files (e.g., copied via USB or browser):
python scripts/restore_simulation_artifacts.py --local-dir ./release_archives

# 5. Keep the .tar.xz files in release_archives/ after extracting:
python scripts/restore_simulation_artifacts.py --keep-archives

# 6. Adjust parallelism (default: 4 workers):
python scripts/restore_simulation_artifacts.py --workers 6
```

*(If the repository is ever switched to private, export `GITHUB_TOKEN=<your_pat>` before running the script.)*

---

## Archive Inventory (Release `sim-artifacts-2026-12`)

Release URL: `https://github.com/ViswaVignan/SUMO_LMC/releases/tag/sim-artifacts-2026-12`

Every archive is a standard POSIX PAX `.tar.xz` (LZMA2) containing exact repository-relative paths. Extracting any archive with the repository root as the target directory restores all contained files directly into place.

| Category | Archive Name | Files | Raw Size | Compressed Size | Ratio |
| --- | --- | ---: | ---: | ---: | ---: |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_states_and_trips.tar.xz` | 4 | 0.852 GB | 37.27 MB | 22.9x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov80_k3_fleet4000.tar.xz` | 1 | 3.902 GB | 49.77 MB | 78.4x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov80_k4_fleet4000.tar.xz` | 1 | 3.930 GB | 49.98 MB | 78.6x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov90_k3_fleet4000.tar.xz` | 1 | 3.948 GB | 50.63 MB | 78.0x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov90_k4_fleet4000.tar.xz` | 1 | 3.919 GB | 50.11 MB | 78.2x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov95_k3_fleet4000.tar.xz` | 1 | 3.944 GB | 50.90 MB | 77.5x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov95_k4_fleet4000.tar.xz` | 1 | 2.290 GB | 28.79 MB | 79.5x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov100_k3_fleet4000.tar.xz` | 1 | 3.965 GB | 51.20 MB | 77.4x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_saturday_cov100_k4_fleet4000.tar.xz` | 1 | 3.183 GB | 41.62 MB | 76.5x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov80_k3_fleet4000.tar.xz` | 1 | 3.738 GB | 45.51 MB | 82.1x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov80_k4_fleet4000.tar.xz` | 1 | 3.695 GB | 45.01 MB | 82.1x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov90_k3_fleet4000.tar.xz` | 1 | 3.756 GB | 45.96 MB | 81.7x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov90_k4_fleet4000.tar.xz` | 1 | 3.743 GB | 45.72 MB | 81.9x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov95_k3_fleet4000.tar.xz` | 1 | 3.733 GB | 45.93 MB | 81.3x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov95_k4_fleet4000.tar.xz` | 1 | 2.839 GB | 35.67 MB | 79.6x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov100_k3_fleet4000.tar.xz` | 1 | 3.775 GB | 46.52 MB | 81.2x |
| `eval_100pct_fleet4000` | `eval_100pct_fleet4000_trace_tuesday_cov100_k4_fleet4000.tar.xz` | 1 | 3.756 GB | 46.49 MB | 80.8x |
| `eval_24hr_head_to_head` | `eval_24hr_head_to_head_artifacts.tar.xz` | 24 | 2.292 GB | 58.89 MB | 38.9x |
| `eval_coverage_tiers` | `eval_coverage_tiers_artifacts.tar.xz` | 24 | 2.917 GB | 50.45 MB | 57.8x |
| `eval_dispatch_modes` | `eval_dispatch_modes_artifacts.tar.xz` | 8 | 1.482 GB | 26.76 MB | 55.4x |
| `eval_fleet_sizes` | `eval_fleet_sizes_artifacts.tar.xz` | 8 | 2.005 GB | 33.45 MB | 59.9x |
| `eval_subset_and_coverage` | `eval_subset_and_coverage_traces_saturday_k3.tar.xz` | 6 | 2.212 GB | 40.20 MB | 55.0x |
| `eval_subset_and_coverage` | `eval_subset_and_coverage_traces_saturday_k4.tar.xz` | 6 | 2.230 GB | 39.63 MB | 56.3x |
| `eval_subset_and_coverage` | `eval_subset_and_coverage_traces_tuesday_k3.tar.xz` | 6 | 2.093 GB | 37.11 MB | 56.4x |
| `eval_subset_and_coverage` | `eval_subset_and_coverage_traces_tuesday_k4.tar.xz` | 6 | 2.104 GB | 36.64 MB | 57.4x |
| `root_simulation_logs` | `root_simulation_logs_part1.tar.xz` | 48 | 1.620 GB | 100.09 MB | 16.2x |
| `root_simulation_logs` | `root_simulation_logs_part2.tar.xz` | 15 | 1.626 GB | 101.06 MB | 16.1x |
| **TOTAL** | **27 archives** | **171** | **79.550 GB** | **1.291 GB** | **61.6x** |

Full per-file destination paths, byte sizes, SHA256 checksums, and direct download URLs are recorded in `SIMULATION_ARTIFACTS_MANIFEST.json`.

---

## Manual Fallback (Without Helper Script)

If you ever need to decompress a `.tar.xz` manually without running `scripts/restore_simulation_artifacts.py`:

```bash
# From the repository root directory:
curl -L -O "https://github.com/ViswaVignan/SUMO_LMC/releases/download/sim-artifacts-2026-12/<ARCHIVE_NAME>"
tar -xJf "<ARCHIVE_NAME>" -C .
```

Or using Python's built-in `tarfile` module (works identically on Windows, macOS, and Linux):

```python
import tarfile
with tarfile.open("release_archives/<ARCHIVE_NAME>", "r:xz") as tf:
    tf.extractall(".")
```
