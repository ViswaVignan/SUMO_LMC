# 🏆 24-Hour Head-to-Head Comparative Evaluation: TopoScan vs NLP (GCT-LM)

This benchmark compares the proposed **GCT-LM Trajectory Language Model** against the heuristic baseline **TopoScan** across **two complete 24-hour days** (48 time slots each):
1. **Tuesday (Feb 9, 2016):** Unseen Weekday Commuter Dynamics (Bimodal Rush Hours)
2. **Saturday (Feb 13, 2016):** Unseen Weekend Leisure Dynamics (Nightlife & Afternoon Surges)

---

## Tuesday (Weekday) Comprehensive 24-Hour Comparison

| Dimension | Metric | TopoScan | GCT-LM (Proposed) | Difference (Δ) |
| :--- | :--- | :---: | :---: | :---: |
| **Overall Optimization** | **Total System Cost** | **919,164.4** | **860,998.1** | **🏆 -58166.34 (-6.3%)** |
| **Service Throughput** | Total Completed Trips | 34,016 | 35,195 | 🏆 +1179.00 (+3.5%) |
| | Total Timeout Rejections | 15,469 | 14,292 | 🏆 -1177.00 (-7.6%) |
| | Service Completion Rate | 68.74% | 71.12% | 🏆 +2.4% abs (+3.5%) |
| **Trip Duration & Latency** | Door-to-Door Journey Time | 1753.5 s | 1706.0 s | 🏆 -47.50 (-2.7%) |
| | In-Vehicle Travel Time (IVTT) | 1060.7 s | 1020.8 s | 🏆 -39.90 (-3.8%) |
| | Mean Assignment Latency | 199.5 s | 189.9 s | 🏆 -9.64 (-4.8%) |
| | Mean Pickup Wait Time | 647.3 s | 639.9 s | -7.40 (-1.1%) |
| | Median Pickup Wait Time | 519.7 s | 524.1 s | +4.42 (+0.8%) |
| | Average Detour Deviation | 397.6 m | 385.1 m | 🏆 -12.54 (-3.2%) |
| **Fleet Efficiency** | Serving Time Share | 60.5% | 60.5% | +0.0% abs (+0.0%) |
| | Total Deadheading (Empty) | 8.0% | 9.3% | +1.3% abs (+16.6%) |
| **Market Equilibrium** | Market Disequilibrium (Ω) | +0.0177 | +0.0176 | -0.0002 |
| | Urn-Ball Liquidity P(match) | 0.5618 | 0.5902 | 🏆 +0.03 (+5.0%) |

## Saturday (Weekend) Comprehensive 24-Hour Comparison

| Dimension | Metric | TopoScan | GCT-LM (Proposed) | Difference (Δ) |
| :--- | :--- | :---: | :---: | :---: |
| **Overall Optimization** | **Total System Cost** | **1,371,687.7** | **1,298,487.1** | **🏆 -73200.56 (-5.3%)** |
| **Service Throughput** | Total Completed Trips | 38,415 | 39,950 | 🏆 +1535.00 (+4.0%) |
| | Total Timeout Rejections | 24,363 | 22,843 | 🏆 -1520.00 (-6.2%) |
| | Service Completion Rate | 61.19% | 63.62% | 🏆 +2.4% abs (+4.0%) |
| **Trip Duration & Latency** | Door-to-Door Journey Time | 1702.9 s | 1681.9 s | -21.00 (-1.2%) |
| | In-Vehicle Travel Time (IVTT) | 1031.4 s | 1006.2 s | 🏆 -25.20 (-2.4%) |
| | Mean Assignment Latency | 230.3 s | 213.7 s | 🏆 -16.63 (-7.2%) |
| | Mean Pickup Wait Time | 626.8 s | 630.9 s | +4.10 (+0.7%) |
| | Median Pickup Wait Time | 562.8 s | 550.7 s | 🏆 -12.18 (-2.2%) |
| | Average Detour Deviation | 402.4 m | 377.0 m | 🏆 -25.39 (-6.3%) |
| **Fleet Efficiency** | Serving Time Share | 65.4% | 66.9% | 🏆 +1.4% abs (+2.2%) |
| | Total Deadheading (Empty) | 8.0% | 9.2% | +1.2% abs (+15.1%) |
| **Market Equilibrium** | Market Disequilibrium (Ω) | +0.2247 | +0.2016 | -0.0231 |
| | Urn-Ball Liquidity P(match) | 0.6777 | 0.6905 | +0.01 (+1.9%) |
