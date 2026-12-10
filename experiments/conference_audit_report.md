# Conference Readiness & "Black Holes" Audit: `SUMO_LMC` (GCT-LM)

**Project Audited:** Soft Route-Based Ridesharing / Corridor Discovery via Graph-Constrained Trajectory Language Model (`GCT-LM`) & Dual Transfer Overlay  
**Advisor Context:** Prof. Manish Chaturvedi (DA-IICT; prior lineage in IEEE ITSC, COMSNETS 2022 *"A Multi-modal Ride Sharing Framework for Last Mile Connectivity"*, IEEE T-ITS)  
**Audit Scope:** Full forensic review of neural architecture (`src/sumo_lmc/gct_lm/`), TopoScan baseline, Layer-2 transfer router, 4,290-line SUMO/TraCI simulation engine, all 6 experimental campaigns (60 runs), and Dec 2026 presentation/handbook claims.

> [!CAUTION]
> **Blunt Peer-Reviewer Verdict Today: Borderline Reject / Clear Reject at Tier-A Venues (IEEE ITSC, IV, COMSNETS Main Track, SIGSPATIAL, AAAI) — Fixable into a Strong Accept in ~2–3 Weeks.**  
> You have put serious engineering effort into a genuinely compelling core idea (offline graph-constrained sequence modeling $\to$ $\mathcal{O}(1)$ corridor lookup tables governing live SUMO pooling and virtual parking across 300k–400k daily trips). **However, there are 5 fatal code-vs-claim mismatches and 6 major experimental blind spots** that a meticulous Reviewer #2 will catch immediately—several without even looking at your code, simply by cross-checking numbers across your own tables and equations.

---

## Executive Risk Map: The 14 Black Holes

```mermaid
flowchart TD
    Root["SUMO_LMC Conference Submission Audit"] --> T1["Tier 1: Fatal Code vs. Paper Contradictions (Desk / Instant Reject)"]
    Root --> T2["Tier 2: Experimental & Baseline Gaps (Major Reviewer Pushback)"]
    Root --> T3["Tier 3: SUMO Physics & Positioning Flaws (Domain Credibility)"]

    T1 --> BH1["BH-1: 2-Hop Walking Transfer is a No-Op in SUMO"]
    T1 --> BH2["BH-2: Cov60%-100% Covers 30%-50% of Demand (Table Contradiction)"]
    T1 --> BH3["BH-3: Harmonic Time Formula Breaks Midnight Periodicity"]
    T1 --> BH4["BH-4: Vehicles Route via Free A*, Not Along Soft Routes"]
    T1 --> BH5["BH-5: Missing BOS Token & Unmasked Training vs. Architecture Diagram"]

    T2 --> BH6["BH-6: Dijkstra Tautology & Misleading Perplexity = 1.70 Claim"]
    T2 --> BH7["BH-7: Missing Baselines (No-Corridor Pooling, Markov, Spatial-BPE)"]
    T2 --> BH8["BH-8: Zero Baselines & 3 Crashed Runs in 100% Demand Campaign"]
    T2 --> BH9["BH-9: Silent Unit & Parameter Drift Between 10% and 100% Runs"]
    T2 --> BH10["BH-10: Single Seed (42), 2 Test Days, Blizzard Noise & No Ablations"]

    T3 --> BH11["BH-11: 'System Cost' Triple-Counts Rejections (83% is 50 x N_rej)"]
    T3 --> BH12["BH-12: Zero Background Traffic, Instant Boarding & Unlimited Curb Parking"]
    T3 --> BH13["BH-13: 'Last-Mile Connectivity' Title vs. Zero Public Transit Hubs"]
    T3 --> BH14["BH-14: Predictive Dispatch Index-Mismatch Bug & Single-City Overclaiming"]
```

---

## Tier 1: Fatal Code-vs-Claim Contradictions ("Instant Reject" Red Flags)

These are discrepancies where **what the paper/slides state mathematically or operationally does not match what the Python/SUMO code actually executes**, or where **two tables in your own presentation contradict each other**.

### BH-1. The "Layer-2 Walking Transfer" Is a Dead-Code No-Op in Live SUMO
* **What your slides & handbook claim:** Layer-2 Transfer Graphs are co-headlined in the title. Slide 11 and [GCT_LM_Comprehensive_Handbook.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/GCT_LM_Comprehensive_Handbook.md#L483-L498) state that 2-hop passengers *"board Vehicle 1 on $R_a$, alight at transfer egress, walk $\le 400\text{ m}$ across the block, and are dynamically intercepted by an oncoming Vehicle 2 on Corridor $R_b$."* The multi-hop passenger state machine (`waiting_1 -> onboard_1 -> walking_transfer -> waiting_2 -> onboard_2`) was planned in [nov7_discussions.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/nov7_discussions.md#L220).
* **What the code actually does:** That state machine was **never implemented**. In [run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L1452-L1464) (and [03_run_ridesharing.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/scripts/03_run_ridesharing.py#L1426)), `p.raw["transfer_plan"]` is written to a dictionary and **never read anywhere in the entire 4,290-line simulation engine**. The passenger is simply appended to `trunk_passengers[t_orig]`, and `evaluate_subset` ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L990-L995)) routes **a single vehicle** directly from their origin to their final destination (`S_p_dropoff`). **Zero passengers ever switch vehicles or walk between corridors in SUMO.**
* **How a reviewer catches this *without* reading your code:**
  1. Your offline reachability table claims Layer-2 transfers add **+27.4% demand** ($50.0\% \to 77.4\%$), yet your live simulation tables ([SIMULATIONS_PAST_4_DAYS.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/SIMULATIONS_PAST_4_DAYS.md#L73-L80), [FLEET4000_100PCT_COMPARISON.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_100pct_fleet4000/FLEET4000_100PCT_COMPARISON.md#L18)) show **only 0.4%–1.1% transfers** (~170 trips out of 35,000!).
  2. Backup Slide B2 claims Cov90% crosses a "2D percolation threshold" (+80.5% transfer links), yet live transfers across Cov60%, Cov70%, Cov80%, Cov90% are **170, 178, 173, 172**—completely flat!
* **Three additional bugs in the triage & offline transfer census:**
  1. In [run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L1414-L1428), the "secondary check" tags **any** passenger whose *pickup* (`S_p_pickup`) touches a trunk edge as `routing_mode = "direct"` **without checking their destination or direction of travel at all**—so perpendicular/reverse trips get mislabeled `"direct"` and never reach the transfer block.
  2. Lines 1372–1373 & 1435–1438 only check `trunk[0]` (first edge) and `trunk[-1]` (last edge) instead of intermediate corridor stops.
  3. Offline 2-hop reachability in [benchmark_comparison.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/benchmark_comparison.py#L195-L208) and [transfer_overlay.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/transfer_overlay.py#L170-L196) never checks directional progression along each leg (`board_stn < transfer_out_stn` on $R_1$ and `transfer_in_stn < alight_stn` on $R_2$), counting physically backward rides as "covered," while TopoScan's overlay builder ([train_soft_routes.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/train_soft_routes.py#L254-L278)) checks all-to-all edges instead of downstream-to-upstream halves.
* **Required Fix:** Either **(Option A — Recommended if submitting soon)** drop "2-Hop Vehicle-Switching Transfers" as a headline live-SUMO claim and frame $\mathcal{G}_{\text{transfer}}$ strictly as an offline network connectivity analysis / future extension, OR **(Option B — Stronger paper)** actually implement 2-leg passenger splitting in `run_ridesharing_24hr_engine.py` (when Vehicle 1 drops passenger $p$ at `transfer_egress`, spawn leg-2 request $p^{(2)}$ at `transfer_access` after `walk_time_s`, and fix lines 1395–1465 to check multi-station forward progression).

---

### BH-2. The "Cov60%–Cov100% Demand Coverage" Internal Table Contradiction
* **The contradiction across your own slides:**
  * Slide 13 & Slide 20 state that Greedy Set Cover selects corridors to cover **60%, 70%, 80%, 90%, 95%, and 100% of passenger demand** (`Cov60%` $\approx 7$ trunks $\dots$ `Cov100%` $= 28$ trunks).
  * Slide 17 (and [gct_vs_toposcan_benchmark.json](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_vs_toposcan_benchmark.json#L132)) states that **all 28.0 corridors/bin combined achieve only 50.0% Direct 1-Hop Demand Coverage** (48.8% on weekends).
  * **Reviewer #2's obvious question:** *"How can 7 corridors cover 60% of demand and 28 corridors cover 100% of demand when Table 1 says all 28 corridors only cover 50.0% of demand?!"*
* **Root cause in code:** Look at [generate_calibrated_coverage_tiers.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/tools/generate_calibrated_coverage_tiers.py#L161-L171):
  ```python
  max_trips = len(cum_covered)          # <-- ~50% of bin_trips, NOT total bin_trips!
  target = max_trips * (pct / 100.0)
  ```
  `Cov60%..Cov100%` was computed as **60%..100% of GCT-LM's *maximum coverable pool* (`cum_covered`)**, NOT 60%..100% of total city demand! Thus `Cov60%` actually covers **~30% of total demand**, `Cov80%` covers **~40%**, and `Cov100%` covers **~50%** (all 28 trunks).
* **Required Fix:** Rename and define the tiers honestly in the paper as **Relative Corridor Budget / Normalized Coverage Tiers ($\eta \in \{60\%, 70\%, 80\%, 90\%, 95\%, 100\%\}$ of maximum 28-corridor arterial coverage)**, and report *both* relative tier % and absolute citywide 1-hop demand coverage % ($30\% \to 50\%$). Zero re-simulation needed if defined accurately!

---

### BH-3. Mathematical Bug in `HarmonicTimeEmbedding`: Midnight Continuity Is Broken
* **What is claimed:** [GCT_LM_Comprehensive_Handbook.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/GCT_LM_Comprehensive_Handbook.md#L268-L283) and Slide 8 claim circular continuity across the 48 diurnal bins: *"Because $\sin(0) = \sin(2\pi)$, Bin 47 (23:30) smoothly loops back into Bin 0 (00:00 Midnight) with no discontinuity."*
* **What the equation & code actually compute:** In [model.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/model.py#L27):
  $$\theta(b, i) = \frac{2\pi \cdot b \cdot (i/2 + 1)}{48 \cdot (d_{\text{model}}/2)}, \quad \frac{d_{\text{model}}}{2} = 128$$
  Plugging in $b = 48$ (which must equal $b = 0$ mod $2\pi$ for 24-hour circularity!) yields $\theta(48, i) = \frac{2\pi k}{128}$ for $k = i/2 + 1 \in \{1, \dots, 128\}$.
  * **127 out of 128 frequency pairs are fractional sub-harmonics** whose period is $\frac{128}{k}$ days, **not** 24 hours!
  * At $k = 64$ ($i = 126$), Bin 0 has $\cos(0) = +1.0$, whereas Bin 47 (23:30) has $\cos(\frac{47}{48}\pi) \approx -0.998$—**diametrically opposite ends of the unit circle (maximum possible discontinuity at midnight!)**.
  * Furthermore, lines 33–34 copy this table into an unconstrained `nn.Embedding(48, 256)` whose weights drift freely under AdamW updates and weight decay, losing any harmonic guarantee.
* **Required Fix:** Fix the Fourier basis in [model.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/model.py#L25-L35) to use **integer diurnal harmonics** $\theta_k(b) = \frac{2\pi k b}{48}$ for $k \in \{1, \dots, K\}$ (e.g., $K=16$ harmonics $\to \mathbb{R}^{32}$ projected via a learned `nn.Linear(32, 256)`), so $f(b + 48) \equiv f(b)$ holds **identically throughout training**. Retraining takes 3.2 minutes on your GPU.

---

### BH-4. Conceptual-vs-Code Mismatch: Vehicles Do Not Cruise Along Soft Routes During Service
* **What is claimed:** Slide 3 & Speaker Notes state: *"Passengers walk up to 500 m to a main avenue, hop into a shared vehicle cruising smoothly along that corridor... Vehicles stay on major avenues instead of detouring down every side street."*
* **What the code actually does:**
  1. Passenger candidate stops `S_p_pickup` and `S_p_dropoff` ([initialize_24hr_state.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/initialize_24hr_state.py#L198-L199)) are just the 15 nearest road nodes within 450 m (or 10 nodes within 800 m in 100% runs) of the passenger's origin/destination—**they are NOT restricted to edges on the Soft Route**! In `build_reduced_stop_choices` ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L896-L901)), the engine sorts by `walk_pick` and keeps only the **2 closest doorstep nodes** (`walk_pick` $\approx 20\text{--}80\text{ m}$), completely ignoring whether those stops lie on the corridor!
  2. Once matched, `stitch_route_through_waypoints` ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L1122-L1126)) routes the vehicle point-to-point through those doorstep waypoints using SUMO's A* shortest-travel-time router.
  3. Even idle patrolling vehicles ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L2700-L2710) and [predictive_dispatch.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/predictive_dispatch.py#L426)) are only given `[target_edge, terminus_edge]` (2 endpoints) rather than intermediate corridor via-edges, letting SUMO A* pick whatever path it prefers.
* **Required Fix:** In the paper, **accurately describe how Soft Routes enter the dispatch engine**: they serve as **macroscopic spatial-decomposition channels** that (i) partition the $\mathcal{O}(V \times P)$ matching graph into localized corridor pools, (ii) govern per-corridor disequilibrium ($\Omega_k$) Pigouvian subsidies and Virtual Parking thresholds, and (iii) anchor idle patrol ingress/egress vectors—while allowing micro-routing flexibility within the catchment buffer. (Or, if you want true avenue-locked "virtual bus" stops, filter or prioritize `S_p_pickup`/`S_p_dropoff` choices that lie on `_trunk_edge_index`!)

---

### BH-5. Three Train-vs-Inference Bugs in GCT-LM (`[BOS]` Omission, Unmasked Training Loss, Length Normalization)
1. **Missing `[BOS]` & Off-by-1 Positional Shift at Beam Search:** During training ([dataset.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/dataset.py#L128-L138)), every sequence is `[BOS, e_1, e_2, ..., EOS]`, so position `0` is **exclusively `BOS_TOKEN`** and `e_1` is always at position `1`. During extraction ([beam_search.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/beam_search.py#L71)), `beams = [(0.0, [seed_token])]` omits `BOS_TOKEN`, placing `seed_token` at `pos=0` (an out-of-distribution position never seen for any road token during training!) and shifting all subsequent `pos_embed` indices by $-1$.
2. **Architecture Diagram vs. `compute_loss` Mismatch:** Slide 9 shows `+ Graph Mask M_topo` inside the forward pass before Softmax, but [model.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/model.py#L129-L140) computes cross-entropy loss over **all 10,140 unmasked tokens** during training and validation, applying $\mathbf{M}_{\text{topo}}$ *only* during beam search ([beam_search.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/beam_search.py#L99-L101)). Clarify in the paper whether training is full-vocabulary NTP with inference-time logit masking (or mask during training too and compare!).
3. **Seed Probability Ignored:** Because `extract_corridor` starts from `score = 0.0` given `seed_edge`, corridors are ranked during Greedy Set Cover solely by geometric demand coverage (`coverage_count`), not by sequence probability—meaning any seed among the top 60 produces 1 deterministic beam path regardless of how rare that seed is relative to others.

---

## Tier 2: Experimental, Baseline & Statistical Black Holes

Even after fixing Tier 1, conference reviewers judge a paper on **whether the experiments prove the central scientific claim against fair, strong baselines**. Right now, these 5 gaps are wide open.

### BH-6. The "Dijkstra Tautology" & Misleading Perplexity = 1.70 Argument
* **The logical trap:** On Slide 5 and in [GCT_LM_Comprehensive_Handbook.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/GCT_LM_Comprehensive_Handbook.md#L112), you motivate GCT-LM by arguing that TopoScan breaks when *"taxis take a 1-block detour around a double-parked truck or alternate between parallel avenues to avoid congestion."* Yet on Slide 6 (and Backup B3), you admit that **100% of training trips were reconstructed using static-length Dijkstra shortest paths** ([dataset.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/dataset.py#L118-L126))!
  * Static Dijkstra is **100% deterministic**: between any two edges $(e_A, e_B)$, Dijkstra *never* takes a random 1-block detour around a double-parked truck!
  * **Why TopoScan *actually* fragments on Dijkstra trips:** Real trips have staggered $(O, D)$ endpoints along an avenue (Trip 1 enters at 14th St and exits at 42nd St; Trip 2 enters at 23rd St and exits at 59th St; Trip 3 enters from a cross-street at 34th St). TopoScan requires $\ge \alpha$ trips to contain the *entire* unbroken corridor from start to finish, so support decays as length grows. Autoregressive modeling stitches overlapping local segments ($14\text{th}\to 42\text{nd} + 23\text{rd}\to 59\text{th} \implies 14\text{th}\to 59\text{th}$)! **Use this true mathematical explanation instead of the false "double-parked truck" story!**
* **The Perplexity = 1.70 trap:** Claiming *"Out of 10,140 roads, Val PPL = 1.70 narrows choices from 10,140 to 1.7"* will irritate ML/graph reviewers. In your Manhattan SUMO graph ([topo_mask.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/topo_mask.py#L68-L70)), the physical out-degree of a road edge is only **~2.2 turns** (plus `[EOS]` $\approx 3.2$; many mid-avenue segments have out-degree 1 or 2!). Even a **memoryless uniform guess over legal turns** gets PPL $\approx 2.2\text{--}3.2$! You must report the perplexity of a **1st-order Markov transition baseline** alongside GCT-LM's 1.70 to prove what multi-step Transformer context actually adds.

---

### BH-7. Weak / Confounded Baseline Suite (Only Internal "TopoScan")
Comparing an 8.44M-parameter Transformer *only* against your own internal greedy script (`TopoScan`)—and comparing **28 GCT-LM trunks/bin against 49.2 TopoScan trunks/bin** in Campaign 1 (confounding corridor quality with fleet dilution across $1.75\times$ more trunks!)—will draw major reviewer criticism.

| Missing Baseline | Why Reviewers Will Demand It | Effort to Add |
| :--- | :--- | :---: |
| **1. Pure Point-to-Point Pooling (No Soft Routes / Alonso-Mora RTV style)** | Proves that **Soft Routes as a paradigm** actually improve throughput, VKT, or dispatch CPU runtime over standard door-to-door pooling in the *exact same* SUMO engine (`_dynamic_soft_routes = {}`). Currently **never tested in 24-hr runs**! | **Low** (pass empty `{}` soft routes to existing engine) |
| **2. 1st / 2nd-Order Markov Chain + Identical Constrained Beam Search** | Answers the #1 ML reviewer attack: *"Do you really need an 8.44M Causal Transformer, or does an empirical time-binned transition matrix $P(e_{t+1}\mid e_t, b, d)$ + Beam Search + Greedy Set Cover produce the same avenues?"* | **Very Low** (~60 lines of Python, <1 min runtime) |
| **3. Spatial-BPE (or Trajectory Clustering: TRACLUS / Spectral)** | You already designed **Spatial-BPE** in [Proposed_NLP_SoftRoutes_Summary.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/Proposed_NLP_SoftRoutes_Summary.md#L107) as a non-neural token-merging baseline, then never benchmarked it! | **Low** (~80 lines of Python) |
| **4. Trunk-Count-Matched TopoScan ($M = 12$ and $M = 28$ trunks/bin)** | Eliminates the confound that TopoScan lost in Campaign 1 merely because 300 vehicles were diluted across 49.2 trunks vs. GCT-LM's 12–28 trunks. | **Trivial** (slice top-$M$ greedy set cover trunks from `dynamic_soft_routes_toposcan.json`) |

---

### BH-8. Zero Baselines & 3 Crashed Runs in Campaign 6 (100% Demand, 4,000 Vehicles)
* Look at [SIMULATIONS_PAST_4_DAYS.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/SIMULATIONS_PAST_4_DAYS.md#L160-L180) and [FLEET4000_100PCT_COMPARISON.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_100pct_fleet4000/FLEET4000_100PCT_COMPARISON.md#L9-L40):
  1. **Zero baselines at city scale:** Neither TopoScan nor No-Corridor Point-to-Point was run at 100% demand / 4,000 vehicles! You cannot claim GCT-LM enables city-scale 91% service if you don't show what TopoScan or unpartitioned dispatch achieves (or how badly unpartitioned $\mathcal{O}(V \times P)$ slows down) at 4,000 vehicles.
  2. **3 of 16 matrix cells crashed mid-simulation (`Pending` / `Interrupted`):** `tuesday_cov95_k4` (stopped at $t=69{,}300\text{ s}$), `saturday_cov95_k4` ($t=55{,}170\text{ s}$), and `saturday_cov100_k4` ($t=72{,}210\text{ s}$). That is why Slides 21–22 quietly switched to presenting **`k=3`** instead of `k=4`, even though Slide 20 just finished arguing `k=4` is superior!
  3. **Narrative contradicts table numbers:** [FLEET4000_100PCT_COMPARISON.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_100pct_fleet4000/FLEET4000_100PCT_COMPARISON.md#L39) claims `k=4` outperforms `k=3` at 100% demand, yet in the table right above it, `k=4` served *fewer* trips on Tuesday Cov80% (`292,680` vs `292,942`) and *1,651 fewer* trips on Saturday Cov90% (`345,560` vs `347,211`).
  4. **Summary table parsing bug:** [SIMULATIONS_PAST_4_DAYS.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/SIMULATIONS_PAST_4_DAYS.md#L117-L179) prints `0 (0.0%)` for Direct/Transfer/Fallback across all 40 runs of Campaigns 5 & 6—do not copy those zeroes into any paper table!

---

### BH-9. Silent Demand-Unit & Parameter Drift Between 10% (Campaigns 1–5) and 100% (Campaign 6)
Comparing [extract_24hr_trips_feb.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/extract_24hr_trips_feb.py#L66-L88) + [initialize_24hr_state.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/initialize_24hr_state.py#L56-L64) against [extract_100pct_trips_feb.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/tools/extract_100pct_trips_feb.py#L36-L54) + [initialize_100pct_state.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/tools/initialize_100pct_state.py#L38-L43) reveals **four undocumented experimental inconsistencies**:

| Parameter / Processing Step | Campaigns 1–5 (10% Demand, 300–500 Veh) | Campaign 6 (100% Demand, 4,000 Veh) | Slides / Paper Claim |
| :--- | :--- | :--- | :--- |
| **Multi-Passenger Taxi Rows (`passenger_count`)** | **Expanded** into $n$ separate 1-seat requests with shared `group_id` (30,470 trips $\to$ 49,525 requests) | **Unexpanded** (1 taxi trip = 1 request; `passenger_count` ignored; 325,027 trips = 325,027 requests) | Never disclosed that "request" means two different units! |
| **Max Walk Cap (`L_MAX_CAP`)** | **450.0 m** (`WALK_BASELINE = 150 m`, `BETA_DECAY = 1.71`) | **800.0 m** (`WALK_BASELINE = 100 m`, `BETA_DECAY = 1.0`) | Claims **500 m** everywhere! |
| **Geographic Filter** | Tight 22-vertex `MANHATTAN_POLYGON` | Coarse bounding box `[-74.02, -73.91] x [40.70, 40.88]` (**leaks New Jersey, Brooklyn & Queens trips**, snapping them across rivers onto Manhattan edges!) | Claims strict Manhattan filtering |
| **`T_ideal` & Node Snapping** | A* network shortest path; SCC-only KD-Tree | Straight-line **Euclidean** distance ($\sim 30\%$ shorter than Manhattan L1 grid!); non-SCC KD-Tree | Claims network shortest path |

> [!WARNING]
> **Watch out for the `group_id` Occupancy Inflation Artifact in Campaigns 1–5!**  
> In NYC Yellow Taxi data, raw unpooled taxis *already* carry **1.67 passengers/trip** (couples, families, friends traveling together; see [daily_trip_and_passenger_counts.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/daily_trip_and_passenger_counts.md#L21)). In Campaigns 1–5, `expand_passengers()` splits a family of 3 into 3 separate requests at the exact same origin/destination/second, and `sample_subsets()` ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L744-L765)) gives **First Priority** to re-bundling same-OD groups—or worse, trims a family of 3 to `remaining_cap` (splitting a child/partner into a different car!). A transportation reviewer (familiar with Alonso-Mora et al., *PNAS* 2017, where 1 CSV trip = 1 request) will ask: *"How much of your 2.2 riders/vehicle occupancy is genuine cross-party ride-pooling vs. just re-grouping passengers who were already in the same Yellow Taxi?"* Report **parties/requests per vehicle** alongside **seats occupied**!

---

### BH-10. Zero Multi-Seed Runs (`seed=42`), Zero Component Ablations, and Weather Anomalies
1. **Single Seed Across All 60 Runs:** Your own July audit ([code_audit_report.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/code_audit_report.md#L33-L48)) flagged hardcoded `RANDOM_SEED = 42` as Critical Issue #1, yet [run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L203) still hardcodes `RANDOM_SEED = 42` with no `--seed` CLI flag! Because `sample_subsets`, `P_walk`, and patrol target choices are stochastic, reporting a $+2.4\%$ service gain from $N=1$ seed on 2 days without mean $\pm$ std across $\ge 3\text{--}5$ seeds (or across 4 Tuesdays + 4 Saturdays in Feb 2016) invites immediate statistical rejection.
2. **Weather Outliers in Training & Test Sets:**
   * **Jan 23–24, 2016 (Winter Storm Jonas):** Historic NYC blizzard with a citywide travel ban (78k trips vs 411k normal; [daily_trip_and_passenger_counts.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/daily_trip_and_passenger_counts.md#L99-L100)), included in `JAN_2016_WEEKEND_DAYS` ([dataset.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/dataset.py#L31)).
   * **Feb 13, 2016 (Test Saturday):** Valentine's Day weekend + NYC extreme cold weather advisory (-1°F windchill overnight). Testing on *multiple* February weekdays/weekends eliminates any "cherry-picked day" suspicion.
3. **Zero GCT-LM Component Ablations:** With a **3.21-minute** GPU training time, there is no excuse not to include an ablation table isolating: (a) Harmonic Time vs. One-Hot Time vs. No Time, (b) Day-Type Conditioning vs. None, (c) Transformer Depth/Context ($L=80$ vs. $L=2$ vs. $L=1$ Markov), and (d) Beam Search Length Penalty ($\gamma \in \{0.0, 0.5, 0.7, 1.0\}$) & Jaccard threshold.

---

## Tier 3: SUMO Simulation Realism, Metrics & Positioning Black Holes

### BH-11. `Total System Cost` Triple-Counts Rejections (83% of the Number Is Just $50 \times N_{\text{rejected}}$)
Look closely at Backup Slide B4 and Campaign 1 Tuesday ([GCT_LM_Presentation.tex](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/presentation/GCT_LM_Presentation.tex#L875-L910)):
* Formula: $C_{\text{total}} = C_{\text{veh\_dist}} + C_{\text{assign}} + \lambda \cdot N_{\text{rejected}}$ with $\lambda = 50.0$ ([initialize_24hr_state.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/initialize_24hr_state.py#L52)).
* On Tuesday:
  * **TopoScan:** $N_{\text{rejected}} = 15{,}469 \implies \lambda N_{\text{rejected}} = \mathbf{773{,}450}$ out of $919{,}164.4$ (**84.1% of total cost!**). Non-rejection operational cost $= 145{,}714.4$.
  * **GCT-LM:** $N_{\text{rejected}} = 14{,}292 \implies \lambda N_{\text{rejected}} = \mathbf{714{,}600}$ out of $860{,}998.1$ (**83.0% of total cost!**). Non-rejection operational cost $= 146{,}398.1$ (higher total because it served $+1{,}179$ more trips; $4.16$ vs. $4.28$ per completed trip).
  * Notice that $\Delta(\lambda N_{\text{rejected}}) = -58{,}850$, while $\Delta C_{\text{total}} = -58{,}166.3$!
* **Why reviewers hate this:** Presenting "+1,179 Completed Trips", "-1,177 Rejections", and "-6.3% System Cost" as three separate headline wins is **triple-counting the exact same metric**, using arbitrary uncalibrated weights ($\alpha=1, \beta=0.001, \gamma=1, \mu=1.5, \lambda=50$).
* **Required Fix:** Decompose cost into physical transportation KPIs that every ITS reviewer trusts: **Total VKT (km), Empty/Deadhead VKT (%), Vehicle-km per Passenger-km, Service Rate (%), Mean / Median / P95 Wait Time (s), Mean / P95 Detour Ratio, Mean Walk Distance (m), and Mean Dispatch Step Compute Time (ms)**.

---

### BH-12. SUMO Physical Realism Gaps (Zero Background Traffic, Instant 0s Boarding, Unlimited Curb Virtual Parking)
Transportation simulation reviewers (especially at IEEE ITSC, IV, TRB, and COMSNETS—remember Prof. Chaturvedi's 2016 SUMO traffic realism paper!) scrutinize simulator physics:
1. **Zero Background Traffic:** `start_sumo()` ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L332-L351)) injects **zero non-fleet background vehicles**. At 300 vehicles on 10,137 Manhattan edges (0.03 cars/edge!), streets operate at near-free-flow speed limit unless 4,000 fleet cars self-congest. You must state this explicitly (and ideally run a sensitivity check with SUMO `--speed-factor` / background traffic scaling or empirical TLC travel-time validation!).
2. **Unlimited Instantaneous "Virtual Parking" on Any Road Edge:** `traci.vehicle.remove(vid)` and `traci.vehicle.add(..., departPos="free", departSpeed="max")` assumes every edge in Manhattan—including highway viaducts (FDR Drive), bridges, and busy Midtown avenues—has infinite legal off-street curb parking with 0-second pull-in/pull-out latency.
3. **Zero Boarding/Alighting Dwell Time:** Logical passengers board in `0.0 s` the instant a vehicle traverses `pickup_edge` without even decelerating to a curb stop (`duration=0`). Adding or testing a 15–20s curb dwell penalty (or explicitly bounding its impact, as discussed qualitatively in [FINDINGS_24HR_HEAD_TO_HEAD.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/FINDINGS_24HR_HEAD_TO_HEAD.md#L233)) prevents reviewers from calling pooling travel times optimistic.
4. **Unreported SUMO Teleports:** `--time-to-teleport 150` is enabled ([run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L339)). Report the exact teleport rate per run (especially at 4,000 vehicles!) to prove vehicles aren't bypassing gridlock via teleports.

---

### BH-13. Title & Framing Mismatch: "Last-Mile Connectivity" vs. General Intra-City Ride-Pooling
* **The positioning trap:** Your repo (`SUMO_LMC`) and presentation title (*"Soft Route-Based Ridesharing for Last-Mile"*) claim **Last-Mile Connectivity**, echoing Prof. Manish Chaturvedi's COMSNETS 2022 paper (*"A Multi-modal Ride Sharing Framework for Last Mile Connectivity"*).
* **The problem:** In ITS literature, **First/Last-Mile (FMLM)** strictly refers to short feeder legs connecting riders to/from **mass-transit hubs** (metro/subway/rail/BRT stations). Your experiments simulate **4.5–6.9 km cross-Manhattan Yellow Taxi trips with ZERO subway/transit stations in the model** (and Backup Slide B3 lists subway integration as *Future Work*!).
* **Reviewer reaction:** If titled *"Last-Mile"*, transportation reviewers will immediately write: *"Misleading title—there is no mass-transit trunk mode anywhere in the problem formulation or evaluation. This is dynamic corridor-guided Shared Mobility-on-Demand (MoD) / ride-pooling."*
* **Two clean ways to fix this:**
  * **Path A (Reframe Title — Zero Extra Code):** Title the paper around **"Dynamic Soft-Route Corridor Discovery for Large-Scale Shared Mobility-on-Demand"** (positioning it as a *semi-flexible transit / virtual arterial pooling layer* inspired by FMLM feeder concepts in Chaturvedi & Srivastava, COMSNETS 2022).
  * **Path B (Keep "Last-Mile" — High Synergy with Prof. Chaturvedi):** Filter/anchor an experiment around NYC MTA Subway hub coordinates (e.g., Grand Central, Penn Station, Fulton St, Union Sq, Port Authority) where soft routes act as pooled feeder corridors into/out of transit hubs!

---

### BH-14. Internal Document Contradictions ("Predictive Dispatch" Bug) & Single-City Overclaiming
1. **Why Predictive Dispatch Actually Lost in Campaign 2 (Two Bugs in [predictive_dispatch.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/predictive_dispatch.py)):**
   * **Bug 1 (Corridor Index Mismatch):** In `get_blended_demand_vector` ([predictive_dispatch.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/predictive_dispatch.py#L227-L233)), demand in Bin $b$ is blended with Bin $b+1$ via `priors_b[tidx]` and `priors_next[tidx]`. Because Greedy Set Cover orders corridors independently in each bin, index `tidx = 3` in Bin $b$ (e.g., 42nd St) is **not the same street** as index `tidx = 3` in Bin $b+1$ (e.g., FDR Drive)!
   * **Bug 2 (Blind Supply Counter):** In `evaluate_anticipatory_dispatch` ([predictive_dispatch.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/predictive_dispatch.py#L303-L311)), `active_supplies[k]` **only counts vehicles previously dispatched by `PredictiveDispatcher` itself** (`target_trunk_idx`), ignoring all 250+ active vehicles already serving or cruising on corridor $k$! Thus `S_k` reads as `0`, making $\Omega_k \approx +1.0$ everywhere and needlessly pulling parked vehicles onto already-busy corridors.
   * Meanwhile, [FINDINGS_NEW_24HR_SIMULATION.md](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/FINDINGS_NEW_24HR_SIMULATION.md#L132) credits Predictive Dispatch for GCT-LM's win, while Slide 16 says Pure Reactive beat Predictive Dispatch! Make sure the paper tells **one consistent story** (either fix those 2 bugs and re-test at 500/4,000 vehicles where idle surplus exists, or omit Predictive Dispatch from the paper's contributions to keep the paper focused and tight).
2. **Overclaiming Topology-Agnostic Generalization from 1 Grid City (+ Solving Dijkstra Bias via Porto GPS!):**
   * Claiming *"GCT-LM works on radial European cities, roundabouts, and bridge chokepoints"* when tested **only on Manhattan** (an ultra-regular 1-way avenue grid) will get flagged.
   * **High-leverage opportunity:** Running *just the offline corridor discovery benchmark* (GCT-LM vs. TopoScan vs. Markov—takes <15 minutes, no SUMO needed!) on a second public dataset with **real GPS trajectories**, such as the **ECML/PKDD Porto Taxi GPS dataset** (442 taxis, real polyline GPS breadcrumbs!), simultaneously kills **two** huge reviewer objections at once: (1) proves GCT-LM works on **real driver GPS detours** (not just synthetic Dijkstra!), and (2) proves it generalizes to an **irregular radial European road network**!

---

## Prioritized Action Plan to Make This Paper "Reviewer-Proof"

Depending on your target submission deadline and venue with Prof. Manish Chaturvedi (e.g., **IEEE ITSC / IEEE IV / COMSNETS / SIGSPATIAL / IEEE T-ITS**), execute these fixes in strict priority order:

### Phase 1: Must-Do Fixes Before Any Submission (~3–5 Days Effort)
1. **Fix the 3 GCT-LM Code Bugs & Re-extract Corridors (~1 Hour):**
   * Fix `HarmonicTimeEmbedding` in [model.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/model.py#L27) to integer diurnal harmonics $\frac{2\pi k b}{48}$ (period = 48 bins).
   * Prepend `BOS_TOKEN` in [beam_search.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/src/sumo_lmc/gct_lm/beam_search.py#L71) so inference positions match training positions.
   * Remove blizzard outlier days (Jan 23–24, 2016) or document their robustness, retrain (3.2 min on RTX 5060 Ti), and run the **5-row GCT-LM Ablation Table** (w/o Harmonic Time, w/o Day Type, Context $L=1$ Markov, $\gamma=0$, Full GCT-LM).
2. **Add the 3 Missing Baselines (~2–3 Days):**
   * **Offline Corridor Discovery Table:** Compare `TopoScan`, `TopoScan (Matched-M)`, `Spatial-BPE`, `1st/2nd-Order Markov + Beam Search`, and `GCT-LM` on corridor continuity, length, diversity, and multi-station forward-progression coverage.
   * **Live 24-Hr SUMO Table:** Add **No-Corridor Point-to-Point Pooling** (`soft_routes = {}`) and **Matched-$M$ TopoScan** alongside GCT-LM, and run at least **1 baseline at the 4,000-vehicle / 100%-demand scale** (plus finish/fix the interrupted runs or standardize on `k=3`/`k=4` consistently).
3. **Harmonize Experimental Protocol & Metrics (~1 Day):**
   * Align walk parameters (`L_MAX_CAP = 500 m`), `MANHATTAN_POLYGON` filtering (no cross-river NJ/Brooklyn leaks!), SCC snapping, and request unit definitions (`1 trip = 1 request` vs. `group_id` seat count) between the 10% and 100% setups.
   * Add `--seed` CLI argument to [run_ridesharing_24hr_engine.py](file:///c:/Users/Vignan/Documents/SUMO_LMC/experiments/eval_24hr_head_to_head/tools/run_ridesharing_24hr_engine.py#L203) and run **3–5 seeds** (or 4 weekdays + 4 weekend days from Feb 2016) on the core 300-vehicle head-to-head table to report `mean ± std` and paired $p$-values.
   * Replace opaque `Total System Cost` headlines with standard ITS metrics (**Service Rate, Total & Empty VKT, Veh-km/Pax-km, Wait Time [Mean/Median/P95], IVTT/Detour Ratio, Walk Distance, Step Dispatch Runtime [ms], Teleport Count**).
4. **Resolve the Transfer & Framing Claims (~1–2 Days):**
   * Either **implement real 2-leg transfer execution** in `run_ridesharing_24hr_engine.py` (fixing the pickup-only `"direct"` mislabeling bug at line 1416 and forward-progression check), **OR** clean up the paper narrative so live SUMO claims 1-hop corridor-guided pooling while Layer-2 transfer reachability is presented strictly as an analytical network-reachability extension.
   * Align the paper title with Prof. Chaturvedi on either **"Dynamic Soft-Route Corridor Discovery for Shared Mobility-on-Demand"** (accurate for current data) or add an **MTA Subway Hub FMLM slice** if keeping **"Last-Mile Connectivity"** in the title.

### Phase 2: "Tier-A* Upgrade" (Turns Borderline Accept into Strong Accept — ~4–5 Extra Days)
5. **Run Offline GCT-LM Corridor Discovery on 1 Real GPS Dataset (e.g., Porto Taxi GPS):**
   * Takes zero SUMO setup (pure `dataset.py` + `train.py` + `beam_search.py` on OSM road graph + real GPS polylines). Completely neutralizes both *"you only learned Dijkstra"* and *"you only tested on Manhattan's grid"*!
6. **True Avenue-Stop Snap + 15s Curb Dwell Sensitivity Run:**
   * Prioritize `S_p_pickup` / `S_p_dropoff` stops that lie *on* active corridor edges (proving vehicles truly stay on arterial avenues!) and test a 15s boarding dwell time + background speed-factor sensitivity run in SUMO.
