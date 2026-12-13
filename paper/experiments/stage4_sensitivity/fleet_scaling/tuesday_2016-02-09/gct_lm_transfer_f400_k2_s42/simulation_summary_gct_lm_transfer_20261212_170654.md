# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 27003 (89.11% service rate)
- Rejected Requests: 3293 | Evacuated: 449 | Pending: 1
- Total Fleet VKT: 108805.32 km | Empty VKT: 18664.12 km (17.15%)
- Passenger-km: 163931.43 km | Veh-km / Pax-km: 0.664
- Wait Time: Mean 737.3s | Median 559.0s | P95 2092.0s
- In-Vehicle Travel Time: Mean 1266.7s | P95 3240.0s
- Detour Ratio: Mean 5.209x | P95 11.946x
- Mean Walk Distance: 56.2 m
- Mean Dispatch Compute Time / 30s step: 738.06 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 35.42%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 14445 (53.5%)
- Layer-2 2-Hop Transfer: 5215 (19.3%)
- Point-to-Point Fallback: 7343 (27.2%)
- Transfer Telemetry: planned=6649, leg1_done=5666, completed_2hop=5215, leg2_stranded=31, mean_xfer_walk=188.6m, mean_xfer_wait=702.1s

### Rejection Reasons
- deadlock_timeout_onboard: 449
- no_vehicles_nearby: 2813
- transfer_leg2_stranded: 31

- Diagnostic Weighted Cost (secondary): 331289.989

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=0, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=3, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=2, dropped=0
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=1, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=1
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=3, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=2, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=3, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=5, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=7, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=0
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=3, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=7, dropped=0
- t=600.0: new=4, active=5, rejected=0, assigned=5, boarded=2, dropped=4
