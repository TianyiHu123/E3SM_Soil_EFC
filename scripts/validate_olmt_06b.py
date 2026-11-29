#!/usr/bin/env python3
"""Phase 06B: compare OLMT-generated ABBY historical OFF/ON against accepted
Phase 04C OFF and Phase 05 ON. Reuses scripts/compare_efc_off_04c.py helpers
and scripts/efc_hist_lib.py coverage. Target: exact agreement of aligned
scientific arrays (case/path/container metadata may differ).
"""
from __future__ import annotations
import glob, hashlib, json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMP = HERE.parent
sys.path.insert(0, str(HERE))
import compare_efc_off_04c as C  # noqa: E402
import efc_hist_lib as L  # noqa: E402

OFF_NEW = CAMP / "ABBY/efc_off_06b/ABBY_efc_off_06b_I20TRCNPRDCTCBC/run"
ON_NEW = CAMP / "ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run"
OFF_REF = CAMP / "ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run"
ON_REF = CAMP / "ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC/run"
OFF_CASE = "ABBY_efc_off_06b_I20TRCNPRDCTCBC"
ON_CASE = "ABBY_efc_on_06b_I20TRCNPRDCTCBC"
OFF_REF_CASE = "ABBY_efc_off_04c_I20TRCNPRDCTCBC"
ON_REF_CASE = "ABBY_efc_on_historical_05_I20TRCNPRDCTCBC"
EXE = CAMP / "build/efc_compile_followup/bld/e3sm.exe"
FIN = CAMP / ("ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run/"
              "ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc")
EFC = CAMP / "efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
EXE_SHA = "0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d"
FIN_SHA = "07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f"
EFC_SHA = "650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18"
START = (2019, 1, 1)
STOP = (2025, 1, 1)
EXPECTED_HOURS = 52560
REST_DATES = ["2020-01-01", "2021-01-01", "2022-01-01",
              "2023-01-01", "2024-01-01", "2025-01-01"]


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
    rec = {"h0": [], "h1": [], "calendar": None, "hist_nhtfrq": None}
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
        if stream == "h0":
            rec["h0_vars"] = [v for v in ("TOTSOMC", "TOTLITC", "LITR3C", "HR") if v in d.variables]
        if stream == "h1":
            rec["h1_dims"] = {k: len(v) for k, v in d.dimensions.items()}
            rec["h1_units_sample"] = {}
            for v in ("K_LITR3", "TSOI", "H2OSOI"):
                if v in d.variables:
                    rec["h1_units_sample"][v] = getattr(d.variables[v], "units", None)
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
        issues.append(f"{tag} unexpected nonempty e3sm_log.txt (compact policy uses e3sm_error.txt)")
    if not rec["component_logs"]:
        issues.append(f"{tag} missing component logs")
    return rec


def coverage_hours(rundir, case, issues, tag):
    want = list(C.HIST_VARS)
    obj = L.load_stream(str(rundir), case, "h1", want, issues, tag)
    if obj is None:
        return {"complete": False}
    phys, init, init_end = L.physical_records(obj, start_ymd=START)
    cov = L.coverage_check(phys, START, STOP, issues, tag)
    cov["n_init"] = len(init)
    cov["init_end"] = list(init_end)
    return cov


def pair_compare(new_run, new_case, ref_run, ref_case, issues, rest_dates):
    new = (str(new_run), new_case)
    ref = (str(ref_run), ref_case)
    out = {
        "h0": C.compare_stream("h0", new, ref, issues),
        "h1": C.compare_stream("h1", new, ref, issues),
        "restarts": {},
    }
    for date in rest_dates:
        rnew = Path(new_run) / f"{new_case}.elm.r.{date}-00000.nc"
        rref = Path(ref_run) / f"{ref_case}.elm.r.{date}-00000.nc"
        if not rref.is_file():
            # Phase 04C OFF retained only the 2025 restart. Skip missing
            # reference pairs rather than treating extra new annual restarts
            # as a scientific mismatch.
            out["restarts"][date] = {
                "status": "ref_absent",
                "new_present": rnew.is_file(),
            }
            continue
        out["restarts"][date] = C.restart_compare(
            str(new_run), str(ref_run), new_case, ref_case, date, issues)
    summary = {"issues": issues, "h0": out["h0"], "h1": out["h1"],
               "restart_2025": out["restarts"].get("2025-01-01", {})}
    # verdict() uses restart_2025; annual restarts reported separately
    v, agg = C.verdict(summary)
    out["verdict"] = v
    out["aggregate"] = agg
    return out


def main():
    issues = []
    ident = {
        "exe_sha256": sha256(EXE),
        "finidat_sha256": sha256(FIN),
        "efc_file_sha256": sha256(EFC),
        "exe_ok": sha256(EXE) == EXE_SHA,
        "finidat_ok": sha256(FIN) == FIN_SHA,
        "efc_ok": sha256(EFC) == EFC_SHA,
    }
    if not ident["exe_ok"]:
        issues.append("executable hash mismatch")
    if not ident["finidat_ok"]:
        issues.append("finidat hash mismatch")
    if not ident["efc_ok"]:
        issues.append("EFC forcing hash mismatch")

    off_nml = nml_body(OFF_NEW / "efc_lignin.nml")
    on_nml = nml_body(ON_NEW / "efc_lignin.nml")
    efc_nml = {
        "off": off_nml,
        "on": on_nml,
        "off_disabled": "use_efc_lignin = .false." in off_nml and "efc_lignin_file" not in off_nml,
        "on_enabled": "use_efc_lignin  = .true." in on_nml and str(EFC) in on_nml,
    }
    if not efc_nml["off_disabled"]:
        issues.append("OFF sidecar is not explicit OFF without a forcing path")
    if not efc_nml["on_enabled"]:
        issues.append("ON sidecar is not explicit ON with the frozen forcing path")

    cov_off = coverage_hours(OFF_NEW, OFF_CASE, issues, "OFF06B")
    cov_on = coverage_hours(ON_NEW, ON_CASE, issues, "ON06B")
    for tag, cov in (("OFF", cov_off), ("ON", cov_on)):
        if cov.get("expected_physical_hours") != EXPECTED_HOURS:
            issues.append(f"{tag} expected hours {cov.get('expected_physical_hours')} != {EXPECTED_HOURS}")
        if not cov.get("complete"):
            issues.append(f"{tag} hourly coverage incomplete")

    off_issues = []
    on_issues = []
    off_vs_04c = pair_compare(OFF_NEW, OFF_CASE, OFF_REF, OFF_REF_CASE, off_issues, REST_DATES)
    on_vs_05 = pair_compare(ON_NEW, ON_CASE, ON_REF, ON_REF_CASE, on_issues, REST_DATES)
    issues.extend(off_issues)
    issues.extend(on_issues)

    off_logs = grep_logs(OFF_NEW, "EFC lignin forcing DISABLED")
    on_logs = grep_logs(ON_NEW, "EFC lignin forcing ENABLED")
    # Compact launch discards executable stdout; the Fortran write(*,*) banner
    # may be absent. Sidecar identity plus exact scientific agreement is the
    # activation evidence in that case.
    activation_note = (
        "EFC banners from write(*,*) go to discarded stdout under compact logging; "
        "activation is confirmed by sidecar + exact history/restart agreement."
    )

    fmt_off = format_check(OFF_NEW, OFF_CASE, issues, "OFF06B")
    fmt_on = format_check(ON_NEW, ON_CASE, issues, "ON06B")
    log_off = logging_check(OFF_NEW, issues, "OFF06B")
    log_on = logging_check(ON_NEW, issues, "ON06B")

    term_off = grep_logs(OFF_NEW, "SUCCESSFUL TERMINATION")
    term_on = grep_logs(ON_NEW, "SUCCESSFUL TERMINATION")
    if not term_off:
        issues.append("OFF missing SUCCESSFUL TERMINATION")
    if not term_on:
        issues.append("ON missing SUCCESSFUL TERMINATION")

    unique_issues = []
    for x in issues:
        if x not in unique_issues:
            unique_issues.append(x)

    off_pass = off_vs_04c["verdict"] == "PASS"
    on_pass = on_vs_05["verdict"] == "PASS"
    verdict = "PASS" if off_pass and on_pass and not unique_issues else "FAIL"
    out = {
        "phase": "06B",
        "verdict": verdict,
        "identities": ident,
        "efc_namelists": efc_nml,
        "coverage_off": cov_off,
        "coverage_on": cov_on,
        "off_vs_04c": {
            "verdict": off_vs_04c["verdict"],
            "aggregate": off_vs_04c["aggregate"],
            "h0_phys": off_vs_04c["h0"].get("n_shared_phys"),
            "h1_phys": off_vs_04c["h1"].get("n_shared_phys"),
            "restarts": {d: {k: r.get(k) for k in
                             ("status", "physical_max_abs_diff", "physical_n_nonzero",
                              "physical_mask_mismatch")}
                         for d, r in off_vs_04c["restarts"].items()},
        },
        "on_vs_05": {
            "verdict": on_vs_05["verdict"],
            "aggregate": on_vs_05["aggregate"],
            "h0_phys": on_vs_05["h0"].get("n_shared_phys"),
            "h1_phys": on_vs_05["h1"].get("n_shared_phys"),
            "restarts": {d: {k: r.get(k) for k in
                             ("status", "physical_max_abs_diff", "physical_n_nonzero",
                              "physical_mask_mismatch")}
                         for d, r in on_vs_05["restarts"].items()},
        },
        "activation": {"off_disabled_hits": off_logs[:3], "on_enabled_hits": on_logs[:3],
                       "off_termination": term_off[:1], "on_termination": term_on[:1]},
        "format_off": fmt_off,
        "format_on": fmt_on,
        "logging_off": log_off,
        "logging_on": log_on,
        "issues": unique_issues,
    }
    dest = CAMP / "log/06b_comparison_summary.json"
    dest.write_text(json.dumps(out, indent=2, default=str))
    print("OFF vs 04C:", off_vs_04c["verdict"], off_vs_04c["aggregate"])
    print("ON  vs 05 :", on_vs_05["verdict"], on_vs_05["aggregate"])
    print("coverage OFF", cov_off)
    print("coverage ON ", cov_on)
    print("issues:", unique_issues)
    print("VERDICT:", verdict)
    print("->", dest)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
