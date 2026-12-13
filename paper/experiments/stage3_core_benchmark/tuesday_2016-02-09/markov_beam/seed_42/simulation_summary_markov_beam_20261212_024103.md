# Simulation Summary (markov_beam | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22670 (74.81% service rate)
- Rejected Requests: 7626 | Evacuated: 459 | Pending: 1
- Total Fleet VKT: 87571.15 km | Empty VKT: 14078.39 km (16.08%)
- Passenger-km: 139861.31 km | Veh-km / Pax-km: 0.626
- Wait Time: Mean 781.1s | Median 666.0s | P95 1957.0s
- In-Vehicle Travel Time: Mean 1286.3s | P95 3240.0s
- Detour Ratio: Mean 5.624x | P95 12.981x
- Mean Walk Distance: 57.2 m
- Mean Dispatch Compute Time / 30s step: 865.59 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 30.71%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 13027 (57.5%)
- Layer-2 2-Hop Transfer: 3917 (17.3%)
- Point-to-Point Fallback: 5726 (25.3%)
- Transfer Telemetry: planned=5556, leg1_done=4383, completed_2hop=3917, leg2_stranded=21, mean_xfer_walk=217.9m, mean_xfer_wait=804.3s

### Rejection Reasons
- deadlock_timeout_onboard: 459
- no_vehicles_nearby: 7146
- transfer_leg2_stranded: 21

- Diagnostic Weighted Cost (secondary): 507771.479

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=7, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=5, dropped=1
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=6, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=1
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=7, dropped=2
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=2
