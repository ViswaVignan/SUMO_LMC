# Simulation Summary (toposcan_matched | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 364967
- Completed Requests: 315001 (86.31% service rate)
- Rejected Requests: 49620 | Evacuated: 2695 | Pending: 308
- Total Fleet VKT: 981586.17 km | Empty VKT: 109326.86 km (11.14%)
- Passenger-km: 1809133.43 km | Veh-km / Pax-km: 0.543
- Wait Time: Mean 540.7s | Median 452.0s | P95 1433.0s
- In-Vehicle Travel Time: Mean 1294.7s | P95 3290.0s
- Detour Ratio: Mean 5.729x | P95 13.573x
- Mean Walk Distance: 57.6 m
- Mean Dispatch Compute Time / 30s step: 13282.02 ms
- Total SUMO Teleports: 4809
- Virtual Parking Share: 37.52%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 120290 (38.2%)
- Layer-2 2-Hop Transfer: 61067 (19.4%)
- Point-to-Point Fallback: 133644 (42.4%)
- Transfer Telemetry: planned=69038, leg1_done=63567, completed_2hop=61067, leg2_stranded=737, mean_xfer_walk=186.0m, mean_xfer_wait=539.0s

### Rejection Reasons
- deadlock_timeout_onboard: 2695
- transfer_leg2_stranded: 737
- no_vehicles_nearby: 46188

- Diagnostic Weighted Cost (secondary): 4011892.551

## First 20 Step Statistics

- t=30.0: new=149, active=149, rejected=0, assigned=149, boarded=0, dropped=0
- t=60.0: new=160, active=160, rejected=0, assigned=160, boarded=25, dropped=1
- t=90.0: new=136, active=136, rejected=0, assigned=136, boarded=40, dropped=0
- t=120.0: new=143, active=143, rejected=0, assigned=143, boarded=54, dropped=1
- t=150.0: new=134, active=134, rejected=0, assigned=134, boarded=61, dropped=1
- t=180.0: new=133, active=133, rejected=0, assigned=131, boarded=48, dropped=0
- t=210.0: new=149, active=151, rejected=0, assigned=150, boarded=94, dropped=3
- t=240.0: new=153, active=154, rejected=0, assigned=152, boarded=91, dropped=5
- t=270.0: new=146, active=148, rejected=0, assigned=148, boarded=58, dropped=6
- t=300.0: new=144, active=144, rejected=0, assigned=139, boarded=134, dropped=7
- t=330.0: new=140, active=145, rejected=0, assigned=138, boarded=103, dropped=8
- t=360.0: new=144, active=151, rejected=0, assigned=149, boarded=58, dropped=1
- t=390.0: new=149, active=151, rejected=0, assigned=144, boarded=135, dropped=11
- t=420.0: new=143, active=150, rejected=0, assigned=146, boarded=118, dropped=19
- t=450.0: new=122, active=127, rejected=0, assigned=123, boarded=49, dropped=6
- t=480.0: new=126, active=131, rejected=0, assigned=127, boarded=143, dropped=14
- t=510.0: new=132, active=137, rejected=0, assigned=134, boarded=93, dropped=16
- t=540.0: new=128, active=134, rejected=0, assigned=130, boarded=64, dropped=7
- t=570.0: new=146, active=150, rejected=0, assigned=148, boarded=150, dropped=20
- t=600.0: new=135, active=137, rejected=0, assigned=134, boarded=110, dropped=26
