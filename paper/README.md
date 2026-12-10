# `paper/` — Conference Paper Workspace

This workspace organizes all conference-readiness work, new experiments, baselines, ablations, tables, figures, and the LaTeX manuscript separately from the historical November 2026 benchmark campaigns (`experiments/eval_*`).

## Directory Structure

| Path | Purpose |
| :--- | :--- |
| [`conference_audit_report.md`](conference_audit_report.md) | Full pre-submission audit of methodological, code-vs-claim, baseline, and SUMO realism gaps ("black holes" BH-1 through BH-14). |
| `experiments/` | New conference experiments: bug-fixed GCT-LM runs, component ablations, missing baselines (No-Corridor Pooling, Markov+BeamSearch, Spatial-BPE, Matched-M TopoScan), multi-seed validation, and optional Porto GPS / MTA hub runs. |
| `tables/` | Publication-ready CSV / LaTeX tables generated from verified simulation and offline runs. |
| `figures/` | Publication-grade figures (PDF/PNG) used in the manuscript. |
| `manuscript/` | Conference paper LaTeX source (`.tex`, `.bib`, figures/styles). |

## GitHub Sync Workflow (Laptop $\leftrightarrow$ Simulation Workstation)

Because simulations and GPU training run on the workstation while organization, code preparation, and paper drafting happen on the laptop:

1. **On Laptop (Edit & Organize):**
   - Make code edits, config updates, or manuscript edits.
   - Commit and push lightweight changes (`src/`, `scripts/`, `experiments/`, `paper/`, `docs/`) to GitHub.
2. **On Simulation Workstation (Train & Simulate):**
   - Pull latest changes: `git pull`
   - Restore large raw traces/states if needed: `python scripts/restore_simulation_artifacts.py` (see `../RESTORE_SIMULATION_ARTIFACTS.md`).
   - Run model training and SUMO simulations under `paper/experiments/`.
   - **Important:** `.gitignore` automatically excludes heavy raw outputs (`*.xml`, `*simulation_state*.json`, `filtered_trips_*.csv`, `*.pt`, `data/yellow_tripdata_*.csv`, `data/gct_lm_cache/`). Only commit lightweight outputs (`metrics_per_bin*.csv`, `*.json` route/benchmark summaries, `*.md`, `*.png`, `*.pdf`) and push back to GitHub.
3. **On Laptop (Analyze & Write Paper):**
   - `git pull` to retrieve all lightweight metrics, logs, and plots for analysis and manuscript compilation.
