# Partial Simulation Summary: Saturday Cov100% (k=4) — Bins 0 to 39 (00:00 – 20:00)

**Status:** Stopped cleanly at `t = 72,210s` (20.06 hours / 83.6% of 24-hour horizon)  
**Saved Raw Data:**
- `metrics_per_bin_nlp.csv` (40 complete 30-minute bins: 00:00 to 20:00)
- `metrics_per_bin_nlp.json` (40 complete 30-minute bins: 00:00 to 20:00)
- `simulation_saturday_cov100_k4_fleet4000.log` (step-by-step telemetry up to `t = 72,210s`)

---

## Apples-to-Apples Comparison (Identical 20-Hour Window: Bins 0–39, 00:00–20:00)

| Metric | Saturday Cov100% (k=3) | Saturday Cov100% (k=4) | Difference (k=4 vs k=3) |
| :--- | :---: | :---: | :---: |
| **Bins Covered** | 40 (00:00–20:00) | 40 (00:00–20:00) | Identical Window |
| **Requested Passengers** | 316,446 | 316,446 | — |
| **Completed Passengers** | 274,436 | **274,868** | **+432** |
| **Service Rate (%)** | 86.72% | **86.86%** | **+0.14%** |
| **Rejected (Timeout)** | 32,481 | **31,861** | **-620** |
| **Mean Pickup Wait (s)** | 479.9s | 484.9s | +5.0s |
| **Mean Pure IVTT (s)** | 1135.6s | 1140.3s | +4.7s |
| **Direct 0-Hop Trips** | 219,671 (80.04%) | 220,045 (80.05%) | +374 |
| **1-Hop Transfer Trips** | 2,552 (0.93%) | 2,570 (0.93%) | +18 |
| **Fallback Trips** | 52,213 (19.03%) | 52,253 (19.01%) | +40 |
| **Mean Occupancy** | 2.11 | 2.1 | -0.01 |
| **Mean P(match)** | 0.3414 | 0.3358 | -0.0056 |
| **Total Slot Cost (20h)** | 2,818,861.27 | **2,786,834.08** | **-32,027.19** |
