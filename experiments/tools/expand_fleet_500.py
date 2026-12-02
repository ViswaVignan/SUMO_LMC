import json
import random
import os
import sumolib

net_file = "configs/manhattan_clean.net.xml"
net = sumolib.net.readNet(net_file)
scc_edges = set(json.load(open("configs/lscc_edges.json")))
scc_nodes = set()
for e in net.getEdges():
    if e.getID() in scc_edges:
        scc_nodes.add(e.getFromNode().getID())
        scc_nodes.add(e.getToNode().getID())

node_coords = {n.getID(): n.getCoord() for n in net.getNodes() if n.getID() in scc_nodes}
min_x = min(c[0] for c in node_coords.values())
min_y = min(c[1] for c in node_coords.values())

adj_drive = {}
for e in net.getEdges():
    if e.getID() in scc_edges and e.allows("passenger"):
        fn = e.getFromNode().getID()
        tn = e.getToNode().getID()
        adj_drive.setdefault(fn, []).append((tn, e.getLength()))

cells = {}
for n in scc_nodes:
    cx = int((node_coords[n][0] - min_x) // 500.0)
    cy = int((node_coords[n][1] - min_y) // 500.0)
    cells.setdefault((cx, cy), []).append(n)
active_cells = sorted(list(cells.keys()))

tues_path = "experiments/eval_24hr_head_to_head/tuesday/simulation_state_tuesday.json"
with open(tues_path, "r") as f:
    tues_state = json.load(f)

existing = tues_state["vehicles"]
print(f"Loaded existing {len(existing)} vehicles from Tuesday.")

random.seed(99) # Separate clean seed for expansion
extra_vehicles = []
for v_idx in range(len(existing), 500):
    start_cell = random.choice(active_cells)
    start_node = random.choice(cells[start_cell])
    nbrs = adj_drive.get(start_node, [])
    route_nodes = [start_node, nbrs[0][0]] if nbrs else [start_node]
    sx, sy = node_coords[start_node]
    extra_vehicles.append({
        "id": f"v{v_idx}",
        "label": f"veh_{start_cell}",
        "capacity": 4,
        "delta_max": 1000.0,
        "cost_per_km": 1.0,
        "speed_m_s": 8.33,
        "start_node": start_node,
        "start_xy": [round(sx, 1), round(sy, 1)],
        "base_route": route_nodes
    })

combined = existing + extra_vehicles
print(f"Total fleet now: {len(combined)} vehicles.")

tues_state["vehicles"] = combined
with open(tues_path, "w") as f:
    json.dump(tues_state, f)
print(f"Saved {len(combined)} vehicles to {tues_path}.")

sat_path = "experiments/eval_24hr_head_to_head/saturday/simulation_state_saturday.json"
with open(sat_path, "r") as f:
    sat_state = json.load(f)
sat_state["vehicles"] = combined
with open(sat_path, "w") as f:
    json.dump(sat_state, f)
print(f"Saved {len(combined)} vehicles to {sat_path}.")
