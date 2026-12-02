import os
import glob
import json
import datetime

suites = [
    ("24-Hour Head-to-Head (GCT-LM vs TopoScan)", "experiments/eval_24hr_head_to_head"),
    ("Dispatch Modes Evaluation (Reactive ON vs OFF / Greedy)", "experiments/eval_dispatch_modes"),
    ("Coverage Tiers Evaluation (60%, 70%, 80%, 90%)", "experiments/eval_coverage_tiers"),
    ("Fleet Sizes Sensitivity Evaluation (400, 500, etc.)", "experiments/eval_fleet_sizes"),
    ("Subset Size (k=3, k=4) & Coverage Tiers (60-100%)", "experiments/eval_subset_and_coverage"),
    ("100% Demand Full Scale (Fleet 4000)", "experiments/eval_100pct_fleet4000")
]

cutoff = datetime.datetime.now() - datetime.timedelta(days=4)
print(f"Filtering runs with files modified since: {cutoff}\n")

all_runs_info = []

for suite_label, s in suites:
    # Check results folder
    res_dir = os.path.join(s, "results")
    found_runs = []
    if os.path.exists(res_dir):
        for run_name in sorted(os.listdir(res_dir)):
            run_path = os.path.join(res_dir, run_name)
            if os.path.isdir(run_path):
                files = sorted(os.listdir(run_path))
                mtimes = [os.path.getmtime(os.path.join(run_path, f)) for f in files]
                max_mtime = max(mtimes) if mtimes else 0
                dt = datetime.datetime.fromtimestamp(max_mtime) if max_mtime else None
                found_runs.append((run_name, run_path, files, dt))
    
    # Check 24hr structure (day/model/results)
    for day in ["tuesday", "saturday"]:
        for model in ["nlp_gct_lm", "toposcan"]:
            p = os.path.join(s, day, model, "results")
            if os.path.exists(p):
                files = sorted(os.listdir(p))
                mtimes = [os.path.getmtime(os.path.join(p, f)) for f in files]
                max_mtime = max(mtimes) if mtimes else 0
                dt = datetime.datetime.fromtimestamp(max_mtime) if max_mtime else None
                found_runs.append((f"{day}_{model}", p, files, dt))
                
    for run_name, run_path, files, dt in found_runs:
        if dt and dt >= cutoff:
            # Check for metrics json or summary md
            summary_files = [f for f in files if f.startswith("simulation_summary_") and f.endswith(".md")]
            log_files = [f for f in files if f.endswith(".log") or (f.startswith("simulation_logs_") and f.endswith(".txt"))]
            metrics_json = [f for f in files if f.startswith("metrics_per_bin") and f.endswith(".json")]
            metrics_csv = [f for f in files if f.startswith("metrics_per_bin") and f.endswith(".csv")]
            charts = [f for f in files if f.endswith(".png")]
            
            all_runs_info.append({
                "suite": suite_label,
                "suite_path": s,
                "run_name": run_name,
                "run_path": run_path,
                "dt": dt,
                "files": files,
                "summary_files": summary_files,
                "log_files": log_files,
                "metrics_json": metrics_json,
                "metrics_csv": metrics_csv,
                "charts": charts
            })

print(f"Total simulation runs found in past 4 days: {len(all_runs_info)}")
for r in all_runs_info:
    print(f"[{r['suite']}] {r['run_name']} | Latest File: {r['dt'].strftime('%Y-%m-%d %H:%M:%S')} | Files: {len(r['files'])}")

