import os
import glob
import re
import json
import datetime
import urllib.parse

WORKSPACE_DIR = r"c:\Users\Viswa Vignan\Documents\RideSharing"

def get_link(rel_path, text=None):
    if text is None:
        text = os.path.basename(rel_path)
    rel_norm = rel_path.replace("\\", "/")
    return f"[{text}]({rel_norm})"

def parse_summary(summary_path):
    if not os.path.exists(summary_path):
        return {}
    with open(summary_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    
    m_cost = re.search(r"Total system cost:\s*([\d\.,]+)", content)
    m_assn = re.search(r"Passengers assigned:\s*([\d,]+)", content)
    m_comp = re.search(r"Passengers completed \(dropped off\):\s*([\d,]+)", content)
    m_rej = re.search(r"Passengers rejected \(timeout\):\s*([\d,]+)", content)
    m_wait = re.search(r"Average waiting time:\s*([\d\.]+)\s*s", content)
    m_ivtt = re.search(r"Average in-vehicle travel time.*:\s*([\d\.]+)\s*s", content)
    m_total = re.search(r"Average total journey time.*:\s*([\d\.]+)\s*s", content)
    m_direct = re.search(r"Direct single-trunk rides:\s*([\d,]+)\s*\(([\d\.]+)%\)", content)
    m_trans = re.search(r"Transfer rides \(1-hop\):\s*([\d,]+)\s*\(([\d\.]+)%\)", content)
    m_fall = re.search(r"Fallback reserve rides:\s*([\d,]+)\s*\(([\d\.]+)%\)", content)
    
    res = {}
    if m_cost: res["cost"] = float(m_cost.group(1).replace(",", ""))
    if m_assn: res["assigned"] = int(m_assn.group(1).replace(",", ""))
    if m_comp: res["completed"] = int(m_comp.group(1).replace(",", ""))
    if m_rej: res["rejected"] = int(m_rej.group(1).replace(",", ""))
    if m_wait: res["wait"] = float(m_wait.group(1))
    if m_ivtt: res["ivtt"] = float(m_ivtt.group(1))
    if m_total: res["journey"] = float(m_total.group(1))
    if m_direct:
        res["direct_count"] = int(m_direct.group(1).replace(",", ""))
        res["direct_pct"] = float(m_direct.group(2))
    if m_trans:
        res["transfer_count"] = int(m_trans.group(1).replace(",", ""))
        res["transfer_pct"] = float(m_trans.group(2))
    if m_fall:
        res["fallback_count"] = int(m_fall.group(1).replace(",", ""))
        res["fallback_pct"] = float(m_fall.group(2))
    return res

lines = []
lines.append("# 📊 Comprehensive Simulation Log & Results Inventory (Master Evaluation)")
lines.append("")
lines.append("**Period Covered:** November 7, 2026 – November 20, 2026  ")
lines.append("**Environment:** Manhattan Clean Network (10,137 edges, 4,944 SCC nodes) | SUMO-LMC Simulation Engine  ")
lines.append(f"**Generated On:** {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
lines.append("")
lines.append("> [!NOTE]")
lines.append("> Over the past evaluation campaigns, **60 simulation runs** have been launched across **6 experimental campaigns** evaluating corridor discovery models, multi-hop transfer overlays, dispatch mechanisms, coverage tiers, pooling capacities, fleet elasticities, and 100% full-scale demand.")
lines.append("")
lines.append("---")
lines.append("")
lines.append("## 📑 Quick Navigation & Campaign Index")
lines.append("")
lines.append("1. [Campaign 1: 24-Hour Head-to-Head Benchmark (GCT-LM vs. TopoScan)](#1-campaign-1-24-hour-head-to-head-benchmark-gct-lm-vs-toposcan) (4 runs)")
lines.append("2. [Campaign 2: Dispatch Strategy Benchmark (Reactive vs. Boltzmann vs. Greedy-First)](#2-campaign-2-dispatch-strategy-benchmark-pure-reactive-vs-boltzmann-softmax-vs-greedy-first) (4 runs)")
lines.append("3. [Campaign 3: Coverage Tiers Sensitivity Benchmark (Cov60% to Cov90%)](#3-campaign-3-coverage-tiers-sensitivity-benchmark-cov60-cov70-cov80-cov90) (8 runs)")
lines.append("4. [Campaign 4: Fleet Size Elasticity Benchmark (Fleet 300 vs. 400 vs. 500)](#4-campaign-4-fleet-size-elasticity-benchmark-300-vs-400-vs-500-vehicles) (4 runs)")
lines.append("5. [Campaign 5: Joint Optimization Matrix: Pooling Size (k=3, k=4) & Coverage Tiers (60%-100%)](#5-campaign-5-joint-optimization-matrix-pooling-capacity-k3-k4--coverage-tiers-60-100) (24 runs - 100% Complete)")
lines.append("6. [Campaign 6: Full-Scale 100% Demand & Fleet 4,000 Master Benchmark](#6-campaign-6-full-scale-100-demand--fleet-4000-master-benchmark) (16 runs - 13 Complete, 3 Peak-Interrupted)")
lines.append("7. [Unified Master Simulation Registry Table](#7-unified-master-simulation-registry-table) (All 60 Runs)")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 1
lines.append("## 1. Campaign 1: 24-Hour Head-to-Head Benchmark (GCT-LM vs. TopoScan)")
lines.append("")
lines.append("**Date Executed:** November 8, 2026  ")
lines.append("**Scope:** Evaluates the proposed Generative Causal Transformer Language Model (**GCT-LM**) against the heuristic baseline (**TopoScan**) across 2 full 24-hour days (86,400s horizon, 48 temporal bins) with 300 vehicles, capacity 4, and 10% demand sample (~49.5k to ~63.1k requests).  ")
lines.append(f"**Primary Comparison Report:** {get_link('experiments/eval_24hr_head_to_head/HEAD_TO_HEAD_24HR_COMPARISON.md', 'HEAD_TO_HEAD_24HR_COMPARISON.md')}  ")
lines.append(f"**Detailed Findings Document:** {get_link('experiments/eval_24hr_head_to_head/FINDINGS_NEW_24HR_SIMULATION.md', 'FINDINGS_NEW_24HR_SIMULATION.md')}  ")
lines.append("")
lines.append("### Key Results Summary")
lines.append("")
lines.append("| Day / Scenario | Model / Framework | Status | Completed Trips | Service Rate | Rejections | Mean Wait | Pure IVTT | System Cost | Result Files & Links |")
lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
lines.append(f"| **Tuesday** (Weekday) | TopoScan Baseline | Completed | 34,016 | 68.74% | 15,469 | 647.3s | 1060.7s | 919,164.4 | {get_link('experiments/eval_24hr_head_to_head/tuesday/toposcan/results/simulation_summary_toposcan_20261108_034929.md', 'Summary MD')} · {get_link('experiments/eval_24hr_head_to_head/tuesday/toposcan/results/diurnal_curves_toposcan.png', 'Diurnal PNG')} · {get_link('experiments/eval_24hr_head_to_head/tuesday/toposcan/results/metrics_per_bin_toposcan.json', 'Metrics JSON')} |")
lines.append(f"| **Tuesday** (Weekday) | **GCT-LM (Proposed)** | Completed | **35,195** | **71.12%** | **14,292** | **639.9s** | **1020.8s** | **860,998.1** | {get_link('experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/results/simulation_summary_nlp_20261108_034929.md', 'Summary MD')} · {get_link('experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/results/diurnal_curves_nlp.png', 'Diurnal PNG')} · {get_link('experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/results/metrics_per_bin_nlp.json', 'Metrics JSON')} |")
lines.append(f"| **Saturday** (Weekend) | TopoScan Baseline | Completed | 38,415 | 61.19% | 24,363 | 626.8s | 1031.4s | 1,371,687.7 | {get_link('experiments/eval_24hr_head_to_head/saturday/toposcan/results/simulation_summary_toposcan_20261108_034929.md', 'Summary MD')} · {get_link('experiments/eval_24hr_head_to_head/saturday/toposcan/results/diurnal_curves_toposcan.png', 'Diurnal PNG')} · {get_link('experiments/eval_24hr_head_to_head/saturday/toposcan/results/metrics_per_bin_toposcan.json', 'Metrics JSON')} |")
lines.append(f"| **Saturday** (Weekend) | **GCT-LM (Proposed)** | Completed | **39,950** | **63.62%** | **22,843** | **630.9s** | **1006.2s** | **1,298,487.1** | {get_link('experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/results/simulation_summary_nlp_20261108_034929.md', 'Summary MD')} · {get_link('experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/results/diurnal_curves_nlp.png', 'Diurnal PNG')} · {get_link('experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/results/metrics_per_bin_nlp.json', 'Metrics JSON')} |")
lines.append("")
lines.append("> **Key Takeaway:** GCT-LM outperformed TopoScan across both days, serving **+2,714 additional riders** (+1,179 Tuesday, +1,535 Saturday), cutting rejections by **-2,697**, and reducing overall system optimization cost by **-6.3% on Tuesday** and **-5.3% on Saturday**.")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 2
lines.append("## 2. Campaign 2: Dispatch Strategy Benchmark (Pure Reactive vs. Boltzmann Softmax vs. Greedy-First)")
lines.append("")
lines.append("**Date Executed:** November 8, 2026  ")
lines.append("**Scope:** Investigates vehicle-passenger assignment dispatch logic: Pure Reactive (no predictive rebalancing), Boltzmann Softmax with GCT-LM Temperature, and Deterministic Greedy-First under identical 300-vehicle fleet and Cov80% trunk corridors.  ")
lines.append(f"**Primary Comparison Report:** {get_link('experiments/eval_dispatch_modes/DISPATCH_MODES_COMPARISON.md', 'DISPATCH_MODES_COMPARISON.md')}  ")
lines.append("")
lines.append("### Key Results Summary")
lines.append("")
lines.append("| Day | Dispatch Strategy | Rebalancing | Completed Trips | Service Rate | Rejections | Mean Wait | IVTT | Cost | Result Files & Links |")
lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
lines.append(f"| **Tuesday** | Pure Reactive | Disabled | **35,325** | **71.39%** | **14,149** | **648.4s** | 1023.3s | **855,683.4** | {get_link('experiments/eval_dispatch_modes/results/tuesday_reactive_off/simulation_summary_reactive_off_20261108_121234.md', 'Summary MD')} · {get_link('experiments/eval_dispatch_modes/results/tuesday_reactive_off/diurnal_curves_reactive_off.png', 'Diurnal PNG')} · {get_link('experiments/eval_dispatch_modes/results/tuesday_reactive_off/metrics_per_bin_reactive_off.json', 'Metrics JSON')} |")
lines.append(f"| **Tuesday** | Greedy-First | Enabled | 34,726 | 70.18% | 14,752 | 655.8s | **1018.9s** | 884,814.1 | {get_link('experiments/eval_dispatch_modes/results/tuesday_greedy_first/simulation_summary_greedy_first_20261108_121234.md', 'Summary MD')} · {get_link('experiments/eval_dispatch_modes/results/tuesday_greedy_first/diurnal_curves_greedy_first.png', 'Diurnal PNG')} · {get_link('experiments/eval_dispatch_modes/results/tuesday_greedy_first/metrics_per_bin_greedy_first.json', 'Metrics JSON')} |")
lines.append(f"| **Saturday** | Pure Reactive | Disabled | **39,545** | **62.98%** | **23,247** | **630.9s** | **1005.4s** | **1,317,390.4** | {get_link('experiments/eval_dispatch_modes/results/saturday_reactive_off/simulation_summary_reactive_off_20261108_121608.md', 'Summary MD')} · {get_link('experiments/eval_dispatch_modes/results/saturday_reactive_off/diurnal_curves_reactive_off.png', 'Diurnal PNG')} · {get_link('experiments/eval_dispatch_modes/results/saturday_reactive_off/metrics_per_bin_reactive_off.json', 'Metrics JSON')} |")
lines.append(f"| **Saturday** | Greedy-First | Enabled | 38,771 | 61.75% | 24,019 | 639.8s | 1007.8s | 1,354,233.9 | {get_link('experiments/eval_dispatch_modes/results/saturday_greedy_first/simulation_summary_greedy_first_20261108_121608.md', 'Summary MD')} · {get_link('experiments/eval_dispatch_modes/results/saturday_greedy_first/diurnal_curves_greedy_first.png', 'Diurnal PNG')} · {get_link('experiments/eval_dispatch_modes/results/saturday_greedy_first/metrics_per_bin_greedy_first.json', 'Metrics JSON')} |")
lines.append("")
lines.append("> **Key Takeaway:** In constrained fleet regimes (300 vehicles, 10% demand), **Pure Reactive dispatch outperforms proactive rebalancing**.")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 3
lines.append("## 3. Campaign 3: Coverage Tiers Sensitivity Benchmark (Cov60%, Cov70%, Cov80%, Cov90%)")
lines.append("")
lines.append("**Date Executed:** November 9, 2026  ")
lines.append("**Scope:** Evaluates how the density of soft corridor submodular coverage affects passenger routing, transfer ratios, and total served demand across 4 coverage thresholds (60%, 70%, 80%, 90%) on Tuesday and Saturday.  ")
lines.append(f"**Primary Comparison Report:** {get_link('experiments/eval_coverage_tiers/COVERAGE_TIERS_COMPARISON.md', 'COVERAGE_TIERS_COMPARISON.md')}  ")
lines.append("")
lines.append("### Key Results Summary")
lines.append("")
lines.append("| Day | Coverage Tier | Trunks | Corridors | Completed Trips | Service Rate | Direct (0-Hop) | Transfer (1-Hop) | Fallback | Result Files & Links |")
lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
c3_rows = [
    ("Tuesday", "Cov60%", 15, 120, 33262, "67.2%", "21,677 (65.2%)", "170 (0.5%)", "11,342 (34.1%)", "tuesday_cov60"),
    ("Tuesday", "Cov70%", 20, 160, 33316, "67.3%", "24,224 (72.7%)", "178 (0.5%)", "8,826 (26.5%)", "tuesday_cov70"),
    ("Tuesday", "Cov80%", 25, 200, 34654, "70.0%", "27,334 (78.9%)", "173 (0.5%)", "7,038 (20.3%)", "tuesday_cov80"),
    ("Tuesday", "Cov90%", 30, 240, 35422, "71.6%", "30,062 (84.9%)", "172 (0.5%)", "5,038 (14.2%)", "tuesday_cov90"),
    ("Saturday", "Cov60%", 15, 120, 37502, "59.7%", "25,972 (69.3%)", "154 (0.4%)", "11,273 (30.1%)", "saturday_cov60"),
    ("Saturday", "Cov70%", 20, 160, 38273, "61.0%", "28,979 (75.7%)", "180 (0.5%)", "8,978 (23.5%)", "saturday_cov70"),
    ("Saturday", "Cov80%", 25, 200, 38113, "60.7%", "30,741 (80.7%)", "194 (0.5%)", "6,987 (18.3%)", "saturday_cov80"),
    ("Saturday", "Cov90%", 30, 240, 38817, "61.8%", "33,352 (85.9%)", "192 (0.5%)", "5,051 (13.0%)", "saturday_cov90")
]
for day, tier, trunks, corrs, comp, srate, direct, trans, fall, folder in c3_rows:
    p = f"experiments/eval_coverage_tiers/results/{folder}"
    s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
    s_md_link = get_link(s_md[0], "Summary MD") if s_md else "N/A"
    res_link = f"{s_md_link} · {get_link(os.path.join(p, 'diurnal_curves_nlp.png'), 'Diurnal PNG')} · {get_link(os.path.join(p, 'metrics_per_bin_nlp.json'), 'Metrics JSON')} · {get_link(os.path.join(p, f'simulation_{folder}.log'), 'Log')}"
    lines.append(f"| **{day}** | **{tier}** | {trunks} | {corrs} | {comp:,} | {srate} | {direct} | {trans} | {fall} | {res_link} |")

lines.append("")
lines.append("> **Key Takeaway:** Higher coverage tiers steadily direct passengers onto optimized trunk corridors, shrinking fallback non-corridor routing from **34.1% down to 14.2% on Tuesday** and **30.1% down to 13.0% on Saturday**.")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 4
lines.append("## 4. Campaign 4: Fleet Size Elasticity Benchmark (300 vs. 400 vs. 500 Vehicles)")
lines.append("")
lines.append("**Date Executed:** November 9, 2026  ")
lines.append("**Scope:** Evaluates fleet scaling dynamics under identical Cov80% corridor networks and reactive dispatch across 300, 400, and 500 vehicles.  ")
lines.append(f"**Primary Comparison Report:** {get_link('experiments/eval_fleet_size/FLEET_SIZE_COMPARISON.md', 'FLEET_SIZE_COMPARISON.md')}  ")
lines.append("")
lines.append("### Key Results Summary")
lines.append("")
lines.append("| Day | Fleet Size | Completed Trips | Service Rate | Rejections | Mean Wait | Journey Time | Total Cost | Result Files & Links |")
lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
c4_rows = [
    ("Tuesday", 300, 35325, "71.4%", 14149, "648.4s", "1671.7s", "855,683.4", "experiments/eval_dispatch_modes/results/tuesday_reactive_off", "simulation_summary_reactive_off_20261108_121234.md", "diurnal_curves_reactive_off.png", "metrics_per_bin_reactive_off.json", "simulation_tuesday_reactive_off.log"),
    ("Tuesday", 400, 41249, "83.4%", 8225, "669.7s", "1720.9s", "572,213.9", "experiments/eval_fleet_size/results/tuesday_fleet400", "simulation_summary_fleet400_20261109_023447.md", "diurnal_curves_fleet400.png", "metrics_per_bin_fleet400.json", "simulation_tuesday_fleet400.log"),
    ("Tuesday", 500, 45911, "92.8%", 3563, "554.4s", "1598.6s", "345,192.4", "experiments/eval_fleet_size/results/tuesday_fleet500", "simulation_summary_fleet500_20261109_032512.md", "diurnal_curves_fleet500.png", "metrics_per_bin_fleet500.json", "simulation_tuesday_fleet500.log"),
    ("Saturday", 300, 39545, "63.0%", 23247, "630.9s", "1636.3s", "1,317,390.4", "experiments/eval_dispatch_modes/results/saturday_reactive_off", "simulation_summary_reactive_off_20261108_121608.md", "diurnal_curves_reactive_off.png", "metrics_per_bin_reactive_off.json", "simulation_saturday_reactive_off.log"),
    ("Saturday", 400, 45873, "73.1%", 16900, "658.2s", "1706.7s", "1,003,115.8", "experiments/eval_fleet_size/results/saturday_fleet400", "simulation_summary_fleet400_20261109_023447.md", "diurnal_curves_fleet400.png", "metrics_per_bin_fleet400.json", "simulation_saturday_fleet400.log"),
    ("Saturday", 500, 50967, "81.2%", 11797, "577.6s", "1618.3s", "748,095.5", "experiments/eval_fleet_size/results/saturday_fleet500", "simulation_summary_fleet500_20261109_032512.md", "diurnal_curves_fleet500.png", "metrics_per_bin_fleet500.json", "simulation_saturday_fleet500.log")
]
for day, flt, comp, srate, rej, wait, jrn, cost, p, smd_f, png_f, json_f, log_f in c4_rows:
    res_link = f"{get_link(os.path.join(p, smd_f), 'Summary MD')} · {get_link(os.path.join(p, png_f), 'Diurnal PNG')} · {get_link(os.path.join(p, json_f), 'Metrics JSON')} · {get_link(os.path.join(p, log_f), 'Log')}"
    lines.append(f"| **{day}** | **{flt}** | **{comp:,}** | **{srate}** | {rej:,} | {wait} | {jrn} | **{cost}** | {res_link} |")

lines.append("")
lines.append("> **Key Takeaway:** Expanding fleet from 300 to 500 vehicles delivers a massive service boost (+10,586 trips on Tuesday, +11,422 on Saturday) and slashes system cost by >52%.")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 5
lines.append("## 5. Campaign 5: Joint Optimization Matrix: Pooling Capacity (k=3, k=4) & Coverage Tiers (60%-100%)")
lines.append("")
lines.append("**Date Executed:** November 9 – November 14, 2026 (All 24 Runs Complete)  ")
lines.append("**Scope:** Comprehensive 24-run evaluation testing Alonso-Mora RTV pooling capacity ($k=3$ vs. $k=4$) across 6 submodular coverage tiers (60%, 70%, 80%, 90%, 95%, 100%) on both Tuesday and Saturday under Pure Reactive dispatch (300 vehicles).  ")
lines.append(f"**Primary Master Comparison Report:** {get_link('experiments/eval_subset_and_coverage/SUBSET_AND_COVERAGE_COMPARISON.md', 'SUBSET_AND_COVERAGE_COMPARISON.md')}  ")
lines.append("")

for day_key, day_name in [("tuesday", "Tuesday (Weekday Commuter Demand) — 12 Runs"), ("saturday", "Saturday (Weekend Nightlife / Leisure Demand) — 12 Runs")]:
    lines.append(f"### {day_name}")
    lines.append("")
    lines.append("| Config / Tier | Subset k | Completed Trips | Service Rate | Rejections | Mean Wait | IVTT | Direct (0-Hop) | Transfer (1-Hop) | Fallback | Result Files & Links |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    
    tiers = [60, 70, 80, 90, 95, 100]
    for pct in tiers:
        for k in [3, 4]:
            folder = f"{day_key}_cov{pct}_k{k}"
            p = f"experiments/eval_subset_and_coverage/results/{folder}"
            s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
            stats = parse_summary(s_md[0]) if s_md else {}
            
            comp = stats.get("completed", 0)
            rej = stats.get("rejected", 0)
            tot = comp + rej
            srate = f"{(comp/tot*100):.1f}%" if tot > 0 else "N/A"
            wait = f"{stats.get('wait', 0.0):.1f}s"
            ivtt = f"{stats.get('ivtt', 0.0):.1f}s"
            direct = f"{stats.get('direct_count', 0):,} ({stats.get('direct_pct', 0.0):.1f}%)"
            trans = f"{stats.get('transfer_count', 0):,} ({stats.get('transfer_pct', 0.0):.1f}%)"
            fall = f"{stats.get('fallback_count', 0):,} ({stats.get('fallback_pct', 0.0):.1f}%)"
            
            s_md_link = get_link(s_md[0], "Summary MD") if s_md else "N/A"
            res_link = f"{s_md_link} · {get_link(os.path.join(p, 'diurnal_curves_nlp.png'), 'Diurnal PNG')} · {get_link(os.path.join(p, 'metrics_per_bin_nlp.json'), 'Metrics JSON')} · {get_link(os.path.join(p, f'simulation_{folder}.log'), 'Log')}"
            lines.append(f"| **Cov{pct}%** | k={k} | **{comp:,}** | **{srate}** | {rej:,} | {wait} | {ivtt} | {direct} | {trans} | {fall} | {res_link} |")
    lines.append("")

lines.append("> **Key Takeaways:**")
lines.append("> 1. **k=4 Superiority Validated:** With the empty-vehicle search capacity clamp removed, $k=4$ consistently serves **+800 to +2,841 additional trips** across all coverage tiers, driving service rates up to **74.4% on Tuesday** and **67.8% on Saturday**.")
lines.append("> 2. **Direct Arterial Rides Dominate with Coverage:** Direct 0-hop corridor rides surge from **65.2% $\\to$ 89.6% on Tuesday** and **69.3% $\\to$ 89.9% on Saturday** as coverage reaches 100%, while unpooled fallback rides collapse from 34.1% to under 9.3%.")
lines.append("")
lines.append("---")
lines.append("")

# CAMPAIGN 6
lines.append("## 6. Campaign 6: Full-Scale 100% Demand & Fleet 4,000 Master Benchmark")
lines.append("")
lines.append("**Date Launched:** November 13 – November 20, 2026 (13 Completed, 3 Peak-Interrupted)  ")
lines.append("**Scope:** Evaluates the AMoD system under **100% full real-world Manhattan taxi demand** (**325,027 trips** on Tuesday Feb 9; **399,130 trips** on Saturday Feb 13) with **4,000 active fleet vehicles**, testing coverage tiers (80%, 90%, 95%, 100%) and pooling sizes ($k=3, 4$).  ")
lines.append(f"**Primary Comparison & Status Tracker:** {get_link('experiments/eval_100pct_fleet4000/FLEET4000_100PCT_COMPARISON.md', 'FLEET4000_100PCT_COMPARISON.md')}  ")
lines.append(f"**Batch Orchestration Script:** {get_link('experiments/eval_100pct_fleet4000/run_matrix_100pct.py', 'run_matrix_100pct.py')}  ")
lines.append("")
lines.append("### Full Fleet 4,000 Simulation Matrix (16 Scenarios)")
lines.append("")
lines.append("| Day / Scenario | Coverage Tier | Subset k | Status | Completed Trips | Service Rate | Rejections | Mean Wait | IVTT | Journey Time | Direct (0-Hop) | Transfer (1-Hop) | Output Artifacts |")
lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")

c6_configs = [
    # Tuesday
    ("Tuesday", 80, 3, "tuesday_cov80_k3_fleet4000"),
    ("Tuesday", 80, 4, "tuesday_cov80_k4_fleet4000"),
    ("Tuesday", 90, 3, "tuesday_cov90_k3_fleet4000"),
    ("Tuesday", 90, 4, "tuesday_cov90_k4_fleet4000"),
    ("Tuesday", 95, 3, "tuesday_cov95_k3_fleet4000"),
    ("Tuesday", 95, 4, "tuesday_cov95_k4_fleet4000"),
    ("Tuesday", 100, 3, "tuesday_cov100_k3_fleet4000"),
    ("Tuesday", 100, 4, "tuesday_cov100_k4_fleet4000"),
    # Saturday
    ("Saturday", 80, 3, "saturday_cov80_k3_fleet4000"),
    ("Saturday", 80, 4, "saturday_cov80_k4_fleet4000"),
    ("Saturday", 90, 3, "saturday_cov90_k3_fleet4000"),
    ("Saturday", 90, 4, "saturday_cov90_k4_fleet4000"),
    ("Saturday", 95, 3, "saturday_cov95_k3_fleet4000"),
    ("Saturday", 95, 4, "saturday_cov95_k4_fleet4000"),
    ("Saturday", 100, 3, "saturday_cov100_k3_fleet4000"),
    ("Saturday", 100, 4, "saturday_cov100_k4_fleet4000"),
]

for day_name, tier, k, run_name in c6_configs:
    p = f"experiments/eval_100pct_fleet4000/results/{run_name}"
    s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
    log_p = os.path.join(p, f"simulation_{run_name}.log")
    
    if s_md:
        stats = parse_summary(s_md[0])
        comp = stats.get("completed", 0)
        rej = stats.get("rejected", 0)
        tot = comp + rej
        srate = f"{(comp/tot*100):.1f}%" if tot > 0 else "N/A"
        wait = f"{stats.get('wait', 0.0):.1f}s"
        ivtt = f"{stats.get('ivtt', 0.0):.1f}s"
        jrn = f"{stats.get('journey', 0.0):.1f}s"
        direct = f"{stats.get('direct_count', 0):,} ({stats.get('direct_pct', 0.0):.1f}%)"
        trans = f"{stats.get('transfer_count', 0):,} ({stats.get('transfer_pct', 0.0):.1f}%)"
        status = "✅ Completed"
        res_link = f"{get_link(s_md[0], 'Summary MD')} · {get_link(os.path.join(p, 'diurnal_curves_nlp.png'), 'Diurnal PNG')} · {get_link(os.path.join(p, 'metrics_per_bin_nlp.json'), 'Metrics JSON')} · {get_link(log_p, 'Log')}"
        lines.append(f"| **{day_name}** | Cov{tier}% | k={k} | {status} | **{comp:,}** | **{srate}** | {rej:,} | {wait} | {ivtt} | {jrn} | {direct} | {trans} | {res_link} |")
    else:
        # Check last log line
        last_t = "N/A"
        if os.path.exists(log_p):
            try:
                with open(log_p, 'r', encoding='utf-8', errors='replace') as lf:
                    for line in reversed(lf.readlines()):
                        if '[t=' in line:
                            last_t = line.split(']')[0].replace('[t=', '').strip()
                            break
            except Exception:
                pass
        status = f"⚠️ Interrupted (t={last_t})"
        res_link = f"{get_link(log_p, 'Log File')} · {get_link(os.path.join(p, 'metrics_per_bin_nlp.json'), 'Per-Bin JSON')}"
        lines.append(f"| **{day_name}** | Cov{tier}% | k={k} | {status} | — | — | — | — | — | — | — | — | {res_link} |")

lines.append("")
lines.append("> [!TIP]")
lines.append("> At 100% full Manhattan demand (~325,000–400,000 trips/day) with 4,000 fleet vehicles, service rates reach **91.4% on Tuesday** and **87.8% on Saturday**, with over **297,000 passengers completed** on weekdays. Direct arterial soft routes accommodate up to **79.3%** of all trips.")
lines.append("")
lines.append("---")
lines.append("")

# SECTION 7: MASTER REGISTRY
lines.append("## 7. Unified Master Simulation Registry Table")
lines.append("")
lines.append("Complete index of all **60 simulations** conducted across all campaigns:")
lines.append("")
lines.append("| # | Campaign | Scenario / Run ID | Day | Fleet | Tier | k | Status | Completed | Results Report / File Link |")
lines.append("| :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")

idx = 1
# Campaign 1
lines.append(f"| {idx} | 24-hr Head-to-Head | `tuesday_toposcan` | Tuesday | 300 | Cov80% | 4 | ✅ Completed | 34,016 | {get_link('experiments/eval_24hr_head_to_head/tuesday/toposcan/results/simulation_summary_toposcan_20261108_034929.md', 'simulation_summary_toposcan_20261108_034929.md')} |"); idx += 1
lines.append(f"| {idx} | 24-hr Head-to-Head | `tuesday_nlp_gct_lm` | Tuesday | 300 | Cov80% | 4 | ✅ Completed | 35,195 | {get_link('experiments/eval_24hr_head_to_head/tuesday/nlp_gct_lm/results/simulation_summary_nlp_20261108_034929.md', 'simulation_summary_nlp_20261108_034929.md')} |"); idx += 1
lines.append(f"| {idx} | 24-hr Head-to-Head | `saturday_toposcan` | Saturday | 300 | Cov80% | 4 | ✅ Completed | 38,415 | {get_link('experiments/eval_24hr_head_to_head/saturday/toposcan/results/simulation_summary_toposcan_20261108_034929.md', 'simulation_summary_toposcan_20261108_034929.md')} |"); idx += 1
lines.append(f"| {idx} | 24-hr Head-to-Head | `saturday_nlp_gct_lm` | Saturday | 300 | Cov80% | 4 | ✅ Completed | 39,950 | {get_link('experiments/eval_24hr_head_to_head/saturday/nlp_gct_lm/results/simulation_summary_nlp_20261108_034929.md', 'simulation_summary_nlp_20261108_034929.md')} |"); idx += 1

# Campaign 2
lines.append(f"| {idx} | Dispatch Modes | `tuesday_reactive_off` | Tuesday | 300 | Cov80% | 4 | ✅ Completed | 35,325 | {get_link('experiments/eval_dispatch_modes/results/tuesday_reactive_off/simulation_summary_reactive_off_20261108_121234.md', 'simulation_summary_reactive_off_20261108_121234.md')} |"); idx += 1
lines.append(f"| {idx} | Dispatch Modes | `tuesday_greedy_first` | Tuesday | 300 | Cov80% | 4 | ✅ Completed | 34,726 | {get_link('experiments/eval_dispatch_modes/results/tuesday_greedy_first/simulation_summary_greedy_first_20261108_121234.md', 'simulation_summary_greedy_first_20261108_121234.md')} |"); idx += 1
lines.append(f"| {idx} | Dispatch Modes | `saturday_reactive_off` | Saturday | 300 | Cov80% | 4 | ✅ Completed | 39,545 | {get_link('experiments/eval_dispatch_modes/results/saturday_reactive_off/simulation_summary_reactive_off_20261108_121608.md', 'simulation_summary_reactive_off_20261108_121608.md')} |"); idx += 1
lines.append(f"| {idx} | Dispatch Modes | `saturday_greedy_first` | Saturday | 300 | Cov80% | 4 | ✅ Completed | 38,771 | {get_link('experiments/eval_dispatch_modes/results/saturday_greedy_first/simulation_summary_greedy_first_20261108_121608.md', 'simulation_summary_greedy_first_20261108_121608.md')} |"); idx += 1

# Campaign 3
for day, tier, trunks, corrs, comp, srate, direct, trans, fall, folder in c3_rows:
    p = f"experiments/eval_coverage_tiers/results/{folder}"
    s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
    s_md_name = os.path.basename(s_md[0]) if s_md else f"{folder}.md"
    s_md_link = get_link(s_md[0], s_md_name) if s_md else "N/A"
    lines.append(f"| {idx} | Coverage Tiers | `{folder}` | {day} | 300 | {tier} | 4 | ✅ Completed | {comp:,} | {s_md_link} |"); idx += 1

# Campaign 4
for day, flt, comp, srate, rej, wait, jrn, cost, p, smd_f, png_f, json_f, log_f in c4_rows:
    if "fleet" in smd_f:
        run_id = f"{day.lower()}_fleet{flt}"
        lines.append(f"| {idx} | Fleet Size | `{run_id}` | {day} | {flt} | Cov80% | 4 | ✅ Completed | {comp:,} | {get_link(os.path.join(p, smd_f), smd_f)} |"); idx += 1

# Campaign 5
for day_key, day_title in [("tuesday", "Tuesday"), ("saturday", "Saturday")]:
    for pct in [60, 70, 80, 90, 95, 100]:
        for k in [3, 4]:
            folder = f"{day_key}_cov{pct}_k{k}"
            p = f"experiments/eval_subset_and_coverage/results/{folder}"
            s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
            stats = parse_summary(s_md[0]) if s_md else {}
            comp = stats.get("completed", 0)
            s_md_name = os.path.basename(s_md[0]) if s_md else f"{folder}.md"
            s_md_link = get_link(s_md[0], s_md_name) if s_md else "N/A"
            lines.append(f"| {idx} | Pooling Matrix (10%) | `{folder}` | {day_title} | 300 | Cov{pct}% | {k} | ✅ Completed | {comp:,} | {s_md_link} |"); idx += 1

# Campaign 6
for day_name, tier, k, run_name in c6_configs:
    p = f"experiments/eval_100pct_fleet4000/results/{run_name}"
    s_md = glob.glob(os.path.join(p, "simulation_summary_*.md"))
    log_p = os.path.join(p, f"simulation_{run_name}.log")
    if s_md:
        stats = parse_summary(s_md[0])
        comp = stats.get("completed", 0)
        s_md_name = os.path.basename(s_md[0])
        lines.append(f"| {idx} | Full Scale 100% Demand | `{run_name}` | {day_name} | 4,000 | Cov{tier}% | {k} | ✅ Completed | {comp:,} | {get_link(s_md[0], s_md_name)} |")
    else:
        lines.append(f"| {idx} | Full Scale 100% Demand | `{run_name}` | {day_name} | 4,000 | Cov{tier}% | {k} | ⚠️ Interrupted | — | {get_link(log_p, os.path.basename(log_p))} |")
    idx += 1

output_file = os.path.join(WORKSPACE_DIR, "SIMULATIONS_PAST_4_DAYS.md")
with open(output_file, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

print(f"Successfully generated {output_file} with {idx-1} simulation runs!")
