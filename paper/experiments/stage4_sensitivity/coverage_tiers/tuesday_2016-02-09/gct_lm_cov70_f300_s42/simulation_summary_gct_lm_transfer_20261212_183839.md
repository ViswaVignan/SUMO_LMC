# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 23235 (76.67% service rate)
- Rejected Requests: 7055 | Evacuated: 243 | Pending: 1
- Total Fleet VKT: 83697.90 km | Empty VKT: 12168.32 km (14.54%)
- Passenger-km: 139345.95 km | Veh-km / Pax-km: 0.601
- Wait Time: Mean 745.3s | Median 669.0s | P95 1653.2s
- In-Vehicle Travel Time: Mean 1277.8s | P95 3155.0s
- Detour Ratio: Mean 5.618x | P95 13.186x
- Mean Walk Distance: 47.9 m
- Mean Dispatch Compute Time / 30s step: 936.73 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 33.65%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 9625 (41.4%)
- Layer-2 2-Hop Transfer: 3135 (13.5%)
- Point-to-Point Fallback: 10475 (45.1%)
- Transfer Telemetry: planned=4174, leg1_done=3359, completed_2hop=3135, leg2_stranded=5, mean_xfer_walk=202.8m, mean_xfer_wait=841.7s

### Rejection Reasons
- deadlock_timeout_onboard: 243
- no_vehicles_nearby: 6807
- transfer_leg2_stranded: 5

- Diagnostic Weighted Cost (secondary): 483752.896

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=1
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=5, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=1
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=5, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=5, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=2
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=1
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=4, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=6, dropped=0
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=1
