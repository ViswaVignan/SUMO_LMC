# Simulation Summary (gct_lm_transfer | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 2548
- Completed Requests: 2523 (99.02% service rate)
- Rejected Requests: 13 | Evacuated: 13 | Pending: 4
- Total Fleet VKT: 16691.99 km | Empty VKT: 6480.69 km (38.83%)
- Passenger-km: 16679.44 km | Veh-km / Pax-km: 1.001
- Wait Time: Mean 392.4s | Median 151.5s | P95 1622.2s
- In-Vehicle Travel Time: Mean 1451.8s | P95 3473.8s
- Detour Ratio: Mean 5.575x | P95 15.043x
- Mean Walk Distance: 61.0 m
- Mean Dispatch Compute Time / 30s step: 892.10 ms
- Total SUMO Teleports: 324
- Virtual Parking Share: 78.61%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 1173 (46.5%)
- Layer-2 2-Hop Transfer: 512 (20.3%)
- Point-to-Point Fallback: 838 (33.2%)
- Transfer Telemetry: planned=520, leg1_done=519, completed_2hop=512, leg2_stranded=0, mean_xfer_walk=177.0m, mean_xfer_wait=254.0s

### Rejection Reasons
- deadlock_timeout_onboard: 13

- Diagnostic Weighted Cost (secondary): 23491.268

## First 20 Step Statistics

- t=30.0: new=49, active=49, rejected=0, assigned=49, boarded=0, dropped=0
- t=60.0: new=46, active=46, rejected=0, assigned=46, boarded=7, dropped=0
- t=90.0: new=50, active=50, rejected=0, assigned=50, boarded=11, dropped=0
- t=120.0: new=43, active=43, rejected=0, assigned=43, boarded=28, dropped=0
- t=150.0: new=50, active=50, rejected=0, assigned=50, boarded=16, dropped=1
- t=180.0: new=52, active=52, rejected=0, assigned=52, boarded=12, dropped=0
- t=210.0: new=39, active=39, rejected=0, assigned=39, boarded=35, dropped=1
- t=240.0: new=55, active=55, rejected=0, assigned=55, boarded=30, dropped=1
- t=270.0: new=48, active=48, rejected=0, assigned=48, boarded=17, dropped=0
- t=300.0: new=50, active=50, rejected=0, assigned=50, boarded=48, dropped=1
- t=330.0: new=43, active=43, rejected=0, assigned=43, boarded=31, dropped=2
- t=360.0: new=47, active=47, rejected=0, assigned=46, boarded=16, dropped=0
- t=390.0: new=48, active=49, rejected=0, assigned=49, boarded=53, dropped=6
- t=420.0: new=50, active=51, rejected=0, assigned=51, boarded=40, dropped=4
- t=450.0: new=45, active=46, rejected=0, assigned=46, boarded=18, dropped=2
- t=480.0: new=54, active=55, rejected=0, assigned=54, boarded=61, dropped=5
- t=510.0: new=39, active=40, rejected=0, assigned=40, boarded=39, dropped=7
- t=540.0: new=51, active=52, rejected=0, assigned=52, boarded=25, dropped=5
- t=570.0: new=41, active=42, rejected=0, assigned=42, boarded=60, dropped=6
- t=600.0: new=33, active=34, rejected=0, assigned=34, boarded=38, dropped=7
