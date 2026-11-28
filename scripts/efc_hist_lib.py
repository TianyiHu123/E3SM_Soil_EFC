#!/usr/bin/env python3
"""Shared EFC analysis helpers (Phase 04D closeout + Phase 05 historical).

Robust ELM history reading keyed by FULL decoded interval bounds (incl. seconds,
noleap calendar) across ALL files for a stream, with explicit identification of
the initialization-boundary record, duplicate/gap detection, and the daily/layer
lignin-rate reconstruction. Used so coverage and rate-validation logic is not
duplicated or truncated per year.
"""
from __future__ import annotations
import glob, os
import numpy as np, cftime
from netCDF4 import Dataset

FILL = 1.0e36
NLEV = 10

# effective decomposition parameters (clm_params_c211124.nc) + config
K_L1 = 1.20397280432594
K_L2 = 0.0725706928348355
K_L3 = 0.0140989243795016
DECOMP_DEPTH_EFOLDING = 0.33   # m
DT = 3600.0                    # s (ATM_NCPL=24)

LAYER_VARS  = {"K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR","TSOI","H2OSOI"}
COLUMN_VARS = {"LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","GPP","NPP","NEE","ER"}


def ksec(k_cn):
    """Per-second base-rate factor exactly as the model computes it."""
    return (1.0 - np.exp(-k_cn * DT / 86400.0)) / DT


def _decode_bounds(ds):
    t = ds.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
    tb = np.asarray(ds.variables[t.bounds][:], float)
    beg = [cftime.num2date(tb[i,0],u,c) for i in range(tb.shape[0])]
    end = [cftime.num2date(tb[i,1],u,c) for i in range(tb.shape[0])]
    return beg, end, c


def ikey(dt):
    return (dt.year,dt.month,dt.day,dt.hour,dt.minute,dt.second)


def load_stream(run, case, stream, want_vars, issues, tag):
    """Load ALL files for a stream; return records keyed by (begin_key,end_key).

    records[key] = {"begin":dt,"end":dt,"vars":{v: array(10,) or scalar}}
    Also returns calendar, dims, levgrnd/levdcmp, and flags duplicates.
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
    return {"files":files, "recs":recs, "calendar":cal, "dims":dims, "zsoi":zsoi}


def physical_records(stream_obj):
    """Split records into physical intervals and the init-boundary record(s).

    The init-boundary record is the one whose END equals the minimum END instant
    (the model's first history write, interval ending at the run start)."""
    recs = stream_obj["recs"]
    ends = sorted({k[1] for k in recs})
    init_end = ends[0]
    phys = {k:v for k,v in recs.items() if k[1] != init_end}
    init = {k:v for k,v in recs.items() if k[1] == init_end}
    return phys, init, init_end


def coverage_check(phys, start_ymd, stop_ymd, issues, tag):
    """Verify the physical hourly schedule: contiguous 1-h intervals from start
    (exclusive of the init record, i.e. first physical end = start+1h) to stop.
    noleap. Returns the expected count and reports gaps/duplicates/missing."""
    # expected physical interval END instants: start+1h .. stop (inclusive), hourly
    sy,sm,sd = start_ymd; ey,em,ed = stop_ymd
    cal = "noleap"
    t0 = cftime.datetime(sy,sm,sd,0,0,0,calendar=cal)
    t1 = cftime.datetime(ey,em,ed,0,0,0,calendar=cal)
    hours = int(round((t1 - t0).total_seconds()/3600.0))
    expected_ends = set()
    cur = t0
    for _ in range(hours):
        cur = cur + __import__("datetime").timedelta(hours=1) if not hasattr(cur,"calendar") else cur
        # cftime supports + timedelta
        break
    # build with cftime arithmetic
    import datetime as _dt
    ends=set(); e=t0
    for _ in range(hours):
        e = e + _dt.timedelta(hours=1)
        ends.add(ikey(e))
    got_ends = {k[1] for k in phys}
    missing = sorted(ends - got_ends); extra = sorted(got_ends - ends)
    if missing: issues.append(f"{tag} coverage MISSING {len(missing)} hourly intervals e.g. {missing[0]}")
    if extra:   issues.append(f"{tag} coverage EXTRA {len(extra)} intervals e.g. {extra[0]}")
    return {"expected_physical_hours":hours,"got_physical":len(phys),
            "n_missing":len(missing),"n_extra":len(extra),
            "complete": (len(missing)==0 and len(extra)==0)}


def load_forcing(path):
    d = Dataset(path); t = d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
    dates = cftime.num2date(np.asarray(t[:]), u, c)
    key = {(x.year,x.month,x.day): i for i,x in enumerate(dates)}
    efc = np.asarray(d.variables["efc_lignin_scalar"][:], float)   # (ntime,10)
    d.close(); return key, efc


def depth_factor(zsoi):
    return np.exp(-np.asarray(zsoi)[:NLEV] / DECOMP_DEPTH_EFOLDING)
