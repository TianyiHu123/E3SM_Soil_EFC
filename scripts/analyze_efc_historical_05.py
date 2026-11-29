#!/usr/bin/env python3
"""Phase 05 / 05b: validate and analyze the full 6-year ABBY EFC-ON treatment vs
the Phase-04C efc_off_04c EFC-OFF counterfactual.

Stage C (validation): complete (begin,end,duration) hourly coverage for ON and
OFF, matching ON/OFF keys, required fields, duplicate detection, collected-issue
failure, first-year exact numerical equality vs the 04D pilot over the expected
2019 intervals, full-period lignin + non-lignin rate acceptance.

Stage D (response): duration-integrated fluxes; annual-mean stocks (h0) separate
from true endpoints (restart column diagnostics / last-hour h1); hydrothermal
magnitude statistics (signed mean, MAD, RMSE, percentiles, located maxima).

Returns nonzero if any validation acceptance fails.
"""
from __future__ import annotations
import argparse, json, os, sys, glob, re
import numpy as np, cftime
from netCDF4 import Dataset
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L

CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
DEFAULT_ON  = (CAMP+"/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC/run",
               "ABBY_efc_on_historical_05_I20TRCNPRDCTCBC")
DEFAULT_OFF = (CAMP+"/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run",
               "ABBY_efc_off_04c_I20TRCNPRDCTCBC")
DEFAULT_PILOT = (CAMP+"/ABBY/efc_on_pilot_04d/ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC/run",
                 "ABBY_efc_on_pilot_04d_I20TRCNPRDCTCBC")
DEFAULT_FORCING = CAMP+"/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
DEFAULT_OUT = CAMP+"/log/05_historical_summary.json"

START = (2019, 1, 1)
STOP  = (2025, 1, 1)
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
LAYER = ["K_LITR1","K_LITR2","K_LITR3","T_SCALAR","W_SCALAR","O_SCALAR","TSOI","H2OSOI"]
COL   = ["LITR3C","LITR3_HR","HR","TOTSOMC","TOTSOMN","TOTLITC","GPP","NEE","ER"]
WANT  = LAYER + COL
FLUX  = ["HR","LITR3_HR","GPP","NEE","ER"]
STOCK = ["LITR3C","TOTLITC","TOTSOMC","TOTSOMN"]
HYDRO = ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR"]
REL_TOL = 1.0e-5; ABS_FLOOR = 1.0e-18; EFF_MULT_TOL = 1.0e-6
FILL = 1.0e36
# Descriptive event duration: contiguous hours at the peak layer with
# |Δ| ≥ EVENT_FRAC × that event's peak |Δ|. Not an acceptance criterion.
EVENT_FRAC = 0.10

ON = DEFAULT_ON
OFF = DEFAULT_OFF
PILOT = DEFAULT_PILOT
FORCING = DEFAULT_FORCING
OUT = DEFAULT_OUT


def main():
    global ON, OFF, PILOT, FORCING, OUT
    p = argparse.ArgumentParser()
    p.add_argument("--on-run"); p.add_argument("--on-case")
    p.add_argument("--off-run"); p.add_argument("--off-case")
    p.add_argument("--pilot-run"); p.add_argument("--pilot-case")
    p.add_argument("--forcing"); p.add_argument("--out")
    a = p.parse_args()
    if a.on_run: ON = (a.on_run, a.on_case or ON[1])
    if a.off_run: OFF = (a.off_run, a.off_case or OFF[1])
    if a.pilot_run: PILOT = (a.pilot_run, a.pilot_case or PILOT[1])
    if a.forcing: FORCING = a.forcing
    if a.out: OUT = a.out

    issues=[]; accept_fail=[]
    on=L.load_stream(*ON,"h1",WANT,issues,"ON")
    off=L.load_stream(*OFF,"h1",WANT,issues,"OFF")
    if on is None or off is None:
        print("FAILED to load ON/OFF history"); return 1
    fkey,efc=L.load_forcing(FORCING)
    zsoi=on["zsoi"]; depth=L.depth_factor(zsoi)
    kl3s=L.ksec(L.K_L3); kl1s=L.ksec(L.K_L1); kl2s=L.ksec(L.K_L2)
    on_phys,on_init,ie=L.physical_records(on, start_ymd=START)
    off_phys,off_init,_=L.physical_records(off, start_ymd=START)

    # ---- C1 coverage: complete (begin,end,duration) + matching ON/OFF ----
    cov_on=L.coverage_check(on_phys,START,STOP,issues,"ON-6yr")
    cov_off=L.coverage_check(off_phys,START,STOP,issues,"OFF-6yr")
    match=L.matched_coverage(on_phys,off_phys,issues,"ON/OFF")
    miss_on=L.missing_required_vars(on_phys,WANT,issues,"ON")
    miss_off=L.missing_required_vars(off_phys,WANT,issues,"OFF")
    trans={}
    for lab,dkey in {"2020-02-28":(2020,2,28),"2020-03-01":(2020,3,1),
                     "2024-02-28":(2024,2,28),"2024-03-01":(2024,3,1),
                     "final_2024-12-31":(2024,12,31)}.items():
        trans[lab]= dkey in fkey
    feb29=any((m==2 and d==29) for (y,m,d) in fkey)
    summary={"on_case":ON[1],"off_case":OFF[1],
             "coverage":{"on":cov_on,"off":cov_off,"matched":match,
                         "init_on":len(on_init),"init_off":len(off_init),
                         "init_end":list(ie) if ie else None},
             "efc_records":len(fkey),"efc_has_feb29":feb29,
             "transitions_present":trans,
             "params":{"k_l3_sec":float(kl3s),"k_l1_sec":float(kl1s),"k_l2_sec":float(kl2s),
                       "depth_factor":[float(x) for x in depth],
                       "zsoi_m":[float(x) for x in np.asarray(zsoi)[:L.NLEV]],
                       "dt_s":L.DT}}
    if not cov_on["complete"]: accept_fail.append("coverage_on")
    if not cov_off["complete"]: accept_fail.append("coverage_off")
    if not match["complete"]: accept_fail.append("coverage_on_off_match")
    if miss_on: accept_fail.append("missing_required_on")
    if miss_off: accept_fail.append("missing_required_off")
    if len(fkey)!=2190: accept_fail.append("efc_record_count")
    if feb29: accept_fail.append("efc_feb29")

    # ---- C2 first-year exact numerical equality vs pilot ----
    pil=L.load_stream(*PILOT,"h1",WANT,issues,"PILOT")
    pil_phys,_,_=L.physical_records(pil, start_ymd=START)
    keys_2019=L.expected_hourly_keys(START,(2020,1,1))
    miss_pil=L.missing_required_vars(pil_phys,WANT,issues,"PILOT")
    # Pilot is a 1-year run: require the 2019 physical schedule, not the 6-year one.
    cov_pil_2019=L.coverage_check(
        {k:pil_phys[k] for k in pil_phys if k in set(keys_2019)},
        START,(2020,1,1),issues,"PILOT-2019")
    repro=L.exact_array_compare(on_phys,pil_phys,keys_2019,WANT,issues,
                                "ON-vs-pilot-2019")
    summary["first_year_reproducibility_vs_pilot"]=repro
    summary["first_year_reproducibility_vs_pilot"]["pilot_2019_coverage"]=cov_pil_2019
    if miss_pil: accept_fail.append("missing_required_pilot")
    if not cov_pil_2019["complete"]: accept_fail.append("pilot_2019_coverage")
    if not repro["exact"]: accept_fail.append("first_year_reproducibility")

    # ---- C3 full-period rate application (unchanged reconstruction) ----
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
                "n_zero_efc":nz_efc,"n_zero_oscalar":nz_o,
                "worst":{"abs":worst[0],"date_hour":worst[1],"layer":worst[2]},
                "boundary":bchk,"accept":ok}
    def native(Kn,ks):
        m=0.0;mag=0.0
        for k in on_phys:
            r=on_phys[k]["vars"]; e=ks*r["T_SCALAR"]*r["W_SCALAR"]*depth*r["O_SCALAR"]
            m=max(m,float(np.abs(r[Kn]-e).max())); mag=max(mag,float(np.abs(r[Kn]).max()))
        return m,max(REL_TOL*mag,ABS_FLOOR)
    rr=rate_accept(); n1,t1=native("K_LITR1",kl1s); n2,t2=native("K_LITR2",kl2s)
    summary["rate_application"]=rr
    summary["non_lignin_native"]={"K_LITR1_resid":n1,"K_LITR1_tol":t1,
                                  "K_LITR2_resid":n2,"K_LITR2_tol":t2,
                                  "accept":(n1<=t1 and n2<=t2)}
    if not rr["accept"]: accept_fail.append("rate_application")
    if not summary["non_lignin_native"]["accept"]: accept_fail.append("non_lignin_native")

    # collected comparison issues fail acceptance (after the checks above have
    # appended any structural problems)
    if issues:
        accept_fail.append("collected_issues")

    # ---- D1 annual + cumulative SIGNED carbon-flux response ----
    flux_annual={v:{} for v in FLUX}
    for v in FLUX:
        for yr in YEARS:
            on_tot=0.0; off_tot=0.0
            for k in on_phys:
                rec=on_phys[k]
                if L.physical_year(rec["begin"], rec["end"])!=yr or k not in off_phys:
                    continue
                dur=(rec["end"]-rec["begin"]).total_seconds()
                on_tot += rec["vars"][v]*dur
                off_tot+= off_phys[k]["vars"][v]*dur
            flux_annual[v][yr]={"on_gC_m2":on_tot,"off_gC_m2":off_tot,
                                "diff_gC_m2":on_tot-off_tot,
                                "pct":(100.0*(on_tot-off_tot)/off_tot if off_tot!=0 else None)}
        cum=sum(flux_annual[v][y]["diff_gC_m2"] for y in YEARS)
        flux_annual[v]["cumulative_diff_gC_m2"]=cum
    summary["annual_flux_response"]=flux_annual

    # ---- D2 stocks: annual means (h0) SEPARATE from endpoints ----
    summary["annual_mean_stocks"]=h0_annual_means()
    summary["endpoint_stocks"]=endpoint_stocks(on_phys, off_phys, on_init, off_init)

    # ---- D3 hydrothermal magnitude statistics ----
    hydro, events = hydrothermal_stats(on_phys, off_phys, zsoi)
    summary["hydrothermal_oxygen"]=hydro
    oxc=0; oxn=0
    for k in on_phys:
        if k not in off_phys: continue
        d=on_phys[k]["vars"]["O_SCALAR"]-off_phys[k]["vars"]["O_SCALAR"]
        oxc+=int((d!=0).sum()); oxn+=d.size
    summary["oxygen_affected_layerhours"]={"n_changed":oxc,"n_total":oxn,
                                           "fraction":oxc/oxn if oxn else 0.0}
    summary["identified_events"]=events

    # ---- D4 balance evidence ----
    summary["balance_evidence"]=balance_evidence()

    # unique accept_fail while preserving order
    seen=set(); acc=[]
    for x in accept_fail:
        if x not in seen:
            acc.append(x); seen.add(x)
    summary["issues"]=issues
    summary["validation_acceptance"]="PASS" if not acc else "FAIL"
    summary["acceptance_failures"]=acc
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    json.dump(summary,open(OUT,"w"),indent=2,default=_json_default)
    report(summary)
    return 0 if not acc else 1


def _json_default(o):
    if isinstance(o, (cftime.datetime,)):
        return f"{o.year:04d}-{o.month:02d}-{o.day:02d} {o.hour:02d}:{o.minute:02d}:{o.second:02d}"
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return str(o)


def h0_annual_means():
    """h0 `cell_methods=time: mean` column stocks, labeled by the averaged year.

    Initialization output (interval ending at RUN_STARTDATE) is excluded.
    """
    def load(pref):
        out={}
        for f in sorted(glob.glob(pref+".elm.h0.*.nc")):
            d=Dataset(f); t=d.variables["time"]; u=t.units; c=getattr(t,"calendar","noleap")
            tb=np.asarray(d.variables[t.bounds][:],float)
            b=cftime.num2date(tb[-1,0],u,c); e=cftime.num2date(tb[-1,1],u,c)
            yr=L.averaging_year(b,e,START)
            meta={"filename":os.path.basename(f),
                  "begin":_json_default(b),"end":_json_default(e),
                  "duration_days":float(tb[-1,1]-tb[-1,0]),
                  "cell_methods": getattr(d.variables["TOTSOMC"], "cell_methods", "time: mean")
                                  if "TOTSOMC" in d.variables else "time: mean",
                  "init_output": yr is None}
            row={}
            for v in STOCK:
                if v in d.variables:
                    x=d.variables[v]
                    row[v]={"value":float(np.asarray(x[:]).ravel()[-1]),
                            "units":getattr(x,"units","?"),
                            "cell_methods":getattr(x,"cell_methods","?")}
            if yr is None:
                out.setdefault("initialization", meta)
                out["initialization"]["values"]= {v:row[v]["value"] for v in row}
            else:
                out[str(yr)]={"year":yr, **meta,
                              "values":{v:row[v]["value"] for v in row},
                              "units":{v:row[v]["units"] for v in row}}
            d.close()
        return out
    on=load(f"{ON[0]}/{ON[1]}"); off=load(f"{OFF[0]}/{OFF[1]}")
    diff={}
    years=sorted({int(y) for y in on if y!="initialization"} &
                 {int(y) for y in off if y!="initialization"})
    for y in years:
        ys=str(y)
        diff[ys]={v: on[ys]["values"][v]-off[ys]["values"][v]
                  for v in STOCK if v in on[ys]["values"] and v in off[ys]["values"]}
    return {"sampling":"h0 annual mean (cell_methods=time: mean); labeled by the physical year averaged, not the file's upper bound",
            "units":"gC/m2 (TOTSOMN: gN/m2)",
            "on":on, "off":off,
            "on_minus_off_by_year":diff}


def endpoint_stocks(on_phys, off_phys, on_init, off_init):
    """True endpoints at annual boundaries.

    TOTSOMC / TOTLITC: restart column-0 diagnostics (instantaneous state).
    LITR3C / TOTSOMN: last physical hourly h1 record ending at the boundary
    (`cell_methods=time: mean` over that hour). No unweighted `*_vr` sums.
    """
    restart_dates = ["2020-01-01","2021-01-01","2022-01-01",
                     "2023-01-01","2024-01-01","2025-01-01"]
    rvars = {"TOTSOMC":"totsomc", "TOTLITC":"totlitc"}
    def rpath(run, case, date):
        return f"{run}/{case}.elm.r.{date}-00000.nc"
    restart={"on":{}, "off":{}}
    for date in restart_dates:
        for tag, (run, case) in (("on",ON),("off",OFF)):
            row={}
            for histn, rn in rvars.items():
                row[histn]=L.restart_column_value(rpath(run,case,date), rn)
            restart[tag][date]=row
    # h1 last-hour records whose END is the boundary instant
    def h1_at_end(phys, ymd):
        endk=L.ikey(L.cf_dt(ymd))
        for k,rec in phys.items():
            if k[1]==endk:
                return {v: float(np.atleast_1d(rec["vars"][v]).ravel()[0])
                        for v in STOCK if v in rec["vars"]}
        return None
    h1={"on":{}, "off":{}}
    for date in restart_dates:
        y,m,d = (int(x) for x in date.split("-"))
        h1["on"][date]=h1_at_end(on_phys,(y,m,d))
        h1["off"][date]=h1_at_end(off_phys,(y,m,d))
    # initial state from the init-boundary hourly record (no 2019 restart in these cases)
    def init_vals(init_recs):
        if not init_recs: return None
        rec=next(iter(init_recs.values()))
        return {v: float(np.atleast_1d(rec["vars"][v]).ravel()[0])
                for v in STOCK if v in rec["vars"]}
    initial={"on":init_vals(on_init),"off":init_vals(off_init),
             "note":"h1 initialization record (interval ending at 2019-01-01); not a restart"}
    diff_restart={}; diff_h1={}
    restart_available={"on":[], "off":[]}
    for date in restart_dates:
        on_ok=all(restart["on"][date].get(v) is not None for v in rvars)
        off_ok=all(restart["off"][date].get(v) is not None for v in rvars)
        if on_ok: restart_available["on"].append(date)
        if off_ok: restart_available["off"].append(date)
        if on_ok and off_ok:
            diff_restart[date]={v: restart["on"][date][v]-restart["off"][date][v]
                                for v in rvars}
        if h1["on"][date] and h1["off"][date]:
            diff_h1[date]={v: h1["on"][date][v]-h1["off"][date][v]
                           for v in STOCK if v in h1["on"][date] and v in h1["off"][date]}
    init_diff=None
    if initial["on"] and initial["off"]:
        init_diff={v: initial["on"][v]-initial["off"][v]
                   for v in STOCK if v in initial["on"] and v in initial["off"]}
    return {"sampling":{
                "TOTSOMC_TOTLITC":"ELM restart column-0 diagnostics (totsomc, totlitc); instantaneous",
                "LITR3C_TOTSOMN":"h1 last physical hour ending at the boundary (hourly mean of a slowly varying stock)",
                "excluded":"unweighted sums of litr3c_vr / cwdc_vr are not used"},
            "units":"gC/m2 (TOTSOMN: gN/m2)",
            "restart_active_column": L.RESTART_ACTIVE_COL,
            "restart_dates_available": restart_available,
            "note":"OFF run retains only the 2025-01-01 restart; complete annual endpoints use h1 last-hour records. Restart column-0 TOTSOMC/TOTLITC at 2025-01-01 cross-check the hourly endpoints.",
            "restart_on": restart["on"], "restart_off": restart["off"],
            "on_minus_off_restart": diff_restart,
            "h1_last_hour_on": h1["on"], "h1_last_hour_off": h1["off"],
            "on_minus_off_h1_last_hour": diff_h1,
            "initial_h1": initial, "on_minus_off_initial_h1": init_diff}


def _pct(abs_arr, q):
    return float(np.percentile(abs_arr, q)) if abs_arr.size else None


def hydrothermal_stats(on_phys, off_phys, zsoi):
    """Per-layer, per-year magnitude statistics. Signed mean is NOT MAD."""
    zsoi=np.asarray(zsoi)[:L.NLEV]
    hydro={}
    for v in HYDRO:
        per_year={}
        for yr in YEARS:
            diffs=[]; ons=[]; offs=[]; times=[]
            for k in on_phys:
                if k not in off_phys: continue
                rec=on_phys[k]
                if L.physical_year(rec["begin"], rec["end"])!=yr: continue
                d=rec["vars"][v]-off_phys[k]["vars"][v]
                diffs.append(d); ons.append(rec["vars"][v]); offs.append(off_phys[k]["vars"][v])
                times.append(rec)
            if not diffs: continue
            D=np.array(diffs); A=np.abs(D); ONV=np.array(ons); OFFV=np.array(offs)
            layers=[]
            for j in range(L.NLEV):
                dj=D[:,j]; aj=A[:,j]
                im=int(np.argmax(aj))
                layers.append({
                    "layer": j, "layer_1based": j+1, "depth_m": float(zsoi[j]),
                    "mean_signed": float(dj.mean()),
                    "mean_abs": float(aj.mean()),
                    "rmse": float(np.sqrt(np.mean(dj**2))),
                    "p95_abs": _pct(aj, 95),
                    "p99_abs": _pct(aj, 99),
                    "max_abs": float(aj[im]),
                    "max_abs_signed": float(dj[im]),
                    "max_abs_begin": _json_default(times[im]["begin"]),
                    "max_abs_end": _json_default(times[im]["end"]),
                    "max_abs_on": float(ONV[im,j]),
                    "max_abs_off": float(OFFV[im,j]),
                })
            # year-wide (unweighted across layers — not a vertically integrated quantity)
            im=int(np.unravel_index(np.argmax(A), A.shape)[0])
            jm=int(np.unravel_index(np.argmax(A), A.shape)[1])
            per_year[yr]={
                "n_hours": int(D.shape[0]),
                "mean_signed_unweighted_across_layers": float(D.mean()),
                "mean_abs_unweighted_across_layers": float(A.mean()),
                "note":"unweighted mean across 10 active layers is NOT a vertically integrated soil quantity",
                "per_layer": layers,
                "year_max_abs": {
                    "abs": float(A[im,jm]), "signed": float(D[im,jm]),
                    "layer": jm, "layer_1based": jm+1, "depth_m": float(zsoi[jm]),
                    "begin": _json_default(times[im]["begin"]),
                    "end": _json_default(times[im]["end"]),
                    "on": float(ONV[im,jm]), "off": float(OFFV[im,jm]),
                },
            }
        hydro[v]=per_year

    # Locate the previously reported 2022 maxima independently
    ev_t = L.locate_max_abs_diff(on_phys, off_phys, "TSOI", zsoi, year=2022)
    ev_h = L.locate_max_abs_diff(on_phys, off_phys, "H2OSOI", zsoi, year=2022)
    def pack(ev, var):
        if ev is None: return None
        keys=L.event_hours_at_layer(on_phys, off_phys, var, ev["layer"],
                                    ev["key"], ev["abs"], frac=EVENT_FRAC)
        series=[]
        for k in keys:
            rec=on_phys[k]; j=ev["layer"]
            row={"begin":_json_default(rec["begin"]),"end":_json_default(rec["end"])}
            for v in ["TSOI","H2OSOI","T_SCALAR","W_SCALAR","O_SCALAR","K_LITR3"]:
                row[v]={"on":float(np.atleast_1d(rec["vars"][v])[j]),
                        "off":float(np.atleast_1d(off_phys[k]["vars"][v])[j]),
                        "diff":float(np.atleast_1d(rec["vars"][v])[j]
                                     -np.atleast_1d(off_phys[k]["vars"][v])[j])}
            series.append(row)
        return {"variable": var,
                "abs": ev["abs"], "signed": ev["signed"],
                "begin": _json_default(ev["begin"]), "end": _json_default(ev["end"]),
                "layer": ev["layer"], "layer_1based": ev["layer_1based"],
                "depth_m": ev["depth_m"], "on": ev["on"], "off": ev["off"],
                "duration_definition": (
                    f"contiguous hours at the peak layer with |Δ| >= {EVENT_FRAC:.2f} "
                    "× peak |Δ|; descriptive only, not an acceptance criterion"),
                "duration_hours": len(keys),
                "duration_begin": _json_default(on_phys[keys[0]]["begin"]) if keys else None,
                "duration_end": _json_default(on_phys[keys[-1]]["end"]) if keys else None,
                "coincident_with_other": False,
                "series_peak_layer": series}
    pT, pH = pack(ev_t,"TSOI"), pack(ev_h,"H2OSOI")
    same_event = (ev_t is not None and ev_h is not None
                  and ev_t["key"]==ev_h["key"] and ev_t["layer"]==ev_h["layer"])
    if pT: pT["coincident_with_other"]=same_event
    if pH: pH["coincident_with_other"]=same_event
    events={"tsoi_2022_max_abs": pT, "h2osoi_2022_max_abs": pH,
            "same_event": same_event,
            "note":"2022 TSOI and H2OSOI maxima are identified independently"}
    return hydro, events


def balance_evidence():
    run=ON[0]
    logs=glob.glob(run+"/lnd.log*")
    txt=""
    for f in logs[:2]:
        try:
            with open(f,errors="ignore") as fh: txt+=fh.read()
        except Exception:
            pass
    raised=[l for l in txt.splitlines() if re.search(r"balance.*(error|exceed).*=",l,re.I)
            and "CMASS_BALANCE_ERROR" not in l]
    return {"balance_error_lines": raised[:5],
            "n_balance_error_lines": len(raised),
            "method":"inspected ELM lnd.log for raised C/N balance errors; no independent budget reconstruction performed (relies on the model's own balance checks)"}


def report(s):
    cov=s["coverage"]
    print("COVERAGE ON:", cov["on"], "OFF:", cov["off"], "matched:", cov["matched"])
    print("efc_records=%d feb29=%s"%(s["efc_records"],s["efc_has_feb29"]))
    print("transitions:",s["transitions_present"])
    print("FIRST-YEAR vs pilot (exact numerical equality of compared arrays):")
    print(" ", s["first_year_reproducibility_vs_pilot"])
    rr=s["rate_application"]; print("RATE accept=%s max_resid=%.3e (tol %.3e) miss=%d layerhours=%d zero_efc=%d"%(
        rr["accept"],rr["max_abs_resid_s^-1"],rr["tolerance_s^-1"],rr["missing_forcing_dates"],rr["n_layer_hours"],rr["n_zero_efc"]))
    print("  boundary:",rr["boundary"])
    nl=s["non_lignin_native"]; print("NON-LIGNIN accept=%s K_LITR1=%.3e K_LITR2=%.3e"%(nl["accept"],nl["K_LITR1_resid"],nl["K_LITR2_resid"]))
    print("ANNUAL FLUX RESPONSE (signed diff gC/m2, +cumulative):")
    for v,ya in s["annual_flux_response"].items():
        cum=ya["cumulative_diff_gC_m2"]
        peryr=" ".join("%d:%+.2f"%(y,ya[y]["diff_gC_m2"]) for y in YEARS)
        print("  %-9s cum=%+.2f  [%s]"%(v,cum,peryr))
    print("ANNUAL-MEAN STOCKS on-off (h0, gC/m2, labeled by averaged year):")
    for y,row in s["annual_mean_stocks"]["on_minus_off_by_year"].items():
        print("  %s %s"%(y, {k: round(v,4) for k,v in row.items()}))
    print("ENDPOINT STOCKS on-off restart (totsomc/totlitc col0):")
    for k,v in s["endpoint_stocks"]["on_minus_off_restart"].items():
        print("  %s %s"%(k, {kk: round(vv,4) for kk,vv in v.items()}))
    print("ENDPOINT STOCKS on-off h1 last hour:")
    for k,v in s["endpoint_stocks"]["on_minus_off_h1_last_hour"].items():
        print("  %s %s"%(k, {kk: round(vv,4) for kk,vv in v.items()}))
    print("OXYGEN affected layer-hours:",s["oxygen_affected_layerhours"])
    for v in ["TSOI","H2OSOI"]:
        yy=s["hydrothermal_oxygen"][v]
        print("  %s unweighted mean_signed by year:"%v,
              " ".join("%d:%+.2e"%(y,yy[y]["mean_signed_unweighted_across_layers"]) for y in sorted(yy)))
        print("  %s unweighted mean_abs by year:"%v,
              " ".join("%d:%.2e"%(y,yy[y]["mean_abs_unweighted_across_layers"]) for y in sorted(yy)))
        print("  %s year_max_abs:"%v,
              " ".join("%d:%.4g"%(y,yy[y]["year_max_abs"]["abs"]) for y in sorted(yy)))
    ev=s["identified_events"]
    print("EVENT TSOI 2022:", {k:ev["tsoi_2022_max_abs"][k] for k in
          ["abs","signed","begin","end","layer_1based","depth_m","on","off","duration_hours"]})
    print("EVENT H2OSOI 2022:", {k:ev["h2osoi_2022_max_abs"][k] for k in
          ["abs","signed","begin","end","layer_1based","depth_m","on","off","duration_hours"]})
    print("  same_event:", ev["same_event"])
    print("ISSUES:", s["issues"])
    print("VALIDATION:",s["validation_acceptance"],s["acceptance_failures"])
    print("->",OUT)


if __name__=="__main__":
    sys.exit(main())
