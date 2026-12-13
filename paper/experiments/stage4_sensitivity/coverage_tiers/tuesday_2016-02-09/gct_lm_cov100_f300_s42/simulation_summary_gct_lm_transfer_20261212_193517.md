# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22772 (75.15% service rate)
- Rejected Requests: 7523 | Evacuated: 461 | Pending: 2
- Total Fleet VKT: 88711.38 km | Empty VKT: 14236.83 km (16.05%)
- Passenger-km: 142687.82 km | Veh-km / Pax-km: 0.622
- Wait Time: Mean 767.9s | Median 654.0s | P95 1933.8s
- In-Vehicle Travel Time: Mean 1311.8s | P95 3250.0s
- Detour Ratio: Mean 5.789x | P95 13.639x
- Mean Walk Distance: 58.2 m
- Mean Dispatch Compute Time / 30s step: 840.83 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 29.43%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12734 (55.9%)
- Layer-2 2-Hop Transfer: 4674 (20.5%)
- Point-to-Point Fallback: 5364 (23.6%)
- Transfer Telemetry: planned=6789, leg1_done=5183, completed_2hop=4674, leg2_stranded=63, mean_xfer_walk=188.5m, mean_xfer_wait=792.9s

### Rejection Reasons
- deadlock_timeout_onboard: 461
- no_vehicles_nearby: 6999
- transfer_leg2_stranded: 63

- Diagnostic Weighted Cost (secondary): 503945.913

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
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=2
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=8, dropped=0
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=2
