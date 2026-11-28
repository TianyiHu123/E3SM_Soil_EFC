#!/usr/bin/env python
"""Reusable site-preparation tests for the EFC exporter/validator.

Exercises the ACTUAL production exporter (export_efc_lignin_forcing.py) and
validator (validate_efc_lignin_forcing.py):

  1. ABBY regression: re-export the accepted ABBY source to a TEMP destination
     and compare scientific arrays to the accepted product; run the validator
     with the ABBY fixture-specific extrema assertion.
  2. Reusable second site: build a clearly-labeled SYNTHETIC "JERC" source with
     DIFFERENT years and identity, prepare it through CLI inputs (no source
     edits), and confirm the output metadata is JERC (not ABBY) and the dates
     come from the synthetic data. This synthetic fixture is NOT real JERC data.

Usage: efc_site_prep_test.py [--abby-source PATH] [--python EXE]
Exit 0 only if all checks pass.
"""
from __future__ import annotations
import argparse, os, subprocess, sys, tempfile
import numpy as np
from netCDF4 import Dataset

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "scripts"))
EXPORTER = os.path.join(SCRIPTS, "export_efc_lignin_forcing.py")
VALIDATOR = os.path.join(SCRIPTS, "validate_efc_lignin_forcing.py")
ACCEPTED = os.path.normpath(os.path.join(
    HERE, "..", "..", "efc-prediction", "ABBY_ctrlvertsoc_efc_lignin_optA.nc"))
DEFAULT_ABBY_SRC = ("/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/"
                    "operational/attempt3/scalar_comparison/"
                    "ABBY_ctrlvertsoc_lignin_vs_scalars.nc")

MON = [31,28,31,30,31,30,31,31,30,31,30,31]
FAILS = []


def check(name, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")
    if not cond:
        FAILS.append(name)


def make_synthetic_jerc(path, py, year0=2015, ndays=3*365, nlev=8):
    """Write a SYNTHETIC source labeled JERC (NOT real observations), different
    years and layer count than ABBY, with the source variable/attrs the exporter
    reads. soil_layer coordinate strictly increasing; no Feb 29 (no-leap dates)."""
    # no-leap source time: 'days since year0-01-01', proleptic_gregorian-free by
    # constructing dates directly (the exporter decodes with the file's calendar).
    scale = ndays * nlev
    vals = np.empty((ndays, nlev))
    for t in range(ndays):
        for j in range(nlev):
            vals[t, j] = ((t) + j/100.0) / scale
    depths = np.array([1.0, 4.0, 9.0, 16.0, 26.0, 40.0, 60.0, 90.0])[:nlev]
    with Dataset(path, "w", format="NETCDF4") as ds:
        ds.createDimension("time", ndays)
        ds.createDimension("soil_layer", nlev)
        t = ds.createVariable("time", "i4", ("time",))
        t[:] = np.arange(ndays)
        t.units = f"days since {year0}-01-01 00:00:00"
        t.calendar = "noleap"
        sl = ds.createVariable("soil_layer", "i4", ("soil_layer",))
        sl[:] = np.arange(1, nlev + 1)
        v = ds.createVariable("lignin_mean_minmax", "f8", ("time", "soil_layer"))
        v[:] = vals
        d = ds.createVariable("soil_node_depth_cm", "f8", ("soil_layer",))
        d[:] = depths
        d.units = "cm"
        # synthetic identity markers (clearly NOT ABBY, clearly synthetic)
        ds.case_name = "JERC_synthetic_ctrlvertsoc"
        ds.site = "JERC"
        ds.normalization = "Option A, per-layer min-max"
        ds.normalization_period = f"{year0}-{year0+2} (SYNTHETIC)"
        ds.description = "SYNTHETIC second-site fixture for reusability tests; NOT real JERC data."
    return year0, ndays, nlev


def run(py, script, *args):
    return subprocess.run([py, script, *args], capture_output=True, text=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--abby-source", default=DEFAULT_ABBY_SRC)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args(argv)
    py = args.python
    work = tempfile.mkdtemp(prefix="efc_siteprep_")

    # ---- 1. ABBY regression (if source present) ----
    if os.path.isfile(args.abby_source):
        abby_out = os.path.join(work, "abby_regen.nc")
        # ABBY source header has no normalization_period: supply it explicitly.
        r = run(py, EXPORTER, "--source", args.abby_source, "--dest", abby_out,
                "--site", "ABBY", "--normalization-period", "2019-2024")
        check("abby_export_rc0", r.returncode == 0, r.stderr.strip()[:200])
        if r.returncode == 0 and os.path.isfile(ACCEPTED):
            with Dataset(abby_out) as a, Dataset(ACCEPTED) as b:
                va = np.asarray(a.variables["efc_lignin_scalar"][:], float)
                vb = np.asarray(b.variables["efc_lignin_scalar"][:], float)
                ta = np.asarray(a.variables["time"][:]); tb = np.asarray(b.variables["time"][:])
                check("abby_scalar_matches_accepted", np.array_equal(va, vb),
                      f"shape {va.shape}")
                check("abby_time_matches_accepted", np.array_equal(ta, tb))
                check("abby_site_label", getattr(a, "site", None) == "ABBY")
                check("abby_period_recorded", getattr(a, "normalization_period", None) == "2019-2024",
                      getattr(a, "normalization_period", None))
            rv = run(py, VALIDATOR, "--source", args.abby_source, "--output", abby_out,
                     "--python", py, "--expect-each-layer-01",
                     "--export-arg=--site", "--export-arg=ABBY",
                     "--export-arg=--normalization-period", "--export-arg=2019-2024")
            check("abby_validator_pass", rv.returncode == 0, rv.stdout.strip().splitlines()[-1] if rv.stdout else "")
    else:
        print(f"[SKIP] ABBY regression (source not found: {args.abby_source})")

    # ---- 2. Reusable synthetic JERC second site ----
    jerc_src = os.path.join(work, "jerc_synth_source.nc")
    y0, ndays, nlev = make_synthetic_jerc(jerc_src, py)
    jerc_out = os.path.join(work, "jerc_forcing.nc")
    # prepare purely through inputs (metadata supplies site/control_case); no edits
    r = run(py, EXPORTER, "--source", jerc_src, "--dest", jerc_out)
    check("jerc_export_rc0", r.returncode == 0, r.stderr.strip()[:200])
    if r.returncode == 0:
        with Dataset(jerc_out) as d:
            site = getattr(d, "site", None)
            cc = getattr(d, "control_case", None)
            nt = d.dimensions["time"].size
            nl = d.dimensions["levdcmp"].size
            tvar = d.variables["time"]
            check("jerc_site_is_jerc_not_abby", site == "JERC" and "ABBY" not in str(cc),
                  f"site={site}, control_case={cc}")
            check("jerc_dims_from_source", nt == ndays and nl == nlev, f"nt={nt}, nlev={nl}")
            check("jerc_year_from_source", f"{y0}" in tvar.units, tvar.units)
            check("jerc_layers_1_to_N",
                  np.array_equal(np.asarray(d.variables["levdcmp"][:]), np.arange(1, nl+1)))
        # validator should pass WITHOUT the ABBY fixture extrema assertion
        rv = run(py, VALIDATOR, "--source", jerc_src, "--output", jerc_out, "--python", py)
        check("jerc_validator_pass_general", rv.returncode == 0,
              rv.stdout.strip().splitlines()[-1] if rv.stdout else rv.stderr.strip()[:200])

    # ---- 3. Exporter layer-coordinate rejects (B3) ----
    # reversed layer coordinate stored as UNSIGNED integer (subtraction wrap trap)
    rev = os.path.join(work, "rev_src.nc")
    with Dataset(rev, "w", format="NETCDF4") as ds:
        ds.createDimension("time", 10); ds.createDimension("soil_layer", 4)
        t = ds.createVariable("time", "i4", ("time",)); t[:] = np.arange(10)
        t.units = "days since 2019-01-01 00:00:00"; t.calendar = "noleap"
        sl = ds.createVariable("soil_layer", "u4", ("soil_layer",)); sl[:] = np.array([4,3,2,1], dtype="u4")
        v = ds.createVariable("lignin_mean_minmax", "f8", ("time","soil_layer")); v[:] = 0.5
        d = ds.createVariable("soil_node_depth_cm", "f8", ("soil_layer",)); d[:] = [1,2,3,4]; d.units="cm"
        ds.site="X"; ds.case_name="X_ctrl"; ds.normalization_period="2019"
    r = run(py, EXPORTER, "--source", rev, "--dest", os.path.join(work,"rev_out.nc"))
    check("reject_reversed_unsigned_layer", r.returncode != 0 and "not strictly" in (r.stdout+r.stderr),
          (r.stdout+r.stderr).strip().splitlines()[-1] if (r.stdout+r.stderr) else "")

    # depth coordinate attached to the WRONG (time) dimension, equal length to time
    wd = os.path.join(work, "wrongdim_src.nc")
    with Dataset(wd, "w", format="NETCDF4") as ds:
        ds.createDimension("time", 4); ds.createDimension("soil_layer", 4)
        t = ds.createVariable("time", "i4", ("time",)); t[:] = np.arange(4)
        t.units = "days since 2019-01-01 00:00:00"; t.calendar = "noleap"
        sl = ds.createVariable("soil_layer", "i4", ("soil_layer",)); sl[:] = np.arange(1,5)
        v = ds.createVariable("lignin_mean_minmax", "f8", ("time","soil_layer")); v[:] = 0.5
        d = ds.createVariable("soil_node_depth_cm", "f8", ("time",)); d[:] = [1,2,3,4]; d.units="cm"  # wrong dim
        ds.site="X"; ds.case_name="X_ctrl"; ds.normalization_period="2019"
    r = run(py, EXPORTER, "--source", wd, "--dest", os.path.join(work,"wd_out.nc"))
    check("reject_depth_wrong_dim", r.returncode != 0 and "not on the scalar" in (r.stdout+r.stderr),
          (r.stdout+r.stderr).strip().splitlines()[-1] if (r.stdout+r.stderr) else "")

    # ---- 4. normalization period required when absent ----
    noper = os.path.join(work, "noper_src.nc")
    with Dataset(noper, "w", format="NETCDF4") as ds:
        ds.createDimension("time", 4); ds.createDimension("soil_layer", 4)
        t = ds.createVariable("time", "i4", ("time",)); t[:] = np.arange(4)
        t.units = "days since 2019-01-01 00:00:00"; t.calendar = "noleap"
        sl = ds.createVariable("soil_layer", "i4", ("soil_layer",)); sl[:] = np.arange(1,5)
        v = ds.createVariable("lignin_mean_minmax", "f8", ("time","soil_layer")); v[:] = 0.5
        d = ds.createVariable("soil_node_depth_cm", "f8", ("soil_layer",)); d[:] = [1,2,3,4]; d.units="cm"
        ds.site="X"; ds.case_name="X_ctrl"   # no normalization_period
    r = run(py, EXPORTER, "--source", noper, "--dest", os.path.join(work,"np_out.nc"))
    check("reject_missing_period", r.returncode != 0 and "normalization_period" in (r.stdout+r.stderr),
          (r.stdout+r.stderr).strip().splitlines()[-1] if (r.stdout+r.stderr) else "")

    # ---- 5. General time-encoding validity (equivalent encodings) ----
    # Build a tiny canonical product, then re-encode its time axis with
    # equivalent origins/offsets (same daily instants) and validate --general-only.
    import cftime
    def make_forcing(path, offsets, units, scalar=None, ndays=3, nlev=4):
        with Dataset(path, "w", format="NETCDF4") as ds:
            ds.createDimension("time", ndays); ds.createDimension("levdcmp", nlev)
            t = ds.createVariable("time", "f8", ("time",)); t[:] = offsets
            t.units = units; t.calendar = "noleap"
            lv = ds.createVariable("levdcmp", "i4", ("levdcmp",)); lv[:] = np.arange(1, nlev+1)
            vals = scalar if scalar is not None else np.full((ndays,nlev), 0.5)
            v = ds.createVariable("efc_lignin_scalar", "f8", ("time","levdcmp")); v[:] = vals; v.units="1"
            # also expose the source-schema variable so the full validator pipeline
            # (which compares output efc_lignin_scalar to source lignin_mean_minmax)
            # is satisfied; identical values.
            vs = ds.createVariable("lignin_mean_minmax", "f8", ("time","levdcmp")); vs[:] = vals
            d = ds.createVariable("soil_node_depth_cm", "f8", ("levdcmp",)); d[:] = np.arange(1,nlev+1); d.units="cm"
            ds.site="X"; ds.control_case="X_ctrl"; ds.efc_normalization="Option A"
            ds.normalization_period="2019"; ds.source_file="synthetic"
            ds.source_sha256="0"; ds.created="synthetic"; ds.export_script="synthetic"
            ds.scientific_caveat="synthetic"; ds.calendar="noleap"
            ds.n_active_decomp_layers=np.int32(nlev)
    # canonical "source" = 3 days from 2019-01-01 as [0,1,2]
    canon = os.path.join(work, "canon.nc")
    make_forcing(canon, np.arange(3, dtype="f8"), "days since 2019-01-01 00:00:00")
    # equivalent + whole-day positive offset: [1,2,3] @ 2018-12-31 -> same instants
    eqp = os.path.join(work, "eq_pos.nc")
    make_forcing(eqp, np.arange(1,4, dtype="f8"), "days since 2018-12-31 00:00:00")
    # equivalent negative offset: [-1,0,1] @ 2019-01-02 -> same instants
    eqn = os.path.join(work, "eq_neg.nc")
    make_forcing(eqn, np.arange(-1,2, dtype="f8"), "days since 2019-01-02 00:00:00")
    # genuinely SHIFTED axis (different instants): [0,1,2] @ 2018-06-01
    shifted = os.path.join(work, "shifted.nc")
    make_forcing(shifted, np.arange(3, dtype="f8"), "days since 2018-06-01 00:00:00")
    # noon origin (not midnight): must fail general validity
    noon = os.path.join(work, "noon.nc")
    make_forcing(noon, np.arange(3, dtype="f8"), "days since 2019-01-01 12:00:00")
    # daily gap: offsets [0,1,3] -> not contiguous
    gap = os.path.join(work, "gap.nc")
    make_forcing(gap, np.array([0,1,3], dtype="f8"), "days since 2019-01-01 00:00:00")
    # Feb-28-ending file (no Mar 1 required): 2 days from 2019-02-27
    feb = os.path.join(work, "feb28.nc")
    make_forcing(feb, np.arange(2, dtype="f8"), "days since 2019-02-27 00:00:00", ndays=2)

    def gval(out):  # general-only validation against the canonical source instants
        return run(py, VALIDATOR, "--source", canon, "--output", out,
                   "--python", py, "--general-only")
    check("general_equiv_positive_offset", gval(eqp).returncode == 0, "[1,2,3]@2018-12-31")
    check("general_equiv_negative_offset", gval(eqn).returncode == 0, "[-1,0,1]@2019-01-02")
    check("general_reject_shifted_axis", gval(shifted).returncode != 0, "[0,1,2]@2018-06-01 != source")
    check("general_reject_noon_origin", gval(noon).returncode != 0, "noon origin")
    check("general_reject_daily_gap",
          run(py, VALIDATOR, "--source", gap, "--output", gap, "--python", py, "--general-only").returncode != 0,
          "offsets [0,1,3]")
    check("general_feb28_endpoint_ok",
          run(py, VALIDATOR, "--source", feb, "--output", feb, "--python", py, "--general-only").returncode == 0,
          "Feb28-ending needs no Mar1")

    # cleanup
    for f in os.listdir(work):
        os.unlink(os.path.join(work, f))
    os.rmdir(work)

    print("=" * 60)
    if FAILS:
        print("SITE-PREP TESTS FAILED:", FAILS)
        return 1
    print("ALL SITE-PREP TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
