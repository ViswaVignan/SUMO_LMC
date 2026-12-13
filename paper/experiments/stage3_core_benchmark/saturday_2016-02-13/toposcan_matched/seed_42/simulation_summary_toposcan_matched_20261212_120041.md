# Simulation Summary (toposcan_matched | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 25509 (69.85% service rate)
- Rejected Requests: 10953 | Evacuated: 319 | Pending: 46
- Total Fleet VKT: 93167.81 km | Empty VKT: 14036.95 km (15.07%)
- Passenger-km: 151320.88 km | Veh-km / Pax-km: 0.616
- Wait Time: Mean 704.6s | Median 623.0s | P95 1646.3s
- In-Vehicle Travel Time: Mean 1267.1s | P95 3245.0s
- Detour Ratio: Mean 5.934x | P95 14.290x
- Mean Walk Distance: 59.6 m
- Mean Dispatch Compute Time / 30s step: 788.23 ms
- Total SUMO Teleports: 1
- Virtual Parking Share: 25.74%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 10969 (43.0%)
- Layer-2 2-Hop Transfer: 5399 (21.2%)
- Point-to-Point Fallback: 9141 (35.8%)
- Transfer Telemetry: planned=7233, leg1_done=5755, completed_2hop=5399, leg2_stranded=75, mean_xfer_walk=186.5m, mean_xfer_wait=802.4s

### Rejection Reasons
- deadlock_timeout_onboard: 319
- no_vehicles_nearby: 10559
- transfer_leg2_stranded: 75

- Diagnostic Weighted Cost (secondary): 689707.239

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=0, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=3, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=6, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=1, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=4, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=10, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=5, dropped=3
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=2, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=13, dropped=2
- t=330.0: new=8, active=8, rejected=0, assigned=8, boarded=13, dropped=1
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=10, dropped=1
- t=420.0: new=12, active=12, rejected=0, assigned=12, boarded=6, dropped=1
- t=450.0: new=10, active=10, rejected=0, assigned=10, boarded=2, dropped=1
- t=480.0: new=15, active=15, rejected=0, assigned=15, boarded=13, dropped=1
- t=510.0: new=14, active=15, rejected=0, assigned=15, boarded=16, dropped=2
- t=540.0: new=14, active=15, rejected=0, assigned=15, boarded=8, dropped=1
- t=570.0: new=15, active=15, rejected=0, assigned=15, boarded=16, dropped=4
- t=600.0: new=8, active=8, rejected=0, assigned=8, boarded=9, dropped=2
