#!/usr/bin/env python3
"""
compare_subset_and_coverage.py — Comprehensive Benchmark Analyzer
=================================================================
Parses results from experiments/eval_subset_and_coverage/results
and generates SUBSET_AND_COVERAGE_COMPARISON.md with full tables across
subset sizes (k=3, k=4), coverage tiers (60%, 70%, 80%, 90%, 95%, 100%),
and hop routing mode breakdowns (direct vs transfer vs fallback).
"""

import os
import sys
import glob
import re
import json
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_BASE = os.path.join(SCRIPT_DIR, "results")
REPORT_PATH = os.path.join(SCRIPT_DIR, "SUBSET_AND_COVERAGE_COMPARISON.md")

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
        "completed": best_completed,
        "assigned": 0,
        "rejected": 0,
        "wait_s": 0.0,
        "ivtt_s": 0.0,
        "journey_s": 0.0,
        "direct_pax": 0,
        "direct_pct": 0.0,
        "transfer_pax": 0,
        "transfer_pct": 0.0,
        "fallback_pax": 0,
        "fallback_pct": 0.0,
    }
    
    m_assn = re.search(r"Passengers assigned:\s*(\d+)", text)
    if m_assn: metrics["assigned"] = int(m_assn.group(1))
    
    m_rej = re.search(r"Passengers rejected \(timeout\):\s*(\d+)", text)
    if m_rej: metrics["rejected"] = int(m_rej.group(1))
    
    m_wait = re.search(r"Average waiting time:\s*([\d\.]+)\s*s", text)
    if m_wait: metrics["wait_s"] = float(m_wait.group(1))
    
    m_ivtt = re.search(r"Average in-vehicle travel time \(pure IVTT\):\s*([\d\.]+)\s*s", text)
    if m_ivtt: metrics["ivtt_s"] = float(m_ivtt.group(1))
    
    m_jny = re.search(r"Average total journey time \(door-to-door\):\s*([\d\.]+)\s*s", text)
    if m_jny: metrics["journey_s"] = float(m_jny.group(1))
    
    # Hop / Routing mode
    m_dir = re.search(r"Direct Single-Trunk \(0 Transfers\):\s*(\d+)\s*\(([\d\.]+)%\)", text)
    if m_dir:
        metrics["direct_pax"] = int(m_dir.group(1))
        metrics["direct_pct"] = float(m_dir.group(2))
        
    m_trf = re.search(r"Overlay Transfer \(1 Transfer\):\s*(\d+)\s*\(([\d\.]+)%\)", text)
    if m_trf:
        metrics["transfer_pax"] = int(m_trf.group(1))
        metrics["transfer_pct"] = float(m_trf.group(2))
        
    m_flb = re.search(r"Fallback / Off-Corridor:\s*(\d+)\s*\(([\d\.]+)%\)", text)
    if m_flb:
        metrics["fallback_pax"] = int(m_flb.group(1))
        metrics["fallback_pct"] = float(m_flb.group(2))
        
    total_req = metrics["assigned"] + metrics["rejected"]
    metrics["svc_rate"] = round(metrics["completed"] / total_req * 100, 2) if total_req > 0 else 0.0
    return metrics

def generate_report():
    days = ["tuesday", "saturday"]
    tiers = [60, 70, 80, 90, 95, 100]
    ks = [3, 4]
    
    all_data = {}
    for d in days:
        for k in ks:
            for pct in tiers:
                name = f"{d}_cov{pct}_k{k}"
                run_dir = os.path.join(RESULTS_BASE, name)
                if os.path.exists(run_dir):
                    parsed = parse_run(run_dir)
                    if parsed:
                        all_data[(d, k, pct)] = parsed

    lines = []
    lines.append("# Master Evaluation: Subset Sizes (k=3, k=4) & Coverage Tiers (60% to 100%)\n")
    lines.append("Evaluates the combined impact of Alonso-Mora RTV pooling capacity ($k=3, 4$), ")
    lines.append("network corridor supply (60%, 70%, 80%, 90%, 95%, 100% coverage tiers), and ")
    lines.append("multi-hop transfer overlay routing under Pure Reactive dispatch (300 vehicles).\n")
    
    for d in days:
        day_title = "Tuesday (Weekday Commuter Demand)" if d == "tuesday" else "Saturday (Weekend Nightlife / Leisure Demand)"
        lines.append(f"## {day_title}\n")
        lines.append("| Metric | Cov60% (k=3) | Cov60% (k=4) | Cov70% (k=3) | Cov70% (k=4) | Cov80% (k=3) | Cov80% (k=4) | Cov90% (k=3) | Cov90% (k=4) | Cov95% (k=3) | Cov95% (k=4) | Cov100% (k=3) | Cov100% (k=4) |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
        
        row_comp = ["**Completed Trips**"]
        row_svc = ["**Service Rate %**"]
        row_rej = ["**Rejections**"]
        row_wait = ["**Mean Wait (s)**"]
        row_ivtt = ["**Pure IVTT (s)**"]
        row_dir = ["**Direct Rides (0-Hop)**"]
        row_trf = ["**Transfer Rides (1-Hop)**"]
        row_flb = ["**Fallback Rides**"]
        
        for pct in tiers:
            for k in ks:
                item = all_data.get((d, k, pct))
                if item:
                    row_comp.append(f"{item['completed']:,}")
                    row_svc.append(f"{item['svc_rate']:.1f}%")
                    row_rej.append(f"{item['rejected']:,}")
                    row_wait.append(f"{item['wait_s']:.1f}s")
                    row_ivtt.append(f"{item['ivtt_s']:.1f}s")
                    row_dir.append(f"{item['direct_pax']:,} ({item['direct_pct']:.1f}%)")
                    row_trf.append(f"{item['transfer_pax']:,} ({item['transfer_pct']:.1f}%)")
                    row_flb.append(f"{item['fallback_pax']:,} ({item['fallback_pct']:.1f}%)")
                else:
                    for r in [row_comp, row_svc, row_rej, row_wait, row_ivtt, row_dir, row_trf, row_flb]:
                        r.append("Pending")
                        
        for r in [row_comp, row_svc, row_rej, row_wait, row_ivtt, row_dir, row_trf, row_flb]:
            lines.append("| " + " | ".join(r) + " |")
        lines.append("\n")

    report_text = "\n".join(lines)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report_text)
    print(f"[REPORT] Saved comparative report to: {REPORT_PATH}")
    return report_text

if __name__ == "__main__":
    generate_report()

