#!/usr/bin/env python3
"""Phase 03B-F4: compare the new efc_control (startup-from-2019-finidat,
corrected DATM alignment) against the accepted Phase 03 annual control
(continuation) over 2019-2024, and against the 03B-F2 branch for 2019.

Alignment is by decoded time_bounds. For h1 (hourly) we compare the shared
calendar hours of each year; for h0 (annual snapshot) we compare matching
end-of-year records. Reports per-year and overall max abs diff / RMSE /
exact-equality fraction, per-depth TSOI/H2OSOI, startup transient (first hours),
and year-by-year drift. Also compares the 2025-01-01 ELM restart arrays.

Because efc_control uses startup-from-finidat while the control is a
continuation, small differences are expected (startup transient); the test is
whether differences are bounded, non-growing (no systematic drift), and
consistent with the known same-executable startup-vs-branch magnitude.
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

VARS = ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR","K_LITR1","K_LITR2",
        "K_LITR3","LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN"]
FILL = 1.0e36
CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
EFC = (CAMP+"/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run",
       "ABBY_efc_control_I20TRCNPRDCTCBC")
CTRL = (CAMP+"/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run",
        "ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC")


def tb_keys(ds):
    t = ds.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
    tb = np.asarray(ds.variables[t.bounds][:], float)
    return [(cftime.num2date(tb[i,0],u,c), cftime.num2date(tb[i,1],u,c)) for i in range(tb.shape[0])]


def load_stream(run, case, stream):
    """Return {end_key: (file_idx, rec_idx)} and per-file var arrays for all files."""
    files = sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc")))
    idx = {}; arrs = []
    for fi, f in enumerate(files):
        d = Dataset(f); keys = tb_keys(d)
        for ri, (s, e) in enumerate(keys):
            # key on the averaging-interval end datetime (unique per record)
            idx[(e.year, e.month, e.day, e.hour, e.minute)] = (fi, ri)
        va = {}
        for v in VARS:
            if v in d.variables:
                x = np.asarray(d.variables[v][:], float)
                bad = ~np.isfinite(x) | (np.abs(x) >= 0.9*FILL)
                va[v] = (x, bad)
        arrs.append(va); d.close()
    return idx, arrs


def stats(a, b):
    d = np.abs(a - b)
    return (float(d.max()), float(np.sqrt(np.mean(d**2))), float((a == b).mean()), int(a.size))


def compare_stream(stream):
    ei, ea = load_stream(*EFC, stream)
    ci, ca = load_stream(*CTRL, stream)
    shared = sorted(set(ei) & set(ci))
    rec = {"stream": stream, "n_shared": len(shared), "per_year": {}, "vars": {}}
    # group shared keys by calendar year
    by_year = {}
    for k in shared:
        by_year.setdefault(k[0], []).append(k)
    # overall per-variable + per-year
    var_overall = {v: {"max": 0.0, "sse": 0.0, "n": 0, "neq": 0} for v in VARS}
    for yr in sorted(by_year):
        yk = by_year[yr]
        yv = {}
        for v in VARS:
            diffs = []; neq = 0; ntot = 0
            for k in yk:
                fe, re_ = ei[k]; fc, rc = ci[k]
                if v in ea[fe] and v in ca[fc]:
                    A = ea[fe][v][0][re_]; bA = ea[fe][v][1][re_]
                    B = ca[fc][v][0][rc]; bB = ca[fc][v][1][rc]
                    m = ~(np.asarray(bA).ravel() | np.asarray(bB).ravel())
                    Af = np.asarray(A).ravel()[m]; Bf = np.asarray(B).ravel()[m]
                    if Af.size:
                        diffs.append(np.abs(Af - Bf)); neq += int((Af == Bf).sum()); ntot += Af.size
            if ntot:
                da = np.concatenate(diffs)
                yv[v] = {"max_abs": float(da.max()), "rmse": float(np.sqrt(np.mean(da**2))),
                         "frac_exact": neq/ntot, "n": ntot}
                o = var_overall[v]; o["max"] = max(o["max"], float(da.max()))
                o["sse"] += float(np.sum(da**2)); o["n"] += ntot; o["neq"] += neq
        rec["per_year"][yr] = yv
    for v in VARS:
        o = var_overall[v]
        if o["n"]:
            rec["vars"][v] = {"max_abs": o["max"], "rmse": (o["sse"]/o["n"])**0.5,
                              "frac_exact": o["neq"]/o["n"], "n": o["n"]}
    return rec


def startup_and_depth():
    """First-hours startup transient + per-depth TSOI/H2OSOI from the 2019 h1."""
    ef = glob.glob(EFC[0]+f"/{EFC[1]}.elm.h1.2019-*.nc")[0]
    cf = glob.glob(CTRL[0]+f"/{CTRL[1]}.elm.h1.2019-01-01-00000.nc")[0]
    de = Dataset(ef); dc = Dataset(cf)
    ke = tb_keys(de); kc = tb_keys(dc)
    ie = {(e.year,e.month,e.day,e.hour,e.minute): i for i,(s,e) in enumerate(ke)}
    ic = {(e.year,e.month,e.day,e.hour,e.minute): i for i,(s,e) in enumerate(kc)}
    sh = [k for k in ie if k in ic and k[0] == 2019]
    sh.sort()
    out = {"startup": {}, "per_depth": {}}
    for v in ["TSOI","H2OSOI"]:
        A = np.asarray(de.variables[v][:], float); B = np.asarray(dc.variables[v][:], float)
        perhr = []
        for k in sh:
            a = np.asarray(A[ie[k]]).ravel(); b = np.asarray(B[ic[k]]).ravel()
            perhr.append(float(np.nanmax(np.abs(a-b))))
        perhr = np.array(perhr)
        out["startup"][v] = {"hour1": float(perhr[0]), "hour6": float(perhr[5]) if perhr.size>5 else None,
                             "hour24": float(perhr[23]) if perhr.size>23 else None,
                             "hour168": float(perhr[167]) if perhr.size>167 else None,
                             "annual_max_2019": float(perhr.max())}
        # per-depth at annual-max hour
        kmax = sh[int(np.argmax(perhr))]
        a = np.asarray(A[ie[kmax]]).ravel(); b = np.asarray(B[ic[kmax]]).ravel()
        out["per_depth"][v] = [round(float(x),4) for x in np.abs(a-b)]
    de.close(); dc.close()
    return out


def restart_2025():
    rE = EFC[0]+f"/{EFC[1]}.elm.r.2025-01-01-00000.nc"
    rC = CTRL[0]+f"/{CTRL[1]}.elm.r.2025-01-01-00000.nc"
    if not (os.path.isfile(rE) and os.path.isfile(rC)): return "missing_reference"
    dE = Dataset(rE); dC = Dataset(rC); common = set(dE.variables)&set(dC.variables)
    META=("timemgr_","annsum_counter","tempavg_","nstep"); pn=0;pmax=0.0;pnz=0;top=[]
    for v in sorted(common):
        a_,b_=dE.variables[v],dC.variables[v]
        if a_.dtype.kind not in ('f','i') or a_.shape!=b_.shape: continue
        a=np.asarray(a_[:],float);b=np.asarray(b_[:],float);mk=np.isfinite(a)&np.isfinite(b)&(np.abs(a)<0.9*FILL)&(np.abs(b)<0.9*FILL)
        if mk.sum()==0: continue
        dd=float(np.abs(a[mk]-b[mk]).max())
        if any(p in v.lower() for p in META): continue
        pn+=1;pmax=max(pmax,dd)
        if dd!=0.0: pnz+=1;top.append([v,dd])
    top.sort(key=lambda x:-x[1]);dE.close();dC.close()
    return {"physical_vars":pn,"physical_max_abs_diff":pmax,"physical_n_nonzero":pnz,"physical_top":top[:10]}


def main():
    summary = {"efc_control": EFC[1], "reference_control": CTRL[1],
               "h0": compare_stream("h0"), "h1": compare_stream("h1"),
               "startup_depth_2019": startup_and_depth(),
               "restart_2025_vs_control": restart_2025()}
    json.dump(summary, open(CAMP+"/log/03b_f4_comparison_summary.json","w"), indent=2)
    for st in ["h1","h0"]:
        r=summary[st]; print("="*70); print(st,"shared=",r["n_shared"])
        for v,s in r["vars"].items():
            print(f"  {v:9s} max_abs={s['max_abs']:.3e} rmse={s['rmse']:.3e} frac_exact={s['frac_exact']:.4f}")
        print("  per-year TSOI/H2OSOI/LITR3C max_abs:")
        for yr in sorted(r["per_year"]):
            pv=r["per_year"][yr]
            def g(v): return pv.get(v,{}).get("max_abs")
            print(f"    {yr}: TSOI={g('TSOI')} H2OSOI={g('H2OSOI')} LITR3C={g('LITR3C')} HR={g('HR')} K_LITR3={g('K_LITR3')}")
    print("="*70); print("startup 2019:", json.dumps(summary["startup_depth_2019"]["startup"]))
    print("per-depth(annual-max hr):", summary["startup_depth_2019"]["per_depth"])
    print("2025 restart vs control:", json.dumps(summary["restart_2025_vs_control"], default=str)[:300])
    print("summary ->", CAMP+"/log/03b_f4_comparison_summary.json")


if __name__ == "__main__":
    main()
