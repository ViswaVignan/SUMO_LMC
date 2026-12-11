# Master Pre-Submission Checklist (`SUMO_LMC`)

Every task below maps directly to the audit findings (`BH-1` through `BH-14` in [`../paper/conference_audit_report.md`](../paper/conference_audit_report.md)) and our locked architecture & Lab PC specifications.

---

## Phase 0: Repository Hygiene & Documentation (Dec 10)
- [x] Reorganize legacy code, old V1–V4 experiments, `scratch/`, and old docs into structured `archive/` without modifying `.py` code.
- [x] Create `paper/` workspace and update `.gitignore` for clean laptop $\leftrightarrow$ GitHub $\leftrightarrow$ Lab PC sync.
- [x] Commit reorganization cleanly on `main`.
- [x] Create `To-do/` documentation suite (`README.md`, `01_architecture_decisions.md`, `02_lab_pc_execution_spec.md`, `03_master_checklist.md`) and commit.
- [x] Audit all November 2026 runs (`eval_24hr_head_to_head` runs, `eval_dispatch_modes`, `eval_coverage_tiers`, `eval_fleet_sizes`, `eval_subset_and_coverage`, `eval_100pct_fleet4000`, stale `dynamic_soft_routes*.json`), move to `archive/`, pack all 790 archived files (632.86 MB raw) into `archive/SUMO_LMC_legacy_archive_v1_to_v4.zip` (118.06 MB, CRC-32 & SHA-256 verified), and remove unpacked copies.
- [x] Push clean baseline to `origin/main` so Lab PC can pull.

---

## Phase 1: Core Model, Layer-2 Transfer, Balancing & RAM Fixes (Dec 10–12, Personal Laptop)

### 1A. GCT-LM Neural & Beam Search Fixes (`BH-3`, `BH-5`, `BH-6`, `BH-10`)
- [x] Fix `HarmonicTimeEmbedding` in `src/sumo_lmc/gct_lm/model.py` to use exact integer diurnal harmonics $\theta_k(b) = \frac{2\pi k b}{48}$ ($f(b+48) \equiv f(b)$) + learned linear projection.
- [x] Fix `beam_search.py` to prepend `BOS_TOKEN` (`[BOS_TOKEN, seed_token]`) so inference `pos_embed` matches training, and compute length normalization over road tokens only.
- [x] Remove Jan 23–24, 2016 Winter Storm Jonas blizzard outlier days from `JAN_2016_WEEKEND_DAYS` in `dataset.py` (and log corpus size before/after in metadata).
- [x] Add `--ablation` support in `train.py` / `run_pipeline.py` for the 5-row table: `Full GCT-LM`, `w/o Harmonic Time`, `w/o Day-Type`, `Context L=1 (Markov)`, and `gamma=0` (code ready; execution scheduled in Stage 1 on Lab PC).

### 1B. Map-Generic Layer-2 Transfer Graph — True Option B (`BH-1`, `BH-14`)
- [x] Update offline overlay builder (`beam_search.py` & `train_soft_routes.py`) to sample uniform ~250 m virtual stations along every corridor, compute local-minimum hubs $(u_{\text{xfer}}, v_{\text{xfer}})$ with $u_{\text{xfer}} > 0$, $v_{\text{xfer}} < K_j - 1$, and store `(from_station_idx, to_station_idx, from_edge, to_edge, walk_distance_m, walk_time_s)`—zero hardcoded city assumptions.
- [x] Fix offline reachability evaluation (`benchmark_comparison.py` & `transfer_overlay.py`) to enforce strict forward progression on **both** Leg 1 ($u_{\text{board}} < u_{\text{xfer}}$) and Leg 2 ($v_{\text{xfer}} < v_{\text{alight}}$) + rational $1.8\times$ circuity cap.
- [x] Implement standalone harmonized extractors (`extract_24hr_trips_feb.py`, `extract_100pct_trips_feb.py`), initializers (`initialize_24hr_state.py`, `initialize_100pct_state.py`: `1 trip = 1 request`, config polygon, `L_MAX_CAP = 500 m`, network A* `T_ideal`, LSCC-only snapping, sorted `.jsonl`), and pure-Python engine controllers (`src/sumo_lmc/equilibrium_balancer.py`: 50k LRU cache, heavy-field eviction, streaming `.jsonl` loader, asymmetric $\Omega_k(t)$ equilibrium controller, 2-vehicle transfer state machine).
- [x] Wire Phase 1C-2 into `run_ridesharing_24hr_engine.py`:
  - Enforce all 4 RAM leak fixes (wire `BoundedRouteCache`, `evict_passenger_heavy_fields`, `StreamingPassengerLoader`, and per-edge static `r_edge_{eid}` TraCI route IDs).
  - Replace pickup-only `"direct"` mislabeling + wire `TransferOverlayRouter` and `TransferExecutionStateMachine` + `--disable-transfers` flag + transfer metrics.
  - Replace `PredictiveDispatcher` + static `ALLOWED_IDLE` with `CorridorEquilibriumController` + immediate terminus re-parking.
  - Add `--seed`, `--dwell-time-s`, `--soft-routes none`, and full physical ITS KPIs (`TimeBinMetricsTracker` & summaries).
- [x] Implement `Spatial-BPE`, `1st-Order Markov + Beam Search`, and `Matched-M TopoScan` offline baselines (`src/sumo_lmc/gct_lm/baselines.py`, `src/sumo_lmc/train_soft_routes.py`, unified 5-method `benchmark_comparison.py`).

### 1E. Lab PC Handoff Kit (`To-do/02_lab_pc_execution_spec.md`)
- [x] Create `paper/LAB_RUNBOOK.md` and `paper/lab_runner/stage0..stage5` scripts enforcing $\le 5$ cores, $\le 9.5$ GB RAM launch guard, disk XML trace streaming, post-run `.tar.xz` compression, and resumable `stage_status.json`.

---

## Phase 2: Lab PC Execution — Training, Baselines & Benchmarks (Dec 13–22)
- [ ] **Stage 0:** Run `stage0_preflight_check.py` on Lab PC (confirm Windows GPU CUDA, SUMO, `psutil`, $\le 5$-core env, CSVs in `data/`).
- [ ] **Stage 1:** Retrain GCT-LM + run 5-row offline ablation table + regenerate normalized coverage tiers (`60%–100%`) & station-indexed Layer-2 overlays.
- [ ] **Stage 2:** Run 5-method offline corridor discovery benchmark (`TopoScan Full`, `TopoScan Matched-M`, `Spatial-BPE`, `Markov-1 + Beam`, `GCT-LM`) + push results for laptop review.
- [ ] **RAM Dry-Run:** Measure peak RSS of 1 large-scale (4,000-veh) run for 5–10 minutes on Lab PC to confirm $< 12\text{ GB}$ RAM (or calibrate scale).
- [ ] **Stage 3:** Run core multi-seed 24-hr SUMO benchmark (`No-Corridor`, `Matched-M TopoScan`, `Markov-1 + Beam`, `GCT-LM 1-Hop`, `GCT-LM + Layer-2 Transfer` across 3 seeds / multiple Feb 2016 weekdays & weekends) and push `mean ± std` metrics.
- [ ] **Stage 4:** Run sensitivity studies (`300/400/500` fleet, normalized `60%–100%` tiers, `k=3` vs `k=4`, `15s` curb dwell sensitivity, and large-scale head-to-head baseline comparison).
- [ ] **Stage 5:** Compress all raw `.xml` traces into verified `.tar.xz` archives on Lab PC's 400–500 GB drive.

---

## Phase 3: Optional Stretch & Final Paper Writing (Dec 23–31, Personal Laptop)
- [ ] *(Stretch, if time permits)* Run offline + SUMO test on a second non-grid map (e.g., Porto Taxi real GPS trajectories on OSM/SUMO) using the map-generic pipeline.
- [ ] Decide conference venue & LaTeX template (deferred until core results are verified).
- [ ] Auto-generate all manuscript tables (`paper/tables/`) and figures (`paper/figures/`) directly from verified Stage 1–4 CSV/JSON outputs.
- [ ] Resolve title & Last-Mile vs. Corridor-Guided Shared MoD framing (`BH-13`) with Prof. Manish Chaturvedi.
- [ ] Write complete LaTeX manuscript in `paper/manuscript/`, verify every number/citation, and deliver submission-ready draft by **December 31, 2026**.
