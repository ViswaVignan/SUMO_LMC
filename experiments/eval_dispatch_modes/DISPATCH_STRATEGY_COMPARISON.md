# 🔬 Complete 24-Hour Dispatch Strategy Benchmark
## Pure Reactive vs. Boltzmann Softmax vs. Greedy-First Escalation

**Evaluation Scope:** 2 Complete 24-Hour Days (86,400s horizon each, 48 temporal bins)
**Dataset:** Unseen February 2016 Test Records (Tuesday Feb 9 & Saturday Feb 13)
**Fleet Size:** 300 vehicles (capacity 4) on Manhattan Clean SCC network (10,137 edges)
**Corridors:** GCT-LM 80% Trip Coverage Baseline with 1-Hop Dual Transfer Overlay Graph

### Tuesday Head-to-Head Comparison
| Metric | Reactive Baseline (OFF) | Boltzmann Softmax (Current) | Greedy-First (Proposed) | Greedy vs. Boltzmann (Δ) | Greedy vs. Reactive (Δ) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total Completed Trips** | **35,325** | **35,195** | **34,726** | **-469** | **-599** |
| Total Timeout Rejections | 14,149 | 14,292 | 14,742 | +450 | +593 |
| Service Completion Rate | 71.37% | 71.11% | 70.18% | -0.92% | -1.19% |
| **Total System Cost** | **852,880.9** | **860,998.1** | **880,909.8** | **+19,911.8** | **+28,028.9** |
| Door-to-Door Journey Time | 1717.3 s | 1706.0 s | 1710.7 s | +4.7 s | -6.6 s |
| In-Vehicle Travel Time (IVTT)| 1023.3 s | 1020.8 s | 1016.0 s | -4.8 s | -7.3 s |
| Mean Pickup Wait Time | 648.4 s | 639.9 s | 649.1 s | +9.2 s | +0.7 s |
| Fleet Serving Share (%) | 60.9% | 60.5% | 59.9% | -0.6% | -1.0% |
| Deadhead Repositioning Share | 9.0% | 9.3% | 9.0% | -0.3% | -0.0% |
| Matching Liquidity P(match) | 59.27% | 59.02% | 59.34% | +0.32% | +0.07% |

### Saturday Head-to-Head Comparison
| Metric | Reactive Baseline (OFF) | Boltzmann Softmax (Current) | Greedy-First (Proposed) | Greedy vs. Boltzmann (Δ) | Greedy vs. Reactive (Δ) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total Completed Trips** | **39,545** | **39,950** | **39,023** | **-927** | **-522** |
| Total Timeout Rejections | 23,239 | 22,843 | 23,755 | +912 | +516 |
| Service Completion Rate | 62.95% | 63.59% | 62.14% | -1.46% | -0.82% |
| **Total System Cost** | **1,316,478.2** | **1,298,487.1** | **1,339,552.8** | **+41,065.7** | **+23,074.6** |
| Door-to-Door Journey Time | 1676.7 s | 1681.9 s | 1680.2 s | -1.7 s | +3.5 s |
| In-Vehicle Travel Time (IVTT)| 1000.7 s | 1006.2 s | 1003.3 s | -2.9 s | +2.6 s |
| Mean Pickup Wait Time | 631.0 s | 630.9 s | 632.0 s | +1.1 s | +1.0 s |
| Fleet Serving Share (%) | 65.7% | 66.9% | 65.0% | -1.9% | -0.8% |
| Deadhead Repositioning Share | 9.2% | 9.2% | 8.9% | -0.3% | -0.3% |
| Matching Liquidity P(match) | 69.33% | 69.06% | 70.46% | +1.40% | +1.13% |

---

## 4. In-Depth Analysis: Why Don't Predictive Dispatch Models Show Massive Gains Over Pure Reactive?

A critical observation from the benchmark is that the **Pure Reactive Baseline (No Predictive Dispatch)** performs exceptionally well:
* On **Tuesday (Weekday)**: Reactive completed **35,325 trips**, slightly outperforming Boltzmann Softmax (35,195 trips) and beating Greedy-First (34,726 trips), with the lowest overall cost (852.8k vs 861.0k).
* On **Saturday (Weekend)**: Boltzmann Softmax outperformed Reactive by **+405 trips** and saved 18.0k cost units, but the relative gain is modest (+1.0%), while Greedy-First performed worse than Reactive (39,023 trips).

The reasons for this behavior stem from fundamental spatial queueing mechanics in high-density urban grids:

### 1. The "Self-Rebalancing Grid" of High-Density Manhattan Taxi Demand
* In Manhattan, a 10% demand sample represents **49,525 to 63,112 passenger trips per day**. During daytime and commuter peak hours, there are **1,200 to 1,900 passenger requests every 30 minutes** across an area of only ~60 square kilometers.
* This means **a new passenger appears every 0.9 to 1.5 seconds**, densely distributed across the street grid.
* When a vehicle completes a dropoff in Manhattan during the day, **there is almost always another passenger requesting a ride within a 200–400 meter radius within 30 to 60 seconds**.
* Under **Pure Reactive Dispatch**, vehicles simply idle (or virtually park) right where they dropped off riders. Because incoming demand is so dense and continuous, new walk-up requests naturally absorb these parked vehicles without the vehicles needing to move an inch empty. The grid naturally "self-rebalances" through passenger dropoff locations matching new passenger pickup origins.

### 2. The "Displacement & Transit Opportunity Cost" of Predictive Repositioning
When predictive dispatch mobilizes an idle vehicle to reposition to a prospective deficit corridor 1.5 to 3.0 km away:
1. **Transit Latency Lockout:** At realistic Manhattan speeds ($v_{\text{eff}} \approx 5\text{ m/s} = 18\text{ km/h}$), traveling 1.5 to 2.5 km takes **5 to 8 minutes**.
2. **Local Starvation at Departure Origin:** During those 5–8 minutes of deadheading, the vehicle is **locked in transit and unavailable to pick up passengers**. When local riders pop up at the vehicle's former dropoff location 60 seconds after it left, they find `no_vehicles_nearby` and get rejected!
3. **Stochastic Deficit Preemption:** Meanwhile, by the time the repositioned vehicle arrives at the target corridor, other vehicles that naturally dropped off passengers near that corridor in the normal course of trips have often already satisfied the demand.
4. **Result:** The predictive vehicle generated empty deadhead kilometers without creating net matching surplus, creating artificial supply churn.

### 3. Why Greedy-First (The Middle Strategy) Performs Worst
Greedy-First was designed to prioritize immediate local corridors ($d \le 1.2\text{km}$) before escalating to distant ones. However, in spatial networks, this creates the worst of both worlds:
* **The "Fleet Herding" Trap:** Because multiple vehicles complete dropoffs in dense commercial or entertainment hubs (e.g. Midtown / Times Square / Lower Manhattan), all local idle vehicles simultaneously detect the nearest deficit corridor and rush to it.
* This **over-saturates the immediate corridor** while completely starving corridors 1.5–2.5 km away. By the time surges hit those adjacent avenues, no idle vehicles remain.
* **Why Boltzmann Softmax Wins on Saturday:** Boltzmann Softmax uses an entropy-regularized temperature scaling ($P(k) \propto \exp(1.8 \cdot \Omega_k)$) that probabilistically disperses vehicles across multiple corridors throughout the borough, preventing fleet herding.
* **Saturday Nightlife Asymmetry:** On Saturday night (00:00–06:00 and 20:00–24:00), demand is NOT uniform; residential Upper Manhattan empties out while Lower Manhattan nightlife clusters surge. Here, Boltzmann Softmax successfully moves idle vehicles south in advance, delivering **+405 extra trips and +927 over Greedy-First**. On weekdays, however, the uniform self-rebalancing grid makes repositioning redundant.

