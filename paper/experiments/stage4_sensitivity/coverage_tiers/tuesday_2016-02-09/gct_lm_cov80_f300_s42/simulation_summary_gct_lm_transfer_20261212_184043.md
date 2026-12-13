# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22708 (74.93% service rate)
- Rejected Requests: 7584 | Evacuated: 321 | Pending: 2
- Total Fleet VKT: 83914.66 km | Empty VKT: 12529.60 km (14.93%)
- Passenger-km: 138331.31 km | Veh-km / Pax-km: 0.607
- Wait Time: Mean 744.5s | Median 656.0s | P95 1747.5s
- In-Vehicle Travel Time: Mean 1295.2s | P95 3192.8s
- Detour Ratio: Mean 5.779x | P95 13.580x
- Mean Walk Distance: 55.5 m
- Mean Dispatch Compute Time / 30s step: 854.35 ms
- Total SUMO Teleports: 7
- Virtual Parking Share: 33.03%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 10603 (46.7%)
- Layer-2 2-Hop Transfer: 3939 (17.3%)
- Point-to-Point Fallback: 8166 (36.0%)
- Transfer Telemetry: planned=5309, leg1_done=4285, completed_2hop=3940, leg2_stranded=37, mean_xfer_walk=204.6m, mean_xfer_wait=826.6s

### Rejection Reasons
- deadlock_timeout_onboard: 321
- no_vehicles_nearby: 7226
- transfer_leg2_stranded: 37

- Diagnostic Weighted Cost (secondary): 505042.777

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=1
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=2, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=7, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=3, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=1
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=8, dropped=2
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=1, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=0
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=2
