#!/usr/bin/env python3
"""Phase 05b diagnostic figures from existing ABBY EFC-ON / EFC-OFF history.

Reads the completed Phase 05 / 04C / 04D outputs. Does not modify model runs.
Noleap calendar throughout; no Gregorian resampling.
"""
from __future__ import annotations
import argparse, csv, json, os, sys
import numpy as np, cftime
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.lines import Line2D

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L

CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
START = (2019, 1, 1); STOP = (2025, 1, 1)
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
NLEV = 10; NDAY = 2190
ORIGIN = cftime.datetime(2019, 1, 1, 0, 0, 0, calendar="noleap")
MD = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

ON_C  = "#b2182b"
OFF_C = "#2166ac"
EFC_C = "#222222"
TWON_C = "#fdae6b"
ZERO_C = "#666666"
CMAP = "RdBu_r"

LAYER = ["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR","TSOI","H2OSOI"]
COL   = ["LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TOTLITC","GPP","NEE","ER"]
WANT  = LAYER + COL
STOCK = ["LITR3C","TOTLITC","TOTSOMC","TOTSOMN"]
FLUX  = ["GPP","ER","HR","LITR3_HR","NEE"]
FLUX_LAB = {"GPP":"GPP","ER":"ER","HR":"HR","LITR3_HR":"LITR3_HR","NEE":"NEE"}
STOCK_LAB = {"LITR3C":"LITR3C (g C m$^{-2}$)",
             "TOTLITC":"TOTLITC (g C m$^{-2}$)",
             "TOTSOMC":"TOTSOMC (g C m$^{-2}$)",
             "TOTSOMN":"TOTSOMN (g N m$^{-2}$)"}


def ymd_index(y, m, d):
    return (y - 2019) * 365 + sum(MD[:m]) + d - 1


def xday(t):
    return (t - ORIGIN).total_seconds() / 86400.0


def year_ticks():
    xs = [ymd_index(y, 1, 1) for y in range(2019, 2026)]
    return xs, [str(y) for y in range(2019, 2026)]


def layer_labels(zsoi):
    return [f"{j+1}  ({100*zsoi[j]:.1f} cm)" for j in range(NLEV)]


def save_both(fig, outdir, name):
    png = os.path.join(outdir, name + ".png")
    pdf = os.path.join(outdir, name + ".pdf")
    fig.savefig(png, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    return png, pdf


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


def style():
    mpl.rcParams.update({
        "figure.dpi": 120, "savefig.dpi": 200,
        "font.size": 8.5, "axes.titlesize": 10, "axes.labelsize": 9,
        "legend.fontsize": 7.5, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "axes.grid": False,
        "axes.spines.top": False, "axes.spines.right": False,
    })


def load_all(on, off, forcing, issues):
    on_s = L.load_stream(*on, "h1", WANT, issues, "ON")
    off_s = L.load_stream(*off, "h1", WANT, issues, "OFF")
    on_phys, on_init, _ = L.physical_records(on_s, start_ymd=START)
    off_phys, off_init, _ = L.physical_records(off_s, start_ymd=START)
    fkey, efc = L.load_forcing(forcing)
    zsoi = np.asarray(on_s["zsoi"][:NLEV], float)
    return on_phys, off_phys, on_init, off_init, fkey, efc, zsoi


def aggregate(on_phys, off_phys, fkey, efc, zsoi):
    """Noleap daily/monthly aggregations from hourly records. T×W formed per hour."""
    tw_on = np.zeros((NDAY, NLEV)); tw_off = np.zeros((NDAY, NLEV)); nhr = np.zeros(NDAY)
    k3_on = np.zeros((NDAY, NLEV)); k3_off = np.zeros((NDAY, NLEV))
    k1d = np.zeros((NDAY, NLEV)); k2d = np.zeros((NDAY, NLEV))
    d_tsoi = np.zeros((NDAY, NLEV)); d_h2o = np.zeros((NDAY, NLEV))
    d_ts = np.zeros((NDAY, NLEV)); d_ws = np.zeros((NDAY, NLEV)); d_os = np.zeros((NDAY, NLEV))
    maxabs_tsoi = np.zeros(NDAY); maxabs_h2o = np.zeros(NDAY); maxabs_os = np.zeros(NDAY)
    # monthly stocks: key (year, month) -> lists
    mon = {v: {} for v in STOCK}

    for k, rec in on_phys.items():
        if k not in off_phys:
            continue
        b = rec["begin"]
        di = ymd_index(b.year, b.month, b.day)
        if di < 0 or di >= NDAY:
            continue
        onv, offv = rec["vars"], off_phys[k]["vars"]
        tw_on[di]  += onv["T_SCALAR"] * onv["W_SCALAR"]
        tw_off[di] += offv["T_SCALAR"] * offv["W_SCALAR"]
        k3_on[di]  += onv["K_LITR3"]; k3_off[di] += offv["K_LITR3"]
        k1d[di]    += onv["K_LITR1"] - offv["K_LITR1"]
        k2d[di]    += onv["K_LITR2"] - offv["K_LITR2"]
        dt = onv["TSOI"] - offv["TSOI"]; dh = onv["H2OSOI"] - offv["H2OSOI"]
        d_tsoi[di] += dt; d_h2o[di] += dh
        d_ts[di]   += onv["T_SCALAR"] - offv["T_SCALAR"]
        d_ws[di]   += onv["W_SCALAR"] - offv["W_SCALAR"]
        dos = onv["O_SCALAR"] - offv["O_SCALAR"]
        d_os[di]   += dos
        nhr[di] += 1
        maxabs_tsoi[di] = max(maxabs_tsoi[di], float(np.max(np.abs(dt))))
        maxabs_h2o[di]  = max(maxabs_h2o[di],  float(np.max(np.abs(dh))))
        maxabs_os[di]   = max(maxabs_os[di],   float(np.max(np.abs(dos))))
        mk = (b.year, b.month)
        for v in STOCK:
            mon[v].setdefault(mk, {"on": [], "off": []})
            mon[v][mk]["on"].append(onv[v]); mon[v][mk]["off"].append(offv[v])

    nhr = np.maximum(nhr, 1.0)[:, None]
    daily = {
        "tw_on": tw_on / nhr, "tw_off": tw_off / nhr,
        "k3_on": k3_on / nhr, "k3_off": k3_off / nhr,
        "k1d": k1d / nhr, "k2d": k2d / nhr,
        "d_tsoi": d_tsoi / nhr, "d_h2o": d_h2o / nhr,
        "d_ts": d_ts / nhr, "d_ws": d_ws / nhr, "d_os": d_os / nhr,
        "maxabs_tsoi": maxabs_tsoi, "maxabs_h2o": maxabs_h2o, "maxabs_os": maxabs_os,
        "nhr": nhr[:, 0],
    }
    # EFC daily (already daily); map forcing dates onto 0..2189
    efc_daily = np.full((NDAY, NLEV), np.nan)
    for (y, m, d), i in fkey.items():
        di = ymd_index(y, m, d)
        if 0 <= di < NDAY:
            efc_daily[di] = efc[i]
    daily["efc"] = efc_daily

    monthly = {}
    for v in STOCK:
        xs, onm, offm = [], [], []
        for (y, m) in sorted(mon[v]):
            # mid-month as day index of the 15th
            xs.append(ymd_index(y, m, 15) + 0.5)
            onm.append(float(np.mean(mon[v][(y, m)]["on"])))
            offm.append(float(np.mean(mon[v][(y, m)]["off"])))
        monthly[v] = {"x": np.array(xs), "on": np.array(onm), "off": np.array(offm)}
    return daily, monthly


def fig1_efc_vs_tw(daily, zsoi, outdir):
    labs = layer_labels(zsoi)
    x = np.arange(NDAY, dtype=float)
    xt, xl = year_ticks()
    fig, axes = plt.subplots(NLEV, 1, figsize=(9.2, 12.2), sharex=True,
                             gridspec_kw={"hspace": 0.08})
    for j, ax in enumerate(axes):
        ax.plot(x, daily["efc"][:, j], color=EFC_C, lw=0.9, label="EFC lignin scalar")
        ax.plot(x, daily["tw_off"][:, j], color=OFF_C, lw=0.8, label="OFF daily-mean T×W")
        ax.plot(x, daily["tw_on"][:, j], color=TWON_C, lw=0.7, ls="--",
                label="ON daily-mean T×W")
        ax.set_ylim(-0.02, 1.05)
        ax.set_ylabel(labs[j], rotation=0, ha="right", va="center", labelpad=42)
        ax.set_xlim(0, NDAY)
        if j == 0:
            ax.legend(loc="upper right", ncol=3, frameon=False)
            ax.set_title("Prescribed EFC lignin scalar vs native T_SCALAR × W_SCALAR "
                         "(Option A values, not renormalized; ON T×W dashed, nearly overlays OFF)")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    fig.text(0.01, 0.5, "Active layer (node depth)", va="center", rotation=90)
    return save_both(fig, outdir, "fig01_efc_vs_tw")


def fig2_klitr3(daily, zsoi, outdir):
    labs = layer_labels(zsoi)
    x = np.arange(NDAY, dtype=float)
    xt, xl = year_ticks()
    fig, axes = plt.subplots(NLEV, 2, figsize=(10.5, 12.2), sharex=True,
                             gridspec_kw={"hspace": 0.10, "wspace": 0.28,
                                          "width_ratios": [1.25, 1]})
    for j in range(NLEV):
        ax, ad = axes[j, 0], axes[j, 1]
        ax.plot(x, daily["k3_off"][:, j], color=OFF_C, lw=0.7, label="OFF")
        ax.plot(x, daily["k3_on"][:, j], color=ON_C, lw=0.7, label="ON")
        ad.plot(x, daily["k3_on"][:, j] - daily["k3_off"][:, j], color="#542788", lw=0.7)
        ad.axhline(0, color=ZERO_C, lw=0.5)
        ax.set_ylabel(labs[j], rotation=0, ha="right", va="center", labelpad=42)
        ax.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        ad.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        ax.set_xlim(0, NDAY); ad.set_xlim(0, NDAY)
        if j == 0:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ax.set_title(r"$K_{\mathrm{LITR3}}$ (s$^{-1}$)")
            ad.set_title(r"$\Delta K_{\mathrm{LITR3}}$ (ON−OFF)")
    for ax in axes[-1]:
        ax.set_xticks(xt); ax.set_xticklabels(xl)
    fig.suptitle("Lignin decomposition rate (includes depth and oxygen; "
                 "EFC replaces T×W only)", y=0.995, fontsize=10)
    axes[-1, 0].set_xlabel("Year (noleap)"); axes[-1, 1].set_xlabel("Year (noleap)")
    return save_both(fig, outdir, "fig02_klitr3_rate")


def fig2b_klitr12(daily, zsoi, outdir):
    x = np.arange(NDAY, dtype=float) + 0.5
    xt, xl = year_ticks()
    fig, axes = plt.subplots(2, 1, figsize=(9.2, 5.8), sharex=True)
    for ax, arr, title in (
        (axes[0], daily["k1d"], r"$\Delta K_{\mathrm{LITR1}}$ (s$^{-1}$; native T×W retained)"),
        (axes[1], daily["k2d"], r"$\Delta K_{\mathrm{LITR2}}$ (s$^{-1}$; native T×W retained)"),
    ):
        vmax = np.nanpercentile(np.abs(arr), 99.5) or 1e-16
        im = ax.pcolormesh(np.arange(NDAY + 1), np.arange(NLEV + 1) - 0.5, arr.T,
                           cmap=CMAP, vmin=-vmax, vmax=vmax, shading="flat")
        ax.set_yticks(range(NLEV))
        ax.set_yticklabels([f"{j+1}" for j in range(NLEV)])
        ax.invert_yaxis()
        ax.set_ylabel("Layer")
        ax.set_title(title)
        fig.colorbar(im, ax=ax, pad=0.01, fraction=0.04)
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    fig.suptitle("Non-lignin rate differences arise from T/W/O feedback, not from a "
                 "changed formula", y=1.01, fontsize=9)
    return save_both(fig, outdir, "fig02b_klitr12_feedback")


def fig3_fluxes(summary, outdir):
    fr = summary["annual_flux_response"]
    years = YEARS
    x = np.arange(len(years))
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 6.4),
                             gridspec_kw={"height_ratios": [1.35, 1], "hspace": 0.32})
    ax = axes[0]
    width = 0.15
    colors = {"GPP": "#1b9e77", "ER": "#d95f02", "HR": "#7570b3",
              "LITR3_HR": "#e7298a", "NEE": "#000000"}
    for i, v in enumerate(FLUX):
        vals = [fr[v][str(y)]["diff_gC_m2"] if str(y) in fr[v] else fr[v][y]["diff_gC_m2"]
                for y in years]
        # json keys may be ints dumped as strings
        if str(years[0]) in fr[v]:
            vals = [fr[v][str(y)]["diff_gC_m2"] for y in years]
        else:
            vals = [fr[v][y]["diff_gC_m2"] for y in years]
        ax.bar(x + (i - 2) * width, vals, width=width, color=colors[v],
               label=FLUX_LAB[v], edgecolor="none")
    ax.axhline(0, color=ZERO_C, lw=0.7)
    ax.set_xticks(x); ax.set_xticklabels([str(y) for y in years])
    ax.set_ylabel(r"Annual $\Delta$ (g C m$^{-2}$)")
    ax.set_title("Annual signed flux difference (ON−OFF); duration-integrated")
    ax.legend(loc="upper right", ncol=5, frameon=False)
    ax.text(0.01, 0.98,
            "ELM NEE: negative = net C uptake.\n"
            "LITR3_HR is a component of HR; not stacked with HR.",
            transform=ax.transAxes, va="top", ha="left", fontsize=7.5)

    ax = axes[1]
    for v in FLUX:
        if str(years[0]) in fr[v]:
            vals = [fr[v][str(y)]["diff_gC_m2"] for y in years]
            cum0 = fr[v]["cumulative_diff_gC_m2"]
        else:
            vals = [fr[v][y]["diff_gC_m2"] for y in years]
            cum0 = fr[v]["cumulative_diff_gC_m2"]
        cum = np.cumsum(vals)
        ax.plot(years, cum, marker="o", ms=4, color=colors[v], lw=1.4, label=FLUX_LAB[v])
    ax.axhline(0, color=ZERO_C, lw=0.7)
    ax.set_ylabel(r"Cumulative $\Delta$ (g C m$^{-2}$)")
    ax.set_xlabel("Year (noleap)")
    ax.set_xticks(years)
    ax.legend(loc="best", ncol=5, frameon=False)
    ax.set_title("Cumulative ON−OFF (end of each year)")
    return save_both(fig, outdir, "fig03_carbon_fluxes")


def _flux_get(fr, v, y):
    block = fr[v]
    if str(y) in block: return block[str(y)]
    if y in block: return block[y]
    return block[str(y)]


def fig4_stocks(summary, monthly, outdir):
    am = summary["annual_mean_stocks"]["on_minus_off_by_year"]
    ep = summary["endpoint_stocks"]["on_minus_off_h1_last_hour"]
    fig, axes = plt.subplots(4, 2, figsize=(9.8, 10.2), sharex=True,
                             gridspec_kw={"hspace": 0.28, "wspace": 0.28})
    xt, xl = year_ticks()
    unit_delta = {"LITR3C": r"g C m$^{-2}$", "TOTLITC": r"g C m$^{-2}$",
                  "TOTSOMC": r"g C m$^{-2}$", "TOTSOMN": r"g N m$^{-2}$"}
    for i, v in enumerate(STOCK):
        ax, ad = axes[i, 0], axes[i, 1]
        m = monthly[v]
        ax.plot(m["x"], m["off"], color=OFF_C, lw=1.0, label="OFF")
        ax.plot(m["x"], m["on"],  color=ON_C,  lw=1.0, label="ON")
        ax.set_ylabel(STOCK_LAB[v])
        ax.set_xlim(0, NDAY)
        ad.plot(m["x"], m["on"] - m["off"], color="#542788", lw=1.0,
                label="monthly-mean Δ")
        ys = sorted(int(y) for y in am)
        xann, dlt = [], []
        for y in ys:
            row = am[str(y)] if str(y) in am else am[y]
            xann.append(ymd_index(y, 1, 1) + 182)
            dlt.append(row[v])
        ad.plot(xann, dlt, color="#762a83", ls="none", marker="o", ms=5,
                label="annual-mean Δ (h0)")
        xep, yep = [], []
        for date, row in ep.items():
            y, mth, d = (int(p) for p in date.split("-"))
            xep.append(ymd_index(y, mth, d) if y < 2025 else NDAY)
            yep.append(row[v])
        ad.plot(xep, yep, color="#e6550d", ls="none", marker="s", ms=5,
                label="endpoint Δ (h1 last hour)")
        ad.axhline(0, color=ZERO_C, lw=0.6)
        ad.set_ylabel(r"$\Delta$ (" + unit_delta[v] + ")")
        ad.set_xlim(0, NDAY)
        if i == 0:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ad.legend(loc="upper right", frameon=False, fontsize=7)
            ax.set_title("Monthly mean stock")
            ad.set_title("Signed difference (ON−OFF)")
    for ax in axes[-1]:
        ax.set_xticks(xt); ax.set_xticklabels(xl)
        ax.set_xlabel("Year (noleap)")
    fig.suptitle("Stocks: monthly means (left) vs annual means (circles) and "
                 "true endpoints (squares, right). An averaging period is not a state at a time.",
                 fontsize=9, y=0.995)
    return save_both(fig, outdir, "fig04_stocks")


def _heatmap(ax, arr, title, units, xt, xl, annotate_days=None, vmax=None):
    mag = np.abs(arr)
    p99 = float(np.nanpercentile(mag, 99)) if mag.size else 0.0
    mx = float(np.nanmax(mag)) if mag.size else 0.0
    if vmax is None:
        vmax = p99 if p99 > 1e-12 else max(mx, 1e-12)
    im = ax.pcolormesh(np.arange(NDAY + 1), np.arange(NLEV + 1) - 0.5, arr.T,
                       cmap=CMAP, vmin=-vmax, vmax=vmax, shading="flat")
    ax.set_yticks(range(NLEV))
    ax.set_yticklabels([str(j + 1) for j in range(NLEV)])
    ax.invert_yaxis()
    ax.set_ylabel("Layer")
    extra = ""
    if mx > 1.5 * vmax and vmax > 0:
        extra = f"; max daily mean {mx:.3g} exceeds color scale"
    ax.set_title(f"{title}  (daily mean; color ±{vmax:.3g} {units}{extra})")
    ax.set_xticks(xt); ax.set_xticklabels(xl if ax.get_subplotspec().is_last_row() else [])
    if annotate_days:
        for di, lab in annotate_days:
            ax.axvline(di + 0.5, color="k", lw=0.7, ls="--", alpha=0.7)
            ax.text(di + 4, 0.2, lab, fontsize=7, color="k")
    return im


def fig5_hydro(daily, events, outdir):
    xt, xl = year_ticks()
    tsoi_day = ymd_index(2022, 11, 6)
    h2o_day  = ymd_index(2022, 1, 7)
    fig = plt.figure(figsize=(10.0, 13.6))
    gs = fig.add_gridspec(8, 1, height_ratios=[0.42, 1.2, 0.42, 1.2, 1.0, 1.0, 0.42, 1.0],
                          hspace=0.58)
    # daily-max |hourly Δ| strips so the heatmap scale cannot hide extrema
    ax = fig.add_subplot(gs[0])
    ax.plot(np.arange(NDAY), daily["maxabs_tsoi"], color=ON_C, lw=0.7)
    ax.axvline(tsoi_day, color="k", lw=0.8, ls="--")
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$TSOI| (K)")
    ax.set_title("Hourly extrema by day (not daily means)")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax.annotate(f"6 Nov 2022  {daily['maxabs_tsoi'][tsoi_day]:.2f} K",
                xy=(tsoi_day, daily["maxabs_tsoi"][tsoi_day]),
                xytext=(tsoi_day + 80, daily["maxabs_tsoi"][tsoi_day] * 0.7),
                fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))

    ax = fig.add_subplot(gs[1])
    im = _heatmap(ax, daily["d_tsoi"], r"$\Delta$TSOI", "K", xt, xl,
                  annotate_days=[(tsoi_day, "TSOI max")])
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03, label="K")

    ax = fig.add_subplot(gs[2])
    ax.plot(np.arange(NDAY), daily["maxabs_h2o"], color=OFF_C, lw=0.7)
    ax.axvline(h2o_day, color="k", lw=0.8, ls="--")
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$H2OSOI|")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax.annotate(f"7 Jan 2022  {daily['maxabs_h2o'][h2o_day]:.3f} m$^3$ m$^{{-3}}$",
                xy=(h2o_day, daily["maxabs_h2o"][h2o_day]),
                xytext=(h2o_day + 90, daily["maxabs_h2o"][h2o_day] * 0.65),
                fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))

    ax = fig.add_subplot(gs[3])
    im = _heatmap(ax, daily["d_h2o"], r"$\Delta$H2OSOI", r"m$^3$ m$^{-3}$", xt, xl,
                  annotate_days=[(h2o_day, "H2OSOI max")])
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03, label=r"m$^3$ m$^{-3}$")

    ax = fig.add_subplot(gs[4])
    im = _heatmap(ax, daily["d_ts"], r"$\Delta$T_SCALAR", "1", xt, xl)
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    ax = fig.add_subplot(gs[5])
    im = _heatmap(ax, daily["d_ws"], r"$\Delta$W_SCALAR", "1", xt, xl)
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)

    ax = fig.add_subplot(gs[6])
    ax.plot(np.arange(NDAY), daily["maxabs_os"], color="#238b45", lw=0.7)
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$O|")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax.set_title("Hourly |ΔO_SCALAR| by day (anoxia-threshold crossings are sub-daily)")

    ax = fig.add_subplot(gs[7])
    omax = float(np.nanmax(np.abs(daily["d_os"]))) if daily["d_os"].size else 1e-12
    im = _heatmap(ax, daily["d_os"], r"$\Delta$O_SCALAR", "1", xt, xl,
                  vmax=max(omax, 1e-6))
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    ax.set_xlabel("Year (noleap)")
    fig.suptitle("Hydrothermal and scalar feedback, daily means (noleap). "
                 "Unweighted across layers ≠ vertically integrated soil quantity. "
                 "Hourly TSOI/H2OSOI extrema in Fig. 06.",
                 fontsize=9, y=0.995)
    return save_both(fig, outdir, "fig05_hydro_heatmaps")


def fig5b_stats(summary, zsoi, outdir):
    hy = summary["hydrothermal_oxygen"]
    labs = layer_labels(zsoi)
    fig, axes = plt.subplots(2, 2, figsize=(9.8, 6.8),
                             gridspec_kw={"wspace": 0.38, "hspace": 0.38})
    years = YEARS
    # TSOI per-layer mean_abs (MAD) by year
    def layer_metric(var, metric):
        A = np.zeros((NLEV, len(years)))
        for iy, y in enumerate(years):
            pl = hy[var][str(y)]["per_layer"] if str(y) in hy[var] else hy[var][y]["per_layer"]
            for j, row in enumerate(pl):
                A[j, iy] = row[metric]
        return A
    for ax, var, metric, title, unit in (
        (axes[0, 0], "TSOI", "mean_abs", r"TSOI mean |Δ| (MAD)", "K"),
        (axes[0, 1], "TSOI", "p95_abs", r"TSOI 95th percentile |Δ|", "K"),
        (axes[1, 0], "H2OSOI", "mean_abs", r"H2OSOI mean |Δ| (MAD)", r"m$^3$ m$^{-3}$"),
        (axes[1, 1], "H2OSOI", "p95_abs", r"H2OSOI 95th percentile |Δ|", r"m$^3$ m$^{-3}$"),
    ):
        A = layer_metric(var, metric)
        im = ax.pcolormesh(np.arange(len(years) + 1), np.arange(NLEV + 1) - 0.5, A,
                           cmap="YlOrRd")
        ax.set_yticks(range(NLEV)); ax.set_yticklabels([str(j+1) for j in range(NLEV)])
        ax.invert_yaxis()
        ax.set_xticks(np.arange(len(years)) + 0.5); ax.set_xticklabels([str(y) for y in years])
        ax.set_title(f"{title}  ({unit})")
        if ax in (axes[0, 0], axes[1, 0]):
            ax.set_ylabel("Layer")
        fig.colorbar(im, ax=ax, pad=0.02, fraction=0.046)
    fig.suptitle("Per-layer magnitude statistics. MAD is not |signed mean|. "
                 "These are unweighted layer diagnostics, not column integrals.",
                 fontsize=9, y=1.01)
    return save_both(fig, outdir, "fig05b_hydro_layer_stats")


def _parse_ts(s):
    y, rest = s.split("-", 1)
    # "2022-11-06 22:00:00"
    date, time = s.split(" ")
    Y, M, D = (int(x) for x in date.split("-"))
    h, mi, se = (int(x) for x in time.split(":"))
    return cftime.datetime(Y, M, D, h, mi, se, calendar="noleap")


def fig6_event(on_phys, off_phys, zsoi, event, title, fname, outdir, pad_hours=36):
    peak = _parse_ts(event["begin"])
    lo = peak - __import__("datetime").timedelta(hours=pad_hours)
    hi = peak + __import__("datetime").timedelta(hours=pad_hours)
    j = event["layer"]
    depth_cm = 100.0 * event["depth_m"]
    vars_ = ["TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR", "K_LITR3"]
    units = {"TSOI": "K", "H2OSOI": r"m$^3$ m$^{-3}$", "T_SCALAR": "1",
             "W_SCALAR": "1", "O_SCALAR": "1", "K_LITR3": r"s$^{-1}$"}
    begins = []
    series = {v: {"on": [], "off": []} for v in vars_}
    for k, rec in sorted(on_phys.items(), key=lambda kv: kv[0][0]):
        if k not in off_phys:
            continue
        b = rec["begin"]
        if b < lo or b > hi:
            continue
        begins.append(b)
        for v in vars_:
            series[v]["on"].append(float(np.atleast_1d(rec["vars"][v])[j]))
            series[v]["off"].append(float(np.atleast_1d(off_phys[k]["vars"][v])[j]))
    x = np.arange(len(begins), dtype=float)
    fig, axes = plt.subplots(len(vars_), 1, figsize=(8.8, 10.4), sharex=True,
                             gridspec_kw={"hspace": 0.14})
    # map peak / duration onto the local hour index
    def idx_of(ts):
        for i, b in enumerate(begins):
            if ikey_eq(b, ts):
                return i
        # nearest
        dmin, ib = None, 0
        for i, b in enumerate(begins):
            dd = abs((b - ts).total_seconds())
            if dmin is None or dd < dmin:
                dmin, ib = dd, i
        return ib
    t0 = idx_of(peak)
    dur_lo = idx_of(_parse_ts(event["duration_begin"]))
    dur_hi = idx_of(_parse_ts(event["duration_end"]))
    for ax, v in zip(axes, vars_):
        ax.plot(x, series[v]["off"], color=OFF_C, lw=1.1, label="OFF")
        ax.plot(x, series[v]["on"],  color=ON_C,  lw=1.1, label="ON")
        ax.axvline(t0, color="k", lw=0.7, ls="--")
        ax.axvspan(dur_lo, dur_hi, color="#f0e442", alpha=0.25, lw=0)
        ax.set_ylabel(f"{v}\n({units[v]})")
        if v == "K_LITR3":
            ax.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=2, frameon=False)
    # ticks every 12 hours
    step = 12
    tick_i = list(range(0, len(begins), step))
    if tick_i[-1] != len(begins) - 1:
        tick_i.append(len(begins) - 1)
    axes[-1].set_xticks(tick_i)
    axes[-1].set_xticklabels(
        [f"{begins[i].month:02d}-{begins[i].day:02d}\n{begins[i].hour:02d}:00"
         for i in tick_i])
    axes[0].set_title(
        f"{title}\nlayer {event['layer_1based']} ({depth_cm:.1f} cm); "
        f"peak {event['begin']} → {event['end']}; "
        f"Δ = {event['signed']:+.4g}  |Δ| = {event['abs']:.4g}; "
        f"ON={event['on']:.4g} OFF={event['off']:.4g}\n"
        f"Shaded duration (descriptive, |Δ|≥10% of peak at this layer): "
        f"{event['duration_hours']} h  {event['duration_begin']} → {event['duration_end']}",
        fontsize=8.5)
    axes[-1].set_xlabel("Local noleap date (MM-DD) and hour; dashed line = peak interval begin")
    fig.subplots_adjust(top=0.88)
    return save_both(fig, outdir, fname)


def ikey_eq(a, b):
    return (a.year, a.month, a.day, a.hour) == (b.year, b.month, b.day, b.hour)


def tables(summary, outdir):
    tdir = os.path.join(outdir, "tables")
    os.makedirs(tdir, exist_ok=True)
    fr = summary["annual_flux_response"]
    rows = []
    for v in FLUX:
        block = fr[v]
        row = [v]
        for y in YEARS:
            d = block[str(y)] if str(y) in block else block[y]
            row.append(f"{d['diff_gC_m2']:.6f}")
        row.append(f"{block['cumulative_diff_gC_m2']:.6f}")
        rows.append(row)
    write_csv(os.path.join(tdir, "annual_flux_delta.csv"),
              ["flux"] + [str(y) for y in YEARS] + ["cumulative"], rows)

    am = summary["annual_mean_stocks"]["on_minus_off_by_year"]
    rows = []
    for y in YEARS:
        row = am[str(y)] if str(y) in am else am[y]
        rows.append([y] + [f"{row[v]:.6f}" for v in STOCK])
    write_csv(os.path.join(tdir, "annual_mean_stock_delta.csv"),
              ["year"] + STOCK, rows)

    ep = summary["endpoint_stocks"]["on_minus_off_h1_last_hour"]
    rows = []
    for date in sorted(ep):
        rows.append([date] + [f"{ep[date][v]:.6f}" for v in STOCK])
    write_csv(os.path.join(tdir, "endpoint_stock_delta_h1.csv"),
              ["endpoint"] + STOCK, rows)

    rst = summary["endpoint_stocks"]["on_minus_off_restart"]
    rows = [[date, f"{rst[date]['TOTSOMC']:.6f}", f"{rst[date]['TOTLITC']:.6f}"]
            for date in rst]
    write_csv(os.path.join(tdir, "endpoint_stock_delta_restart.csv"),
              ["endpoint", "TOTSOMC", "TOTLITC"], rows)

    ev = summary["identified_events"]
    rows = []
    for key in ("tsoi_2022_max_abs", "h2osoi_2022_max_abs"):
        e = ev[key]
        rows.append([key, e["begin"], e["end"], e["layer_1based"], f"{e['depth_m']:.6f}",
                     f"{e['signed']:.6g}", f"{e['abs']:.6g}", e["on"], e["off"],
                     e["duration_hours"], e["duration_begin"], e["duration_end"]])
    write_csv(os.path.join(tdir, "identified_events.csv"),
              ["event","begin","end","layer","depth_m","signed_diff","abs_diff",
               "on","off","duration_hours","duration_begin","duration_end"], rows)

    hy = summary["hydrothermal_oxygen"]
    rows = []
    for var in ["TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR"]:
        for y in YEARS:
            blk = hy[var][str(y)] if str(y) in hy[var] else hy[var][y]
            for pl in blk["per_layer"]:
                rows.append([var, y, pl["layer_1based"], f"{pl['depth_m']:.6f}",
                             f"{pl['mean_signed']:.6g}", f"{pl['mean_abs']:.6g}",
                             f"{pl['rmse']:.6g}", f"{pl['p95_abs']:.6g}",
                             f"{pl['p99_abs']:.6g}", f"{pl['max_abs']:.6g}",
                             f"{pl['max_abs_signed']:.6g}", pl["max_abs_begin"],
                             pl["max_abs_on"], pl["max_abs_off"]])
    write_csv(os.path.join(tdir, "hydrothermal_layer_year.csv"),
              ["variable","year","layer","depth_m","mean_signed","mean_abs","rmse",
               "p95_abs","p99_abs","max_abs","max_abs_signed","max_abs_begin",
               "max_abs_on","max_abs_off"], rows)
    return tdir


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--on-run", default=CAMP+"/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC/run")
    p.add_argument("--on-case", default="ABBY_efc_on_historical_05_I20TRCNPRDCTCBC")
    p.add_argument("--off-run", default=CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run")
    p.add_argument("--off-case", default="ABBY_efc_off_04c_I20TRCNPRDCTCBC")
    p.add_argument("--forcing", default=CAMP+"/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc")
    p.add_argument("--summary", default=CAMP+"/log/05_historical_summary.json")
    p.add_argument("--outdir", default=CAMP+"/figures/05b")
    p.add_argument("--stats-out", default=CAMP+"/log/05b_diagnostic_statistics.json")
    a = p.parse_args()
    style()
    os.makedirs(a.outdir, exist_ok=True)
    summary = json.load(open(a.summary))
    if summary.get("validation_acceptance") != "PASS":
        print("Refusing to plot: validation_acceptance is",
              summary.get("validation_acceptance"))
        return 1
    issues = []
    on_phys, off_phys, on_init, off_init, fkey, efc, zsoi = load_all(
        (a.on_run, a.on_case), (a.off_run, a.off_case), a.forcing, issues)
    if issues:
        print("load issues:", issues); return 1
    daily, monthly = aggregate(on_phys, off_phys, fkey, efc, zsoi)
    files = {}
    files["fig01"] = fig1_efc_vs_tw(daily, zsoi, a.outdir)
    files["fig02"] = fig2_klitr3(daily, zsoi, a.outdir)
    files["fig02b"] = fig2b_klitr12(daily, zsoi, a.outdir)
    files["fig03"] = fig3_fluxes(summary, a.outdir)
    files["fig04"] = fig4_stocks(summary, monthly, a.outdir)
    files["fig05"] = fig5_hydro(daily, summary["identified_events"], a.outdir)
    files["fig05b"] = fig5b_stats(summary, zsoi, a.outdir)
    files["fig06a"] = fig6_event(on_phys, off_phys, zsoi,
                                 summary["identified_events"]["tsoi_2022_max_abs"],
                                 "Focused event: 2022 TSOI maximum |ON−OFF|",
                                 "fig06a_event_tsoi", a.outdir)
    files["fig06b"] = fig6_event(on_phys, off_phys, zsoi,
                                 summary["identified_events"]["h2osoi_2022_max_abs"],
                                 "Focused event: 2022 H2OSOI maximum |ON−OFF|",
                                 "fig06b_event_h2osoi", a.outdir)
    tdir = tables(summary, a.outdir)
    index = {
        "fig01_efc_vs_tw": "Ten-layer daily EFC lignin scalar vs OFF (and ON) T_SCALAR×W_SCALAR; Option A values, not renormalized.",
        "fig02_klitr3_rate": "K_LITR3 ON/OFF and signed difference by active layer (s^-1); rate includes depth and oxygen.",
        "fig02b_klitr12_feedback": "Daily-mean ΔK_LITR1 and ΔK_LITR2 from T/W/O feedback; native formulas retained.",
        "fig03_carbon_fluxes": "Annual and cumulative duration-integrated ΔGPP, ΔER, ΔHR, ΔLITR3_HR, ΔNEE (g C m^-2). LITR3_HR not stacked with HR.",
        "fig04_stocks": "LITR3C, TOTLITC, TOTSOMC, TOTSOMN: monthly means, annual means, and true endpoints.",
        "fig05_hydro_heatmaps": "Daily-mean ΔTSOI, ΔH2OSOI, ΔT_SCALAR, ΔW_SCALAR, ΔO_SCALAR with hourly-extremum strips.",
        "fig05b_hydro_layer_stats": "Per-layer MAD and 95th-percentile |Δ| by year for TSOI and H2OSOI.",
        "fig06a_event_tsoi": "Hourly ON/OFF around 2022-11-06 22:00 TSOI maximum (layer 1, 0.71 cm).",
        "fig06b_event_h2osoi": "Hourly ON/OFF around 2022-01-07 04:00 H2OSOI maximum (layer 4, 11.9 cm).",
    }
    stats = {
        "phase": "05b",
        "delta_definition": "ON − OFF",
        "calendar": "noleap",
        "validation_acceptance": summary["validation_acceptance"],
        "nlev": NLEV, "nday": NDAY,
        "zsoi_m": [float(z) for z in zsoi],
        "annual_flux_response": {v: {
            "annual_diff_gC_m2": {str(y): (summary["annual_flux_response"][v][str(y)]
                                           if str(y) in summary["annual_flux_response"][v]
                                           else summary["annual_flux_response"][v][y])["diff_gC_m2"]
                                  for y in YEARS},
            "cumulative_diff_gC_m2": summary["annual_flux_response"][v]["cumulative_diff_gC_m2"],
        } for v in FLUX},
        "annual_mean_stock_delta": summary["annual_mean_stocks"]["on_minus_off_by_year"],
        "endpoint_stock_delta_h1": summary["endpoint_stocks"]["on_minus_off_h1_last_hour"],
        "endpoint_stock_delta_restart": summary["endpoint_stocks"]["on_minus_off_restart"],
        "identified_events": {
            k: {kk: summary["identified_events"][k][kk]
                for kk in summary["identified_events"][k]
                if kk != "series_peak_layer"}
            for k in ("tsoi_2022_max_abs", "h2osoi_2022_max_abs")
        },
        "same_event": summary["identified_events"]["same_event"],
        "figure_index": index,
        "figure_files": {k: list(v) for k, v in files.items()},
        "tables_dir": tdir,
        "nee_sign": "ELM NEE: negative = net C uptake",
        "stock_sampling": summary["endpoint_stocks"]["sampling"],
    }
    json.dump(stats, open(a.stats_out, "w"), indent=2, default=str)
    print("WROTE", a.outdir)
    for k, (png, pdf) in files.items():
        print(" ", k, png)
    print("STATS", a.stats_out)
    print("TABLES", tdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
