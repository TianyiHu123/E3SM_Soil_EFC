#!/usr/bin/env python
"""Focused regressions for the Phase 04C comparator acceptance functions
(scripts/compare_efc_off_04c.py). Exercises the ACTUAL diff_record / restart_compare
/ verdict logic with tiny synthetic datasets. Not a new framework; no model runs.

Demonstrates the comparator:
  * accepts a complete equal example;
  * rejects a missing required restart;
  * rejects duplicate / missing required intervals;
  * reports required variable / shape differences;
  * reports asymmetric valid-value masks.
Exit 0 only if all checks behave as intended.
"""
import os, sys, tempfile, importlib.util
import numpy as np
from netCDF4 import Dataset

HERE = os.path.dirname(os.path.abspath(__file__))
CMP = os.path.normpath(os.path.join(HERE, "..", "..", "scripts", "compare_efc_off_04c.py"))
spec = importlib.util.spec_from_file_location("cmp04c", CMP)
cmp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cmp)

FAILS = []
def check(name, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")
    if not cond: FAILS.append(name)


def write_hist(path, case, stream, year, offsets_hours, variables, nlev=10,
               fill_bad=None, dup=False):
    """Minimal h1-like file: time + time_bounds + levdcmp + variables(time,levdcmp)."""
    f = os.path.join(path, f"{case}.elm.{stream}.{year}-01-01-00000.nc")
    n = len(offsets_hours)
    with Dataset(f, "w", format="NETCDF4") as d:
        d.createDimension("time", n); d.createDimension("levdcmp", nlev); d.createDimension("hist_interval", 2)
        t = d.createVariable("time","f8",("time",)); t.units=f"days since {year}-01-01 00:00:00"
        t.calendar="noleap"; t.bounds="time_bounds"
        tb = d.createVariable("time_bounds","f8",("time","hist_interval"))
        hrs = list(offsets_hours)
        if dup and n>=2: hrs[1]=hrs[0]   # duplicate interval
        for i,h in enumerate(hrs):
            tb[i,0]=(h-1)/24.0; tb[i,1]=h/24.0
        t[:]=[tb[i,1] for i in range(n)]
        lv=d.createVariable("levdcmp","i4",("levdcmp",)); lv[:]=np.arange(1,nlev+1)
        for v,val in variables.items():
            x=d.createVariable(v,"f8",("time","levdcmp")); arr=np.full((n,nlev),val,float)
            if fill_bad and v in fill_bad:
                arr[fill_bad[v]]=1.0e36    # invalid
            x[:]=arr
    return f


def write_restart(path, case, date, variables, nlev=10):
    f=os.path.join(path, f"{case}.elm.r.{date}-00000.nc")
    with Dataset(f,"w",format="NETCDF4") as d:
        d.createDimension("lev",nlev)
        for v,val in variables.items():
            if isinstance(val,tuple):  # (value, shape_n)
                d.createDimension(f"d_{v}", val[1]); x=d.createVariable(v,"f8",(f"d_{v}",)); x[:]=np.full(val[1],val[0])
            else:
                x=d.createVariable(v,"f8",("lev",)); x[:]=np.full(nlev,val)
    return f


def main():
    base=tempfile.mkdtemp(prefix="cmp04c_test_")
    # --- diff_record: equal, numeric diff, shape diff, asymmetric mask ---
    iss=[]
    a=np.full((10,),0.5); b=np.full((10,),0.5); m=np.zeros(10,bool)
    r=cmp.diff_record(a,m,b,m,iss,"eq"); check("diff_equal", r["ndiff"]==0 and r["one_sided_mask"]==0 and r["max"]==0.0)
    b2=b.copy(); b2[3]=0.6
    r=cmp.diff_record(a,m,b2,m,iss,"ne"); check("diff_numeric", r["ndiff"]==1 and abs(r["max"]-0.1)<1e-9)
    iss2=[]; r=cmp.diff_record(a,m,np.full((8,),0.5),np.zeros(8,bool),iss2,"shp")
    check("diff_shape_reported", r is None and any("shape mismatch" in s for s in iss2))
    ma=m.copy(); ma[2]=True   # one-sided invalid
    r=cmp.diff_record(a,ma,b,m,iss,"mask"); check("diff_asym_mask", r["one_sided_mask"]==1)

    # --- interval_key duplicate detection via load_stream ---
    import cftime
    d1=os.path.join(base,"runA"); os.makedirs(d1,exist_ok=True)
    write_hist(d1,"A","h1",2019,[1,2,3],{"K_LITR3":0.1}, dup=True)
    iss3=[]; S=cmp.load_stream(d1,"A","h1",iss3,"A")
    check("duplicate_interval_detected", any("duplicate interval" in s for s in iss3))

    # --- restart_compare: equal, missing, shape mismatch, one-sided var ---
    rc=os.path.join(base,"rctl"); ro=os.path.join(base,"roff"); os.makedirs(rc); os.makedirs(ro)
    write_restart(rc,"CTL","2020-01-01",{"litr3c_vr":1.0,"soil1c_vr":2.0})
    write_restart(ro,"OFF","2020-01-01",{"litr3c_vr":1.0,"soil1c_vr":2.0})
    iss4=[]; r=cmp.restart_compare(ro,rc,"OFF","CTL","2020-01-01",iss4)
    check("restart_equal", r["status"]=="compared" and r["physical_n_nonzero"]==0 and r["n_compared"])
    iss5=[]; r=cmp.restart_compare(ro,rc,"OFF","CTL","2099-01-01",iss5)
    check("restart_missing_rejected", r["status"] in ("off_missing","ctl_missing") and any("restart missing" in s for s in iss5))
    # one-sided var + shape mismatch
    write_restart(ro,"OFF2","2021-01-01",{"litr3c_vr":1.0,"extra_vr":3.0})
    write_restart(rc,"CTL2","2021-01-01",{"litr3c_vr":(1.0,5)})  # different shape
    iss6=[]; r=cmp.restart_compare(ro,rc,"OFF2","CTL2","2021-01-01",iss6)
    check("restart_one_sided_var", any("one-sided physical vars" in s for s in iss6))
    check("restart_shape_mismatch", any("shape mismatch" in s for s in iss6))

    # --- verdict structural gating ---
    good={"issues":[],"h0":{"vars":{"X":{"max_abs":0.0,"n_diff":0,"one_sided_mask":0}}},
          "h1":{"vars":{"X":{"max_abs":0.0,"n_diff":0,"one_sided_mask":0}}},
          "restart_2025":{"status":"compared","n_compared":True,"physical_max_abs_diff":0.0,
                          "physical_n_nonzero":0,"physical_mask_mismatch":0}}
    v,_=cmp.verdict(good); check("verdict_pass_when_clean", v=="PASS")
    bad=dict(good); bad["issues"]=["coverage incomplete"]
    v,_=cmp.verdict({**good,"issues":["x"]}); check("verdict_fail_on_issue", v=="FAIL")
    nr={**good,"issues":[],"restart_2025":{"status":"missing","n_compared":False}}
    v,_=cmp.verdict(nr); check("verdict_fail_no_restart", v=="FAIL")

    import shutil; shutil.rmtree(base)
    print("="*50)
    if FAILS: print("COMPARATOR TESTS FAILED:",FAILS); return 1
    print("ALL COMPARATOR TESTS PASSED"); return 0


if __name__=="__main__":
    sys.exit(main())
