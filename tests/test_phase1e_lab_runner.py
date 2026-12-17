"""
Phase 1E Verification Suite: Windows Lab PC Handoff Kit (paper/LAB_RUNBOOK.md & paper/lab_runner/).

Tests:
  1. py_compile on common.py and stage0..stage5
  2. Thread caps, RAM ceiling gate, and atomic StageStatusStore resumability
  3. Bounded job queue streaming stdout/stderr to disk logs & skip-if-done
  4. End-to-end --dry-run execution of stage0..stage5 + CLI flag audit (--prefix, etc.)
  5. Multi-seed summary aggregation (mean & sample std)
  6. Stage 5 .tar.xz compression, SHA-256 verification, and safe cleanup
  7. .gitignore and paper/LAB_RUNBOOK.md contract checks
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import py_compile
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER_DIR = REPO_ROOT / "paper" / "lab_runner"
if str(RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(RUNNER_DIR))

import common  # noqa: E402
import stage2_offline_baselines as stage2  # noqa: E402
import stage3_sumo_benchmarks as stage3  # noqa: E402
import stage4_sensitivity_and_scale as stage4  # noqa: E402
import stage5_compress_artifacts as stage5  # noqa: E402


class TestPhase1ELabRunner(unittest.TestCase):
    def test_py_compile_all_phase1e_files(self):
        targets = [
            RUNNER_DIR / "__init__.py",
            RUNNER_DIR / "common.py",
            RUNNER_DIR / "stage0_preflight_check.py",
            RUNNER_DIR / "stage1_train_and_ablations.py",
            RUNNER_DIR / "stage2_offline_baselines.py",
            RUNNER_DIR / "stage3_sumo_benchmarks.py",
            RUNNER_DIR / "stage4_sensitivity_and_scale.py",
            RUNNER_DIR / "stage5_compress_artifacts.py",
            Path(__file__),
        ]
        for path in targets:
            py_compile.compile(str(path), doraise=True)

    def test_resource_env_ram_gate_and_status_store(self):
        env = common.make_resource_limited_env(per_worker_threads=99, max_total_threads=16)
        self.assertEqual(env["OMP_NUM_THREADS"], "5")
        self.assertEqual(env["MKL_NUM_THREADS"], "5")
        self.assertEqual(env["TORCH_NUM_THREADS"], "5")
        self.assertEqual(env["PYTHONHASHSEED"], "42")
        self.assertEqual(env["PYTHONUNBUFFERED"], "1")

        ok_low, _ = common.check_ram_gate(
            runner_rss_gb=4.0,
            ceiling_gb=9.5,
            min_avail_gb=2.5,
            snapshot={"total_gb": 32.0, "used_gb": 18.0, "available_gb": 14.0},
        )
        self.assertTrue(ok_low)

        ok_high, msg_high = common.check_ram_gate(
            runner_rss_gb=9.8,
            ceiling_gb=9.5,
            min_avail_gb=2.5,
            snapshot={"total_gb": 32.0, "used_gb": 18.0, "available_gb": 14.0},
        )
        self.assertFalse(ok_high)
        self.assertIn("BLOCKED", msg_high)

        ok_avail, _ = common.check_ram_gate(
            runner_rss_gb=2.0,
            ceiling_gb=9.5,
            min_avail_gb=2.5,
            snapshot={"total_gb": 32.0, "used_gb": 30.2, "available_gb": 1.8},
        )
        self.assertFalse(ok_avail)

        if common.psutil is not None:
            proc = common.psutil.Process(os.getpid())
            orig_aff = proc.cpu_affinity()
            try:
                pinned = common.apply_cpu_affinity(os.getpid(), max_cores=5)
                self.assertIsNotNone(pinned)
                self.assertLessEqual(len(pinned), 5)
            finally:
                proc.cpu_affinity(orig_aff)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            status_path = tmp / "stage_status.json"
            out_file = tmp / "out.json"
            out_file.write_text('{"ok": true}', encoding="utf-8")

            store = common.StageStatusStore(status_path)
            store.mark_job("stageX", "job1", "done", returncode=0)
            self.assertTrue(store.is_job_done("stageX", "job1", [out_file]))

            # Reload from disk to confirm atomic persistence
            reloaded = common.StageStatusStore(status_path)
            self.assertTrue(reloaded.is_job_done("stageX", "job1", [out_file]))

            # Missing required output invalidates done status
            out_file.unlink()
            self.assertFalse(reloaded.is_job_done("stageX", "job1", [out_file]))

    def test_job_queue_streaming_logs_and_worker_cap(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            store = common.StageStatusStore(tmp / "status.json")
            out1 = tmp / "o1.txt"
            out2 = tmp / "o2.txt"
            jobs = [
                {
                    "job_id": "j1",
                    "cmd": [sys.executable, "-c", f"import os; from pathlib import Path; Path(r'{out1}').write_text(os.environ.get('PYTHONHASHSEED', '')); print('HELLO_J1')"],
                    "log_path": str(tmp / "logs" / "j1.log"),
                    "required_outputs": [str(out1)],
                    "metadata": {"seed": 43},
                },
                {
                    "job_id": "j2",
                    "cmd": [sys.executable, "-c", f"from pathlib import Path; Path(r'{out2}').write_text('ok2'); print('HELLO_J2')"],
                    "log_path": str(tmp / "logs" / "j2.log"),
                    "required_outputs": [str(out2)],
                },
            ]

            res1 = common.run_job_queue(
                jobs=jobs,
                stage_name="test_queue",
                status_store=store,
                max_workers=10,
                hard_worker_cap=common.MAX_CONCURRENT_SUMO_WORKERS,
                ram_ceiling_gb=999.0,
                ram_min_avail_gb=0.0,
                poll_interval_s=0.05,
            )
            self.assertEqual([r["status"] for r in res1], ["done", "done"])
            self.assertLessEqual(store.data["stages"]["test_queue"]["effective_workers"], common.MAX_CONCURRENT_SUMO_WORKERS)
            self.assertEqual(out1.read_text(encoding="utf-8").strip(), "43")
            self.assertIn("HELLO_J1", (tmp / "logs" / "j1.log").read_text(encoding="utf-8"))

            s2_jobs = stage2.build_stage2_jobs(
                routes_dir=REPO_ROOT / "src" / "sumo_lmc",
                tables_dir=tmp / "tables",
                logs_dir=tmp / "logs2",
                num_workers=4,
                split_seed=42,
                matched_max_trunks=28,
            )
            self.assertIn("--eval-split", s2_jobs[2]["cmd"])
            self.assertIn("val", s2_jobs[2]["cmd"])

            # Re-run skips already verified jobs
            res2 = common.run_job_queue(
                jobs=jobs,
                stage_name="test_queue",
                status_store=store,
                max_workers=2,
                ram_ceiling_gb=999.0,
                ram_min_avail_gb=0.0,
                poll_interval_s=0.05,
            )
            self.assertEqual([r["status"] for r in res2], ["skipped", "skipped"])

    def test_all_stage_dry_runs_and_cli_flag_validity(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            status_file = tmp / "stage_status.json"
            tables_dir = tmp / "tables"
            exp_dir = tmp / "experiments"
            data_dir = tmp / "data"

            commands = [
                [
                    sys.executable, str(RUNNER_DIR / "stage0_preflight_check.py"),
                    "--skip-data-check", "--skip-gpu-check", "--skip-sumo-check", "--skip-tests",
                    "--report-path", str(tmp / "preflight.json"),
                    "--status-file", str(status_file),
                ],
                [
                    sys.executable, str(RUNNER_DIR / "stage1_train_and_ablations.py"),
                    "--dry-run", "--tables-dir", str(tables_dir), "--logs-dir", str(tmp / "logs1"),
                    "--status-file", str(status_file),
                ],
                [
                    sys.executable, str(RUNNER_DIR / "stage2_offline_baselines.py"),
                    "--dry-run", "--tables-dir", str(tables_dir), "--logs-dir", str(tmp / "logs2"),
                    "--status-file", str(status_file),
                ],
                [
                    sys.executable, str(RUNNER_DIR / "stage3_sumo_benchmarks.py"),
                    "--dry-run", "--experiments-dir", str(exp_dir / "s3"), "--tables-dir", str(tables_dir),
                    "--data-dir", str(data_dir), "--status-file", str(status_file),
                ],
                [
                    sys.executable, str(RUNNER_DIR / "stage4_sensitivity_and_scale.py"),
                    "--suite", "all", "--dry-run", "--experiments-dir", str(exp_dir / "s4"),
                    "--tables-dir", str(tables_dir), "--data-dir", str(data_dir), "--status-file", str(status_file),
                ],
                [
                    sys.executable, str(RUNNER_DIR / "stage5_compress_artifacts.py"),
                    "--dry-run", "--roots", str(exp_dir), "--report-path", str(tables_dir / "s5.json"),
                    "--status-file", str(status_file),
                ],
            ]

            for cmd in commands:
                proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 0, msg=f"Command failed: {' '.join(cmd)}\n{proc.stdout}\n{proc.stderr}")

            # Verify Stage 3 & Stage 4 exact engine CLI flags (never --model-prefix!)
            sim_jobs, _ = stage3.build_stage3_sim_jobs(
                date_specs=[("tuesday", "2016-02-09")],
                methods=list(stage3.ALL_METHODS),
                seeds=[42],
                state_paths={("tuesday", "2016-02-09"): data_dir / "s.jsonl"},
                routes_dir=REPO_ROOT / "src" / "sumo_lmc",
                experiments_dir=exp_dir / "s3",
                fleet_size=300,
                max_subset_size=2,
                horizon=None,
            )
            self.assertEqual(len(sim_jobs), 5)
            for j in sim_jobs:
                cmd = j["cmd"]
                self.assertIn("--prefix", cmd)
                self.assertNotIn("--model-prefix", cmd)
                if "no_corridor" in j["job_id"]:
                    self.assertIn("none", cmd)
                if "gct_lm_1hop" in j["job_id"]:
                    self.assertIn("--disable-transfers", cmd)
                elif "gct_lm_transfer" in j["job_id"]:
                    self.assertNotIn("--disable-transfers", cmd)

            plans = stage4.build_stage4_plans(
                suite="all",
                day_label="tuesday",
                date_str="2016-02-09",
                seeds=[42],
                state_10pct=data_dir / "s10.jsonl",
                state_scale=data_dir / "s100.jsonl",
                routes_dir=REPO_ROOT / "src" / "sumo_lmc",
                experiments_dir=exp_dir / "s4",
                dry_run_horizon=1800,
                scale_fleet=4000,
                horizon_override=None,
            )
            self.assertEqual(len(plans["ten_pct_jobs"]), 8 + 5 + 3 + 4)
            self.assertEqual(len(plans["scale_jobs"]), 0)

            scale_plans = stage4.build_stage4_plans(
                suite="large_scale",
                day_label="tuesday",
                date_str="2016-02-09",
                seeds=[42],
                state_10pct=data_dir / "s10.jsonl",
                state_scale=data_dir / "s100.jsonl",
                routes_dir=REPO_ROOT / "src" / "sumo_lmc",
                experiments_dir=exp_dir / "s4",
                dry_run_horizon=1800,
                scale_fleet=4000,
                horizon_override=None,
            )
            self.assertEqual(len(scale_plans["scale_jobs"]), 2)

    def test_summary_aggregator_mean_std(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            s1 = tmp / "simulation_summary_s42.json"
            s2 = tmp / "simulation_summary_s43.json"
            s1.write_text(json.dumps({
                "model_prefix": "gct_lm_transfer", "day": "Tuesday", "seed": 42, "dwell_time_s": 0.0,
                "service_rate_pct": 80.0, "total_vkt_km": 100.0, "empty_vkt_pct": 20.0,
                "pax_km": 120.0, "veh_km_per_pax_km": 0.833, "mean_wait_s": 100.0,
                "transfer_completed_2hop": 10,
            }), encoding="utf-8")
            s2.write_text(json.dumps({
                "model_prefix": "gct_lm_transfer", "day": "Tuesday", "seed": 43, "dwell_time_s": 0.0,
                "service_rate_pct": 84.0, "total_vkt_km": 110.0, "empty_vkt_pct": 22.0,
                "pax_km": 130.0, "veh_km_per_pax_km": 0.846, "mean_wait_s": 110.0,
                "transfer_completed_2hop": 14,
            }), encoding="utf-8")

            entries = [
                {"suite": "stage3", "method": "gct_lm_transfer", "day": "Tuesday", "fleet_size": 300, "tier": "cov100", "dwell_time_s": 0.0, "max_subset_size": 2, "seed": 42, "summary_json": str(s1)},
                {"suite": "stage3", "method": "gct_lm_transfer", "day": "Tuesday", "fleet_size": 300, "tier": "cov100", "dwell_time_s": 0.0, "max_subset_size": 2, "seed": 43, "summary_json": str(s2)},
            ]
            out_csv = tmp / "agg.csv"
            out_json = tmp / "agg.json"
            rows = common.aggregate_experiment_summaries(entries, out_csv, out_json)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["n_runs"], 2)
            self.assertAlmostEqual(rows[0]["service_rate_pct_mean"], 82.0, places=4)
            self.assertAlmostEqual(rows[0]["service_rate_pct_std"], 2.8284, places=3)
            self.assertAlmostEqual(rows[0]["transfer_completed_2hop_mean"], 12.0, places=4)
            with open(out_csv, "r", encoding="utf-8") as cf:
                csv_rows = list(csv.DictReader(cf))
            self.assertEqual(len(csv_rows), 1)
            self.assertEqual(csv_rows[0]["seeds"], "42,43")

    def test_stage5_compress_sha256_verify_and_delete(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            run_dir = tmp / "paper" / "experiments" / "run1"
            run_dir.mkdir(parents=True)

            xml_bytes = b"<trace>\n" + (b"  <step t='1'/>\n" * 500) + b"</trace>\n"
            log_bytes = b"DETAILED DEBUG LOG LINE\n" * 200
            xml_file = run_dir / "simulation_trace_nlp.xml"
            txt_log = run_dir / "simulation_logs_nlp_2026.txt"
            keep_csv = run_dir / "metrics_per_bin_nlp.csv"
            keep_json = run_dir / "simulation_summary_nlp.json"
            keep_runner_log = run_dir / "runner_nlp.log"

            xml_file.write_bytes(xml_bytes)
            txt_log.write_bytes(log_bytes)
            keep_csv.write_text("bin_idx,service_rate_pct\n0,90.0\n", encoding="utf-8")
            keep_json.write_text('{"completed_requests": 100}', encoding="utf-8")
            keep_runner_log.write_text("SUMMARY RUN LOG\n", encoding="utf-8")

            report = stage5.run_compression(
                roots=[str(tmp / "paper" / "experiments")],
                preset=6,
                delete_originals=True,
                min_size_mb=0.0,
                report_path=tmp / "stage5_report.json",
                status_file=tmp / "status.json",
                dry_run=False,
            )
            self.assertEqual(report["archives_count"], 1)
            self.assertFalse(xml_file.exists())
            self.assertFalse(txt_log.exists())
            self.assertTrue(keep_csv.exists())
            self.assertTrue(keep_json.exists())
            self.assertTrue(keep_runner_log.exists())

            archive_path = run_dir / "trace_archive.tar.xz"
            manifest_path = run_dir / "trace_archive.tar.xz.sha256"
            self.assertTrue(archive_path.exists())
            self.assertTrue(manifest_path.exists())

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertTrue(manifest["verified"])
            self.assertTrue(manifest["github_push_safe"])
            self.assertTrue(report["all_github_push_safe"])
            self.assertEqual(manifest["files"][xml_file.name], hashlib.sha256(xml_bytes).hexdigest())
            self.assertEqual(manifest["files"][txt_log.name], hashlib.sha256(log_bytes).hexdigest())

            with tarfile.open(archive_path, "r:xz") as tf:
                self.assertEqual(tf.extractfile(xml_file.name).read(), xml_bytes)
                self.assertEqual(tf.extractfile(txt_log.name).read(), log_bytes)

    def test_gitignore_and_runbook_contracts(self):
        gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for line in (
            "*.jsonl",
            "archive/*.tar.xz",
            "!paper/experiments/**/*.tar.xz",
            "!paper/experiments/**/*.tar.xz.sha256",
            "!paper/experiments/**/*.log",
            "!paper/tables/*.csv",
        ):
            self.assertIn(line, gi)

        runbook = (REPO_ROOT / "paper" / "LAB_RUNBOOK.md").read_text(encoding="utf-8")
        for required in (
            "stage0_preflight_check.py",
            "stage1_train_and_ablations.py",
            "stage2_offline_baselines.py",
            "stage3_sumo_benchmarks.py",
            "stage4_sensitivity_and_scale.py",
            "stage5_compress_artifacts.py",
            "<= 5",
            "32 GB",
            "12 GB",
            "9.5 GB",
            "cpu_affinity",
            "--fleet-size 300",
            "fleet_scaling",
            "trace_archive.tar.xz",
            "--scale-pct 100",
        ):
            self.assertIn(required, runbook)


if __name__ == "__main__":
    unittest.main()
