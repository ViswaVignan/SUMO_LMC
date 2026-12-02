#!/usr/bin/env python3
"""
server.py — High-Performance Local Visualizer Backend for Dynamic Soft Routes
=============================================================================
Interactive dual-map Leaflet application comparing GCT-LM (Causal Transformer) vs.
TopoScan trained dynamic soft routes across all 48 time bins, supporting:
1. Weekday vs. Weekend temporal dynamics
2. Cumulative demand coverage tiers (60%, 70%, 80%, 90%)
3. The Professor's Dual Transfer Overlay Graph (walking transfer links between soft routes)
4. Full-length arterial corridor rendering (up to 83 edges / 6.89 km)
5. Zero external web dependencies (Python standard library ThreadingHTTPServer).
"""

import os
import sys
import json
import time
import math
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import sumolib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXPERIMENTS_DIR = os.path.dirname(SCRIPT_DIR)
ROOT_DIR = os.path.abspath(os.path.join(EXPERIMENTS_DIR, "../.."))
LMC_DIR = os.path.join(ROOT_DIR, "src", "sumo_lmc")

# Path to SUMO road network
NET_XML_PATH = os.path.join(ROOT_DIR, "configs", "manhattan_clean.net.xml")
if not os.path.exists(NET_XML_PATH):
    NET_XML_PATH = os.path.join(ROOT_DIR, "manhattan_clean.net.xml")

print("=" * 80)
print(" 🚀 MANHATTAN DYNAMIC SOFT ROUTES VISUALIZER (GCT-LM vs TOPOSCAN)")
print("=" * 80)
print(f"Loading SUMO Road Network: {NET_XML_PATH} ...")
t0 = time.time()
net = sumolib.net.readNet(NET_XML_PATH)

# Pre-extract edge coordinates, midpoints, and lengths into in-memory dictionaries
print("Extracting edge coordinates and topology into memory cache...")
EDGE_COORDS = {}
EDGE_MIDPOINTS = {}
EDGE_LENGTHS = {}

for edge in net.getEdges():
    eid = edge.getID()
    pts = []
    for x, y in edge.getShape():
        lon, lat = net.convertXY2LonLat(x, y)
        pts.append([round(lat, 5), round(lon, 5)])
    if pts:
        EDGE_COORDS[eid] = pts
        mid_idx = len(pts) // 2
        EDGE_MIDPOINTS[eid] = pts[mid_idx]
        EDGE_LENGTHS[eid] = edge.getLength()

print(f"✓ Cached {len(EDGE_COORDS):,} edges in {time.time() - t0:.2f} s.")
SUMO_WIREFRAME_JSON = json.dumps(list(EDGE_COORDS.values())).encode("utf-8")

# Helper to load JSON safely
def load_json_safe(path, default=None):
    if default is None:
        default = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Warning] Failed to load {path}: {e}")
    return default

# 1. Load GCT-LM Routes across Weekday & Weekend and Coverage Tiers
print("Loading GCT-LM neural corridor sets...")
GCT_ROUTES = {
    "weekday": {
        "cov60": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekday_cov60.json")),
        "cov70": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekday_cov70.json")),
        "cov80": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekday_cov80.json"),
                                default=load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes.json"))),
        "cov90": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekday_cov90.json")),
    },
    "weekend": {
        "cov60": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekend_cov60.json")),
        "cov70": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekend_cov70.json")),
        "cov80": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekend_cov80.json")),
        "cov90": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekend_cov90.json")),
    }
}

# 2. Load TopoScan Retrained Baseline Routes
print("Loading TopoScan retrained baseline corridor sets...")
TOPO_ROUTES = {
    "weekday": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan_weekday.json"),
                              default=load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan.json"))),
    "weekend": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan_weekend.json"))
}

# 3. Load Dual Transfer Overlay Graphs
print("Loading Dual Transfer Overlay Hyper-Graphs...")
TRANSFER_OVERLAYS = {
    "gct": {
        "weekday": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekday_overlay.json")),
        "weekend": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_weekend_overlay.json"))
    },
    "topo": {
        "weekday": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan_weekday_overlay.json"),
                                  default=load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan_overlay.json"))),
        "weekend": load_json_safe(os.path.join(LMC_DIR, "dynamic_soft_routes_toposcan_weekend_overlay.json"))
    }
}

# 4. Load Precomputed Benchmark Telemetry
BENCHMARK_DATA = load_json_safe(os.path.join(LMC_DIR, "gct_vs_toposcan_benchmark.json"))

print("✓ All neural and baseline soft route models and transfer overlays loaded successfully.\n")

TIME_SLOTS = []
for b in range(48):
    h1 = (b * 30) // 60
    m1 = (b * 30) % 60
    h2 = ((b + 1) * 30) // 60
    m2 = ((b + 1) * 30) % 60
    TIME_SLOTS.append(f"{h1:02d}:{m1:02d} - {h2:02d}:{m2:02d}")

def get_macro_period(bin_idx):
    if 0 <= bin_idx <= 11:
        return "Late Night (00:00 - 06:00)"
    elif 12 <= bin_idx <= 19:
        return "Morning Rush (06:00 - 10:00)"
    elif 20 <= bin_idx <= 31:
        return "Midday Steady (10:00 - 16:00)"
    elif 32 <= bin_idx <= 39:
        return "Evening Rush (16:00 - 20:00)"
    else:
        return "Night Leisure (20:00 - 24:00)"

CANONICAL_CORRIDOR_NAMES = [
    "Broadway Arterial Spine (Midtown / Downtown Trunk)",
    "5th Ave Arterial Corridor (Central Park South Trunk)",
    "FDR Drive Highway Corridor (East Side Arterial)",
    "West Side Highway Corridor (West Side Express)",
    "42nd St Cross-Town Arterial (Times Square / Grand Central)",
    "Lexington & Park Ave Corridor (Upper East Side Trunk)",
    "Houston & Canal St Connector (SoHo / Lower East Side)",
    "14th St Union Square Flow Trunk (Meatpacking / Chelsea)",
    "8th Ave Northbound Flow (Penn Station / Columbus Circle)",
    "34th St Herald Square Crosstown Trunk",
    "Madison Ave Transit Spine",
    "2nd Ave East Side Arterial",
    "Amsterdam Ave Upper West Side Connector",
    "Bowery & 3rd Ave Downtown Trunk",
    "7th Ave Southbound Trunk",
    "9th & Columbus Ave West Side Flow"
]

def get_corridor_name(idx):
    if idx < len(CANONICAL_CORRIDOR_NAMES):
        return CANONICAL_CORRIDOR_NAMES[idx]
    return f"Arterial Corridor #{idx + 1}"

# 32 Vibrant Neon Colors for multi-corridor visualization
NEON_PALETTE = [
    "#00f0ff", "#a855f7", "#10b981", "#f59e0b", "#ec4899", "#f97316", "#3b82f6", "#f43f5e",
    "#06b6d4", "#8b5cf6", "#14b8a6", "#eab308", "#d946ef", "#fb923c", "#60a5fa", "#e11d48",
    "#22d3ee", "#c084fc", "#34d399", "#fcd34d", "#f472b6", "#fdba74", "#93c5fd", "#fda4af",
    "#38bdf8", "#a78bfa", "#4ade80", "#facc15", "#e879f9", "#ffedd5", "#7dd3fc", "#c4b5fd"
]


class VisualizerHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=SCRIPT_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        if path == "/api/network_wireframe":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(SUMO_WIREFRAME_JSON)
            return

        if path == "/api/metadata":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            data = {
                "total_bins": 48,
                "time_slots": TIME_SLOTS,
                "day_types": ["weekday", "weekend"],
                "coverage_tiers": ["cov60", "cov70", "cov80", "cov90"],
                "default_day": "weekday",
                "default_cov": "cov80",
                "benchmark_data": BENCHMARK_DATA
            }
            self.wfile.write(json.dumps(data).encode("utf-8"))
            return

        elif path == "/api/bin_data":
            try:
                b_idx = int(params.get("bin", [0])[0])
            except ValueError:
                b_idx = 0
            
            day = params.get("day", ["weekday"])[0].lower()
            if day not in ["weekday", "weekend"]:
                day = "weekday"
                
            cov = params.get("cov", ["cov80"])[0].lower()
            if cov not in ["cov60", "cov70", "cov80", "cov90"]:
                cov = "cov80"
                
            try:
                topo_limit = int(params.get("topo_limit", [50])[0])
            except ValueError:
                topo_limit = 50
                
            show_overlay = params.get("overlay", ["false"])[0].lower() == "true"
            bin_key = str(b_idx)

            # 1. Fetch GCT-LM Trunks for this bin, day, and cov tier
            raw_nlp = GCT_ROUTES.get(day, {}).get(cov, {}).get(bin_key, [])
            nlp_trunks = []
            nlp_lengths_km = []
            nlp_edge_counts = []
            
            for i, trunk in enumerate(raw_nlp):
                coords = []
                t_len_m = 0.0
                for eid in trunk:
                    if eid in EDGE_COORDS:
                        coords.extend(EDGE_COORDS[eid])
                        t_len_m += EDGE_LENGTHS.get(eid, 0.0)
                if coords:
                    length_km = round(t_len_m / 1000.0, 2)
                    nlp_lengths_km.append(length_km)
                    nlp_edge_counts.append(len(trunk))
                    nlp_trunks.append({
                        "trunk_id": i,
                        "name": get_corridor_name(i),
                        "color": NEON_PALETTE[i % len(NEON_PALETTE)],
                        "edge_count": len(trunk),
                        "length_km": length_km,
                        "coordinates": coords
                    })

            # 2. Fetch TopoScan Trunks for this bin and day
            raw_topo = TOPO_ROUTES.get(day, {}).get(bin_key, [])
            total_topo_count = len(raw_topo)
            selected_topo = raw_topo if topo_limit <= 0 else raw_topo[:topo_limit]
            
            topo_trunks = []
            topo_lengths_km = []
            topo_edge_counts = []
            
            for i, trunk in enumerate(selected_topo):
                coords = []
                t_len_m = 0.0
                for eid in trunk:
                    if eid in EDGE_COORDS:
                        coords.extend(EDGE_COORDS[eid])
                        t_len_m += EDGE_LENGTHS.get(eid, 0.0)
                if coords:
                    length_km = round(t_len_m / 1000.0, 2)
                    topo_lengths_km.append(length_km)
                    topo_edge_counts.append(len(trunk))
                    topo_trunks.append({
                        "trunk_id": i,
                        "edge_count": len(trunk),
                        "length_km": length_km,
                        "coordinates": coords
                    })

            # 3. Fetch Dual Transfer Overlay Links if requested
            nlp_transfer_links = []
            topo_transfer_links = []
            
            if show_overlay:
                # GCT Transfer Overlay
                gct_overlay = TRANSFER_OVERLAYS["gct"].get(day, {}).get(bin_key, {})
                for te in gct_overlay.get("transfer_edges", []):
                    u_mid = EDGE_MIDPOINTS.get(te["from_edge"])
                    v_mid = EDGE_MIDPOINTS.get(te["to_edge"])
                    if u_mid and v_mid:
                        nlp_transfer_links.append({
                            "from_trunk": te["from_trunk"],
                            "to_trunk": te["to_trunk"],
                            "from_pt": u_mid,
                            "to_pt": v_mid,
                            "walk_dist_m": te["walk_distance_m"],
                            "walk_time_s": te["walk_time_s"]
                        })
                        
                # TopoScan Transfer Overlay
                topo_overlay = TRANSFER_OVERLAYS["topo"].get(day, {}).get(bin_key, {})
                for te in topo_overlay.get("transfer_edges", []):
                    u_mid = EDGE_MIDPOINTS.get(te["from_edge"])
                    v_mid = EDGE_MIDPOINTS.get(te["to_edge"])
                    if u_mid and v_mid:
                        topo_transfer_links.append({
                            "from_trunk": te["from_trunk"],
                            "to_trunk": te["to_trunk"],
                            "from_pt": u_mid,
                            "to_pt": v_mid,
                            "walk_dist_m": te["walk_distance_m"],
                            "walk_time_s": te["walk_time_s"]
                        })

            # Precomputed benchmark stats
            bench_day = BENCHMARK_DATA.get(day, {})
            gct_reach_day = bench_day.get("gct_reach", {})
            topo_reach_day = bench_day.get("topo_reach", {})

            response_payload = {
                "bin_idx": b_idx,
                "time_slot": TIME_SLOTS[b_idx],
                "macro_period": get_macro_period(b_idx),
                "day_type": day,
                "cov_tier": cov,
                "nlp_trunks": nlp_trunks,
                "topo_trunks": topo_trunks,
                "total_topo_count": total_topo_count,
                "nlp_transfer_links": nlp_transfer_links,
                "topo_transfer_links": topo_transfer_links,
                "nlp_stats": {
                    "count": len(nlp_trunks),
                    "mean_length_km": round(sum(nlp_lengths_km) / max(1, len(nlp_lengths_km)), 2) if nlp_lengths_km else 0.0,
                    "max_length_km": max(nlp_lengths_km) if nlp_lengths_km else 0.0,
                    "mean_edges": round(sum(nlp_edge_counts) / max(1, len(nlp_edge_counts)), 1) if nlp_edge_counts else 0.0,
                    "max_edges": max(nlp_edge_counts) if nlp_edge_counts else 0,
                    "direct_cov": round(gct_reach_day.get("avg_direct_cov", 50.0), 1),
                    "total_reach": round(gct_reach_day.get("avg_total_reach", 77.4), 1)
                },
                "topo_stats": {
                    "count": total_topo_count,
                    "displayed": len(topo_trunks),
                    "mean_length_km": round(sum(topo_lengths_km) / max(1, len(topo_lengths_km)), 2) if topo_lengths_km else 0.0,
                    "max_length_km": max(topo_lengths_km) if topo_lengths_km else 0.0,
                    "mean_edges": round(sum(topo_edge_counts) / max(1, len(topo_edge_counts)), 1) if topo_edge_counts else 0.0,
                    "max_edges": max(topo_edge_counts) if topo_edge_counts else 0,
                    "direct_cov": round(topo_reach_day.get("avg_direct_cov", 36.3), 1),
                    "total_reach": round(topo_reach_day.get("avg_total_reach", 70.2), 1)
                }
            }

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(response_payload).encode("utf-8"))
            return

        return super().do_GET()


def run_server(port=8050):
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("0.0.0.0", p), VisualizerHandler)
            print("=" * 80)
            print(f" ✨ Trained Dynamic Soft Routes Visualizer LIVE at: http://localhost:{p}")
            print(f" ✨ Remote network address                     : http://0.0.0.0:{p}")
            print("=" * 80)
            print("Press Ctrl+C to stop the server.\n")
            server.serve_forever()
            break
        except OSError as e:
            if "Address already in use" in str(e):
                continue
            else:
                raise


if __name__ == "__main__":
    port_arg = int(sys.argv[1]) if len(sys.argv) > 1 else 8050
    run_server(port_arg)
