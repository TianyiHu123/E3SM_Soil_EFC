#!/usr/bin/env python3
"""Compare a branch-restart 2019 run against the Phase 03 control (2019).

Phase 03B-A validation. This is a SEPARATE entry point from
compare_control_reproduction.py so the Phase 03 comparison remains intact.

Time alignment is the crux. ELM history records are stamped with averaging
intervals (time_bounds). A continuous multi-year control and a 1-year branch
restart do not share record indices:
  * h1 (hourly): the control's first 2019-file record covers the LAST hour of
    2018 (bounds end at 2019-01-01 00:00); the branch's first record covers the
    FIRST hour of 2019. So we align by the (start,end) time-bounds interval, not
    by index, and compare only the intersection.
  * h0 (annual): a single instantaneous record stamped at period end
    (2020-01-01 00:00 covers 2019); aligned directly by decoded timestamp.

We therefore build, for each file, a map keyed by the decoded time-bounds
interval (rounded) → record index, intersect the keys, and compare values on the
shared intervals. Reports exact-equality counts + max-abs/rel/RMSE per variable.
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
    """Return list of (start,end) rounded-day keys per record, using time_bounds
    when available, else the time value itself."""
    t = ds.variables["time"]
    tv = np.asarray(t[:], dtype=np.float64)
    bname = getattr(t, "bounds", None)
    if bname and bname in ds.variables:
        tb = np.asarray(ds.variables[bname][:], dtype=np.float64)
        keys = [(round(float(tb[i, 0]), 6), round(float(tb[i, 1]), 6))
                for i in range(tb.shape[0])]
    else:
        keys = [(None, round(float(tv[i]), 6)) for i in range(len(tv))]
    return keys


def load(ds, var):
    v = np.asarray(ds.variables[var][:], dtype=np.float64)
    fo = getattr(ds.variables[var], "_FillValue", FILL)
    bad = ~np.isfinite(v) | (np.abs(v) >= 0.9 * abs(FILL))
    return v, bad, fo


def compare_files(ctrl_f, br_f, stream, report):
    dc, db = Dataset(ctrl_f), Dataset(br_f)
    kc = interval_keys(dc)
    kb = interval_keys(db)
    idxc = {k: i for i, k in enumerate(kc)}
    idxb = {k: i for i, k in enumerate(kb)}
    shared = sorted(set(idxc) & set(idxb))
    rec = {"stream": stream,
           "ctrl_file": os.path.basename(ctrl_f),
           "br_file": os.path.basename(br_f),
           "ctrl_records": len(kc), "br_records": len(kb),
           "shared_intervals": len(shared),
           "ctrl_only": len(set(idxc) - set(idxb)),
           "br_only": len(set(idxb) - set(idxc)),
           "vars": {}}
    ci = [idxc[k] for k in shared]
    bi = [idxb[k] for k in shared]
    for var in VARS:
        if var in dc.variables and var in db.variables:
            vc, bc, _ = load(dc, var)
            vb, bb, _ = load(db, var)
            vc = vc[ci]; bc = bc[ci]; vb = vb[bi]; bb = bb[bi]
            valid = ~(bc | bb)
            nvalid = int(valid.sum())
            r = {"n_shared_records": len(shared), "n_valid": nvalid}
            if nvalid and vc.shape == vb.shape:
                d = vb[valid] - vc[valid]
                ad = np.abs(d)
                r["n_exact_equal"] = int((vb[valid] == vc[valid]).sum())
                r["frac_exact_equal"] = r["n_exact_equal"] / nvalid
                r["max_abs_diff"] = float(ad.max())
                denom = np.maximum(np.abs(vc[valid]), 1e-30)
                r["max_rel_diff"] = float((ad/denom).max())
                r["rmse"] = float(np.sqrt(np.mean(d**2)))
                if r["max_abs_diff"] > 0:
                    j = int(np.argmax(ad))
                    r["first_max_diff"] = {"shared_index": j,
                                           "ctrl": float(vc[valid][j]),
                                           "br": float(vb[valid][j])}
                r["status"] = "COMPARED"
            else:
                r["status"] = "NO_VALID_OR_SHAPE"
            rec["vars"][var] = r
    dc.close(); db.close()
    return rec


def pick(run, case, stream, want_last_date):
    files = sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc")))
    # choose the file whose decoded coverage includes 2019
    chosen = []
    for f in files:
        d = Dataset(f); t = d.variables["time"]
        dts = cftime.num2date(t[:], t.units, t.calendar)
        yrs = {x.year for x in dts}
        bn = getattr(t, "bounds", None)
        if bn and bn in d.variables:
            tb = d.variables[bn][:]
            b0 = cftime.num2date(tb[:, 0], t.units, t.calendar)
            b1 = cftime.num2date(tb[:, 1], t.units, t.calendar)
            yrs |= {x.year for x in b0} | {x.year for x in b1}
        d.close()
        if 2019 in yrs:
            chosen.append(f)
    return chosen


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ctrl-run", required=True)
    p.add_argument("--ctrl-case", required=True)
    p.add_argument("--br-run", required=True)
    p.add_argument("--br-case", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)

    summary = {"ctrl_run": a.ctrl_run, "br_run": a.br_run,
               "ctrl_case": a.ctrl_case, "br_case": a.br_case,
               "comparisons": [], "overall": {}}
    all_max = []
    for stream in ("h0", "h1"):
        cfs = pick(a.ctrl_run, a.ctrl_case, stream, None)
        bfs = pick(a.br_run, a.br_case, stream, None)
        if not cfs or not bfs:
            summary["comparisons"].append({"stream": stream, "status": "MISSING_FILES",
                                            "ctrl": [os.path.basename(x) for x in cfs],
                                            "br": [os.path.basename(x) for x in bfs]})
            continue
        # compare each branch file against the control file sharing intervals
        for bf in bfs:
            # choose control file with max shared intervals
            best = None
            for cf in cfs:
                rec = compare_files(cf, bf, stream, summary)
                if best is None or rec["shared_intervals"] > best["shared_intervals"]:
                    best = rec
            summary["comparisons"].append(best)
            for var, r in best["vars"].items():
                if r.get("status") == "COMPARED":
                    all_max.append(r["max_abs_diff"])

    gmax = max(all_max) if all_max else None
    summary["overall"] = {
        "global_max_abs_diff": gmax,
        "all_exact_equal": bool(all_max) and all(m == 0.0 for m in all_max),
        "n_var_comparisons": len(all_max),
        "verdict": ("EXACT" if all_max and all(m == 0.0 for m in all_max)
                    else ("CLOSE" if gmax is not None and gmax < 1e-9 else "DIFFERENT")),
    }
    with open(a.out, "w") as f:
        json.dump(summary, f, indent=2)

    ov = summary["overall"]
    print("="*70)
    print("Branch (2019) vs Phase 03 control comparison")
    for c in summary["comparisons"]:
        if c.get("status") == "MISSING_FILES":
            print(f"  [{c['stream']}] MISSING_FILES ctrl={c['ctrl']} br={c['br']}")
            continue
        print(f"  [{c['stream']}] {c['br_file']}  vs  {c['ctrl_file']}")
        print(f"      shared_intervals={c['shared_intervals']} "
              f"ctrl_only={c['ctrl_only']} br_only={c['br_only']}")
        for var, r in c["vars"].items():
            if r.get("status") == "COMPARED":
                print(f"      {var:10s} nvalid={r['n_valid']:7d} "
                      f"max_abs={r['max_abs_diff']:.3e} "
                      f"frac_exact={r['frac_exact_equal']:.4f} rmse={r['rmse']:.3e}")
    print("-"*70)
    print(f"  n_var_comparisons   : {ov['n_var_comparisons']}")
    print(f"  global_max_abs_diff : {ov['global_max_abs_diff']}")
    print(f"  all_exact_equal     : {ov['all_exact_equal']}")
    print(f"  VERDICT             : {ov['verdict']}")
    print(f"  summary -> {a.out}")
    print("="*70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
