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

FLUX_PREF = ["GPP", "ER", "HR", "LITR3_HR", "SOIL3_HR", "NEE"]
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
        "LITR3C", "SOIL3C", "LITR3_HR", "SOIL3_HR", "HR",
        "TOTSOMC", "TOTSOMN", "TOTLITC", "GPP", "NEE", "ER"] + XFER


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
    fig, axes = plt.subplots(2, 1, figsize=(8.8, 6.6),
                             gridspec_kw={"height_ratios": [1.35, 1], "hspace": 0.32})
    ax = axes[0]
    width = 0.13
    colors = {"GPP": "#1b9e77", "ER": "#d95f02", "HR": "#7570b3",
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
    ax.legend(loc="upper right", ncol=6, frameon=False)
    note = ("LITR3_HR and SOIL3_HR are components of HR; not stacked with HR. "
            "Missing hourly contrasts are omitted (see annual h0 table).")
    ax.text(0.01, 0.98, note, transform=ax.transAxes, va="top", ha="left", fontsize=7.5)

    ax = axes[1]
    for v in plotted:
        vals = [_yr(fr[v], y)["diff_gC_m2"] for y in years]
        ax.plot(years, np.cumsum(vals), marker="o", ms=4, color=colors[v], lw=1.4, label=v)
    ax.axhline(0, color=ZERO_C, lw=0.7)
    ax.set_ylabel(r"Cumulative $\Delta$ (g C m$^{-2}$)")
    ax.set_xlabel("Year (noleap)")
    ax.set_xticks(years)
    ax.legend(loc="best", ncol=6, frameon=False)
    ax.set_title("Cumulative treatment−reference (end of each year)")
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
    fig.suptitle("Stocks: monthly means vs annual means (circles) and "
                 "boundary-hour means (squares). Restart states are instantaneous endpoints.",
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
               treat_lab, ref_lab, pad_hours=36):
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
        ax.plot(x, series[v]["off"], color=OFF_C, lw=1.1, label=ref_lab)
        ax.plot(x, series[v]["on"], color=ON_C, lw=1.1, label=treat_lab)
        ax.axvline(t0, color="k", lw=0.7, ls="--")
        ax.axvspan(dur_lo, dur_hi, color="#f0e442", alpha=0.25, lw=0)
        ax.set_ylabel(f"{v}\n({units[v]})")
        if v in ("K_LITR3", "K_SOIL3"):
            ax.ticklabel_format(axis="y", style="sci", scilimits=(-4, 4))
        if v == vars_[0]:
            ax.legend(loc="upper right", ncol=2, frameon=False)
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
    vars_ = ["GPP", "NEE", "ER", "HR", "LITR3_HR", "SOIL3_HR",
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
    depth = L.depth_factor(zsoi)
    ks3 = L.ksec(L.K_S3)
    on_phys, _, _ = L.physical_records(on, start_ymd=START)
    off_phys, _, _ = L.physical_records(off, start_ymd=START)
    from analyze_efc_historical_06b2 import ensure_k_soil3
    ensure_k_soil3(on_phys, ks3, depth, {})
    ensure_k_soil3(off_phys, ks3, depth, {})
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
    files["fig06a"] = fig6_event(on_phys, off_phys, zsoi, ev["tsoi_max_abs"],
                                 tlab, "fig06a_event_tsoi", a.outdir,
                                 a.treatment_label, a.reference_label)
    files["fig06b"] = fig6_event(on_phys, off_phys, zsoi, ev["h2osoi_max_abs"],
                                 hlab, "fig06b_event_h2osoi", a.outdir,
                                 a.treatment_label, a.reference_label)
    tdir = tables(summary, a.outdir)
    three = three_case_table(os.path.dirname(a.outdir)) if a.three_case_table else None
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
