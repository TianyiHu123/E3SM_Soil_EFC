#!/usr/bin/env python3
"""Phase 04D: analyze the 2019 EFC-ON pilot.

Validates that the prescribed daily/layer EFC multiplier was actually applied to
the lignin decomposition rate K_LITR3, that non-lignin rates keep their native
formulas, and summarizes the ON-vs-OFF response against the paired Phase-04C
efc_off_04c 2019 interval.

Rate reconstruction (ordinary vertical CN path; from the campaign SourceMod
DecompCascadeCNMod.F90 line ~1068):
    k_l3_sec   = (1 - exp(-k_l3_cn * dt/86400)) / dt           # 1/s
    depth(j)   = exp(-zsoi(j) / decomp_depth_efolding)
    K_LITR3_ON(t,j) = k_l3_sec * EFC(begin_date(t), j) * depth(j) * O_SCALAR_ON(t,j)
and similarly for the NATIVE litter pools (unchanged formula):
    K_LITRp(t,j) = (1-exp(-k_lp_cn*dt/86400))/dt * T_SCALAR * W_SCALAR * depth(j) * O_SCALAR
Reconstruction uses the model's own grid/params and the ON run's own scalars; no
scaling coefficient is fit. Hourly history is instantaneous-at-end-of-step for
scalars/rates here (hist is averaged in general; for a 1-hour nhtfrq=-1 interval
the average equals the single model step), so direct per-record comparison is
valid. The EFC multiplier is held constant within a day (begin-of-interval date).
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
ON =(CAMP+"/ABBY/efc_on_pilot_04d/ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC/run","ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC")
OFF=(CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run","ABBY_efc_off_04c_I20TRCNPRDCTCBC")
FORCING=CAMP+"/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
OUT=CAMP+"/log/04d_pilot_summary.json"

K_L1=1.20397280432594; K_L2=0.0725706928348355; K_L3=0.0140989243795016
EFOLD=0.33; DT=3600.0; NLEV=10; FILL=1.0e36


def ksec(k_cn):  # per-second rate factor as the model computes it
    return (1.0 - np.exp(-k_cn * DT/86400.0)) / DT


def load_h1(run, case):
    f=sorted(glob.glob(os.path.join(run,f"{case}.elm.h1.2019-*.nc")))[0]
    d=Dataset(f); t=d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
    tb=np.asarray(d.variables[t.bounds][:],float)
    begin=[cftime.num2date(tb[i,0],u,c) for i in range(tb.shape[0])]
    end  =[cftime.num2date(tb[i,1],u,c) for i in range(tb.shape[0])]
    zsoi=np.asarray(d.variables["levgrnd"][:],float)[:NLEV]
    def rd(v):
        if v not in d.variables: return None
        x=np.asarray(d.variables[v][:],float)
        if x.ndim==3:   return x[:, :NLEV, 0]    # (time, 10) layer var
        if x.ndim==2:   return x[:, 0]           # (time,) column var
        return x
    data={v:rd(v) for v in ["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR",
                            "O_SCALAR","LITR3C","LITR3_HR","HR","TSOI","H2OSOI",
                            "TOTSOMC","TOTSOMN"]}
    d.close()
    return begin, end, zsoi, data, f


def load_forcing():
    d=Dataset(FORCING); t=d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
    tv=np.asarray(t[:]); dates=cftime.num2date(tv,u,c)
    key={(dt.year,dt.month,dt.day):i for i,dt in enumerate(dates)}
    efc=np.asarray(d.variables["efc_lignin_scalar"][:],float)  # (time=2190, lev=10)
    d.close(); return key, efc


def physical_mask(begin, end):
    # init-boundary record ends at the min end-instant (2019-01-01 00:00 start);
    # physical intervals have end > the start instant.
    ends=[(e.year,e.month,e.day,e.hour,e.minute,e.second) for e in end]
    init_end=min(ends)
    return [i for i in range(len(end)) if ends[i]!=init_end], init_end


def main():
    begin,end,zsoi,ON_d,onf=load_h1(*ON)
    _,_,_,OFF_d,offf=load_h1(*OFF)
    fkey,efc=load_forcing()
    depth=np.exp(-zsoi/EFOLD)                       # (10,)
    kl3s=ksec(K_L3); kl1s=ksec(K_L1); kl2s=ksec(K_L2)
    phys,init_end=physical_mask(begin,end)
    nrec=len(begin)
    summary={"on_case":ON[1],"off_case":OFF[1],
             "params":{"k_l1_cn":K_L1,"k_l2_cn":K_L2,"k_l3_cn":K_L3,
                       "decomp_depth_efolding_m":EFOLD,"dt_s":DT,
                       "k_l3_sec":float(kl3s),"zsoi_m":[float(z) for z in zsoi],
                       "depth_factor":[float(x) for x in depth]},
             "n_h1_records":nrec,"n_physical":len(phys),
             "init_end_excluded":list(init_end)}

    # ---- 7.2 reconstruct K_LITR3_ON vs observed (all phys records, 10 layers) ----
    Kobs=ON_d["K_LITR3"]; Oon=ON_d["O_SCALAR"]
    res_abs=[]; res_rel=[]; worst=None; eff_mult_res=[]
    boundary_checks=[]
    # distinguishable-date spot checks: pick begin-dates with distinct EFC columns
    spot_targets={}
    for i in phys:
        b=begin[i]; k=(b.year,b.month,b.day)
        if k not in fkey:  # begin-of-interval outside 2019 (should not happen in-year)
            continue
        efcrow=efc[fkey[k]]            # (10,)
        expected=kl3s*efcrow*depth*Oon[i]       # (10,)
        obs=Kobs[i]
        a=np.abs(obs-expected)
        res_abs.append(float(a.max()))
        # relative where obs nonzero
        nz=obs>1e-30
        if nz.any():
            rr=np.abs((obs[nz]-expected[nz])/obs[nz]); res_rel.append(float(rr.max()))
        if worst is None or a.max()>worst[0]:
            j=int(np.argmax(a)); worst=(float(a.max()),(b.year,b.month,b.day,b.hour),j,
                                        float(obs[j]),float(expected[j]))
        # effective multiplier recovery where O_SCALAR and depth nonzero
        denom=kl3s*depth*Oon[i]
        safe=denom>1e-25
        if safe.any():
            eff=obs[safe]/denom[safe]; pres=efcrow[safe]
            eff_mult_res.append(float(np.abs(eff-pres).max()))
    res_abs=np.array(res_abs); res_rel=np.array(res_rel) if res_rel else np.array([0.0])
    eff_mult_res=np.array(eff_mult_res) if eff_mult_res else np.array([0.0])

    # boundary/seasonal specific begin-dates
    def rec_for(y,m,dd,hh=12):
        for i in phys:
            b=begin[i]
            if (b.year,b.month,b.day)==(y,m,dd) and b.hour==hh: return i
        for i in phys:
            b=begin[i]
            if (b.year,b.month,b.day)==(y,m,dd): return i
        return None
    for label,(y,m,dd) in {"first_day_2019-01-01":(2019,1,1),
                           "feb_28":(2019,2,28),"mar_01":(2019,3,1),
                           "jul_15":(2019,7,15),"dec_31":(2019,12,31)}.items():
        i=rec_for(y,m,dd)
        if i is None: continue
        b=begin[i]; k=(b.year,b.month,b.day); efcrow=efc[fkey[k]]
        expected=kl3s*efcrow*depth*Oon[i]; obs=Kobs[i]
        boundary_checks.append({"label":label,"begin_date":[b.year,b.month,b.day,b.hour],
                                "max_abs_resid":float(np.abs(obs-expected).max()),
                                "efc_layer0":float(efcrow[0]),"efc_layer9":float(efcrow[9])})
    summary["rate_reconstruction"]={
        "max_abs_resid_all":float(res_abs.max()),
        "mean_abs_resid_all":float(res_abs.mean()),
        "max_rel_resid_nonzero":float(res_rel.max()),
        "max_effective_multiplier_resid":float(eff_mult_res.max()),
        "worst":{"abs":worst[0],"date_hour":list(worst[1]),"layer":worst[2],
                 "observed":worst[3],"expected":worst[4]} if worst else None,
        "boundary_checks":boundary_checks,
        "tolerance_note":"float32 history output; residual tolerance ~1e-6 absolute "
                         "relative to k_l3_sec*EFC*depth*O magnitudes (~1e-10 1/s)"}

    # ---- 8.1 non-lignin native formula check (K_LITR1/K_LITR2) ----
    Ton=ON_d["T_SCALAR"]; Won=ON_d["W_SCALAR"]
    def native_resid(Kobs_v, ksec_v):
        rr=[]
        for i in phys:
            exp=ksec_v*Ton[i]*Won[i]*depth*Oon[i]
            rr.append(float(np.abs(Kobs_v[i]-exp).max()))
        return float(np.max(rr))
    summary["non_lignin_native"]={
        "K_LITR1_max_abs_resid":native_resid(ON_d["K_LITR1"],kl1s),
        "K_LITR2_max_abs_resid":native_resid(ON_d["K_LITR2"],kl2s),
        "note":"K_LITR1/2 reconstructed from native k*T_SCALAR*W_SCALAR*depth*O using the ON run's own scalars"}

    # ---- 8.2 ON vs OFF response (physical 2019 records, shared index) ----
    # both runs share identical schedule; compare element-wise on physical recs.
    resp={}
    for v in ["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR",
              "LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TSOI","H2OSOI"]:
        A=ON_d.get(v); B=OFF_d.get(v)
        if A is None or B is None: resp[v]={"status":"missing"}; continue
        n=min(A.shape[0],B.shape[0])
        d=A[:n]-B[:n]
        # restrict to physical records within range
        ph=[i for i in phys if i<n]
        dd=d[ph]
        amax=float(np.nanmax(np.abs(dd)))
        # relative to OFF magnitude
        offmag=float(np.nanmax(np.abs(B[ph]))) or 1.0
        resp[v]={"max_abs_change":amax,"rel_to_off_max":amax/offmag,
                 "mean_abs_change":float(np.nanmean(np.abs(dd))),
                 "n_changed":int((dd!=0).sum()),"n":int(dd.size)}
    summary["on_vs_off_2019"]=resp

    # hydrothermal persistence (TSOI/H2OSOI depth + end-of-year)
    def end_year_change(v):
        A=ON_d[v]; B=OFF_d[v]; n=min(A.shape[0],B.shape[0])
        last=max(i for i in phys if i<n)
        return [float(x) for x in np.abs(A[last]-B[last])]
    summary["hydrothermal_end2019_per_layer"]={
        "TSOI":end_year_change("TSOI"),"H2OSOI":end_year_change("H2OSOI")}

    json.dump(summary,open(OUT,"w"),indent=2,default=str)
    print("params: k_l3_sec=%.4e depth[0]=%.4f depth[9]=%.4f"%(kl3s,depth[0],depth[9]))
    print("records: n=%d physical=%d"%(nrec,len(phys)))
    rr=summary["rate_reconstruction"]
    print("RATE RECON: max_abs_resid=%.3e mean=%.3e max_rel=%.3e eff_mult_resid=%.3e"%(
        rr["max_abs_resid_all"],rr["mean_abs_resid_all"],rr["max_rel_resid_nonzero"],
        rr["max_effective_multiplier_resid"]))
    print("  worst:",rr["worst"])
    for bc in rr["boundary_checks"]:
        print("  bound %s resid=%.3e efc[0]=%.4f efc[9]=%.4f"%(bc["label"],bc["max_abs_resid"],bc["efc_layer0"],bc["efc_layer9"]))
    nl=summary["non_lignin_native"]; print("NON-LIGNIN native resid: K_LITR1=%.3e K_LITR2=%.3e"%(nl["K_LITR1_max_abs_resid"],nl["K_LITR2_max_abs_resid"]))
    print("ON-OFF 2019 response (max_abs / rel_to_off):")
    for v,s in resp.items():
        if "max_abs_change" in s: print("  %-9s %.3e  rel=%.3e  nchg=%d/%d"%(v,s["max_abs_change"],s["rel_to_off_max"],s["n_changed"],s["n"]))
    print("TSOI end-2019 per-layer |diff| max=%.4f"%max(summary["hydrothermal_end2019_per_layer"]["TSOI"]))
    print("->",OUT)
    return 0


if __name__=="__main__":
    sys.exit(main())
