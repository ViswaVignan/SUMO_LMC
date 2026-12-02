"""
visualize_soft_routes.py — Static Folium HTML Map & Interactive Visualizer Launcher
"""
import json
import sumolib
import folium
import random
import os
import sys
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))

# Launch interactive web visualizer if --interactive or -i passed
if "--interactive" in sys.argv or "-i" in sys.argv:
    web_launcher = os.path.join(ROOT_DIR, "experiments", "eval_24hr_head_to_head", "visualize_soft_routes.py")
    if os.path.exists(web_launcher):
        sys.exit(subprocess.call([sys.executable, web_launcher] + [a for a in sys.argv[1:] if a not in ("--interactive", "-i")]))

net_path = os.path.join(ROOT_DIR, "configs", "manhattan_clean.net.xml")
if not os.path.exists(net_path):
    net_path = os.path.join(SCRIPT_DIR, "manhattan_clean.net.xml")

routes_path = os.path.join(SCRIPT_DIR, "dynamic_soft_routes.json")
if not os.path.exists(routes_path):
    routes_path = "dynamic_soft_routes.json"

print("Loading network (this may take a few seconds)...")
net = sumolib.net.readNet(net_path)

print(f"Loading {routes_path}...")
with open(routes_path) as f:
    routes = json.load(f)

print(f"Loaded {len(routes)} time bins.")

sorted_bins = sorted(routes.keys(), key=lambda x: int(x) if x.isdigit() else x)

colors = [
    'red', 'blue', 'green', 'purple', 'orange', 'darkred', 'lightred', 
    'darkblue', 'darkgreen', 'cadetblue', 'darkpurple', 'pink', 'lightblue', 'lightgreen'
]

chunk_size = 12
for chunk_idx in range(0, len(sorted_bins), chunk_size):
    chunk_bins = sorted_bins[chunk_idx:chunk_idx + chunk_size]
    
    m = folium.Map(location=[40.7831, -73.9712], zoom_start=12, tiles="cartodbpositron")
    added_any = False
    
    for bin_key in chunk_bins:
        trunks = routes[bin_key]
        if not trunks:
            continue
            
        if bin_key.isdigit():
            bin_num = int(bin_key)
            hours = (bin_num * 1800) // 3600
            mins = ((bin_num * 1800) % 3600) // 60
            time_label = f"{hours:02d}:{mins:02d} - {hours + (mins+30)//60:02d}:{(mins+30)%60:02d} (Sim Time: {bin_num * 1800}s)"
        else:
            time_label = str(bin_key)
            
        show_layer = not added_any
        fg = folium.FeatureGroup(name=f"Bin {bin_key}: {time_label}", show=show_layer)
        added_any = True
        
        for i, trunk in enumerate(trunks):
            path_coords = []
            for edge_id in trunk:
                try:
                    edge = net.getEdge(edge_id)
                    for x, y in edge.getShape():
                        lon, lat = net.convertXY2LonLat(x, y)
                        path_coords.append((lat, lon))
                except Exception:
                    pass
            
            if path_coords:
                color = colors[i % len(colors)]
                folium.PolyLine(
                    path_coords, 
                    color=color, 
                    weight=5, 
                    opacity=0.8, 
                    tooltip=f"Time Bin {bin_key} | Trunk {i} | {len(trunk)} edges"
                ).add_to(fg)
                
        fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    start_hr = (chunk_idx * 1800) // 3600
    end_hr = min(24, start_hr + 6)
    out_file = os.path.join(SCRIPT_DIR, f"interactive_soft_routes_{start_hr:02d}h_to_{end_hr:02d}h.html")
    m.save(out_file)
    print(f"Successfully generated dynamic map: {out_file}")

print("You can now open these HTML files in your web browser, or run with --interactive for the real-time web visualizer app!")
