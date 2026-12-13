# Simulation Summary (no_corridor | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 25568 (70.01% service rate)
- Rejected Requests: 10797 | Evacuated: 82 | Pending: 150
- Total Fleet VKT: 79910.99 km | Empty VKT: 7318.07 km (9.16%)
- Passenger-km: 159686.32 km | Veh-km / Pax-km: 0.500
- Wait Time: Mean 729.4s | Median 715.0s | P95 1239.0s
- In-Vehicle Travel Time: Mean 1320.9s | P95 3180.0s
- Detour Ratio: Mean 6.023x | P95 14.372x
- Mean Walk Distance: 23.2 m
- Mean Dispatch Compute Time / 30s step: 1181.35 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 37.18%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 0 (0.0%)
- Layer-2 2-Hop Transfer: 0 (0.0%)
- Point-to-Point Fallback: 25568 (100.0%)
- Transfer Telemetry: planned=0, leg1_done=0, completed_2hop=0, leg2_stranded=0, mean_xfer_walk=0.0m, mean_xfer_wait=0.0s

### Rejection Reasons
- deadlock_timeout_onboard: 82
- no_vehicles_nearby: 10715

- Diagnostic Weighted Cost (secondary): 676539.143

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=1, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=2, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=7, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=13, boarded=6, dropped=0
- t=180.0: new=18, active=19, rejected=0, assigned=18, boarded=8, dropped=0
- t=210.0: new=18, active=19, rejected=0, assigned=18, boarded=13, dropped=0
- t=240.0: new=24, active=25, rejected=0, assigned=22, boarded=6, dropped=0
- t=270.0: new=16, active=19, rejected=0, assigned=17, boarded=6, dropped=0
- t=300.0: new=19, active=21, rejected=0, assigned=19, boarded=24, dropped=2
- t=330.0: new=8, active=10, rejected=0, assigned=9, boarded=16, dropped=3
- t=360.0: new=7, active=8, rejected=0, assigned=7, boarded=8, dropped=0
- t=390.0: new=13, active=14, rejected=0, assigned=13, boarded=14, dropped=2
- t=420.0: new=12, active=13, rejected=0, assigned=12, boarded=8, dropped=4
- t=450.0: new=10, active=11, rejected=0, assigned=10, boarded=6, dropped=0
- t=480.0: new=15, active=16, rejected=0, assigned=15, boarded=10, dropped=5
- t=510.0: new=14, active=15, rejected=0, assigned=14, boarded=14, dropped=4
- t=540.0: new=14, active=15, rejected=0, assigned=14, boarded=7, dropped=1
- t=570.0: new=15, active=16, rejected=0, assigned=15, boarded=13, dropped=5
- t=600.0: new=8, active=9, rejected=0, assigned=7, boarded=11, dropped=1
