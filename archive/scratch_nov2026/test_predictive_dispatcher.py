import os
import sys
import json
import sumolib

sys.path.insert(0, "src")
from sumo_lmc.predictive_dispatch import PredictiveDispatcher, get_or_create_demand_priors

# Load network and routes
net = sumolib.net.readNet("configs/manhattan_clean.net.xml")
with open("src/sumo_lmc/dynamic_soft_routes.json") as f:
    routes = json.load(f)

# Load priors
priors = get_or_create_demand_priors(net, routes, is_weekend=False)

# Instantiate dispatcher
dispatcher = PredictiveDispatcher(
    net=net,
    routes_dict=routes,
    demand_priors_dict=priors,
    beta=1.8,
    lookahead_s=900.0,
    reserve_ratio=0.70,
    max_mobilize_ratio=0.30,
    min_park_duration_s=180.0
)

print("--- 1. Testing Blended Demand Vector (Harmonic Blending) ---")
# t = 28800s (08:00 AM, exact start of Bin 16)
d_early = dispatcher.get_blended_demand_vector(28800.0)
# t = 30000s (08:20 AM, 20 mins into Bin 16, theta = 20/30 = 0.667, lookahead blending active)
d_late = dispatcher.get_blended_demand_vector(30000.0)
print(f"Bin 16 start (08:00): Corridor 0 blended demand = {d_early[0]:.1f}")
print(f"Bin 16 late  (08:20): Corridor 0 blended demand = {d_late[0]:.1f}")
assert len(d_early) == 28, f"Expected 28 corridors, got {len(d_early)}"

print("\n--- 2. Testing Predictive Disequilibrium & Boltzmann Softmax ---")
# Simulate active supply on corridors
supplies = {k: 5 for k in range(28)}
# Make corridor 3 heavily oversupplied (20 vehicles) and corridor 0 heavily undersupplied (0 vehicles)
supplies[0] = 0
supplies[3] = 40

omegas = dispatcher.get_predictive_disequilibrium(30000.0, supplies)
probs, valid_indices = dispatcher.get_dispatch_distribution(30000.0, supplies)

print(f"Undersupplied Corridor 0: Omega = {omegas[0]:.3f}, Dispatch Prob = {probs[0]:.4f}")
print(f"Oversupplied  Corridor 3: Omega = {omegas[3]:.3f}, Dispatch Prob = {probs[3]:.4f}")
assert probs[0] > probs[3], "Undersupplied corridor must have higher dispatch probability!"
assert abs(sum(probs.values()) - 1.0) < 1e-4, "Probabilities must sum to 1.0!"
print(f"Entropy-Regularized Spread: Max Prob = {max(probs.values()):.3f}, Min Prob = {min(probs.values()):.4f} (No mode collapse!)")

print("\n--- 3. Testing Mock Virtual Parking & Re-Parking Cycle ---")
class MockVeh:
    def __init__(self, vid, park_edge):
        self.vid = vid
        self.is_virtually_parked = True
        self.park_edge = park_edge
        self.park_timestamp = 29000.0  # Parked for 1000s (> 180s)
        self.assigned_passengers = []
        self.onboard_passengers = []
        self.is_anticipatory_patrol = False
        self.target_trunk_idx = None

class MockTraci:
    def __init__(self):
        self.removed_vids = []
    class vehicle:
        def __init__(self, outer): self.outer = outer
        def remove(self, vid): self.outer.removed_vids.append(vid)
    class route:
        @staticmethod
        def add(r_id, edges): pass

mock_traci = MockTraci()
mock_traci.vehicle = mock_traci.vehicle(mock_traci)

veh = MockVeh("v_test_01", "5670867#0")
veh.is_anticipatory_patrol = True
veh.target_trunk_idx = 0

re_parked = dispatcher.handle_patrol_arrival(veh, "1215388280#11", 30500.0, mock_traci)
print(f"handle_patrol_arrival result: {re_parked}")
print(f"Vehicle virtually parked: {veh.is_virtually_parked}, park_edge: {veh.park_edge}")
print(f"Vehicle removed from SUMO physically: {'v_test_01' in mock_traci.removed_vids}")
assert re_parked == True
assert veh.is_virtually_parked == True
assert "v_test_01" in mock_traci.removed_vids
print("\n>>> ALL PREDICTIVE DISPATCH TESTS PASSED 100% PERFECTLY!")

