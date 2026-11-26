#!/usr/bin/env python3
"""Compare the Phase 03B-C OLMT startup-finidat transient (2019) against two
references, aligning history records by time_bounds (as in Phase 03B-A):
  1. Phase 03 annual control
  2. Phase 03B-A original-executable branch restart

For each (reference, stream, variable) it reports shared-interval counts,
exact-equality fraction, max abs/rel difference, and RMSE. Also compares the
2020-01-01 ELM restart scientific arrays against each reference restart.

This run uses RUN_TYPE=startup with a freshly compiled executable and
newly-initialized coupler/DATM, so exact agreement is desirable but not assumed.
"""
from __future__ import annotations
import argparse, glob, json, os, sys
import numpy as np
import cftime
from netCDF4 import Dataset

VARS = ["K_LITR3","K_LITR1","K_LITR2","T_SCALAR","W_SCALAR","O_SCALAR",
        "LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TSOI","H2OSOI"]
FILL = 1.0e36


def interval_keys(ds):
    """Keys are (start, end) decoded to absolute calendar datetimes rounded to
    the minute, so files with different time:units epochs (e.g. 'days since
    2018-01-01' vs '2019-01-01') still align by real calendar interval."""
    t = ds.variables["time"]; tv = np.asarray(t[:], dtype=np.float64)
    units = t.units; cal = getattr(t, "calendar", "noleap")
    bname = getattr(t, "bounds", None)

    def key(x):
        d = cftime.num2date(x, units, cal)
        return (d.year, d.month, d.day, d.hour, d.minute)

    if bname and bname in ds.variables:
        tb = np.asarray(ds.variables[bname][:], dtype=np.float64)
        return [(key(tb[i,0]), key(tb[i,1])) for i in range(tb.shape[0])]
    return [(None, key(tv[i])) for i in range(len(tv))]


def load(ds, var):
    v = np.asarray(ds.variables[var][:], dtype=np.float64)
    bad = ~np.isfinite(v) | (np.abs(v) >= 0.9*abs(FILL))
    return v, bad


def files_with_2019(run, case, stream):
    out = []
    for f in sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc"))):
        d = Dataset(f); t = d.variables["time"]
        yrs = {x.year for x in cftime.num2date(t[:], t.units, t.calendar)}
        bn = getattr(t, "bounds", None)
        if bn and bn in d.variables:
            tb = d.variables[bn][:]
            yrs |= {x.year for x in cftime.num2date(tb[:,0], t.units, t.calendar)}
            yrs |= {x.year for x in cftime.num2date(tb[:,1], t.units, t.calendar)}
        d.close()
        if 2019 in yrs:
            out.append(f)
    return out


def _load_stream(run, case, stream):
    """Load all 2019-covering files for a stream ONCE. Returns:
       key_index: {interval_key: (file_idx, rec_idx)}
       var_arrays: list per file of {var: (values, bad_mask)}  (values shape = file's)
    """
    files = files_with_2019(run, case, stream)
    key_index = {}
    per_file = []
    for fidx, f in enumerate(files):
        d = Dataset(f)
        keys = interval_keys(d)
        for ridx, k in enumerate(keys):
            key_index[k] = (fidx, ridx)
        va = {}
        for var in VARS:
            if var in d.variables:
                v, bad = load(d, var)
                va[var] = (v, bad)
        per_file.append(va)
        d.close()
    return files, key_index, per_file


def compare_pair(ref_run, ref_case, cmp_run, cmp_case):
    rec = {"streams": {}}
    maxes = []
    for stream in ("h0", "h1"):
        rfiles, rkey, rarr = _load_stream(ref_run, ref_case, stream)
        cfiles, ckey, carr = _load_stream(cmp_run, cmp_case, stream)
        srec = {"vars": {},
                "ref_files": [os.path.basename(x) for x in rfiles],
                "cmp_files": [os.path.basename(x) for x in cfiles]}
        if not rfiles or not cfiles:
            srec["status"] = "MISSING"; rec["streams"][stream] = srec; continue
        shared = sorted(set(rkey) & set(ckey))
        srec["shared_intervals"] = len(shared)
        srec["ref_only"] = len(set(rkey) - set(ckey))
        srec["cmp_only"] = len(set(ckey) - set(rkey))
        for var in VARS:
            diffs = []
            n_valid = n_exact = 0
            for k in shared:
                rf, ri = rkey[k]; cf, ci = ckey[k]
                if var not in rarr[rf] or var not in carr[cf]:
                    continue
                a = rarr[rf][var][0][ri]; ba = rarr[rf][var][1][ri]
                b = carr[cf][var][0][ci]; bb = carr[cf][var][1][ci]
                af = np.asarray(a).ravel(); bf = np.asarray(b).ravel()
                mf = ~(np.asarray(ba).ravel() | np.asarray(bb).ravel())
                af, bf = af[mf], bf[mf]
                if af.size:
                    diffs.append(np.abs(bf - af))
                    n_valid += int(af.size)
                    n_exact += int((bf == af).sum())
            if n_valid > 0:
                da = np.concatenate(diffs)
                srec["vars"][var] = {
                    "n_valid": n_valid, "n_exact_equal": n_exact,
                    "frac_exact_equal": n_exact / n_valid,
                    "max_abs_diff": float(da.max()),
                    "rmse": float(np.sqrt(np.mean(da**2))),
                }
                maxes.append(float(da.max()))
        rec["streams"][stream] = srec
    rec["global_max_abs_diff"] = max(maxes) if maxes else None
    rec["all_exact_equal"] = bool(maxes) and all(m == 0.0 for m in maxes)
    return rec


def compare_restart(ref_r, cmp_r):
    """Compare restart arrays. Separate calendar/timestep bookkeeping variables
    (which MUST differ between a 2018-started control and a 2019-started startup
    run) from physical scientific state. Mask fill (1e36)."""
    META_PREFIXES = ("timemgr_", "annsum_counter", "tempavg_", "nstep")
    dr = Dataset(ref_r); dc = Dataset(cmp_r)
    common = set(dr.variables) & set(dc.variables)
    phys_n = phys_max = 0; phys_nz = 0; phys_top = []
    meta_vars = []
    for v in sorted(common):
        va, vb = dr.variables[v], dc.variables[v]
        if va.dtype.kind not in ('f','i') or va.shape != vb.shape:
            continue
        a = np.asarray(va[:], dtype=np.float64); b = np.asarray(vb[:], dtype=np.float64)
        m = np.isfinite(a) & np.isfinite(b) & (np.abs(a) < 0.9*FILL) & (np.abs(b) < 0.9*FILL)
        if m.sum() == 0:
            continue
        d = float(np.abs(a[m]-b[m]).max())
        is_meta = any(v.lower().startswith(p) or p in v.lower() for p in META_PREFIXES)
        if is_meta:
            if d != 0.0:
                meta_vars.append([v, d])
            continue
        phys_n += 1
        phys_max = max(phys_max, d)
        if d != 0.0:
            phys_nz += 1
            phys_top.append([v, d])
    phys_top.sort(key=lambda x: -x[1])
    dr.close(); dc.close()
    return {"physical_numeric_vars": phys_n,
            "physical_global_max_abs_diff": phys_max,
            "physical_n_nonzero": phys_nz,
            "physical_top": phys_top[:12],
            "metadata_vars_differing": meta_vars[:12]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cmp-run", required=True); p.add_argument("--cmp-case", required=True)
    p.add_argument("--ctrl-run", required=True); p.add_argument("--ctrl-case", required=True)
    p.add_argument("--branch-run", required=True); p.add_argument("--branch-case", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    summary = {"transient": a.cmp_case, "references": {}}
    summary["references"]["phase03_control"] = compare_pair(a.ctrl_run, a.ctrl_case, a.cmp_run, a.cmp_case)
    summary["references"]["phase03ba_branch"] = compare_pair(a.branch_run, a.branch_case, a.cmp_run, a.cmp_case)
    # 2020 restart comparisons
    cmp_r = os.path.join(a.cmp_run, a.cmp_case + ".elm.r.2020-01-01-00000.nc")
    ctrl_r = os.path.join(a.ctrl_run, a.ctrl_case + ".elm.r.2020-01-01-00000.nc")
    br_r = os.path.join(a.branch_run, a.branch_case + ".elm.r.2020-01-01-00000.nc")
    summary["restart_2020"] = {}
    if os.path.isfile(cmp_r) and os.path.isfile(ctrl_r):
        summary["restart_2020"]["vs_phase03_control"] = compare_restart(ctrl_r, cmp_r)
    if os.path.isfile(cmp_r) and os.path.isfile(br_r):
        summary["restart_2020"]["vs_phase03ba_branch"] = compare_restart(br_r, cmp_r)
    with open(a.out, "w") as f:
        json.dump(summary, f, indent=2)
    # console rollup
    for ref, rec in summary["references"].items():
        print("="*70); print("Transient vs", ref)
        for st, sr in rec["streams"].items():
            if sr.get("status") == "MISSING":
                print(f"  [{st}] MISSING ref={sr['ref_files']} cmp={sr['cmp_files']}"); continue
            print(f"  [{st}] shared={sr['shared_intervals']} ref_only={sr.get('ref_only')} cmp_only={sr.get('cmp_only')}")
            for var, r in sr["vars"].items():
                print(f"      {var:9s} nvalid={r['n_valid']:7d} max_abs={r['max_abs_diff']:.3e} "
                      f"frac_exact={r['frac_exact_equal']:.4f} rmse={r['rmse']:.3e}")
        print(f"  global_max_abs_diff={rec['global_max_abs_diff']} all_exact={rec['all_exact_equal']}")
    print("="*70); print("2020 restart:", json.dumps(summary["restart_2020"], indent=2))
    print("summary ->", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
