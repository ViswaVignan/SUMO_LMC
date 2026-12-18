# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 21209 (69.99% service rate)
- Rejected Requests: 9060 | Evacuated: 0 | Pending: 35 (In-Transit: 1)
- Total Fleet VKT: 74165.39 km | Empty VKT: 23919.68 km (32.25%)
- Passenger-km: 62004.04 km | Veh-km / Pax-km: 1.196
- Wait Time: Mean 395.3s | Median 385.0s | P95 746.0s
- In-Vehicle Travel Time: Mean 664.3s | Median 505.0s | P95 1733.0s
- Detour Ratio: Mean 2.638x | Median 2.336x | P95 4.701x
- Mean Walk Distance: 45.3 m
- Mean Dispatch Compute Time / 30s step: 7046.48 ms
- Total SUMO Teleports: 1
- Virtual Parking Share: 38.37%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12102 (57.1%)
- Layer-2 2-Hop Transfer: 1370 (6.5%)
- Point-to-Point Fallback: 7737 (36.5%)
- Transfer Telemetry: planned=1962, leg1_done=1629, completed_2hop=1370, leg2_stranded=259, mean_xfer_walk=143.5m, mean_xfer_wait=348.7s

### Rejection Reasons
- no_vehicles_nearby: 8801
- transfer_leg2_stranded: 259

- Diagnostic Weighted Cost (secondary): 637895.329

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=6, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=2, boarded=7, dropped=0
- t=360.0: new=3, active=4, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=2, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=7, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=6, rejected=0, assigned=5, boarded=6, dropped=2
- t=510.0: new=2, active=3, rejected=0, assigned=2, boarded=5, dropped=1
- t=540.0: new=7, active=8, rejected=0, assigned=7, boarded=1, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=5, dropped=2
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=1
