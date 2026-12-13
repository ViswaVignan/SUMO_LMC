# Simulation Summary (gct_lm_transfer | Tuesday | seed=44)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22396 (73.90% service rate)
- Rejected Requests: 7889 | Evacuated: 476 | Pending: 3
- Total Fleet VKT: 87808.36 km | Empty VKT: 14472.47 km (16.48%)
- Passenger-km: 139882.21 km | Veh-km / Pax-km: 0.628
- Wait Time: Mean 766.6s | Median 657.0s | P95 1885.0s
- In-Vehicle Travel Time: Mean 1305.8s | P95 3270.0s
- Detour Ratio: Mean 5.784x | P95 13.707x
- Mean Walk Distance: 57.9 m
- Mean Dispatch Compute Time / 30s step: 852.35 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 30.53%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12644 (56.5%)
- Layer-2 2-Hop Transfer: 4535 (20.2%)
- Point-to-Point Fallback: 5217 (23.3%)
- Transfer Telemetry: planned=6807, leg1_done=5103, completed_2hop=4535, leg2_stranded=103, mean_xfer_walk=189.3m, mean_xfer_wait=804.8s

### Rejection Reasons
- deadlock_timeout_onboard: 476
- no_vehicles_nearby: 7310
- transfer_leg2_stranded: 103

- Diagnostic Weighted Cost (secondary): 518876.704

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=0, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=2, dropped=1
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=1
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=4, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=4, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=2, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=1, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=5, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=1, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=2
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=1
