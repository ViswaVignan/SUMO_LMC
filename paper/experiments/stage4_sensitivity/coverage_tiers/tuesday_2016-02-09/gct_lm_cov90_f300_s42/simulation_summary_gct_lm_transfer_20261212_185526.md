# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 23058 (76.09% service rate)
- Rejected Requests: 7233 | Evacuated: 399 | Pending: 3
- Total Fleet VKT: 87508.63 km | Empty VKT: 13427.75 km (15.34%)
- Passenger-km: 141541.96 km | Veh-km / Pax-km: 0.618
- Wait Time: Mean 758.0s | Median 656.0s | P95 1831.0s
- In-Vehicle Travel Time: Mean 1290.1s | P95 3240.0s
- Detour Ratio: Mean 5.643x | P95 13.233x
- Mean Walk Distance: 56.5 m
- Mean Dispatch Compute Time / 30s step: 936.51 ms
- Total SUMO Teleports: 2
- Virtual Parking Share: 30.34%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 11701 (50.7%)
- Layer-2 2-Hop Transfer: 4349 (18.9%)
- Point-to-Point Fallback: 7008 (30.4%)
- Transfer Telemetry: planned=5979, leg1_done=4757, completed_2hop=4349, leg2_stranded=31, mean_xfer_walk=195.3m, mean_xfer_wait=816.4s

### Rejection Reasons
- deadlock_timeout_onboard: 399
- no_vehicles_nearby: 6803
- transfer_leg2_stranded: 31

- Diagnostic Weighted Cost (secondary): 490835.133

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=1, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=3, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=7, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=6, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=3, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=2, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=6, dropped=1
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=1, dropped=2
