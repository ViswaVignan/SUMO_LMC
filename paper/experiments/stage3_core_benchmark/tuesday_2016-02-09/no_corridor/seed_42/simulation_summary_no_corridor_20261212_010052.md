# Simulation Summary (no_corridor | Tuesday | seed=42)

## Primary Physical ITS Metrics
- Total Requests: 30304
- Completed Requests: 23039 (76.03% service rate)
- Rejected Requests: 7221 | Evacuated: 36 | Pending: 39
- Total Fleet VKT: 72960.72 km | Empty VKT: 7060.33 km (9.68%)
- Passenger-km: 144424.52 km | Veh-km / Pax-km: 0.505
- Wait Time: Mean 741.8s | Median 723.0s | P95 1301.0s
- In-Vehicle Travel Time: Mean 1326.2s | P95 3100.0s
- Detour Ratio: Mean 5.871x | P95 13.669x
- Mean Walk Distance: 23.1 m
- Mean Dispatch Compute Time / 30s step: 933.02 ms
- Total SUMO Teleports: 3
- Virtual Parking Share: 42.84%
- Curb Dwell Time Setting: 0.0 s | Transfers Disabled: False

## Layer-2 Transfer & Routing Breakdown (Completed)
- Direct 1-Hop Corridor: 0 (0.0%)
- Layer-2 2-Hop Transfer: 0 (0.0%)
- Point-to-Point Fallback: 23039 (100.0%)
- Transfer Telemetry: planned=0, leg1_done=0, completed_2hop=0, leg2_stranded=0, mean_xfer_walk=0.0m, mean_xfer_wait=0.0s

### Rejection Reasons
- deadlock_timeout_onboard: 36
- no_vehicles_nearby: 7185

- Diagnostic Weighted Cost (secondary): 488437.744

## First 20 Step Statistics

- t=30.0: new=2, active=2, rejected=0, assigned=2, boarded=0, dropped=0
- t=60.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=0
- t=90.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=120.0: new=3, active=3, rejected=0, assigned=3, boarded=1, dropped=0
- t=150.0: new=10, active=10, rejected=0, assigned=10, boarded=2, dropped=0
- t=180.0: new=4, active=4, rejected=0, assigned=4, boarded=4, dropped=0
- t=210.0: new=5, active=5, rejected=0, assigned=5, boarded=4, dropped=1
- t=240.0: new=7, active=7, rejected=0, assigned=7, boarded=6, dropped=0
- t=270.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=300.0: new=6, active=6, rejected=0, assigned=6, boarded=8, dropped=0
- t=330.0: new=3, active=3, rejected=0, assigned=3, boarded=6, dropped=0
- t=360.0: new=3, active=3, rejected=0, assigned=3, boarded=3, dropped=0
- t=390.0: new=1, active=1, rejected=0, assigned=1, boarded=4, dropped=2
- t=420.0: new=6, active=6, rejected=0, assigned=6, boarded=2, dropped=0
- t=450.0: new=4, active=4, rejected=0, assigned=4, boarded=1, dropped=0
- t=480.0: new=5, active=5, rejected=0, assigned=5, boarded=10, dropped=1
- t=510.0: new=2, active=2, rejected=0, assigned=2, boarded=2, dropped=1
- t=540.0: new=7, active=7, rejected=0, assigned=7, boarded=5, dropped=0
- t=570.0: new=2, active=2, rejected=0, assigned=2, boarded=7, dropped=0
- t=600.0: new=4, active=4, rejected=0, assigned=4, boarded=0, dropped=3
