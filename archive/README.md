# `archive/` — Structured Historical Archive

This folder preserves superseded prototypes, early V1–V3 experiments, development logs, and older documentation drafts with full Git history (`git mv`) while keeping the active workspace clean for conference development and GitHub synchronization.

> **Note:** No active production pipeline (`src/sumo_lmc/gct_lm/`, `experiments/eval_24hr_head_to_head/`, `experiments/eval_*/`, or `scripts/restore_simulation_artifacts.py`) depends on files inside `archive/`.

## Directory Structure

| Subfolder | Contents |
| :--- | :--- |
| `legacy_code/v1_v2_prototypes/` | Early `file2*.py` simulation prototypes and `beforeFixingStartup/` snapshots. |
| `legacy_code/v3_analysis/` | Early 1-hour V3 post-processing and utility helpers (`DataAnalysis*.py`, `ComparativeAnalysis.py`, `compare_baseline.py`, `fleet_analysis.py`, `find_edge.py`, `get_distance*.py`, `analyze_*.py`, `check_syntax.py`, `extract_chat.py`). |
| `legacy_code/v3_scripts/` | Legacy V3 1-hour setup/baseline scripts (`01_run_baseline.py`, `02_initialize_state.py`) and the handbook HTML-to-PDF build script (`generate_handbook_pdf.py`). |
| `legacy_code/toposcan_prototype/` | Initial `toposcan_nyc.py` clustering prototype (superseded by `src/sumo_lmc/train_soft_routes.py`). |
| `legacy_visualizers/` | Archived `visualizer_v4/` web UI (superseded by `experiments/eval_24hr_head_to_head/visualizer/`). |
| `legacy_experiments/v3_fleet_sweeps/` | July 2026 1-hour V3 fleet-size runs (`600Veh`–`2000Veh`). |
| `legacy_experiments/pre_lscc/` | Pre-LSCC (`BeforeSCC`) debugging run before strongly-connected-component filtering. |
| `legacy_experiments/v3_root_runs/` | Historical `Root_Latest_Run` summary and log snapshots. |
| `legacy_experiments/v4_1hr_prototype/` | Initial 1-hour `eval_1hr_head_to_head` prototype (superseded by the 24-hour campaigns). |
| `legacy_docs/architecture_versions/` | Superseded architecture drafts (`Version0_final.pdf`, `Version1_final.pdf`, `soft_routes_architecture_v1..v4*`, `Proposed_NLP_SoftRoutes_Summary.*`, `Manhattan_RideSharing_Architecture.md`, `NLP_formulation.md`, `GCT_LM_Concept_Explainer.md`, `AAA_test.md`). |
| `legacy_docs/v3_audits_and_analysis/` | V3 debugging notes, July code audit (`code_audit_report.md`), methodology notes, and diagnostic reports. |
| `legacy_docs/reference_papers/` | Reference PDF (`finding-trunk-route-trajectory-data-trb-part-c...pdf`). |
| `legacy_docs/build_artifacts/` | Intermediate build outputs (`GCT_LM_Comprehensive_Handbook.html`, `GCT_LM_Presentation.log`, and the duplicate root copy of `GCT_LM_Comprehensive_Handbook.pdf`). |
| `dev_logs/nov_2026_discussions/` | November 2026 engineering logs (`nov5_discussions.md`, `nov7_discussions.md`, `nov8_discussions.md`). |
| `scratch_nov2026/` | Ad-hoc November 2026 helper scripts (`generate_simulations_md.py`, `analyze_simulations.py`, `test_predictive_dispatcher.py`, process-check scripts), `test_k3/`, and local KaTeX assets (`katex/`, `katex_test/`). |
