# Simulation Summary (gct_lm_transfer | Saturday | seed=43)

## Primary Physical ITS Metrics
- Total Requests: 36520
- Completed Requests: 24695 (67.62% service rate)
- Rejected Requests: 11744 | Evacuated: 516 | Pending: 74
- Total Fleet VKT: 93588.77 km | Empty VKT: 14348.12 km (15.33%)
- Passenger-km: 151705.43 km | Veh-km / Pax-km: 0.617
- Wait Time: Mean 726.8s | Median 626.0s | P95 1757.0s
- In-Vehicle Travel Time: Mean 1290.5s | P95 3340.0s
- Detour Ratio: Mean 5.922x | P95 14.241x
- Mean Walk Distance: 57.7 m
- Mean Dispatch Compute Time / 30s step: 1025.69 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 24.79%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 13873 (56.2%)
- Layer-2 2-Hop Transfer: 5084 (20.6%)
- Point-to-Point Fallback: 5738 (23.2%)
- Transfer Telemetry: planned=8000, leg1_done=5791, completed_2hop=5084, leg2_stranded=208, mean_xfer_walk=186.4m, mean_xfer_wait=770.3s

### Rejection Reasons
- deadlock_timeout_onboard: 516
- transfer_leg2_stranded: 208
- no_vehicles_nearby: 11020

- Diagnostic Weighted Cost (secondary): 715809.040

## First 20 Step Statistics

- t=30.0: new=12, active=12, rejected=0, assigned=12, boarded=0, dropped=0
- t=60.0: new=13, active=13, rejected=0, assigned=13, boarded=1, dropped=0
- t=90.0: new=12, active=12, rejected=0, assigned=12, boarded=4, dropped=0
- t=120.0: new=8, active=8, rejected=0, assigned=8, boarded=2, dropped=0
- t=150.0: new=14, active=14, rejected=0, assigned=14, boarded=4, dropped=0
- t=180.0: new=18, active=18, rejected=0, assigned=18, boarded=2, dropped=0
- t=210.0: new=18, active=18, rejected=0, assigned=18, boarded=5, dropped=0
- t=240.0: new=24, active=24, rejected=0, assigned=24, boarded=7, dropped=2
- t=270.0: new=16, active=16, rejected=0, assigned=16, boarded=2, dropped=0
- t=300.0: new=19, active=19, rejected=0, assigned=19, boarded=6, dropped=1
- t=330.0: new=8, active=8, rejected=0, assigned=8, boarded=9, dropped=1
- t=360.0: new=7, active=7, rejected=0, assigned=7, boarded=6, dropped=0
- t=390.0: new=13, active=13, rejected=0, assigned=13, boarded=7, dropped=1
- t=420.0: new=12, active=12, rejected=0, assigned=12, boarded=11, dropped=1
- t=450.0: new=10, active=10, rejected=0, assigned=10, boarded=7, dropped=0
- t=480.0: new=15, active=15, rejected=0, assigned=15, boarded=7, dropped=1
- t=510.0: new=14, active=15, rejected=0, assigned=15, boarded=3, dropped=3
- t=540.0: new=14, active=14, rejected=0, assigned=14, boarded=2, dropped=1
- t=570.0: new=15, active=15, rejected=0, assigned=15, boarded=17, dropped=0
- t=600.0: new=8, active=9, rejected=0, assigned=9, boarded=10, dropped=2
