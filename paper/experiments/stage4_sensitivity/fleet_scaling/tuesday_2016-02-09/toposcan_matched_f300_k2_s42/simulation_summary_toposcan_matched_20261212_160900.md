# Simulation Summary (toposcan_matched | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22705 (74.92% service rate)
- Rejected Requests: 7586 | Evacuated: 305 | Pending: 4
- Total Fleet VKT: 84555.40 km | Empty VKT: 12897.97 km (15.25%)
- Passenger-km: 137609.63 km | Veh-km / Pax-km: 0.614
- Wait Time: Mean 728.1s | Median 648.0s | P95 1652.7s
- In-Vehicle Travel Time: Mean 1289.3s | P95 3185.0s
- Detour Ratio: Mean 5.869x | P95 13.801x
- Mean Walk Distance: 58.3 m
- Mean Dispatch Compute Time / 30s step: 752.18 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 32.91%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 9336 (41.1%)
- Layer-2 2-Hop Transfer: 4709 (20.7%)
- Point-to-Point Fallback: 8660 (38.1%)
- Transfer Telemetry: planned=6162, leg1_done=5006, completed_2hop=4709, leg2_stranded=8, mean_xfer_walk=183.6m, mean_xfer_wait=805.9s

### Rejection Reasons
- deadlock_timeout_onboard: 305
- no_vehicles_nearby: 7273
- transfer_leg2_stranded: 8

- Diagnostic Weighted Cost (secondary): 510176.983

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=8, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=4, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=7, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=540.0: new=7, active=8, rejected=0, assigned=8, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=4, dropped=1
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=2
