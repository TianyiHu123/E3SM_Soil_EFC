#!/usr/bin/env python3
"""Phase 04D (closeout): analyze the 2019 EFC-ON pilot with COMPLETE physical
coverage and an EXPLICIT rate-application acceptance check.

Fixes vs the initial pilot analysis:
  * reads ALL h1 files (the final hour 2019-12-31 23:00 -> 2020-01-01 00:00 lives
    in the 2020-named file); keys records by full interval bounds; separates the
    initialization-boundary record; verifies the 8760-hour physical schedule.
  * rate reconstruction is a pass/FAIL acceptance with a tolerance justified by
    rate magnitude (~1e-7 1/s) and float32 history precision; zero-forcing /
    zero-modifier cases are checked directly (not by division); nonzero exit on fail.
  * ON-OFF responses are SIGNED (mean diff), distinguishing magnitude from
    direction; percentages only where a meaningful denominator exists.

Returns nonzero if coverage or the rate-acceptance check fails.
"""
from __future__ import annotations
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L

CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
ON =(CAMP+"/ABBY/efc_on_pilot_04d/ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC/run","ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC")
OFF=(CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run","ABBY_efc_off_04c_I20TRCNPRDCTCBC")
FORCING=CAMP+"/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
OUT=CAMP+"/log/04d_pilot_summary.json"

WANT=["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR",
      "LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TSOI","H2OSOI"]
# History is float32: residuals scale with each rate's magnitude (float32 rel eps
# ~1.2e-7). Accept if max|resid| <= REL_TOL * max|rate| (REL_TOL safely above
# float32 eps, far below any real misapplication). Also require a small absolute
# floor for near-zero rates.
REL_TOL  = 1.0e-5
ABS_FLOOR = 1.0e-18   # s^-1
EFF_MULT_TOL = 1.0e-6


def main():
    issues=[]
    on=L.load_stream(*ON,"h1",WANT,issues,"ON")
    off=L.load_stream(*OFF,"h1",WANT,issues,"OFF")
    fkey,efc=L.load_forcing(FORCING)
    zsoi=on["zsoi"]; depth=L.depth_factor(zsoi)
    kl3s=L.ksec(L.K_L3); kl1s=L.ksec(L.K_L1); kl2s=L.ksec(L.K_L2)

    on_phys,on_init,init_end=L.physical_records(on, start_ymd=(2019,1,1))
    off_phys,_,_=L.physical_records(off, start_ymd=(2019,1,1))
    cov=L.coverage_check(on_phys,(2019,1,1),(2020,1,1),issues,"ON-pilot")

    summary={"on_case":ON[1],"off_case":OFF[1],
             "params":{"k_l3_cn":L.K_L3,"k_l3_sec":float(kl3s),"k_l1_sec":float(kl1s),
                       "k_l2_sec":float(kl2s),"decomp_depth_efolding_m":L.DECOMP_DEPTH_EFOLDING,
                       "dt_s":L.DT,"zsoi_m":[float(z) for z in zsoi[:L.NLEV]],
                       "depth_factor":[float(x) for x in depth]},
             "coverage":cov,"init_end_excluded":list(init_end),
             "n_physical":len(on_phys),"rel_tol":REL_TOL}

    # ---- rate acceptance over ALL physical intervals x 10 layers ----
    def recon_accept():
        res_abs=[]; eff_res=[]; worst=(0.0,None,None,None,None); n_checked=0
        n_zero_efc=0; n_zero_o=0; miss_date=0; bchk={}; max_mag=0.0
        for k in sorted(on_phys):
            r=on_phys[k]; b=r["begin"]; dk=(b.year,b.month,b.day)
            if dk not in fkey: miss_date+=1; continue
            efcrow=efc[fkey[dk]]; O=r["vars"]["O_SCALAR"]; Kobs=r["vars"]["K_LITR3"]
            exp=kl3s*efcrow*depth*O
            a=np.abs(Kobs-exp); res_abs.append(float(a.max())); n_checked+=1
            max_mag=max(max_mag,float(np.abs(Kobs).max()))
            jmax=int(np.argmax(a))
            if a[jmax]>worst[0]:
                worst=(float(a[jmax]),(b.year,b.month,b.day,b.hour),jmax,float(Kobs[jmax]),float(exp[jmax]))
            n_zero_efc+=int((efcrow==0).sum()); n_zero_o+=int((O==0).sum())
            denom=kl3s*depth*O; safe=denom>1e-25
            if safe.any(): eff_res.append(float(np.abs(Kobs[safe]/denom[safe]-efcrow[safe]).max()))
            for lab,(yy,mm,dd) in {"jan01":(2019,1,1),"feb28":(2019,2,28),"mar01":(2019,3,1),
                                   "jul15":(2019,7,15),"dec31":(2019,12,31)}.items():
                if dk==(yy,mm,dd) and lab not in bchk:
                    bchk[lab]={"begin":[b.year,b.month,b.day,b.hour],"resid":float(a.max()),
                               "efc0":float(efcrow[0]),"efc9":float(efcrow[9])}
        res_abs=np.array(res_abs); eff_res=np.array(eff_res) if eff_res else np.array([0.0])
        tol=max(REL_TOL*max_mag, ABS_FLOOR)
        return {"n_layer_hours_checked":n_checked*L.NLEV,"n_records":n_checked,
                "missing_forcing_dates":miss_date,"max_rate_magnitude_s^-1":max_mag,
                "tolerance_s^-1":tol,
                "max_abs_resid_s^-1":float(res_abs.max()) if res_abs.size else None,
                "mean_abs_resid_s^-1":float(res_abs.mean()) if res_abs.size else None,
                "max_effective_multiplier_resid":float(eff_res.max()),
                "n_zero_efc_layerhours":n_zero_efc,"n_zero_oscalar_layerhours":n_zero_o,
                "worst":{"abs":worst[0],"date_hour":worst[1],"layer":worst[2],
                         "observed":worst[3],"expected":worst[4]},
                "boundary_checks":bchk,
                "accept": (res_abs.size>0 and miss_date==0
                           and float(res_abs.max())<=tol
                           and float(eff_res.max())<=EFF_MULT_TOL)}
    rr=recon_accept(); summary["rate_reconstruction"]=rr

    # ---- non-lignin native formula (ON's own modifiers) ----
    def native(Kname,ksec_v):
        m=0.0; mag=0.0
        for k in on_phys:
            r=on_phys[k]["vars"]; exp=ksec_v*r["T_SCALAR"]*r["W_SCALAR"]*depth*r["O_SCALAR"]
            m=max(m,float(np.abs(r[Kname]-exp).max())); mag=max(mag,float(np.abs(r[Kname]).max()))
        return m, max(REL_TOL*mag, ABS_FLOOR)
    n1,t1=native("K_LITR1",kl1s); n2,t2=native("K_LITR2",kl2s)
    summary["non_lignin_native"]={"K_LITR1_max_abs_resid":n1,"K_LITR1_tol":t1,
                                  "K_LITR2_max_abs_resid":n2,"K_LITR2_tol":t2,
                                  "accept": n1<=t1 and n2<=t2}

    # ---- SIGNED ON-OFF response over shared physical intervals ----
    shared=sorted(set(on_phys)&set(off_phys))
    resp={}
    for v in WANT:
        don=[]; doff=[]
        for k in shared:
            a=on_phys[k]["vars"].get(v); b=off_phys[k]["vars"].get(v)
            if a is None or b is None: break
            don.append(np.atleast_1d(a)); doff.append(np.atleast_1d(b))
        if not don: resp[v]={"status":"missing"}; continue
        A=np.concatenate(don); B=np.concatenate(doff); D=A-B
        offmag=float(np.nanmax(np.abs(B))) or 1.0
        resp[v]={"mean_signed_diff":float(np.nanmean(D)),      # sign preserved
                 "max_abs_diff":float(np.nanmax(np.abs(D))),
                 "max_abs_rel_to_off":float(np.nanmax(np.abs(D))/offmag),
                 "n_changed_layerhours":int((D!=0).sum()),"n":int(D.size)}
    summary["on_vs_off_2019_signed"]=resp
    summary["shared_physical"]=len(shared)

    # end-of-2019 per-layer hydrothermal (signed)
    lastk=max(shared)
    def perlayer_signed(v):
        return [float(x) for x in (on_phys[lastk]["vars"][v]-off_phys[lastk]["vars"][v])]
    summary["hydrothermal_end2019_signed_per_layer"]={"TSOI":perlayer_signed("TSOI"),
                                                       "H2OSOI":perlayer_signed("H2OSOI")}
    summary["issues"]=issues
    accept = (cov["complete"] and rr["accept"] and summary["non_lignin_native"]["accept"] and not issues)
    summary["acceptance"]= "PASS" if accept else "FAIL"

    json.dump(summary,open(OUT,"w"),indent=2,default=str)
    print("coverage:",cov)
    print("RATE accept=%s max_abs_resid=%.3e s^-1 (tol %.3e) eff_mult_resid=%.3e miss_dates=%d checked_layerhours=%d"%(
        rr["accept"],rr["max_abs_resid_s^-1"],rr["tolerance_s^-1"],rr["max_effective_multiplier_resid"],
        rr["missing_forcing_dates"],rr["n_layer_hours_checked"]))
    print("  worst:",rr["worst"]); print("  zero EFC layer-hours=%d zero O_SCALAR=%d"%(rr["n_zero_efc_layerhours"],rr["n_zero_oscalar_layerhours"]))
    print("  boundary:",json.dumps(rr["boundary_checks"]))
    print("non-lignin native accept=%s K_LITR1=%.3e K_LITR2=%.3e"%(summary["non_lignin_native"]["accept"],
          summary["non_lignin_native"]["K_LITR1_max_abs_resid"],summary["non_lignin_native"]["K_LITR2_max_abs_resid"]))
    print("ON-OFF 2019 SIGNED (mean_signed / max_abs / rel):")
    for v,s in resp.items():
        if "mean_signed_diff" in s:
            print("  %-9s mean=%+.3e max_abs=%.3e rel=%.3e nchg=%d/%d"%(v,s["mean_signed_diff"],s["max_abs_diff"],s["max_abs_rel_to_off"],s["n_changed_layerhours"],s["n"]))
    print("ACCEPTANCE:",summary["acceptance"]); print("->",OUT)
    return 0 if accept else 1


if __name__=="__main__":
    sys.exit(main())
