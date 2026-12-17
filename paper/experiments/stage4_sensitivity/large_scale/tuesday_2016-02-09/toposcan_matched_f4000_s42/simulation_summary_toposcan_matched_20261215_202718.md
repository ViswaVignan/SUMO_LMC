# Simulation Summary (toposcan_matched | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 302915
- Completed Requests: 277308 (91.55% service rate)
- Rejected Requests: 25572 | Evacuated: 3343 | Pending: 1
- Total Fleet VKT: 904049.68 km | Empty VKT: 114611.03 km (12.68%)
- Passenger-km: 1569180.70 km | Veh-km / Pax-km: 0.576
- Wait Time: Mean 498.8s | Median 332.0s | P95 1532.0s
- In-Vehicle Travel Time: Mean 1292.2s | P95 3310.0s
- Detour Ratio: Mean 5.507x | P95 13.061x
- Mean Walk Distance: 56.8 m
- Mean Dispatch Compute Time / 30s step: 11927.27 ms
- Total SUMO Teleports: 7452
- Virtual Parking Share: 41.01%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 101983 (36.8%)
- Layer-2 2-Hop Transfer: 52636 (19.0%)
- Point-to-Point Fallback: 122689 (44.2%)
- Transfer Telemetry: planned=59052, leg1_done=54421, completed_2hop=52636, leg2_stranded=303, mean_xfer_walk=182.4m, mean_xfer_wait=515.3s

### Rejection Reasons
- deadlock_timeout_onboard: 3343
- no_vehicles_nearby: 21926
- transfer_leg2_stranded: 303

- Diagnostic Weighted Cost (secondary): 2682832.792

## First 20 Step Statistics

- t=30.0: new=49, active=49, rejected=0, assigned=49, boarded=0, dropped=0
- t=60.0: new=46, active=46, rejected=0, assigned=46, boarded=4, dropped=0
- t=90.0: new=50, active=50, rejected=0, assigned=50, boarded=16, dropped=0
- t=120.0: new=43, active=43, rejected=0, assigned=43, boarded=33, dropped=0
- t=150.0: new=50, active=50, rejected=0, assigned=50, boarded=17, dropped=1
- t=180.0: new=52, active=52, rejected=0, assigned=51, boarded=10, dropped=0
- t=210.0: new=39, active=40, rejected=0, assigned=40, boarded=40, dropped=2
- t=240.0: new=55, active=55, rejected=0, assigned=55, boarded=25, dropped=1
- t=270.0: new=48, active=48, rejected=0, assigned=48, boarded=30, dropped=1
- t=300.0: new=50, active=51, rejected=0, assigned=51, boarded=46, dropped=0
- t=330.0: new=43, active=43, rejected=0, assigned=43, boarded=38, dropped=5
- t=360.0: new=47, active=47, rejected=0, assigned=46, boarded=17, dropped=1
- t=390.0: new=48, active=49, rejected=0, assigned=48, boarded=51, dropped=5
- t=420.0: new=50, active=51, rejected=0, assigned=51, boarded=40, dropped=6
- t=450.0: new=45, active=45, rejected=0, assigned=45, boarded=20, dropped=6
- t=480.0: new=54, active=55, rejected=0, assigned=55, boarded=74, dropped=7
- t=510.0: new=39, active=39, rejected=0, assigned=39, boarded=40, dropped=2
- t=540.0: new=51, active=51, rejected=0, assigned=50, boarded=24, dropped=1
- t=570.0: new=41, active=44, rejected=0, assigned=44, boarded=55, dropped=9
- t=600.0: new=33, active=34, rejected=0, assigned=34, boarded=43, dropped=12
