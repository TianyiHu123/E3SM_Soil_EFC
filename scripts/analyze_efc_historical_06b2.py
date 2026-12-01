#!/usr/bin/env python3
"""Phase 06B2 diagnostics for one comparison pair.

Does not require first-year equality vs the 04D LITR3-only pilot. Event
maxima are located over the full 2019-2024 analysis window.

Treatment dual-pool ON: recorded K_LITR3 and K_SOIL3 vs EFC formulations.
LITR1/LITR2 native-formula reconstruction is outside targeted EFC acceptance
scope (those pools still use native T×W). LITR1/LITR2 treatment-minus-reference
diagnostics are retained.

A missing required recorded treatment rate is never replaced by a reconstructed
value. For a LITR3-only reference, a missing K_SOIL3 may be reconstructed from
native T×W as a labeled diagnostic only; agreement with that construction
formula is not independent validation.
"""
from __future__ import annotations
import argparse, glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L
import efc_run_inputs as I
import analyze_efc_historical_05 as A05

CAMP = "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
START = (2019, 1, 1)
STOP = (2025, 1, 1)
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
PARAM = "/global/cfs/cdirs/e3sm/inputdata/lnd/clm2/paramdata/clm_params_c211124.nc"
FORCING = CAMP + "/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
REL_TOL = 1.0e-5
ABS_FLOOR = 1.0e-18
EFF_MULT_TOL = 1.0e-6
EVENT_FRAC = 0.10
REST_DATES = ["2020-01-01", "2021-01-01", "2022-01-01",
              "2023-01-01", "2024-01-01", "2025-01-01"]

LAYER = ["K_LITR1", "K_LITR2", "K_LITR3", "K_SOIL3",
         "T_SCALAR", "W_SCALAR", "O_SCALAR", "TSOI", "H2OSOI"]
COL = ["LITR3C", "SOIL3C", "LITR3_HR", "SOIL3_HR", "HR", "SR",
       "TOTSOMC", "TOTSOMN", "TOTLITC", "GPP", "NEE", "ER",
       "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
WANT = LAYER + COL
FLUX_HOURLY = ["SR", "GPP", "ER", "HR", "LITR3_HR", "SOIL3_HR", "NEE",
               "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
FLUX_H0 = ["SR", "AR", "NPP", "GPP", "NEE", "ER", "HR", "LITR3_HR", "SOIL3_HR",
           "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
STOCK = ["LITR3C", "SOIL3C", "TOTLITC", "TOTSOMC", "TOTSOMN"]
HYDRO = ["TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR"]
OPTIONAL_REF = ("SOIL3_HR", "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C",
                "SOIL3C_TO_SOIL4C", "K_SOIL3")


def _jd(o):
    if isinstance(o, (cftime.datetime,)):
        return f"{o.year:04d}-{o.month:02d}-{o.day:02d} {o.hour:02d}:{o.minute:02d}:{o.second:02d}"
    return A05._json_default(o)


def native_k(rec, ksec_v, depth):
    T = np.atleast_1d(rec["vars"]["T_SCALAR"])[:L.NLEV]
    W = np.atleast_1d(rec["vars"]["W_SCALAR"])[:L.NLEV]
    O = np.atleast_1d(rec["vars"]["O_SCALAR"])[:L.NLEV]
    return ksec_v * T * W * depth * O


def ensure_k_soil3(phys, ksec_s3, depth, provenance, allow_reconstruct=False):
    """Optionally fill missing K_SOIL3 on a reference stream only.

    Treatment (allow_reconstruct=False): missing recorded values stay missing.
    Reference LITR3-only: native T×W fill is a labeled diagnostic, not validation.
    """
    n_rec = 0
    n_missing = 0
    for rec in phys.values():
        if "K_SOIL3" in rec["vars"]:
            n_rec += 1
        else:
            n_missing += 1
            if allow_reconstruct:
                rec["vars"]["K_SOIL3"] = native_k(rec, ksec_s3, depth)
                rec["vars"]["_K_SOIL3_reconstructed"] = True
    provenance["n_recorded"] = n_rec
    provenance["n_missing_recorded"] = n_missing
    provenance["n_reconstructed"] = n_missing if allow_reconstruct else 0
    provenance["allow_reconstruct"] = bool(allow_reconstruct)
    if n_missing == 0:
        provenance["label"] = "recorded"
        provenance["role"] = "recorded"
        provenance["independent_validation"] = True
    elif allow_reconstruct and n_rec == 0:
        provenance["label"] = "reconstructed_native_TxW"
        provenance["role"] = "diagnostic_only_not_independent_validation"
        provenance["independent_validation"] = False
        provenance["note"] = (
            "Native T×W reconstruction of a missing recorded K_SOIL3 is a labeled "
            "diagnostic. Agreement with the construction formula is not independent "
            "validation of the reference SOIL3 rate."
        )
    elif allow_reconstruct:
        provenance["label"] = "mixed"
        provenance["role"] = "diagnostic_mixed"
        provenance["independent_validation"] = False
        provenance["mixed_recorded_and_reconstructed"] = True
    else:
        provenance["label"] = "missing_required_recorded"
        provenance["role"] = "required_recorded_absent"
        provenance["independent_validation"] = False
        provenance["note"] = (
            "Missing required recorded treatment rate is not replaced with a "
            "reconstructed value."
        )
    return provenance


def _check_recorded_rate(phys, name, ksec_v, mode, fkey, efc, depth, required):
    """Score recorded rates only. Reconstructed values are not independent checks."""
    n_phys = len(phys)
    n_present = 0
    n_recon = 0
    n_checked = 0
    miss = 0
    mx = 0.0
    mag = 0.0
    for rec in phys.values():
        if name not in rec["vars"]:
            continue
        if rec["vars"].get(f"_{name}_reconstructed"):
            n_recon += 1
            continue
        n_present += 1
        K = np.atleast_1d(rec["vars"][name])[:L.NLEV]
        O = np.atleast_1d(rec["vars"]["O_SCALAR"])[:L.NLEV]
        b = rec["begin"]
        dk = (b.year, b.month, b.day)
        if mode == "efc":
            if dk not in fkey:
                miss += 1
                continue
            exp = ksec_v * efc[fkey[dk]][:L.NLEV] * depth * O
        else:
            exp = native_k(rec, ksec_v, depth)
        mx = max(mx, float(np.abs(K - exp).max()))
        mag = max(mag, float(np.abs(K).max()))
        n_checked += 1
    tol = max(REL_TOL * mag, ABS_FLOOR) if n_checked else max(ABS_FLOOR, 0.0)
    rec = {
        "field": name, "mode": mode, "required": bool(required),
        "n_phys": n_phys, "n_recorded": n_present, "n_reconstructed": n_recon,
        "n_checked": n_checked, "missing_forcing": miss,
        "max_abs_resid": mx, "tol": tol,
        "independent_validation": False,
        "accept": False,
    }
    if n_recon and n_present == 0:
        rec["mode"] = "native_reconstructed_diagnostic"
        rec["required"] = False
        rec["accept"] = True
        rec["independent_validation"] = False
        rec["note"] = (
            "Reconstructed native T×W K_SOIL3 is diagnostic only; residual vs "
            "the construction formula is not an independent validation check."
        )
        return rec
    if required:
        ok = (n_present == n_phys and n_checked == n_phys and n_recon == 0
              and miss == 0 and mx <= tol)
        rec["accept"] = bool(ok)
        rec["independent_validation"] = True
        if n_present < n_phys:
            rec["note"] = "required recorded field missing on some physical hours"
        return rec
    if n_present == 0:
        rec["accept"] = True
        rec["note"] = "optional recorded field absent; not required"
        return rec
    rec["accept"] = bool(n_checked == n_present and miss == 0 and mx <= tol)
    rec["independent_validation"] = True
    return rec


def reconstruct_pair_rates(on_phys, off_phys, fkey, efc, depth_on, depth_off,
                           kparams_on, kparams_off, dtime_on, dtime_off,
                           treat_efc_pools, ref_efc_pools):
    """Required recorded-rate checks for treatment and reference.

    LITR1/LITR2 native reconstruction is intentionally omitted: those pools
    still use native T×W and are outside targeted EFC acceptance scope.
    """
    out = {}
    specs = (
        ("treatment", on_phys, treat_efc_pools, kparams_on, dtime_on, depth_on, True),
        ("reference", off_phys, ref_efc_pools, kparams_off, dtime_off, depth_off, False),
    )
    kl3 = ks3 = None
    for tag, phys, efc_pools, kparams, dtime, depth, is_treat in specs:
        kl3 = L.ksec(kparams["k_l3"], dtime)
        ks3 = L.ksec(kparams["k_s3"], dtime)
        litr3_mode = "efc" if "litr3" in efc_pools else "native"
        soil3_mode = "efc" if "soil3" in efc_pools else "native"
        soil3_recorded = all(
            "K_SOIL3" in rec["vars"] and not rec["vars"].get("_K_SOIL3_reconstructed")
            for rec in phys.values())
        soil3_required = is_treat or ("soil3" in efc_pools) or soil3_recorded
        out[f"{tag}_K_LITR3"] = _check_recorded_rate(
            phys, "K_LITR3", kl3, litr3_mode, fkey, efc, depth, required=True)
        out[f"{tag}_K_SOIL3"] = _check_recorded_rate(
            phys, "K_SOIL3", ks3, soil3_mode, fkey, efc, depth,
            required=soil3_required)
    return out, kl3, ks3


def acceptance_failures_from_rates(rates):
    """Failed required checks for treatment and reference both enter acceptance."""
    fails = []
    for key, rec in rates.items():
        if rec.get("required") and not rec.get("accept"):
            fails.append(f"rate_{key}")
    return fails


def hourly_flux_annual(on_phys, off_phys, var):
    out = {}
    have = False
    for yr in YEARS:
        on_tot = 0.0
        off_tot = 0.0
        n = 0
        missing_ref = 0
        for k, rec in on_phys.items():
            if L.physical_year(rec["begin"], rec["end"]) != yr:
                continue
            if var not in rec["vars"]:
                continue
            if k not in off_phys or var not in off_phys[k]["vars"]:
                missing_ref += 1
                continue
            dur = (rec["end"] - rec["begin"]).total_seconds()
            on_tot += rec["vars"][var] * dur
            off_tot += off_phys[k]["vars"][var] * dur
            n += 1
        if n == 0:
            out[yr] = {"available": False, "reason": "no hourly pairs"}
            continue
        have = True
        out[yr] = {
            "available": True, "source": "hourly_duration_integral",
            "n_hours": n, "n_missing_ref": missing_ref,
            "on_gC_m2": on_tot, "off_gC_m2": off_tot,
            "diff_gC_m2": on_tot - off_tot,
            "pct": (100.0 * (on_tot - off_tot) / off_tot if off_tot != 0 else None),
        }
    if have:
        diffs = [out[y]["diff_gC_m2"] for y in YEARS if out[y].get("available")]
        out["cumulative_diff_gC_m2"] = float(sum(diffs)) if diffs else None
    else:
        out["cumulative_diff_gC_m2"] = None
        out["note"] = "hourly flux contrast unavailable for this pair"
    return out


def h0_flux_annual(run, case, var):
    """Annual mean × decoded interval duration. Not manufactured from hourly."""
    out = {}
    pref = f"{run}/{case}"
    for f in sorted(glob.glob(pref + ".elm.h0.*.nc")):
        d = Dataset(f)
        t = d.variables["time"]
        u = t.units
        c = getattr(t, "calendar", "noleap")
        tb = np.asarray(d.variables[t.bounds][:], float)
        b = cftime.num2date(tb[-1, 0], u, c)
        e = cftime.num2date(tb[-1, 1], u, c)
        yr = L.averaging_year(b, e, START)
        if yr is None or var not in d.variables:
            d.close()
            continue
        mean = float(np.asarray(d.variables[var][:]).ravel()[-1])
        dur_s = float((tb[-1, 1] - tb[-1, 0]) * 86400.0)
        out[int(yr)] = {
            "available": True, "source": "h0_annual_mean_times_duration",
            "mean_gC_m2_s": mean, "duration_s": dur_s,
            "total_gC_m2": mean * dur_s,
            "begin": _jd(b), "end": _jd(e),
            "units": getattr(d.variables[var], "units", None),
            "long_name": getattr(d.variables[var], "long_name", None),
        }
        d.close()
    return out


def pack_event(on_phys, off_phys, ev, var):
    if ev is None:
        return None
    keys = L.event_hours_at_layer(on_phys, off_phys, var, ev["layer"],
                                  ev["key"], ev["abs"], frac=EVENT_FRAC)
    return {
        "variable": var, "abs": ev["abs"], "signed": ev["signed"],
        "begin": _jd(ev["begin"]), "end": _jd(ev["end"]),
        "layer": ev["layer"], "layer_1based": ev["layer_1based"],
        "depth_m": ev["depth_m"], "on": ev["on"], "off": ev["off"],
        "duration_definition": (
            f"contiguous hours at the peak layer with |Δ| >= {EVENT_FRAC:.2f} "
            "× peak |Δ|; descriptive only, not an acceptance criterion"),
        "duration_hours": len(keys),
        "duration_begin": _jd(on_phys[keys[0]]["begin"]) if keys else None,
        "duration_end": _jd(on_phys[keys[-1]]["end"]) if keys else None,
        "search_window": "full analysis period 2019-2024",
    }


def endpoint_stocks(on_phys, off_phys, on_init, off_init,
                    on_run, on_case, off_run, off_case):
    """True endpoints from files present in each rundir.

    Distinguishes instantaneous restart stocks, last-hour h1 means, and
    (separately recorded) h0 annual means. Availability is derived from
    actual restart files, not inherited Phase 05 notes.
    """
    rvars = {"TOTSOMC": "totsomc", "TOTLITC": "totlitc"}

    def rpath(run, case, date):
        return f"{run}/{case}.elm.r.{date}-00000.nc"

    restart = {"on": {}, "off": {}}
    restart_available = {"on": [], "off": []}
    for date in REST_DATES:
        for tag, run, case in (("on", on_run, on_case), ("off", off_run, off_case)):
            p = rpath(run, case, date)
            exists = os.path.isfile(p)
            row = {"file": p, "exists": exists, "kind": "instantaneous_restart"}
            if exists:
                restart_available[tag].append(date)
                for histn, rn in rvars.items():
                    row[histn] = L.restart_column_value(p, rn)
            else:
                for histn in rvars:
                    row[histn] = None
            restart[tag][date] = row

    def h1_at_end(phys, ymd):
        endk = L.ikey(L.cf_dt(ymd))
        for k, rec in phys.items():
            if k[1] == endk:
                return {v: float(np.atleast_1d(rec["vars"][v]).ravel()[0])
                        for v in STOCK if v in rec["vars"]}
        return None

    h1 = {"on": {}, "off": {}}
    for date in REST_DATES:
        y, m, d = (int(x) for x in date.split("-"))
        h1["on"][date] = h1_at_end(on_phys, (y, m, d))
        h1["off"][date] = h1_at_end(off_phys, (y, m, d))

    def init_vals(init_recs):
        if not init_recs:
            return None
        rec = next(iter(init_recs.values()))
        return {v: float(np.atleast_1d(rec["vars"][v]).ravel()[0])
                for v in STOCK if v in rec["vars"]}

    initial = {
        "on": init_vals(on_init), "off": init_vals(off_init),
        "note": ("h1 initialization-boundary record (interval ending at "
                 "2019-01-01); not a restart and not a last-hour mean of 2019"),
        "kind": "h1_initialization_boundary_hourly_mean",
    }
    diff_restart = {}
    diff_h1 = {}
    for date in REST_DATES:
        on_ok = restart["on"][date].get("exists") and all(
            restart["on"][date].get(v) is not None for v in rvars)
        off_ok = restart["off"][date].get("exists") and all(
            restart["off"][date].get(v) is not None for v in rvars)
        if on_ok and off_ok:
            diff_restart[date] = {
                v: restart["on"][date][v] - restart["off"][date][v] for v in rvars}
        if h1["on"][date] and h1["off"][date]:
            diff_h1[date] = {
                v: h1["on"][date][v] - h1["off"][date][v]
                for v in STOCK if v in h1["on"][date] and v in h1["off"][date]}
    init_diff = None
    if initial["on"] and initial["off"]:
        init_diff = {v: initial["on"][v] - initial["off"][v]
                     for v in STOCK if v in initial["on"] and v in initial["off"]}
    return {
        "sampling": {
            "TOTSOMC_TOTLITC_restart": (
                "ELM restart column-0 diagnostics (totsomc, totlitc); "
                "instantaneous state at the restart instant"),
            "h1_last_hour": (
                "h1 last physical hour ending at the boundary "
                "(cell_methods=time: mean over that hour), not an instantaneous state"),
            "h0_annual_mean": (
                "h0 averaging-period mean; not a state at a time and not used as "
                "an endpoint here (see annual_mean_stocks)"),
            "excluded": "unweighted sums of litr3c_vr / cwdc_vr are not used",
        },
        "units": "gC/m2 (TOTSOMN: gN/m2)",
        "restart_active_column": L.RESTART_ACTIVE_COL,
        "restart_dates_requested": REST_DATES,
        "restart_dates_available": restart_available,
        "note": (
            "Restart availability is derived from files present for each case. "
            "Instantaneous restart stocks, last-hour history means, and annual "
            "means are labeled separately."
        ),
        "restart_on": restart["on"], "restart_off": restart["off"],
        "on_minus_off_restart": diff_restart,
        "h1_last_hour_on": h1["on"], "h1_last_hour_off": h1["off"],
        "on_minus_off_h1_last_hour": diff_h1,
        "initial_h1": initial, "on_minus_off_initial_h1": init_diff,
    }


def _compact_eff(eff):
    return I.k_parameters(eff) | {
        "namelist_path": (eff.get("namelist") or {}).get("path"),
        "namelist_kind": (eff.get("namelist") or {}).get("kind"),
        "use_vertsoilc": eff.get("use_vertsoilc"),
        "finidat": eff.get("finidat"),
        "paramfile_staged": {
            "path": (eff.get("paramfile_staged") or {}).get("path"),
            "sha256": (eff.get("paramfile_staged") or {}).get("sha256"),
            "params": (eff.get("paramfile_staged") or {}).get("params"),
        },
        "paramfile_source": {
            "path": (eff.get("paramfile_source") or {}).get("path"),
            "sha256": (eff.get("paramfile_source") or {}).get("sha256"),
        },
        "paramfile_values_match_source": eff.get("paramfile_values_match_source"),
        "decomp_depth_efolding": eff.get("decomp_depth_efolding"),
        "sidecar": {k: v for k, v in (eff.get("sidecar") or {}).items() if k != "text"},
        "datm": {k: v for k, v in (eff.get("datm") or {}).items() if k != "streams"},
        "issues": eff.get("issues"),
        "ok": eff.get("ok"),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--treatment-run", required=True)
    p.add_argument("--treatment-case", required=True)
    p.add_argument("--reference-run", required=True)
    p.add_argument("--reference-case", required=True)
    p.add_argument("--treatment-label", default="LITR3+SOIL3 ON")
    p.add_argument("--reference-label", default="OFF")
    p.add_argument("--pair-name", required=True)
    p.add_argument("--treat-efc-pools", default="litr3,soil3")
    p.add_argument("--ref-efc-pools", default="")
    p.add_argument("--forcing", default=FORCING)
    p.add_argument("--out", required=True)
    p.add_argument("--skip-pilot", action="store_true", default=True)
    a = p.parse_args()
    treat_efc = [x for x in a.treat_efc_pools.split(",") if x]
    ref_efc = [x for x in a.ref_efc_pools.split(",") if x]

    issues = []
    accept_fail = []
    ON = (a.treatment_run, a.treatment_case)
    OFF = (a.reference_run, a.reference_case)
    A05.ON, A05.OFF = ON, OFF
    A05.START = START
    A05.STOCK = STOCK

    eff_on = I.read_effective_inputs(a.treatment_run)
    eff_off = I.read_effective_inputs(a.reference_run)
    for tag, eff in (("TREATMENT", eff_on), ("REFERENCE", eff_off)):
        for msg in eff.get("issues") or []:
            issues.append(f"{tag} {msg}")
            accept_fail.append(f"effective_inputs_{tag.lower()}")

    kp_on = I.k_parameters(eff_on)
    kp_off = I.k_parameters(eff_off)
    if kp_on["dtime_s"] is None or kp_on["decomp_depth_efolding"] is None:
        issues.append("TREATMENT dtime or decomp_depth_efolding not established")
        accept_fail.append("params_treatment")
    if kp_off["dtime_s"] is None or kp_off["decomp_depth_efolding"] is None:
        issues.append("REFERENCE dtime or decomp_depth_efolding not established")
        accept_fail.append("params_reference")

    want_load = list(WANT)
    on = L.load_stream(*ON, "h1", want_load, issues, "TREATMENT")
    off = L.load_stream(*OFF, "h1", want_load, issues, "REFERENCE")
    if on is None or off is None:
        print("FAILED to load treatment/reference history")
        return 1
    fkey, efc = L.load_forcing(a.forcing)
    zsoi = np.asarray(on["zsoi"][:L.NLEV], float)
    depth_on = L.depth_factor(zsoi, efolding=kp_on["decomp_depth_efolding"])
    depth_off = L.depth_factor(zsoi, efolding=kp_off["decomp_depth_efolding"])
    staged_on = (eff_on.get("paramfile_staged") or {}).get("params") or {}
    staged_off = (eff_off.get("paramfile_staged") or {}).get("params") or {}
    vfy_src = L.verify_hist_lib_k_params(PARAM)
    if not vfy_src["ok"]:
        issues.append(f"source parameter mismatch {vfy_src['mismatch']}")
        accept_fail.append("params_source")
    if not staged_on:
        issues.append("TREATMENT staged paramfile unreadable")
        accept_fail.append("params_treatment")
        staged_on = vfy_src["params"]
    if not staged_off:
        issues.append("REFERENCE staged paramfile unreadable")
        accept_fail.append("params_reference")
        staged_off = vfy_src["params"]
    dtime_on = kp_on["dtime_s"] if kp_on["dtime_s"] is not None else L.DT
    dtime_off = kp_off["dtime_s"] if kp_off["dtime_s"] is not None else L.DT
    on_phys, on_init, ie = L.physical_records(on, start_ymd=START)
    off_phys, off_init, _ = L.physical_records(off, start_ymd=START)

    ksoil_on = ensure_k_soil3(
        on_phys, L.ksec(staged_on["k_s3"], dtime_on), depth_on, {},
        allow_reconstruct=False)
    ksoil_off = ensure_k_soil3(
        off_phys, L.ksec(staged_off["k_s3"], dtime_off), depth_off, {},
        allow_reconstruct=("soil3" not in ref_efc))
    if ksoil_on["label"] == "missing_required_recorded":
        issues.append("TREATMENT missing required recorded K_SOIL3")
        accept_fail.append("missing_recorded_treatment_K_SOIL3")

    required_on = list(dict.fromkeys(WANT))  # dual-pool treatment records K_SOIL3 and SOIL3_HR
    required_off = [v for v in required_on if v not in OPTIONAL_REF]
    if "soil3" in ref_efc:
        required_off = list(dict.fromkeys(required_off + ["K_SOIL3"]))
    cov_on = L.coverage_check(on_phys, START, STOP, issues, "TREATMENT-6yr")
    cov_off = L.coverage_check(off_phys, START, STOP, issues, "REFERENCE-6yr")
    match = L.matched_coverage(on_phys, off_phys, issues, "pair")
    miss_on = L.missing_required_vars(on_phys, required_on, issues, "TREATMENT")
    miss_off = L.missing_required_vars(off_phys, required_off, issues, "REFERENCE")
    if not cov_on["complete"]:
        accept_fail.append("coverage_treatment")
    if not cov_off["complete"]:
        accept_fail.append("coverage_reference")
    if not match["complete"]:
        accept_fail.append("coverage_match")
    if miss_on:
        accept_fail.append("missing_required_treatment")
    if miss_off:
        accept_fail.append("missing_required_reference")
    if len(fkey) != 2190:
        accept_fail.append("efc_record_count")

    rates, kl3, ks3 = reconstruct_pair_rates(
        on_phys, off_phys, fkey, efc, depth_on, depth_off,
        staged_on, staged_off, dtime_on, dtime_off, treat_efc, ref_efc)
    accept_fail.extend(acceptance_failures_from_rates(rates))

    flux_hourly = {v: hourly_flux_annual(on_phys, off_phys, v) for v in FLUX_HOURLY}
    flux_h0 = {}
    for v in FLUX_H0:
        on_a = h0_flux_annual(*ON, v)
        off_a = h0_flux_annual(*OFF, v)
        years = sorted(set(on_a) & set(off_a))
        block = {}
        for y in years:
            ot = on_a[y]["total_gC_m2"]
            ft = off_a[y]["total_gC_m2"]
            block[y] = {
                "available": True, "source": "h0_annual_mean_times_duration",
                "on_gC_m2": ot, "off_gC_m2": ft, "diff_gC_m2": ot - ft,
            }
        if years:
            block["cumulative_diff_gC_m2"] = sum(block[y]["diff_gC_m2"] for y in years)
        else:
            block["available"] = False
            block["reason"] = f"{v} not on both h0 streams"
        flux_h0[v] = {"treatment": on_a, "reference": off_a, "diff": block}

    unavailable = []
    for v in FLUX_HOURLY:
        if not any(flux_hourly[v][y].get("available") for y in YEARS
                   if isinstance(flux_hourly[v].get(y), dict)):
            unavailable.append(f"hourly_{v}")

    A05.STOCK = STOCK
    annual_mean = A05.h0_annual_means()
    endpoints = endpoint_stocks(
        on_phys, off_phys, on_init, off_init,
        a.treatment_run, a.treatment_case, a.reference_run, a.reference_case)

    A05.HYDRO = HYDRO
    A05.YEARS = YEARS
    A05.EVENT_FRAC = EVENT_FRAC
    hydro, _old_events = A05.hydrothermal_stats(on_phys, off_phys, zsoi)
    ev_t = L.locate_max_abs_diff(on_phys, off_phys, "TSOI", zsoi, year=None)
    ev_h = L.locate_max_abs_diff(on_phys, off_phys, "H2OSOI", zsoi, year=None)
    pT = pack_event(on_phys, off_phys, ev_t, "TSOI")
    pH = pack_event(on_phys, off_phys, ev_h, "H2OSOI")
    same = (ev_t is not None and ev_h is not None
            and ev_t["key"] == ev_h["key"] and ev_t["layer"] == ev_h["layer"])
    if pT:
        pT["coincident_with_other"] = same
    if pH:
        pH["coincident_with_other"] = same
    events = {
        "tsoi_max_abs": pT, "h2osoi_max_abs": pH, "same_event": same,
        "note": "maxima located over the full 2019-2024 analysis period, not 2022-only",
    }

    oxc = 0; oxn = 0
    for k in on_phys:
        if k not in off_phys:
            continue
        d = on_phys[k]["vars"]["O_SCALAR"] - off_phys[k]["vars"]["O_SCALAR"]
        oxc += int((d != 0).sum()); oxn += d.size

    if issues:
        accept_fail.append("collected_issues")
    seen = set(); acc = []
    for x in accept_fail:
        if x not in seen:
            acc.append(x); seen.add(x)

    summary = {
        "phase": "06B2",
        "pair_name": a.pair_name,
        "delta_definition": f"{a.treatment_label} minus {a.reference_label}",
        "treatment": {"run": ON[0], "case": ON[1], "label": a.treatment_label,
                      "efc_pools": treat_efc},
        "reference": {"run": OFF[0], "case": OFF[1], "label": a.reference_label,
                      "efc_pools": ref_efc},
        "pilot_equality_required": False,
        "coverage": {"on": cov_on, "off": cov_off, "matched": match,
                     "init_on": len(on_init), "init_off": len(off_init),
                     "init_end": list(ie) if ie else None},
        "effective_inputs": {"treatment": _compact_eff(eff_on),
                             "reference": _compact_eff(eff_off)},
        "params": {
            "verified_source": vfy_src,
            "dtime_s_treatment": dtime_on, "dtime_s_reference": dtime_off,
            "k_l3_sec_treatment": float(L.ksec(staged_on["k_l3"], dtime_on)),
            "k_s3_sec_treatment": float(L.ksec(staged_on["k_s3"], dtime_on)),
            "decomp_depth_efolding_treatment": kp_on["decomp_depth_efolding"],
            "decomp_depth_efolding_reference": kp_off["decomp_depth_efolding"],
            "depth_factor_treatment": [float(x) for x in depth_on],
            "zsoi_m": [float(x) for x in zsoi],
            "litr1_litr2_scope": (
                "LITR1 and LITR2 still use native T×W in the current Fortran "
                "implementation. Same-run native-formula reconstruction of those "
                "pools is outside the targeted EFC acceptance scope. Hydrothermal "
                "feedback does not invalidate a same-run reconstruction; it is "
                "simply not required here. Treatment-minus-reference LITR1/LITR2 "
                "diagnostics are retained."
            ),
        },
        "k_soil3_provenance": {"treatment": ksoil_on, "reference": ksoil_off},
        "rate_reconstruction": rates,
        "annual_flux_response": flux_hourly,
        "annual_h0_flux": flux_h0,
        "unavailable_hourly_flux_contrasts": unavailable,
        "annual_mean_stocks": annual_mean,
        "endpoint_stocks": endpoints,
        "hydrothermal_oxygen": hydro,
        "oxygen_affected_layerhours": {
            "n_changed": oxc, "n_total": oxn,
            "fraction": oxc / oxn if oxn else 0.0,
        },
        "identified_events": events,
        "issues": issues,
        "validation_acceptance": "PASS" if not acc else "FAIL",
        "acceptance_failures": acc,
        "note": ("LITR3_HR and SOIL3_HR are HR components and are not stacked "
                 "with HR. SR is total soil respiration (HR + root respiration) "
                 "and is not substituted by HR. No independent C/N/P budget "
                 "reconstruction."),
    }
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(summary, open(a.out, "w"), indent=2, default=_jd)
    print("PAIR", a.pair_name, "ACCEPT", summary["validation_acceptance"], acc)
    print("K_SOIL3 provenance", ksoil_on["label"], "/", ksoil_off["label"])
    print("rate", {k: rec.get("accept") for k, rec in rates.items()})
    print("unavailable hourly", unavailable)
    print("->", a.out)
    return 0 if not acc else 1


if __name__ == "__main__":
    sys.exit(main())
