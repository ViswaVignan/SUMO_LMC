# Simulation Summary (markov_beam | Saturday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 25031 (68.54% service rate)
- Rejected Requests: 11379 | Evacuated: 474 | Pending: 100
- Total Fleet VKT: 95181.64 km | Empty VKT: 14811.05 km (15.56%)
- Passenger-km: 152825.15 km | Veh-km / Pax-km: 0.623
- Wait Time: Mean 743.2s | Median 649.0s | P95 1754.2s
- In-Vehicle Travel Time: Mean 1282.2s | P95 3310.0s
- Detour Ratio: Mean 5.752x | P95 13.666x
- Mean Walk Distance: 55.6 m
- Mean Dispatch Compute Time / 30s step: 839.01 ms
- Total SUMO Teleports: 5
- Virtual Parking Share: 24.01%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 14726 (58.8%)
- Layer-2 2-Hop Transfer: 4419 (17.7%)
- Point-to-Point Fallback: 5886 (23.5%)
- Transfer Telemetry: planned=6899, leg1_done=4997, completed_2hop=4419, leg2_stranded=121, mean_xfer_walk=205.9m, mean_xfer_wait=810.5s

### Rejection Reasons
- deadlock_timeout_onboard: 474
- no_vehicles_nearby: 10784
- transfer_leg2_stranded: 121

- Diagnostic Weighted Cost (secondary): 704537.844

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=1, dropped=1
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=1, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=5, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=5, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=6, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=10, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=5, dropped=0
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=5, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=10, dropped=3
- t=330.0: new=8, active=8, rejected=0, assigned=8, boarded=9, dropped=0
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=7, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=9, dropped=1
- t=420.0: new=12, active=12, rejected=0, assigned=12, boarded=7, dropped=2
- t=450.0: new=10, active=10, rejected=0, assigned=10, boarded=4, dropped=1
- t=480.0: new=15, active=15, rejected=0, assigned=15, boarded=17, dropped=4
- t=510.0: new=14, active=15, rejected=0, assigned=15, boarded=10, dropped=2
- t=540.0: new=14, active=14, rejected=0, assigned=14, boarded=9, dropped=1
- t=570.0: new=15, active=15, rejected=0, assigned=15, boarded=10, dropped=3
- t=600.0: new=8, active=8, rejected=0, assigned=8, boarded=14, dropped=4
