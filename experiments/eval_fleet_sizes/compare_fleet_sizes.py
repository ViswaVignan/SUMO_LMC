#!/usr/bin/env python3
"""
compare_fleet_sizes.py — Fleet Size Elasticity Benchmark (300 vs 400 vs 500 Vehicles)
=====================================================================================
Compiles a comparative report across fleet sizes for Tuesday and Saturday.
"""

import os
import sys
import glob
import re
import json
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")

RUN_DIRS = {
    "Tuesday": {
        300: os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/results"),
        400: os.path.join(RESULTS_BASE, "tuesday_fleet400"),
        500: os.path.join(RESULTS_BASE, "tuesday_fleet500"),
    },
    "Saturday": {
        300: os.path.join(PROJECT_ROOT, "experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/results"),
        400: os.path.join(RESULTS_BASE, "saturday_fleet400"),
        500: os.path.join(RESULTS_BASE, "saturday_fleet500"),
    }
}

def parse_run(run_dir):
    summaries = glob.glob(os.path.join(run_dir, "simulation_summary_*.md"))
    if not summaries:
        return None
        
    best_summary = None
    best_completed = -1
    for s_path in summaries:
        with open(s_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        m = re.search(r"Passengers completed \(dropped off\):\s*(\d+)", content)
        if m:
            comp = int(m.group(1))
            if comp > best_completed:
                best_completed = comp
                best_summary = (s_path, content)
                
    if not best_summary:
        return None
        
    s_path, text = best_summary
    metrics = {
        "file": os.path.basename(s_path),
        "total_cost": 0.0,
        "completed": 0,
        "rejected": 0,
        "assigned": 0,
        "avg_wait_s": 0.0,
        "avg_ivtt_s": 0.0,
        "avg_journey_s": 0.0,
        "service_rate": 0.0,
        "rejection_rate": 0.0,
    }
    
    m = re.search(r"Total system cost:\s*([\d\.]+)", text)
    if m: metrics["total_cost"] = float(m.group(1))
    
    m = re.search(r"Passengers completed \(dropped off\):\s*(\d+)", text)
    if m: metrics["completed"] = int(m.group(1))
    
    m = re.search(r"Passengers rejected \(timeout\):\s*(\d+)", text)
    if m: metrics["rejected"] = int(m.group(1))
    
    m = re.search(r"Passengers assigned:\s*(\d+)", text)
    if m: metrics["assigned"] = int(m.group(1))
    
    m = re.search(r"Average waiting time:\s*([\d\.]+) s", text)
    if m: metrics["avg_wait_s"] = float(m.group(1))
    
    m = re.search(r"Average in-vehicle travel time \(pure IVTT\):\s*([\d\.]+) s", text)
    if m: metrics["avg_ivtt_s"] = float(m.group(1))
    
    m = re.search(r"Average total journey time \(door-to-door\):\s*([\d\.]+) s", text)
    if m: metrics["avg_journey_s"] = float(m.group(1))
    
    total_req = metrics["completed"] + metrics["rejected"]
    if total_req > 0:
        metrics["service_rate"] = (metrics["completed"] / total_req) * 100.0
        metrics["rejection_rate"] = (metrics["rejected"] / total_req) * 100.0
        
    return metrics

def compare_fleets():
    out = []
    out.append("# 🚗 Fleet Size Elasticity Benchmark (300 vs 400 vs 500 Vehicles)")
    out.append("\n**Evaluation Scope:** 2 Complete 24-Hour Days (86,400s horizon)")
    out.append("**Dataset:** Unseen February 2016 Test Records (10% Demand Sample)\n")
    
    for day in ["Tuesday", "Saturday"]:
        out.append(f"## {day} Empirical Results Across Fleet Sizes")
        out.append("| Metric | 300 Vehicles (Baseline) | 400 Vehicles (+33%) | 500 Vehicles (+67%) | Elasticity (500 vs 300 Δ) |")
        out.append("| :--- | :---: | :---: | :---: | :---: |")
        
        d300 = parse_run(RUN_DIRS[day][300])
        d400 = parse_run(RUN_DIRS[day][400])
        d500 = parse_run(RUN_DIRS[day][500])
        
        def g(d, k, fmt="{}"):
            if not d: return "Pending"
            return fmt.format(d.get(k, 0))
            
        def diff(d_a, d_b, k, fmt="{:+.1f}"):
            if not d_a or not d_b: return "Pending"
            return fmt.format(d_a.get(k, 0) - d_b.get(k, 0))
            
        out.append(f"| **Completed Trips** | **{g(d300, 'completed', '{:,}')}** | **{g(d400, 'completed', '{:,}')}** | **{g(d500, 'completed', '{:,}')}** | **{diff(d500, d300, 'completed', '{:+,d}')}** |")
        out.append(f"| Rejections | {g(d300, 'rejected', '{:,}')} | {g(d400, 'rejected', '{:,}')} | {g(d500, 'rejected', '{:,}')} | {diff(d500, d300, 'rejected', '{:+,d}')} |")
        out.append(f"| Service Rate (%) | {g(d300, 'service_rate', '{:.2f}%')} | {g(d400, 'service_rate', '{:.2f}%')} | {g(d500, 'service_rate', '{:.2f}%')} | {diff(d500, d300, 'service_rate', '{:+.2f}%')} |")
        out.append(f"| **Total System Cost** | **{g(d300, 'total_cost', '{:,.1f}')}** | **{g(d400, 'total_cost', '{:,.1f}')}** | **{g(d500, 'total_cost', '{:,.1f}')}** | **{diff(d500, d300, 'total_cost', '{:+,.1f}')}** |")
        out.append(f"| Mean Wait Time (s) | {g(d300, 'avg_wait_s', '{:.1f}s')} | {g(d400, 'avg_wait_s', '{:.1f}s')} | {g(d500, 'avg_wait_s', '{:.1f}s')} | {diff(d500, d300, 'avg_wait_s', '{:+.1f}s')} |")
        out.append(f"| Door-to-Door Journey (s) | {g(d300, 'avg_journey_s', '{:.1f}s')} | {g(d400, 'avg_journey_s', '{:.1f}s')} | {g(d500, 'avg_journey_s', '{:.1f}s')} | {diff(d500, d300, 'avg_journey_s', '{:+.1f}s')} |\n")
        
    report = "\n".join(out)
    out_file = os.path.join(SCRIPT_DIR, "FLEET_SIZE_COMPARISON.md")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    return report

if __name__ == "__main__":
    compare_fleets()

