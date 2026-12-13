# Simulation Summary (markov_beam | Tuesday | seed=44)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22538 (74.37% service rate)
- Rejected Requests: 7757 | Evacuated: 402 | Pending: 1
- Total Fleet VKT: 86332.32 km | Empty VKT: 13922.12 km (16.13%)
- Passenger-km: 137905.71 km | Veh-km / Pax-km: 0.626
- Wait Time: Mean 772.4s | Median 671.0s | P95 1885.0s
- In-Vehicle Travel Time: Mean 1287.4s | P95 3230.0s
- Detour Ratio: Mean 5.611x | P95 13.049x
- Mean Walk Distance: 56.9 m
- Mean Dispatch Compute Time / 30s step: 872.79 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 31.79%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12851 (57.0%)
- Layer-2 2-Hop Transfer: 3866 (17.2%)
- Point-to-Point Fallback: 5821 (25.8%)
- Transfer Telemetry: planned=5492, leg1_done=4269, completed_2hop=3867, leg2_stranded=10, mean_xfer_walk=217.2m, mean_xfer_wait=801.5s

### Rejection Reasons
- deadlock_timeout_onboard: 402
- no_vehicles_nearby: 7345
- transfer_leg2_stranded: 10

- Diagnostic Weighted Cost (secondary): 514737.555

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=5, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=1
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=5, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=3, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=3, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=5, dropped=3
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=1
