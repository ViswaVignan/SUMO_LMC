# SUMO_LMC — Windows Lab PC Execution Runbook

This runbook governs all GPU training, offline benchmarks, and 24-hour CPU SUMO simulations on the **shared Windows Lab PC** (`32 GB` system RAM, `RTX 5060 Ti 16 GB VRAM`). Because other users share the computer, our scripts strictly self-limit to **`<= 5` CPU cores** and **`<= 12 GB` own runner RAM** at all times.

---

## 1. Strict Operating Rules for Lab PC Antigravity

1. **Do NOT modify algorithm logic, loss functions, network parameters, or runner hyperparameters** unless explicitly instructed from the Personal Laptop.
2. **Respect shared-PC hardware limits at all times:**
   - **Maximum 5 CPU cores total (`cpu_affinity` + thread caps):** `paper/lab_runner/` pins Windows OS `psutil.Process.cpu_affinity` to `<= 5` logical cores for both the orchestrator and every spawned child process, pins `OMP`/`MKL`/`OPENBLAS`/`NUMEXPR`/`VECLIB`/`TORCH_NUM_THREADS`, caps pools at `<= 4–5`, and passes `--threads 1` into `sumo`/`libsumo`.
   - **Maximum 12 GB own runner RAM (`9.5 GB` launch gate + `12.0 GB` watchdog + `>= 2.5 GB` host free headroom):** `check_ram_gate()` tracks **our runner's own active process-tree RSS** (`<= 9.5 GB`) and ensures at least `2.5 GB` remains free on the 32 GB host (without falsely blocking when other lab users occupy their own RAM). If active runner RSS ever exceeds `12.0 GB`, the watchdog cleanly aborts the largest runaway worker.
   - Never exceed `--max-workers 3` (hard cap `4`) for 10% runs, and keep **strictly `1` worker** for `ram_dry_run` and `large_scale` runs.
3. **Never write custom ad-hoc shell loops:** All stages are idempotent and resumable via `paper/lab_runner/stage_status.json`. Re-running a stage automatically skips completed verified jobs (`[SKIP]`).
4. **Verify 10% changes at 300 vehicles FIRST before scaling to 100% demand.** Compress traces via Stage 5 (`trace_archive.tar.xz`) to share compressed outputs back over GitHub cleanly (`< 95 MB` per archive).

---

## 2. Quick Setup & Preflight (Stage 0)

Open PowerShell in the repo root (`SUMO_LMC`) and sync latest fixes:

```powershell
git pull origin main
python paper/lab_runner/stage0_preflight_check.py
```

Confirm `Overall status : READY FOR STAGE 1+`, CUDA GPU, `sumolib`/`libsumo`, `configs/`, raw CSVs in `data/`, and green unit tests (`tests/test_phase1*.py`).

---

## 3. Recommended Stage-by-Stage Execution Commands

Use `--dry-run` on any stage first to preview commands without executing.

### Stage 1 — Train Bug-Fixed GCT-LM + 5-Row Ablation Table + Coverage Tiers (~30–45 min)

```powershell
python paper/lab_runner/stage1_train_and_ablations.py --num-workers 4 --num-threads 5
```

### Stage 2 — Offline Baselines (`TopoScan Full/Matched-M`, `Spatial-BPE`, `Markov-1 + Beam`) & 5-Method Benchmark (~20–40 min)

```powershell
python paper/lab_runner/stage2_offline_baselines.py --num-workers 4
```

**Checkpoint 1:** Commit & push Stage 1–2 tables (`paper/tables/gct_lm_ablation_results.csv`, `offline_corridor_benchmark.csv`) for inspection before queueing multi-day SUMO campaigns.

### Stage 3 — Core 10%-Demand Benchmark at 300-Vehicle Baseline (5 Methods x 2 Days x 3 Seeds = 30 Runs)

Keep **300 vehicles** as the fixed 10%-demand baseline first so all Phase 1 engine changes (2-vehicle Layer-2 transfers, $\Omega_k(t)$ equilibrium balancing, physical ITS KPIs, and RAM leak fixes) are directly verified against prior runs:

```powershell
python paper/lab_runner/stage3_sumo_benchmarks.py --dates "tuesday:2016-02-09,saturday:2016-02-13" --seeds "42,43,44" --fleet-size 300 --max-workers 3 --ram-ceiling-gb 9.5
```

### Stage 4 (10%-Demand Sensitivity Matrix: Fleet Calibration, Coverage Tiers, `k`, Dwell Time)

Run sensitivity sweeps (`fleet_scaling` at `300,350,400,500`, normalized `coverage_tiers`, `subset_k`, and `dwell_time`) at 10% demand (`--max-workers 3`):

```powershell
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite fleet_scaling --fleet-sizes "300,350,400,500" --max-workers 3
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite coverage_tiers --max-workers 3
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite subset_k --max-workers 3
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite dwell_time --max-workers 3
```

### Stage 5 — Compress Heavy XML Traces & Logs to `.tar.xz` for GitHub Sharing

LZMA2 compresses verbose SUMO `.xml` traces ~60x into `trace_archive.tar.xz` (+ `.sha256` verification manifest, checking `< 95 MB` GitHub limit per file) so traces can be pushed and inspected on the Personal Laptop:

```powershell
python paper/lab_runner/stage5_compress_artifacts.py --roots paper/experiments --delete-originals
```

Retains `metrics_per_bin_*.{csv,json}`, `simulation_summary_*.{json,md}`, `*.png`, `*.log` summaries, `trace_archive.tar.xz`, and `trace_archive.tar.xz.sha256` (while removing uncompressed `.xml` and verbose `*simulation_logs*.txt`).

---

### Deferred 100%-Demand Stage (`ram_dry_run` + `large_scale`, Strictly 100% Demand, Strictly 1 Worker)

Run **ONLY AFTER** the 10%-demand Stage 3–4 outputs are verified and pushed cleanly. All large-scale runs stay strictly at **100% demand** (`--scale-pct 100`) using the calibrated fleet size `--scale-fleet` (e.g., `4000`):

```powershell
# 1. Measure 30-min peak RSS first (checks runner footprint <= 12 GB ceiling):
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite ram_dry_run --scale-pct 100 --scale-fleet 4000 --dry-run-horizon 1800

# 2. Full 24-hr 100%-demand head-to-head (GCT-LM + Transfer vs TopoScan Matched-M):
python paper/lab_runner/stage4_sensitivity_and_scale.py --suite large_scale --scale-pct 100 --scale-fleet 4000

# 3. Compress 100%-demand traces via Stage 5 before pushing:
python paper/lab_runner/stage5_compress_artifacts.py --roots paper/experiments --delete-originals
```

---

## 4. Safe GitHub Sync Boundary (Before Pushing from Lab PC)

- **Allowed & Expected in Git:**
  - `paper/tables/*.csv`, `paper/tables/*.json`
  - `paper/experiments/**/metrics_per_bin*.csv`, `metrics_per_bin*.json`
  - `paper/experiments/**/simulation_summary_*.json`, `simulation_summary_*.md`
  - `paper/experiments/**/*.log`, `paper/experiments/**/*.png`
  - `paper/experiments/**/trace_archive.tar.xz`, `paper/experiments/**/trace_archive.tar.xz.sha256` *(verified `< 95 MB` in `stage5_compression_report.json`)*
  - `paper/lab_runner/stage_status.json`
  - `src/sumo_lmc/dynamic_soft_routes*.json` (excluding gitignored `toposcan*.json`)
- **NEVER Commit (Auto-Ignored by `.gitignore`):**
  - Uncompressed `*.xml` traces (except `configs/*.xml`), `archive/*.tar.xz`, `*simulation_logs*.txt`, `*.jsonl`, `*simulation_state*.json`, `filtered_trips_*.csv`, `data/yellow_tripdata_*.csv`, `models/**/*.pt`, `data/gct_lm_cache/`

```powershell
git status --short
git add paper/tables paper/experiments paper/lab_runner/stage_status.json src/sumo_lmc
git diff --cached --stat
git commit -m "Lab PC results: stage outputs"
git push origin main
```
