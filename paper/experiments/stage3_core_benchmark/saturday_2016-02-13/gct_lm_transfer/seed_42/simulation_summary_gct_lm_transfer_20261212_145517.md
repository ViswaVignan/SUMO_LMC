# Simulation Summary (gct_lm_transfer | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 25199 (69.00% service rate)
- Rejected Requests: 11235 | Evacuated: 496 | Pending: 80
- Total Fleet VKT: 95312.66 km | Empty VKT: 14589.74 km (15.31%)
- Passenger-km: 153637.18 km | Veh-km / Pax-km: 0.620
- Wait Time: Mean 727.6s | Median 627.0s | P95 1760.0s
- In-Vehicle Travel Time: Mean 1285.3s | P95 3320.0s
- Detour Ratio: Mean 5.840x | P95 14.005x
- Mean Walk Distance: 57.5 m
- Mean Dispatch Compute Time / 30s step: 959.48 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 23.34%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 14114 (56.0%)
- Layer-2 2-Hop Transfer: 5142 (20.4%)
- Point-to-Point Fallback: 5943 (23.6%)
- Transfer Telemetry: planned=8035, leg1_done=5847, completed_2hop=5142, leg2_stranded=232, mean_xfer_walk=186.3m, mean_xfer_wait=771.4s

### Rejection Reasons
- deadlock_timeout_onboard: 496
- no_vehicles_nearby: 10507
- transfer_leg2_stranded: 232

- Diagnostic Weighted Cost (secondary): 695141.475

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=2, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=2, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=3, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=5, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=1, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=5, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=7, dropped=0
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=6, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=10, dropped=0
- t=330.0: new=8, active=8, rejected=0, assigned=8, boarded=6, dropped=1
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=9, dropped=4
- t=420.0: new=12, active=12, rejected=0, assigned=12, boarded=7, dropped=0
- t=450.0: new=10, active=10, rejected=0, assigned=10, boarded=8, dropped=0
- t=480.0: new=15, active=16, rejected=0, assigned=16, boarded=9, dropped=2
- t=510.0: new=14, active=15, rejected=0, assigned=15, boarded=11, dropped=2
- t=540.0: new=14, active=14, rejected=0, assigned=14, boarded=8, dropped=2
- t=570.0: new=15, active=15, rejected=0, assigned=15, boarded=18, dropped=1
- t=600.0: new=8, active=8, rejected=0, assigned=8, boarded=8, dropped=1
