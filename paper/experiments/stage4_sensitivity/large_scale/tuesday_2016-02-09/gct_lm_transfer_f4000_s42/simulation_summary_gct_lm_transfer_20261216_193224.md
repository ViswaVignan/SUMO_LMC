# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 302915
- Completed Requests: 274546 (90.63% service rate)
- Rejected Requests: 28333 | Evacuated: 4190 | Pending: 8
- Total Fleet VKT: 922732.76 km | Empty VKT: 125400.52 km (13.59%)
- Passenger-km: 1558790.57 km | Veh-km / Pax-km: 0.592
- Wait Time: Mean 593.8s | Median 414.0s | P95 1754.0s
- In-Vehicle Travel Time: Mean 1292.3s | P95 3355.0s
- Detour Ratio: Mean 5.441x | P95 12.823x
- Mean Walk Distance: 58.7 m
- Mean Dispatch Compute Time / 30s step: 12634.05 ms
- Total SUMO Teleports: 6032
- Virtual Parking Share: 39.47%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 145605 (53.0%)
- Layer-2 2-Hop Transfer: 53413 (19.5%)
- Point-to-Point Fallback: 75528 (27.5%)
- Transfer Telemetry: planned=64261, leg1_done=57306, completed_2hop=53413, leg2_stranded=817, mean_xfer_walk=189.0m, mean_xfer_wait=572.2s

### Rejection Reasons
- deadlock_timeout_onboard: 4190
- no_vehicles_nearby: 23326
- transfer_leg2_stranded: 817

- Diagnostic Weighted Cost (secondary): 2807655.741

## First 20 Step Statistics

- t=30.0: new=49, active=49, rejected=0, assigned=49, boarded=0, dropped=0
- t=60.0: new=46, active=46, rejected=0, assigned=46, boarded=8, dropped=0
- t=90.0: new=50, active=50, rejected=0, assigned=50, boarded=11, dropped=0
- t=120.0: new=43, active=43, rejected=0, assigned=43, boarded=30, dropped=0
- t=150.0: new=50, active=50, rejected=0, assigned=49, boarded=17, dropped=1
- t=180.0: new=52, active=53, rejected=0, assigned=53, boarded=12, dropped=0
- t=210.0: new=39, active=39, rejected=0, assigned=39, boarded=29, dropped=1
- t=240.0: new=55, active=55, rejected=0, assigned=55, boarded=31, dropped=1
- t=270.0: new=48, active=48, rejected=0, assigned=48, boarded=19, dropped=0
- t=300.0: new=50, active=50, rejected=0, assigned=50, boarded=39, dropped=1
- t=330.0: new=43, active=43, rejected=0, assigned=43, boarded=36, dropped=2
- t=360.0: new=47, active=47, rejected=0, assigned=47, boarded=17, dropped=1
- t=390.0: new=48, active=49, rejected=0, assigned=49, boarded=58, dropped=6
- t=420.0: new=50, active=51, rejected=0, assigned=51, boarded=42, dropped=3
- t=450.0: new=45, active=45, rejected=0, assigned=44, boarded=17, dropped=2
- t=480.0: new=54, active=56, rejected=0, assigned=55, boarded=60, dropped=5
- t=510.0: new=39, active=40, rejected=0, assigned=39, boarded=34, dropped=7
- t=540.0: new=51, active=52, rejected=0, assigned=51, boarded=23, dropped=5
- t=570.0: new=41, active=43, rejected=0, assigned=43, boarded=66, dropped=8
- t=600.0: new=33, active=34, rejected=0, assigned=34, boarded=36, dropped=6
