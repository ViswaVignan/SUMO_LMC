# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 28984 (95.64% service rate)
- Rejected Requests: 1314 | Evacuated: 337 | Pending: 3
- Total Fleet VKT: 120420.59 km | Empty VKT: 23523.31 km (19.53%)
- Passenger-km: 167999.87 km | Veh-km / Pax-km: 0.717
- Wait Time: Mean 657.1s | Median 436.0s | P95 1953.0s
- In-Vehicle Travel Time: Mean 1226.9s | P95 3205.0s
- Detour Ratio: Mean 4.957x | P95 11.442x
- Mean Walk Distance: 57.3 m
- Mean Dispatch Compute Time / 30s step: 677.41 ms
- Total SUMO Teleports: 4
- Virtual Parking Share: 43.15%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 15184 (52.4%)
- Layer-2 2-Hop Transfer: 5610 (19.4%)
- Point-to-Point Fallback: 8190 (28.3%)
- Transfer Telemetry: planned=6549, leg1_done=5911, completed_2hop=5610, leg2_stranded=2, mean_xfer_walk=186.9m, mean_xfer_wait=644.9s

### Rejection Reasons
- deadlock_timeout_onboard: 337
- no_vehicles_nearby: 975
- transfer_leg2_stranded: 2

- Diagnostic Weighted Cost (secondary): 259768.927

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=6, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=7, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=1
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=480.0: new=5, active=6, rejected=0, assigned=6, boarded=4, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=6, dropped=1
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=4
