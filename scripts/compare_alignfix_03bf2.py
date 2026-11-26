#!/usr/bin/env python3
"""Phase 03B-F2: compare the yearAlign-corrected branch run (03B-F2 alignfix)
against 03B-A (orig exe, correct yearAlign=2018) and 03B-D (new exe, wrong
yearAlign=2019). Align by decoded time_bounds, restrict to the 8760 hourly
intervals within calendar 2019. Also compare the 2020-01-01 ELM restart vs 03B-A.
"""
import glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset
VARS=["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR","K_LITR1","K_LITR2","K_LITR3","LITR3C","LITR3_HR","HR"]
FILL=1.0e36
CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
RUNS={
 "03B-A":(CAMP+"/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run","ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC"),
 "03B-D":(CAMP+"/ABBY/restart_diagnostic/ABBY_ctrlvertsoc_restart_newexe_I20TRCNPRDCTCBC/run","ABBY_ctrlvertsoc_restart_newexe_I20TRCNPRDCTCBC"),
 "03B-F2":(CAMP+"/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC/run","ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC"),
}
def h1(run,case):
    for f in sorted(glob.glob(os.path.join(run,f"{case}.elm.h1.*.nc"))):
        d=Dataset(f);t=d.variables['time'];yrs={x.year for x in cftime.num2date(t[:],t.units,t.calendar)};d.close()
        if 2019 in yrs: return f
    return None
def load(run,case):
    f=h1(run,case);d=Dataset(f);t=d.variables['time'];units=t.units;cal=getattr(t,'calendar','noleap')
    tb=np.asarray(d.variables[t.bounds][:],float);keys={}
    for i in range(tb.shape[0]):
        e=cftime.num2date(tb[i,1],units,cal);s=cftime.num2date(tb[i,0],units,cal)
        if (s.year,s.month,s.day,s.hour)>=(2019,1,1,0) and (e.year,e.month,e.day,e.hour)<=(2020,1,1,0) and s.year!=2018:
            keys[(e.year,e.month,e.day,e.hour,e.minute)]=i
    arr={v:(np.asarray(d.variables[v][:],float)) for v in VARS if v in d.variables}
    bad={v:(~np.isfinite(arr[v])|(np.abs(arr[v])>=0.9*FILL)) for v in arr}
    d.close();return os.path.basename(f),keys,arr,bad
def cmp(refl,ref,cmpl,cm):
    rf,rk,ra,rb=ref; cf,ck,ca,cb=cm
    sh=sorted(set(rk)&set(ck)); ri=[rk[k] for k in sh]; ci=[ck[k] for k in sh]
    out={"ref":refl,"cmp":cmpl,"ref_file":rf,"cmp_file":cf,"n_shared":len(sh),"ref_only":len(set(rk)-set(ck)),"cmp_only":len(set(ck)-set(rk)),"vars":{}}
    for v in VARS:
        if v in ra and v in ca:
            A=ra[v][ri].reshape(len(sh),-1);B=ca[v][ci].reshape(len(sh),-1)
            m=~(rb[v][ri]|cb[v][ci]).reshape(len(sh),-1)
            d=np.where(m,np.abs(A-B),np.nan);nv=int(m.sum())
            if nv:
                out["vars"][v]={"n_valid":nv,"max_abs_diff":float(np.nanmax(d)),"rmse":float(np.sqrt(np.nanmean(d**2))),"frac_exact_equal":float((A[m]==B[m]).mean())}
    mx=[r["max_abs_diff"] for r in out["vars"].values()]
    out["global_max_abs_diff"]=max(mx) if mx else None
    out["all_exact_equal"]=bool(mx) and all(x==0.0 for x in mx)
    return out
def crst(ref,cm):
    dr=Dataset(ref);dc=Dataset(cm);common=set(dr.variables)&set(dc.variables)
    META=("timemgr_","annsum_counter","tempavg_","nstep");pn=0;pmax=0.0;pnz=0;top=[]
    for v in sorted(common):
        va,vb=dr.variables[v],dc.variables[v]
        if va.dtype.kind not in ('f','i') or va.shape!=vb.shape: continue
        a=np.asarray(va[:],float);b=np.asarray(vb[:],float);mk=np.isfinite(a)&np.isfinite(b)&(np.abs(a)<0.9*FILL)&(np.abs(b)<0.9*FILL)
        if mk.sum()==0: continue
        dd=float(np.abs(a[mk]-b[mk]).max())
        if any(p in v.lower() for p in META): continue
        pn+=1;pmax=max(pmax,dd)
        if dd!=0.0: pnz+=1;top.append([v,dd])
    top.sort(key=lambda x:-x[1]);dr.close();dc.close()
    return {"physical_vars":pn,"physical_max_abs_diff":pmax,"physical_n_nonzero":pnz,"physical_top":top[:10]}
A=load(*RUNS["03B-A"]);D=load(*RUNS["03B-D"]);F=load(*RUNS["03B-F2"])
summary={"in2019_intervals":{"03B-A":len(A[1]),"03B-D":len(D[1]),"03B-F2":len(F[1])},
 "F2_vs_A_expect_bitwise":cmp("03B-A",A,"03B-F2",F),
 "F2_vs_D_expect_largegap":cmp("03B-D",D,"03B-F2",F)}
rF=RUNS["03B-F2"][0]+"/"+RUNS["03B-F2"][1]+".elm.r.2020-01-01-00000.nc"
rA=RUNS["03B-A"][0]+"/"+RUNS["03B-A"][1]+".elm.r.2020-01-01-00000.nc"
summary["restart2020_F2_vs_A"]=crst(rA,rF) if os.path.isfile(rA) and os.path.isfile(rF) else "missing"
json.dump(summary,open(CAMP+"/log/03b_f2_comparison_summary.json","w"),indent=2)
for key in ["F2_vs_A_expect_bitwise","F2_vs_D_expect_largegap"]:
    r=summary[key];print("="*64);print(key,":",r["cmp"],"vs",r["ref"]);print(f"  shared={r['n_shared']} global_max_abs={r['global_max_abs_diff']} all_exact={r['all_exact_equal']}")
    for v,s in r["vars"].items(): print(f"    {v:9s} max_abs={s['max_abs_diff']:.3e} rmse={s['rmse']:.3e} frac_exact={s['frac_exact_equal']:.4f}")
print("="*64);print("2020 restart F2 vs A:",json.dumps(summary["restart2020_F2_vs_A"],default=str)[:300])
