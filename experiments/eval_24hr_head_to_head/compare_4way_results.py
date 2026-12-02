#!/usr/bin/env python3
"""
compare_4way_results.py — Unified 4-Way 24-Hour Comparative Evaluator
=====================================================================
Reads per-bin and summary outputs from:
  - Tuesday TopoScan vs Tuesday NLP (GCT-LM)
  - Saturday TopoScan vs Saturday NLP (GCT-LM)

Generates:
  - HEAD_TO_HEAD_24HR_COMPARISON.md
  - 4-Way Comparison Charts
"""

import os
import glob
import re
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_MD = os.path.join(SCRIPT_DIR, "HEAD_TO_HEAD_24HR_COMPARISON.md")

RUNS = {
    "Tuesday_TopoScan": os.path.join(SCRIPT_DIR, "tuesday/toposcan/results"),
    "Tuesday_NLP": os.path.join(SCRIPT_DIR, "tuesday/nlp_gct_lm/results"),
    "Saturday_TopoScan": os.path.join(SCRIPT_DIR, "saturday/toposcan/results"),
    "Saturday_NLP": os.path.join(SCRIPT_DIR, "saturday/nlp_gct_lm/results"),
}

def load_latest_summary_md(res_dir, prefix):
    md_files = glob.glob(os.path.join(res_dir, f"simulation_summary_{prefix}_*.md"))
    if not md_files:
        return {}
    latest_file = max(md_files, key=os.path.getmtime)
    metrics = {}
    try:
        with open(latest_file, "r", encoding="utf-8") as f:
            text = f.read()
        m_cost = re.search(r"Total system cost:\s*([\d\.]+)", text)
        m_assn = re.search(r"Passengers assigned:\s*(\d+)", text)
        m_comp = re.search(r"Passengers completed \(dropped off\):\s*(\d+)", text)
        m_rej = re.search(r"Passengers rejected \(timeout\):\s*(\d+)", text)
        m_evac = re.search(r"Passengers evacuated \(failed mid-ride\):\s*(\d+)", text)
        m_wait = re.search(r"Average waiting time:\s*([\d\.]+)\s*s", text)
        m_ivtt = re.search(r"Average in-vehicle travel time \(pure IVTT\):\s*([\d\.]+)\s*s", text)
        m_d2d = re.search(r"Average total journey time \(door-to-door\):\s*([\d\.]+)\s*s", text)
        if m_cost: metrics["system_cost"] = float(m_cost.group(1))
        if m_assn: metrics["assigned_pax"] = int(m_assn.group(1))
        if m_comp: metrics["completed_pax"] = int(m_comp.group(1))
        if m_rej: metrics["rejected_pax"] = int(m_rej.group(1))
        if m_evac: metrics["evacuated_pax"] = int(m_evac.group(1))
        if m_wait: metrics["avg_wait_s"] = float(m_wait.group(1))
        if m_ivtt: metrics["avg_ivtt_s"] = float(m_ivtt.group(1))
        if m_d2d: metrics["avg_d2d_s"] = float(m_d2d.group(1))
    except Exception:
        pass
    return metrics

def load_metrics_csv(res_dir, prefix):
    csv_file = os.path.join(res_dir, f"metrics_per_bin_{prefix}.csv")
    if os.path.exists(csv_file):
        df = pd.read_csv(csv_file)
        if not df.empty:
            return df
    return None

def main():
    print("=" * 75)
    print(" 4-WAY 24-HOUR EVALUATOR: TopoScan vs NLP (Tuesday & Saturday)")
    print("=" * 75)

    data = {
        "tues_topo": load_metrics_csv(RUNS["Tuesday_TopoScan"], "toposcan"),
        "tues_nlp": load_metrics_csv(RUNS["Tuesday_NLP"], "nlp"),
        "sat_topo": load_metrics_csv(RUNS["Saturday_TopoScan"], "toposcan"),
        "sat_nlp": load_metrics_csv(RUNS["Saturday_NLP"], "nlp"),
    }

    md = [
        "# 🏆 24-Hour Head-to-Head Comparative Evaluation: TopoScan vs NLP (GCT-LM)",
        "",
        "This benchmark compares the proposed **GCT-LM Trajectory Language Model** against the heuristic baseline **TopoScan** across **two complete 24-hour days** (48 time slots each):",
        "1. **Tuesday (Feb 9, 2016):** Unseen Weekday Commuter Dynamics (Bimodal Rush Hours)",
        "2. **Saturday (Feb 13, 2016):** Unseen Weekend Leisure Dynamics (Nightlife & Afternoon Surges)",
        "",
        "---",
        ""
    ]

    for day_label, topo_key, nlp_key in [("Tuesday (Weekday)", "tues_topo", "tues_nlp"), ("Saturday (Weekend)", "sat_topo", "sat_nlp")]:
        df_t = data[topo_key]
        df_n = data[nlp_key]

        md.append(f"## {day_label} Comprehensive 24-Hour Comparison")
        md.append("")
        if df_t is None or df_n is None:
            md.append(f"*Results pending execution in `{day_label.lower().split()[0]}` directory.*")
            md.append("")
            continue

        sum_t = load_latest_summary_md(RUNS[f"{day_label.split()[0]}_TopoScan"], "toposcan")
        sum_n = load_latest_summary_md(RUNS[f"{day_label.split()[0]}_NLP"], "nlp")

        req_t = df_t["requested_pax"].sum()
        done_t = sum_t.get("completed_pax", int(df_t["completed_pax"].sum()))
        rej_t = sum_t.get("rejected_pax", int(df_t["rejected_pax"].sum()))
        wait_t = sum_t.get("avg_wait_s", df_t["mean_pickup_wait_s"].mean())
        med_w_t = df_t["median_pickup_wait_s"].mean()
        lat_t = df_t["mean_assign_latency_s"].mean()
        inveh_t = sum_t.get("avg_ivtt_s", df_t["mean_in_veh_time_s"].mean())
        detour_t = df_t["mean_detour_m"].mean()
        serv_t = df_t["serving_pct"].mean()
        dh_t = df_t["total_deadhead_pct"].mean()
        omega_t = df_t["mean_omega"].mean()
        pmatch_t = df_t["mean_p_match"].mean()

        req_n = df_n["requested_pax"].sum()
        done_n = sum_n.get("completed_pax", int(df_n["completed_pax"].sum()))
        rej_n = sum_n.get("rejected_pax", int(df_n["rejected_pax"].sum()))
        wait_n = sum_n.get("avg_wait_s", df_n["mean_pickup_wait_s"].mean())
        med_w_n = df_n["median_pickup_wait_s"].mean()
        lat_n = df_n["mean_assign_latency_s"].mean()
        inveh_n = sum_n.get("avg_ivtt_s", df_n["mean_in_veh_time_s"].mean())
        detour_n = df_n["mean_detour_m"].mean()
        serv_n = df_n["serving_pct"].mean()
        dh_n = df_n["total_deadhead_pct"].mean()
        omega_n = df_n["mean_omega"].mean()
        pmatch_n = df_n["mean_p_match"].mean()

        cost_t = sum_t.get("system_cost", 0.0)
        cost_n = sum_n.get("system_cost", 0.0)
        d2d_t = sum_t.get("avg_d2d_s", 0.0)
        d2d_n = sum_n.get("avg_d2d_s", 0.0)
        svc_rate_t = (done_t / (done_t + rej_t) * 100) if (done_t + rej_t) > 0 else 0.0
        svc_rate_n = (done_n / (done_n + rej_n) * 100) if (done_n + rej_n) > 0 else 0.0

        def diff_str(val_n, val_t, is_pct=False, invert_good=False):
            d = val_n - val_t
            sign = "+" if d > 0 else ""
            pct = ((val_n - val_t) / val_t * 100) if val_t != 0 else 0
            pct_sign = "+" if pct > 0 else ""
            good = (d < 0) if invert_good else (d > 0)
            badge = "🏆 " if good and abs(pct) >= 2.0 else ""
            if is_pct:
                return f"{badge}{sign}{d:.1f}% abs ({pct_sign}{pct:.1f}%)"
            return f"{badge}{sign}{d:.2f} ({pct_sign}{pct:.1f}%)"

        md.append("| Dimension | Metric | TopoScan | GCT-LM (Proposed) | Difference (Δ) |")
        md.append("| :--- | :--- | :---: | :---: | :---: |")
        md.append(f"| **Overall Optimization** | **Total System Cost** | **{cost_t:,.1f}** | **{cost_n:,.1f}** | **{diff_str(cost_n, cost_t, invert_good=True)}** |")
        md.append(f"| **Service Throughput** | Total Completed Trips | {done_t:,} | {done_n:,} | {diff_str(done_n, done_t)} |")
        md.append(f"| | Total Timeout Rejections | {rej_t:,} | {rej_n:,} | {diff_str(rej_n, rej_t, invert_good=True)} |")
        md.append(f"| | Service Completion Rate | {svc_rate_t:.2f}% | {svc_rate_n:.2f}% | {diff_str(svc_rate_n, svc_rate_t, is_pct=True)} |")
        md.append(f"| **Trip Duration & Latency** | Door-to-Door Journey Time | {d2d_t:.1f} s | {d2d_n:.1f} s | {diff_str(d2d_n, d2d_t, invert_good=True)} |")
        md.append(f"| | In-Vehicle Travel Time (IVTT) | {inveh_t:.1f} s | {inveh_n:.1f} s | {diff_str(inveh_n, inveh_t, invert_good=True)} |")
        md.append(f"| | Mean Assignment Latency | {lat_t:.1f} s | {lat_n:.1f} s | {diff_str(lat_n, lat_t, invert_good=True)} |")
        md.append(f"| | Mean Pickup Wait Time | {wait_t:.1f} s | {wait_n:.1f} s | {diff_str(wait_n, wait_t, invert_good=True)} |")
        md.append(f"| | Median Pickup Wait Time | {med_w_t:.1f} s | {med_w_n:.1f} s | {diff_str(med_w_n, med_w_t, invert_good=True)} |")
        md.append(f"| | Average Detour Deviation | {detour_t:.1f} m | {detour_n:.1f} m | {diff_str(detour_n, detour_t, invert_good=True)} |")
        md.append(f"| **Fleet Efficiency** | Serving Time Share | {serv_t:.1f}% | {serv_n:.1f}% | {diff_str(serv_n, serv_t, is_pct=True)} |")
        md.append(f"| | Total Deadheading (Empty) | {dh_t:.1f}% | {dh_n:.1f}% | {diff_str(dh_n, dh_t, is_pct=True, invert_good=True)} |")
        md.append(f"| **Market Equilibrium** | Market Disequilibrium (Ω) | {omega_t:+.4f} | {omega_n:+.4f} | {omega_n-omega_t:+.4f} |")
        md.append(f"| | Urn-Ball Liquidity P(match) | {pmatch_t:.4f} | {pmatch_n:.4f} | {diff_str(pmatch_n, pmatch_t)} |")
        md.append("")

    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"\nSaved 4-way comparison to: {OUTPUT_MD}")

if __name__ == "__main__":
    main()
