# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22632 (74.68% service rate)
- Rejected Requests: 7653 | Evacuated: 434 | Pending: 5
- Total Fleet VKT: 88063.07 km | Empty VKT: 14010.26 km (15.91%)
- Passenger-km: 141373.66 km | Veh-km / Pax-km: 0.623
- Wait Time: Mean 764.0s | Median 651.0s | P95 1946.1s
- In-Vehicle Travel Time: Mean 1314.9s | P95 3305.0s
- Detour Ratio: Mean 5.773x | P95 13.534x
- Mean Walk Distance: 57.6 m
- Mean Dispatch Compute Time / 30s step: 852.59 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 29.71%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12770 (56.4%)
- Layer-2 2-Hop Transfer: 4619 (20.4%)
- Point-to-Point Fallback: 5243 (23.2%)
- Transfer Telemetry: planned=6754, leg1_done=5157, completed_2hop=4619, leg2_stranded=118, mean_xfer_walk=188.1m, mean_xfer_wait=803.5s

### Rejection Reasons
- deadlock_timeout_onboard: 434
- no_vehicles_nearby: 7101
- transfer_leg2_stranded: 118

- Diagnostic Weighted Cost (secondary): 509603.418

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=4, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=4, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=7, dropped=2
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=3, dropped=1
