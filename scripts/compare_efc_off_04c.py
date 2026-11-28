#!/usr/bin/env python3
"""Phase 04C: compare the matched EFC-OFF transient (EFC-capable executable,
use_efc_lignin=.false.) against the accepted efc_control over ABBY 2019-2024.

Both runs use the SAME startup-from-finidat initialization (same 2019 restart),
the SAME corrected DATM alignment (yearAlign=2018), the SAME inputs/params, and
differ only by: the executable (EFC-capable vs baseline), the presence of the
EFC SourceMods (feature OFF), and case/output paths. The EFC-OFF path is a no-op
relative to the baseline source, so the TARGET IS EXACT scientific-array
agreement (bitwise where the build permits). The earlier startup-vs-continuation
tolerance does NOT apply here (both are the same startup).

Alignment is by decoded time_bounds end-instant. The script checks calendar,
dimensions, record inventories and coverage BEFORE differencing, and reports
full-period + per-year + first-day/first-week + per-layer statistics, plus the
2025-01-01 restart physical arrays (metadata separated). Verdict:
  PASS             - exact agreement on all compared scientific arrays
  REVIEW_REQUIRED  - small/bounded nonzero differences, earliest divergence noted
  FAIL             - large or structural differences / coverage mismatch
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

VARS = ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR","K_LITR1","K_LITR2",
        "K_LITR3","LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN"]
FILL = 1.0e36
CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
OFF = (CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run",
       "ABBY_efc_off_04c_I20TRCNPRDCTCBC")
CTL = (CAMP+"/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run",
       "ABBY_efc_control_I20TRCNPRDCTCBC")
OUT_JSON = CAMP+"/log/04c_comparison_summary.json"

# "exact" target: both are the same compset/init/forcing; EFC OFF is a no-op.
# A nonzero but tiny difference (e.g. isolated last-bit) is REVIEW_REQUIRED;
# a larger/systematic difference is FAIL.
REVIEW_TOL = 1.0e-9     # |diff| at/under this (and small count) -> REVIEW not FAIL


def tb_keys(ds):
    t = ds.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
    tb = np.asarray(ds.variables[t.bounds][:], float)
    return [(cftime.num2date(tb[i,0],u,c), cftime.num2date(tb[i,1],u,c)) for i in range(tb.shape[0])]


def load_stream(run, case, stream):
    files = sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc")))
    idx = {}; arrs = []; cal = None; dims = {}
    for fi, f in enumerate(files):
        d = Dataset(f)
        if cal is None:
            cal = getattr(d.variables["time"], "calendar", "noleap")
            dims = {k: len(v) for k, v in d.dimensions.items()}
        for ri, (s, e) in enumerate(tb_keys(d)):
            idx[(e.year, e.month, e.day, e.hour, e.minute)] = (fi, ri)
        va = {}
        for v in VARS:
            if v in d.variables:
                x = np.asarray(d.variables[v][:], float)
                bad = ~np.isfinite(x) | (np.abs(x) >= 0.9*FILL)
                va[v] = (x, bad)
        arrs.append(va); d.close()
    return {"files": files, "idx": idx, "arrs": arrs, "calendar": cal, "dims": dims}


def diffstats(a, b):
    d = np.abs(a - b)
    return float(d.max()), float(np.sqrt(np.mean(d**2))), int((a != b).sum()), int(a.size)


def compare_stream(stream, earliest):
    O = load_stream(*OFF, stream); C = load_stream(*CTL, stream)
    oi, ci = O["idx"], C["idx"]
    only_off = sorted(set(oi) - set(ci)); only_ctl = sorted(set(ci) - set(oi))
    shared = sorted(set(oi) & set(ci))
    rec = {"stream": stream, "calendar_off": O["calendar"], "calendar_ctl": C["calendar"],
           "dims_off": O["dims"], "dims_ctl": C["dims"],
           "n_off": len(oi), "n_ctl": len(ci), "n_shared": len(shared),
           "only_in_off": [list(k) for k in only_off[:10]],
           "only_in_ctl": [list(k) for k in only_ctl[:10]],
           "coverage_complete": (len(only_off) == 0 and len(only_ctl) == 0),
           "per_year": {}, "vars": {}, "missing_vars": [], "not_in_stream": []}
    for v in VARS:
        present_o = any(v in a for a in O["arrs"]); present_c = any(v in a for a in C["arrs"])
        if present_o != present_c:
            rec["missing_vars"].append(v)          # ASYMMETRIC absence = real problem
        elif not present_o:
            rec["not_in_stream"].append(v)         # absent from this stream in BOTH = fine
    by_year = {}
    for k in shared: by_year.setdefault(k[0], []).append(k)
    var_all = {v: {"max":0.0,"sse":0.0,"n":0,"ndiff":0} for v in VARS}
    for yr in sorted(by_year):
        yv = {}
        for v in VARS:
            if v in rec["missing_vars"]: continue
            diffs=[]; ndiff=0; ntot=0
            for k in by_year[yr]:
                fo,ro=oi[k]; fc,rc=ci[k]
                if v in O["arrs"][fo] and v in C["arrs"][fc]:
                    A=O["arrs"][fo][v][0][ro]; bA=O["arrs"][fo][v][1][ro]
                    B=C["arrs"][fc][v][0][rc]; bB=C["arrs"][fc][v][1][rc]
                    m=~(np.asarray(bA).ravel()|np.asarray(bB).ravel())
                    Af=np.asarray(A).ravel()[m]; Bf=np.asarray(B).ravel()[m]
                    if Af.size:
                        dd=np.abs(Af-Bf); diffs.append(dd)
                        nd=int((Af!=Bf).sum()); ndiff+=nd; ntot+=Af.size
                        if nd>0:
                            # record earliest divergence (first differing element this record)
                            j=int(np.argmax(Af!=Bf))
                            cand=(k, v, int(j), float(np.abs(Af[j]-Bf[j])))
                            earliest.append(cand)
            if ntot:
                da=np.concatenate(diffs)
                yv[v]={"max_abs":float(da.max()),"rmse":float(np.sqrt(np.mean(da**2))),
                       "n_diff":ndiff,"n":ntot}
                o=var_all[v]; o["max"]=max(o["max"],float(da.max())); o["sse"]+=float(np.sum(da**2))
                o["n"]+=ntot; o["ndiff"]+=ndiff
        rec["per_year"][yr]=yv
    for v in VARS:
        o=var_all[v]
        if o["n"]:
            rec["vars"][v]={"max_abs":o["max"],"rmse":(o["sse"]/o["n"])**0.5,
                            "n_diff":o["ndiff"],"n":o["n"],
                            "exact": o["ndiff"]==0}
    return rec


def first_day_week_perlayer():
    """First-day (first 24 h1 records) + first-week + per-layer TSOI/K_LITR3 on 2019 h1."""
    of=glob.glob(OFF[0]+f"/{OFF[1]}.elm.h1.2019-*.nc")[0]
    cf=glob.glob(CTL[0]+f"/{CTL[1]}.elm.h1.2019-*.nc")[0]
    do=Dataset(of); dc=Dataset(cf)
    ko=tb_keys(do); kc=tb_keys(dc)
    io={(e.year,e.month,e.day,e.hour,e.minute):i for i,(s,e) in enumerate(ko)}
    ic={(e.year,e.month,e.day,e.hour,e.minute):i for i,(s,e) in enumerate(kc)}
    sh=sorted(k for k in io if k in ic and k[0]==2019)
    res={}
    for v in ["TSOI","K_LITR3","LITR3C","HR"]:
        if v not in do.variables or v not in dc.variables: continue
        A=np.asarray(do.variables[v][:],float); B=np.asarray(dc.variables[v][:],float)
        perhr=[float(np.nanmax(np.abs(np.asarray(A[io[k]]).ravel()-np.asarray(B[ic[k]]).ravel()))) for k in sh]
        perhr=np.array(perhr)
        res[v]={"hour1":float(perhr[0]),
                "first_day_max":float(perhr[:24].max()),
                "first_week_max":float(perhr[:168].max()),
                "year_max":float(perhr.max())}
        if v in ("TSOI","K_LITR3"):
            kmax=sh[int(np.argmax(perhr))]
            a=np.asarray(A[io[kmax]]).ravel(); b=np.asarray(B[ic[kmax]]).ravel()
            res[v]["per_layer_at_max"]=[round(float(x),10) for x in np.abs(a-b)]
    do.close(); dc.close()
    return res


def restart_2025():
    rO=OFF[0]+f"/{OFF[1]}.elm.r.2025-01-01-00000.nc"
    rC=CTL[0]+f"/{CTL[1]}.elm.r.2025-01-01-00000.nc"
    if not (os.path.isfile(rO) and os.path.isfile(rC)): return {"status":"missing"}
    dO=Dataset(rO); dC=Dataset(rC); common=set(dO.variables)&set(dC.variables)
    META=("timemgr_","annsum_counter","tempavg_","nstep","mcdate","mcsec")
    pn=0;pmax=0.0;pnz=0;top=[]
    for v in sorted(common):
        a_,b_=dO.variables[v],dC.variables[v]
        if a_.dtype.kind not in ('f','i') or a_.shape!=b_.shape: continue
        if any(p in v.lower() for p in META): continue
        a=np.asarray(a_[:],float);b=np.asarray(b_[:],float)
        mk=np.isfinite(a)&np.isfinite(b)&(np.abs(a)<0.9*FILL)&(np.abs(b)<0.9*FILL)
        if mk.sum()==0: continue
        dd=float(np.abs(a[mk]-b[mk]).max()); pn+=1; pmax=max(pmax,dd)
        if dd!=0.0: pnz+=1; top.append([v,dd])
    top.sort(key=lambda x:-x[1]); dO.close(); dC.close()
    return {"physical_vars":pn,"physical_max_abs_diff":pmax,"physical_n_nonzero":pnz,"physical_top":top[:15]}


def verdict(summary):
    # gather global max abs diff + any coverage issue
    issues=[]
    gmax=0.0; gdiff=0
    for st in ("h0","h1"):
        r=summary[st]
        if not r["coverage_complete"]:
            issues.append(f"{st} coverage incomplete (only_off={len(r['only_in_off'])}, only_ctl={len(r['only_in_ctl'])})")
        if r["calendar_off"]!=r["calendar_ctl"]:
            issues.append(f"{st} calendar mismatch")
        if r["missing_vars"]:
            issues.append(f"{st} missing vars {r['missing_vars']}")
        for v,s in r["vars"].items():
            gmax=max(gmax,s["max_abs"]); gdiff+=s["n_diff"]
    rmax=summary["restart_2025"].get("physical_max_abs_diff",0.0)
    rnz=summary["restart_2025"].get("physical_n_nonzero",0)
    gmax_all=max(gmax,rmax)
    if issues:
        v="FAIL"
    elif gdiff==0 and rnz==0:
        v="PASS"
    elif gmax_all<=REVIEW_TOL:
        v="REVIEW_REQUIRED"
    else:
        v="FAIL"
    return v, {"history_max_abs":gmax,"history_n_diff":gdiff,
               "restart_max_abs":rmax,"restart_n_nonzero":rnz,
               "global_max_abs":gmax_all,"issues":issues}


def main():
    earliest=[]
    summary={"off_case":OFF[1],"control_case":CTL[1],
             "target":"exact scientific-array agreement (same startup+forcing; EFC OFF no-op)",
             "h0":compare_stream("h0",earliest),
             "h1":compare_stream("h1",earliest),
             "first_day_week_perlayer_2019":first_day_week_perlayer(),
             "restart_2025":restart_2025()}
    # earliest divergence (sorted by date then record order)
    earliest.sort(key=lambda c:(c[0],))
    summary["earliest_divergence"]=([{"key":list(earliest[0][0]),"var":earliest[0][1],
                                      "elem":earliest[0][2],"abs":earliest[0][3]}]
                                    if earliest else [])
    v, agg = verdict(summary)
    summary["aggregate"]=agg; summary["verdict"]=v
    json.dump(summary, open(OUT_JSON,"w"), indent=2, default=str)
    for st in ("h1","h0"):
        r=summary[st]; print("="*70)
        print(f"{st}: n_off={r['n_off']} n_ctl={r['n_ctl']} shared={r['n_shared']} "
              f"coverage_complete={r['coverage_complete']} cal={r['calendar_off']}/{r['calendar_ctl']}")
        for vv,s in r["vars"].items():
            print(f"  {vv:9s} max_abs={s['max_abs']:.3e} rmse={s['rmse']:.3e} n_diff={s['n_diff']}/{s['n']} exact={s['exact']}")
    print("="*70)
    print("first-day/week/per-layer 2019:", json.dumps(summary["first_day_week_perlayer_2019"], default=str)[:400])
    print("restart 2025:", json.dumps(summary["restart_2025"], default=str)[:300])
    print("earliest divergence:", summary["earliest_divergence"])
    print("aggregate:", summary["aggregate"])
    print("VERDICT:", v)
    print("summary ->", OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
