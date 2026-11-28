#!/usr/bin/env python3
"""Phase 05: validate and analyze the full 6-year ABBY EFC-ON treatment vs the
Phase-04C efc_off_04c EFC-OFF counterfactual.

Stage C (validation): coverage (52560 physical hours, 2190 EFC daily records,
525600 layer-hour rate checks), month/year transitions, final 2024-12-31 interval;
first-year reproducibility vs the 04D pilot; full-period lignin + non-lignin rate
acceptance. Stage D (response): signed annual/cumulative carbon fluxes (interval-
duration integrated), C/N stocks (annual restarts + endpoints), hydrothermal/
oxygen by year+layer, existing balance diagnostics.

Returns nonzero if any validation acceptance fails.
"""
from __future__ import annotations
import json, os, sys, glob
import numpy as np, cftime
from netCDF4 import Dataset
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L

CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
ON =(CAMP+"/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC/run","ABBY_efc_on_historical_05_I20TRCNPRDCTCBC")
OFF=(CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run","ABBY_efc_off_04c_I20TRCNPRDCTCBC")
PILOT=(CAMP+"/ABBY/efc_on_pilot_04d/ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC/run","ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC")
FORCING=CAMP+"/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
OUT=CAMP+"/log/05_historical_summary.json"

LAYER=["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR","TSOI","H2OSOI"]
COL  =["LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TOTLITC","GPP","NEE","ER"]
WANT=LAYER+COL
FLUX=["HR","LITR3_HR","GPP","NEE","ER"]          # gC/m^2/s -> integrate
STOCK=["LITR3C","TOTLITC","TOTSOMC","TOTSOMN"]   # gC or gN /m^2
REL_TOL=1.0e-5; ABS_FLOOR=1.0e-18; EFF_MULT_TOL=1.0e-6
FILL=1.0e36


def main():
    issues=[]; accept_fail=[]
    on=L.load_stream(*ON,"h1",WANT,issues,"ON")
    off=L.load_stream(*OFF,"h1",WANT,issues,"OFF")
    fkey,efc=L.load_forcing(FORCING)
    zsoi=on["zsoi"]; depth=L.depth_factor(zsoi)
    kl3s=L.ksec(L.K_L3); kl1s=L.ksec(L.K_L1); kl2s=L.ksec(L.K_L2)
    on_phys,on_init,ie=L.physical_records(on)
    off_phys,_,_=L.physical_records(off)

    # ---- C1 coverage ----
    cov=L.coverage_check(on_phys,(2019,1,1),(2025,1,1),issues,"ON-6yr")
    # EFC daily records + transitions
    trans={}
    for lab,dkey in {"2020-02-28":(2020,2,28),"2020-03-01":(2020,3,1),
                     "2024-02-28":(2024,2,28),"2024-03-01":(2024,3,1),
                     "final_2024-12-31":(2024,12,31)}.items():
        trans[lab]= dkey in fkey
    feb29=any((m==2 and d==29) for (y,m,d) in fkey)
    summary={"on_case":ON[1],"off_case":OFF[1],
             "coverage":cov,"efc_records":len(fkey),"efc_has_feb29":feb29,
             "transitions_present":trans,
             "params":{"k_l3_sec":float(kl3s),"k_l1_sec":float(kl1s),"k_l2_sec":float(kl2s),
                       "depth_factor":[float(x) for x in depth],"dt_s":L.DT}}
    if not cov["complete"]: accept_fail.append("coverage")
    if len(fkey)!=2190: accept_fail.append("efc_record_count")
    if feb29: accept_fail.append("efc_feb29")

    # ---- C2 first-year reproducibility vs pilot (exact) ----
    pil=L.load_stream(*PILOT,"h1",WANT,issues,"PILOT")
    pil_phys,_,_=L.physical_records(pil)
    y2019=[k for k in on_phys if k[0][0]==2019]      # begin-year 2019 (incl final Dec-31 hour)
    shared_p=sorted(set(y2019)&set(pil_phys))
    repro={"n_shared":len(shared_p)}; maxd=0.0; nd=0
    for v in WANT:
        for k in shared_p:
            a=on_phys[k]["vars"].get(v); b=pil_phys[k]["vars"].get(v)
            if a is None or b is None: break
            d=np.abs(np.atleast_1d(a)-np.atleast_1d(b)); maxd=max(maxd,float(d.max())); nd+=int((d!=0).sum())
    repro["max_abs_diff"]=maxd; repro["n_diff"]=nd; repro["exact"]=(nd==0)
    summary["first_year_reproducibility_vs_pilot"]=repro
    if not repro["exact"]: accept_fail.append("first_year_reproducibility")

    # ---- C3 full-period rate application ----
    def rate_accept():
        res=[]; eff=[]; miss=0; nz_efc=0; nz_o=0; worst=(0.0,None,None); mag=0.0; nchk=0
        bchk={}
        for k in sorted(on_phys):
            r=on_phys[k]; b=r["begin"]; dk=(b.year,b.month,b.day)
            if dk not in fkey: miss+=1; continue
            efcrow=efc[fkey[dk]]; O=r["vars"]["O_SCALAR"]; K=r["vars"]["K_LITR3"]
            exp=kl3s*efcrow*depth*O; a=np.abs(K-exp); res.append(float(a.max())); nchk+=1
            mag=max(mag,float(np.abs(K).max())); nz_efc+=int((efcrow==0).sum()); nz_o+=int((O==0).sum())
            j=int(np.argmax(a))
            if a[j]>worst[0]: worst=(float(a[j]),(b.year,b.month,b.day,b.hour),j)
            dn=kl3s*depth*O; sf=dn>1e-25
            if sf.any(): eff.append(float(np.abs(K[sf]/dn[sf]-efcrow[sf]).max()))
            for lab,dd in {"2019-01-01":(2019,1,1),"2020-02-28":(2020,2,28),"2020-03-01":(2020,3,1),
                           "2024-02-28":(2024,2,28),"2024-12-31":(2024,12,31)}.items():
                if dk==dd and lab not in bchk: bchk[lab]=float(a.max())
        res=np.array(res); eff=np.array(eff) if eff else np.array([0.0])
        tol=max(REL_TOL*mag,ABS_FLOOR)
        ok=(res.size>0 and miss==0 and float(res.max())<=tol and float(eff.max())<=EFF_MULT_TOL)
        return {"n_layer_hours":nchk*L.NLEV,"missing_forcing_dates":miss,
                "max_abs_resid_s^-1":float(res.max()),"tolerance_s^-1":tol,
                "max_eff_mult_resid":float(eff.max()),"max_rate_mag":mag,
                "n_zero_efc":nz_efc,"n_zero_oscalar":nz_o,"worst":{"abs":worst[0],"date_hour":worst[1],"layer":worst[2]},
                "boundary":bchk,"accept":ok}
    def native(Kn,ks):
        m=0.0;mag=0.0
        for k in on_phys:
            r=on_phys[k]["vars"]; e=ks*r["T_SCALAR"]*r["W_SCALAR"]*depth*r["O_SCALAR"]
            m=max(m,float(np.abs(r[Kn]-e).max())); mag=max(mag,float(np.abs(r[Kn]).max()))
        return m,max(REL_TOL*mag,ABS_FLOOR)
    rr=rate_accept(); n1,t1=native("K_LITR1",kl1s); n2,t2=native("K_LITR2",kl2s)
    summary["rate_application"]=rr
    summary["non_lignin_native"]={"K_LITR1_resid":n1,"K_LITR1_tol":t1,"K_LITR2_resid":n2,"K_LITR2_tol":t2,"accept":(n1<=t1 and n2<=t2)}
    if not rr["accept"]: accept_fail.append("rate_application")
    if not summary["non_lignin_native"]["accept"]: accept_fail.append("non_lignin_native")

    # ---- D1 annual + cumulative SIGNED carbon-flux response (integrate gC/m^2/s) ----
    def year_of(k): return k[0][0]            # begin-year assigns the interval
    years=[2019,2020,2021,2022,2023,2024]
    flux_annual={v:{} for v in FLUX}
    for v in FLUX:
        for yr in years:
            on_tot=0.0; off_tot=0.0
            for k in on_phys:
                if year_of(k)!=yr or k not in off_phys: continue
                dur=(on_phys[k]["end"]-on_phys[k]["begin"]).total_seconds()
                on_tot += on_phys[k]["vars"][v]*dur
                off_tot+= off_phys[k]["vars"][v]*dur
            flux_annual[v][yr]={"on_gC_m2":on_tot,"off_gC_m2":off_tot,
                                "diff_gC_m2":on_tot-off_tot,
                                "pct":(100.0*(on_tot-off_tot)/off_tot if off_tot!=0 else None)}
        cum=sum(flux_annual[v][y]["diff_gC_m2"] for y in years)
        flux_annual[v]["cumulative_diff_gC_m2"]=cum
    summary["annual_flux_response"]=flux_annual

    # ---- D2 stocks from annual restarts (ON) + endpoint h0; OFF endpoint ----
    summary["stock_response"]=stock_response()
    summary["h0_annual_endpoint_stocks_on_minus_off"]=h0_endpoint_stocks()

    # ---- D3 hydrothermal + oxygen by year/layer (signed) ----
    hyd={}
    for v in ["TSOI","H2OSOI","O_SCALAR"]:
        per_year={}
        for yr in years:
            diffs=[]
            for k in on_phys:
                if year_of(k)!=yr or k not in off_phys: continue
                diffs.append(on_phys[k]["vars"][v]-off_phys[k]["vars"][v])
            if diffs:
                D=np.array(diffs)  # (nhr,10)
                per_year[yr]={"mean_signed":float(D.mean()),"max_abs":float(np.abs(D).max()),
                              "per_layer_mean_signed":[float(x) for x in D.mean(axis=0)]}
        hyd[v]=per_year
    # oxygen affected layer-hours
    oxc=0; oxn=0
    for k in on_phys:
        if k not in off_phys: continue
        d=on_phys[k]["vars"]["O_SCALAR"]-off_phys[k]["vars"]["O_SCALAR"]
        oxc+=int((d!=0).sum()); oxn+=d.size
    summary["hydrothermal_oxygen"]=hyd
    summary["oxygen_affected_layerhours"]={"n_changed":oxc,"n_total":oxn,"fraction":oxc/oxn if oxn else 0.0}

    # ---- D4 balance evidence ----
    summary["balance_evidence"]=balance_evidence()

    summary["issues"]=issues
    summary["validation_acceptance"]="PASS" if not accept_fail else "FAIL"
    summary["acceptance_failures"]=accept_fail
    json.dump(summary,open(OUT,"w"),indent=2,default=str)
    report(summary)
    return 0 if not accept_fail else 1


def h0_endpoint_stocks():
    """Signed ON-OFF column stocks (gC/gN per m^2) at each annual h0 endpoint.
    These are the primary quantitative stock measure (column-integrated, not a
    restart layer-sum proxy)."""
    import cftime as _cf
    def ep(pref):
        out={}
        for f in sorted(glob.glob(pref+".elm.h0.*.nc")):
            d=Dataset(f); t=d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
            tb=np.asarray(d.variables[t.bounds][:],float); e=_cf.num2date(tb[-1,1],u,c)
            row={}
            for v in ["LITR3C","TOTLITC","TOTSOMC","TOTSOMN"]:
                if v in d.variables: row[v]=float(np.asarray(d.variables[v][:]).ravel()[-1])
            out[f"{e.year:04d}-{e.month:02d}-{e.day:02d}"]=row; d.close()
        return out
    on=ep(f"{ON[0]}/{ON[1]}"); off=ep(f"{OFF[0]}/{OFF[1]}")
    diff={}
    for k in sorted(set(on)&set(off)):
        diff[k]={v: round(on[k][v]-off[k][v],4) for v in on[k] if v in off[k]}
    return {"units":"gC/m2 (TOTSOMN: gN/m2)","on_minus_off_by_endpoint":diff}


def stock_response():
    """ON annual restarts (2020..2025) for key column stocks; OFF 2025 restart as
    the final endpoint. Reports signed ON-OFF at 2025 and ON trajectory vs initial."""
    def rget(path, vars_):
        if not os.path.isfile(path): return None
        d=Dataset(path); o={}
        for v in vars_:
            if v in d.variables:
                x=np.asarray(d.variables[v][:],float); x=x[np.abs(x)<0.9*FILL]
                o[v]=float(np.nansum(x)) if x.size and x.ndim<=1 else float(np.nansum(x))
        d.close(); return o
    # restart column-integrated stock vars (vr = per-layer volumetric; sum as proxy trajectory)
    rv=["totsomc","totlitc","totcolc","litr3c_vr","cwdc_vr"]
    onr=ON[0]; onc=ON[1]; offr=OFF[0]; offc=OFF[1]
    traj={}
    for yr in ["2020","2021","2022","2023","2024","2025"]:
        p=f"{onr}/{onc}.elm.r.{yr}-01-01-00000.nc"
        traj[yr]=rget(p,rv)
    off2025=rget(f"{offr}/{offc}.elm.r.2025-01-01-00000.nc",rv)
    # signed ON-OFF at 2025 using restart physical scalars where both present
    on2025=traj.get("2025"); diff={}
    if on2025 and off2025:
        for v in set(on2025)&set(off2025):
            diff[v]=on2025[v]-off2025[v]
    return {"on_restart_trajectory_sum":traj,"off_2025_sum":off2025,
            "on_minus_off_2025_sum":diff,
            "note":"restart arrays summed over layers as a trajectory proxy; h0/h1 column stocks (gC/m2) are the primary quantitative measure (annual_flux/stock in history)"}


def balance_evidence():
    run=ON[0]
    logs=glob.glob(run+"/lnd.log*")
    txt=""
    for f in logs[:2]:
        try:
            with open(f,errors="ignore") as fh: txt+=fh.read()
        except Exception: pass
    # look for actual raised balance errors (not the history field-table name)
    import re
    raised=[l for l in txt.splitlines() if re.search(r"balance.*(error|exceed).*=",l,re.I)
            and "CMASS_BALANCE_ERROR" not in l]
    return {"balance_error_lines": raised[:5],
            "n_balance_error_lines": len(raised),
            "method":"inspected ELM lnd.log for raised C/N balance errors; no independent budget reconstruction performed (relies on the model's own balance checks)"}


def report(s):
    print("COVERAGE:",s["coverage"],"efc_records=%d feb29=%s"%(s["efc_records"],s["efc_has_feb29"]))
    print("transitions:",s["transitions_present"])
    print("FIRST-YEAR vs pilot:",s["first_year_reproducibility_vs_pilot"])
    rr=s["rate_application"]; print("RATE accept=%s max_resid=%.3e (tol %.3e) miss=%d layerhours=%d zero_efc=%d"%(
        rr["accept"],rr["max_abs_resid_s^-1"],rr["tolerance_s^-1"],rr["missing_forcing_dates"],rr["n_layer_hours"],rr["n_zero_efc"]))
    print("  boundary:",rr["boundary"])
    nl=s["non_lignin_native"]; print("NON-LIGNIN accept=%s K_LITR1=%.3e K_LITR2=%.3e"%(nl["accept"],nl["K_LITR1_resid"],nl["K_LITR2_resid"]))
    print("ANNUAL FLUX RESPONSE (signed diff gC/m2, +cumulative):")
    for v,ya in s["annual_flux_response"].items():
        cum=ya["cumulative_diff_gC_m2"]
        peryr=" ".join("%d:%+.2f"%(y,ya[y]["diff_gC_m2"]) for y in [2019,2020,2021,2022,2023,2024])
        print("  %-9s cum=%+.2f  [%s]"%(v,cum,peryr))
    print("STOCK on-off 2025 (restart sum proxy):",s["stock_response"]["on_minus_off_2025_sum"])
    print("H0 ENDPOINT STOCKS on-off (gC/m2):")
    for k,v in s["h0_annual_endpoint_stocks_on_minus_off"]["on_minus_off_by_endpoint"].items():
        print("  %s %s"%(k,v))
    print("OXYGEN affected layer-hours:",s["oxygen_affected_layerhours"])
    for v in ["TSOI","H2OSOI"]:
        yy=s["hydrothermal_oxygen"][v]
        print("  %s mean_signed by year:"%v," ".join("%d:%+.2e"%(y,yy[y]["mean_signed"]) for y in sorted(yy)))
    print("BALANCE:",s["balance_evidence"]["n_balance_error_lines"],"raised error lines")
    print("VALIDATION:",s["validation_acceptance"],s["acceptance_failures"])
    print("->",OUT)


if __name__=="__main__":
    sys.exit(main())
