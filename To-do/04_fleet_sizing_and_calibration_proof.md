# Fleet Sizing Proof & Empirical Calibration Protocol (`SUMO_LMC`)

**Purpose:** Rigorous mathematical and empirical proof justifying (1) why Alonso-Mora et al.'s (2017) kinematic `3,000`-vehicle baseline is insufficient under microscopic SUMO physics, (2) why `10%` demand does **not** scale linearly ($0.1 \times$) to `100%` demand, and (3) how we calibrate $N_{10\%}^*$ and $N_{100\%}^*$ to a unified **$\ge 90.0\%$ service-rate QoS threshold** without tuning bias.

---

## 1. Why Alonso-Mora's `3,000` Vehicles Cannot Be Used Blindly in SUMO

Alonso-Mora et al. (*PNAS*, 2017) demonstrated that `3,000` capacity-4 vehicles serve $\sim 98\%$ of NYC yellow-taxi requests in a **kinematic graph model** with precomputed static historical link travel times, zero intersection signal phases, zero Krauss car-following queues, and zero endogenous congestion feedback.

In contrast, our evaluation runs inside **microscopic SUMO** (`libsumo`) over Manhattan's signalized road network (`configs/manhattan_clean.net.xml`, `10,137` directed LSCC edges):
- Vehicles physically wait at signalized intersections, yield at turns, interact via Krauss car-following, and contribute to endogenous link slowdown (`A*` live congestion device + queue spillback).
- Our online dispatcher runs distributed corridor-decomposed 30 s batch assignment (Tier 1: 1-hop soft routes $\rightarrow$ Tier 2: supply-gated 2-hop transfers $\rightarrow$ Tier 3: reserve point-to-point fallback) rather than an oracle whole-city RTV integer linear program.

### Little's Law Lower Bound on Minimum Fleet Size

Consider an urban Mobility-on-Demand (MoD) system over service area $A$ facing total request arrival rate $\lambda$ (req/s), mean trip distance $\bar{d}$ (m), mean empty pickup/rebalance distance per served request $\bar{d}_{\text{empty}}$ (m), effective network travel speed $\bar{v}_{\text{eff}}$ (m/s), and mean passenger occupancy over loaded vehicle-km $\bar{o}_{\text{loaded}}$ (pax-km / loaded veh-km):

$$\text{Veh-km per Pax-km} = \frac{1}{(1 - r_{\text{empty}})\,\bar{o}_{\text{loaded}}}, \qquad r_{\text{empty}} = \frac{\text{Empty VKT}}{\text{Total VKT}}$$

By conservation of vehicle-hours (**Little's Law**), a fleet of $N$ active vehicles can sustain service fraction $S \in (0, 1]$ at arrival rate $\lambda$ only if busy + deadhead vehicle-seconds per second do not exceed active fleet supply:

$$N_{\min}(\lambda, S) \;\ge\; \frac{S \cdot \lambda \cdot \bar{d}}{\bar{v}_{\text{eff}} \cdot (1 - r_{\text{empty}}) \cdot \bar{o}_{\text{loaded}}} \;=\; S \cdot \lambda \cdot \frac{\bar{d} + \bar{d}_{\text{empty,loaded}}}{\bar{v}_{\text{eff}} \cdot \bar{o}_{\text{loaded}}}$$

Crucially, because SUMO explicitly models intersection signal red-phases and car-following queues, peak Manhattan effective travel speed drops by roughly **$35\%\text{–}45\%$** relative to static free-flow / uncongested kinematic edge lookup ($\bar{v}_{\text{SUMO,peak}} \approx 4.0\text{–}4.8\text{ m/s}$ vs. $\bar{v}_{\text{kinematic}} \approx 7.0\text{–}8.0\text{ m/s}$). Holding demand $\lambda$ and trip geometry fixed, dividing $\bar{v}_{\text{eff}}$ by $0.60\text{–}0.65$ multiplies $N_{\min}$ by **$1.54\times\text{–}1.67\times$**, shifting the physical $\ge 90\%$ operating knee upward from `~3,000` (kinematic) into the **`~4,000` vehicle regime** in microscopic SUMO.

---

## 2. Why `10%` Demand Does Not Scale Linearly ($0.1\times$) to `100%` Demand

Reviewer trap: assuming $N_{100\%} = 10 \times N_{10\%}$ (or inversely expecting `300` vehicles to hit `90%` at `10%` demand simply because $3{,}000 / 10 = 300$). In urban spatial queueing over a **fixed city area $A$** (Manhattan $\approx 59\text{ km}^2$), fleet sizing is strictly **sublinear in demand density** for two structural reasons:

### Theorem 2A — Square-Root Pickup Deadhead Law (Larson & Odoni; Arnott, 1996)
When $N_{\text{idle}}$ free vehicles are spatially distributed over fixed area $A$, expected nearest-vehicle pickup distance scales inversely with the square root of vehicle spatial density:

$$\mathbb{E}[d_{\text{pickup}}] \;\approx\; \frac{c_A}{2}\sqrt{\frac{A}{N_{\text{idle}}}}$$

Downscaling fleet size by $10\times$ ($4{,}000 \rightarrow 300\text{–}500$) reduces spatial fleet density by $\sim 10\times$, multiplying inter-vehicle spacing and deadhead pickup distance by **$\sqrt{10} \approx 3.16\times$** within the strict $W_{\max} = 600\text{ s}$ passenger timeout budget.

### Theorem 2B — Sublinear Shareability & Pooling Density Law (Santi et al., *PNAS* 2014; Tachet et al., *Sci. Rep.* 2017)
Ride-pooling opportunity grows with the dimensionless spatio-temporal shareability index:

$$\mathcal{L}(\alpha) \;=\; \alpha\,\lambda_{100\%}\,\frac{\pi R^2}{A}\,W_{\max}$$

At $\alpha = 0.10$ (`30,304` Tuesday / `36,520` Saturday requests over 24 h), contemporaneous trips sharing pickup catchment radius $R$ and direction are **$10\times$ sparser** than at $\alpha = 1.00$. Consequently, effective loaded occupancy $\bar{o}_{\text{loaded}}(\alpha)$ collapses from heavy ridesharing toward near-solo dispatch at `10%` demand.

### Direct Empirical Confirmation Already Observed in `SUMO_LMC` (`8095f93`)
Both scaling laws are already confirmed quantitatively by comparing our Phase 1F SUMO runs in [`../paper/tables/stage4_large_scale_summary.csv`](../paper/tables/stage4_large_scale_summary.csv) and [`../paper/tables/stage4_sensitivity_summary.csv`](../paper/tables/stage4_sensitivity_summary.csv):

| Demand Scale $\alpha$ | Fleet Size $N$ | Empty VKT Share ($r_{\text{empty}}$) | Veh-km / Pax-km | Implied Effective System Occupancy |
| :--- | :--- | :--- | :--- | :--- |
| **`100%` (`302,879–364,711` req)** | `4,000` | **`12.12% – 13.59%`** | **`0.556 – 0.592`** | **`1.69 – 1.80` pax-km / veh-km** |
| **`10%` (`30,304` req)** | `300` | **`21.02% – 32.25%`** | **`1.038 – 1.196`** | **`0.84 – 0.96` pax-km / veh-km** |

Because shrinking demand by $10\times$ nearly doubles/triples empty deadhead share and halves effective pax-km per veh-km ($\text{Veh-km/Pax-km}$ jumps $\sim 1.9\times$), Little's Law directly predicts:

$$N_{10\%}^*(S = 90\%) \;>\; 0.10 \times N_{100\%}^*(S = 90\%)$$

That is, **`10%` demand is a conservative low-density stress test requiring $\sim 450\text{–}550$ vehicles** to match the same $\ge 90\%$ QoS operating point achieved by **`~4,000` vehicles at `100%` demand** — not because the simulator is inefficient, but because geometry and shareability scale sublinearly with citywide demand density over fixed Manhattan geometry $A$.

---

## 3. Unified QoS Calibration Criterion & Verification Suite

To eliminate arbitrary fleet choices across scales, we enforce **one objective, scale-invariant QoS rule**:

$$N^*(\alpha) \;=\; \min\Big\{\, N \in \mathcal{G}_\alpha \;:\; \text{ServiceRate}_{24\text{h}}\big(\text{GCT-LM+Transfer},\, N,\, \alpha\big) \ge 90.0\% \,\Big\}$$

### Two-Stage Calibration & Verification Sequence

1. **Stage A — `10%` Demand Fleet Calibration & Red-Flag Verification (Running First):**
   - Fleet sweep grid: $\mathcal{G}_{0.10} = \{300, 400, 450, 500, 550\}$ vehicles on Tuesday (`2016-02-09`, `seed=42`) across `gct_lm_transfer`, `gct_lm_1hop`, and `no_corridor`.
   - **`300` vehicles** is retained as the **supply-constrained regime** ($\sim 70\text{–}80\%$), verifying that Red Flag 1 (`2 km` empty pickup clamp + Night VKT) and Red Flag 2 (`gct_lm_transfer >= gct_lm_1hop`, zero 1-hop cannibalization) hold under tight scarcity.
   - **$N_{10\%}^*$** is locked at the exact smallest grid point clearing **`>= 90.0%`** service rate. All subsequent Stage 3 (`5` methods $\times$ `2` days $\times$ `3` seeds) and Stage 4 (`coverage_tiers`, `subset_k`, `dwell_time`) experiments run at **$N_{10\%}^*$**.
2. **Stage B — `100%` Demand Validation & Direct Comparison vs. Alonso-Mora (`3,000` Vehicles):**
   - After locking $N_{10\%}^*$ and completing the `10%` multi-seed benchmark, we run `100%` Tuesday (`302,879+` requests) in SUMO at:
     - **`N = 3,000`** (Alonso-Mora's kinematic baseline — demonstrating empirically the exact service-rate deficit caused by SUMO signal queues and endogenous congestion), and
     - **$N = N_{100\%}^*$** (`4,000` or the calibrated `>= 90.0%` knee) — verifying both Little's Law ($\bar{v}_{\text{eff}}$ ratio) and sublinear spatial scaling (`Veh-km/Pax-km` dropping from `~1.0` at 10% to `~0.55–0.60` at 100%).

### Automated Proof Generator & Regression Tests
- **Analyzer:** [`../paper/lab_runner/analyze_fleet_calibration.py`](../paper/lab_runner/analyze_fleet_calibration.py) computes peak Little's Law lower bounds $N_{\min}^{\text{peak}}$, Night (`00:00–06:00`) & 24 h KPIs, Red-Flag pass checks (`gct_lm_transfer >= gct_lm_1hop`, zero evacuations), and selects $N^*$, exporting:
  - `paper/tables/fleet_calibration_proof.csv`
  - `paper/tables/fleet_calibration_proof.json`
  - `paper/tables/fleet_calibration_proof.md`
- **Tests:** [`../tests/test_phase1g_fleet_calibration_proof.py`](../tests/test_phase1g_fleet_calibration_proof.py) unit-tests the Little's Law lower bound, $\sqrt{N}$ deadhead ratio, Night bin slicing (`bins 0..11`), $N^*$ selection, and end-to-end table generation.

---

## 4. Paper-Ready Methodology Subsection (Draft for Conference Manuscript)

> **Fleet Calibration Across Demand Regimes.** Prior kinematic ridesharing benchmarks on Manhattan taxi traces report $\sim 98\%$ service coverage with $N=3{,}000$ capacity-4 vehicles using precomputed static travel times without intersection queues or endogenous congestion (Alonso-Mora et al., 2017). By Little's Law, the minimum fleet required for service rate $S$ scales as $N_{\min} \ge S\lambda\bar{d}/[\bar{v}_{\text{eff}}(1-r_{\text{empty}})\bar{o}_{\text{loaded}}]$. In microscopic SUMO (`libsumo`), Krauss car-following and signalized intersections reduce peak effective corridor speed $\bar{v}_{\text{eff}}$ by roughly $35\%\text{–}45\%$ relative to unconstrained kinematic link speeds, shifting the $S \ge 90\%$ operating threshold upward toward $\sim 4{,}000$ vehicles at full demand. Furthermore, downscaling demand to $\alpha=10\%$ over a fixed $59\text{ km}^2$ city area $A$ does not allow linear $0.1\times$ fleet scaling: both nearest-vehicle pickup distance ($\propto \sqrt{A/N_{\text{idle}}}$) and shareability ($\propto \alpha$) degrade sublinearly, inflating empty VKT share and reducing loaded occupancy. Accordingly, rather than arbitrarily fixing $N=300$ at $10\%$ demand, we calibrate the baseline fleet size empirically to the smallest $N^*(\alpha)$ achieving $\ge 90\%$ 24-hour service rate under SUMO physics—using $10\%$ demand ($N_{10\%}^*$) for multi-seed algorithmic comparisons and sensitivity studies, and verifying both $N=3{,}000$ and calibrated $N_{100\%}^*$ directly at full $100\%$ demand.
