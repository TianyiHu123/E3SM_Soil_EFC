#!/usr/bin/env python3
"""Verify every rank-matched figure package and write the pair index."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

import rank_ppe2_hydrothermal as ranking


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "figures/ppe2_top5_hydrothermal"
ANALYSIS = ROOT / "analysis/ppe2_top5_hydrothermal"


def main() -> None:
    rows = []
    for site in ranking.SITES:
        summaries = [json.loads((ranking.OUT / site / f"{ensemble}.json").read_text())
                     for ensemble in ranking.ENSEMBLES]
        for summary, ensemble in zip(summaries, ranking.ENSEMBLES):
            if (summary["site"] != site or summary["ensemble"] != ensemble
                    or len(summary["top5"]) != 5
                    or len({item["member_id"] for item in summary["top5"]}) != 5):
                raise ValueError(f"invalid ranking summary: {site} {ensemble}")
        for rank in range(1, 6):
            control, efc = (summary["top5"][rank - 1] for summary in summaries)
            folder = FIGURES / site / f"rank_{rank:02d}"
            provenance = json.loads((folder / "provenance.json").read_text())
            if (provenance["site"] != site or provenance["pair_rank"] != rank
                    or provenance["control"]["member_id"] != control["member_id"]
                    or provenance["efc"]["member_id"] != efc["member_id"]):
                raise ValueError(f"pair/provenance mismatch: {site} rank {rank}")
            for kind in ("png", "pdf"):
                if len(list(folder.glob(f"*.{kind}"))) != 81:
                    raise ValueError(f"incomplete {kind} figures: {folder}")
            for label, record in ((f"Control {control['member_id']}", control),
                                  (f"EFC {efc['member_id']}", efc)):
                for var in ("GPP", "SR"):
                    reported = provenance["observation_skill"][var][label]["rmse_gC_m2_day"]
                    ranked = record[f"{var.lower()}_rmse_gC_m2_day"]
                    if not np.isclose(reported, ranked, atol=1e-8, rtol=1e-8):
                        raise ValueError(f"plot/ranking RMSE mismatch: {site} rank {rank} {label} {var}")
            rows.append({
                "site": site, "pair_rank": rank,
                "control_member": control["member_id"], "efc_member": efc["member_id"],
                "control_rank_sum": control["rank_sum"], "efc_rank_sum": efc["rank_sum"],
                "control_gpp_rmse": control["gpp_rmse_gC_m2_day"],
                "efc_gpp_rmse": efc["gpp_rmse_gC_m2_day"],
                "control_sr_rmse": control["sr_rmse_gC_m2_day"],
                "efc_sr_rmse": efc["sr_rmse_gC_m2_day"],
                "control_cn_q": control["cn_joint_log_q"],
                "efc_cn_q": efc["cn_joint_log_q"],
                "figure_folder": str(folder),
            })
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    with (ANALYSIS / "selected_pairs.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    audit = {
        "schema": "ppe2-top5-hydrothermal-audit-v1",
        "ranking_summaries": 8, "pair_packages": len(rows),
        "png_figures": len(rows) * 81, "pdf_figures": len(rows) * 81,
        "selected_pairs_csv": str(ANALYSIS / "selected_pairs.csv"),
    }
    (ANALYSIS / "audit.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    print(json.dumps(audit, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
