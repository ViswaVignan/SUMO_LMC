# Simulation Summary (gct_lm_transfer | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 364967
- Completed Requests: 310032 (84.95% service rate)
- Rejected Requests: 54679 | Evacuated: 3993 | Pending: 210
- Total Fleet VKT: 997541.78 km | Empty VKT: 120916.88 km (12.12%)
- Passenger-km: 1793281.27 km | Veh-km / Pax-km: 0.556
- Wait Time: Mean 578.6s | Median 464.0s | P95 1529.0s
- In-Vehicle Travel Time: Mean 1297.7s | P95 3360.0s
- Detour Ratio: Mean 5.598x | P95 13.163x
- Mean Walk Distance: 58.1 m
- Mean Dispatch Compute Time / 30s step: 15898.01 ms
- Total SUMO Teleports: 3540
- Virtual Parking Share: 36.37%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 161816 (52.2%)
- Layer-2 2-Hop Transfer: 62547 (20.2%)
- Point-to-Point Fallback: 85669 (27.6%)
- Transfer Telemetry: planned=75745, leg1_done=67296, completed_2hop=62547, leg2_stranded=1425, mean_xfer_walk=183.6m, mean_xfer_wait=564.0s

### Rejection Reasons
- deadlock_timeout_onboard: 3993
- no_vehicles_nearby: 49261
- transfer_leg2_stranded: 1425

- Diagnostic Weighted Cost (secondary): 4197222.153

## First 20 Step Statistics

- t=30.0: new=149, active=149, rejected=0, assigned=149, boarded=0, dropped=0
- t=60.0: new=160, active=160, rejected=0, assigned=160, boarded=29, dropped=0
- t=90.0: new=136, active=136, rejected=0, assigned=135, boarded=46, dropped=0
- t=120.0: new=143, active=144, rejected=0, assigned=143, boarded=70, dropped=1
- t=150.0: new=134, active=135, rejected=0, assigned=135, boarded=52, dropped=1
- t=180.0: new=133, active=133, rejected=0, assigned=133, boarded=50, dropped=1
- t=210.0: new=149, active=149, rejected=0, assigned=148, boarded=75, dropped=4
- t=240.0: new=153, active=154, rejected=0, assigned=151, boarded=95, dropped=1
- t=270.0: new=146, active=149, rejected=0, assigned=145, boarded=51, dropped=2
- t=300.0: new=144, active=148, rejected=0, assigned=144, boarded=120, dropped=10
- t=330.0: new=140, active=144, rejected=0, assigned=141, boarded=90, dropped=8
- t=360.0: new=144, active=147, rejected=0, assigned=145, boarded=49, dropped=6
- t=390.0: new=149, active=151, rejected=0, assigned=146, boarded=131, dropped=9
- t=420.0: new=143, active=149, rejected=0, assigned=148, boarded=103, dropped=11
- t=450.0: new=122, active=123, rejected=0, assigned=121, boarded=58, dropped=7
- t=480.0: new=126, active=130, rejected=0, assigned=130, boarded=126, dropped=19
- t=510.0: new=132, active=135, rejected=0, assigned=133, boarded=98, dropped=29
- t=540.0: new=128, active=133, rejected=0, assigned=133, boarded=67, dropped=12
- t=570.0: new=146, active=152, rejected=0, assigned=151, boarded=149, dropped=15
- t=600.0: new=135, active=142, rejected=0, assigned=140, boarded=93, dropped=35
