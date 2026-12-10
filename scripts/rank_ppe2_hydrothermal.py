#!/usr/bin/env python3
"""Rank native PPE2 and EFC PPE2 members against NEON release_0003.

The three equally weighted ranks are daily GPP RMSE, daily SR RMSE, and
the observation-only joint log-stock C/N quadratic.  Each site and ensemble
is ranked independently.  This script performs one site/ensemble work item.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


PROJECT = Path("/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project")
WORKSPACE = Path(__file__).resolve().parents[1]
OUT = WORKSPACE / "analysis/ppe2_top5_hydrothermal/ranking"
RELEASE = PROJECT / "NEON_ppe2_vertc/observation_products/release_0003"
SITES = ("ABBY", "JERC", "OSBS", "SOAP")
ENSEMBLES = ("NEON_ppe2_vertc", "NEON_ppe2_vertc_efc_l3s3")
FIRST_DAY = 365  # 2019-01-01, measured from 2018-01-01 on the noleap calendar
LAST_DAY_EXCLUSIVE = 2555  # 2025-01-01
HOURS_PER_DAY = 24
MEMBERS = 1024


def clean(values: np.ndarray) -> np.ndarray:
    return np.asarray(np.ma.filled(values, np.nan), dtype=np.float64)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation_vector(dataset: Dataset, variable: str) -> np.ndarray:
    prefix = "GPP" if variable == "GPP_gated" else "SR"
    coord = "gpp_day" if prefix == "GPP" else "sr_day"
    days = np.asarray(dataset.variables[coord][:], dtype=np.int64)
    values = clean(dataset.variables[variable][:])
    eligible = np.asarray(dataset.variables[f"{prefix}_eligible"][:], dtype=np.int8) == 1
    if not (days.shape == values.shape == eligible.shape):
        raise ValueError(f"observation shape mismatch for {variable}")
    keep = (days >= FIRST_DAY) & (days < LAST_DAY_EXCLUSIVE) & eligible & np.isfinite(values)
    selected = days[keep] - FIRST_DAY
    if len(np.unique(selected)) != len(selected) or not len(selected):
        raise ValueError(f"invalid or empty {variable} observation days")
    result = np.full(LAST_DAY_EXCLUSIVE - FIRST_DAY, np.nan)
    result[selected] = values[keep]
    return result


def read_observations(site: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    site_root = RELEASE / "sites" / site
    with Dataset(site_root / "flux_daily.nc") as ds:
        if ds.getncattr("calendar") != "noleap" or ds.getncattr("flux_units") != "gC/m^2/day":
            raise ValueError(f"{site}: observation calendar or units mismatch")
        gpp = observation_vector(ds, "GPP_gated")
        sr = observation_vector(ds, "SR")
    if np.isfinite(gpp[-1]) or np.isfinite(sr[-1]):
        raise ValueError(f"{site}: final 2024 day has observations; read the 2025 rollover hour")
    soil = json.loads((site_root / "soil_cn.json").read_text())
    observed = np.array([soil["TOTSOMC_gC_m2"], soil["TOTSOMN_gN_m2"]], dtype=float)
    if not np.all(np.isfinite(observed)) or np.any(observed <= 0):
        raise ValueError(f"{site}: invalid observed C/N stock")
    with Dataset(site_root / "uncertainty.nc") as ds:
        cv = clean(ds.variables["cv"][:])
        baseline_cv = float(ds.getncattr("baseline_cv"))
        index = np.flatnonzero(np.isclose(cv, baseline_cv, atol=1e-12, rtol=0))
        if len(index) != 1 or not np.isclose(baseline_cv, 0.3):
            raise ValueError(f"{site}: baseline C/N CV is not uniquely 0.3")
        covariance = clean(ds.variables["observation_log_covariance"][index[0], :, :])
    if covariance.shape != (2, 2) or not np.allclose(covariance, covariance.T):
        raise ValueError(f"{site}: invalid C/N observation covariance")
    np.linalg.cholesky(covariance)
    meta = {
        "observation_release": str(RELEASE),
        "release_manifest_sha256": sha256(RELEASE / "release_manifest.json"),
        "gpp_field": "GPP_gated",
        "gpp_days": int(np.isfinite(gpp).sum()),
        "sr_field": "SR",
        "sr_days": int(np.isfinite(sr).sum()),
        "observed_cn": observed.tolist(),
        "cn_observation_cv": baseline_cv,
        "cn_observation_log_covariance": covariance.tolist(),
        "effective_depth_m": float(soil["effective_depth_m"]),
    }
    return gpp, sr, observed, {"covariance": covariance, "metadata": meta}


def read_spinup(site: str, ensemble: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    path = PROJECT / ensemble / "spinup_preprocessing" / site / f"{site}_spinup_preprocessing.nc"
    with Dataset(path) as ds:
        members = np.asarray(ds.variables["member"][:], dtype=np.int64)
        carbon = clean(ds.variables["TOTSOMC_NEONDEPTH"][:])
        nitrogen = clean(ds.variables["TOTSOMN_NEONDEPTH"][:])
        depth = float(ds.variables["NEON_OBS_DEPTH"].getValue())
    if (not np.array_equal(members, np.arange(1, MEMBERS + 1))
            or carbon.shape != (MEMBERS,) or nitrogen.shape != (MEMBERS,)):
        raise ValueError(f"{site} {ensemble}: unexpected spinup member mapping")
    if not np.all(np.isfinite(carbon) & np.isfinite(nitrogen) & (carbon > 0) & (nitrogen > 0)):
        raise ValueError(f"{site} {ensemble}: nonpositive or missing depth-corrected spinup stock")
    return carbon, nitrogen, np.array([depth])


def model_flux_path(site: str, ensemble: str, member: int, flux: str) -> Path:
    case = f"{site}_ppe2_vertc"
    if ensemble.endswith("_efc_l3s3"):
        case += "_efc_l3s3"
    case += "_I20TRCNPRDCTCBC"
    return PROJECT / ensemble / site / "UQ" / case / f"g{member:05d}" / f"{flux}.nc"


def model_daily_flux(path: Path, flux: str) -> np.ndarray:
    with Dataset(path) as ds:
        time = ds.variables["time"]
        if (time.shape != (LAST_DAY_EXCLUSIVE * HOURS_PER_DAY,)
                or time.getncattr("calendar") != "noleap"
                or time.getncattr("units") != "days since 2018-01-01 00:00:00"):
            raise ValueError(f"{path}: unexpected time axis")
        bounds = ds.variables[time.getncattr("bounds")]
        first = clean(bounds[0, :])
        last = clean(bounds[-1, :])
        control_layout = (np.allclose(first, [-1 / 24, 0], atol=1e-6)
                          and np.allclose(last, [LAST_DAY_EXCLUSIVE - 2 / 24,
                                                 LAST_DAY_EXCLUSIVE - 1 / 24], atol=1e-6))
        efc_layout = (np.allclose(first, [0, 1 / 24], atol=1e-6)
                      and np.allclose(last, [LAST_DAY_EXCLUSIVE - 1 / 24,
                                             LAST_DAY_EXCLUSIVE], atol=1e-6))
        if not (control_layout or efc_layout):
            raise ValueError(f"{path}: unexpected time bounds")
        var = ds.variables[flux]
        if var.getncattr("units") != "gC/m^2/s":
            raise ValueError(f"{path}: unexpected {flux} units")
        # The original control postprocessing retained the leading rollover
        # hour and omitted the final one; EFC postprocessing shifted the
        # compact file by one hour to contain complete 2018-2024 days.
        offset = 1 if control_layout else 0
        stored = clean(var[FIRST_DAY * HOURS_PER_DAY + offset:LAST_DAY_EXCLUSIVE * HOURS_PER_DAY, 0])
    hourly = np.full((LAST_DAY_EXCLUSIVE - FIRST_DAY) * HOURS_PER_DAY, np.nan)
    hourly[:len(stored)] = stored
    hourly = hourly.reshape(LAST_DAY_EXCLUSIVE - FIRST_DAY, HOURS_PER_DAY)
    complete = np.all(np.isfinite(hourly), axis=1)
    result = np.sum(np.where(np.isfinite(hourly), hourly, 0.0), axis=1) * 3600.0
    result[~complete] = np.nan
    return result


def rmse(model: np.ndarray, observed: np.ndarray) -> float:
    keep = np.isfinite(observed)
    if not np.all(np.isfinite(model[keep])):
        return float("nan")
    return float(np.sqrt(np.mean(np.square(model[keep] - observed[keep]))))


def ordinal_rank(scores: np.ndarray, eligible: np.ndarray) -> np.ndarray:
    """Return deterministic 1-based ranks; equal scores use lower member ID."""
    rank = np.zeros(len(scores), dtype=np.int64)
    ids = np.flatnonzero(eligible)
    ordered = ids[np.lexsort((ids, scores[ids]))]
    rank[ordered] = np.arange(1, len(ordered) + 1)
    return rank


def rank_site_ensemble(site: str, ensemble: str) -> dict:
    gpp_obs, sr_obs, observed_cn, context = read_observations(site)
    carbon, nitrogen, depth = read_spinup(site, ensemble)
    if not np.isclose(depth[0], context["metadata"]["effective_depth_m"], atol=1e-8):
        raise ValueError(f"{site} {ensemble}: spinup and observed effective depths differ")
    covariance = context["covariance"]
    stock = np.column_stack([carbon, nitrogen])
    residual = np.log(observed_cn)[None, :] - np.log(stock)
    solved = np.linalg.solve(np.linalg.cholesky(covariance), residual.T).T
    cn_q = np.einsum("ij,ij->i", solved, solved)
    gpp_rmse = np.full(MEMBERS, np.nan)
    sr_rmse = np.full(MEMBERS, np.nan)
    errors: dict[str, str] = {}
    for member in range(1, MEMBERS + 1):
        try:
            gpp_rmse[member - 1] = rmse(model_daily_flux(model_flux_path(site, ensemble, member, "GPP"), "GPP"), gpp_obs)
            sr_rmse[member - 1] = rmse(model_daily_flux(model_flux_path(site, ensemble, member, "SR"), "SR"), sr_obs)
        except (OSError, KeyError, ValueError) as exc:
            errors[f"g{member:05d}"] = str(exc)
        if member % 128 == 0:
            print(f"{site} {ensemble}: scored {member}/{MEMBERS}", flush=True)
    eligible = np.isfinite(gpp_rmse) & np.isfinite(sr_rmse) & np.isfinite(cn_q)
    if int(eligible.sum()) < 5:
        sample_error = next(iter(errors.values()), "nonfinite flux RMSE on observed days")
        raise ValueError(f"{site} {ensemble}: fewer than five eligible members; first failure: {sample_error}")
    gpp_rank = ordinal_rank(gpp_rmse, eligible)
    sr_rank = ordinal_rank(sr_rmse, eligible)
    cn_rank = ordinal_rank(cn_q, eligible)
    rank_sum = gpp_rank + sr_rank + cn_rank
    ids = np.flatnonzero(eligible)
    final_order = ids[np.lexsort((ids, cn_q[ids], sr_rmse[ids], gpp_rmse[ids], rank_sum[ids]))]
    overall_rank = np.zeros(MEMBERS, dtype=np.int64)
    overall_rank[final_order] = np.arange(1, len(final_order) + 1)
    outdir = OUT / site
    outdir.mkdir(parents=True, exist_ok=True)
    stem = outdir / ensemble
    fields = ("member_id", "eligible", "gpp_rmse_gC_m2_day", "sr_rmse_gC_m2_day",
              "cn_joint_log_q", "gpp_rank", "sr_rank", "cn_rank", "rank_sum", "overall_rank")
    with (stem.with_suffix(".csv")).open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(fields)
        for i in range(MEMBERS):
            writer.writerow([f"g{i+1:05d}", bool(eligible[i]), gpp_rmse[i], sr_rmse[i], cn_q[i],
                             int(gpp_rank[i]), int(sr_rank[i]), int(cn_rank[i]), int(rank_sum[i]), int(overall_rank[i])])
    top = []
    for i in final_order[:5]:
        top.append({
            "member_id": f"g{i+1:05d}", "sample_row": int(i+1), "overall_rank": int(overall_rank[i]),
            "gpp_rmse_gC_m2_day": float(gpp_rmse[i]), "sr_rmse_gC_m2_day": float(sr_rmse[i]),
            "cn_joint_log_q": float(cn_q[i]), "gpp_rank": int(gpp_rank[i]),
            "sr_rank": int(sr_rank[i]), "cn_rank": int(cn_rank[i]), "rank_sum": int(rank_sum[i]),
            "spinup_carbon_gC_m2": float(carbon[i]), "spinup_nitrogen_gN_m2": float(nitrogen[i]),
        })
    summary = {
        "schema": "ppe2-top5-hydrothermal-ranking-v1", "site": site, "ensemble": ensemble,
        "period": "2019-01-01/2024-12-31", "eligible_members": int(eligible.sum()),
        "excluded_members": errors,
        "methods": {
            "flux": "sqrt(mean((model_daily_integral - released_daily_observation)^2)) on all eligible observed days; require all model days",
            "cn": "r.T @ inv(observation_log_covariance[cv=0.3]) @ r, r=ln(observed_depth_stock)-ln(model_depth_stock); no surrogate or depth-estimator bias/covariance",
            "ranking": "ordinal 1-based ranks for GPP, SR, joint C/N within each site and ensemble; sum; ties by GPP RMSE, SR RMSE, C/N q, member ID",
        },
        "observations": context["metadata"],
        "spinup_file": str(PROJECT / ensemble / "spinup_preprocessing" / site / f"{site}_spinup_preprocessing.nc"),
        "score_table": str(stem.with_suffix(".csv")), "top5": top,
    }
    stem.with_suffix(".json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=int, required=True, help="0..7, site-major then ensemble")
    args = parser.parse_args()
    if not 0 <= args.index < len(SITES) * len(ENSEMBLES):
        parser.error("index must be 0..7")
    site = SITES[args.index // len(ENSEMBLES)]
    ensemble = ENSEMBLES[args.index % len(ENSEMBLES)]
    result = rank_site_ensemble(site, ensemble)
    print(json.dumps({"site": site, "ensemble": ensemble, "top5": [x["member_id"] for x in result["top5"]]}), flush=True)


if __name__ == "__main__":
    main()
