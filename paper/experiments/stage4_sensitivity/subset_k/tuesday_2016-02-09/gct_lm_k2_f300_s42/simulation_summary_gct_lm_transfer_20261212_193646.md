# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 22864 (75.45% service rate)
- Rejected Requests: 7423 | Evacuated: 463 | Pending: 4
- Total Fleet VKT: 89558.76 km | Empty VKT: 14162.75 km (15.81%)
- Passenger-km: 143886.30 km | Veh-km / Pax-km: 0.622
- Wait Time: Mean 777.7s | Median 657.0s | P95 1991.7s
- In-Vehicle Travel Time: Mean 1317.0s | P95 3270.0s
- Detour Ratio: Mean 5.821x | P95 13.771x
- Mean Walk Distance: 57.7 m
- Mean Dispatch Compute Time / 30s step: 820.62 ms
- Total SUMO Teleports: 4
- Virtual Parking Share: 28.86%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 12760 (55.8%)
- Layer-2 2-Hop Transfer: 4643 (20.3%)
- Point-to-Point Fallback: 5461 (23.9%)
- Transfer Telemetry: planned=6825, leg1_done=5183, completed_2hop=4643, leg2_stranded=87, mean_xfer_walk=190.3m, mean_xfer_wait=792.2s

### Rejection Reasons
- deadlock_timeout_onboard: 463
- no_vehicles_nearby: 6873
- transfer_leg2_stranded: 87

- Diagnostic Weighted Cost (secondary): 500690.994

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
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=5, dropped=0
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=3, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=2, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=1, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=1, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=6, boarded=3, dropped=0
- t=570.0: new=2, active=3, rejected=0, assigned=2, boarded=7, dropped=2
- t=600.0: new=4, active=5, rejected=0, assigned=4, boarded=2, dropped=1
