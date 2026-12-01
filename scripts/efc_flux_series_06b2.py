#!/usr/bin/env python3
"""Phase 06B2 carbon-flux time series from existing history.

Daily totals from hourly (or native postprocessed hourly) records only.
Annual h0 mean × duration is labeled separately and is never expanded into
hourly or daily series. Nested respiration components are not summed as
independent fluxes.
"""
from __future__ import annotations
import csv, glob, os
from collections import OrderedDict

import numpy as np
import cftime
from netCDF4 import Dataset

import efc_hist_lib as L

START = (2019, 1, 1)
STOP = (2025, 1, 1)
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
MD = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
NDAY = 2190
HOURS_PER_DAY = 24
NHOUR = NDAY * HOURS_PER_DAY  # 52560 physical hours, 2019-01-01 through 2024-12-31
ROLL_WINDOW = 30
# Centered even window: 14 days before, the day, 15 days after (pandas-like).
ROLL_LEFT = ROLL_WINDOW // 2 - 1   # 14
ROLL_RIGHT = ROLL_WINDOW - ROLL_LEFT - 1  # 15
INTEGRAL_RTOL = 1.0e-8
INTEGRAL_ATOL = 1.0e-6  # gC m-2 yr-1

CORE = ["SR", "HR", "GPP", "NEE", "ER"]
PREFERRED = ["SR", "HR", "GPP", "NEE", "ER", "AR", "NPP", "LITR3_HR", "SOIL3_HR"]
ALSO_INVENTORY = [
    "LITR1_HR", "LITR2_HR", "CWDC_HR",
    "SOIL1_HR", "SOIL2_HR", "SOIL4_HR",
    "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C",
]
KNOWN_RATE_UNITS = {
    "gc/m2/s", "gc/m^2/s", "gcm-2s-1", "g c m-2 s-1", "g c/m^2/s",
}


def ymd_index(y, m, d):
    return (y - START[0]) * 365 + sum(MD[:m]) + d - 1


def index_ymd(i):
    y = START[0] + i // 365
    rem = i % 365
    m = 1
    while rem >= MD[m]:
        rem -= MD[m]
        m += 1
    return y, m, rem + 1


def noleap_days_in_month(y, m):
    return MD[m]


def hour_index(y, m, d, h):
    return ymd_index(y, m, d) * HOURS_PER_DAY + int(h)


def index_hour(i):
    di, h = divmod(int(i), HOURS_PER_DAY)
    y, m, d = index_ymd(di)
    return y, m, d, h


def hour_axis():
    return [index_hour(i) for i in range(NHOUR)]


def _norm_units(units):
    if units is None:
        return None
    u = units.strip().lower().replace(" ", "").replace("^", "")
    u = u.replace("**", "")
    return u


def is_gc_m2_s(units):
    u = _norm_units(units)
    if u is None:
        return False
    return u in KNOWN_RATE_UNITS or u == "gc/m2/s"


def inventory_history(rundir, case, stream="h1"):
    """Record variables, units, averaging, dimensions, and temporal coverage."""
    files = sorted(glob.glob(os.path.join(rundir, f"{case}.elm.{stream}.*.nc")))
    rec = {
        "rundir": rundir, "case": case, "stream": stream,
        "n_files": len(files), "variables": {}, "available": False,
    }
    if not files:
        rec["reason"] = "no files"
        return rec
    d = Dataset(files[0])
    t = d.variables["time"]
    rec["calendar"] = getattr(t, "calendar", None)
    rec["time_units"] = getattr(t, "units", None)
    rec["dims"] = {k: len(v) for k, v in d.dimensions.items()}
    names = CORE + PREFERRED + ALSO_INVENTORY
    seen = set()
    for v in names:
        if v in seen:
            continue
        seen.add(v)
        if v not in d.variables:
            rec["variables"][v] = {"present": False}
            continue
        var = d.variables[v]
        rec["variables"][v] = {
            "present": True,
            "units": getattr(var, "units", None),
            "long_name": getattr(var, "long_name", None),
            "cell_methods": getattr(var, "cell_methods", None),
            "dimensions": tuple(var.dimensions),
            "ndim": int(var.ndim),
            "is_gc_m2_s": is_gc_m2_s(getattr(var, "units", None)),
        }
    d.close()
    rec["available"] = True
    rec["first_file"] = os.path.basename(files[0])
    rec["last_file"] = os.path.basename(files[-1])
    return rec


def _complete_day_mask(n_hours):
    return n_hours == HOURS_PER_DAY


def daily_from_phys(phys, var, units, start=START, stop=STOP):
    """Integrate hourly rates to daily gC m^-2 day^-1.

    Beginning-of-interval assignment, noleap, init-boundary already excluded
    from `phys`. Incomplete days are NaN (not zero).
    """
    n = NDAY
    tot = np.zeros(n)
    hours = np.zeros(n, dtype=int)
    present = False
    if not is_gc_m2_s(units):
        return {
            "var": var, "available": False,
            "reason": f"units {units!r} are not verified gC/m^2/s",
            "values": np.full(n, np.nan),
            "n_hours": hours, "complete": np.zeros(n, dtype=bool),
            "units_out": "g C m^-2 day^-1",
            "source": "hourly_duration_integral",
        }
    expected = L.expected_hourly_keys(start, stop)
    for k in expected:
        if k not in phys:
            continue
        rec = phys[k]
        if var not in rec["vars"]:
            continue
        present = True
        b = rec["begin"]
        di = ymd_index(b.year, b.month, b.day)
        if di < 0 or di >= n:
            continue
        dur = (rec["end"] - rec["begin"]).total_seconds()
        tot[di] += float(np.atleast_1d(rec["vars"][var]).ravel()[0]) * dur
        hours[di] += 1
    complete = _complete_day_mask(hours)
    values = np.full(n, np.nan)
    values[complete] = tot[complete]
    return {
        "var": var, "available": bool(present and complete.any()),
        "values": values, "n_hours": hours, "complete": complete,
        "n_complete_days": int(complete.sum()),
        "n_incomplete_days": int((~complete).sum()),
        "units_out": "g C m^-2 day^-1",
        "units_in": units,
        "source": "hourly_duration_integral",
        "assignment": "beginning_of_interval",
        "calendar": "noleap",
        "reason": None if present else f"{var} absent from hourly records",
    }


def hourly_from_phys(phys, var, units, start=START, stop=STOP):
    """One value per physical hour: recorded mean rate × interval duration.

    Units out are g C m^-2 h^-1 (the hour integral). Missing hours are NaN,
    not zero. Init-boundary records are already excluded from `phys`.
    """
    n = NHOUR
    values = np.full(n, np.nan)
    present = np.zeros(n, dtype=bool)
    if not is_gc_m2_s(units):
        return {
            "var": var, "available": False,
            "reason": f"units {units!r} are not verified gC/m^2/s",
            "values": values, "present": present,
            "units_out": "g C m^-2 h^-1",
            "source": "hourly_duration_integral",
        }
    expected = L.expected_hourly_keys(start, stop)
    n_got = 0
    for k in expected:
        if k not in phys or var not in phys[k]["vars"]:
            continue
        rec = phys[k]
        b = rec["begin"]
        hi = hour_index(b.year, b.month, b.day, b.hour)
        if hi < 0 or hi >= n:
            continue
        dur = (rec["end"] - rec["begin"]).total_seconds()
        values[hi] = float(np.atleast_1d(rec["vars"][var]).ravel()[0]) * dur
        present[hi] = True
        n_got += 1
    return {
        "var": var, "available": n_got > 0,
        "values": values, "present": present, "n_hours": n_got,
        "n_expected": len(expected),
        "units_out": "g C m^-2 h^-1",
        "units_in": units,
        "source": "hourly_duration_integral",
        "assignment": "beginning_of_interval",
        "calendar": "noleap",
        "reason": None if n_got else f"{var} absent from hourly records",
    }


def hourly_sums_match_daily(hourly, daily, rtol=INTEGRAL_RTOL, atol=INTEGRAL_ATOL):
    """Sum of 24 hourly integrals equals the daily total on complete days."""
    hv = np.asarray(hourly["values"], float)
    dv = np.asarray(daily["values"], float)
    ok_days = 0
    bad = 0
    max_abs = 0.0
    for di in range(NDAY):
        if not daily["complete"][di] or not np.isfinite(dv[di]):
            continue
        sl = hv[di * HOURS_PER_DAY:(di + 1) * HOURS_PER_DAY]
        if sl.size != HOURS_PER_DAY or not np.isfinite(sl).all():
            bad += 1
            continue
        ad = abs(float(sl.sum()) - float(dv[di]))
        max_abs = max(max_abs, ad)
        if ad > atol + rtol * abs(dv[di]):
            bad += 1
        else:
            ok_days += 1
    return {
        "ok": bad == 0 and ok_days > 0,
        "n_complete_days_checked": ok_days + bad,
        "n_mismatch": bad, "n_match": ok_days, "max_abs_gC_m2": max_abs,
        "rtol": rtol, "atol": atol,
    }


def rolling_mean_centered(values, window=ROLL_WINDOW, left=ROLL_LEFT, right=ROLL_RIGHT):
    """Centered full-window rolling mean; incomplete edge windows are NaN.

    For window=30: mean of values[i-14 : i+15] inclusive (14 before, day,
    15 after). Any NaN in the window leaves the output missing.
    """
    x = np.asarray(values, float)
    n = x.size
    out = np.full(n, np.nan)
    w = left + right + 1
    if w != window:
        raise ValueError(f"left+right+1={w} != window={window}")
    for i in range(n):
        lo = i - left
        hi = i + right
        if lo < 0 or hi >= n:
            continue
        sl = x[lo:hi + 1]
        if sl.size != window or not np.isfinite(sl).all():
            continue
        out[i] = float(sl.mean())
    return out


def monthly_from_daily(daily, start=START, stop=STOP):
    """Monthly mean daily flux = monthly integral / n complete physical days."""
    values = np.asarray(daily["values"], float)
    complete = np.asarray(daily["complete"], bool)
    months = []
    y0, m0 = start[0], start[1]
    y1 = stop[0] if (stop[1], stop[2]) != (1, 1) else stop[0] - 1
    m_end = 12 if (stop[1], stop[2]) == (1, 1) else stop[1]
    y, m = y0, m0
    while (y, m) <= (y1, m_end if y == y1 else 12):
        nd = noleap_days_in_month(y, m)
        idxs = [ymd_index(y, m, d) for d in range(1, nd + 1)]
        idxs = [i for i in idxs if 0 <= i < values.size]
        ok = [i for i in idxs if complete[i] and np.isfinite(values[i])]
        row = {
            "year": y, "month": m, "n_calendar_days": nd,
            "n_complete_days": len(ok),
            "available": len(ok) > 0,
            "mean_daily_gC_m2_d": None,
            "integral_gC_m2": None,
        }
        if ok:
            integ = float(np.sum(values[ok]))
            row["integral_gC_m2"] = integ
            row["mean_daily_gC_m2_d"] = integ / float(len(ok))
        months.append(row)
        m += 1
        if m > 12:
            m = 1
            y += 1
    return {
        "var": daily["var"],
        "source": "monthly_integral_over_complete_physical_days",
        "units_mean": "g C m^-2 day^-1",
        "units_integral": "g C m^-2 month^-1",
        "months": months,
    }


def annual_from_daily(daily):
    out = {}
    for yr in YEARS:
        idxs = [ymd_index(yr, 1, 1) + k for k in range(365)]
        ok = [i for i in idxs if daily["complete"][i] and np.isfinite(daily["values"][i])]
        if not ok:
            out[yr] = {"available": False, "reason": "no complete days"}
            continue
        integ = float(np.sum(daily["values"][ok]))
        out[yr] = {
            "available": True, "source": "sum_of_complete_daily_totals",
            "n_complete_days": len(ok),
            "total_gC_m2": integ,
            "mean_daily_gC_m2_d": integ / float(len(ok)),
        }
    return out


def annual_from_hourly_phys(phys, var):
    out = {}
    for yr in YEARS:
        tot = 0.0
        n = 0
        for rec in phys.values():
            if L.physical_year(rec["begin"], rec["end"]) != yr:
                continue
            if var not in rec["vars"]:
                continue
            dur = (rec["end"] - rec["begin"]).total_seconds()
            tot += float(np.atleast_1d(rec["vars"][var]).ravel()[0]) * dur
            n += 1
        if n == 0:
            out[yr] = {"available": False, "reason": "no hourly records"}
        else:
            out[yr] = {
                "available": True, "source": "hourly_duration_integral",
                "n_hours": n, "total_gC_m2": tot,
            }
    return out


def crosscheck_integrals(daily, phys, var, rtol=INTEGRAL_RTOL, atol=INTEGRAL_ATOL):
    """Daily/monthly integrals vs annual hourly-derived totals."""
    ann_d = annual_from_daily(daily)
    ann_h = annual_from_hourly_phys(phys, var)
    months = monthly_from_daily(daily)["months"]
    rows = []
    ok_all = True
    for yr in YEARS:
        drow = ann_d.get(yr, {})
        hrow = ann_h.get(yr, {})
        msum = sum(m["integral_gC_m2"] for m in months
                   if m["year"] == yr and m.get("integral_gC_m2") is not None)
        d_tot = drow.get("total_gC_m2")
        h_tot = hrow.get("total_gC_m2")
        d_ok = drow.get("available") and hrow.get("available")
        if d_ok:
            adh = abs(d_tot - h_tot)
            amh = abs(msum - h_tot)
            match_d = adh <= atol + rtol * abs(h_tot)
            match_m = amh <= atol + rtol * abs(h_tot)
        else:
            adh = amh = None
            match_d = match_m = None
            if drow.get("available") or hrow.get("available"):
                ok_all = False
        if d_ok and not (match_d and match_m):
            ok_all = False
        rows.append({
            "year": yr,
            "daily_total_gC_m2": d_tot,
            "monthly_sum_gC_m2": msum if drow.get("available") else None,
            "hourly_annual_gC_m2": h_tot,
            "abs_daily_minus_hourly": adh,
            "abs_monthly_minus_hourly": amh,
            "match_daily": match_d,
            "match_monthly": match_m,
        })
    return {"var": var, "ok": ok_all, "rtol": rtol, "atol": atol, "years": rows}


def pair_diff(treat, ref):
    """Treatment minus reference on complete matched days only."""
    a = np.asarray(treat["values"], float)
    b = np.asarray(ref["values"], float)
    ok = treat["complete"] & ref["complete"] & np.isfinite(a) & np.isfinite(b)
    diff = np.full_like(a, np.nan)
    diff[ok] = a[ok] - b[ok]
    return {
        "var": treat["var"],
        "values": diff,
        "complete": ok,
        "n_matched_days": int(ok.sum()),
        "rolling30": rolling_mean_centered(diff),
        "source": "treatment_minus_reference_complete_matched_days",
    }


def series_for_case(phys, inventory_h1, var):
    meta = (inventory_h1.get("variables") or {}).get(var, {})
    if not meta.get("present"):
        return {
            "var": var, "available": False, "reason": f"{var} absent from h1",
            "values": np.full(NDAY, np.nan),
            "complete": np.zeros(NDAY, dtype=bool),
            "n_hours": np.zeros(NDAY, dtype=int),
            "source": None, "units_out": "g C m^-2 day^-1",
        }
    if not meta.get("is_gc_m2_s"):
        return {
            "var": var, "available": False,
            "reason": f"{var} units {meta.get('units')!r} not verified gC/m^2/s",
            "values": np.full(NDAY, np.nan),
            "complete": np.zeros(NDAY, dtype=bool),
            "n_hours": np.zeros(NDAY, dtype=int),
            "source": None, "units_out": "g C m^-2 day^-1",
            "long_name": meta.get("long_name"),
        }
    rec = daily_from_phys(phys, var, meta.get("units"))
    rec["long_name"] = meta.get("long_name")
    rec["cell_methods"] = meta.get("cell_methods")
    rec["inventory"] = meta
    rec["monthly"] = monthly_from_daily(rec)
    rec["annual_daily"] = annual_from_daily(rec)
    rec["crosscheck"] = crosscheck_integrals(rec, phys, var)
    rec["rolling30"] = rolling_mean_centered(rec["values"])
    return rec


def choose_plot_vars(*inventories):
    """Intersection of hourly-available CORE/PREFERRED fields across cases."""
    order = list(dict.fromkeys(PREFERRED + ALSO_INVENTORY))
    chosen = []
    unavailable = OrderedDict()
    for v in order:
        ok = True
        reasons = {}
        for inv in inventories:
            meta = (inv.get("variables") or {}).get(v, {})
            if not meta.get("present"):
                ok = False
                reasons[inv.get("case")] = "absent_h1"
            elif not meta.get("is_gc_m2_s"):
                ok = False
                reasons[inv.get("case")] = f"units:{meta.get('units')}"
        if ok:
            chosen.append(v)
        else:
            unavailable[v] = reasons
    return chosen, unavailable


def write_daily_csv(path, dates, series_by_case, diffs=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cases = list(series_by_case)
    var = None
    for rec in series_by_case.values():
        var = rec["var"]
        break
    header = ["date", "year", "month", "day", "complete"]
    for c in cases:
        header += [f"{c}_gC_m2_d", f"{c}_n_hours"]
    if diffs is not None:
        header += ["diff_treat_minus_ref", "rolling30_centered"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for i, (y, m, d) in enumerate(dates):
            complete = all(series_by_case[c]["complete"][i] for c in cases)
            row = [f"{y:04d}-{m:02d}-{d:02d}", y, m, d, int(complete)]
            for c in cases:
                val = series_by_case[c]["values"][i]
                nh = series_by_case[c]["n_hours"][i]
                row += ["" if not np.isfinite(val) else f"{val:.10g}", int(nh)]
            if diffs is not None:
                dv = diffs["values"][i]
                rv = diffs["rolling30"][i]
                row += ["" if not np.isfinite(dv) else f"{dv:.10g}",
                        "" if not np.isfinite(rv) else f"{rv:.10g}"]
            w.writerow(row)
    return path


def write_monthly_csv(path, monthly_by_case):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cases = list(monthly_by_case)
    header = ["year", "month", "n_calendar_days"]
    for c in cases:
        header += [f"{c}_n_complete_days", f"{c}_mean_daily_gC_m2_d",
                   f"{c}_integral_gC_m2"]
    months = monthly_by_case[cases[0]]["months"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for i, m0 in enumerate(months):
            row = [m0["year"], m0["month"], m0["n_calendar_days"]]
            for c in cases:
                m = monthly_by_case[c]["months"][i]
                md = m.get("mean_daily_gC_m2_d")
                integ = m.get("integral_gC_m2")
                row += [m["n_complete_days"],
                        "" if md is None else f"{md:.10g}",
                        "" if integ is None else f"{integ:.10g}"]
            w.writerow(row)
    return path


def date_axis():
    return [index_ymd(i) for i in range(NDAY)]


def write_hourly_csv(path, hours, series_by_case):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cases = list(series_by_case)
    header = ["datetime", "year", "month", "day", "hour", "present"]
    for c in cases:
        header.append(f"{c}_gC_m2_h")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for i, (y, m, d, h) in enumerate(hours):
            present = all(series_by_case[c]["present"][i] for c in cases)
            row = [f"{y:04d}-{m:02d}-{d:02d}T{h:02d}:00:00", y, m, d, h, int(present)]
            for c in cases:
                val = series_by_case[c]["values"][i]
                row.append("" if not np.isfinite(val) else f"{val:.10g}")
            w.writerow(row)
    return path


def sr_definition(inventory_h1):
    meta = (inventory_h1.get("variables") or {}).get("SR", {})
    return {
        "present_hourly": bool(meta.get("present")),
        "units": meta.get("units"),
        "long_name": meta.get("long_name"),
        "cell_methods": meta.get("cell_methods"),
        "note": (
            "SR is total soil respiration (HR + root respiration) when that "
            "long_name is recorded. HR is not substituted for SR."
        ),
    }
