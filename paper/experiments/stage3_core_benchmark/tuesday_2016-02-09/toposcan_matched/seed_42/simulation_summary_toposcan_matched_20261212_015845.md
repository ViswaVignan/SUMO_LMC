# Simulation Summary (toposcan_matched | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22433 (74.03% service rate)
- Rejected Requests: 7862 | Evacuated: 291 | Pending: 0
- Total Fleet VKT: 83720.74 km | Empty VKT: 12843.96 km (15.34%)
- Passenger-km: 136037.95 km | Veh-km / Pax-km: 0.615
- Wait Time: Mean 733.6s | Median 649.0s | P95 1699.0s
- In-Vehicle Travel Time: Mean 1288.5s | P95 3219.8s
- Detour Ratio: Mean 5.785x | P95 13.623x
- Mean Walk Distance: 58.3 m
- Mean Dispatch Compute Time / 30s step: 645.53 ms
- Total SUMO Teleports: 2
- Virtual Parking Share: 33.58%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 9283 (41.4%)
- Layer-2 2-Hop Transfer: 4677 (20.8%)
- Point-to-Point Fallback: 8473 (37.8%)
- Transfer Telemetry: planned=6170, leg1_done=4969, completed_2hop=4677, leg2_stranded=10, mean_xfer_walk=182.1m, mean_xfer_wait=806.2s

### Rejection Reasons
- deadlock_timeout_onboard: 291
- no_vehicles_nearby: 7561
- transfer_leg2_stranded: 10

- Diagnostic Weighted Cost (secondary): 523358.535

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=1, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=8, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=4, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=6, dropped=2
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=540.0: new=7, active=8, rejected=0, assigned=8, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=4, dropped=1
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=2
