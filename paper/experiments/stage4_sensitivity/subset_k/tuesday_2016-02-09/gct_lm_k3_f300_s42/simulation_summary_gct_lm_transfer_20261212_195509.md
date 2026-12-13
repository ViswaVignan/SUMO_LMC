# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22955 (75.75% service rate)
- Rejected Requests: 7338 | Evacuated: 477 | Pending: 1
- Total Fleet VKT: 89689.47 km | Empty VKT: 14351.86 km (16.00%)
- Passenger-km: 143676.88 km | Veh-km / Pax-km: 0.624
- Wait Time: Mean 779.6s | Median 657.0s | P95 2005.5s
- In-Vehicle Travel Time: Mean 1305.4s | P95 3260.0s
- Detour Ratio: Mean 5.744x | P95 13.603x
- Mean Walk Distance: 57.9 m
- Mean Dispatch Compute Time / 30s step: 834.52 ms
- Total SUMO Teleports: 2
- Virtual Parking Share: 28.69%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12906 (56.2%)
- Layer-2 2-Hop Transfer: 4611 (20.1%)
- Point-to-Point Fallback: 5438 (23.7%)
- Transfer Telemetry: planned=6728, leg1_done=5168, completed_2hop=4611, leg2_stranded=90, mean_xfer_walk=189.0m, mean_xfer_wait=799.9s

### Rejection Reasons
- deadlock_timeout_onboard: 477
- no_vehicles_nearby: 6771
- transfer_leg2_stranded: 90

- Diagnostic Weighted Cost (secondary): 494884.806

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
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=7, dropped=1
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=3, dropped=2
