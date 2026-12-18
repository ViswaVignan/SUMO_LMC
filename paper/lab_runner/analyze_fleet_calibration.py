#!/usr/bin/env python3
"""
Automated Fleet Calibration Proof & Red-Flag Analyzer.

Combines Little's Law queueing bounds and Larson-Odoni spatial scaling analysis
with observed SUMO simulation summaries (`simulation_summary_*.json` and
`metrics_per_bin_*.csv`) to:
  1. Verify Red Flag 1 & Red Flag 2 invariants across fleet sizes
     (Night 00:00-06:00 Empty VKT control, 0 evacuations, Transfer >= 1-Hop).
  2. Identify the minimum calibrated fleet size N* achieving >= target_service_pct
     (default 90.0%) on `gct_lm_transfer`.
  3. Export publication-ready `fleet_calibration_proof.{csv,json,md}` tables.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

RUNNER_DIR = Path(__file__).resolve().parent
REPO_ROOT = RUNNER_DIR.parents[1]

METHOD_ORDER = {
    "no_corridor": 0,
    "toposcan_matched": 1,
    "markov_beam": 2,
    "gct_lm_1hop": 3,
    "gct_lm_transfer": 4,
}

STAGE4_JOB_RE = re.compile(r"^(.+)_f(\d+)_k(\d+)_s(\d+)$")


def compute_littles_law_lower_bound(
    demand_rate_req_s: float,
    mean_trip_dist_m: float,
    empty_vkt_ratio: float,
    eff_speed_m_s: float,
    loaded_occupancy: float,
    service_rate_frac: float = 1.0,
) -> float:
    """
    Little's Law minimum active fleet bound:
      N_min = (S * lambda * d_bar) / (v_eff * (1 - r_empty) * o_loaded)
    """
    if demand_rate_req_s < 0.0 or mean_trip_dist_m < 0.0 or not (0.0 <= service_rate_frac <= 1.0):
        raise ValueError("demand_rate_req_s, mean_trip_dist_m must be >= 0 and service_rate_frac in [0, 1].")
    if not (0.0 <= empty_vkt_ratio < 1.0):
        raise ValueError(f"empty_vkt_ratio must be in [0, 1), got {empty_vkt_ratio}")
    if eff_speed_m_s <= 0.0 or loaded_occupancy <= 0.0:
        raise ValueError("eff_speed_m_s and loaded_occupancy must be strictly positive.")

    num = float(service_rate_frac) * float(demand_rate_req_s) * float(mean_trip_dist_m)
    den = float(eff_speed_m_s) * (1.0 - float(empty_vkt_ratio)) * float(loaded_occupancy)
    return num / den


def compute_spatial_deadhead_ratio(fleet_low: float, fleet_high: float) -> float:
    """Larson-Odoni square-root nearest-idle pickup distance ratio sqrt(N_high / N_low)."""
    if fleet_low <= 0.0 or fleet_high <= 0.0:
        raise ValueError("Fleet sizes must be positive.")
    return math.sqrt(float(fleet_high) / float(fleet_low))


def _summarize_bin_csv(metrics_csv_path: Path) -> Dict[str, Any]:
    night_req = 0.0
    night_done = 0.0
    night_vkt = 0.0
    night_empty = 0.0
    peak_bin_req = 0.0
    peak_bin_done = 0.0
    peak_bin_vkt = 0.0
    peak_bin_empty = 0.0
    peak_bin_pax_km = 0.0

    with open(metrics_csv_path, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            bidx = int(float(row.get("bin_idx", -1)))
            req = float(row.get("requested_pax", 0.0) or 0.0)
            done = float(row.get("completed_pax", 0.0) or 0.0)
            vkt = float(row.get("total_vkt_km", 0.0) or 0.0)
            emp = float(row.get("empty_vkt_km", 0.0) or 0.0)
            pkm = float(row.get("pax_km", 0.0) or 0.0)

            if 0 <= bidx <= 11:
                night_req += req
                night_done += done
                night_vkt += vkt
                night_empty += emp

            if req >= peak_bin_req:
                peak_bin_req = req
                peak_bin_done = done
                peak_bin_vkt = vkt
                peak_bin_empty = emp
                peak_bin_pax_km = pkm

    night_svc_pct = (night_done / night_req * 100.0) if night_req > 0 else 0.0
    night_empty_pct = (night_empty / night_vkt * 100.0) if night_vkt > 0 else 0.0
    peak_req_rate_s = peak_bin_req / 1800.0
    peak_empty_ratio = min(0.99, (peak_bin_empty / peak_bin_vkt)) if peak_bin_vkt > 0 else 0.0
    peak_loaded_vkt = peak_bin_vkt - peak_bin_empty
    peak_occ = (peak_bin_pax_km / peak_loaded_vkt) if peak_loaded_vkt > 1e-6 else 1.0

    return {
        "night_requests": int(round(night_req)),
        "night_completed": int(round(night_done)),
        "night_service_rate_pct": round(night_svc_pct, 2),
        "night_empty_vkt_pct": round(night_empty_pct, 2),
        "peak_bin_requests": int(round(peak_bin_req)),
        "peak_bin_completed": int(round(peak_bin_done)),
        "peak_req_rate_s": round(peak_req_rate_s, 4),
        "peak_empty_ratio": round(peak_empty_ratio, 4),
        "peak_loaded_occupancy": round(peak_occ, 3),
    }


def extract_run_calibration_metrics(
    summary_json_path: Path,
    metrics_csv_path: Optional[Path] = None,
    fleet_size: Optional[int] = None,
) -> Dict[str, Any]:
    """Extract 24h KPIs, Night (bins 0..11) metrics, and Little's Law bounds for a run."""
    with open(summary_json_path, "r", encoding="utf-8-sig") as jf:
        sdata = json.load(jf)

    method = str(sdata.get("model_prefix", "unknown"))
    if metrics_csv_path is None:
        candidate_csv = summary_json_path.parent / f"metrics_per_bin_{method}.csv"
        if candidate_csv.exists():
            metrics_csv_path = candidate_csv

    tot_req = int(sdata.get("total_requests", 0))
    comp_req = int(sdata.get("completed_requests", 0))
    evac_req = int(sdata.get("evacuated_requests", 0))
    svc_pct = float(sdata.get("service_rate_pct", 0.0))
    tot_vkt = float(sdata.get("total_vkt_km", 0.0))
    emp_vkt = float(sdata.get("empty_vkt_km", 0.0))
    emp_pct = float(sdata.get("empty_vkt_pct", 0.0))
    pax_km = float(sdata.get("pax_km", 0.0))
    vkm_pkm = float(sdata.get("veh_km_per_pax_km", 0.0))
    mean_ivtt_s = float(sdata.get("mean_ivtt_s", 0.0))
    loaded_vkt = max(0.0, tot_vkt - emp_vkt)
    loaded_occ = (pax_km / loaded_vkt) if loaded_vkt > 1e-6 else 1.0
    mean_trip_dist_m = (pax_km * 1000.0 / comp_req) if comp_req > 0 else 0.0
    eff_speed_m_s = (mean_trip_dist_m / mean_ivtt_s) if (mean_ivtt_s > 0.0 and mean_trip_dist_m > 0.0) else 0.0

    xfer = sdata.get("transfer_telemetry", {}) or {}

    record: Dict[str, Any] = {
        "fleet_size": int(fleet_size) if fleet_size is not None else int(sdata.get("fleet_size", 0) or 0),
        "method": method,
        "day": str(sdata.get("day", "")),
        "seed": int(sdata.get("seed", 0) or 0),
        "total_requests": tot_req,
        "completed_requests": comp_req,
        "rejected_requests": int(sdata.get("rejected_requests", 0)),
        "evacuated_requests": evac_req,
        "service_rate_pct": round(svc_pct, 2),
        "direct_completed": int(sdata.get("direct_completed", 0)),
        "transfer_2hop_completed": int(sdata.get("transfer_2hop_completed", 0)),
        "fallback_completed": int(sdata.get("fallback_completed", 0)),
        "transfer_leg1_done": int(xfer.get("transfer_leg1_done", 0)),
        "transfer_leg2_stranded": int(xfer.get("transfer_leg2_stranded", 0)),
        "total_vkt_km": round(tot_vkt, 2),
        "empty_vkt_km": round(emp_vkt, 2),
        "empty_vkt_pct": round(emp_pct, 2),
        "pax_km": round(pax_km, 2),
        "veh_km_per_pax_km": round(vkm_pkm, 3),
        "loaded_occupancy": round(loaded_occ, 3),
        "mean_trip_dist_m": round(mean_trip_dist_m, 1),
        "eff_inveh_speed_m_s": round(eff_speed_m_s, 3),
        "mean_wait_s": round(float(sdata.get("mean_wait_s", 0.0)), 2),
        "p95_wait_s": round(float(sdata.get("p95_wait_s", 0.0)), 2),
        "mean_ivtt_s": round(mean_ivtt_s, 2),
        "mean_detour_ratio": round(float(sdata.get("mean_detour_ratio", 0.0)), 3),
        "mean_spatial_detour_ratio": round(float(sdata.get("mean_spatial_detour_ratio", 0.0)), 3),
        "median_spatial_detour_ratio": round(float(sdata.get("median_spatial_detour_ratio", 0.0)), 3),
        "pct_shared_trips": round(float(sdata.get("pct_shared_trips", 0.0)), 2),
        "rebalance_vkt_km": round(float(sdata.get("rebalance_vkt_km", 0.0)), 2),
        "patrol_vkt_km": round(float(sdata.get("patrol_vkt_km", 0.0)), 2),
        "total_teleports": int(sdata.get("total_teleports", 0)),
        "night_service_rate_pct": 0.0,
        "night_empty_vkt_pct": 0.0,
        "peak_req_rate_s": 0.0,
        "littles_law_n_min_24h": 0.0,
        "littles_law_n_min_peak": 0.0,
    }

    if metrics_csv_path is not None and metrics_csv_path.exists():
        bin_stats = _summarize_bin_csv(metrics_csv_path)
        record.update(bin_stats)

    empty_ratio_24h = min(0.99, emp_vkt / tot_vkt) if tot_vkt > 0.0 else 0.0
    if eff_speed_m_s > 0.0 and loaded_occ > 0.0 and mean_trip_dist_m > 0.0:
        avg_rate_s = tot_req / 86400.0
        n_24h = compute_littles_law_lower_bound(
            demand_rate_req_s=avg_rate_s,
            mean_trip_dist_m=mean_trip_dist_m,
            empty_vkt_ratio=empty_ratio_24h,
            eff_speed_m_s=eff_speed_m_s,
            loaded_occupancy=loaded_occ,
            service_rate_frac=svc_pct / 100.0,
        )
        record["littles_law_n_min_24h"] = round(n_24h, 1)

        if record["peak_req_rate_s"] > 0.0:
            peak_svc_frac = (
                record["peak_bin_completed"] / record["peak_bin_requests"]
                if record["peak_bin_requests"] > 0
                else (svc_pct / 100.0)
            )
            n_peak = compute_littles_law_lower_bound(
                demand_rate_req_s=record["peak_req_rate_s"],
                mean_trip_dist_m=mean_trip_dist_m,
                empty_vkt_ratio=min(0.99, float(record.get("peak_empty_ratio", empty_ratio_24h))),
                eff_speed_m_s=eff_speed_m_s,
                loaded_occupancy=max(0.1, float(record.get("peak_loaded_occupancy", loaded_occ))),
                service_rate_frac=min(1.0, max(0.0, peak_svc_frac)),
            )
            record["littles_law_n_min_peak"] = round(n_peak, 1)

    return record


def select_calibrated_fleet_size(
    rows: Sequence[Dict[str, Any]],
    method: str = "gct_lm_transfer",
    target_service_pct: float = 90.0,
) -> Optional[Dict[str, Any]]:
    """Return the minimum fleet_size row for `method` whose service_rate_pct >= target_service_pct."""
    candidates = sorted(
        (r for r in rows if r.get("method") == method and int(r.get("fleet_size", 0)) > 0),
        key=lambda r: int(r["fleet_size"]),
    )
    for row in candidates:
        if float(row.get("service_rate_pct", 0.0)) >= float(target_service_pct):
            return dict(row)
    return None


def _discover_runs(
    stage3_dir: Optional[Path],
    stage4_dir: Optional[Path],
    day_tag: str,
    seed: int,
    stage3_fleet_size: int,
) -> List[Tuple[int, str, Path]]:
    found: Dict[Tuple[int, str], Path] = {}

    if stage3_dir is not None:
        day_dir = stage3_dir / day_tag
        if day_dir.exists():
            for m_dir in sorted(day_dir.iterdir()):
                if not m_dir.is_dir():
                    continue
                method = m_dir.name
                sj = m_dir / f"seed_{seed}" / f"simulation_summary_{method}.json"
                if sj.exists():
                    found[(int(stage3_fleet_size), method)] = sj

    if stage4_dir is not None:
        fs_dir = stage4_dir / "fleet_scaling" / day_tag
        if fs_dir.exists():
            for j_dir in sorted(fs_dir.iterdir()):
                if not j_dir.is_dir():
                    continue
                m = STAGE4_JOB_RE.match(j_dir.name)
                if not m:
                    continue
                method, f_str, _, s_str = m.groups()
                if int(s_str) != int(seed):
                    continue
                sj = j_dir / f"simulation_summary_{method}.json"
                if sj.exists():
                    found[(int(f_str), method)] = sj

    return [
        (flt, meth, found[(flt, meth)])
        for (flt, meth) in sorted(found.keys(), key=lambda k: (k[0], METHOD_ORDER.get(k[1], 99), k[1]))
    ]


def generate_fleet_calibration_proof(
    stage3_dir: Optional[Path],
    stage4_dir: Optional[Path],
    out_dir: Path,
    day_tag: str = "tuesday_2016-02-09",
    seed: int = 42,
    target_service_pct: float = 90.0,
    stage3_fleet_size: int = 300,
    out_prefix: str = "fleet_calibration_proof",
) -> Dict[str, Any]:
    """Aggregate calibration runs, validate Red Flag 1 & 2 checks, pick N*, and export CSV/JSON/MD."""
    runs = _discover_runs(stage3_dir, stage4_dir, day_tag=day_tag, seed=seed, stage3_fleet_size=stage3_fleet_size)
    rows: List[Dict[str, Any]] = [
        extract_run_calibration_metrics(sj, fleet_size=flt)
        for flt, _, sj in runs
    ]

    by_fleet: Dict[int, Dict[str, Dict[str, Any]]] = {}
    for r in rows:
        by_fleet.setdefault(int(r["fleet_size"]), {})[r["method"]] = r

    checks: List[Dict[str, Any]] = []
    for flt in sorted(by_fleet.keys()):
        grp = by_fleet[flt]
        t_row = grp.get("gct_lm_transfer")
        h1_row = grp.get("gct_lm_1hop")
        nc_row = grp.get("no_corridor")
        delta_vs_1hop = (
            round(t_row["service_rate_pct"] - h1_row["service_rate_pct"], 2)
            if (t_row and h1_row)
            else None
        )
        delta_vs_nc = (
            round(t_row["service_rate_pct"] - nc_row["service_rate_pct"], 2)
            if (t_row and nc_row)
            else None
        )
        evac_max = max((int(m["evacuated_requests"]) for m in grp.values()), default=0)
        checks.append({
            "fleet_size": flt,
            "transfer_pct": t_row["service_rate_pct"] if t_row else None,
            "one_hop_pct": h1_row["service_rate_pct"] if h1_row else None,
            "no_corridor_pct": nc_row["service_rate_pct"] if nc_row else None,
            "transfer_minus_1hop_pp": delta_vs_1hop,
            "transfer_minus_nocorr_pp": delta_vs_nc,
            "redflag2_transfer_ge_1hop": (delta_vs_1hop is not None and delta_vs_1hop >= 0.0),
            "evacuated_max": evac_max,
            "zero_evacuations": (evac_max == 0),
        })

    calibrated = select_calibrated_fleet_size(rows, method="gct_lm_transfer", target_service_pct=target_service_pct)

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{out_prefix}.csv"
    json_path = out_dir / f"{out_prefix}.json"
    md_path = out_dir / f"{out_prefix}.md"

    fieldnames = [
        "fleet_size", "method", "day", "seed",
        "service_rate_pct", "completed_requests", "evacuated_requests",
        "empty_vkt_pct", "veh_km_per_pax_km", "loaded_occupancy",
        "mean_wait_s", "p95_wait_s", "mean_ivtt_s", "eff_inveh_speed_m_s",
        "mean_detour_ratio", "mean_spatial_detour_ratio", "median_spatial_detour_ratio",
        "pct_shared_trips", "rebalance_vkt_km", "patrol_vkt_km",
        "direct_completed", "transfer_2hop_completed", "fallback_completed",
        "transfer_leg2_stranded", "night_service_rate_pct", "night_empty_vkt_pct",
        "peak_req_rate_s", "littles_law_n_min_24h", "littles_law_n_min_peak",
        "total_teleports",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})

    proof_payload = {
        "day_tag": day_tag,
        "seed": seed,
        "target_service_pct": target_service_pct,
        "calibrated_fleet_size": calibrated["fleet_size"] if calibrated else None,
        "calibrated_row": calibrated,
        "fleet_checks": checks,
        "rows": rows,
    }
    json_path.write_text(json.dumps(proof_payload, indent=2), encoding="utf-8")

    md_lines = [
        f"# Fleet Calibration & Red-Flag Proof (`{day_tag}` | `seed={seed}` | Target >= `{target_service_pct:.1f}%`)",
        "",
        f"**Selected Calibrated Fleet $N^*$:** `{calibrated['fleet_size']}` vehicles (`{calibrated['service_rate_pct']:.2f}%` service rate)"
        if calibrated
        else f"**Selected Calibrated Fleet $N^*$:** None in current sweep reached `{target_service_pct:.1f}%`.",
        "",
        "| Fleet | Method | Service % | Evac | Empty VKT % | Night Empty % | Veh-km/Pax-km | Occ | Direct | 2-Hop Xfer | Fallback | $v_{\\text{eff}}$ (m/s) | $N_{\\min}^{\\text{peak}}$ |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['fleet_size']} | `{r['method']}` | {r['service_rate_pct']:.2f}% | {r['evacuated_requests']} | "
            f"{r['empty_vkt_pct']:.2f}% | {r['night_empty_vkt_pct']:.2f}% | {r['veh_km_per_pax_km']:.3f} | "
            f"{r['loaded_occupancy']:.2f} | {r['direct_completed']} | {r['transfer_2hop_completed']} | "
            f"{r['fallback_completed']} | {r['eff_inveh_speed_m_s']:.2f} | {r['littles_law_n_min_peak']:.0f} |"
        )
    md_lines.extend([
        "",
        "## Per-Fleet Red-Flag Verification Checks",
        "| Fleet | Transfer % | 1-Hop % | No-Corridor % | $\\Delta$ vs 1-Hop | $\\Delta$ vs No-Corr | RedFlag-2 (`Xfer >= 1Hop`) | Max Evac |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: |",
    ])
    for c in checks:
        d1 = f"{c['transfer_minus_1hop_pp']:+.2f} pp" if c["transfer_minus_1hop_pp"] is not None else "n/a"
        dnc = f"{c['transfer_minus_nocorr_pp']:+.2f} pp" if c["transfer_minus_nocorr_pp"] is not None else "n/a"
        t_pct = f"{c['transfer_pct']:.2f}%" if c["transfer_pct"] is not None else "n/a"
        h_pct = f"{c['one_hop_pct']:.2f}%" if c["one_hop_pct"] is not None else "n/a"
        nc_pct = f"{c['no_corridor_pct']:.2f}%" if c["no_corridor_pct"] is not None else "n/a"
        md_lines.append(
            f"| {c['fleet_size']} | {t_pct} | {h_pct} | {nc_pct} | {d1} | {dnc} | "
            f"{'PASS' if c['redflag2_transfer_ge_1hop'] else 'CHECK'} | {c['evacuated_max']} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return proof_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze SUMO fleet calibration curve and export proof tables.")
    parser.add_argument(
        "--stage3-dir",
        type=str,
        default=str(REPO_ROOT / "paper" / "experiments" / "stage3_core_benchmark"),
    )
    parser.add_argument(
        "--stage4-dir",
        type=str,
        default=str(REPO_ROOT / "paper" / "experiments" / "stage4_sensitivity"),
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default=str(REPO_ROOT / "paper" / "tables"),
    )
    parser.add_argument("--day-tag", type=str, default="tuesday_2016-02-09")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--stage3-fleet-size", type=int, default=300)
    parser.add_argument("--target-service-pct", type=float, default=90.0)
    parser.add_argument("--out-prefix", type=str, default="fleet_calibration_proof")
    args = parser.parse_args()

    payload = generate_fleet_calibration_proof(
        stage3_dir=Path(args.stage3_dir) if args.stage3_dir else None,
        stage4_dir=Path(args.stage4_dir) if args.stage4_dir else None,
        out_dir=Path(args.out_dir),
        day_tag=args.day_tag,
        seed=args.seed,
        target_service_pct=args.target_service_pct,
        stage3_fleet_size=args.stage3_fleet_size,
        out_prefix=args.out_prefix,
    )
    print(f"[CALIBRATION PROOF] Rows={len(payload['rows'])} | N*={payload['calibrated_fleet_size']}")
    for chk in payload["fleet_checks"]:
        print(
            f"  fleet={chk['fleet_size']} | xfer={chk['transfer_pct']} | 1hop={chk['one_hop_pct']} "
            f"| nocorr={chk['no_corridor_pct']} | rf2_pass={chk['redflag2_transfer_ge_1hop']} | evac={chk['evacuated_max']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
