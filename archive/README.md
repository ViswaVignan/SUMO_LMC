# `archive/` — Consolidated Legacy Archive (V1–V4 Pre-Fix)

All superseded prototypes, V1–V3 experiments, November 2026 pre-fix campaigns, stale route JSONs, and older documentation drafts have been consolidated into **one CRC-32–verified `.zip` archive** to save ~515 MB of disk space and keep GitHub synchronization fast.

## Archive Metadata

| Property | Value |
| :--- | :--- |
| **Archive File** | `archive/SUMO_LMC_legacy_archive_v1_to_v4.zip` *(local-only, ignored via `.gitignore` due to >100 MB GitHub file limit)* |
| **Contained Files** | **790 files** across 7 structured subfolders |
| **Uncompressed Size** | **632.86 MB** |
| **Compressed Size** | **118.06 MB** (`5.36x` DEFLATE level 9) |
| **CRC-32 Verification** | Passed (`zipfile.ZipFile.testzip() -> None`) |
| **SHA-256 Checksum** | `1f625be8dccdd3c18188a4d159b7263e41e8873a89dd61f4d98d90c1ee02ac70` |

> **GitHub Recovery Note:** Because `.zip` files over 100 MB cannot be pushed to standard GitHub, `SUMO_LMC_legacy_archive_v1_to_v4.zip` stays on disk locally, while every tracked pre-zip file can also be recovered at any time from Git commit `1a5aebf`.

---

## Contents Inside `SUMO_LMC_legacy_archive_v1_to_v4.zip`

| Subfolder Inside Zip | Contents | Why Archived |
| :--- | :--- | :--- |
| `legacy_experiments/v4_nov2026_campaigns/` | `eval_24hr_head_to_head_runs/` (`tuesday/`, `saturday/`, `compare_4way_results.py`, `FINDINGS_*.md`, `launch_simulations.py`, `run_all.sh`), `eval_dispatch_modes/`, `eval_coverage_tiers/`, `eval_fleet_sizes/`, `eval_subset_and_coverage/`, `eval_100pct_fleet4000/`, `master_pipeline.log`, `SIMULATIONS_PAST_4_DAYS.md`, `SIMULATION_ARTIFACTS_MANIFEST.json`, `RESTORE_SIMULATION_ARTIFACTS.md` | Pre-fix November 2026 runs invalidated by `HarmonicTimeEmbedding` periodicity bug, missing `BOS_TOKEN`, dead-code Layer-2 transfers, pickup-only `"direct"` mislabeling, `group_id` occupancy inflation, and `10%`-vs-`100%` parameter drift. |
| `legacy_artifacts/v4_pre_fix_routes/` | 27 `dynamic_soft_routes*.json` files, `gct_vs_toposcan_benchmark.json`, `training_log_v4_pre_fix.json` | Generated from the pre-fix GCT-LM model/beam search and pre-fix Jan 23–24 blizzard corpus; will be regenerated fresh in Stage 1. |
| `legacy_experiments/` *(V1–V4 prototypes)* | `v3_fleet_sweeps/` (`600Veh`–`2000Veh`), `pre_lscc/` (`BeforeSCC`), `v3_root_runs/` (`Root_Latest_Run`), `v4_1hr_prototype/` (`eval_1hr_head_to_head`) | Early V3 1-hour and pre-LSCC debugging runs. |
| `legacy_code/` | `v1_v2_prototypes/`, `v3_analysis/` (`DataAnalysis*.py`, `ComparativeAnalysis.py`, etc.), `v3_scripts/` (`01_run_baseline.py`, `02_initialize_state.py`, `generate_handbook_pdf.py`), `toposcan_prototype/` | Superseded prototype and V3 1-hour helper scripts. |
| `legacy_visualizers/` | `visualizer_v4/` | Superseded by `experiments/eval_24hr_head_to_head/visualizer/`. |
| `legacy_docs/` | `architecture_versions/`, `v3_audits_and_analysis/`, `reference_papers/`, `build_artifacts/` | Old V1–V4 architecture drafts, July diagnostics, and intermediate HTML/log/duplicate PDF artifacts. |
| `dev_logs/nov_2026_discussions/` | `nov5_discussions.md`, `nov7_discussions.md`, `nov8_discussions.md` | Historical November 2026 engineering logs. |
| `scratch_nov2026/` | Ad-hoc November helper scripts, `test_k3/`, `katex/`, `katex_test/` | Temporary scratch scripts and KaTeX test files. |

---

## How to Inspect or Extract

* **Inspect contents without extracting (PowerShell / Python):**
  ```powershell
  python -c "import zipfile; zf=zipfile.ZipFile('archive/SUMO_LMC_legacy_archive_v1_to_v4.zip'); print('\n'.join(zf.namelist()[:30]))"
  ```
* **Extract everything back into `archive/_restored/`:**
  ```powershell
  Expand-Archive -Path archive/SUMO_LMC_legacy_archive_v1_to_v4.zip -DestinationPath archive/_restored
  ```
* **Recover any individual file from Git history:**
  ```powershell
  git checkout 1a5aebf -- <repo_relative_path>
  ```
