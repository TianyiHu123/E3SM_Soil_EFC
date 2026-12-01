#!/usr/bin/env python3
"""Shared EFC analysis helpers (Phase 04D closeout + Phase 05 / 05b).

Robust ELM history reading keyed by FULL decoded interval bounds (incl. seconds,
noleap calendar) across ALL files for a stream, with explicit identification of
the initialization-boundary record from the configured start time, duplicate/gap
detection, complete (begin, end, duration) hourly coverage, and the daily/layer
lignin-rate reconstruction.
"""
from __future__ import annotations
import datetime as dt
import glob, os
import numpy as np, cftime
from netCDF4 import Dataset

FILL = 1.0e36
NLEV = 10
DT = 3600.0                    # s (ATM_NCPL=24)
CAL = "noleap"

# effective decomposition parameters (clm_params_c211124.nc) + config
K_L1 = 1.20397280432594
K_L2 = 0.0725706928348355
K_L3 = 0.0140989243795016
# k_s3 from the same clm_params_c211124.nc file as K_L*; verified by
# read_cn_decomp_params. Do not use as a substitute for k_l3.
K_S3 = 0.0014009809156281
DECOMP_DEPTH_EFOLDING = 0.33   # m
DEFAULT_PARAMFILE = (
    "/global/cfs/cdirs/e3sm/inputdata/lnd/clm2/paramdata/clm_params_c211124.nc"
)

LAYER_VARS  = {"K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR","TSOI","H2OSOI"}
COLUMN_VARS = {"LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TOTLITC","GPP","NPP","NEE","ER"}

# Single-site vegetated column in these ELM restarts (remaining columns unused).
RESTART_ACTIVE_COL = 0


def ksec(k_cn, dt_s=DT):
    """Per-second base-rate factor exactly as the model computes it."""
    return (1.0 - np.exp(-k_cn * dt_s / 86400.0)) / dt_s


def read_cn_decomp_params(path=None):
    """Read CN/CTC base rates and shared depth e-folding from a parameter NetCDF."""
    path = path or DEFAULT_PARAMFILE
    d = Dataset(path)
    out = {}
    for name in ("k_l1", "k_l2", "k_l3", "k_s1", "k_s2", "k_s3", "k_s4",
                 "decomp_depth_efolding"):
        if name not in d.variables:
            raise KeyError(f"{name} missing from {path}")
        out[name] = float(np.asarray(d.variables[name][:]).ravel()[0])
    d.close()
    return out


def verify_hist_lib_k_params(path=None, rtol=1.0e-12):
    """Confirm library constants match the effective parameter file."""
    p = read_cn_decomp_params(path)
    checks = {
        "k_l1": (K_L1, p["k_l1"]),
        "k_l2": (K_L2, p["k_l2"]),
        "k_l3": (K_L3, p["k_l3"]),
        "k_s3": (K_S3, p["k_s3"]),
        "decomp_depth_efolding": (DECOMP_DEPTH_EFOLDING, p["decomp_depth_efolding"]),
    }
    mismatch = {k: v for k, v in checks.items()
                if abs(v[0] - v[1]) > rtol * max(1.0, abs(v[1]))}
    return {"path": path or DEFAULT_PARAMFILE, "params": p,
            "ok": not mismatch, "mismatch": mismatch}


def _decode_bounds(ds):
    t = ds.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
    tb = np.asarray(ds.variables[t.bounds][:], float)
    beg = [cftime.num2date(tb[i,0],u,c) for i in range(tb.shape[0])]
    end = [cftime.num2date(tb[i,1],u,c) for i in range(tb.shape[0])]
    return beg, end, c


def ikey(d):
    return (d.year,d.month,d.day,d.hour,d.minute,d.second)


def cf_dt(ymd, hour=0, calendar=CAL):
    y,m,d = ymd
    return cftime.datetime(y,m,d,hour,0,0,calendar=calendar)


def interval_duration_s(rec):
    return float((rec["end"] - rec["begin"]).total_seconds())


def physical_year(begin, end):
    """Assign an interval to the physical year of its begin bound (noleap).

    The final historical hour 2024-12-31 23:00 → 2025-01-01 00:00 is year 2024.
    """
    return begin.year


def averaging_year(begin, end, start_ymd, calendar=CAL):
    """Physical year of an annual-mean history record, or None if init output.

    Initialization output ends at the configured start instant. An annual-mean
    record spanning Y-01-01 → (Y+1)-01-01 is labeled year Y (the year averaged),
    not the upper bound (Y+1)-01-01.
    """
    start = cf_dt(start_ymd, calendar=calendar)
    if ikey(end) == ikey(start):
        return None
    return begin.year


def expected_hourly_keys(start_ymd, stop_ymd, calendar=CAL):
    """Complete physical (begin, end) hourly schedule, start inclusive as first
    interval begin, stop exclusive as last interval end. noleap."""
    t0 = cf_dt(start_ymd, calendar=calendar)
    t1 = cf_dt(stop_ymd, calendar=calendar)
    keys = []
    cur = t0
    while cur < t1:
        nxt = cur + dt.timedelta(hours=1)
        keys.append((ikey(cur), ikey(nxt)))
        cur = nxt
    return keys


def load_stream(run, case, stream, want_vars, issues, tag):
    """Load ALL files for a stream; return records keyed by (begin_key,end_key).

    records[key] = {"begin":dt,"end":dt,"vars":{v: array(10,) or scalar}}
    Also returns calendar, dims, levgrnd/levdcmp, and flags duplicates.
    Duplicate/conflicting intervals are recorded in `issues` and skipped after
    the first occurrence (the first value is kept).
    """
    files = sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc")))
    if not files:
        issues.append(f"{tag}:{stream} no files"); return None
    recs = {}; cal=None; dims=None; zsoi=None; dups=[]
    for f in files:
        d = Dataset(f)
        beg, end, c = _decode_bounds(d)
        if cal is None:
            cal = c
            dims = {k: len(v) for k,v in d.dimensions.items() if k!="time"}
            for zc in ("levgrnd","levdcmp"):
                if zc in d.variables: zsoi = np.asarray(d.variables[zc][:],float); break
        cache = {}
        for v in want_vars:
            if v in d.variables:
                x = np.asarray(d.variables[v][:], float)
                cache[v] = x
        for i in range(len(beg)):
            k = (ikey(beg[i]), ikey(end[i]))
            if k in recs:
                dups.append(k); continue
            vv = {}
            for v, x in cache.items():
                if x.ndim == 3:   vv[v] = x[i, :NLEV, 0]       # (lev,col) layer var
                elif x.ndim == 2: vv[v] = float(x[i, 0])       # (col,) column var
                else:             vv[v] = x[i]
            recs[k] = {"begin":beg[i], "end":end[i], "vars":vv}
        d.close()
    if dups:
        issues.append(f"{tag}:{stream} {len(dups)} duplicate interval(s) e.g. {dups[0]}")
    return {"files":files, "recs":recs, "calendar":cal, "dims":dims, "zsoi":zsoi,
            "n_duplicate_intervals": len(dups)}


def physical_records(stream_obj, start_ymd=None, calendar=CAL):
    """Split records into physical intervals and initialization-boundary output.

    When `start_ymd` is given, initialization output is the record whose END
    equals the configured start instant. Otherwise (legacy) the earliest END
    instant is treated as the init boundary.
    """
    recs = stream_obj["recs"]
    if start_ymd is not None:
        init_end = ikey(cf_dt(start_ymd, calendar=calendar))
    else:
        ends = sorted({k[1] for k in recs})
        init_end = ends[0]
    phys = {k:v for k,v in recs.items() if k[1] != init_end}
    init = {k:v for k,v in recs.items() if k[1] == init_end}
    return phys, init, init_end


def coverage_check(phys, start_ymd, stop_ymd, issues, tag, dt_s=DT):
    """Require the complete expected (begin, end) hourly schedule and duration.

    Physical intervals must match the noleap hourly keys from start to stop and
    each retained record must have duration `dt_s` seconds.
    """
    expected = expected_hourly_keys(start_ymd, stop_ymd)
    exp_set = set(expected)
    got = set(phys)
    missing = sorted(exp_set - got)
    extra = sorted(got - exp_set)
    bad_dur = []
    for k, rec in phys.items():
        dur = interval_duration_s(rec)
        if abs(dur - dt_s) > 1e-6:
            bad_dur.append((k, dur))
    if missing:
        issues.append(f"{tag} coverage MISSING {len(missing)} hourly intervals e.g. {missing[0]}")
    if extra:
        issues.append(f"{tag} coverage EXTRA {len(extra)} intervals e.g. {extra[0]}")
    if bad_dur:
        issues.append(f"{tag} coverage BAD_DURATION {len(bad_dur)} intervals e.g. {bad_dur[0]}")
    complete = (len(missing)==0 and len(extra)==0 and len(bad_dur)==0)
    return {"expected_physical_hours": len(expected),
            "got_physical": len(phys),
            "n_missing": len(missing),
            "n_extra": len(extra),
            "n_bad_duration": len(bad_dur),
            "complete": complete}


def matched_coverage(phys_a, phys_b, issues, tag="ON/OFF"):
    """Require identical physical (begin, end) keys for the compared runs."""
    only_a = sorted(set(phys_a) - set(phys_b))
    only_b = sorted(set(phys_b) - set(phys_a))
    if only_a:
        issues.append(f"{tag} only in first run: {len(only_a)} e.g. {only_a[0]}")
    if only_b:
        issues.append(f"{tag} only in second run: {len(only_b)} e.g. {only_b[0]}")
    return {"n_shared": len(set(phys_a) & set(phys_b)),
            "n_only_first": len(only_a), "n_only_second": len(only_b),
            "complete": not only_a and not only_b}


def missing_required_vars(phys, want_vars, issues, tag):
    """Fail if any physical record lacks a required scientific variable."""
    missing = {}
    for k, rec in phys.items():
        for v in want_vars:
            if v not in rec["vars"]:
                missing.setdefault(v, 0)
                missing[v] += 1
    if missing:
        issues.append(f"{tag} missing required fields: {missing}")
    return missing


def exact_array_compare(phys_a, phys_b, keys, want_vars, issues, tag):
    """Exact numerical equality of compared arrays over required keys/fields.

    Missing keys or missing required fields fail (do not silently skip).
    Returns comparison counts plus max abs diff / n_diff.
    """
    n_intervals = 0
    n_field_comparisons = 0
    n_diff = 0
    maxd = 0.0
    missing_keys = []
    missing_fields = 0
    for k in keys:
        if k not in phys_a or k not in phys_b:
            missing_keys.append(k)
            continue
        n_intervals += 1
        va, vb = phys_a[k]["vars"], phys_b[k]["vars"]
        for v in want_vars:
            a, b = va.get(v), vb.get(v)
            if a is None or b is None:
                missing_fields += 1
                continue
            d = np.abs(np.atleast_1d(a) - np.atleast_1d(b))
            maxd = max(maxd, float(d.max()) if d.size else 0.0)
            n_diff += int((d != 0).sum())
            n_field_comparisons += 1
    if missing_keys:
        issues.append(f"{tag} missing {len(missing_keys)} required comparison intervals e.g. {missing_keys[0]}")
    if missing_fields:
        issues.append(f"{tag} missing {missing_fields} required field values in comparison")
    return {"n_intervals_compared": n_intervals,
            "n_expected_intervals": len(keys),
            "n_variables": len(want_vars),
            "n_field_comparisons": n_field_comparisons,
            "n_missing_intervals": len(missing_keys),
            "n_missing_fields": missing_fields,
            "n_diff": n_diff,
            "max_abs_diff": maxd,
            "exact": (n_diff == 0 and not missing_keys and missing_fields == 0
                      and n_intervals == len(keys)
                      and n_field_comparisons == len(keys) * len(want_vars))}


def load_forcing(path):
    d = Dataset(path); t = d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
    dates = cftime.num2date(np.asarray(t[:]), u, c)
    key = {(x.year,x.month,x.day): i for i,x in enumerate(dates)}
    efc = np.asarray(d.variables["efc_lignin_scalar"][:], float)   # (ntime,10)
    d.close(); return key, efc


def depth_factor(zsoi, efolding=None):
    """Depth scalar exp(-z/decomp_depth_efolding). `efolding` from the staged paramfile."""
    e = DECOMP_DEPTH_EFOLDING if efolding is None else float(efolding)
    return np.exp(-np.asarray(zsoi)[:NLEV] / e)


def restart_column_value(path, var, col=RESTART_ACTIVE_COL, fill=FILL):
    """Scalar column diagnostic from an ELM restart (active column only).

    Does not sum vertically resolved (`*_vr`) arrays.
    """
    if not os.path.isfile(path):
        return None
    d = Dataset(path)
    if var not in d.variables:
        d.close(); return None
    x = np.asarray(d.variables[var][:], float)
    d.close()
    if x.ndim == 0:
        val = float(x)
    elif x.ndim == 1:
        val = float(x[col])
    else:
        raise ValueError(f"{var} in {path} has ndim={x.ndim}; column diagnostics must be 0- or 1-D")
    if not np.isfinite(val) or abs(val) >= 0.9 * fill:
        return None
    return val


def locate_max_abs_diff(on_phys, off_phys, var, zsoi, year=None):
    """Independent location of the maximum |ON−OFF| for one field."""
    best = None
    for k, rec in on_phys.items():
        if k not in off_phys:
            continue
        if year is not None and physical_year(rec["begin"], rec["end"]) != year:
            continue
        a = np.atleast_1d(rec["vars"][var])
        b = np.atleast_1d(off_phys[k]["vars"][var])
        d = a - b
        j = int(np.argmax(np.abs(d)))
        mag = float(np.abs(d[j]))
        if best is None or mag > best["abs"]:
            best = {"abs": mag, "signed": float(d[j]),
                    "begin": rec["begin"], "end": rec["end"],
                    "key": k, "layer": j, "layer_1based": j + 1,
                    "depth_m": float(np.asarray(zsoi)[j]),
                    "on": float(a[j]), "off": float(b[j])}
    return best


def event_hours_at_layer(on_phys, off_phys, var, layer, peak_key, peak_abs,
                         frac=0.10):
    """Contiguous hours at `layer` with |Δ| ≥ frac × peak |Δ|, containing peak.

    Descriptive duration only; not an acceptance criterion.
    """
    recs = sorted(on_phys, key=lambda k: k[1])
    if peak_key not in recs:
        return []
    ip = recs.index(peak_key)
    def mag(k):
        if k not in off_phys:
            return 0.0
        return abs(float(np.atleast_1d(on_phys[k]["vars"][var])[layer]
                         - np.atleast_1d(off_phys[k]["vars"][var])[layer]))
    lo = ip
    while lo > 0 and mag(recs[lo - 1]) >= frac * peak_abs:
        lo -= 1
    hi = ip
    while hi + 1 < len(recs) and mag(recs[hi + 1]) >= frac * peak_abs:
        hi += 1
    return recs[lo:hi + 1]
