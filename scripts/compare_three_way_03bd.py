#!/usr/bin/env python3
"""Phase 03B-D three-way controlled comparison.

Cases:
  03B-A : branch  restart, ORIGINAL exe (a4659c45)  -- reference
  03B-C : startup finidat,  NEW OLMT exe (f0fd33c3)
  03B-D : branch  restart,  NEW OLMT exe (f0fd33c3)  -- this diagnostic

Pairings:
  03B-D vs 03B-C  -> isolates INITIALIZATION (branch vs startup), exe constant
  03B-D vs 03B-A  -> isolates EXECUTABLE build (both branch), init constant

Alignment: decode time_bounds to absolute calendar datetimes; include ONLY the
8760 hourly intervals whose [start,end) lies fully within 2019-01-01 00:00 ..
2020-01-01 00:00. Unmatched intervals are reported, never silently dropped.

Per variable: n_valid, frac_exact_equal, max_abs_diff, rmse, and the time+level
of the max difference. Also compares 2020-01-01 ELM restarts, separating
physical arrays from calendar/timestep metadata.
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np
import cftime
from netCDF4 import Dataset

VARS = ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","K_LITR1","K_LITR2","K_LITR3",
        "LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN"]
FILL = 1.0e36
META_PREFIXES = ("timemgr_", "annsum_counter", "tempavg_", "nstep")


def h1_file(run, case):
    fs = sorted(glob.glob(os.path.join(run, f"{case}.elm.h1.*.nc")))
    # the file that covers 2019 (either .2019-01-01-00000 or -03600 naming)
    for f in fs:
        d = Dataset(f); t = d.variables["time"]
        dts = cftime.num2date(t[:], t.units, t.calendar)
        yrs = {x.year for x in dts}
        d.close()
        if 2019 in yrs:
            return f
    return fs[0] if fs else None


def load_h1(run, case):
    """Return {interval_key: rec_idx} restricted to in-2019 intervals, plus the
    open arrays per variable."""
    f = h1_file(run, case)
    d = Dataset(f)
    t = d.variables["time"]; units = t.units; cal = getattr(t, "calendar", "noleap")
    tb = np.asarray(d.variables[t.bounds][:], dtype=np.float64)
    keys = {}
    in2019 = []
    for i in range(tb.shape[0]):
        s = cftime.num2date(tb[i, 0], units, cal)
        e = cftime.num2date(tb[i, 1], units, cal)
        # interval fully within calendar 2019 (start >= 2019-01-01, end <= 2020-01-01)
        s_ok = (s.year, s.month, s.day, s.hour) >= (2019, 1, 1, 0)
        e_ok = (e.year, e.month, e.day, e.hour) <= (2020, 1, 1, 0)
        if s_ok and e_ok and not (s.year == 2018):
            k = (e.year, e.month, e.day, e.hour, e.minute)
            keys[k] = i
            in2019.append(k)
    arrs = {v: np.asarray(d.variables[v][:], dtype=np.float64) for v in VARS if v in d.variables}
    bad = {v: (~np.isfinite(arrs[v]) | (np.abs(arrs[v]) >= 0.9*FILL)) for v in arrs}
    d.close()
    return os.path.basename(f), keys, arrs, bad


def compare(ref_lbl, ref, cmp_lbl, cmp):
    rfile, rkey, rarr, rbad = ref
    cfile, ckey, carr, cbad = cmp
    shared = sorted(set(rkey) & set(ckey))
    out = {"ref": ref_lbl, "cmp": cmp_lbl, "ref_file": rfile, "cmp_file": cfile,
           "n_shared_intervals": len(shared),
           "ref_only": len(set(rkey) - set(ckey)),
           "cmp_only": len(set(ckey) - set(rkey)),
           "vars": {}}
    ri = [rkey[k] for k in shared]; ci = [ckey[k] for k in shared]
    common_vars = [v for v in VARS if v in rarr and v in carr]
    out["compared_vars"] = common_vars
    out["skipped_vars"] = [v for v in VARS if v not in common_vars]
    for v in common_vars:
        A = rarr[v][ri]; B = carr[v][ci]
        bad = rbad[v][ri] | cbad[v][ci]
        A2 = A.reshape(len(shared), -1); B2 = B.reshape(len(shared), -1)
        m2 = ~bad.reshape(len(shared), -1)
        diff = np.abs(A2 - B2)
        diff_valid = np.where(m2, diff, np.nan)
        nval = int(m2.sum())
        if nval == 0:
            out["vars"][v] = {"status": "no_valid"}; continue
        flat_diff = diff[m2]; flat_eq = (A2[m2] == B2[m2])
        # time/level of max
        jmax = np.unravel_index(np.nanargmax(diff_valid), diff_valid.shape)
        out["vars"][v] = {
            "n_valid": nval,
            "n_exact_equal": int(flat_eq.sum()),
            "frac_exact_equal": float(flat_eq.mean()),
            "max_abs_diff": float(np.nanmax(diff_valid)),
            "rmse": float(np.sqrt(np.nanmean(diff_valid**2))),
            "max_at_interval": list(shared[jmax[0]]),
            "max_at_level": int(jmax[1]),
        }
    return out


def compare_restart(ref_r, cmp_r):
    dr = Dataset(ref_r); dc = Dataset(cmp_r)
    common = set(dr.variables) & set(dc.variables)
    phys_n = 0; phys_max = 0.0; phys_nz = 0; top = []; meta = []
    for v in sorted(common):
        va, vb = dr.variables[v], dc.variables[v]
        if va.dtype.kind not in ('f','i') or va.shape != vb.shape:
            continue
        a = np.asarray(va[:], float); b = np.asarray(vb[:], float)
        m = np.isfinite(a) & np.isfinite(b) & (np.abs(a) < 0.9*FILL) & (np.abs(b) < 0.9*FILL)
        if m.sum() == 0:
            continue
        d = float(np.abs(a[m]-b[m]).max())
        if any(p in v.lower() for p in META_PREFIXES):
            if d != 0.0:
                meta.append([v, d])
            continue
        phys_n += 1; phys_max = max(phys_max, d)
        if d != 0.0:
            phys_nz += 1; top.append([v, d])
    top.sort(key=lambda x: -x[1])
    dr.close(); dc.close()
    return {"physical_vars": phys_n, "physical_max_abs_diff": phys_max,
            "physical_n_nonzero": phys_nz, "physical_top": top[:12],
            "metadata_differing": [m[0] for m in meta]}


def main():
    CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
    A = (CAMP+"/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run",
         "ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC")
    C = (CAMP+"/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC/run",
         "ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC")
    D = (CAMP+"/ABBY/restart_diagnostic/ABBY_ctrlvertsoc_restart_newexe_I20TRCNPRDCTCBC/run",
         "ABBY_ctrlvertsoc_restart_newexe_I20TRCNPRDCTCBC")
    la = load_h1(*A); lc = load_h1(*C); ld = load_h1(*D)
    summary = {
        "cases": {"03B-A": {"init": "branch", "exe": "a4659c45 (orig)"},
                  "03B-C": {"init": "startup_finidat", "exe": "f0fd33c3 (new OLMT)"},
                  "03B-D": {"init": "branch", "exe": "f0fd33c3 (new OLMT)"}},
        "in2019_intervals": {"03B-A": len(la[1]), "03B-C": len(lc[1]), "03B-D": len(ld[1])},
        "D_vs_C_initialization_effect": compare("03B-C", lc, "03B-D", ld),
        "D_vs_A_executable_effect": compare("03B-A", la, "03B-D", ld),
    }
    # restart comparisons (physical vs metadata)
    rD = D[0]+"/"+D[1]+".elm.r.2020-01-01-00000.nc"
    rC = C[0]+"/"+C[1]+".elm.r.2020-01-01-00000.nc"
    rA = A[0]+"/"+A[1]+".elm.r.2020-01-01-00000.nc"
    summary["restart_2020"] = {
        "D_vs_C": compare_restart(rC, rD) if os.path.isfile(rC) and os.path.isfile(rD) else "missing",
        "D_vs_A": compare_restart(rA, rD) if os.path.isfile(rA) and os.path.isfile(rD) else "missing",
    }
    out = CAMP+"/log/03b_d_comparison_summary.json"
    json.dump(summary, open(out, "w"), indent=2)

    def show(tag, rec):
        print("="*72); print(tag, ":", rec["cmp"], "vs", rec["ref"])
        print(f"  shared_intervals={rec['n_shared_intervals']} ref_only={rec['ref_only']} cmp_only={rec['cmp_only']}")
        print(f"  compared_vars={rec['compared_vars']}")
        if rec["skipped_vars"]: print(f"  skipped (absent)={rec['skipped_vars']}")
        for v, r in rec["vars"].items():
            if r.get("status") == "no_valid": print(f"    {v}: no valid"); continue
            print(f"    {v:9s} nvalid={r['n_valid']:7d} max_abs={r['max_abs_diff']:.3e} "
                  f"rmse={r['rmse']:.3e} frac_exact={r['frac_exact_equal']:.3f} "
                  f"@ {tuple(r['max_at_interval'])} lev={r['max_at_level']}")
    print("in-2019 intervals:", summary["in2019_intervals"])
    show("INIT effect (D vs C)", summary["D_vs_C_initialization_effect"])
    show("EXE effect  (D vs A)", summary["D_vs_A_executable_effect"])
    print("="*72); print("2020 restart D_vs_C:", json.dumps(summary["restart_2020"]["D_vs_C"], default=str)[:400])
    print("2020 restart D_vs_A:", json.dumps(summary["restart_2020"]["D_vs_A"], default=str)[:400])
    print("summary ->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
