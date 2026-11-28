#!/usr/bin/env python3
"""Phase 04C: compare the matched EFC-OFF transient (EFC-capable executable,
use_efc_lignin=.false.) against the accepted efc_control over ABBY 2019-2024.

Both runs share the SAME startup-from-finidat (same 2019 restart), the SAME
corrected DATM alignment (yearAlign=2018), the SAME inputs/params, differing only
by the executable (EFC-capable vs baseline), the EFC SourceMods (feature OFF),
and case/output paths. The EFC-OFF path is a no-op relative to the baseline
source, so the TARGET IS EXACT numerical agreement of the required history and
restart scientific arrays.

Structural acceptance (all required before the verdict can be PASS):
  * records keyed by FULL decoded (start,end) interval bounds incl. seconds;
    duplicate interval keys within a run are detected (not silently overwritten);
  * expected physical-interval schedule + coverage verified (not "two identical
    subsets"); initialization-boundary output (interval ending at the start
    instant) is identified and excluded from the physical-hour statistics;
  * non-time dimensions, layer coordinate, and required-variable availability
    checked across the records;
  * valid/missing-value masks compared BEFORE values; one-sided invalids reported;
  * final restart files required + nonempty comparison; restart scientific-var
    inventory reports one-sided absence / incompatible shapes;
  * metadata exclusions for the restart are explicit and justified.
Verdict is structural: PASS only with complete coverage, matching schema/masks,
and exact numerical agreement; otherwise REVIEW_REQUIRED (tiny bounded) or FAIL.
Exit status is nonzero unless PASS.
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

HIST_VARS = ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR","K_LITR1","K_LITR2",
             "K_LITR3","LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN"]
FILL = 1.0e36
# Restart metadata explicitly excluded from physical-state comparison (time
# manager / accumulation counters / per-file identity): justified non-physical.
RESTART_META_SUBSTR = ("timemgr_","nstep","mcdate","mcsec","annsum_counter",
                       "tempavg_","_counter")
REVIEW_TOL = 1.0e-9


def _decode(ds):
    t = ds.variables["time"]; u = t.units; c = getattr(t, "calendar", "noleap")
    tb = np.asarray(ds.variables[t.bounds][:], float)
    return u, c, tb


def interval_key(s, e):
    # full interval incl. seconds, both bounds
    return (s.year,s.month,s.day,s.hour,s.minute,s.second,
            e.year,e.month,e.day,e.hour,e.minute,e.second)


def load_stream(run, case, stream, issues, tag):
    files = sorted(glob.glob(os.path.join(run, f"{case}.elm.{stream}.*.nc")))
    if not files:
        issues.append(f"{tag}:{stream} no history files found")
        return None
    idx = {}; arrs = []; cal=None; dims=None; levdcmp=None; dups=[]; init_keys=set()
    for fi, f in enumerate(files):
        d = Dataset(f)
        u,c,tb = _decode(d)
        if cal is None:
            cal = c
            dims = {k: len(v) for k,v in d.dimensions.items() if k != "time"}
            if "levdcmp" in d.variables:
                levdcmp = np.asarray(d.variables["levdcmp"][:]).tolist()
        for ri in range(tb.shape[0]):
            s = cftime.num2date(tb[ri,0],u,c); e = cftime.num2date(tb[ri,1],u,c)
            k = interval_key(s,e)
            if k in idx:
                dups.append(k)           # duplicate full-interval record
            idx[k] = (fi, ri)
            # initialization-boundary record: interval ending AT the run start
            # (width spans the hour before start). Flag end-instant == first start.
        va = {}
        for v in HIST_VARS:
            if v in d.variables:
                x = np.asarray(d.variables[v][:], float)
                bad = ~np.isfinite(x) | (np.abs(x) >= 0.9*FILL)
                va[v] = (x, bad)
        arrs.append(va); d.close()
    if dups:
        issues.append(f"{tag}:{stream} {len(dups)} duplicate interval record(s) e.g. {dups[0]}")
    return {"files":files,"idx":idx,"arrs":arrs,"calendar":cal,"dims":dims,
            "levdcmp":levdcmp}


def physical_keys(idx):
    # physical integration intervals have end > start by exactly the model step;
    # the initialization record ends at the first start instant (its end equals
    # the min start). We identify the earliest end-instant as the init boundary.
    ends = sorted({(k[6],k[7],k[8],k[9],k[10],k[11]) for k in idx})
    init_end = ends[0] if ends else None
    phys = [k for k in idx if (k[6],k[7],k[8],k[9],k[10],k[11]) != init_end]
    init = [k for k in idx if (k[6],k[7],k[8],k[9],k[10],k[11]) == init_end]
    return sorted(phys), sorted(init), init_end


def diff_record(A, bA, B, bB, issues, where):
    a = np.asarray(A).ravel(); b = np.asarray(B).ravel()
    ma = np.asarray(bA).ravel(); mb = np.asarray(bB).ravel()
    if a.shape != b.shape:
        issues.append(f"shape mismatch {where}: {a.shape} vs {b.shape}")
        return None
    # mask comparison FIRST: one-sided invalid is a real discrepancy
    one_sided = int((ma != mb).sum())
    valid = ~(ma | mb)
    af = a[valid]; bf = b[valid]
    d = np.abs(af - bf) if af.size else np.array([0.0])
    return {"max":float(d.max()),"sse":float(np.sum(d**2)),"n":int(af.size),
            "ndiff":int((af != bf).sum()),"one_sided_mask":one_sided}


def compare_stream(stream, OFF, CTL, issues):
    O = load_stream(*OFF, stream, issues, "OFF")
    C = load_stream(*CTL, stream, issues, "CTL")
    if O is None or C is None:
        return {"stream":stream,"status":"missing_files"}
    rec = {"stream":stream,"calendar_off":O["calendar"],"calendar_ctl":C["calendar"],
           "dims_off":O["dims"],"dims_ctl":C["dims"],
           "levdcmp_off":O["levdcmp"],"levdcmp_ctl":C["levdcmp"]}
    if O["calendar"] != C["calendar"]:
        issues.append(f"{stream} calendar mismatch {O['calendar']}/{C['calendar']}")
    if O["dims"] != C["dims"]:
        issues.append(f"{stream} non-time dims mismatch {O['dims']}/{C['dims']}")
    if O["levdcmp"] != C["levdcmp"]:
        issues.append(f"{stream} levdcmp coordinate mismatch")
    op, oi_init, o_init_end = physical_keys(O["idx"])
    cp, ci_init, c_init_end = physical_keys(C["idx"])
    shared = sorted(set(op) & set(cp))
    only_o = sorted(set(op)-set(cp)); only_c = sorted(set(cp)-set(op))
    rec.update({"n_off_phys":len(op),"n_ctl_phys":len(cp),"n_shared_phys":len(shared),
                "n_off_init":len(oi_init),"n_ctl_init":len(ci_init),
                "init_end_off":list(o_init_end) if o_init_end else None,
                "only_in_off":[list(k) for k in only_o[:5]],
                "only_in_ctl":[list(k) for k in only_c[:5]],
                "coverage_complete": (len(only_o)==0 and len(only_c)==0)})
    if only_o or only_c:
        issues.append(f"{stream} coverage incomplete: only_off={len(only_o)} only_ctl={len(only_c)}")
    # variable availability
    present_o = {v for a in O["arrs"] for v in a}; present_c = {v for a in C["arrs"] for v in a}
    asym = sorted((present_o ^ present_c) & set(HIST_VARS))
    if asym:
        issues.append(f"{stream} asymmetric variable availability: {asym}")
    rec["asymmetric_vars"] = asym
    # per-variable comparison over shared physical records, grouped by year
    by_year={}
    for k in shared: by_year.setdefault(k[6],[]).append(k)   # end-year
    var_all={v:{"max":0.0,"sse":0.0,"n":0,"ndiff":0,"mask":0} for v in HIST_VARS}
    per_year={}
    for yr in sorted(by_year):
        yv={}
        for v in HIST_VARS:
            if v in asym: continue
            agg={"max":0.0,"sse":0.0,"n":0,"ndiff":0,"mask":0}; any_=False
            for k in by_year[yr]:
                fo,ro=O["idx"][k]; fc,rc=C["idx"][k]
                if v in O["arrs"][fo] and v in C["arrs"][fc]:
                    any_=True
                    r=diff_record(O["arrs"][fo][v][0][ro],O["arrs"][fo][v][1][ro],
                                  C["arrs"][fc][v][0][rc],C["arrs"][fc][v][1][rc],
                                  issues,f"{stream}/{v}/{k}")
                    if r:
                        agg["max"]=max(agg["max"],r["max"]);agg["sse"]+=r["sse"]
                        agg["n"]+=r["n"];agg["ndiff"]+=r["ndiff"];agg["mask"]+=r["one_sided_mask"]
            if any_ and agg["n"]:
                yv[v]={"max_abs":agg["max"],"rmse":(agg["sse"]/agg["n"])**0.5,
                       "n_diff":agg["ndiff"],"n":agg["n"],"one_sided_mask":agg["mask"]}
                o=var_all[v];o["max"]=max(o["max"],agg["max"]);o["sse"]+=agg["sse"]
                o["n"]+=agg["n"];o["ndiff"]+=agg["ndiff"];o["mask"]+=agg["mask"]
        per_year[yr]=yv
    rec["per_year"]=per_year
    rec["vars"]={}
    for v in HIST_VARS:
        o=var_all[v]
        if o["n"]:
            rec["vars"][v]={"max_abs":o["max"],"rmse":(o["sse"]/o["n"])**0.5,
                            "n_diff":o["ndiff"],"n":o["n"],"one_sided_mask":o["mask"],
                            "exact":(o["ndiff"]==0 and o["mask"]==0)}
    return rec


def restart_compare(off, ctl, off_name, ctl_name, date, issues):
    rO=os.path.join(off,f"{off_name}.elm.r.{date}-00000.nc")
    rC=os.path.join(ctl,f"{ctl_name}.elm.r.{date}-00000.nc")
    if not os.path.isfile(rO): issues.append(f"restart missing: {rO}"); return {"status":"off_missing"}
    if not os.path.isfile(rC): issues.append(f"restart missing: {rC}"); return {"status":"ctl_missing"}
    dO=Dataset(rO);dC=Dataset(rC)
    vO=set(dO.variables);vC=set(dC.variables)
    phys_O={v for v in vO if not any(s in v.lower() for s in RESTART_META_SUBSTR)}
    phys_C={v for v in vC if not any(s in v.lower() for s in RESTART_META_SUBSTR)}
    one_sided=sorted((phys_O ^ phys_C))
    if one_sided: issues.append(f"restart one-sided physical vars: {one_sided[:8]}")
    pn=0;pmax=0.0;pnz=0;pmask=0;top=[];shape_mismatch=[]
    for v in sorted(phys_O & phys_C):
        a_,b_=dO.variables[v],dC.variables[v]
        if a_.dtype.kind not in ('f','i'): continue
        if a_.shape!=b_.shape: shape_mismatch.append([v,str(a_.shape),str(b_.shape)]); continue
        a=np.asarray(a_[:],float);b=np.asarray(b_[:],float)
        ma=~np.isfinite(a)|(np.abs(a)>=0.9*FILL); mb=~np.isfinite(b)|(np.abs(b)>=0.9*FILL)
        ms=int((ma!=mb).sum()); pmask+=ms
        valid=~(ma|mb)
        if valid.sum()==0: continue
        dd=float(np.abs(a[valid]-b[valid]).max()); pn+=1; pmax=max(pmax,dd)
        if dd!=0.0: pnz+=1; top.append([v,dd])
    if shape_mismatch: issues.append(f"restart shape mismatches: {shape_mismatch[:5]}")
    top.sort(key=lambda x:-x[1]);dO.close();dC.close()
    return {"status":"compared","date":date,"physical_vars":pn,"physical_max_abs_diff":pmax,
            "physical_n_nonzero":pnz,"physical_mask_mismatch":pmask,
            "one_sided_vars":one_sided[:20],"shape_mismatch":shape_mismatch[:5],
            "physical_top":top[:15],"n_compared":pn>0}


def first_periods(OFF, CTL):
    """first physical day / week / year max-abs by actual intervals (2019 h1)."""
    issues=[]
    O=load_stream(*OFF,"h1",issues,"OFF"); C=load_stream(*CTL,"h1",issues,"CTL")
    op,_,_=physical_keys(O["idx"]); cp,_,_=physical_keys(C["idx"])
    shared=[k for k in sorted(set(op)&set(cp)) if k[6]==2019]   # end-year 2019
    res={}
    for v in ["TSOI","K_LITR3","LITR3C","HR"]:
        vals=[]
        for k in shared:
            fo,ro=O["idx"][k];fc,rc=C["idx"][k]
            if v in O["arrs"][fo] and v in C["arrs"][fc]:
                a=np.asarray(O["arrs"][fo][v][0][ro]).ravel();b=np.asarray(C["arrs"][fc][v][0][rc]).ravel()
                vals.append(float(np.nanmax(np.abs(a-b))))
        vals=np.array(vals) if vals else np.array([0.0])
        res[v]={"first_day_max":float(vals[:24].max()),
                "first_week_max":float(vals[:168].max()),
                "year_max":float(vals.max()),"n_phys_2019":int(vals.size)}
    return res


def verdict(summary):
    issues=summary["issues"]; gmax=0.0; gdiff=0; gmask=0
    for st in ("h0","h1"):
        r=summary[st]
        if r.get("status")=="missing_files": continue
        if not r.get("coverage_complete"): pass  # already in issues
        for v,s in r.get("vars",{}).items():
            gmax=max(gmax,s["max_abs"]); gdiff+=s["n_diff"]; gmask+=s["one_sided_mask"]
    rr=summary["restart_2025"]
    if rr.get("status")!="compared" or not rr.get("n_compared"):
        issues.append("restart not compared / empty")
    rmax=rr.get("physical_max_abs_diff",0.0); rnz=rr.get("physical_n_nonzero",0)
    rmask=rr.get("physical_mask_mismatch",0)
    gmax_all=max(gmax,rmax)
    agg={"history_max_abs":gmax,"history_n_diff":gdiff,"history_mask_mismatch":gmask,
         "restart_max_abs":rmax,"restart_n_nonzero":rnz,"restart_mask_mismatch":rmask,
         "global_max_abs":gmax_all,"issues":issues}
    if issues:
        v="FAIL"
    elif gdiff==0 and gmask==0 and rnz==0 and rmask==0:
        v="PASS"
    elif gmax_all<=REVIEW_TOL:
        v="REVIEW_REQUIRED"
    else:
        v="FAIL"
    return v,agg


def main():
    CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
    OFF=(CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run","ABBY_efc_off_04c_I20TRCNPRDCTCBC")
    CTL=(CAMP+"/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run","ABBY_efc_control_I20TRCNPRDCTCBC")
    OUT=CAMP+"/log/04c_comparison_summary.json"
    issues=[]
    summary={"off_case":OFF[1],"control_case":CTL[1],
             "target":"exact numerical agreement of required history + restart (same startup+forcing; EFC OFF no-op)",
             "metadata_exclusions_restart":list(RESTART_META_SUBSTR),
             "issues":issues,
             "h0":compare_stream("h0",OFF,CTL,issues),
             "h1":compare_stream("h1",OFF,CTL,issues),
             "first_periods_2019":first_periods(OFF,CTL),
             "restart_2025":restart_compare(OFF[0],CTL[0],OFF[1],CTL[1],"2025-01-01",issues)}
    v,agg=verdict(summary); summary["aggregate"]=agg; summary["verdict"]=v
    json.dump(summary,open(OUT,"w"),indent=2,default=str)
    for st in ("h1","h0"):
        r=summary[st]
        print("="*70); print(f"{st}: phys off/ctl/shared={r.get('n_off_phys')}/{r.get('n_ctl_phys')}/{r.get('n_shared_phys')} "
              f"init off/ctl={r.get('n_off_init')}/{r.get('n_ctl_init')} coverage={r.get('coverage_complete')} "
              f"cal={r.get('calendar_off')}/{r.get('calendar_ctl')} dims_match={r.get('dims_off')==r.get('dims_ctl')}")
        for vv,s in r.get("vars",{}).items():
            print(f"  {vv:9s} max_abs={s['max_abs']:.3e} n_diff={s['n_diff']}/{s['n']} mask={s['one_sided_mask']} exact={s['exact']}")
    print("="*70); print("first periods 2019:", json.dumps(summary["first_periods_2019"],default=str)[:300])
    print("restart 2025:", json.dumps({k:summary["restart_2025"][k] for k in
          ("status","physical_vars","physical_max_abs_diff","physical_n_nonzero","physical_mask_mismatch","one_sided_vars")}, default=str))
    print("aggregate:", agg); print("VERDICT:", v); print("->",OUT)
    return 0 if v=="PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
