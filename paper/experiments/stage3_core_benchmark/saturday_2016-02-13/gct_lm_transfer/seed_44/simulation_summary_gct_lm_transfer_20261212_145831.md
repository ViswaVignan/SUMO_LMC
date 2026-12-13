# Simulation Summary (gct_lm_transfer | Saturday | seed=44)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 25171 (68.92% service rate)
- Rejected Requests: 11249 | Evacuated: 521 | Pending: 93
- Total Fleet VKT: 95853.43 km | Empty VKT: 14893.65 km (15.54%)
- Passenger-km: 155001.48 km | Veh-km / Pax-km: 0.618
- Wait Time: Mean 736.5s | Median 640.0s | P95 1762.0s
- In-Vehicle Travel Time: Mean 1293.8s | P95 3335.0s
- Detour Ratio: Mean 5.875x | P95 13.928x
- Mean Walk Distance: 57.8 m
- Mean Dispatch Compute Time / 30s step: 989.18 ms
- Total SUMO Teleports: 2
- Virtual Parking Share: 23.08%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 13995 (55.6%)
- Layer-2 2-Hop Transfer: 5158 (20.5%)
- Point-to-Point Fallback: 6018 (23.9%)
- Transfer Telemetry: planned=8026, leg1_done=5830, completed_2hop=5158, leg2_stranded=182, mean_xfer_walk=186.2m, mean_xfer_wait=779.4s

### Rejection Reasons
- deadlock_timeout_onboard: 521
- no_vehicles_nearby: 10546
- transfer_leg2_stranded: 182

- Diagnostic Weighted Cost (secondary): 696676.531

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=1, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=2, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=4, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=4, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=2, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=8, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=2, dropped=0
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=3, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=8, dropped=1
- t=330.0: new=8, active=8, rejected=0, assigned=7, boarded=17, dropped=0
- t=360.0: new=7, active=8, rejected=0, assigned=7, boarded=5, dropped=0
- t=390.0: new=13, active=14, rejected=0, assigned=12, boarded=6, dropped=4
- t=420.0: new=12, active=14, rejected=0, assigned=12, boarded=4, dropped=1
- t=450.0: new=10, active=12, rejected=0, assigned=10, boarded=3, dropped=0
- t=480.0: new=15, active=17, rejected=0, assigned=15, boarded=14, dropped=1
- t=510.0: new=14, active=16, rejected=0, assigned=14, boarded=14, dropped=4
- t=540.0: new=14, active=17, rejected=0, assigned=15, boarded=6, dropped=1
- t=570.0: new=15, active=18, rejected=0, assigned=17, boarded=13, dropped=1
- t=600.0: new=8, active=9, rejected=0, assigned=8, boarded=3, dropped=1
