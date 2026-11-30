#!/usr/bin/env python3
"""Phase 06B2 diagnostics for one comparison pair.

Does not require first-year equality vs the 04D LITR3-only pilot. Event
maxima are located over the full 2019-2024 analysis window. K_SOIL3 is
reconstructed from native T×W when the reference stream did not record it.
"""
from __future__ import annotations
import argparse, glob, json, os, sys
import numpy as np, cftime
from netCDF4 import Dataset

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efc_hist_lib as L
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

LAYER = ["K_LITR1", "K_LITR2", "K_LITR3", "K_SOIL3",
         "T_SCALAR", "W_SCALAR", "O_SCALAR", "TSOI", "H2OSOI"]
COL = ["LITR3C", "SOIL3C", "LITR3_HR", "SOIL3_HR", "HR",
       "TOTSOMC", "TOTSOMN", "TOTLITC", "GPP", "NEE", "ER",
       "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
WANT = LAYER + COL
FLUX_HOURLY = ["GPP", "ER", "HR", "LITR3_HR", "SOIL3_HR", "NEE",
               "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
STOCK = ["LITR3C", "SOIL3C", "TOTLITC", "TOTSOMC", "TOTSOMN"]
HYDRO = ["TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR"]


def _jd(o):
    if isinstance(o, (cftime.datetime,)):
        return f"{o.year:04d}-{o.month:02d}-{o.day:02d} {o.hour:02d}:{o.minute:02d}:{o.second:02d}"
    return A05._json_default(o)


def native_k(rec, ksec_v, depth):
    T = np.atleast_1d(rec["vars"]["T_SCALAR"])[:L.NLEV]
    W = np.atleast_1d(rec["vars"]["W_SCALAR"])[:L.NLEV]
    O = np.atleast_1d(rec["vars"]["O_SCALAR"])[:L.NLEV]
    return ksec_v * T * W * depth * O


def ensure_k_soil3(phys, ksec_s3, depth, provenance):
    """Fill K_SOIL3 from native T×W when the stream did not record it."""
    n_rec = 0
    n_missing = 0
    for rec in phys.values():
        if "K_SOIL3" in rec["vars"]:
            n_rec += 1
        else:
            rec["vars"]["K_SOIL3"] = native_k(rec, ksec_s3, depth)
            rec["vars"]["_K_SOIL3_reconstructed"] = True
            n_missing += 1
    if n_missing and n_rec:
        provenance["mixed_recorded_and_reconstructed"] = True
    provenance["n_recorded"] = n_rec
    provenance["n_reconstructed"] = n_missing
    provenance["label"] = ("recorded" if n_missing == 0 else
                           ("reconstructed_native_TxW" if n_rec == 0 else "mixed"))
    return provenance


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


def reconstruct_pair_rates(on_phys, off_phys, fkey, efc, depth, kparams, dtime,
                           treat_efc_pools, ref_efc_pools):
    kl3 = L.ksec(kparams["k_l3"], dtime)
    ks3 = L.ksec(kparams["k_s3"], dtime)
    out = {}
    for tag, phys, efc_pools in (
        ("treatment", on_phys, treat_efc_pools),
        ("reference", off_phys, ref_efc_pools),
    ):
        for name, ksec_v, pool in (
            ("K_LITR3", kl3, "litr3"),
            ("K_SOIL3", ks3, "soil3"),
        ):
            mode = "efc" if pool in efc_pools else "native"
            mag = 0.0; mx = 0.0; n = 0; miss = 0
            for k, rec in phys.items():
                if name not in rec["vars"]:
                    continue
                K = np.atleast_1d(rec["vars"][name])[:L.NLEV]
                O = np.atleast_1d(rec["vars"]["O_SCALAR"])[:L.NLEV]
                b = rec["begin"]; dk = (b.year, b.month, b.day)
                if mode == "efc":
                    if dk not in fkey:
                        miss += 1
                        continue
                    exp = ksec_v * efc[fkey[dk]][:L.NLEV] * depth * O
                else:
                    exp = native_k(rec, ksec_v, depth)
                mx = max(mx, float(np.abs(K - exp).max()))
                mag = max(mag, float(np.abs(K).max()))
                n += 1
            tol = max(REL_TOL * mag, ABS_FLOOR)
            out[f"{tag}_{name}"] = {
                "mode": mode, "n": n, "missing_forcing": miss,
                "max_abs_resid": mx, "tol": tol, "accept": n > 0 and miss == 0 and mx <= tol,
            }
    return out, kl3, ks3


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

    want_load = list(WANT)
    on = L.load_stream(*ON, "h1", want_load, issues, "TREATMENT")
    off = L.load_stream(*OFF, "h1", want_load, issues, "REFERENCE")
    if on is None or off is None:
        print("FAILED to load treatment/reference history")
        return 1
    fkey, efc = L.load_forcing(a.forcing)
    zsoi = np.asarray(on["zsoi"][:L.NLEV], float)
    depth = L.depth_factor(zsoi)
    vfy = L.verify_hist_lib_k_params(PARAM)
    if not vfy["ok"]:
        issues.append(f"parameter mismatch {vfy['mismatch']}")
        accept_fail.append("params")
    kparams = vfy["params"]
    dtime = L.DT
    on_phys, on_init, ie = L.physical_records(on, start_ymd=START)
    off_phys, off_init, _ = L.physical_records(off, start_ymd=START)

    ksoil_on = ensure_k_soil3(on_phys, L.ksec(kparams["k_s3"], dtime), depth, {})
    ksoil_off = ensure_k_soil3(off_phys, L.ksec(kparams["k_s3"], dtime), depth, {})

    required_on = [v for v in WANT if v != "K_SOIL3"]
    # SOIL3_HR and transfers may be absent from a reused reference.
    required_off = [v for v in required_on if v not in (
        "SOIL3_HR", "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C",
        "K_SOIL3")]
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
        on_phys, off_phys, fkey, efc, depth, kparams, dtime, treat_efc, ref_efc)
    for key, rec in rates.items():
        if key.startswith("treatment_") and not rec["accept"]:
            accept_fail.append(f"rate_{key}")

    flux_hourly = {v: hourly_flux_annual(on_phys, off_phys, v) for v in FLUX_HOURLY}
    flux_h0 = {}
    for v in ("SOIL3_HR", "LITR3_HR", "HR", "LITR3C_TO_SOIL3C",
              "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"):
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
    endpoints = A05.endpoint_stocks(on_phys, off_phys, on_init, off_init)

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
        "params": {
            "verified": vfy, "dtime_s": dtime,
            "k_l3_sec": float(kl3), "k_s3_sec": float(ks3),
            "depth_factor": [float(x) for x in depth],
            "zsoi_m": [float(x) for x in zsoi],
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
                 "with HR. No independent C/N/P budget reconstruction."),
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
