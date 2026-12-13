# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 18676 (61.63% service rate)
- Rejected Requests: 11592 | Evacuated: 945 | Pending: 22
- Total Fleet VKT: 92413.32 km | Empty VKT: 11964.15 km (12.95%)
- Passenger-km: 169499.75 km | Veh-km / Pax-km: 0.545
- Wait Time: Mean 865.2s | Median 745.0s | P95 2068.0s
- In-Vehicle Travel Time: Mean 1843.8s | P95 3700.0s
- Detour Ratio: Mean 10.320x | P95 25.071x
- Mean Walk Distance: 59.3 m
- Mean Dispatch Compute Time / 30s step: 1006.65 ms
- Total SUMO Teleports: 13
- Virtual Parking Share: 26.75%
- Curb Dwell Time Setting: 15.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 11750 (62.9%)
- Layer-2 2-Hop Transfer: 3763 (20.1%)
- Point-to-Point Fallback: 3163 (16.9%)
- Transfer Telemetry: planned=7275, leg1_done=4822, completed_2hop=3763, leg2_stranded=140, mean_xfer_walk=188.2m, mean_xfer_wait=757.1s

### Rejection Reasons
- deadlock_timeout_onboard: 945
- no_vehicles_nearby: 10507
- transfer_leg2_stranded: 140

- Diagnostic Weighted Cost (secondary): 675482.419

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=5, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=1
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=0, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=4, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=3, dropped=0
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=3, dropped=1
