#!/usr/bin/env python3
"""Phase 06B2 diagnostic figures for one comparison pair.

Reuses Phase 05B helpers for interval handling, export, and layout. Event
dates, layers, and titles are taken from the pair's own summary. K_SOIL3
curves are labeled recorded vs reconstructed-native-T×W.
"""
from __future__ import annotations
import argparse, json, os, sys
import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L
import efc_flux_series_06b2 as F
import plot_efc_diagnostics_05b as P

CAMP = P.CAMP
START = P.START
STOP = P.STOP
YEARS = P.YEARS
NLEV = P.NLEV
NDAY = P.NDAY
ON_C = P.ON_C
OFF_C = P.OFF_C
ZERO_C = P.ZERO_C
CMAP = P.CMAP

FLUX_PREF = ["SR", "GPP", "ER", "HR", "LITR3_HR", "SOIL3_HR", "NEE"]
L3_C = "#fdae6b"
L3S3_C = ON_C
STOCK = ["LITR3C", "SOIL3C", "TOTLITC", "TOTSOMC", "TOTSOMN"]
STOCK_LAB = {
    "LITR3C": r"LITR3C (g C m$^{-2}$)",
    "SOIL3C": r"SOIL3C (g C m$^{-2}$)",
    "TOTLITC": r"TOTLITC (g C m$^{-2}$)",
    "TOTSOMC": r"TOTSOMC (g C m$^{-2}$)",
    "TOTSOMN": r"TOTSOMN (g N m$^{-2}$)",
}
XFER = ["LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
WANT = ["K_LITR1", "K_LITR2", "K_LITR3", "K_SOIL3",
        "T_SCALAR", "W_SCALAR", "O_SCALAR", "TSOI", "H2OSOI",
        "LITR3C", "SOIL3C", "LITR3_HR", "SOIL3_HR", "HR", "SR",
        "TOTSOMC", "TOTSOMN", "TOTLITC", "GPP", "NEE", "ER",
        "LITR1_HR", "LITR2_HR", "CWDC_HR", "NPP", "AR"] + XFER

CASES_3 = [
    ("OFF", CAMP + "/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run",
     "ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC", OFF_C),
    ("LITR3-only ON", CAMP + "/ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run",
     "ABBY_efc_on_06b_I20TRCNPRDCTCBC", L3_C),
    ("LITR3+SOIL3 ON", CAMP + "/ABBY/efc_l3s3_on_06b2/ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC/run",
     "ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC", L3S3_C),
]


def _case_color(label):
    s = (label or "").lower()
    if "off" in s:
        return OFF_C
    if "litr3-only" in s or "l3-only" in s or "l3only" in s:
        return L3_C
    return L3S3_C


def _yr(block, y):
    if str(y) in block:
        return block[str(y)]
    if y in block:
        return block[y]
    return None


def _event_day(ev):
    b = ev["begin"]
    y, m, d = (int(x) for x in b.split(" ")[0].split("-"))
    return P.ymd_index(y, m, d), b.split(" ")[0]


def aggregate(on_phys, off_phys, fkey, efc, zsoi, k_s3_sec, depth):
    tw_on = np.zeros((NDAY, NLEV)); tw_off = np.zeros((NDAY, NLEV)); nhr = np.zeros(NDAY)
    k3_on = np.zeros((NDAY, NLEV)); k3_off = np.zeros((NDAY, NLEV))
    ks_on = np.zeros((NDAY, NLEV)); ks_off = np.zeros((NDAY, NLEV))
    k1d = np.zeros((NDAY, NLEV)); k2d = np.zeros((NDAY, NLEV))
    d_tsoi = np.zeros((NDAY, NLEV)); d_h2o = np.zeros((NDAY, NLEV))
    d_ts = np.zeros((NDAY, NLEV)); d_ws = np.zeros((NDAY, NLEV)); d_os = np.zeros((NDAY, NLEV))
    maxabs_tsoi = np.zeros(NDAY); maxabs_h2o = np.zeros(NDAY); maxabs_os = np.zeros(NDAY)
    n_ks_on_rec = 0; n_ks_off_rec = 0
    mon = {v: {} for v in STOCK}

    for k, rec in on_phys.items():
        if k not in off_phys:
            continue
        b = rec["begin"]
        di = P.ymd_index(b.year, b.month, b.day)
        if di < 0 or di >= NDAY:
            continue
        onv, offv = rec["vars"], off_phys[k]["vars"]
        tw_on[di] += onv["T_SCALAR"] * onv["W_SCALAR"]
        tw_off[di] += offv["T_SCALAR"] * offv["W_SCALAR"]
        k3_on[di] += onv["K_LITR3"]; k3_off[di] += offv["K_LITR3"]
        ks_on[di] += onv["K_SOIL3"]; ks_off[di] += offv["K_SOIL3"]
        if not onv.get("_K_SOIL3_reconstructed"):
            n_ks_on_rec += 1
        if not offv.get("_K_SOIL3_reconstructed"):
            n_ks_off_rec += 1
        k1d[di] += onv["K_LITR1"] - offv["K_LITR1"]
        k2d[di] += onv["K_LITR2"] - offv["K_LITR2"]
        dt = onv["TSOI"] - offv["TSOI"]; dh = onv["H2OSOI"] - offv["H2OSOI"]
        d_tsoi[di] += dt; d_h2o[di] += dh
        d_ts[di] += onv["T_SCALAR"] - offv["T_SCALAR"]
        d_ws[di] += onv["W_SCALAR"] - offv["W_SCALAR"]
        dos = onv["O_SCALAR"] - offv["O_SCALAR"]
        d_os[di] += dos
        nhr[di] += 1
        maxabs_tsoi[di] = max(maxabs_tsoi[di], float(np.max(np.abs(dt))))
        maxabs_h2o[di] = max(maxabs_h2o[di], float(np.max(np.abs(dh))))
        maxabs_os[di] = max(maxabs_os[di], float(np.max(np.abs(dos))))
        mk = (b.year, b.month)
        for v in STOCK:
            if v in onv and v in offv:
                mon[v].setdefault(mk, {"on": [], "off": []})
                mon[v][mk]["on"].append(onv[v]); mon[v][mk]["off"].append(offv[v])

    nhr = np.maximum(nhr, 1.0)[:, None]
    daily = {
        "tw_on": tw_on / nhr, "tw_off": tw_off / nhr,
        "k3_on": k3_on / nhr, "k3_off": k3_off / nhr,
        "ks_on": ks_on / nhr, "ks_off": ks_off / nhr,
        "k1d": k1d / nhr, "k2d": k2d / nhr,
        "d_tsoi": d_tsoi / nhr, "d_h2o": d_h2o / nhr,
        "d_ts": d_ts / nhr, "d_ws": d_ws / nhr, "d_os": d_os / nhr,
        "maxabs_tsoi": maxabs_tsoi, "maxabs_h2o": maxabs_h2o, "maxabs_os": maxabs_os,
        "nhr": nhr[:, 0],
        "k_soil3_on_recorded": n_ks_on_rec > 0,
        "k_soil3_off_recorded": n_ks_off_rec > 0,
    }
    efc_daily = np.full((NDAY, NLEV), np.nan)
    for (y, m, d), i in fkey.items():
        di = P.ymd_index(y, m, d)
        if 0 <= di < NDAY:
            efc_daily[di] = efc[i]
    daily["efc"] = efc_daily
    monthly = {}
    for v in STOCK:
        xs, onm, offm = [], [], []
        for (y, m) in sorted(mon[v]):
            xs.append(P.ymd_index(y, m, 15) + 0.5)
            onm.append(float(np.mean(mon[v][(y, m)]["on"])))
            offm.append(float(np.mean(mon[v][(y, m)]["off"])))
        monthly[v] = {"x": np.array(xs), "on": np.array(onm), "off": np.array(offm)}
    return daily, monthly


def fig_efc_vs_tw(daily, zsoi, outdir, treat_lab, ref_lab):
    labs = P.layer_labels(zsoi)
    x = np.arange(NDAY, dtype=float)
    xt, xl = P.year_ticks()
    fig, axes = plt.subplots(NLEV, 1, figsize=(9.2, 12.2), sharex=True,
                             gridspec_kw={"hspace": 0.08})
    for j, ax in enumerate(axes):
        ax.plot(x, daily["efc"][:, j], color=P.EFC_C, lw=0.9, label="EFC lignin scalar")
        ax.plot(x, daily["tw_off"][:, j], color=OFF_C, lw=0.8,
                label=f"{ref_lab} daily-mean T×W")
        ax.plot(x, daily["tw_on"][:, j], color=P.TWON_C, lw=0.7, ls="--",
                label=f"{treat_lab} daily-mean T×W")
        ax.set_ylim(-0.02, 1.05)
        ax.set_ylabel(labs[j], rotation=0, ha="right", va="center", labelpad=42)
        ax.set_xlim(0, NDAY)
        if j == 0:
            ax.legend(loc="upper right", ncol=3, frameon=False)
            ax.set_title("Prescribed EFC lignin scalar vs native T_SCALAR × W_SCALAR "
                         "(hourly T×W then daily mean; Option A values, not renormalized)")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig01_efc_vs_tw")


def fig_kpool(daily, zsoi, outdir, key_on, key_off, title, fname, ref_recon=False):
    labs = P.layer_labels(zsoi)
    x = np.arange(NDAY, dtype=float)
    xt, xl = P.year_ticks()
    fig, axes = plt.subplots(NLEV, 2, figsize=(10.5, 12.2), sharex=True,
                             gridspec_kw={"hspace": 0.10, "wspace": 0.28,
                                          "width_ratios": [1.25, 1]})
    ref_lab = "reference (reconstructed native T×W)" if ref_recon else "reference"
    for j in range(NLEV):
        ax, ad = axes[j, 0], axes[j, 1]
        ax.plot(x, daily[key_off][:, j], color=OFF_C, lw=0.7, label=ref_lab,
                ls="--" if ref_recon else "-")
        ax.plot(x, daily[key_on][:, j], color=ON_C, lw=0.7, label="treatment")
        ad.plot(x, daily[key_on][:, j] - daily[key_off][:, j], color="#542788", lw=0.7)
        ad.axhline(0, color=ZERO_C, lw=0.5)
        ax.set_ylabel(labs[j], rotation=0, ha="right", va="center", labelpad=42)
        ax.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        ad.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        ax.set_xlim(0, NDAY); ad.set_xlim(0, NDAY)
        if j == 0:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ax.set_title(title + r" (s$^{-1}$)")
            ad.set_title(r"$\Delta$ (treatment−reference)")
    for ax in axes[-1]:
        ax.set_xticks(xt); ax.set_xticklabels(xl)
    axes[-1, 0].set_xlabel("Year (noleap)"); axes[-1, 1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, fname)


def fig_fluxes(summary, outdir, treat_lab, ref_lab):
    fr = summary["annual_flux_response"]
    years = YEARS
    x = np.arange(len(years))
    fig, axes = plt.subplots(2, 1, figsize=(9.2, 7.2),
                             gridspec_kw={"height_ratios": [1.35, 1], "hspace": 0.38})
    ax = axes[0]
    width = 0.13
    colors = {"SR": "#6a3d9a", "GPP": "#1b9e77", "ER": "#d95f02", "HR": "#7570b3",
              "LITR3_HR": "#e7298a", "SOIL3_HR": "#a6761d", "NEE": "#000000"}
    plotted = []
    for i, v in enumerate(FLUX_PREF):
        vals = []
        ok = True
        for y in years:
            row = _yr(fr[v], y)
            if not row or not row.get("available", True) or "diff_gC_m2" not in row:
                ok = False
                break
            vals.append(row["diff_gC_m2"])
        if not ok:
            continue
        ax.bar(x + (len(plotted) - 2.5) * width, vals, width=width,
               color=colors[v], label=v, edgecolor="none")
        plotted.append(v)
    ax.axhline(0, color=ZERO_C, lw=0.7)
    ax.set_xticks(x); ax.set_xticklabels([str(y) for y in years])
    ax.set_ylabel(r"Annual $\Delta$ (g C m$^{-2}$)")
    ax.set_title(f"Annual signed flux difference ({treat_lab} − {ref_lab}); "
                 "duration-integrated hourly where both streams record the field")
    ax.margins(y=0.18)
    handles, labels = ax.get_legend_handles_labels()

    ax = axes[1]
    for v in plotted:
        vals = [_yr(fr[v], y)["diff_gC_m2"] for y in years]
        ax.plot(years, np.cumsum(vals), marker="o", ms=4, color=colors[v], lw=1.4, label=v)
    ax.axhline(0, color=ZERO_C, lw=0.7)
    ax.set_ylabel(r"Cumulative $\Delta$ (g C m$^{-2}$)")
    ax.set_xlabel("Year (noleap)")
    ax.set_xticks(years)
    ax.set_title("Cumulative treatment−reference (end of each year)")
    if handles:
        fig.legend(handles, labels, loc="upper center", ncol=min(7, max(1, len(plotted))),
                   frameon=False, bbox_to_anchor=(0.5, 1.02), fontsize=8)
    fig.text(0.5, 0.01,
             "LITR3_HR and SOIL3_HR are components of HR and are not stacked with HR. "
             "SR is total soil respiration (HR + root respiration), not a substitute for HR. "
             "Missing hourly contrasts are omitted (see annual h0 table).",
             ha="center", va="bottom", fontsize=7.5)
    fig.subplots_adjust(bottom=0.12, top=0.88)
    return P.save_both(fig, outdir, "fig03_carbon_fluxes")


def fig_stocks(summary, monthly, outdir, treat_lab, ref_lab):
    am = summary["annual_mean_stocks"]["on_minus_off_by_year"]
    ep = summary["endpoint_stocks"]["on_minus_off_h1_last_hour"]
    fig, axes = plt.subplots(len(STOCK), 2, figsize=(9.8, 12.4), sharex=True,
                             gridspec_kw={"hspace": 0.28, "wspace": 0.28})
    xt, xl = P.year_ticks()
    for i, v in enumerate(STOCK):
        ax, ad = axes[i, 0], axes[i, 1]
        m = monthly[v]
        ax.plot(m["x"], m["off"], color=OFF_C, lw=1.0, label=ref_lab)
        ax.plot(m["x"], m["on"], color=ON_C, lw=1.0, label=treat_lab)
        ax.set_ylabel(STOCK_LAB[v])
        ax.set_xlim(0, NDAY)
        ad.plot(m["x"], m["on"] - m["off"], color="#542788", lw=1.0, label="monthly-mean Δ")
        ys = sorted(int(y) for y in am)
        xann, dlt = [], []
        for y in ys:
            row = am[str(y)] if str(y) in am else am[y]
            if v in row:
                xann.append(P.ymd_index(y, 1, 1) + 182)
                dlt.append(row[v])
        if xann:
            ad.plot(xann, dlt, color="#762a83", ls="none", marker="o", ms=5,
                    label="annual-mean Δ (h0)")
        xep, yep = [], []
        for date, row in ep.items():
            if v not in row:
                continue
            y, mth, d = (int(p) for p in date.split("-"))
            xep.append(P.ymd_index(y, mth, d) if y < 2025 else NDAY)
            yep.append(row[v])
        if xep:
            ad.plot(xep, yep, color="#e6550d", ls="none", marker="s", ms=5,
                    label="endpoint Δ (h1 last hour)")
        ad.axhline(0, color=ZERO_C, lw=0.6)
        ad.set_ylabel(r"$\Delta$")
        ad.set_xlim(0, NDAY)
        if i == 0:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ad.legend(loc="upper right", frameon=False, fontsize=7)
            ax.set_title("Monthly mean stock")
            ad.set_title(f"Signed difference ({treat_lab} − {ref_lab})")
    for ax in axes[-1]:
        ax.set_xticks(xt); ax.set_xticklabels(xl)
        ax.set_xlabel("Year (noleap)")
    fig.suptitle("Stocks: monthly means vs h0 annual means (circles) and "
                 "h1 last-hour means (squares). Restart TOTSOMC/TOTLITC are instantaneous "
                 "states (see endpoint tables); an averaging period is not a state at a time.",
                 fontsize=9, y=0.995)
    return P.save_both(fig, outdir, "fig04_stocks")


def fig_transfers(summary, outdir, treat_lab, ref_lab):
    h0 = summary.get("annual_h0_flux", {})
    fig, axes = plt.subplots(1, 3, figsize=(10.6, 3.6), sharey=False)
    years = YEARS
    x = np.arange(len(years))
    titles = {
        "LITR3C_TO_SOIL3C": "LITR3C → SOIL3C",
        "SOIL2C_TO_SOIL3C": "SOIL2C → SOIL3C",
        "SOIL3C_TO_SOIL4C": "SOIL3C → SOIL4C",
    }
    for ax, v in zip(axes, XFER):
        block = h0.get(v, {}).get("diff", {})
        vals = []
        ok = True
        for y in years:
            row = _yr(block, y)
            if not row or not row.get("available", True) or "diff_gC_m2" not in row:
                ok = False
                break
            vals.append(row["diff_gC_m2"])
        if ok:
            ax.bar(x, vals, color="#6a3d9a", edgecolor="none")
            ax.set_title(titles[v])
        else:
            ax.text(0.5, 0.5, "h0 contrast\nunavailable", ha="center", va="center",
                    transform=ax.transAxes)
            ax.set_title(titles[v])
        ax.axhline(0, color=ZERO_C, lw=0.6)
        ax.set_xticks(x); ax.set_xticklabels([str(y) for y in years], rotation=45)
        ax.set_ylabel(r"$\Delta$ g C m$^{-2}$")
    fig.suptitle(f"SOIL3 cascade transfers (annual h0 mean × duration); "
                 f"{treat_lab} − {ref_lab}", fontsize=9)
    fig.tight_layout()
    return P.save_both(fig, outdir, "fig03b_soil3_transfers")


def fig_hydro(daily, events, outdir):
    xt, xl = P.year_ticks()
    tsoi_day, tsoi_lab = _event_day(events["tsoi_max_abs"])
    h2o_day, h2o_lab = _event_day(events["h2osoi_max_abs"])
    fig = plt.figure(figsize=(10.0, 13.6))
    gs = fig.add_gridspec(8, 1, height_ratios=[0.42, 1.2, 0.42, 1.2, 1.0, 1.0, 0.42, 1.0],
                          hspace=0.58)
    ax = fig.add_subplot(gs[0])
    ax.plot(np.arange(NDAY), daily["maxabs_tsoi"], color=ON_C, lw=0.7)
    ax.axvline(tsoi_day, color="k", lw=0.8, ls="--")
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$TSOI| (K)")
    ax.set_title("Hourly extrema by day (not daily means); dates from this pair")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax.annotate(f"{tsoi_lab}  {daily['maxabs_tsoi'][tsoi_day]:.2f} K",
                xy=(tsoi_day, daily["maxabs_tsoi"][tsoi_day]),
                xytext=(min(tsoi_day + 80, NDAY - 40),
                        max(daily["maxabs_tsoi"][tsoi_day] * 0.7, 1e-6)),
                fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))
    ax = fig.add_subplot(gs[1])
    im = P._heatmap(ax, daily["d_tsoi"], r"$\Delta$TSOI", "K", xt, xl,
                    annotate_days=[(tsoi_day, "TSOI max")])
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03, label="K")
    ax = fig.add_subplot(gs[2])
    ax.plot(np.arange(NDAY), daily["maxabs_h2o"], color=OFF_C, lw=0.7)
    ax.axvline(h2o_day, color="k", lw=0.8, ls="--")
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$H2OSOI|")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax.annotate(f"{h2o_lab}  {daily['maxabs_h2o'][h2o_day]:.3f}",
                xy=(h2o_day, daily["maxabs_h2o"][h2o_day]),
                xytext=(min(h2o_day + 80, NDAY - 40),
                        max(daily["maxabs_h2o"][h2o_day] * 0.7, 1e-8)),
                fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))
    ax = fig.add_subplot(gs[3])
    im = P._heatmap(ax, daily["d_h2o"], r"$\Delta$H2OSOI", r"m$^3$ m$^{-3}$", xt, xl,
                    annotate_days=[(h2o_day, "H2OSOI max")])
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    ax = fig.add_subplot(gs[4])
    im = P._heatmap(ax, daily["d_ts"], r"$\Delta$T_SCALAR", "1", xt, xl)
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    ax = fig.add_subplot(gs[5])
    im = P._heatmap(ax, daily["d_ws"], r"$\Delta$W_SCALAR", "1", xt, xl)
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    ax = fig.add_subplot(gs[6])
    ax.plot(np.arange(NDAY), daily["maxabs_os"], color="#31a354", lw=0.7)
    ax.set_xlim(0, NDAY); ax.set_ylabel(r"max |$\Delta$O|")
    ax.set_xticks(xt); ax.set_xticklabels([])
    ax = fig.add_subplot(gs[7])
    im = P._heatmap(ax, daily["d_os"], r"$\Delta$O_SCALAR", "1", xt, xl)
    fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    fig.suptitle("Hydrothermal/scalar differences. Magnitude is evidence about "
                 "the prescribed-forcing approximation, not an implementation failure.",
                 fontsize=9, y=0.995)
    return P.save_both(fig, outdir, "fig05_hydro_heatmaps")


def fig6_event(on_phys, off_phys, zsoi, event, title, fname, outdir,
               treat_lab, ref_lab, pad_hours=36, ref_ksoil3_recon=False):
    peak = P._parse_ts(event["begin"])
    lo = peak - __import__("datetime").timedelta(hours=pad_hours)
    hi = peak + __import__("datetime").timedelta(hours=pad_hours)
    j = event["layer"]
    depth_cm = 100.0 * event["depth_m"]
    vars_ = ["TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR", "K_LITR3", "K_SOIL3"]
    units = {"TSOI": "K", "H2OSOI": r"m$^3$ m$^{-3}$", "T_SCALAR": "1",
             "W_SCALAR": "1", "O_SCALAR": "1", "K_LITR3": r"s$^{-1}$",
             "K_SOIL3": r"s$^{-1}$"}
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
    fig, axes = plt.subplots(len(vars_), 1, figsize=(8.8, 11.6), sharex=True,
                             gridspec_kw={"hspace": 0.14})

    def idx_of(ts):
        for i, b in enumerate(begins):
            if P.ikey_eq(b, ts):
                return i
        dmin, ib = None, 0
        for i, b in enumerate(begins):
            dd = abs((b - ts).total_seconds())
            if dmin is None or dd < dmin:
                dmin, ib = dd, i
        return ib

    t0 = idx_of(peak)
    dur_lo = idx_of(P._parse_ts(event["duration_begin"]))
    dur_hi = idx_of(P._parse_ts(event["duration_end"]))
    for ax, v in zip(axes, vars_):
        off_lab = ref_lab
        off_ls = "-"
        if v == "K_SOIL3" and ref_ksoil3_recon:
            off_lab = f"{ref_lab} (reconstructed native T×W)"
            off_ls = "--"
        ax.plot(x, series[v]["off"], color=_case_color(ref_lab), lw=1.1,
                ls=off_ls, label=off_lab)
        ax.plot(x, series[v]["on"], color=_case_color(treat_lab), lw=1.1,
                label=treat_lab)
        ax.axvline(t0, color="k", lw=0.7, ls="--")
        ax.axvspan(dur_lo, dur_hi, color="#f0e442", alpha=0.25, lw=0)
        ax.set_ylabel(f"{v}\n({units[v]})")
        if v in ("K_LITR3", "K_SOIL3"):
            ax.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        if v == vars_[0] or (v == "K_SOIL3" and ref_ksoil3_recon):
            ax.legend(loc="upper right", ncol=1 if v == "K_SOIL3" else 2,
                      frameon=False, fontsize=7)
    step = 12
    tick_i = list(range(0, max(len(begins), 1), step)) or [0]
    if begins and tick_i[-1] != len(begins) - 1:
        tick_i.append(len(begins) - 1)
    axes[-1].set_xticks(tick_i)
    axes[-1].set_xticklabels(
        [f"{begins[i].month:02d}-{begins[i].day:02d}\n{begins[i].hour:02d}:00"
         for i in tick_i] if begins else [])
    axes[0].set_title(
        f"{title}\nlayer {event['layer_1based']} ({depth_cm:.1f} cm); "
        f"peak {event['begin']} → {event['end']}; "
        f"Δ = {event['signed']:+.4g}  |Δ| = {event['abs']:.4g}\n"
        f"Shaded duration (descriptive): {event['duration_hours']} h  "
        f"{event['duration_begin']} → {event['duration_end']}",
        fontsize=8.5)
    axes[-1].set_xlabel("Local noleap date (MM-DD) and hour")
    fig.subplots_adjust(top=0.88)
    return P.save_both(fig, outdir, fname)


def fig08a_daily_abs(series_t, series_r, vars_, outdir, treat_lab, ref_lab):
    """Daily absolute flux time series, one panel per available variable."""
    x = np.arange(NDAY, dtype=float)
    xt, xl = P.year_ticks()
    n = len(vars_)
    fig, axes = plt.subplots(n, 1, figsize=(9.6, 1.72 * n + 1.4), sharex=True,
                             gridspec_kw={"hspace": 0.16})
    if n == 1:
        axes = [axes]
    ct, cr = _case_color(treat_lab), _case_color(ref_lab)
    for ax, v in zip(axes, vars_):
        ax.plot(x, series_r[v]["values"], color=cr, lw=0.7, label=ref_lab)
        ax.plot(x, series_t[v]["values"], color=ct, lw=0.7, label=treat_lab)
        ax.set_ylabel(v, fontsize=8)
        ax.set_xlim(0, NDAY)
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ax.set_title("Daily flux totals (g C m$^{-2}$ day$^{-1}$); "
                         "ELM NEE sign convention (negative = net uptake). "
                         "Incomplete days omitted, not zero-filled.")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig08a_daily_flux_abs")


def fig08b_daily_diff(diffs, vars_, outdir, treat_lab, ref_lab):
    x = np.arange(NDAY, dtype=float)
    xt, xl = P.year_ticks()
    n = len(vars_)
    fig, axes = plt.subplots(n, 1, figsize=(9.6, 1.72 * n + 1.4), sharex=True,
                             gridspec_kw={"hspace": 0.16})
    if n == 1:
        axes = [axes]
    for ax, v in zip(axes, vars_):
        ax.plot(x, diffs[v]["values"], color="#6a3d9a", lw=0.45, alpha=0.85,
                label="daily difference")
        ax.plot(x, diffs[v]["rolling30"], color="#e6550d", lw=1.1,
                label="30-day centered rolling mean")
        ax.axhline(0, color=ZERO_C, lw=0.6)
        ax.set_ylabel(v)
        ax.set_xlim(0, NDAY)
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=2, frameon=False)
            ax.set_title(f"Daily flux difference ({treat_lab} − {ref_lab}); "
                         "30-day centered full-window mean "
                         "(14 d before + day + 15 d after); incomplete edges omitted.")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig08b_daily_flux_diff")


def fig09_three_case_monthly(monthly_by_case, vars_, outdir):
    """Consolidated monthly mean daily flux for OFF, LITR3-only, LITR3+SOIL3."""
    n = len(vars_)
    fig, axes = plt.subplots(n, 1, figsize=(9.4, 1.6 * n + 1.3), sharex=True,
                             gridspec_kw={"hspace": 0.14})
    if n == 1:
        axes = [axes]
    xt, xl = P.year_ticks()
    for ax, v in zip(axes, vars_):
        ymin, ymax = None, None
        for lab, color in (("OFF", OFF_C), ("LITR3-only ON", L3_C),
                           ("LITR3+SOIL3 ON", L3S3_C)):
            months = monthly_by_case[lab][v]["months"]
            xs, ys = [], []
            for m in months:
                if not m.get("available") or m.get("mean_daily_gC_m2_d") is None:
                    continue
                xs.append(P.ymd_index(m["year"], m["month"], 15) + 0.5)
                ys.append(m["mean_daily_gC_m2_d"])
            if not xs:
                continue
            ax.plot(xs, ys, color=color, lw=1.05, label=lab)
            lo, hi = float(np.min(ys)), float(np.max(ys))
            ymin = lo if ymin is None else min(ymin, lo)
            ymax = hi if ymax is None else max(ymax, hi)
        ax.set_ylabel(v)
        ax.set_xlim(0, NDAY)
        if ymin is not None:
            pad = 0.08 * (ymax - ymin if ymax > ymin else abs(ymax) + 1.0)
            ax.set_ylim(ymin - pad, ymax + pad)
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=3, frameon=False)
            ax.set_title("Monthly mean daily flux (g C m$^{-2}$ day$^{-1}$): "
                         "monthly integral / n complete physical days. "
                         "ELM NEE sign convention.")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig09_three_case_monthly_flux")


def _three_case_lines(ax, xs, series_by_lab, getter):
    ymin, ymax = None, None
    for lab, color in (("OFF", OFF_C), ("LITR3-only ON", L3_C),
                       ("LITR3+SOIL3 ON", L3S3_C)):
        ys = getter(series_by_lab[lab])
        ax.plot(xs, ys, color=color, lw=0.55, label=lab, rasterized=True)
        finite = ys[np.isfinite(ys)]
        if finite.size:
            lo, hi = float(finite.min()), float(finite.max())
            ymin = lo if ymin is None else min(ymin, lo)
            ymax = hi if ymax is None else max(ymax, hi)
    return ymin, ymax


def fig09_three_case_daily(daily_by_case, vars_, outdir):
    """Three-case daily totals from hourly h1 integrals."""
    n = len(vars_)
    x = np.arange(NDAY, dtype=float)
    fig, axes = plt.subplots(n, 1, figsize=(9.6, 1.72 * n + 1.4), sharex=True,
                             gridspec_kw={"hspace": 0.16})
    if n == 1:
        axes = [axes]
    xt, xl = P.year_ticks()
    for ax, v in zip(axes, vars_):
        ymin, ymax = _three_case_lines(
            ax, x, daily_by_case, lambda rec: np.asarray(rec[v]["values"], float))
        ax.set_ylabel(v)
        ax.set_xlim(0, NDAY)
        if ymin is not None:
            pad = 0.08 * (ymax - ymin if ymax > ymin else abs(ymax) + 1.0)
            ax.set_ylim(ymin - pad, ymax + pad)
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=3, frameon=False)
            ax.set_title("Daily flux totals (g C m$^{-2}$ day$^{-1}$) from h1 hourly "
                         "integrals; incomplete days omitted. ELM NEE sign convention.")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig09b_three_case_daily_flux")


def fig09_three_case_hourly(hourly_by_case, vars_, outdir):
    """Three-case native h1 hourly integrals (g C m^-2 h^-1)."""
    n = len(vars_)
    nh = F.NHOUR
    x = np.arange(nh, dtype=float) / 24.0  # same year-day axis as daily/monthly
    fig, axes = plt.subplots(n, 1, figsize=(9.6, 1.72 * n + 1.4), sharex=True,
                             gridspec_kw={"hspace": 0.16})
    if n == 1:
        axes = [axes]
    xt, xl = P.year_ticks()
    for ax, v in zip(axes, vars_):
        ymin, ymax = _three_case_lines(
            ax, x, hourly_by_case,
            lambda rec: np.asarray(rec[v]["values"], float))
        ax.set_ylabel(v)
        ax.set_xlim(0, NDAY)
        if ymin is not None:
            pad = 0.08 * (ymax - ymin if ymax > ymin else abs(ymax) + 1.0)
            ax.set_ylim(ymin - pad, ymax + pad)
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=3, frameon=False)
            ax.set_title("Hourly flux from h1 (g C m$^{-2}$ h$^{-1}$): recorded "
                         "mean rate × interval duration. Missing hours omitted, "
                         "not zero-filled. ELM NEE sign convention.")
    axes[-1].set_xticks(xt); axes[-1].set_xticklabels(xl)
    axes[-1].set_xlabel("Year (noleap)")
    return P.save_both(fig, outdir, "fig09c_three_case_hourly_flux")


def _fig09_from_cases(parent, phys_by_label=None):
    """Build Fig09 plus three-case daily/monthly CSV from existing history."""
    issues = []
    phys_by_label = dict(phys_by_label or {})
    inventories = {}
    phys = {}
    for lab, run, case, _c in CASES_3:
        inventories[lab] = F.inventory_history(run, case, "h1")
        inventories[lab]["h0"] = F.inventory_history(run, case, "h0")
        if lab in phys_by_label:
            phys[lab] = phys_by_label[lab]
        else:
            s = L.load_stream(run, case, "h1", WANT, issues, lab)
            if s is None:
                print("fig09 load failed", lab, issues)
                return None
            p, _, _ = L.physical_records(s, start_ymd=START)
            phys[lab] = p
    plot_vars, unavail = F.choose_plot_vars(*[inventories[lab] for lab, *_ in CASES_3])
    core_first = [v for v in F.PREFERRED if v in plot_vars]
    plot_vars = core_first + [v for v in plot_vars if v not in core_first]
    series = {lab: {v: F.series_for_case(phys[lab], inventories[lab], v)
                    for v in plot_vars} for lab, *_ in CASES_3}
    monthly_by_case = {lab: {v: series[lab][v]["monthly"] for v in plot_vars}
                       for lab, *_ in CASES_3}
    tdir = os.path.join(parent, "tables")
    os.makedirs(tdir, exist_ok=True)
    dates = F.date_axis()
    for v in plot_vars:
        F.write_daily_csv(
            os.path.join(tdir, f"three_case_daily_flux_{v}.csv"), dates,
            {lab: series[lab][v] for lab, *_ in CASES_3})
        F.write_monthly_csv(
            os.path.join(tdir, f"three_case_monthly_flux_{v}.csv"),
            {lab: monthly_by_case[lab][v] for lab, *_ in CASES_3})
    hourly = {}
    hourly_vs_daily = {}
    for lab, *_ in CASES_3:
        hourly[lab] = {}
        hourly_vs_daily[lab] = {}
        for v in plot_vars:
            units = ((inventories[lab].get("variables") or {}).get(v) or {}).get("units")
            hourly[lab][v] = F.hourly_from_phys(phys[lab], v, units)
            hourly_vs_daily[lab][v] = F.hourly_sums_match_daily(
                hourly[lab][v], series[lab][v])
    hours = F.hour_axis()
    for v in plot_vars:
        F.write_hourly_csv(
            os.path.join(tdir, f"three_case_hourly_flux_{v}.csv"), hours,
            {lab: hourly[lab][v] for lab, *_ in CASES_3})
    import json
    json.dump({
        "hourly_plot_vars": plot_vars,
        "hourly_unavailable": unavail,
        "inventories": inventories,
        "sr": {lab: F.sr_definition(inventories[lab]) for lab, *_ in CASES_3},
        "crosscheck": {lab: {v: series[lab][v]["crosscheck"] for v in plot_vars}
                       for lab, *_ in CASES_3},
        "hourly_vs_daily": hourly_vs_daily,
        "load_issues": issues,
        "aggregation": {
            "hourly": "h1 mean rate × interval duration; g C m^-2 h^-1; missing hours omitted",
            "daily": "sum of 24 hourly integrals on complete days; g C m^-2 day^-1",
            "monthly": "monthly integral / n complete physical days; g C m^-2 day^-1",
            "calendar": "noleap",
            "assignment": "beginning_of_interval",
            "init_boundary": "excluded",
            "h1_native": "hourly (hist_nhtfrq=-1), not daily",
        },
    }, open(os.path.join(tdir, "three_case_flux_provenance.json"), "w"),
        indent=2, default=str)
    if not plot_vars:
        return None
    return {
        "fig09": fig09_three_case_monthly(monthly_by_case, plot_vars, parent),
        "fig09b": fig09_three_case_daily(series, plot_vars, parent),
        "fig09c": fig09_three_case_hourly(hourly, plot_vars, parent),
    }


def _export_flux_products(outdir, treat_lab, ref_lab, series_t, series_r,
                          diffs, vars_, provenance):
    tdir = os.path.join(outdir, "tables")
    os.makedirs(tdir, exist_ok=True)
    dates = F.date_axis()
    paths = {}
    for v in vars_:
        paths[f"daily_{v}"] = F.write_daily_csv(
            os.path.join(tdir, f"daily_flux_{v}.csv"), dates,
            {treat_lab: series_t[v], ref_lab: series_r[v]}, diffs[v])
        F.write_monthly_csv(
            os.path.join(tdir, f"monthly_flux_{v}.csv"),
            {treat_lab: series_t[v]["monthly"], ref_lab: series_r[v]["monthly"]})
    import json
    json.dump(provenance, open(os.path.join(tdir, "flux_variable_provenance.json"), "w"),
              indent=2, default=str)
    return paths


def tables(summary, outdir):
    tdir = os.path.join(outdir, "tables")
    os.makedirs(tdir, exist_ok=True)
    fr = summary["annual_flux_response"]
    rows = []
    for v in FLUX_PREF + XFER:
        if v not in fr:
            continue
        block = fr[v]
        row = [v]
        ok = True
        for y in YEARS:
            d = _yr(block, y)
            if not d or not d.get("available", True) or "diff_gC_m2" not in d:
                ok = False
                row.append("NA")
            else:
                row.append(f"{d['diff_gC_m2']:.6f}")
        cum = block.get("cumulative_diff_gC_m2")
        row.append("NA" if cum is None else f"{cum:.6f}")
        if not ok:
            row.append("hourly_unavailable")
        rows.append(row)
    P.write_csv(os.path.join(tdir, "annual_flux_delta.csv"),
                ["flux"] + [str(y) for y in YEARS] + ["cumulative", "note"], rows)

    am = summary["annual_mean_stocks"]["on_minus_off_by_year"]
    rows = []
    for y in YEARS:
        row = am[str(y)] if str(y) in am else am.get(y, {})
        rows.append([y] + [f"{row[v]:.6f}" if v in row else "NA" for v in STOCK])
    P.write_csv(os.path.join(tdir, "annual_mean_stock_delta.csv"),
                ["year"] + STOCK, rows)

    ev = summary["identified_events"]
    rows = []
    for key in ("tsoi_max_abs", "h2osoi_max_abs"):
        e = ev[key]
        rows.append([key, e["begin"], e["end"], e["layer_1based"], f"{e['depth_m']:.6f}",
                     f"{e['signed']:.6g}", f"{e['abs']:.6g}", e["on"], e["off"],
                     e["duration_hours"], e["duration_begin"], e["duration_end"]])
    P.write_csv(os.path.join(tdir, "identified_events.csv"),
                ["event", "begin", "end", "layer", "depth_m", "signed_diff", "abs_diff",
                 "treatment", "reference", "duration_hours", "duration_begin",
                 "duration_end"], rows)
    return tdir


def three_case_table(outdir):
    """Compact annual h0 means for OFF, LITR3-only, LITR3+SOIL3."""
    cases = [
        ("OFF", CAMP + "/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run",
         "ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC"),
        ("LITR3-only", CAMP + "/ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run",
         "ABBY_efc_on_06b_I20TRCNPRDCTCBC"),
        ("LITR3+SOIL3", CAMP + "/ABBY/efc_l3s3_on_06b2/ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC/run",
         "ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC"),
    ]
    vars_ = ["SR", "AR", "NPP", "GPP", "NEE", "ER", "HR", "LITR3_HR", "SOIL3_HR",
             "LITR3C", "SOIL3C", "TOTLITC", "TOTSOMC", "TOTSOMN"]
    from netCDF4 import Dataset
    import glob, cftime
    rows = []
    for lab, run, case in cases:
        for f in sorted(glob.glob(f"{run}/{case}.elm.h0.*.nc")):
            d = Dataset(f)
            t = d.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
            tb = np.asarray(d.variables[t.bounds][:], float)
            b = cftime.num2date(tb[-1, 0], u, c)
            e = cftime.num2date(tb[-1, 1], u, c)
            yr = L.averaging_year(b, e, START)
            if yr is None:
                d.close(); continue
            row = [lab, yr]
            for v in vars_:
                if v in d.variables:
                    row.append(f"{float(np.asarray(d.variables[v][:]).ravel()[-1]):.8g}")
                else:
                    row.append("NA")
            d.close()
            rows.append(row)
    path = os.path.join(outdir, "tables", "three_case_annual_h0.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    P.write_csv(path, ["case", "year"] + vars_, rows)
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--treatment-run", required=True)
    p.add_argument("--treatment-case", required=True)
    p.add_argument("--reference-run", required=True)
    p.add_argument("--reference-case", required=True)
    p.add_argument("--treatment-label", default="LITR3+SOIL3 ON")
    p.add_argument("--reference-label", default="OFF")
    p.add_argument("--forcing", default=CAMP + "/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc")
    p.add_argument("--summary", required=True)
    p.add_argument("--outdir", required=True)
    p.add_argument("--stats-out", required=True)
    p.add_argument("--three-case-table", action="store_true")
    a = p.parse_args()
    P.style()
    os.makedirs(a.outdir, exist_ok=True)
    summary = json.load(open(a.summary))
    if summary.get("validation_acceptance") != "PASS":
        print("Refusing to plot: validation_acceptance is",
              summary.get("validation_acceptance"))
        return 1
    issues = []
    on = L.load_stream(a.treatment_run, a.treatment_case, "h1", WANT, issues, "TREATMENT")
    off = L.load_stream(a.reference_run, a.reference_case, "h1", WANT, issues, "REFERENCE")
    if issues:
        print("load issues:", issues)
        return 1
    fkey, efc = L.load_forcing(a.forcing)
    zsoi = np.asarray(on["zsoi"][:NLEV], float)
    efold = ((summary.get("params") or {}).get("decomp_depth_efolding_treatment")
             or L.DECOMP_DEPTH_EFOLDING)
    depth = L.depth_factor(zsoi, efolding=efold)
    ks3 = L.ksec(L.K_S3)
    on_phys, _, _ = L.physical_records(on, start_ymd=START)
    off_phys, _, _ = L.physical_records(off, start_ymd=START)
    from analyze_efc_historical_06b2 import ensure_k_soil3
    kprov = summary.get("k_soil3_provenance") or {}
    # Never reconstruct a missing required treatment rate.
    ref_allow = bool((kprov.get("reference") or {}).get("allow_reconstruct"))
    if not ref_allow:
        ref_allow = any("K_SOIL3" not in rec["vars"] for rec in off_phys.values())
    ensure_k_soil3(off_phys, ks3, depth, {}, allow_reconstruct=ref_allow)
    daily, monthly = aggregate(on_phys, off_phys, fkey, efc, zsoi, ks3, depth)

    files = {}
    files["fig01"] = fig_efc_vs_tw(daily, zsoi, a.outdir, a.treatment_label, a.reference_label)
    files["fig02"] = fig_kpool(daily, zsoi, a.outdir, "k3_on", "k3_off",
                               r"$K_{\mathrm{LITR3}}$", "fig02_klitr3_rate")
    files["fig02s"] = fig_kpool(daily, zsoi, a.outdir, "ks_on", "ks_off",
                                r"$K_{\mathrm{SOIL3}}$", "fig02c_ksoil3_rate",
                                ref_recon=not daily["k_soil3_off_recorded"])
    files["fig02b"] = P.fig2b_klitr12(daily, zsoi, a.outdir)
    files["fig03"] = fig_fluxes(summary, a.outdir, a.treatment_label, a.reference_label)
    files["fig03b"] = fig_transfers(summary, a.outdir, a.treatment_label, a.reference_label)
    files["fig04"] = fig_stocks(summary, monthly, a.outdir, a.treatment_label, a.reference_label)
    files["fig05"] = fig_hydro(daily, summary["identified_events"], a.outdir)
    files["fig05b"] = P.fig5b_stats(summary, zsoi, a.outdir)
    ev = summary["identified_events"]
    tlab = f"Focused event: TSOI maximum |Δ| ({ev['tsoi_max_abs']['begin']})"
    hlab = f"Focused event: H2OSOI maximum |Δ| ({ev['h2osoi_max_abs']['begin']})"
    ref_ksoil3_recon = not daily["k_soil3_off_recorded"]
    files["fig06a"] = fig6_event(on_phys, off_phys, zsoi, ev["tsoi_max_abs"],
                                 tlab, "fig06a_event_tsoi", a.outdir,
                                 a.treatment_label, a.reference_label,
                                 ref_ksoil3_recon=ref_ksoil3_recon)
    files["fig06b"] = fig6_event(on_phys, off_phys, zsoi, ev["h2osoi_max_abs"],
                                 hlab, "fig06b_event_h2osoi", a.outdir,
                                 a.treatment_label, a.reference_label,
                                 ref_ksoil3_recon=ref_ksoil3_recon)

    inv_t = F.inventory_history(a.treatment_run, a.treatment_case, "h1")
    inv_r = F.inventory_history(a.reference_run, a.reference_case, "h1")
    inv_t_h0 = F.inventory_history(a.treatment_run, a.treatment_case, "h0")
    inv_r_h0 = F.inventory_history(a.reference_run, a.reference_case, "h0")
    plot_vars, unavail = F.choose_plot_vars(inv_t, inv_r)
    # Keep CORE first, then extras that both streams record hourly.
    core_first = [v for v in F.PREFERRED if v in plot_vars]
    extras = [v for v in plot_vars if v not in core_first]
    plot_vars = core_first + extras
    series_t = {v: F.series_for_case(on_phys, inv_t, v) for v in plot_vars}
    series_r = {v: F.series_for_case(off_phys, inv_r, v) for v in plot_vars}
    diffs = {v: F.pair_diff(series_t[v], series_r[v]) for v in plot_vars}
    flux_prov = {
        "treatment_h1": inv_t, "reference_h1": inv_r,
        "treatment_h0": inv_t_h0, "reference_h0": inv_r_h0,
        "sr_treatment": F.sr_definition(inv_t),
        "sr_reference": F.sr_definition(inv_r),
        "hourly_plot_vars": plot_vars,
        "hourly_unavailable": unavail,
        "rolling_mean": {
            "window_days": F.ROLL_WINDOW, "centered": True,
            "left_days": F.ROLL_LEFT, "right_days": F.ROLL_RIGHT,
            "incomplete_edges": "missing",
            "nan_in_window": "missing",
        },
        "assignment": "beginning_of_interval",
        "calendar": "noleap",
        "init_boundary": "excluded",
        "units": "g C m^-2 day^-1 from verified gC/m^2/s × interval duration",
        "nee_sign": "ELM convention (negative = net C uptake)",
        "crosscheck": {v: series_t[v]["crosscheck"] for v in plot_vars},
        "note": ("Hourly-derived daily/monthly products only. Annual h0 mean × "
                 "duration is not expanded into daily values. Nested HR "
                 "components are not summed as independent fluxes."),
    }
    if plot_vars:
        files["fig08a"] = fig08a_daily_abs(
            series_t, series_r, plot_vars, a.outdir,
            a.treatment_label, a.reference_label)
        files["fig08b"] = fig08b_daily_diff(
            diffs, plot_vars, a.outdir, a.treatment_label, a.reference_label)
        _export_flux_products(a.outdir, a.treatment_label, a.reference_label,
                              series_t, series_r, diffs, plot_vars, flux_prov)

    tdir = tables(summary, a.outdir)
    three = None
    if a.three_case_table:
        parent = os.path.dirname(a.outdir)
        three = three_case_table(parent)
        fig09 = _fig09_from_cases(
            parent,
            phys_by_label={"LITR3+SOIL3 ON": on_phys, "OFF": off_phys})
        if fig09:
            files.update(fig09)
    stats = {
        "phase": "06B2",
        "pair_name": summary.get("pair_name"),
        "delta_definition": summary.get("delta_definition"),
        "treatment_label": a.treatment_label,
        "reference_label": a.reference_label,
        "k_soil3_provenance": summary.get("k_soil3_provenance"),
        "validation_acceptance": summary["validation_acceptance"],
        "identified_events": {
            k: {kk: ev[k][kk] for kk in ev[k] if kk != "series_peak_layer"}
            for k in ("tsoi_max_abs", "h2osoi_max_abs")
        },
        "unavailable_hourly_flux_contrasts": summary.get("unavailable_hourly_flux_contrasts"),
        "flux_time_series": {
            "hourly_plot_vars": plot_vars,
            "hourly_unavailable": unavail,
            "sr": flux_prov.get("sr_treatment"),
        },
        "endpoint_sampling": (summary.get("endpoint_stocks") or {}).get("sampling"),
        "restart_dates_available": (summary.get("endpoint_stocks") or {}).get(
            "restart_dates_available"),
        "figure_files": {k: list(v) for k, v in files.items()},
        "tables_dir": tdir,
        "three_case_table": three,
        "note": "Potential coefficients (K_*) are labeled separately from realized HR/transfer fluxes.",
    }
    json.dump(stats, open(a.stats_out, "w"), indent=2, default=str)
    print("WROTE", a.outdir)
    for k, (png, pdf) in files.items():
        print(" ", k, png)
    print("STATS", a.stats_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
