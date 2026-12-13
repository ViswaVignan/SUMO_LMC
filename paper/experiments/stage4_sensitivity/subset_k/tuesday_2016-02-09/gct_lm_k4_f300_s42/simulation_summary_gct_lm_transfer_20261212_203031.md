# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 23058 (76.09% service rate)
- Rejected Requests: 7233 | Evacuated: 420 | Pending: 2
- Total Fleet VKT: 88153.45 km | Empty VKT: 14082.78 km (15.98%)
- Passenger-km: 142215.95 km | Veh-km / Pax-km: 0.620
- Wait Time: Mean 765.0s | Median 653.0s | P95 1930.9s
- In-Vehicle Travel Time: Mean 1299.5s | P95 3260.2s
- Detour Ratio: Mean 5.725x | P95 13.631x
- Mean Walk Distance: 59.2 m
- Mean Dispatch Compute Time / 30s step: 1245.82 ms
- Total SUMO Teleports: 2
- Virtual Parking Share: 29.72%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12964 (56.2%)
- Layer-2 2-Hop Transfer: 4668 (20.2%)
- Point-to-Point Fallback: 5426 (23.5%)
- Transfer Telemetry: planned=6763, leg1_done=5164, completed_2hop=4668, leg2_stranded=85, mean_xfer_walk=190.6m, mean_xfer_wait=779.3s

### Rejection Reasons
- deadlock_timeout_onboard: 420
- no_vehicles_nearby: 6728
- transfer_leg2_stranded: 85

- Diagnostic Weighted Cost (secondary): 489170.233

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
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=6, dropped=1
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=2
