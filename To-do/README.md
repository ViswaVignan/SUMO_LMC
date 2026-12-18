# `To-do/` — Conference Paper Roadmap & Execution Blueprint

**Target Completion:** December 31, 2026 (21-day sprint from December 10, 2026)  
**Project:** `SUMO_LMC` — Soft Route-Based Ridesharing / Dynamic Corridor Discovery via GCT-LM & Layer-2 Transfer Graphs  
**Advisor:** Prof. Manish Chaturvedi  
**Primary Audit Reference:** [`../paper/conference_audit_report.md`](../paper/conference_audit_report.md)

---

## 1. Objective & Scope Guardrails

1. **Zero Black Holes / Zero Contradictions:** Resolve all 14 methodological, implementation, baseline, statistical, and SUMO realism gaps identified in [`../paper/conference_audit_report.md`](../paper/conference_audit_report.md) before writing the final paper.
2. **Deferred Until Core Experiments Complete:**
   - **Conference Template & Paper Formatting:** Template selection (e.g., IEEE two-column, COMSNETS, ITSC, TRB) and manuscript writing are deferred until the verified experimental pipeline and core numbers are finalized.
   - **Second Non-Grid Map Test (Stretch Goal):** Map-genericity is engineered from day one (zero Manhattan hardcoding), and a second map test (e.g., Porto Taxi real GPS breadcrumbs on an OSM/SUMO network) will be executed **only after** all Manhattan benchmarks and ablations are complete, if time permits before December 31.

---

## 2. Two-Machine GitHub Collaboration Model

| Machine | Role | Constraints & Responsibilities |
| :--- | :--- | :--- |
| **Personal Laptop** *(Design, Code, Analysis, Writing)* | Current conversation context; architecture & code edits; audit verification; table/figure generation; LaTeX manuscript writing. | Never runs heavy 24-hour SUMO benchmarks; pushes clean code, stage scripts, and `paper/LAB_RUNBOOK.md` to GitHub. |
| **Lab Windows PC** *(GPU Training + CPU SUMO Execution)* | Separate Antigravity instance **without** this chat history; pulls from GitHub, runs `paper/lab_runner/` stages, compresses raw `.xml` traces locally, pushes lightweight results back. | **OS:** Windows · **GPU:** NVIDIA RTX 5060 Ti · **Disk:** 400–500 GB free · **Hard Compute Ceiling:** **max 5 CPU cores** and **max 12–13 GB RAM**. |

Because the Lab PC's Antigravity does not share this conversation's context, **GitHub is the single source of truth**. Every lab stage will be self-contained inside `paper/lab_runner/` with an explicit, step-by-step `paper/LAB_RUNBOOK.md`.

---

## 3. Document Index

| Document | Purpose |
| :--- | :--- |
| [`01_architecture_decisions.md`](01_architecture_decisions.md) | Locked engineering & scientific decisions: GCT-LM fixes, true map-generic Layer-2 Transfer Graph (Option B), unified $\Omega_k$ equilibrium balancing, harmonized baselines, and physical ITS KPIs. |
| [`02_lab_pc_execution_spec.md`](02_lab_pc_execution_spec.md) | Lab Windows PC resource limits ($\le 5$ cores, $\le 12$ GB RAM), 4 mandatory RAM leak fixes, disk-backed trace streaming + post-run compression, and the Lab Antigravity handoff protocol. |
| [`03_master_checklist.md`](03_master_checklist.md) | Phase-by-phase actionable checklist mapping every audit Black Hole (`BH-1`–`BH-14`) to exact code files, verification criteria, and December 10–31 milestones. |
| [`04_fleet_sizing_and_calibration_proof.md`](04_fleet_sizing_and_calibration_proof.md) | Little's Law & spatial-scaling mathematical proof justifying why SUMO requires calibrating $N_{10\%}^*$ and $N_{100\%}^*$ to the $\ge 90\%$ QoS knee rather than linear $0.1\times$ scaling from Alonso-Mora's kinematic 3,000-vehicle point. |

---

## 4. Target Sprint Timeline (Dec 10 – Dec 31, 2026)

| Dates | Personal Laptop | Lab Windows PC ($\le 5$ cores, $\le 12$ GB RAM) |
| :--- | :--- | :--- |
| **Dec 10–12** | Commit clean repo + `To-do/`; implement GCT-LM fixes, map-generic Layer-2 2-hop state machine, unified $\Omega_k$ equilibrium balancing, RAM leak patches, baselines, and `paper/lab_runner/` + `paper/LAB_RUNBOOK.md`. Push to GitHub. | — |
| **Dec 13–15** | Audit Stage 1–2 results; verify 5-minute SUMO RAM dry-run telemetry (`< 9.5 GB` ceiling). | `git pull`; run **Stage 1** (GCT-LM retrain + 5-row ablation), **Stage 2** (offline baselines), and SUMO RAM dry-run. Push lightweight metrics. |
| **Dec 16–22** | Monitor Stage 3–4 pushes; generate automated comparison tables & plots; decide on stretch second-map run if ahead of schedule. | Run **Stage 3** (core multi-seed 24-hr SUMO benchmark) and **Stage 4** (sensitivity, 15 s dwell check, large-scale head-to-head); compress raw XML traces locally after each stage; push CSV/JSON/MD/PNGs. |
| **Dec 23–31** | Select conference template; write complete manuscript in `paper/manuscript/` directly from verified CSV/JSON tables; final number & citation audit with Prof. Manish Chaturvedi. | Optional stretch second-map validation (if time permits), then idle/archive. |
