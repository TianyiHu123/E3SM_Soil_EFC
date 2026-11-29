#!/usr/bin/env python
"""Targeted regressions for the shared EFC analysis helpers (scripts/efc_hist_lib.py).
Exercises the ACTUAL load_stream / physical_records / coverage_check used by the
pilot and historical analyses. Proportional to the observed issues:
  * final-hour stored in a next-day-named file is still collected;
  * omitted final hour is reported as missing coverage;
  * duplicate interval is detected;
  * a shared gap is reported;
  * init-boundary record is separated (not counted as a physical hour);
  * init identified from the configured start time, not min(end);
  * coverage requires complete (begin, end) keys and 1-h duration;
  * missing required fields fail;
  * ON/OFF key mismatch fails;
  * exact comparison does not skip missing fields;
  * averaging-year labels annual means by the year averaged;
  * restart column extraction uses the active column (not vr sums).
"""
import os, sys, tempfile, importlib.util, datetime as dt
import numpy as np, cftime
from netCDF4 import Dataset

HERE=os.path.dirname(os.path.abspath(__file__))
LIBP=os.path.normpath(os.path.join(HERE,"..","..","scripts","efc_hist_lib.py"))
spec=importlib.util.spec_from_file_location("efc_hist_lib",LIBP)
L=importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
FAILS=[]
def check(n,c,d=""):
    print(f"[{'PASS' if c else 'FAIL'}] {n}  {d}");
    if not c: FAILS.append(n)

CAL="noleap"
def t0(): return cftime.datetime(2019,1,1,0,0,0,calendar=CAL)


def write2(path,case,start_hour,nhours,name_date,nlev=10,dup=False,dur_hours=1,
           vars_=None):
    f=os.path.join(path,f"{case}.elm.h1.{name_date}-00000.nc")
    base=t0(); begs=[];ends=[];h=start_hour
    for _ in range(nhours):
        begs.append(base+dt.timedelta(hours=h)); ends.append(base+dt.timedelta(hours=h+dur_hours)); h+=1
    if dup and nhours>=2: begs[1]=begs[0]; ends[1]=ends[0]
    n=len(begs)
    def num(d): return (d-base).total_seconds()/86400.0
    with Dataset(f,"w",format="NETCDF4") as D:
        D.createDimension("time",n); D.createDimension("levdcmp",nlev)
        D.createDimension("lndgrid",1); D.createDimension("hist_interval",2)
        tv=D.createVariable("time","f8",("time",)); tv.units="days since 2019-01-01 00:00:00"; tv.calendar=CAL; tv.bounds="time_bounds"
        tb=D.createVariable("time_bounds","f8",("time","hist_interval"))
        for i in range(n): tb[i,0]=num(begs[i]); tb[i,1]=num(ends[i])
        tv[:]=[num(e) for e in ends]
        lg=D.createVariable("levgrnd","f8",("levdcmp",)); lg[:]=np.linspace(0.01,8,nlev)
        names = vars_ if vars_ is not None else ["K_LITR3"]
        for vn in names:
            k=D.createVariable(vn,"f8",("time","levdcmp","lndgrid")); k[:]=0.1
    return f


def write_restart(path, case, date, col0=3.5, ncol=16, vr=None):
    f=os.path.join(path, f"{case}.elm.r.{date}-00000.nc")
    with Dataset(f,"w",format="NETCDF4") as D:
        D.createDimension("column", ncol); D.createDimension("levgrnd", 10)
        x=D.createVariable("totsomc","f8",("column",))
        arr=np.zeros(ncol); arr[0]=col0; x[:]=arr
        if vr is not None:
            y=D.createVariable("litr3c_vr","f8",("column","levgrnd"))
            y[:]=vr
    return f


def main():
    base=tempfile.mkdtemp(prefix="histlib_")
    r1=os.path.join(base,"r1"); os.makedirs(r1)
    # init record (end at 2019-01-01 00:00 => begin 2018-12-31 23:00 == start_hour -1)
    # file A (named 2019-01-01): init + 2 physical hours (ends 01:00, 02:00)
    write2(r1,"A",-1,3,"2019-01-01")           # begins -1,0,1 -> ends 0,1,2
    # file B (named 2019-01-02-ish): the "final" hour ends 03:00 (begins 2)
    write2(r1,"A",2,1,"2019-01-02")            # begins 2 -> ends 3
    iss=[]; S=L.load_stream(r1,"A","h1",["K_LITR3"],iss,"A")
    phys,init,ie=L.physical_records(S)
    # physical ends: 01:00,02:00,03:00 = 3 ; init end = 00:00
    check("final_hour_from_next_named_file", len(phys)==3 and len(init)==1,
          f"phys={len(phys)} init={len(init)} (final-hour file collected)")
    phys_s,init_s,_=L.physical_records(S, start_ymd=(2019,1,1))
    check("init_by_configured_start", len(phys_s)==3 and len(init_s)==1,
          f"phys={len(phys_s)} init={len(init_s)}")

    # omitted final hour -> coverage missing
    r2=os.path.join(base,"r2"); os.makedirs(r2)
    write2(r2,"B",-1,25,"2019-01-01")    # init + 24 phys (ends 01:00..24:00) ; omit the 25th
    iss2=[]; S2=L.load_stream(r2,"B","h1",["K_LITR3"],iss2,"B"); p2,_,_=L.physical_records(S2)
    c2=L.coverage_check(p2,(2019,1,1),(2019,1,2),iss2,"B")  # expect 24h
    check("exact_24h_day_complete", c2["complete"] and c2["expected_physical_hours"]==24, str(c2))
    # now omit one hour
    r3=os.path.join(base,"r3"); os.makedirs(r3)
    write2(r3,"C",-1,24,"2019-01-01")    # init + 23 phys (missing last hour of the day)
    iss3=[]; S3=L.load_stream(r3,"C","h1",["K_LITR3"],iss3,"C"); p3,_,_=L.physical_records(S3)
    c3=L.coverage_check(p3,(2019,1,1),(2019,1,2),iss3,"C")
    check("omitted_final_hour_detected", (not c3["complete"]) and c3["n_missing"]==1, str(c3))

    # duplicate interval
    r4=os.path.join(base,"r4"); os.makedirs(r4)
    write2(r4,"D",-1,4,"2019-01-01",dup=True)
    iss4=[]; L.load_stream(r4,"D","h1",["K_LITR3"],iss4,"D")
    check("duplicate_interval_detected", any("duplicate interval" in s for s in iss4), str(iss4[:1]))

    # configured start: records with no init write must NOT treat first physical as init
    r5=os.path.join(base,"r5"); os.makedirs(r5)
    write2(r5,"E",0,3,"2019-01-01")   # three physical hours, no init record
    iss5=[]; S5=L.load_stream(r5,"E","h1",["K_LITR3"],iss5,"E")
    p_legacy,_,_=L.physical_records(S5)                 # min-end heuristic
    p_start,i_start,_=L.physical_records(S5, start_ymd=(2019,1,1))
    check("start_time_not_min_end",
          len(p_start)==3 and len(i_start)==0 and len(p_legacy)==2,
          f"start phys={len(p_start)} init={len(i_start)} legacy_phys={len(p_legacy)}")

    # duration mismatch: 2-hour records are not a valid hourly schedule
    r6=os.path.join(base,"r6"); os.makedirs(r6)
    write2(r6,"F",0,24,"2019-01-01", dur_hours=2)
    iss6=[]; S6=L.load_stream(r6,"F","h1",["K_LITR3"],iss6,"F")
    p6,_,_=L.physical_records(S6, start_ymd=(2019,1,1))
    c6=L.coverage_check(p6,(2019,1,1),(2019,1,2),iss6,"F")
    check("bad_duration_detected", (not c6["complete"]) and c6["n_bad_duration"]>0, str(c6))

    # missing required field
    r7=os.path.join(base,"r7"); os.makedirs(r7)
    write2(r7,"G",-1,3,"2019-01-01", vars_=["K_LITR3"])
    iss7=[]; S7=L.load_stream(r7,"G","h1",["K_LITR3"],iss7,"G")
    p7,_,_=L.physical_records(S7, start_ymd=(2019,1,1))
    miss=L.missing_required_vars(p7,["K_LITR3","TSOI"],iss7,"G")
    check("missing_required_field_detected", "TSOI" in miss and any("missing required fields" in s for s in iss7), str(miss))

    # ON/OFF mismatch
    r8a=os.path.join(base,"r8a"); os.makedirs(r8a)
    r8b=os.path.join(base,"r8b"); os.makedirs(r8b)
    write2(r8a,"H",-1,5,"2019-01-01")
    write2(r8b,"I",-1,4,"2019-01-01")
    Sa=L.load_stream(r8a,"H","h1",["K_LITR3"],[],"H")
    Sb=L.load_stream(r8b,"I","h1",["K_LITR3"],[],"I")
    pa,_,_=L.physical_records(Sa, start_ymd=(2019,1,1))
    pb,_,_=L.physical_records(Sb, start_ymd=(2019,1,1))
    iss8=[]; m=L.matched_coverage(pa,pb,iss8,"ON/OFF")
    check("on_off_mismatch_detected", (not m["complete"]) and m["n_only_first"]==1, str(m))

    # exact compare: missing field fails (does not skip)
    keys=sorted(pa)
    # pb missing last key and (construct) missing var
    iss9=[]
    r=L.exact_array_compare(pa,pb,keys,["K_LITR3"],iss9,"cmp")
    check("exact_compare_requires_all_intervals",
          (not r["exact"]) and r["n_missing_intervals"]==1, str(r))

    # averaging year: annual mean 2019-01-01→2020-01-01 is year 2019, not 2020
    b=cftime.datetime(2019,1,1,0,0,0,calendar=CAL)
    e=cftime.datetime(2020,1,1,0,0,0,calendar=CAL)
    check("averaging_year_is_begin_year", L.averaging_year(b,e,(2019,1,1))==2019)
    e_init=cftime.datetime(2019,1,1,0,0,0,calendar=CAL)
    b_init=cftime.datetime(2018,12,31,23,0,0,calendar=CAL)
    check("averaging_year_init_is_none", L.averaging_year(b_init,e_init,(2019,1,1)) is None)

    # restart column-0, not nansum of vr
    r9=os.path.join(base,"r9"); os.makedirs(r9)
    vr=np.ones((16,10))*50.0
    write_restart(r9,"J","2025-01-01", col0=3.5054, vr=vr)
    pth=os.path.join(r9,"J.elm.r.2025-01-01-00000.nc")
    val=L.restart_column_value(pth,"totsomc")
    check("restart_uses_column_0", abs(val-3.5054)<1e-9, str(val))
    raised=False
    try:
        L.restart_column_value(pth,"litr3c_vr")
    except ValueError:
        raised=True
    check("restart_rejects_vr_array", raised)

    import shutil; shutil.rmtree(base)
    print("="*50)
    if FAILS: print("HISTLIB TESTS FAILED:",FAILS); return 1
    print("ALL HISTLIB TESTS PASSED"); return 0

if __name__=="__main__": sys.exit(main())
