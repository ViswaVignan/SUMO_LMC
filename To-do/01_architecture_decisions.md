# Architecture & Scientific Decisions (Locked)

This document records every technical decision locked for the conference version of `SUMO_LMC` so both the Personal Laptop and Lab PC environments implement one consistent, reviewer-proof specification.

---

## 1. GCT-LM Model, Tokenizer & Beam Search Fixes

### 1.1 Fix `HarmonicTimeEmbedding` Midnight Periodicity (`src/sumo_lmc/gct_lm/model.py`)
* **Problem (BH-3):** Line 27 currently computes:
  ```python
  div_term = 2.0 * math.pi * (b * (i // 2 + 1)) / (num_bins * (d_model // 2))
  ```
  Dividing by `d_model // 2 = 128` stretches the period of 127/128 frequency pairs to up to 128 days instead of 24 hours (`num_bins = 48`), creating a maximum-distance discontinuity between Bin 47 (`23:30`) and Bin 0 (`00:00`) at $k = 64$. Furthermore, copying into a raw `nn.Embedding(48, 256)` allows gradient updates to break smoothness independently per bin.
* **Locked Fix:**
  - Compute **true integer diurnal harmonics** with period strictly equal to `num_bins` ($48$):
    $$\theta_k(b) = \frac{2\pi \cdot k \cdot b}{48}, \qquad k \in \{1, 2, \dots, K\} \quad (\text{e.g., } K = 16)$$
  - Guarantee $f(b + 48) \equiv f(b)$ identically by keeping the $(\sin\theta_k(b), \cos\theta_k(b)) \in \mathbb{R}^{2K}$ basis fixed (buffer) and projecting it through a learned `nn.Linear(2 * K, d_model)` layer.

### 1.2 Fix Missing `BOS_TOKEN` & Off-by-1 Position Shift (`src/sumo_lmc/gct_lm/beam_search.py`)
* **Problem (BH-5):** During training (`dataset.py`), sequences are `[BOS_TOKEN, e_1, e_2, ..., EOS_TOKEN]`, so `pos_embed[0]` exclusively sees `BOS_TOKEN` and road tokens start at `pos = 1`. During inference (`beam_search.py` line 71), `beams = [(0.0, [seed_token])]` omits `BOS_TOKEN`, feeding `seed_token` at `pos = 0` (out-of-distribution) and shifting every step by $-1$.
* **Locked Fix:**
  - Initialize beam search with `beams = [(0.0, [BOS_TOKEN, seed_token])]`.
  - Apply length normalization $(|\text{tokens}| - 1)^\gamma$ over road edges only (excluding `BOS_TOKEN`), while `tokenizer.decode()` strips `BOS_TOKEN` cleanly on export.
  - Document clearly in the architecture description that training uses full-vocabulary next-token prediction over $\mathcal{V}$ with inference-time logit masking $\mathbf{M}_{\text{topo}}$ (and optionally benchmark masked training loss in the ablation).

### 1.3 Clean Training Corpus & 5-Row Ablation Table (`src/sumo_lmc/gct_lm/dataset.py`)
* **Problem (BH-6, BH-10):**
  - `JAN_2016_WEEKEND_DAYS` includes **Jan 23–24, 2016** (Winter Storm Jonas blizzard & travel ban; volume dropped to 78k vs. ~410k normal).
  - The "double-parked truck 1-block detour" motivation contradicts static-length Dijkstra reconstruction (`reconstruct_path`).
* **Locked Fix:**
  - Exclude `{23, 24}` from `JAN_2016_WEEKEND_DAYS` (or log explicit sensitivity with/without).
  - Frame TopoScan's fragmentation accurately: staggered $(O, D)$ trip endpoints along avenues cause exact contiguous subpath support to decay exponentially with corridor length, whereas autoregressive sequence modeling stitches overlapping local flows across varying trip boundaries.
  - Execute and log the **5-row GCT-LM Offline Ablation Table**:
    1. **Full GCT-LM** (true integer harmonics, Day-Type, 4-layer Transformer, $\gamma = 0.7$)
    2. **w/o Harmonic Time** (standard learned discrete lookup embedding per bin)
    3. **w/o Day-Type** (merge weekday & weekend conditioning)
    4. **Context $L = 1$ (1st-Order Markov)** (proves multi-step Transformer context beats memoryless transitions—critical so Validation PPL $\approx 1.70$ is compared against the true physical out-degree baseline rather than $10{,}140$)
    5. **w/o Length Penalty ($\gamma = 0.0$)**

---

## 2. True, Map-Generic Layer-2 Transfer Graph (Option B — Locked)

> **Hard Constraint:** Everything in offline overlay construction, triage, and SUMO execution must be **100% map-generic**—deriving topology, coordinates, edge lengths, and station samples solely from `sumolib` `.net.xml` + soft-route edge lists, with zero hardcoded Manhattan edge IDs, street names, or coordinate bounds.

### 2.1 Offline Station-Indexed Layer-2 Construction (`beam_search.py` / `transfer_overlay.py`)
* Along every corridor $R_i = [e_{i,0}, \dots, e_{i,m_i}]$, sample ordered virtual stops $s_{i,0}, s_{i,1}, \dots, s_{i,K_i}$ at uniform arc-length spacing (~250 m) via `edge.getLength()` and `edge.getShape()`.
* For every ordered pair $(R_i, R_j)$ with $i \neq j$:
  - Identify feasible transfer points $(u_{\text{xfer}}, v_{\text{xfer}})$ where Euclidean/network walk distance $d_{\text{walk}}(s_{i,u_{\text{xfer}}}, s_{j,v_{\text{xfer}}}) \le 400\text{ m}$, enforcing $u_{\text{xfer}} > 0$ (upstream stops exist on $R_i$) and $v_{\text{xfer}} < K_j$ (downstream stops exist on $R_j$).
  - Instead of collapsing each corridor to just "first half / second half" or storing only a single edge pair, retain clean local-minimum hub candidates `(from_station_idx, to_station_idx, from_edge, to_edge, walk_distance_m, walk_time_s)`.
  - Ensure **identical** Layer-2 construction logic runs for both GCT-LM and every baseline (TopoScan, Markov, Spatial-BPE).

### 2.2 Online 3-Stage Triage (Fixes Pickup-Only Bug & Backward Transfers)
1. **Stage 1 — 1-Hop Direct Corridor:**
   - Match passenger $(O, D)$ to corridor $R_i$ **if and only if** $\exists$ boarding station $u_{\text{board}}$ within catchment of $O$, alighting station $v_{\text{alight}}$ within catchment of $D$, **and strict forward progression $u_{\text{board}} < v_{\text{alight}}$**.
   - **Remove** the legacy secondary check (`run_ridesharing_24hr_engine.py` lines 1414–1428) that labeled any passenger touching `S_p_pickup` on a trunk as `"direct"` without checking destination or direction.
2. **Stage 2 — 2-Hop Layer-2 Walking Transfer:**
   - Query transfer hubs $(R_i, u_{\text{xfer}}) \to (R_j, v_{\text{xfer}})$ where:
     - Leg 1 progresses strictly forward on $R_i$: $u_{\text{board}} < u_{\text{xfer}}$,
     - Leg 2 progresses strictly forward on $R_j$: $v_{\text{xfer}} < v_{\text{alight}}$, and
     - Total generalized 2-hop travel/walk time satisfies a rational circuity cap (e.g., $\le 1.8\times$ direct $T_{\text{ideal}}$, avoiding degenerate U-turns).
   - Select the hub minimizing generalized impedance (Leg-1 estimate + walk time + $\omega_{\text{transfer}}$ + Leg-2 wait estimate).
3. **Stage 3 — Fallback Pool:**
   - Unmatched requests enter the off-corridor point-to-point fallback pool.

### 2.3 True 2-Vehicle Execution State Machine in SUMO (`run_ridesharing_24hr_engine.py`)
Replace the current dead-code `p.raw["transfer_plan"]` with full multi-leg execution:
```text
waiting_leg1 ──(Veh A boards at O)──▶ onboard_leg1
  ──(Veh A drops at transfer_egress on R_i)──▶ walking_transfer (duration = walk_time_s)
  ──(arrives at transfer_access on R_j)──▶ waiting_leg2 (priority queue + cross-bin safety)
  ──(Veh B boards at transfer_access)──▶ onboard_leg2
  ──(Veh B drops at final D)──▶ walking_to_dropoff ──▶ completed
```
* **Critical Execution Safeguards:**
  - **Leg 1 Isolation:** While on Leg 1, `evaluate_subset` routes Vehicle A to `transfer_egress` (NOT final $D$). When Vehicle A traverses `transfer_egress`, the passenger is **deboarded** (NOT marked `completed`), Vehicle A's capacity seat is immediately freed, and the passenger enters `walking_transfer`.
  - **Leg 2 Re-entry & Priority:** Once `sim_time >= transfer_ready_time`, the passenger becomes `waiting_leg2` at `transfer_access` (on `hop2_trunk`) with a fresh Leg-2 pickup deadline and **priority weighting** in dispatch so mid-journey passengers are not abandoned during 30-minute bin rollovers (even if `hop2_trunk` belongs to the previous bin's overlay).
  - **Leg 2 Timeout Accounting:** Track Leg-2 failures separately (`transfer_leg2_stranded`) rather than silently dropping or double-counting trips.
  - **Explicit Transfer Telemetry:** Record `transfer_leg1_done`, `transfer_completed_2hop`, `transfer_leg2_stranded`, `mean_transfer_walk_m`, and `mean_transfer_wait_s` in `metrics_per_bin*.csv/.json` and `simulation_summary_*.md`—enabling a clean live SUMO ablation comparing **GCT-LM (1-Hop Only)** vs. **GCT-LM + Layer-2 Transfer**.

---

## 3. Unified Dynamic Soft-Route Equilibrium Balancing ($\Omega_k$)

> **Design Goal:** Unify vehicle balancing directly around soft routes and each soft route's demand index $\hat{D}_k^{\text{index}}$ via $\Omega_k(t)$ so the fleet keeps corridors balanced (no starved undersupplied corridors; oversupply is acceptable locally only when no undersupplied corridors need help). Because the corridor demand index smoothly transitions across 30-min bins, rebalancing becomes **implicitly anticipatory** from the already-trained soft-route data—without maintaining or claiming a separate "predictive" module.

### 3.1 Removing the Broken Separate Predictive Module
* Retire the separate `PredictiveDispatcher` mode (`predictive_dispatch.py` had two bugs: raw list-index blending `priors_b[tidx]` vs `priors_next[tidx]` where `tidx` refers to different streets in adjacent bins, and blind `active_supplies[k]` counting only patrols instead of the whole fleet).
* Instead, compute a **spatially matched** demand index directly when generating/loading soft routes (`dynamic_soft_routes*.json` / accompanying metadata):
  - Store each corridor's historical demand index $w_{b,k}$ (normalized expected demand share from training data).
  - Precompute each corridor $R_{b,k}$'s spatial alignment to the next bin's corridors $\{R_{b+1,m}\}$ (via Jaccard / catchment overlap) to obtain a spatially consistent incoming demand index $\tilde{w}_{b+1,k}$—fixing the index-mismatch bug.
  - Smoothly blend $w_{b,k} \to \tilde{w}_{b+1,k}$ over the trailing lookahead portion of each 30-min bin so demand weights evolve continuously at bin boundaries.

### 3.2 Live Equilibrium Index $\Omega_k(t)$ & Asymmetric Donor-to-Deficit Rules
At every 30-second dispatch step:
1. **True Effective Supply $S_k^{\text{eff}}(t)$:** Count **all** active vehicles serving, cruising, en-route rebalancing, or virtually parked along corridor $k$ (weighted by remaining seat availability), **never** just patrol vehicles.
2. **Blended Effective Demand $D_k^{\text{eff}}(t)$:** Combine current unassigned waiting demand on corridor $k$ with the smooth corridor demand index $\hat{D}_k^{\text{index}}(t)$:
   $$D_k^{\text{eff}}(t) = D_k^{\text{live}}(t) + \kappa \cdot \hat{D}_k^{\text{index}}(t), \qquad \Omega_k(t) = \frac{D_k^{\text{eff}}(t) - S_k^{\text{eff}}(t)}{D_k^{\text{eff}}(t) + S_k^{\text{eff}}(t) + \epsilon} \in [-1, +1]$$
3. **Asymmetric Rebalancing Policy:**
   - **Identify Deficit & Donor Sets:**
     - Undersupplied corridors: $\mathcal{U}(t) = \{k : \Omega_k(t) > \theta_{\text{under}}\}$ (e.g., $+0.15$).
     - Oversupplied donor pools: $\mathcal{O}(t) = \{j : \Omega_j(t) < -\theta_{\text{donor}}\}$ (e.g., $-0.15$) plus idle off-corridor vehicles.
   - **Rule A (Zero Waste When Balanced):** If $\mathcal{U}(t) = \emptyset$ (no corridor is undersupplied), **do not move any vehicles**. Oversupplied vehicles remain virtually parked off-road with zero empty VKT.
   - **Rule B (Never Steal From Busy Corridors):** Rebalancing dispatches pull idle/parked vehicles **strictly from $\mathcal{O}(t)$** (or off-corridor idle vehicles) and stop pulling from donor $j$ once $\Omega_j(t)$ approaches $0$. During citywide saturation (when all corridors are busy), zero vehicles are pulled away from waiting riders.
   - **Rule C (Reachability Gate & Zero Herding):** Dispatch a donor $v$ to deficit corridor $k \in \mathcal{U}(t)$ only if estimated ingress transit time $\le T_{\max}$ (e.g., 600 s). Immediately increment $S_k^{\text{eff}}(t)$ upon dispatch so subsequent vehicles see the updated $\Omega_k(t)$ and distribute proportionally across deficits rather than herding to one corridor.
   - **Rule D (Clean Re-Parking):** When a rebalanced vehicle finishes traversing corridor $k$ without boarding a rider, it immediately re-enters Virtual Parking at $k$ (zero cruising bloat).

---

## 4. Harmonized Experimental Protocol, Baselines & Physical Metrics

### 4.1 Eliminate 10% vs. 100% Parameter & Unit Drift (BH-9)
Every campaign and initializer must share **one identical set of definitions**:
* **Request Unit:** **`1 original taxi trip = 1 ride request`** (standard Alonso-Mora et al. convention). Remove `expand_passengers()` / `group_id` splitting so multi-passenger families in the same yellow cab do not artificially inflate pooled vehicle occupancy.
* **Catchment & Walk Parameters:** `L_MAX_CAP = 500.0 m` everywhere (matching paper claims); consistent `BETA_DECAY = 1.71`, `WALK_SPEED_MEAN = 1.24 m/s`.
* **Geographic Boundary & Graph Snapping:** Use a clean, config-driven polygon boundary file (replacing both the hardcoded Manhattan polygon and the coarse 100% bbox that leaked NJ/Brooklyn/Queens trips) and snap strictly to **LSCC drivable nodes** with **network shortest-path `T_ideal`** everywhere (no Euclidean `T_ideal` shortcut).
* **Honest Coverage Tier Naming (BH-2):** Define `Cov60%..Cov100%` accurately as **Normalized Arterial Coverage Tiers** (% of the maximum coverable corridor pool achieved by 28 trunks/bin), while explicitly reporting **both** the relative tier % and the absolute citywide demand coverage % in every table.

### 4.2 Fair, Non-Confounded Baseline Suite (BH-7, BH-8)
* **Offline Corridor Discovery Comparison:**
  1. `TopoScan (Full)`
  2. `TopoScan (Matched-M)` (same corridor count per bin as GCT-LM via greedy set cover)
  3. `Spatial-BPE` (non-neural adjacent-edge merging baseline)
  4. `1st-Order Markov + Constrained Beam Search` (identical beam search & set cover, replacing Transformer with empirical time-binned transition matrix)
  5. `GCT-LM (Proposed)`
* **Live 24-Hour SUMO Benchmark Matrix (Multi-Seed `--seed` / Multiple Test Days):**
  1. `No-Corridor Point-to-Point Pooling` (`soft_routes = {}`, standard RTV-style pooling inside the identical SUMO engine)
  2. `Matched-M TopoScan` (eliminates trunk-count dilution confound)
  3. `1st-Order Markov + Beam Search` (isolates value of deep sequence modeling in live SUMO)
  4. `GCT-LM (1-Hop Only)` (isolates corridor quality without transfers)
  5. `GCT-LM + Layer-2 Transfer` (isolates live 2-hop transfer gain)
* **Scale & Sensitivity:**
  - Fleet scaling (`300 / 400 / 500` vehicles), normalized coverage tiers (`60%–100%`), pooling subset size (`k=3` vs. `k=4`), **15 s curb dwell-time sensitivity**, and at least **1 head-to-head baseline comparison at large scale** (4,000 vehicles / 100% demand—or 50% / 2,000 vehicles if 12 GB RAM ceiling dictates—tested via the 5-min dry-run).

### 4.3 Physical ITS Metrics (Replacing Opaque `Total System Cost`)
De-emphasize the arbitrary weighted `Total System Cost` ($\lambda = 50$ accounts for ~83% of the number and triple-counts rejections). Report standard, verifiable ITS KPIs:
* **Throughput & Service:** Completed Requests, Service Rate (%), Timeout Rejections, Evacuation/Deadlock Count.
* **Distance & Efficiency:** Total Fleet VKT (km), Empty/Deadhead VKT (km & %), **Vehicle-km per Passenger-km**, Mean Serving Occupancy (requests/veh).
* **Passenger Experience:** Wait Time (Mean, Median, P95), In-Vehicle Travel Time (Mean, P95), Detour Ratio ($t_{\text{in-veh}} / T_{\text{ideal}}$), Total Walk Distance (m), plus full Layer-2 Transfer KPIs (`transfer_leg1_done`, `transfer_completed_2hop`, `transfer_leg2_stranded`, `mean_transfer_walk_m`, `mean_transfer_wait_s`).
* **Engine & Physics Integrity:** Mean Dispatch Compute Time per 30 s step (ms), Total SUMO Teleports, Virtual Parking share (%).

---

## 5. Deferred Items (Explicitly Out of Current Scope)
* **Paper Template & Manuscript Writing:** Deferred until verified experimental outputs are generated and inspected.
* **Second Non-Grid Map (e.g., Porto Taxi Real GPS):** Code stays map-generic now, and the second-map experiment will be added after all Manhattan campaigns complete if time permits before December 31.
