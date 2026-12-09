#!/usr/bin/env python3
"""ABBY moisture/temperature response plots from accepted 06B2 output.

Reads one annual h1 file at a time, retaining only daily aggregates. No ELM jobs.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import cftime
from netCDF4 import Dataset

from plot_efc_diagnostics_06b2 import CASES_3
import efc_hist_lib as hist

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures/06b2_l3s3/hydrothermal"
PRED = Path("/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/ABBY_ctrlvertsoc_features.csv")
OBS = Path("/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe_vertcopt/diagnostics/ABBY/collocated_flux.nc")
SOIL_OBS = Path("/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/observation_products/release_0002/sites/ABBY/soil_cn.json")
YEARS = tuple(range(2019, 2025))
NDAY = 365 * len(YEARS)
NLEV = 10
NAMES = ("SR", "HR", "GPP", "NEE", "LITR3_HR", "SOIL3_HR")
XINFO = {
    "H2OSOI": ("Model soil water", "m³ m⁻³"),
    "TSOI": ("Model soil temperature", "°C"),
    "SM_theta_res_Y_esm": ("Rolling annual mean drying intensity", "m³ m⁻³"),
    "SM_tau_Y_esm": ("Rolling annual mean drying duration", "feature units"),
    "A_Y_T": ("Rolling annual mean temperature", "°C"),
}
COLORS = ("#555555", "#d87918", "#2369a8")
LABELS = ("Control", "L3", "L3S3")
SETS = (
    ("three_case", (0, 1, 2), {0: "Control", 1: "L3", 2: "L3S3"}),
    ("control_vs_efc_lignin", (0, 2), {0: "Control", 2: "EFC_lignin"}),
)


def clean(a):
    return np.asarray(np.ma.filled(a, np.nan), dtype=float)


def day_index(t):
    if t.year not in YEARS:
        return None
    return (t.year - 2019) * 365 + int(t.dayofyr) - 1


def read_daily(run, case):
    flux_sum = {v: np.zeros(NDAY) for v in NAMES}
    flux_n = {v: np.zeros(NDAY, dtype=int) for v in NAMES}
    state_sum = {v: np.zeros((NDAY, NLEV)) for v in ("H2OSOI", "TSOI")}
    state_n = {v: np.zeros((NDAY, NLEV), dtype=int) for v in state_sum}
    files = sorted(Path(run).glob(f"{case}.elm.h1.*.nc"))
    if not files:
        raise FileNotFoundError(f"No h1 files for {case}")
    for file in files:
        with Dataset(file) as nc:
            begin, end, _ = hist._decode_bounds(nc)
            day = np.array([day_index(t) for t in begin], dtype=object)
            keep = np.array([i for i, d in enumerate(day) if d is not None and (end[i] - begin[i]).total_seconds() == 3600], dtype=int)
            if not len(keep):
                continue
            idx = np.array([day[i] for i in keep], dtype=int)
            for var in NAMES:
                if var not in nc.variables:
                    continue
                units = getattr(nc.variables[var], "units", "")
                if units != "gC/m^2/s":
                    raise ValueError(f"Unexpected units {case} {var}: {units}")
                val = clean(nc.variables[var][keep, 0]) * 3600.0
                ok = np.isfinite(val)
                np.add.at(flux_sum[var], idx[ok], val[ok])
                np.add.at(flux_n[var], idx[ok], 1)
            for var in state_sum:
                vals = clean(nc.variables[var][keep, :NLEV, 0])
                for j in range(NLEV):
                    ok = np.isfinite(vals[:, j])
                    np.add.at(state_sum[var][:, j], idx[ok], vals[ok, j])
                    np.add.at(state_n[var][:, j], idx[ok], 1)
    flux = {v: np.where(flux_n[v] == 24, flux_sum[v], np.nan) for v in NAMES}
    state = {v: np.where(state_n[v] == 24, state_sum[v] / 24.0, np.nan) for v in state_sum}
    state["TSOI"] -= 273.15
    return flux, state, {v: int(np.sum(flux_n[v] == 24)) for v in NAMES}


def read_predictors():
    out = {v: np.full((NDAY, NLEV), np.nan) for v in XINFO if v not in ("H2OSOI", "TSOI")}
    seen = np.zeros((NDAY, NLEV), dtype=bool)
    with PRED.open(newline="") as fh:
        for row in csv.DictReader(fh):
            y, m, d = map(int, row["Date"].split("-"))
            if y not in YEARS:
                continue
            i = (y - 2019) * 365 + cftime.DatetimeNoLeap(y, m, d).dayofyr - 1
            j = int(row["soil_layer"]) - 1
            if j >= NLEV:
                continue
            if seen[i, j]:
                raise ValueError(f"duplicate EFC feature {row['Date']} layer {j+1}")
            seen[i, j] = True
            for v in out:
                out[v][i, j] = float(row[v])
    if not seen.all():
        raise ValueError(f"EFC features missing {int((~seen).sum())} day-layers")
    return out


def read_obs():
    with Dataset(OBS) as nc:
        days = clean(nc.variables["day"][:]).astype(int)
        if not np.array_equal(days, np.arange(2555)):
            raise ValueError("unexpected observation day index")
        return {v: clean(nc.variables[f"{v}_daily_obs"][365:2555]) for v in ("SR", "GPP")}


def thickness(z):
    dz = np.empty_like(z)
    dz[0] = 0.5 * (z[0] + z[1])
    dz[1:-1] = 0.5 * (z[2:] - z[:-2])
    dz[-1] = z[-1] - z[-2]
    edge = np.r_[0.0, (z[:-1] + z[1:]) / 2.0, z[-1] + dz[-1] / 2.0]
    return dz, edge


def read_annual(run, case):
    stocks = {"C": np.full(6, np.nan), "N": np.full(6, np.nan)}
    layer_hr = np.full((6, NLEV), np.nan)
    for file in sorted(Path(run).glob(f"{case}.elm.h0.*.nc")):
        with Dataset(file) as nc:
            begin, end, _ = hist._decode_bounds(nc)
            z = clean(nc.variables["levgrnd"][:])
            dz, edge = thickness(z)
            weight = np.maximum(0.0, np.minimum(edge[1:NLEV+1], 2.0) - edge[:NLEV])
            for k, (b, e) in enumerate(zip(begin, end)):
                if b.year not in YEARS or b.month != 1 or b.day != 1 or e.year != b.year + 1:
                    continue
                yi = b.year - 2019
                for kind, suffix in (("C", "C"), ("N", "N")):
                    pool = sum(clean(nc.variables[f"SOIL{p}{suffix}_vr"][k, :NLEV, 0]) for p in range(1, 5))
                    stocks[kind][yi] = np.sum(pool * weight)
                    full = np.sum(pool * dz[:NLEV])
                    recorded = float(clean(nc.variables[f"TOTSOM{suffix}"][k, 0]))
                    if abs(full - recorded) / max(abs(recorded), 1.0) > 0.05:
                        raise ValueError(f"{case} {b.year} {kind}: full-stock reconstruction failed")
                layer_hr[yi] = clean(nc.variables["HR_vr"][k, :NLEV, 0]) * dz[:NLEV] * 86400.0
    if not all(np.isfinite(x).all() for x in (*stocks.values(), layer_hr)):
        raise ValueError(f"incomplete annual values for {case}")
    return stocks, layer_hr


def bins(x):
    x = x[np.isfinite(x)]
    span = np.max(x) - np.min(x)
    iqr = np.percentile(x, 75) - np.percentile(x, 25)
    if iqr > 0:
        width = 2 * iqr / np.cbrt(len(x))
        n = int(np.clip(np.ceil(span / width), 5, 10))
    else:
        n = 5
    edges = np.linspace(np.min(x), np.max(x), n + 1)
    if edges[0] == edges[-1]:
        raise ValueError("constant x")
    centers = 0.5 * (edges[:-1] + edges[1:])
    return edges, centers


def summary(x, y, edges, min_n=8):
    ix = np.searchsorted(edges, x, side="right") - 1
    ix[x == edges[-1]] = len(edges) - 2
    q = np.full((3, len(edges)-1), np.nan)
    counts = np.zeros(len(edges)-1, dtype=int)
    for b in range(len(edges)-1):
        vals = y[(ix == b) & np.isfinite(x) & np.isfinite(y)]
        counts[b] = len(vals)
        if len(vals) >= min_n:
            q[:, b] = np.percentile(vals, (25, 50, 75))
    return q, counts


def save(fig, out, name):
    fig.savefig(out / f"{name}.png", dpi=145)
    fig.savefig(out / f"{name}.pdf")
    plt.close(fig)


def plot_curves(fluxes, states, predictors, observed, selected, labels, out, metadata):
    for var in NAMES:
        available = tuple(c for c in selected if var != "SOIL3_HR" or c != 1)
        for xname in XINFO:
            xdata = [s[xname] if xname in s else predictors[xname] for s in states]
            obs_x = (np.mean(np.stack([xdata[c] for c in selected]), axis=0)
                     if xname in ("H2OSOI", "TSOI") else predictors[xname])
            for mode in (("full", "observed") if var in observed else ("full",)):
                for group, layers in (("shallow", range(0,5)), ("deep", range(5,10))):
                    fig, axes = plt.subplots(5, 1, figsize=(9, 13), sharex=False, constrained_layout=True)
                    for ax, j in zip(axes, layers):
                        pooled = np.concatenate([xdata[c][:, j] for c in available])
                        finite = pooled[np.isfinite(pooled)]
                        if not len(finite) or np.min(finite) == np.max(finite):
                            ax.set_visible(False)
                            continue
                        edges, center = bins(finite)
                        shift = (edges[1]-edges[0]) * 0.11
                        for pos, c in enumerate(available):
                            x = xdata[c][:, j]
                            y = fluxes[c][var]
                            if mode == "observed":
                                mask = np.isfinite(observed[var])
                                y = np.where(mask, y, np.nan)
                            q, cnt = summary(x, y, edges)
                            good = np.isfinite(q[1])
                            ax.errorbar(center[good] + (pos-(len(available)-1)/2)*shift, q[1,good],
                                        yerr=np.vstack((q[1,good]-q[0,good], q[2,good]-q[1,good])),
                                        fmt="o-", ms=3.5, lw=1, capsize=2, color=COLORS[c], label=labels[c])
                            metadata[f"{var}/{xname}/{mode}/L{j+1}/{labels[c]}"] = cnt.tolist()
                        if mode == "observed":
                            oq, ocnt = summary(obs_x[:, j], observed[var], edges)
                            good = np.isfinite(oq[1])
                            ax.errorbar(center[good], oq[1,good],
                                        yerr=np.vstack((oq[1,good]-oq[0,good], oq[2,good]-oq[1,good])),
                                        fmt="s--", ms=3, lw=1, capsize=2,
                                        color="#c62828", label="Observed")
                            metadata[f"{var}/{xname}/{mode}/L{j+1}/Observed"] = ocnt.tolist()
                        ax.set_ylabel(f"L{j+1}\ng C m⁻² d⁻¹")
                        ax.grid(alpha=0.2)
                        ax.legend(fontsize=6, ncol=3, loc="best")
                    axes[-1].set_xlabel(f"{XINFO[xname][0]} ({XINFO[xname][1]})")
                    comparison = "Three cases" if len(selected) == 3 else "Control vs EFC_lignin"
                    period = "observed days" if mode == "observed" else "all common days"
                    if var == "SOIL3_HR" and len(selected) == 3:
                        period += "; L3 unavailable"
                    if mode == "observed":
                        obs_note = (f"obs x: mean of {len(selected)} model states"
                                    if xname in ("H2OSOI", "TSOI")
                                    else "obs x: shared EFC predictor")
                    else:
                        obs_note = "shared bins"
                    fig.suptitle(f"ABBY {var} vs {XINFO[xname][0]}\n"
                                 f"{comparison} · {group} layers · {period}\n"
                                 f"Median [25th, 75th] · {obs_note}", fontsize=10.5)
                    save(fig, out, f"{var}_{xname}_{mode}_{group}")


def plot_annual(layer_hr, states, selected, labels, out):
    for xname in ("H2OSOI", "TSOI"):
        for group, layers in (("shallow", range(0,5)), ("deep", range(5,10))):
            fig, axes = plt.subplots(5, 1, figsize=(9, 12), constrained_layout=True)
            for ax, j in zip(axes, layers):
                for c in selected:
                    x = np.array([np.nanmean(states[c][xname][365*y:365*(y+1), j]) for y in range(6)])
                    y = layer_hr[c][:, j]
                    ax.plot(x, y, "o", color=COLORS[c], label=labels[c])
                    for xx, yy, year in zip(x, y, YEARS):
                        ax.annotate(str(year)[2:], (xx, yy), fontsize=6, xytext=(3,3), textcoords="offset points")
                ax.set_ylabel(f"L{j+1}\ng C m⁻² d⁻¹")
                ax.grid(alpha=0.2)
                ax.legend(fontsize=7, ncol=3)
            axes[-1].set_xlabel(f"Annual mean {XINFO[xname][0]} ({XINFO[xname][1]})")
            comparison = "three cases" if len(selected) == 3 else "Control vs EFC_lignin"
            fig.suptitle(f"ABBY {comparison}: layer total HR vs {XINFO[xname][0]} — {group}\n"
                         "Six annual means per case; labels are year suffixes", fontsize=11)
            save(fig, out, f"HR_vr_annual_{xname}_{group}")


def plot_stocks(stocks, selected, labels, out):
    obs = json.loads(SOIL_OBS.read_text())
    fig, axes = plt.subplots(2, 2, figsize=(13, 7), sharex="col", constrained_layout=True)
    for row, (kind, unit, key) in enumerate(zip(("C", "N"), ("g C m⁻²", "g N m⁻²"),
                                                ("TOTSOMC_gC_m2", "TOTSOMN_gN_m2"))):
        for col, ax in enumerate(axes[row]):
            for c in selected:
                ax.plot(YEARS, stocks[c][kind], "o-", label=labels[c], color=COLORS[c])
            if col == 0:
                ax.axhline(obs[key], ls="--", color="#c62828", lw=1.4, label="NEON observed")
            ax.set_title("Absolute comparison" if col == 0 else "Model range close-up")
            ax.set_ylabel(f"Soil {kind}, 0–2 m ({unit})")
            ax.grid(alpha=0.2)
            ax.legend(fontsize=8, ncol=4)
    for ax in axes[-1]:
        ax.set_xlabel("Averaging year (annual h0)")
    comparison = "three cases" if len(selected) == 3 else "Control vs EFC_lignin"
    fig.suptitle(f"ABBY {comparison}: depth-matched soil stocks; soil1–4 pools with partial-layer integration")
    save(fig, out, "soil_CN_2m_annual")


def main():
    fluxes, states, stocks, layer_hr = [], [], [], []
    coverage = {}
    for c, (label, run, case, _) in enumerate(CASES_3):
        flux, state, cover = read_daily(run, case)
        stock, hr = read_annual(run, case)
        fluxes.append(flux); states.append(state); stocks.append(stock); layer_hr.append(hr)
        coverage[label] = cover
        print(label, cover, flush=True)
    predictors = read_predictors()
    observed = read_obs()
    skill = {}
    for var, obs in observed.items():
        skill[var] = {}
        for c, label in enumerate(LABELS):
            model = fluxes[c][var]
            ok = np.isfinite(obs) & np.isfinite(model)
            err = model[ok] - obs[ok]
            skill[var][label] = {
                "n_days": int(np.sum(ok)),
                "bias_gC_m2_day": float(np.mean(err)),
                "mae_gC_m2_day": float(np.mean(np.abs(err))),
                "rmse_gC_m2_day": float(np.sqrt(np.mean(err**2))),
            }
    for folder, selected, labels in SETS:
        out = OUT / folder
        out.mkdir(parents=True, exist_ok=True)
        meta = {
            "case_daily_coverage": {labels[c]: coverage[CASES_3[c][0]] for c in selected},
            "observation_skill": {v: {labels[c]: skill[v][LABELS[c]] for c in selected} for v in observed},
            "observation_x": ("mean of " + ", ".join(labels[c] for c in selected)
                              + " model states for H2OSOI/TSOI; shared original-control EFC predictor for other x variables"),
            "source_notes": "Daily h1 integrals; observed days from release_0002; EFC rolling annual features from original control attempt3.",
            "bin_counts": {},
        }
        plot_curves(fluxes, states, predictors, observed, selected, labels, out, meta["bin_counts"])
        plot_annual(layer_hr, states, selected, labels, out)
        plot_stocks(stocks, selected, labels, out)
        (out / "provenance.json").write_text(json.dumps(meta, indent=2) + "\n")
        print("Figures saved to", out, flush=True)


if __name__ == "__main__":
    main()
