# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22475 (74.17% service rate)
- Rejected Requests: 7820 | Evacuated: 479 | Pending: 3
- Total Fleet VKT: 88600.66 km | Empty VKT: 14060.50 km (15.87%)
- Passenger-km: 142388.21 km | Veh-km / Pax-km: 0.622
- Wait Time: Mean 767.1s | Median 654.0s | P95 1928.4s
- In-Vehicle Travel Time: Mean 1317.3s | P95 3295.5s
- Detour Ratio: Mean 5.814x | P95 13.583x
- Mean Walk Distance: 57.1 m
- Mean Dispatch Compute Time / 30s step: 886.84 ms
- Total SUMO Teleports: 5
- Virtual Parking Share: 29.57%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12688 (56.5%)
- Layer-2 2-Hop Transfer: 4445 (19.8%)
- Point-to-Point Fallback: 5342 (23.8%)
- Transfer Telemetry: planned=6783, leg1_done=5063, completed_2hop=4445, leg2_stranded=153, mean_xfer_walk=190.7m, mean_xfer_wait=801.4s

### Rejection Reasons
- deadlock_timeout_onboard: 479
- no_vehicles_nearby: 7188
- transfer_leg2_stranded: 153

- Diagnostic Weighted Cost (secondary): 515076.823

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=4, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=6, dropped=2
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=1
