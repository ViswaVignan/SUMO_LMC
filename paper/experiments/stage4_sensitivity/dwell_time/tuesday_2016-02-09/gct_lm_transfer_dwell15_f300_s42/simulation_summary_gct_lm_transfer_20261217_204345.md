# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 21215 (70.01% service rate)
- Rejected Requests: 9054 | Evacuated: 0 | Pending: 35 (In-Transit: 0)
- Total Fleet VKT: 74484.40 km | Empty VKT: 23758.32 km (31.90%)
- Passenger-km: 62810.63 km | Veh-km / Pax-km: 1.186
- Wait Time: Mean 415.4s | Median 406.0s | P95 774.0s
- In-Vehicle Travel Time: Mean 677.1s | Median 520.0s | P95 1750.0s
- Detour Ratio: Mean 2.682x | Median 2.406x | P95 4.705x
- Mean Walk Distance: 45.1 m
- Mean Dispatch Compute Time / 30s step: 9510.84 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 38.66%
- Curb Dwell Time Setting: 15.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12044 (56.8%)
- Layer-2 2-Hop Transfer: 1337 (6.3%)
- Point-to-Point Fallback: 7834 (36.9%)
- Transfer Telemetry: planned=1891, leg1_done=1587, completed_2hop=1337, leg2_stranded=250, mean_xfer_walk=147.7m, mean_xfer_wait=361.0s

### Rejection Reasons
- no_vehicles_nearby: 8804
- transfer_leg2_stranded: 250

- Diagnostic Weighted Cost (secondary): 636393.133

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=6, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=2, boarded=3, dropped=0
- t=360.0: new=3, active=4, rejected=0, assigned=3, boarded=6, dropped=0
- t=390.0: new=1, active=2, rejected=0, assigned=1, boarded=2, dropped=0
- t=420.0: new=6, active=7, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=6, rejected=0, assigned=5, boarded=6, dropped=2
- t=510.0: new=2, active=3, rejected=0, assigned=2, boarded=3, dropped=0
- t=540.0: new=7, active=8, rejected=0, assigned=7, boarded=4, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=4, dropped=1
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=3
