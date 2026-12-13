# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 23446 (77.37% service rate)
- Rejected Requests: 6853 | Evacuated: 230 | Pending: 1
- Total Fleet VKT: 83601.98 km | Empty VKT: 11671.66 km (13.96%)
- Passenger-km: 142468.05 km | Veh-km / Pax-km: 0.587
- Wait Time: Mean 742.9s | Median 671.0s | P95 1623.0s
- In-Vehicle Travel Time: Mean 1278.6s | P95 3143.8s
- Detour Ratio: Mean 5.624x | P95 13.070x
- Mean Walk Distance: 41.3 m
- Mean Dispatch Compute Time / 30s step: 884.97 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 34.36%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 8558 (36.5%)
- Layer-2 2-Hop Transfer: 2400 (10.2%)
- Point-to-Point Fallback: 12488 (53.3%)
- Transfer Telemetry: planned=3153, leg1_done=2605, completed_2hop=2400, leg2_stranded=1, mean_xfer_walk=201.1m, mean_xfer_wait=813.4s

### Rejection Reasons
- deadlock_timeout_onboard: 230
- no_vehicles_nearby: 6622
- transfer_leg2_stranded: 1

- Diagnostic Weighted Cost (secondary): 474379.408

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=5, dropped=1
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=4, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=5, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=1
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=5, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=5, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=5, dropped=2
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=1
