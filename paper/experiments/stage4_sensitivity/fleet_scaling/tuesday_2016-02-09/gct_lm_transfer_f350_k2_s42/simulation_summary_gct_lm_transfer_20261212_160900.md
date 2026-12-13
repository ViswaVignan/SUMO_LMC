# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 25339 (83.62% service rate)
- Rejected Requests: 4959 | Evacuated: 503 | Pending: 2
- Total Fleet VKT: 100888.15 km | Empty VKT: 16268.57 km (16.13%)
- Passenger-km: 158275.03 km | Veh-km / Pax-km: 0.637
- Wait Time: Mean 772.7s | Median 633.0s | P95 2059.7s
- In-Vehicle Travel Time: Mean 1298.2s | P95 3280.0s
- Detour Ratio: Mean 5.534x | P95 12.917x
- Mean Walk Distance: 56.7 m
- Mean Dispatch Compute Time / 30s step: 873.18 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 31.32%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 13917 (54.9%)
- Layer-2 2-Hop Transfer: 4939 (19.5%)
- Point-to-Point Fallback: 6483 (25.6%)
- Transfer Telemetry: planned=6658, leg1_done=5454, completed_2hop=4939, leg2_stranded=48, mean_xfer_walk=190.6m, mean_xfer_wait=764.2s

### Rejection Reasons
- no_vehicles_nearby: 4408
- deadlock_timeout_onboard: 503
- transfer_leg2_stranded: 48

- Diagnostic Weighted Cost (secondary): 395809.304

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=4, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=5, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=3
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=5, dropped=0
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=3, dropped=3
