# Simulation Summary (markov_beam | Saturday | seed=43)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 24795 (67.89% service rate)
- Rejected Requests: 11653 | Evacuated: 540 | Pending: 61
- Total Fleet VKT: 94260.04 km | Empty VKT: 14606.76 km (15.50%)
- Passenger-km: 152057.47 km | Veh-km / Pax-km: 0.620
- Wait Time: Mean 738.9s | Median 633.0s | P95 1817.2s
- In-Vehicle Travel Time: Mean 1274.7s | P95 3290.0s
- Detour Ratio: Mean 5.815x | P95 14.097x
- Mean Walk Distance: 55.0 m
- Mean Dispatch Compute Time / 30s step: 826.65 ms
- Total SUMO Teleports: 4
- Virtual Parking Share: 25.18%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 14717 (59.4%)
- Layer-2 2-Hop Transfer: 4355 (17.6%)
- Point-to-Point Fallback: 5723 (23.1%)
- Transfer Telemetry: planned=6917, leg1_done=4964, completed_2hop=4355, leg2_stranded=100, mean_xfer_walk=205.9m, mean_xfer_wait=787.3s

### Rejection Reasons
- deadlock_timeout_onboard: 540
- no_vehicles_nearby: 11013
- transfer_leg2_stranded: 100

- Diagnostic Weighted Cost (secondary): 714469.570

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=0, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=2, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=5, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=3, dropped=0
- t=180.0: new=18, active=19, rejected=0, assigned=19, boarded=3, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=9, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=5, dropped=0
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=5, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=13, dropped=0
- t=330.0: new=8, active=8, rejected=0, assigned=8, boarded=10, dropped=0
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=11, dropped=3
- t=420.0: new=12, active=12, rejected=0, assigned=12, boarded=15, dropped=3
- t=450.0: new=10, active=11, rejected=0, assigned=11, boarded=6, dropped=0
- t=480.0: new=15, active=15, rejected=0, assigned=15, boarded=13, dropped=3
- t=510.0: new=14, active=14, rejected=0, assigned=14, boarded=10, dropped=1
- t=540.0: new=14, active=14, rejected=0, assigned=14, boarded=3, dropped=2
- t=570.0: new=15, active=15, rejected=0, assigned=15, boarded=11, dropped=3
- t=600.0: new=8, active=9, rejected=0, assigned=9, boarded=14, dropped=2
