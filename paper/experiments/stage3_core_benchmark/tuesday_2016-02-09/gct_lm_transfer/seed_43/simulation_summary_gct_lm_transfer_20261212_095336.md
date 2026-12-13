# Simulation Summary (gct_lm_transfer | Tuesday | seed=43)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22286 (73.54% service rate)
- Rejected Requests: 8004 | Evacuated: 453 | Pending: 0
- Total Fleet VKT: 87225.11 km | Empty VKT: 14064.40 km (16.12%)
- Passenger-km: 139827.30 km | Veh-km / Pax-km: 0.624
- Wait Time: Mean 774.0s | Median 658.0s | P95 1942.5s
- In-Vehicle Travel Time: Mean 1308.7s | P95 3253.0s
- Detour Ratio: Mean 5.775x | P95 13.686x
- Mean Walk Distance: 58.3 m
- Mean Dispatch Compute Time / 30s step: 846.43 ms
- Total SUMO Teleports: 0
- Virtual Parking Share: 30.98%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12593 (56.5%)
- Layer-2 2-Hop Transfer: 4560 (20.5%)
- Point-to-Point Fallback: 5133 (23.0%)
- Transfer Telemetry: planned=6815, leg1_done=5138, completed_2hop=4560, leg2_stranded=139, mean_xfer_walk=190.1m, mean_xfer_wait=801.5s

### Rejection Reasons
- deadlock_timeout_onboard: 453
- transfer_leg2_stranded: 139
- no_vehicles_nearby: 7412

- Diagnostic Weighted Cost (secondary): 523925.539

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=0, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=1
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=4, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=5, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=5, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=2, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=2, dropped=2
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=6, dropped=2
