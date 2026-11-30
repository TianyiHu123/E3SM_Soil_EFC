#!/usr/bin/env python3
"""Phase 06B2: LITR3+SOIL3 OLMT OFF/ON validation.

OFF gate: exact scientific-array agreement vs accepted 06B LITR3-only OFF,
including every annual restart 2020-01-01 through 2025-01-01.

ON checks (after the OFF gate): sidecar/forcing identity, coverage, compact
logging, and reconstruction of K_LITR3 and K_SOIL3 from each run's own fields
and the effective CN/CTC parameters. Does not require equality to the 04D
LITR3-only pilot.
"""
from __future__ import annotations
import argparse, glob, hashlib, json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMP = HERE.parent
sys.path.insert(0, str(HERE))
import compare_efc_off_04c as C  # noqa: E402
import efc_hist_lib as L  # noqa: E402
import numpy as np

OFF_NEW = CAMP / "ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run"
ON_NEW = CAMP / "ABBY/efc_l3s3_on_06b2/ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC/run"
OFF_REF = CAMP / "ABBY/efc_off_06b/ABBY_efc_off_06b_I20TRCNPRDCTCBC/run"
ON_L3 = CAMP / "ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run"
OFF_CASE = "ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC"
ON_CASE = "ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC"
OFF_REF_CASE = "ABBY_efc_off_06b_I20TRCNPRDCTCBC"
ON_L3_CASE = "ABBY_efc_on_06b_I20TRCNPRDCTCBC"
EXE_NEW = CAMP / ("ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/"
                  "bld/e3sm.exe")
EXE_L3ONLY = CAMP / "build/efc_compile_followup/bld/e3sm.exe"
FIN = CAMP / ("ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run/"
              "ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc")
EFC = CAMP / "efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
PARAM = Path("/global/cfs/cdirs/e3sm/inputdata/lnd/clm2/paramdata/"
             "clm_params_c211124.nc")
FIN_SHA = "07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f"
EFC_SHA = "650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18"
L3ONLY_EXE_SHA = "0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d"
START = (2019, 1, 1)
STOP = (2025, 1, 1)
EXPECTED_HOURS = 52560
REST_DATES = ["2020-01-01", "2021-01-01", "2022-01-01",
              "2023-01-01", "2024-01-01", "2025-01-01"]
REL_TOL = 1.0e-5
ABS_FLOOR = 1.0e-18
EFF_MULT_TOL = 1.0e-6

H1_COMMON = [
    "TSOI", "H2OSOI", "T_SCALAR", "W_SCALAR", "O_SCALAR",
    "K_LITR1", "K_LITR2", "K_LITR3", "LITR3C", "LITR3_HR", "HR",
    "TOTSOMC", "TOTSOMN", "TOTLITC", "SOIL3C", "GPP", "NEE", "ER",
]
H0_COMMON = H1_COMMON + [
    "SOIL3_HR", "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C",
    "SOIL3C_vr",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def nml_body(path):
    return Path(path).read_text() if Path(path).is_file() else ""


def grep_logs(rundir, pattern):
    hits = []
    for p in sorted(Path(rundir).glob("*.log.*")) + sorted(Path(rundir).glob("e3sm_error.txt")):
        try:
            text = p.read_text(errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            if pattern in line:
                hits.append(line.strip())
    return hits


def format_check(rundir, case, issues, tag):
    rec = {"h0": [], "h1": [], "calendar": None}
    for stream in ("h0", "h1"):
        files = sorted(glob.glob(str(Path(rundir) / f"{case}.elm.{stream}.*.nc")))
        rec[stream] = [os.path.basename(f) for f in files]
        if not files:
            issues.append(f"{tag}:{stream} no history files")
            continue
        from netCDF4 import Dataset
        d = Dataset(files[0])
        t = d.variables["time"]
        rec["calendar"] = getattr(t, "calendar", None)
        rec["time_units"] = getattr(t, "units", None)
        if stream == "h1":
            rec["h1_dims"] = {k: len(v) for k, v in d.dimensions.items()}
            rec["h1_present"] = {}
            for v in ("K_LITR3", "K_SOIL3", "SOIL3_HR", "SOIL3C",
                      "LITR3C_TO_SOIL3C", "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"):
                rec["h1_present"][v] = v in d.variables
        d.close()
        years = [os.path.basename(f).split(".")[-2][:4] for f in files]
        if "2018" in years:
            issues.append(f"{tag}:{stream} unexpectedly contains 2018 files")
    rec["restarts"] = sorted(os.path.basename(f) for f in
                             glob.glob(str(Path(rundir) / f"{case}.elm.r.20*.nc")))
    rec["noleap"] = rec.get("calendar") in ("noleap", "365_day")
    if not rec["noleap"]:
        issues.append(f"{tag} calendar is {rec.get('calendar')}, expected noleap")
    return rec


def logging_check(rundir, issues, tag):
    err = Path(rundir) / "e3sm_error.txt"
    old_log = Path(rundir) / "e3sm_log.txt"
    rec = {
        "e3sm_error_exists": err.is_file(),
        "e3sm_log_exists": old_log.is_file(),
        "component_logs": sorted(p.name for p in Path(rundir).glob("*.log.*")),
        "pio_warning_in_error": 0,
    }
    if not err.is_file():
        issues.append(f"{tag} missing e3sm_error.txt")
    else:
        text = err.read_text(errors="replace")
        rec["e3sm_error_lines"] = text.count("\n")
        rec["pio_warning_in_error"] = text.count("PIO: WARNING")
        if rec["pio_warning_in_error"]:
            issues.append(f"{tag} e3sm_error.txt still contains PIO: WARNING")
    if old_log.is_file() and old_log.stat().st_size > 0:
        issues.append(f"{tag} unexpected nonempty e3sm_log.txt")
    if not rec["component_logs"]:
        issues.append(f"{tag} missing component logs")
    return rec


def coverage_hours(rundir, case, issues, tag, want):
    obj = L.load_stream(str(rundir), case, "h1", want, issues, tag)
    if obj is None:
        return {"complete": False}
    phys, init, init_end = L.physical_records(obj, start_ymd=START)
    cov = L.coverage_check(phys, START, STOP, issues, tag)
    cov["n_init"] = len(init)
    cov["init_end"] = list(init_end)
    return cov


def pair_compare(new_run, new_case, ref_run, ref_case, issues):
    """Exact compare of common scientific contents; all annual restarts required."""
    new = (str(new_run), new_case)
    ref = (str(ref_run), ref_case)
    saved = list(C.HIST_VARS)
    C.HIST_VARS[:] = list(H0_COMMON)
    h0 = C.compare_stream("h0", new, ref, issues)
    C.HIST_VARS[:] = list(H1_COMMON)
    h1 = C.compare_stream("h1", new, ref, issues)
    C.HIST_VARS[:] = saved
    restarts = {}
    rest_issues = []
    rest_max = 0.0
    rest_nz = 0
    rest_mask = 0
    for date in REST_DATES:
        rnew = Path(new_run) / f"{new_case}.elm.r.{date}-00000.nc"
        rref = Path(ref_run) / f"{ref_case}.elm.r.{date}-00000.nc"
        if not rnew.is_file():
            issues.append(f"new restart missing {date}")
            restarts[date] = {"status": "new_missing"}
            continue
        if not rref.is_file():
            issues.append(f"reference restart missing {date} (required for 06B2 vs 06B)")
            restarts[date] = {"status": "ref_missing"}
            continue
        rec = C.restart_compare(str(new_run), str(ref_run), new_case, ref_case,
                                date, rest_issues)
        restarts[date] = rec
        if rec.get("status") == "compared":
            rest_max = max(rest_max, rec.get("physical_max_abs_diff", 0.0))
            rest_nz += rec.get("physical_n_nonzero", 0)
            rest_mask += rec.get("physical_mask_mismatch", 0)
    issues.extend(rest_issues)
    summary = {"issues": issues, "h0": h0, "h1": h1,
               "restart_2025": restarts.get("2025-01-01", {})}
    v, agg = C.verdict(summary)
    # Fold every annual restart into the verdict, not only 2025.
    if rest_nz or rest_mask:
        v = "FAIL" if rest_max > C.REVIEW_TOL else (
            "REVIEW_REQUIRED" if v == "PASS" else v)
        if rest_nz:
            issues.append(f"annual restarts have {rest_nz} nonzero scientific diffs "
                          f"(max_abs={rest_max})")
    agg["restart_all_dates"] = REST_DATES
    agg["restart_all_max_abs"] = rest_max
    agg["restart_all_n_nonzero"] = rest_nz
    agg["restart_all_mask_mismatch"] = rest_mask
    if any(restarts[d].get("status") != "compared" for d in REST_DATES
           if d in restarts) or len(restarts) != len(REST_DATES):
        v = "FAIL"
    return {"verdict": v, "aggregate": agg, "h0": h0, "h1": h1,
            "restarts": restarts}


def parse_elm_in(rundir):
    p = Path(rundir) / "elm_in"
    if not p.is_file():
        p = Path(rundir) / "lnd_in"
    text = p.read_text() if p.is_file() else ""
    keys = ["dtime", "decomp_depth_efolding", "use_vertsoilc", "use_nofire",
            "hist_fincl1", "hist_fincl2", "hist_nhtfrq", "hist_mfilt",
            "finidat", "paramfile", "fsurdat"]
    out = {}
    for k in keys:
        m = re.search(rf"^\s*{k}\s*=\s*(.+)$", text, re.M)
        if m:
            out[k] = m.group(1).strip().rstrip(",")
    return out


def exe_identity(path):
    if not Path(path).is_file():
        return {"path": str(path), "exists": False}
    rec = {"path": str(path), "exists": True, "sha256": sha256(path),
           "size": Path(path).stat().st_size}
    try:
        rec["file_type"] = subprocess.check_output(
            ["file", str(path)], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        rec["file_type"] = None
    rec["is_l3only_exe"] = rec["sha256"] == L3ONLY_EXE_SHA
    return rec


def launched_exe_from_script(script):
    text = Path(script).read_text() if Path(script).is_file() else ""
    m = re.search(r"(\S+/e3sm\.exe)", text)
    return m.group(1) if m else None


def reconstruct_rate(phys, fkey, efc, depth, ksec_v, kname, mode, issues, tag):
    """mode='efc' uses prescribed scalar; mode='native' uses T×W."""
    res = []; mag = 0.0; miss = 0; nchk = 0; worst = (0.0, None, None)
    nz_efc = 0; nz_o = 0; nz_depth = 0; eff = []
    for k in sorted(phys):
        r = phys[k]; b = r["begin"]; dk = (b.year, b.month, b.day)
        if kname not in r["vars"]:
            issues.append(f"{tag} missing {kname}")
            return {"accept": False, "missing_field": kname}
        K = np.atleast_1d(r["vars"][kname])[:L.NLEV]
        O = np.atleast_1d(r["vars"]["O_SCALAR"])[:L.NLEV]
        if mode == "efc":
            if dk not in fkey:
                miss += 1
                continue
            efcrow = efc[fkey[dk]][:L.NLEV]
            exp = ksec_v * efcrow * depth * O
            nz_efc += int((efcrow == 0).sum())
        else:
            T = np.atleast_1d(r["vars"]["T_SCALAR"])[:L.NLEV]
            W = np.atleast_1d(r["vars"]["W_SCALAR"])[:L.NLEV]
            exp = ksec_v * T * W * depth * O
            efcrow = None
        a = np.abs(K - exp)
        res.append(float(a.max())); nchk += 1
        mag = max(mag, float(np.abs(K).max()))
        nz_o += int((O == 0).sum())
        nz_depth += int((depth == 0).sum())
        j = int(np.argmax(a))
        if a[j] > worst[0]:
            worst = (float(a[j]), (b.year, b.month, b.day, b.hour), j)
        if mode == "efc":
            dn = ksec_v * depth * O
            sf = dn > 1e-25
            if sf.any():
                eff.append(float(np.abs(K[sf] / dn[sf] - efcrow[sf]).max()))
    res = np.array(res) if res else np.array([np.inf])
    eff = np.array(eff) if eff else np.array([0.0])
    tol = max(REL_TOL * mag, ABS_FLOOR)
    ok = (nchk > 0 and miss == 0 and float(res.max()) <= tol
          and (mode != "efc" or float(eff.max()) <= EFF_MULT_TOL))
    return {
        "mode": mode, "field": kname, "n_layer_hours": nchk * L.NLEV,
        "missing_forcing_dates": miss,
        "max_abs_resid_s^-1": float(res.max()), "tolerance_s^-1": float(tol),
        "max_eff_mult_resid": float(eff.max()) if mode == "efc" else None,
        "max_rate_mag": mag, "n_zero_efc": nz_efc, "n_zero_oscalar": nz_o,
        "n_zero_depth": nz_depth,
        "worst": {"abs": worst[0], "date_hour": worst[1], "layer": worst[2]},
        "accept": bool(ok),
    }


def rate_checks(rundir, case, issues, tag, efc_on):
    want = ["K_LITR1", "K_LITR2", "K_LITR3", "K_SOIL3",
            "T_SCALAR", "W_SCALAR", "O_SCALAR"]
    obj = L.load_stream(str(rundir), case, "h1", want, issues, tag)
    if obj is None:
        return {"accept": False}
    phys, _, _ = L.physical_records(obj, start_ymd=START)
    fkey, efc = L.load_forcing(str(EFC))
    zsoi = np.asarray(obj["zsoi"][:L.NLEV], float)
    depth = L.depth_factor(zsoi)
    vfy = L.verify_hist_lib_k_params(str(PARAM))
    if not vfy["ok"]:
        issues.append(f"{tag} parameter-file mismatch {vfy['mismatch']}")
    elm = parse_elm_in(rundir)
    dtime = L.DT
    if elm.get("dtime"):
        dtime = float(elm["dtime"].split()[0].strip().strip("dD"))
    if abs(dtime - L.DT) > 1e-6:
        issues.append(f"{tag} dtime={dtime} != library DT={L.DT}")
    fold = elm.get("decomp_depth_efolding")
    if fold:
        fold = float(fold.split()[0].strip().strip("dD"))
        if abs(fold - L.DECOMP_DEPTH_EFOLDING) > 1e-12:
            issues.append(f"{tag} decomp_depth_efolding={fold} != {L.DECOMP_DEPTH_EFOLDING}")
    kl3 = L.ksec(vfy["params"]["k_l3"], dtime)
    ks3 = L.ksec(vfy["params"]["k_s3"], dtime)
    kl1 = L.ksec(vfy["params"]["k_l1"], dtime)
    kl2 = L.ksec(vfy["params"]["k_l2"], dtime)
    mode_l3 = "efc" if efc_on else "native"
    mode_s3 = "efc" if efc_on else "native"
    out = {
        "params_verified": vfy,
        "dtime_s": dtime,
        "ksec": {"l1": float(kl1), "l2": float(kl2), "l3": float(kl3), "s3": float(ks3)},
        "K_LITR3": reconstruct_rate(phys, fkey, efc, depth, kl3, "K_LITR3",
                                    mode_l3, issues, tag),
        "K_SOIL3": reconstruct_rate(phys, fkey, efc, depth, ks3, "K_SOIL3",
                                    mode_s3, issues, tag),
        "K_LITR1_native": reconstruct_rate(phys, fkey, efc, depth, kl1, "K_LITR1",
                                           "native", issues, tag),
        "K_LITR2_native": reconstruct_rate(phys, fkey, efc, depth, kl2, "K_LITR2",
                                           "native", issues, tag),
    }
    if efc_on:
        # Unchanged pools keep native formulas; residual is feedback, not
        # an implementation failure, so do not fail acceptance on K_LITR1/2.
        out["accept"] = (out["K_LITR3"]["accept"] and out["K_SOIL3"]["accept"]
                         and vfy["ok"])
    else:
        out["accept"] = all(out[k]["accept"] for k in
                            ("K_LITR3", "K_SOIL3", "K_LITR1_native", "K_LITR2_native")
                            ) and vfy["ok"]
    if not out["accept"]:
        issues.append(f"{tag} rate reconstruction failed")
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stage", choices=["off", "on", "all"], default="all")
    p.add_argument("--out", default=str(CAMP / "log/06b2_l3s3_validation_summary.json"))
    a = p.parse_args()
    issues = []
    ident = {
        "finidat_sha256": sha256(FIN) if FIN.is_file() else None,
        "efc_file_sha256": sha256(EFC) if EFC.is_file() else None,
        "finidat_ok": FIN.is_file() and sha256(FIN) == FIN_SHA,
        "efc_ok": EFC.is_file() and sha256(EFC) == EFC_SHA,
        "exe_new": exe_identity(EXE_NEW),
        "exe_l3only": exe_identity(EXE_L3ONLY),
    }
    if not ident["finidat_ok"]:
        issues.append("finidat hash mismatch")
    if not ident["efc_ok"]:
        issues.append("EFC forcing hash mismatch")
    if ident["exe_new"].get("exists") and ident["exe_new"].get("is_l3only_exe"):
        issues.append("new executable SHA matches accepted LITR3-only binary")

    out = {"phase": "06B2", "stage": a.stage, "identities": ident}

    if a.stage in ("off", "all"):
        off_nml = nml_body(OFF_NEW / "efc_lignin.nml")
        off_issues = []
        cov_off = coverage_hours(OFF_NEW, OFF_CASE, off_issues, "OFF06B2", H1_COMMON)
        if cov_off.get("expected_physical_hours") != EXPECTED_HOURS:
            off_issues.append(f"OFF expected hours {cov_off.get('expected_physical_hours')}")
        if not cov_off.get("complete"):
            off_issues.append("OFF hourly coverage incomplete")
        off_vs = pair_compare(OFF_NEW, OFF_CASE, OFF_REF, OFF_REF_CASE, off_issues)
        fmt_off = format_check(OFF_NEW, OFF_CASE, off_issues, "OFF06B2")
        log_off = logging_check(OFF_NEW, off_issues, "OFF06B2")
        term_off = grep_logs(OFF_NEW, "SUCCESSFUL TERMINATION")
        if not term_off:
            off_issues.append("OFF missing SUCCESSFUL TERMINATION")
        off_rates = rate_checks(OFF_NEW, OFF_CASE, off_issues, "OFF06B2", efc_on=False)
        if not ("use_efc_lignin = .false." in off_nml and "efc_lignin_file" not in off_nml):
            off_issues.append("OFF sidecar is not explicit OFF without a forcing path")
        issues.extend(off_issues)
        out.update({
            "coverage_off": cov_off,
            "off_vs_06b_off": {
                "verdict": off_vs["verdict"],
                "aggregate": off_vs["aggregate"],
                "h0_phys": off_vs["h0"].get("n_shared_phys"),
                "h1_phys": off_vs["h1"].get("n_shared_phys"),
                "restarts": {d: {k: r.get(k) for k in
                                 ("status", "physical_max_abs_diff",
                                  "physical_n_nonzero", "physical_mask_mismatch")}
                             for d, r in off_vs["restarts"].items()},
            },
            "format_off": fmt_off,
            "logging_off": log_off,
            "off_termination": term_off[:1],
            "off_sidecar": off_nml,
            "off_elm_in": parse_elm_in(OFF_NEW),
            "off_rate_reconstruction": off_rates,
        })

    if a.stage in ("on", "all"):
        on_nml = nml_body(ON_NEW / "efc_lignin.nml")
        on_issues = []
        want_on = H1_COMMON + ["K_SOIL3", "SOIL3_HR", "LITR3C_TO_SOIL3C",
                               "SOIL2C_TO_SOIL3C", "SOIL3C_TO_SOIL4C"]
        cov_on = coverage_hours(ON_NEW, ON_CASE, on_issues, "ON06B2", want_on)
        if cov_on.get("expected_physical_hours") != EXPECTED_HOURS:
            on_issues.append(f"ON expected hours {cov_on.get('expected_physical_hours')}")
        if not cov_on.get("complete"):
            on_issues.append("ON hourly coverage incomplete")
        fmt_on = format_check(ON_NEW, ON_CASE, on_issues, "ON06B2")
        log_on = logging_check(ON_NEW, on_issues, "ON06B2")
        term_on = grep_logs(ON_NEW, "SUCCESSFUL TERMINATION")
        if not term_on:
            on_issues.append("ON missing SUCCESSFUL TERMINATION")
        if not ("use_efc_lignin  = .true." in on_nml or "use_efc_lignin = .true." in on_nml):
            on_issues.append("ON sidecar is not explicit ON")
        if str(EFC) not in on_nml:
            on_issues.append("ON sidecar missing frozen forcing path")
        on_rates = rate_checks(ON_NEW, ON_CASE, on_issues, "ON06B2", efc_on=True)
        issues.extend(on_issues)
        out.update({
            "coverage_on": cov_on,
            "format_on": fmt_on,
            "logging_on": log_on,
            "on_termination": term_on[:1],
            "on_sidecar": on_nml,
            "on_elm_in": parse_elm_in(ON_NEW),
            "on_rate_reconstruction": on_rates,
        })

    unique = []
    for x in issues:
        if x not in unique:
            unique.append(x)
    off_pass = out.get("off_vs_06b_off", {}).get("verdict") == "PASS"
    off_rate_ok = out.get("off_rate_reconstruction", {}).get("accept", a.stage == "on")
    on_rate_ok = out.get("on_rate_reconstruction", {}).get("accept", a.stage == "off")
    if a.stage == "off":
        verdict = "PASS" if off_pass and off_rate_ok and not unique else "FAIL"
    elif a.stage == "on":
        verdict = "PASS" if on_rate_ok and not unique else "FAIL"
    else:
        verdict = "PASS" if off_pass and off_rate_ok and on_rate_ok and not unique else "FAIL"
    out["verdict"] = verdict
    out["issues"] = unique
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2, default=str))
    print("VERDICT:", verdict)
    if "off_vs_06b_off" in out:
        print("OFF vs 06B OFF:", out["off_vs_06b_off"]["verdict"],
              out["off_vs_06b_off"]["aggregate"])
    if "on_rate_reconstruction" in out:
        rr = out["on_rate_reconstruction"]
        print("ON K_LITR3", rr.get("K_LITR3"))
        print("ON K_SOIL3", rr.get("K_SOIL3"))
    print("issues:", unique)
    print("->", a.out)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
