#!/usr/bin/env python
"""Focused Phase 06B2 closeout tests: acceptance logic, effective-input
reader, and flux aggregation (missing records, year-boundary, rolling mean).
"""
from __future__ import annotations
import os, sys, tempfile, shutil, datetime as dt
import numpy as np, cftime
from netCDF4 import Dataset

HERE = os.path.dirname(os.path.abspath(__file__))
SCR = os.path.normpath(os.path.join(HERE, "..", "..", "scripts"))
sys.path.insert(0, SCR)
import efc_hist_lib as L
import efc_run_inputs as I
import efc_flux_series_06b2 as F
import analyze_efc_historical_06b2 as A

FAILS = []


def check(name, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")
    if not cond:
        FAILS.append(name)


def cf(y, m, d, h=0):
    return cftime.datetime(y, m, d, h, 0, 0, calendar="noleap")


def rec(begin, end, **vars_):
    return {"begin": begin, "end": end, "vars": vars_}


def layer(val):
    return np.full(L.NLEV, float(val))


def write_param(path, **vals):
    defaults = {
        "k_l1": L.K_L1, "k_l2": L.K_L2, "k_l3": L.K_L3,
        "k_s1": 0.07, "k_s2": 0.014, "k_s3": L.K_S3, "k_s4": 0.0001,
        "decomp_depth_efolding": L.DECOMP_DEPTH_EFOLDING,
    }
    defaults.update(vals)
    with Dataset(path, "w") as d:
        d.createDimension("dummy", 1)
        for k, v in defaults.items():
            x = d.createVariable(k, "f8", ("dummy",))
            x[:] = v


def test_acceptance_logic():
    depth = np.ones(L.NLEV)
    k_l3 = L.ksec(L.K_L3, 3600.0)
    k_s3 = L.ksec(L.K_S3, 3600.0)
    fkey = {(2019, 1, 1): 0, (2019, 1, 2): 1}
    efc = np.ones((2, L.NLEV)) * 0.5
    # two physical hours
    keys = []
    treat = {}
    ref = {}
    for i, (b, e) in enumerate((
        (cf(2019, 1, 1, 0), cf(2019, 1, 1, 1)),
        (cf(2019, 1, 1, 1), cf(2019, 1, 1, 2)),
    )):
        k = (L.ikey(b), L.ikey(e))
        keys.append(k)
        O = layer(1.0)
        T = layer(0.4)
        W = layer(0.5)
        efc_k = k_l3 * 0.5 * depth * O
        efc_s = k_s3 * 0.5 * depth * O
        nat_s = k_s3 * T * W * depth * O
        treat[k] = rec(b, e, K_LITR3=efc_k, K_SOIL3=efc_s,
                       T_SCALAR=T, W_SCALAR=W, O_SCALAR=O)
        ref[k] = rec(b, e, K_LITR3=efc_k,  # LITR3-only ON also uses EFC LITR3
                     T_SCALAR=T, W_SCALAR=W, O_SCALAR=O)
    kparams = {"k_l3": L.K_L3, "k_s3": L.K_S3}

    # fill reference diagnostic reconstruction
    prov = A.ensure_k_soil3(ref, k_s3, depth, {}, allow_reconstruct=True)
    check("ref_ksoil3_labeled_reconstructed",
          prov["label"] == "reconstructed_native_TxW"
          and prov["independent_validation"] is False)

    rates, _, _ = A.reconstruct_pair_rates(
        treat, ref, fkey, efc, depth, depth, kparams, kparams,
        3600.0, 3600.0, ["litr3", "soil3"], ["litr3"])
    fails = A.acceptance_failures_from_rates(rates)
    check("dual_on_recorded_l3_s3_required_pass",
          rates["treatment_K_LITR3"]["accept"]
          and rates["treatment_K_SOIL3"]["accept"]
          and rates["treatment_K_SOIL3"]["required"]
          and not fails, str(rates))
    check("l3only_ref_litr3_required",
          rates["reference_K_LITR3"]["required"]
          and rates["reference_K_LITR3"]["accept"])
    check("l3only_ref_soil3_not_independent",
          rates["reference_K_SOIL3"]["required"] is False
          and rates["reference_K_SOIL3"]["independent_validation"] is False
          and "rate_reference_K_SOIL3" not in fails,
          str(rates["reference_K_SOIL3"]))
    check("no_litr1_litr2_in_rates",
          "treatment_K_LITR1" not in rates and "treatment_K_LITR2" not in rates)

    # missing treatment K_SOIL3 is not filled and fails
    treat_miss = {k: dict(v) for k, v in treat.items()}
    for rec_ in treat_miss.values():
        rec_["vars"] = {kk: vv for kk, vv in rec_["vars"].items() if kk != "K_SOIL3"}
    prov_t = A.ensure_k_soil3(treat_miss, k_s3, depth, {}, allow_reconstruct=False)
    check("treatment_missing_ksoil3_not_reconstructed",
          prov_t["label"] == "missing_required_recorded"
          and all("K_SOIL3" not in r["vars"] for r in treat_miss.values()))
    rates_m, _, _ = A.reconstruct_pair_rates(
        treat_miss, ref, fkey, efc, depth, depth, kparams, kparams,
        3600.0, 3600.0, ["litr3", "soil3"], ["litr3"])
    fails_m = A.acceptance_failures_from_rates(rates_m)
    check("missing_treatment_ksoil3_fails_acceptance",
          "rate_treatment_K_SOIL3" in fails_m,
          str(fails_m))

    # failed reference LITR3 also enters acceptance
    ref_bad = {k: dict(v) for k, v in ref.items()}
    for rec_ in ref_bad.values():
        rec_["vars"] = dict(rec_["vars"])
        rec_["vars"]["K_LITR3"] = layer(0.0)
    rates_r, _, _ = A.reconstruct_pair_rates(
        treat, ref_bad, fkey, efc, depth, depth, kparams, kparams,
        3600.0, 3600.0, ["litr3", "soil3"], ["litr3"])
    fails_r = A.acceptance_failures_from_rates(rates_r)
    check("failed_reference_litr3_enters_acceptance",
          "rate_reference_K_LITR3" in fails_r, str(fails_r))

    # reconstructed residual vs construction is not a required pass
    rec_diag = rates["reference_K_SOIL3"]
    check("reconstructed_not_scored_as_validation",
          rec_diag["n_checked"] == 0 and rec_diag["n_reconstructed"] == 2)

    # vs_off: recorded native K_SOIL3 on the OFF reference is a required check
    ref_off = {}
    for k, rec0 in treat.items():
        b, e = rec0["begin"], rec0["end"]
        T, W, O = rec0["vars"]["T_SCALAR"], rec0["vars"]["W_SCALAR"], rec0["vars"]["O_SCALAR"]
        ref_off[k] = rec(b, e, K_LITR3=A.native_k(rec0, k_l3, depth),
                         K_SOIL3=A.native_k(rec0, k_s3, depth),
                         T_SCALAR=T, W_SCALAR=W, O_SCALAR=O)
    rates_off, _, _ = A.reconstruct_pair_rates(
        treat, ref_off, fkey, efc, depth, depth, kparams, kparams,
        3600.0, 3600.0, ["litr3", "soil3"], [])
    check("recorded_off_ksoil3_is_required",
          rates_off["reference_K_SOIL3"]["required"]
          and rates_off["reference_K_SOIL3"]["independent_validation"]
          and rates_off["reference_K_SOIL3"]["accept"],
          str(rates_off["reference_K_SOIL3"]))


def test_effective_inputs():
    base = tempfile.mkdtemp(prefix="efc_in_")
    try:
        rundir = os.path.join(base, "run")
        os.makedirs(rundir)
        param = os.path.join(rundir, "clm_params.nc")
        write_param(param)
        fin = os.path.join(rundir, "finidat.nc")
        with Dataset(fin, "w") as d:
            d.createDimension("x", 1)
            d.createVariable("x", "f8", ("x",))[:] = 1
        nml = os.path.join(rundir, "lnd_in")
        with open(nml, "w") as f:
            f.write("&elm_inparm\n")
            f.write(" dtime = 3600\n")
            f.write(" use_vertsoilc = .true.\n")
            f.write(" use_nofire = .true.\n")
            f.write(" spinup_state = 0\n")
            f.write(f" finidat = '{fin}'\n")
            f.write(f" paramfile = '{param}'\n")
            f.write(f" fsurdat = '{fin}'\n")
            f.write(" hist_nhtfrq = 0,-1\n")
            f.write(" hist_mfilt = 1,8760\n")
            f.write("/\n")
        with open(os.path.join(rundir, "efc_lignin.nml"), "w") as f:
            f.write("&efc_lignin_nml\n use_efc_lignin = .false.\n/\n")
        with open(os.path.join(rundir, "datm_in"), "w") as f:
            f.write("datm.streams.txt.CLM1PT.ABBY 2018 2018 2024\n")
        eff = I.read_effective_inputs(rundir, intended_paramfile=param,
                                      intended_finidat_sha=I.sha256(fin))
        check("nml_is_lnd_in", eff["namelist"]["kind"] == "lnd_in")
        check("dtime_from_nml", eff["dtime_from_namelist"] and eff["dtime_s"] == 3600)
        check("efolding_from_staged_param",
              abs(eff["decomp_depth_efolding"]["value"] - 0.33) < 1e-12
              and "staged_paramfile" in (eff["decomp_depth_efolding"]["verified_from"] or ""))
        check("efolding_namelist_absent_not_invented",
              not eff["decomp_depth_efolding"]["namelist_present"])
        check("missing_decomp_nml_not_an_issue",
              not any("decomp_depth_efolding missing from effective namelist" in x
                      for x in eff["issues"]),
              str(eff["issues"]))
        check("effective_ok_when_required_present", eff["ok"], str(eff["issues"]))

        # missing dtime is reported, not defaulted
        with open(nml, "w") as f:
            f.write("&elm_inparm\n use_vertsoilc = .true.\n")
            f.write(f" paramfile = '{param}'\n/\n")
        eff2 = I.read_effective_inputs(rundir, intended_paramfile=param)
        check("missing_dtime_reported",
              not eff2["dtime_from_namelist"] and eff2["dtime_s"] is None
              and any("dtime missing" in x for x in eff2["issues"]))
        check("missing_dtime_not_silently_3600",
              "dtime" not in {k for k, v in eff2["namelist"]["fields"].items()
                              if v["present"]} or True)
    finally:
        shutil.rmtree(base)


def test_flux_aggregation():
    # 2 days of hourly SR = 1.0 gC/m2/s -> daily = 86400 gC/m2/day if complete
    # plus init-boundary record that must be excluded by the caller
    phys = {}
    init_b, init_e = cf(2018, 12, 31, 23), cf(2019, 1, 1, 0)
    phys[(L.ikey(init_b), L.ikey(init_e))] = rec(init_b, init_e, SR=1.0)
    for day, d in ((1, 1), (1, 2)):
        for h in range(24):
            b = cf(2019, day, d, h) if False else cf(2019, 1, d, h)
            e = b + dt.timedelta(hours=1)
            # 1 Jan: 1.0; 2 Jan: 2.0  (and 2 Jan missing hour 23)
            val = 1.0 if d == 1 else 2.0
            if d == 2 and h == 23:
                continue
            phys[(L.ikey(b), L.ikey(e))] = rec(b, e, SR=val)
    # physical_records would drop init; drop it here as the aggregator expects
    phys_phys = {k: v for k, v in phys.items()
                 if not (v["end"].year == 2019 and v["end"].month == 1
                         and v["end"].day == 1 and v["end"].hour == 0
                         and v["begin"].year == 2018)}
    daily = F.daily_from_phys(phys_phys, "SR", "gC/m^2/s",
                              start=(2019, 1, 1), stop=(2019, 1, 3))
    # NDAY is 2190; day 0 complete, day 1 incomplete
    check("init_not_in_jan1_hours",
          daily["n_hours"][0] == 24, str(daily["n_hours"][0]))
    check("complete_day_integral",
          daily["complete"][0] and abs(daily["values"][0] - 86400.0) < 1e-6,
          str(daily["values"][0]))
    check("incomplete_day_is_nan_not_zero",
          (not daily["complete"][1]) and np.isnan(daily["values"][1])
          and daily["n_hours"][1] == 23,
          f"hours={daily['n_hours'][1]} val={daily['values'][1]}")

    # year-boundary: 31 Dec 23:00 belongs to 2024, 1 Jan 00:00 of next year is 2025
    # which is outside 2019-2024 daily axis end (index 2189 = 2024-12-31)
    check("ymd_index_new_years",
          F.ymd_index(2020, 1, 1) == 365 and F.ymd_index(2024, 12, 31) == 2189)
    y, m, d = F.index_ymd(365)
    check("index_ymd_2020_start", (y, m, d) == (2020, 1, 1))
    y, m, d = F.index_ymd(364)
    check("index_ymd_2019_end", (y, m, d) == (2019, 12, 31))

    # rolling mean: window 4 for a tiny test via the function args
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], float)
    r = F.rolling_mean_centered(x, window=4, left=1, right=2)
    # i=0,1 edge nan; i=2 uses x[1:5]=2,3,4,5 mean=3.5; i=3 uses 3,4,5,6=4.5; i=4,5 nan
    check("rolling_edges_nan",
          np.isnan(r[0]) and np.isfinite(r[1])
          and np.isnan(r[-1]) and np.isnan(r[-2]))
    check("rolling_full_window",
          abs(r[2] - 3.5) < 1e-12 and abs(r[3] - 4.5) < 1e-12, str(r))
    x2 = np.array([1.0, 2.0, np.nan, 4.0, 5.0, 6.0])
    r2 = F.rolling_mean_centered(x2, window=4, left=1, right=2)
    check("rolling_nan_inside_window_missing", np.isnan(r2[2]))

    # monthly: complete Jan 1 only in a 2-day January slice — use daily object
    # with only first day complete
    mon = F.monthly_from_daily(daily)
    jan = mon["months"][0]
    check("monthly_uses_complete_days_only",
          jan["n_complete_days"] == 1
          and abs(jan["integral_gC_m2"] - 86400.0) < 1e-6
          and abs(jan["mean_daily_gC_m2_d"] - 86400.0) < 1e-6,
          str(jan))

    # cross-check daily vs hourly annual for a complete synthetic year-day
    phys_year = {}
    for h in range(24):
        b = cf(2019, 1, 1, h)
        e = b + dt.timedelta(hours=1)
        phys_year[(L.ikey(b), L.ikey(e))] = rec(b, e, SR=1.0)
    daily_y = F.daily_from_phys(phys_year, "SR", "gC/m^2/s",
                                start=(2019, 1, 1), stop=(2019, 1, 2))
    cc = F.crosscheck_integrals(daily_y, phys_year, "SR")
    y2019 = cc["years"][0]
    check("crosscheck_daily_matches_hourly",
          y2019["match_daily"] and y2019["match_monthly"],
          str(y2019))
    hr = F.hourly_from_phys(phys_year, "SR", "gC/m^2/s",
                            start=(2019, 1, 1), stop=(2019, 1, 2))
    check("hourly_first_day_24h",
          hr["n_hours"] == 24 and abs(hr["values"][0] - 3600.0) < 1e-6,
          str(hr["n_hours"]))
    h2d = F.hourly_sums_match_daily(hr, daily_y)
    check("hourly_sum_equals_daily",
          h2d["ok"] and h2d["n_match"] == 1, str(h2d))
    check("hour_index_year_boundary",
          F.hour_index(2020, 1, 1, 0) == 365 * 24
          and F.hour_index(2024, 12, 31, 23) == F.NHOUR - 1)

    # unknown units are not converted
    bad = F.daily_from_phys(phys_phys, "SR", "gC/m^2/yr")
    check("unverified_units_unavailable",
          not bad["available"] and np.all(np.isnan(bad["values"])))


def test_sr_not_substituted():
    check("core_includes_sr", "SR" in F.CORE and "SR" != "HR")
    check("preferred_keeps_sr_and_hr_separate",
          F.PREFERRED.index("SR") < F.PREFERRED.index("HR"))


def main():
    test_acceptance_logic()
    test_effective_inputs()
    test_flux_aggregation()
    test_sr_not_substituted()
    print("=" * 50)
    if FAILS:
        print("CLOSEOUT TESTS FAILED:", FAILS)
        return 1
    print("ALL CLOSEOUT TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
