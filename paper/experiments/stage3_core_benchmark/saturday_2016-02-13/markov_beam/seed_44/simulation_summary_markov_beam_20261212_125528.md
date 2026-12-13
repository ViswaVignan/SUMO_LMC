# Simulation Summary (markov_beam | Saturday | seed=44)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 24944 (68.30% service rate)
- Rejected Requests: 11490 | Evacuated: 514 | Pending: 79
- Total Fleet VKT: 94598.79 km | Empty VKT: 14659.50 km (15.50%)
- Passenger-km: 152545.84 km | Veh-km / Pax-km: 0.620
- Wait Time: Mean 740.9s | Median 640.0s | P95 1823.0s
- In-Vehicle Travel Time: Mean 1271.7s | P95 3285.0s
- Detour Ratio: Mean 5.732x | P95 13.525x
- Mean Walk Distance: 55.4 m
- Mean Dispatch Compute Time / 30s step: 831.86 ms
- Total SUMO Teleports: 1
- Virtual Parking Share: 24.77%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 14658 (58.8%)
- Layer-2 2-Hop Transfer: 4390 (17.6%)
- Point-to-Point Fallback: 5896 (23.6%)
- Transfer Telemetry: planned=6875, leg1_done=4967, completed_2hop=4390, leg2_stranded=90, mean_xfer_walk=205.6m, mean_xfer_wait=803.1s

### Rejection Reasons
- deadlock_timeout_onboard: 514
- no_vehicles_nearby: 10886
- transfer_leg2_stranded: 90

- Diagnostic Weighted Cost (secondary): 708008.905

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=1, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=3, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=2, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=2, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=10, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=7, dropped=0
- t=270.0: new=16, active=16, rejected=0, assigned=15, boarded=9, dropped=0
- t=300.0: new=19, active=20, rejected=0, assigned=19, boarded=13, dropped=0
- t=330.0: new=8, active=9, rejected=0, assigned=9, boarded=12, dropped=0
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=6, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=15, dropped=0
- t=420.0: new=12, active=12, rejected=0, assigned=11, boarded=6, dropped=2
- t=450.0: new=10, active=11, rejected=0, assigned=10, boarded=4, dropped=2
- t=480.0: new=15, active=16, rejected=0, assigned=15, boarded=9, dropped=3
- t=510.0: new=14, active=15, rejected=0, assigned=14, boarded=17, dropped=3
- t=540.0: new=14, active=15, rejected=0, assigned=14, boarded=5, dropped=1
- t=570.0: new=15, active=17, rejected=0, assigned=17, boarded=10, dropped=3
- t=600.0: new=8, active=9, rejected=0, assigned=9, boarded=7, dropped=0
