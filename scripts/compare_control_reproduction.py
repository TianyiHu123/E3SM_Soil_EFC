#!/usr/bin/env python3
"""Compare the reproduced ABBY control against the original control.

Phase 03 numerical reproduction check. Compares native ELM history output
(h0 annual + h1 hourly) between the original historical case and the cloned
"annual-restart" reproduction, over matched timestamps and layers.

Because the executable, parameters, forcing, initial conditions, and SourceMods
are unchanged (only the restart cadence differs), we expect numerical identity.
The script reports exact-equality counts plus max-abs/relative/RMSE metrics and
writes a machine-readable JSON summary. It does not declare equivalence merely
because both runs completed.

Usage:
  compare_control_reproduction.py --orig-run DIR --new-run DIR \
      --orig-case NAME --new-case NAME --out summary.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np
from netCDF4 import Dataset

# Priority variables and the stream(s) that carry them (verified Phase 03).
VARS = [
    "K_LITR3", "K_LITR1", "K_LITR2",
    "T_SCALAR", "W_SCALAR", "O_SCALAR",
    "LITR3C", "LITR3_HR", "HR",
    "TOTSOMC", "TOTSOMN", "TSOI", "H2OSOI",
]
STREAMS = ["h0", "h1"]
FILL_DEFAULT = 1.0e36


def find_year_files(run_dir, case, stream):
    pat = os.path.join(run_dir, f"{case}.elm.{stream}.*.nc")
    files = sorted(glob.glob(pat))
    by_date = {}
    for f in files:
        # ...elm.h0.YYYY-MM-DD-SSSSS.nc
        tag = os.path.basename(f).split(f".elm.{stream}.")[1].rsplit(".nc", 1)[0]
        by_date[tag] = f
    return by_date


def masked_finite(arr, fill):
    a = np.asarray(arr, dtype=np.float64)
    bad = ~np.isfinite(a)
    if fill is not None:
        bad |= np.isclose(a, fill, rtol=0, atol=0) | (np.abs(a) >= 0.9 * abs(fill))
    return a, bad


def compare_var(ds_o, ds_n, var):
    vo = ds_o.variables[var]
    vn = ds_n.variables[var]
    fo = getattr(vo, "_FillValue", FILL_DEFAULT)
    ao, bo = masked_finite(vo[:], fo)
    an, bn = masked_finite(vn[:], fo)
    res = {"var": var, "shape_orig": list(ao.shape), "shape_new": list(an.shape)}
    if ao.shape != an.shape:
        res["status"] = "SHAPE_MISMATCH"
        return res
    valid = ~(bo | bn)
    nvalid = int(valid.sum())
    res["n_total"] = int(ao.size)
    res["n_valid"] = nvalid
    res["n_fill_orig"] = int(bo.sum())
    res["n_fill_new"] = int(bn.sum())
    if nvalid == 0:
        res["status"] = "NO_VALID_POINTS"
        return res
    do = ao[valid]
    dn = an[valid]
    diff = dn - do
    absdiff = np.abs(diff)
    n_exact = int((dn == do).sum())
    max_abs = float(absdiff.max())
    # scale-aware relative difference
    denom = np.maximum(np.abs(do), 1e-30)
    rel = absdiff / denom
    max_rel = float(rel.max())
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    res.update({
        "status": "COMPARED",
        "n_exact_equal": n_exact,
        "frac_exact_equal": n_exact / nvalid,
        "max_abs_diff": max_abs,
        "max_rel_diff": max_rel,
        "rmse": rmse,
        "orig_min": float(do.min()), "orig_max": float(do.max()),
        "new_min": float(dn.min()), "new_max": float(dn.max()),
    })
    if max_abs > 0.0:
        idx = np.unravel_index(int(np.argmax(absdiff)), do.shape) if do.ndim else 0
        res["first_max_diff_value"] = {
            "orig": float(do.flat[int(np.argmax(absdiff))]),
            "new": float(dn.flat[int(np.argmax(absdiff))]),
        }
    return res


def check_calendar(path):
    with Dataset(path, "r") as ds:
        t = ds.variables["time"]
        return {"units": getattr(t, "units", None),
                "calendar": getattr(t, "calendar", None),
                "n": int(ds.dimensions["time"].size)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--orig-run", required=True)
    p.add_argument("--new-run", required=True)
    p.add_argument("--orig-case", required=True)
    p.add_argument("--new-case", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    summary = {"orig_run": args.orig_run, "new_run": args.new_run,
               "orig_case": args.orig_case, "new_case": args.new_case,
               "streams": {}, "overall": {}}

    all_max_abs = []
    all_exact = True
    total_vars_compared = 0
    coverage_issues = []

    for stream in STREAMS:
        o_by = find_year_files(args.orig_run, args.orig_case, stream)
        n_by = find_year_files(args.new_run, args.new_case, stream)
        common = sorted(set(o_by) & set(n_by))
        only_o = sorted(set(o_by) - set(n_by))
        only_n = sorted(set(n_by) - set(o_by))
        if only_o or only_n:
            coverage_issues.append({"stream": stream, "only_orig": only_o, "only_new": only_n})
        srec = {"n_common_dates": len(common), "common_dates": common,
                "only_orig": only_o, "only_new": only_n, "dates": {}}
        for tag in common:
            # calendar check
            cal_o = check_calendar(o_by[tag])
            cal_n = check_calendar(n_by[tag])
            drec = {"calendar_orig": cal_o, "calendar_new": cal_n, "vars": {}}
            with Dataset(o_by[tag], "r") as ds_o, Dataset(n_by[tag], "r") as ds_n:
                for var in VARS:
                    if var in ds_o.variables and var in ds_n.variables:
                        r = compare_var(ds_o, ds_n, var)
                        drec["vars"][var] = r
                        if r.get("status") == "COMPARED":
                            total_vars_compared += 1
                            all_max_abs.append(r["max_abs_diff"])
                            if r["max_abs_diff"] != 0.0:
                                all_exact = False
            srec["dates"][tag] = drec
        summary["streams"][stream] = srec

    global_max_abs = max(all_max_abs) if all_max_abs else None
    summary["overall"] = {
        "total_var_date_comparisons": total_vars_compared,
        "global_max_abs_diff": global_max_abs,
        "all_exact_equal": bool(all_exact),
        "coverage_issues": coverage_issues,
        "verdict": ("EXACT" if all_exact and total_vars_compared > 0
                    else ("CLOSE" if (global_max_abs is not None and global_max_abs < 1e-9)
                          else "DIFFERENT")),
    }

    with open(args.out, "w") as f:
        json.dump(summary, f, indent=2)

    ov = summary["overall"]
    print("=" * 70)
    print("Control reproduction comparison")
    print(f"  var-date comparisons : {ov['total_var_date_comparisons']}")
    print(f"  global max abs diff  : {ov['global_max_abs_diff']}")
    print(f"  all exact equal      : {ov['all_exact_equal']}")
    print(f"  coverage issues      : {ov['coverage_issues']}")
    print(f"  VERDICT              : {ov['verdict']}")
    print(f"  summary written to   : {args.out}")
    print("=" * 70)
    # per-variable rollup (max over dates/streams)
    rollup = {}
    for stream, srec in summary["streams"].items():
        for tag, drec in srec["dates"].items():
            for var, r in drec["vars"].items():
                if r.get("status") == "COMPARED":
                    rollup.setdefault(var, []).append(r["max_abs_diff"])
    for var in VARS:
        if var in rollup:
            print(f"  {var:10s} max_abs_diff(over all dates/streams) = {max(rollup[var])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
