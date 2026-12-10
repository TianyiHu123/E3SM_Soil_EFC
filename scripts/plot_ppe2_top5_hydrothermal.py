#!/usr/bin/env python3
"""Create one rank-matched control/EFC hydrothermal figure package.

Follows plot_abby_hydrothermal_06b2.py for the 2019-2024 daily curves and
annual soil stocks, with member-specific hydrothermal predictors and no HR_vr.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset

import rank_ppe2_hydrothermal as ranking


FEATURE_REPO = Path("/pscratch/sd/t/tianyihu/efc-model-refactor")
sys.path.insert(0, str(FEATURE_REPO))
from elm.features import drydown_metrics  # noqa: E402: exact existing feature contract


WORKSPACE = Path(__file__).resolve().parents[1]
FIGURES = WORKSPACE / "figures/ppe2_top5_hydrothermal"
SITES = ranking.SITES
ENSEMBLES = ranking.ENSEMBLES
YEARS = tuple(range(2019, 2025))
ALL_YEARS = tuple(range(2018, 2025))
NDAY = 365 * len(YEARS)
NLEV = 10
NAMES = ("SR", "HR", "GPP", "NEE", "LITR3_HR", "SOIL3_HR")
HR_COMPONENTS = ("CWDC_HR", "LITR1_HR", "LITR2_HR", "LITR3_HR",
                 "SOIL1_HR", "SOIL2_HR", "SOIL3_HR", "SOIL4_HR")
XINFO = {
    "H2OSOI": ("Model soil water", "m³ m⁻³"),
    "TSOI": ("Model soil temperature", "°C"),
    "SM_theta_res_Y_esm": ("Rolling annual mean drying intensity", "m³ m⁻³"),
    "SM_tau_Y_esm": ("Rolling annual mean drying duration", "feature units"),
    "A_Y_T": ("Rolling annual mean temperature", "°C"),
}
COLORS = ("#555555", "#2369a8")


def clean(values: np.ndarray) -> np.ndarray:
    return np.asarray(np.ma.filled(values, np.nan), dtype=np.float64)


def case_path(site: str, ensemble: str, member_id: str) -> tuple[Path, str]:
    case = f"{site}_ppe2_vertc"
    if ensemble.endswith("_efc_l3s3"):
        case += "_efc_l3s3"
    case += "_I20TRCNPRDCTCBC"
    run = ranking.PROJECT / ensemble / site / "UQ" / case / member_id
    return run, case


def _check_hourly_bounds(ds: Dataset, year: int, path: Path) -> None:
    time = ds.variables["time"]
    bounds = ds.variables[time.getncattr("bounds")]
    start = 365 * (year - 2018)
    count = 365 * 24 if year <= 2024 else 1
    first_expected = [start - 1 / 24, start]
    last_expected = ([start + 365 - 2 / 24, start + 365 - 1 / 24]
                     if year <= 2024 else first_expected)
    if (time.getncattr("calendar") != "noleap"
            or time.getncattr("units") != "days since 2018-01-01 00:00:00"
            or len(time) != count
            or not np.allclose(clean(bounds[0, :]), first_expected, atol=1e-6)
            or not np.allclose(clean(bounds[-1, :]), last_expected, atol=1e-6)):
        raise ValueError(f"unexpected hourly time axis: {path}")


def _hourly_flux(ds: Dataset, name: str, path: Path) -> np.ndarray:
    var = ds.variables[name]
    if var.getncattr("units") != "gC/m^2/s":
        raise ValueError(f"unexpected {name} units: {path}")
    return clean(var[:, 0])


def _aggregate_daily_flux(hourly: np.ndarray) -> np.ndarray:
    hourly = hourly.reshape(2555, 24)
    valid = np.all(np.isfinite(hourly), axis=1)
    daily = np.sum(np.where(np.isfinite(hourly), hourly, 0.0), axis=1) * 3600.0
    daily[~valid] = np.nan
    return daily


def _aggregate_daily_state(hourly: np.ndarray) -> np.ndarray:
    hourly = hourly.reshape(2555, 24, NLEV)
    valid = np.all(np.isfinite(hourly), axis=1)
    daily = np.mean(np.where(np.isfinite(hourly), hourly, 0.0), axis=1)
    daily[~valid] = np.nan
    return daily


def read_daily(run: Path, case: str) -> tuple[dict, dict, dict]:
    flux_parts = {name: [] for name in NAMES}
    state_parts = {name: [] for name in ("H2OSOI", "TSOI")}
    for year in (*ALL_YEARS, 2025):
        path = run / f"{case}.elm.h1.{year}-01-01-00000.nc"
        with Dataset(path) as ds:
            _check_hourly_bounds(ds, year, path)
            for name in NAMES:
                if name == "HR":
                    components = [_hourly_flux(ds, part, path) for part in HR_COMPONENTS]
                    flux_parts[name].append(np.sum(components, axis=0))
                else:
                    flux_parts[name].append(_hourly_flux(ds, name, path))
            for name in state_parts:
                state_parts[name].append(clean(ds.variables[name][:, :NLEV, 0]))
    flux = {name: _aggregate_daily_flux(np.concatenate(parts)[1:]) for name, parts in flux_parts.items()}
    state = {name: _aggregate_daily_state(np.concatenate(parts)[1:]) for name, parts in state_parts.items()}
    coverage = {name: int(np.isfinite(values[365:]).sum()) for name, values in flux.items()}
    for name in NAMES:
        flux[name] = flux[name][365:]
    return flux, state, coverage


def member_features(state: dict) -> dict:
    """Replicate Y-window features from elm.features for the plotted years."""
    moisture = state["H2OSOI"]
    temperature = state["TSOI"]
    if (moisture.shape != (2555, NLEV) or temperature.shape != (2555, NLEV)
            or not np.all(np.isfinite(moisture)) or not np.all(np.isfinite(temperature))):
        raise ValueError("incomplete hydrothermal state for rolling features")
    theta = np.full((NDAY, NLEV), np.nan)
    tau = np.full((NDAY, NLEV), np.nan)
    annual_temperature = np.full((NDAY, NLEV), np.nan)
    for j in range(NLEV):
        for i in range(NDAY):
            current = i + 365
            _, tau[i, j], theta[i, j] = drydown_metrics(moisture[current - 365:current, j])
            annual_temperature[i, j] = float(np.mean(temperature[current - 365:current, j] - 273.15))
    return {
        "SM_theta_res_Y_esm": theta,
        "SM_tau_Y_esm": tau,
        "A_Y_T": annual_temperature,
    }


def layer_edges(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    dz = np.empty_like(z)
    dz[0] = 0.5 * (z[0] + z[1])
    dz[1:-1] = 0.5 * (z[2:] - z[:-2])
    dz[-1] = z[-1] - z[-2]
    edge = np.r_[0.0, (z[:-1] + z[1:]) / 2.0, z[-1] + dz[-1] / 2.0]
    return dz, edge


def read_annual_stocks(run: Path, case: str, depth_m: float) -> dict:
    stocks = {"C": np.full(len(YEARS), np.nan), "N": np.full(len(YEARS), np.nan)}
    for i, year in enumerate(YEARS):
        path = run / f"{case}.elm.h0.{year + 1}-01-01-00000.nc"
        with Dataset(path) as ds:
            bounds = clean(ds.variables["time_bounds"][:])
            start = 365 * (year - 2018)
            if bounds.shape != (1, 2) or not np.allclose(bounds[0], [start, start + 365]):
                raise ValueError(f"unexpected annual time bounds: {path}")
            z = clean(ds.variables["levgrnd"][:])
            dz, edge = layer_edges(z)
            weight = np.maximum(0.0, np.minimum(edge[1:NLEV + 1], depth_m) - edge[:NLEV])
            for kind in ("C", "N"):
                pool = sum(clean(ds.variables[f"SOIL{p}{kind}_vr"][0, :NLEV, 0]) for p in range(1, 5))
                stocks[kind][i] = float(np.sum(pool * weight))
                full = float(np.sum(pool * dz[:NLEV]))
                recorded = float(clean(ds.variables[f"TOTSOM{kind}"][0, 0]))
                if abs(full - recorded) / max(abs(recorded), 1.0) > 0.05:
                    raise ValueError(f"{path}: full-profile TOTSOM{kind} reconstruction differs by >5%")
    return stocks


def bins(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    x = x[np.isfinite(x)]
    span = np.max(x) - np.min(x)
    iqr = np.percentile(x, 75) - np.percentile(x, 25)
    count = int(np.clip(np.ceil(span / (2 * iqr / np.cbrt(len(x)))), 5, 10)) if iqr > 0 else 5
    edges = np.linspace(np.min(x), np.max(x), count + 1)
    return edges, 0.5 * (edges[:-1] + edges[1:])


def summary(x: np.ndarray, y: np.ndarray, edges: np.ndarray, min_n: int = 8) -> tuple[np.ndarray, np.ndarray]:
    ix = np.searchsorted(edges, x, side="right") - 1
    ix[x == edges[-1]] = len(edges) - 2
    q = np.full((3, len(edges) - 1), np.nan)
    counts = np.zeros(len(edges) - 1, dtype=int)
    for b in range(len(edges) - 1):
        values = y[(ix == b) & np.isfinite(x) & np.isfinite(y)]
        counts[b] = len(values)
        if len(values) >= min_n:
            q[:, b] = np.percentile(values, (25, 50, 75))
    return q, counts


def save(fig: plt.Figure, out: Path, name: str) -> None:
    fig.savefig(out / f"{name}.png", dpi=145)
    fig.savefig(out / f"{name}.pdf")
    plt.close(fig)


def plot_curves(site: str, labels: tuple[str, str], fluxes: list[dict], xdata: list[dict],
                observed: dict, out: Path, counts: dict) -> None:
    for var in NAMES:
        for xname, (xtitle, xunit) in XINFO.items():
            xs = [member[xname] for member in xdata]
            obs_x = np.mean(np.stack(xs), axis=0)
            for mode in (("full", "observed") if var in observed else ("full",)):
                for group, layers in (("shallow", range(0, 5)), ("deep", range(5, 10))):
                    fig, axes = plt.subplots(5, 1, figsize=(9, 13), sharex=False, constrained_layout=True)
                    for ax, j in zip(axes, layers):
                        pooled = np.concatenate([x[:, j] for x in xs])
                        finite = pooled[np.isfinite(pooled)]
                        if not len(finite) or np.min(finite) == np.max(finite):
                            ax.set_visible(False)
                            continue
                        edges, center = bins(finite)
                        shift = (edges[1] - edges[0]) * 0.11
                        for c in (0, 1):
                            x = xs[c][:, j]
                            y = fluxes[c][var]
                            if mode == "observed":
                                y = np.where(np.isfinite(observed[var]), y, np.nan)
                            q, cnt = summary(x, y, edges)
                            good = np.isfinite(q[1])
                            ax.errorbar(center[good] + (c - 0.5) * shift, q[1, good],
                                        yerr=np.vstack((q[1, good] - q[0, good], q[2, good] - q[1, good])),
                                        fmt="o-", ms=3.5, lw=1, capsize=2, color=COLORS[c], label=labels[c])
                            counts[f"{var}/{xname}/{mode}/L{j+1}/{labels[c]}"] = cnt.tolist()
                        if mode == "observed":
                            oq, ocnt = summary(obs_x[:, j], observed[var], edges)
                            good = np.isfinite(oq[1])
                            ax.errorbar(center[good], oq[1, good],
                                        yerr=np.vstack((oq[1, good] - oq[0, good], oq[2, good] - oq[1, good])),
                                        fmt="s--", ms=3, lw=1, capsize=2, color="#c62828", label="Observed")
                            counts[f"{var}/{xname}/{mode}/L{j+1}/Observed"] = ocnt.tolist()
                        ax.set_ylabel(f"L{j+1}\ng C m⁻² d⁻¹")
                        ax.grid(alpha=0.2)
                        ax.legend(fontsize=6, ncol=3, loc="best")
                    axes[-1].set_xlabel(f"{xtitle} ({xunit})")
                    period = "observed days" if mode == "observed" else "all common days"
                    fig.suptitle(f"{site} {var} vs {xtitle}\n"
                                 f"Control vs EFC · {group} layers · {period}\n"
                                 "Median [25th, 75th] · paired member predictors", fontsize=10.5)
                    save(fig, out, f"{var}_{xname}_{mode}_{group}")


def plot_stocks(site: str, stocks: list[dict], labels: tuple[str, str], soil: dict, out: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13, 7), sharex="col", constrained_layout=True)
    depth = float(soil["effective_depth_m"])
    for row, (kind, unit, key) in enumerate(zip(("C", "N"), ("g C m⁻²", "g N m⁻²"),
                                                ("TOTSOMC_gC_m2", "TOTSOMN_gN_m2"))):
        for col, ax in enumerate(axes[row]):
            for c in (0, 1):
                ax.plot(YEARS, stocks[c][kind], "o-", label=labels[c], color=COLORS[c])
            if col == 0:
                ax.axhline(float(soil[key]), ls="--", color="#c62828", lw=1.4, label="NEON observed")
            ax.set_title("Absolute comparison" if col == 0 else "Model range close-up")
            ax.set_ylabel(f"Soil {kind}, 0–{depth:g} m ({unit})")
            ax.grid(alpha=0.2)
            ax.legend(fontsize=8, ncol=4)
    for ax in axes[-1]:
        ax.set_xlabel("Averaging year (annual h0)")
    fig.suptitle(f"{site} control vs EFC: depth-matched soil stocks; soil1–4 pools with partial-layer integration")
    save(fig, out, "soil_CN_depthmatched_annual")


def skill(model: np.ndarray, obs: np.ndarray) -> dict:
    keep = np.isfinite(model) & np.isfinite(obs)
    if not np.any(keep):
        raise ValueError("no paired observed days for figure skill")
    err = model[keep] - obs[keep]
    return {
        "n_days": int(keep.sum()), "bias_gC_m2_day": float(np.mean(err)),
        "mae_gC_m2_day": float(np.mean(np.abs(err))),
        "rmse_gC_m2_day": float(np.sqrt(np.mean(err * err))),
    }


def make_package(index: int) -> Path:
    if not 0 <= index < 20:
        raise ValueError("plot index must be 0..19")
    site = SITES[index // 5]
    rank = index % 5 + 1
    rankings = [json.loads((ranking.OUT / site / f"{ensemble}.json").read_text()) for ensemble in ENSEMBLES]
    for item, ensemble in zip(rankings, ENSEMBLES):
        if item["site"] != site or item["ensemble"] != ensemble:
            raise ValueError("ranking site/ensemble mismatch")
    records = [item["top5"][rank - 1] for item in rankings]
    labels = (f"Control {records[0]['member_id']}", f"EFC {records[1]['member_id']}")
    obs_gpp, obs_sr, _, context = ranking.read_observations(site)
    observed = {"GPP": obs_gpp, "SR": obs_sr}
    soil_path = ranking.RELEASE / "sites" / site / "soil_cn.json"
    soil = json.loads(soil_path.read_text())
    depth = float(soil["effective_depth_m"])
    out = FIGURES / site / f"rank_{rank:02d}"
    out.mkdir(parents=True, exist_ok=True)
    fluxes: list[dict] = []
    xdata: list[dict] = []
    stocks: list[dict] = []
    coverage: dict = {}
    runs: dict = {}
    for record, label, ensemble in zip(records, labels, ENSEMBLES):
        run, case = case_path(site, ensemble, record["member_id"])
        flux, state, cover = read_daily(run, case)
        features = member_features(state)
        features["H2OSOI"] = state["H2OSOI"][365:]
        features["TSOI"] = state["TSOI"][365:] - 273.15
        stock = read_annual_stocks(run, case, depth)
        fluxes.append(flux)
        xdata.append(features)
        stocks.append(stock)
        coverage[label] = cover
        runs[label] = {"run": str(run), "case": case}
        print(f"{site} rank {rank}: loaded {label}", flush=True)
    counts: dict = {}
    plot_curves(site, labels, fluxes, xdata, observed, out, counts)
    plot_stocks(site, stocks, labels, soil, out)
    pngs = sorted(out.glob("*.png"))
    pdfs = sorted(out.glob("*.pdf"))
    if len(pngs) != 81 or len(pdfs) != 81:
        raise ValueError(f"expected 81 PNG and PDF plots, got {len(pngs)} and {len(pdfs)}")
    feature_source = FEATURE_REPO / "elm/features.py"
    provenance = {
        "schema": "ppe2-top5-hydrothermal-figures-v1", "site": site, "pair_rank": rank,
        "period": "2019-01-01/2024-12-31", "control": records[0], "efc": records[1],
        "runs": runs, "observation_release": str(ranking.RELEASE),
        "observation_details": context["metadata"],
        "feature_source": str(feature_source),
        "feature_source_sha256": hashlib.sha256(feature_source.read_bytes()).hexdigest(),
        "feature_method": "member-specific 365-prior-day drydown and temperature windows, excluding current day, using elm.features.drydown_metrics",
        "observation_x": "mean of the pair's member-specific model predictor values on each observed day",
        "hr_method": "sum of CWDC_HR, LITR1-3_HR, and SOIL1-4_HR hourly component fluxes",
        "annual_stock_method": f"soil1-4 C/N vertical concentrations integrated to site observation depth {depth:g} m using partial layers",
        "daily_coverage": coverage,
        "observation_skill": {name: {label: skill(fluxes[c][name], obs) for c, label in enumerate(labels)}
                              for name, obs in observed.items()},
        "bin_counts": counts, "figure_count_per_format": 81,
    }
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    print(f"{site} rank {rank}: wrote {len(pngs)} PNG and {len(pdfs)} PDF plots to {out}", flush=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=int, required=True, help="0..19, site-major then pair rank")
    args = parser.parse_args()
    make_package(args.index)


if __name__ == "__main__":
    main()
