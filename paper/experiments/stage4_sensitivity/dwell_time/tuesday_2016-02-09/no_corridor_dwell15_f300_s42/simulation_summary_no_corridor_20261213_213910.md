# Simulation Summary (no_corridor | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 19512 (64.39% service rate)
- Rejected Requests: 10723 | Evacuated: 145 | Pending: 36
- Total Fleet VKT: 83024.21 km | Empty VKT: 6267.65 km (7.55%)
- Passenger-km: 168471.51 km | Veh-km / Pax-km: 0.493
- Wait Time: Mean 899.7s | Median 810.0s | P95 1876.0s
- In-Vehicle Travel Time: Mean 1803.7s | P95 3720.0s
- Detour Ratio: Mean 9.820x | P95 25.357x
- Mean Walk Distance: 25.3 m
- Mean Dispatch Compute Time / 30s step: 1181.17 ms
- Total SUMO Teleports: 6
- Virtual Parking Share: 35.87%
- Curb Dwell Time Setting: 15.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 0 (0.0%)
- Layer-2 2-Hop Transfer: 0 (0.0%)
- Point-to-Point Fallback: 19512 (100.0%)
- Transfer Telemetry: planned=0, leg1_done=0, completed_2hop=0, leg2_stranded=0, mean_xfer_walk=0.0m, mean_xfer_wait=0.0s

### Rejection Reasons
- deadlock_timeout_onboard: 145
- no_vehicles_nearby: 10578

- Diagnostic Weighted Cost (secondary): 661559.961

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=9, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=5, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=1
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=5, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=1
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=5, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=9, dropped=2
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=5, dropped=1
- t=600.0: new=4, active=5, rejected=0, assigned=5, boarded=1, dropped=4
