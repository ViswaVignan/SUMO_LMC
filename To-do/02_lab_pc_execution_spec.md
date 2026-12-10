# Lab PC Execution, Memory Ceiling & GitHub Handoff Spec

This specification governs how all heavy GPU training and CPU SUMO simulations execute on the **Lab Windows PC** without exceeding its hardware limits, while keeping GitHub fast and clean.

---

## 1. Lab Computer Hardware & Hard Resource Limits

| Resource | Specification / Hard Ceiling | Enforcement Mechanism |
| :--- | :--- | :--- |
| **OS & GPU** | Windows + NVIDIA RTX 5060 Ti (16 GB VRAM) | CUDA AMP mixed precision for PyTorch Stage 1 training/ablations (~3.2 min/model). |
| **CPU Budget** | **Maximum 5 CPU cores total** | Every launcher & script enforces `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `torch.set_num_threads(5)`, DuckDB `PRAGMA threads=5`, and `multiprocessing` worker pools $\le 4\text{--}5$. |
| **RAM Budget** | **Hard ceiling: 12–13 GB RAM** | `paper/lab_runner/` includes a `psutil` memory guard that blocks launching a new concurrent SUMO worker whenever active system/job RAM exceeds **9.5 GB** (preserving ~2.5–3.5 GB safety headroom). |
| **Local Disk** | **400–500 GB free** | Stream uncompressed `.xml` traces and `.log` files directly to disk during runs, then compress after simulation completion. |

### Safe Concurrency Rules
* **300–500 Vehicle Runs (10% demand):** Run **maximum 3–4 concurrent processes** ($\le 4$ cores + 1 coordinator/OS overhead, $\le 8\text{ GB}$ RAM).
* **Large-Scale Runs (4,000 vehicles / 100% demand):** Run **strictly 1 process at a time** (and validate peak RSS with a 5-minute RAM dry-run before queuing the full 24-hour run; if 100%-demand SUMO RSS approaches 11 GB even after leak fixes, step down cleanly to calibrated 50% / 2,000-vehicle scale).

---

## 2. Four Mandatory RAM Leak Fixes (Before Any Lab SUMO Run)

To guarantee that **both** 300-vehicle runs and 4,000-vehicle runs stay safely under the **12 GB RAM ceiling** while still streaming full `.xml` traces to disk:

1. **Bounded LRU Route Cache (`_route_cache`):**
   - Replace the unbounded `_route_cache` dictionary (which grows to millions of edge-ID lists over 24 hours) with an `OrderedDict` / LRU cache capped at **50,000 entries** ($\le 150\text{ MB}$).
2. **Passenger Memory Eviction (`p.raw` & `_reduced_choices_cache`):**
   - Immediately pop `_reduced_choices_cache[pid]` and prune heavy stop-list / walk-distance dictionaries (`S_p_pickup`, `S_p_dropoff`, `pickup_walk_dists`, `dropoff_walk_dists`) from `p.raw` as soon as a passenger reaches `completed` or `rejected`.
3. **Sliding-Window State Streaming (`.jsonl`) for Large Scale:**
   - For 100%-demand runs (325k–400k trips), avoid loading all passenger stop/walk dictionaries into Python memory at $t = 0$. Write passengers sorted by `t_req` to a `.jsonl` state file and stream them into memory in a sliding horizon window (`[t, t + W_max + 600s]`).
4. **Static Per-Edge TraCI Route IDs:**
   - Replace timestamped dynamic route IDs (`v_respawn_patrol_{vid}_{sim_time}`) with reusable per-edge route IDs (`r_edge_{eid}`), preventing SUMO's C++ internal route table from leaking memory over 86,400 simulation seconds.

---

## 3. Disk-Backed Streaming & Post-Simulation Compression

1. **During Simulation (Zero Extra CPU/RAM Overhead):**
   - `StreamingTraceWriter` continues writing full `.xml` trace steps directly to disk and flushing immediately (< 2 MB RAM footprint).
   - Console logs stream line-by-line to disk `.log` files.
2. **After Each Campaign Completes (Local Disk Cleanup):**
   - Run a dedicated post-simulation compression pass (`stage5_compress_artifacts.py` / `compress_simulation_artifacts.py`) using LZMA2 `.tar.xz` (which previously achieved ~60x compression on this project's traces).
   - Retain compressed `.tar.xz` archives safely on the Lab PC's 400–500 GB drive (and delete raw multi-GB `.xml` files once SHA256-verified inside the archive, or keep raw files only if needed for inspection).
3. **GitHub Sync Boundary (Strict `.gitignore` Enforcement):**
   - **NEVER commit to GitHub:** `*.xml`, `*.tar.xz`, `*simulation_state*.json`, `*.jsonl`, `data/yellow_tripdata_*.csv`, `filtered_trips_*.csv`, `*simulation_logs*.txt`, `*.pt`, `data/gct_lm_cache/`.
   - **ALWAYS commit & push from Lab PC:** `paper/experiments/**/metrics_per_bin*.csv`, `metrics_per_bin*.json`, `simulation_summary_*.md`, `*.log` (small per-run summaries), `*.png` plots, `paper/tables/*.csv`, `paper/lab_runner/stage_status.json`, and updated `src/sumo_lmc/dynamic_soft_routes*.json`.

---

## 4. Lab Antigravity Handoff Protocol

Because the Lab PC's Antigravity has no prior conversation context, all orchestration will live inside two places in Git:
1. **`paper/LAB_RUNBOOK.md`** — Concise, unambiguous rules for the Lab Antigravity:
   - Never edit source logic or hyperparameters unless explicitly instructed.
   - Always check `git pull` status, active Python/CUDA/SUMO environment, and free RAM/CPU before launching.
   - Never exceed **5 cores** or **12 GB RAM**; obey the stage script flags.
   - Verify `stage_status.json` + output schemas, compress `.xml` traces post-run, and `git add` / `git commit` / `git push` **only** the allow-listed lightweight outputs.
2. **`paper/lab_runner/`** — Resumable, single-command stage scripts:
   - `stage0_preflight_check.py`: Verifies Python, PyTorch CUDA, `sumolib`/`libsumo`, `psutil`, CPU/RAM limits, and presence of raw NYC CSVs in `data/`.
   - `stage1_train_and_ablations.py`: Retrains bug-fixed GCT-LM + runs the 5-row ablation table + exports new soft routes & station-indexed Layer-2 overlays.
   - `stage2_offline_baselines.py`: Runs `TopoScan (Full)`, `TopoScan (Matched-M)`, `Spatial-BPE`, `1st-Order Markov + Beam Search`, and `GCT-LM` on identical data & forward-progression metrics.
   - `stage3_sumo_benchmarks.py`: Runs the core multi-seed 24-hr SUMO matrix (`<= 3-4` workers, `psutil` 9.5 GB RAM gate, resumable skip-if-done, auto-aggregates mean $\pm$ std).
   - `stage4_sensitivity_and_scale.py`: Runs fleet scaling, normalized coverage tiers, `k=3` vs `k=4`, 15 s dwell-time sensitivity, and large-scale head-to-head (strictly 1 worker).
   - `stage5_compress_artifacts.py`: Compresses completed `.xml` trace files into `.tar.xz` archives with SHA256 verification and removes uncompressed XML bloat if desired.

### Simple User Workflow Once Implemented
1. On **Personal Laptop**: We finish code changes & push to `origin/main`.
2. On **Lab PC**: You open Lab Antigravity and type:
   > *"Run `git pull`, read `paper/LAB_RUNBOOK.md`, run `stage0_preflight_check.py` and `stage1_train_and_ablations.py`. Follow all resource limits and push only allowed results when done."*
3. On **Personal Laptop**: `git pull`, inspect results, then instruct Lab PC to run Stage 2 $\to$ Stage 3 $\to$ Stage 4 $\to$ Stage 5.
