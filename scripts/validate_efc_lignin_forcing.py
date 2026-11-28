#!/usr/bin/env python3
"""Independent validation of an ELM-compatible EFC-lignin forcing (reusable).

Re-opens BOTH the source and the converted output NetCDF from scratch and checks
their equivalence, rather than trusting the exporter.

Dimensions, record count, and coverage are DERIVED FROM THE FILES, not fixed to
ABBY. General validation checks finiteness, [0,1] range, exact value
preservation, the no-leap canonical time axis, and provenance. It does NOT
require that every layer span [0,1] or that a layer vary over records (an
already-normalized constant layer is acceptable). Per-layer statistics are
reported. Known-complete-product extrema (e.g. ABBY full period) may be asserted
as an OPTIONAL fixture-specific regression via --expect-each-layer-01.

Exit code is 0 only if every (non-skipped) test passes.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

import numpy as np
import cftime
from netCDF4 import Dataset

SOURCE_VAR = "lignin_mean_minmax"
OUT_VAR = "efc_lignin_scalar"
DEPTH_VAR = "soil_node_depth_cm"
CALENDAR = "noleap"

RESULTS = []  # (test_id, name, expected, actual, passed)


def record(test_id, name, expected, actual, passed):
    RESULTS.append((test_id, name, expected, actual, bool(passed)))
    flag = "PASS" if passed else "FAIL"
    print(f"[{flag}] {test_id} {name}")
    print(f"        expected: {expected}")
    print(f"        actual  : {actual}")


def sha256_of_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def ymd_tuples(raw, units, calendar):
    dates = cftime.num2date(np.asarray(raw), units=units, calendar=calendar)
    return [(d.year, d.month, d.day) for d in dates]


def test_A_dimensions(out_path, src_depths, nlayer):
    with Dataset(out_path, "r") as ds:
        dims = ds.variables[OUT_VAR].dimensions
        ntime = ds.dimensions["time"].size
        nlev = ds.dimensions["levdcmp"].size
        levdcmp = np.asarray(ds.variables["levdcmp"][:])
        depths = np.asarray(ds.variables["soil_node_depth_cm"][:], dtype=np.float64)
        extra = [d for d in ds.dimensions if d not in ("time", "levdcmp")]

    ok_nlev = nlev == nlayer
    ok_order = dims == ("time", "levdcmp")
    ok_index = np.array_equal(levdcmp, np.arange(1, nlayer + 1))
    ok_depth = np.array_equal(depths, src_depths)
    ok_noextra = len(extra) == 0
    passed = all([ok_nlev, ok_order, ok_index, ok_depth, ok_noextra, ntime >= 1])
    record("A", "Dimensions & layer correspondence",
           f"levdcmp={nlayer}, dims=(time,levdcmp), levdcmp=1..{nlayer}, "
           "depths==source, no extra dims, ntime>=1",
           f"time={ntime}, levdcmp={nlev}, dims={dims}, "
           f"levdcmp_match={ok_index}, depth_match={ok_depth}, extra_dims={extra}",
           passed)
    return passed


def _full_dates(raw, units, cal):
    # decoded cftime datetimes (include time-of-day), and the (y,m,d,H,M,S) tuples
    import cftime
    dts = cftime.num2date(np.asarray(raw), units=units, calendar=cal)
    full = [(d.year, d.month, d.day, d.hour, d.minute, d.second) for d in dts]
    return dts, full


def test_B_calendar(out_path, src_path, src_time_units, src_calendar):
    # GENERAL time-encoding validity: evaluate DECODED instants, NOT raw offsets.
    # A semantically-equivalent encoding (different origin or first offset, e.g.
    # [0,1]@2019-01-01, [1,2]@2018-12-31, [-1,0]@2019-01-02) must PASS here. The
    # canonical 0..N-1 / units form is checked separately (test_G, exporter output).
    with Dataset(out_path, "r") as ds:
        tvar = ds.variables["time"]
        cal = getattr(tvar, "calendar", None)
        units = getattr(tvar, "units", None)
        raw = np.asarray(tvar[:])
        ntime = raw.size
    with Dataset(src_path, "r") as ds:
        src_raw = np.asarray(ds.variables["time"][:])

    _, out_full = _full_dates(raw, units, cal)
    _, src_full = _full_dates(src_raw, src_time_units, src_calendar)
    out_ymd = [(y, m, d) for (y, m, d, _h, _mi, _s) in out_full]

    ok_cal = cal in (CALENDAR, "365_day")
    # midnight-aligned decoded timestamps
    ok_midnight = all((h, mi, s) == (0, 0, 0) for (_y, _m, _d, h, mi, s) in out_full)
    # supported encoding: raw offsets must be WHOLE days (reader contract). A
    # fractional raw offset is not a supported reader-compatible encoding even if
    # some decode to midnight. (Equivalent WHOLE-day positive/negative offsets and
    # supported alternative midnight origins remain accepted.)
    rawf = np.asarray(raw, float)
    ok_whole = bool(np.all(np.abs(rawf - np.rint(rawf)) <= 1.0e-6))
    # strictly increasing + unique + contiguous by DECODED day (ordinal), so any
    # origin/offset encoding of the same daily series is accepted.
    import cftime
    dts = cftime.num2date(raw, units=units, calendar=cal)
    ords = [d.toordinal() if hasattr(d, "toordinal") else
            (d.year*365 + (d.month-1)*31 + d.day) for d in dts]
    ok_contig = all(ords[i+1] - ords[i] == 1 for i in range(len(ords)-1)) if ntime > 1 else True
    # decoded instants (date AND time-of-day) agree with the source records
    ok_instants = out_full == src_full
    no_feb29 = not any(m == 2 and d == 29 for (_y, m, d) in out_ymd)
    # no-leap Feb28->Mar1 ONLY when Mar1 is within coverage (file ending Feb28 OK)
    def adjacent(y):
        try:
            i = out_ymd.index((y, 2, 28))
        except ValueError:
            return True
        if i + 1 >= len(out_ymd):
            return True
        return out_ymd[i + 1] == (y, 3, 1)
    ok_bound = all(adjacent(yy) for yy in {y for (y, _m, _d) in out_ymd})

    passed = all([ok_cal, ok_midnight, ok_whole, ok_contig, ok_instants, no_feb29, ok_bound])
    record("B", "General time-encoding validity (decoded instants)",
           "no-leap calendar, midnight-aligned, strictly-increasing/unique/"
           "contiguous by decoded day, instants match source, no Feb 29, "
           "Feb28->Mar1 only within coverage (equivalent origins/offsets accepted)",
           f"calendar={cal}, midnight={ok_midnight}, contiguous_days={ok_contig}, "
           f"instants_match={ok_instants}, no_feb29={no_feb29}, "
           f"first={out_ymd[0]}, last={out_ymd[-1]}, boundaries_ok={ok_bound}",
           passed)
    return passed


def test_C_equivalence(out_path, src_path, ntime, nlayer):
    with Dataset(src_path, "r") as ds:
        src = np.asarray(ds.variables[SOURCE_VAR][:], dtype=np.float64)
    with Dataset(out_path, "r") as ds:
        out = np.asarray(ds.variables[OUT_VAR][:], dtype=np.float64)

    ok_shape = src.shape == out.shape == (ntime, nlayer)
    if ok_shape:
        max_abs = float(np.abs(out - src).max())
        n_mismatch = int((out != src).sum())
        n_bad = int((~np.isfinite(out)).sum())
        per_layer_min = out.min(axis=0)
        per_layer_max = out.max(axis=0)
        per_layer_mean = out.mean(axis=0)
    else:
        max_abs, n_mismatch, n_bad = float("nan"), -1, -1
        per_layer_min = per_layer_max = per_layer_mean = np.array([])

    passed = ok_shape and max_abs == 0.0 and n_mismatch == 0 and n_bad == 0
    record("C", "Numerical equivalence (exact preservation)",
           f"shapes equal ({ntime},{nlayer}), max_abs_diff=0, mismatches=0, non-finite=0",
           f"shape_ok={ok_shape}, max_abs_diff={max_abs}, mismatches={n_mismatch}, "
           f"non_finite={n_bad}",
           passed)
    print("        per-layer min :", np.array2string(per_layer_min, precision=6))
    print("        per-layer max :", np.array2string(per_layer_max, precision=6))
    print("        per-layer mean:", np.array2string(per_layer_mean, precision=6))
    return passed


def test_D_normalization(out_path, expect_each_layer_01):
    with Dataset(out_path, "r") as ds:
        out = np.asarray(ds.variables[OUT_VAR][:], dtype=np.float64)
    finite = bool(np.all(np.isfinite(out)))
    in_range = bool(out.min() >= 0.0 and out.max() <= 1.0)
    per_min = out.min(axis=0)
    per_max = out.max(axis=0)
    # General requirement: finite + in [0,1] ONLY. Per-layer 0/1 extrema and
    # non-constant variation are NOT required (plan v0.5 §2.3).
    passed = finite and in_range
    extra = ""
    if expect_each_layer_01:
        each0 = bool(np.allclose(per_min, 0.0, atol=0.0))
        each1 = bool(np.allclose(per_max, 1.0, atol=0.0))
        passed = passed and each0 and each1
        extra = f", each_layer_min0={each0}, each_layer_max1={each1} (fixture-specific)"
    record("D", "Normalization integrity",
           "all finite and in [0,1]" + (
               " AND each layer min==0,max==1 (fixture assertion)"
               if expect_each_layer_01 else
               " (no per-layer 0/1 extrema required)"),
           f"finite={finite}, in_[0,1]={in_range}{extra}",
           passed)
    print("        per-layer min :", np.array2string(per_min, precision=6))
    print("        per-layer max :", np.array2string(per_max, precision=6))
    return passed


def test_E_metadata(out_path, src_path, general_only=False):
    nc_ok, nc_detail, recorded_sha = True, {}, None
    try:
        with Dataset(out_path, "r") as ds:
            nc_detail["units"] = ds.variables[OUT_VAR].units
            nc_detail["time_cal"] = ds.variables["time"].calendar
            recorded_sha = getattr(ds, "source_sha256", None)
            nc_detail["has_provenance"] = all(
                hasattr(ds, a) for a in
                ("source_file", "source_sha256", "efc_normalization",
                 "created", "export_script", "scientific_caveat", "site",
                 "control_case", "normalization_period")
            )
            nc_detail["site"] = getattr(ds, "site", None)
            nc_detail["control_case"] = getattr(ds, "control_case", None)
    except Exception as exc:  # noqa: BLE001
        nc_ok = False
        nc_detail["error"] = repr(exc)

    xr_ok, xr_detail = True, {}
    try:
        import xarray as xr
        with xr.open_dataset(out_path, decode_times=True) as dx:
            tvals = dx["time"].values
            first, last = tvals[0], tvals[-1]
            xr_detail["first"] = (first.year, first.month, first.day)
            xr_detail["last"] = (last.year, last.month, last.day)
            xr_detail["var_present"] = OUT_VAR in dx.variables
    except Exception as exc:  # noqa: BLE001
        xr_ok = False
        xr_detail["error"] = repr(exc)

    sha_ok = recorded_sha == sha256_of_file(src_path)
    # Provenance attributes (source_file/sha/normalization/period/site/control_case/
    # created/script/caveat) stay REQUIRED in general validation. The source_sha256
    # EQUALITY to this --source is only meaningful when --source is the exporter's
    # actual source; under --general-only (a re-encoded equivalent TIME axis) the
    # provided --source is a different valid encoding, so the sha-equality is N/A.
    sha_required = (not general_only)
    passed = (nc_ok and xr_ok and (sha_ok or not sha_required)
              and nc_detail.get("units") == "1"
              and nc_detail.get("time_cal") == CALENDAR
              and nc_detail.get("has_provenance", False)
              and xr_detail.get("var_present", False))
    record("E", "Metadata & compatibility",
           "netCDF4+xarray reopen OK, units='1', calendar=noleap, provenance "
           "(incl. site/control_case) present, recorded source_sha256==actual",
           f"netCDF4_ok={nc_ok}, xarray_ok={xr_ok}, units={nc_detail.get('units')}, "
           f"time_cal={nc_detail.get('time_cal')}, provenance={nc_detail.get('has_provenance')}, "
           f"site={nc_detail.get('site')}, control_case={nc_detail.get('control_case')}, "
           f"sha_match={sha_ok}, xr_first={xr_detail.get('first')}, xr_last={xr_detail.get('last')}",
           passed)
    return passed


def test_F_repeatability(out_path, src_path, exporter, python_exe, export_args):
    tmp = tempfile.NamedTemporaryFile(prefix="efc_lignin_repeat_", suffix=".nc", delete=False)
    tmp_path = tmp.name
    tmp.close()
    os.unlink(tmp_path)
    created_temp = False
    try:
        cmd = [python_exe, exporter, "--source", src_path, "--dest", tmp_path] + list(export_args)
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            record("F", "Repeatability",
                   "second export succeeds and matches",
                   f"re-export failed rc={proc.returncode}: {proc.stderr.strip()}", False)
            return False
        created_temp = os.path.exists(tmp_path)
        with Dataset(out_path, "r") as a, Dataset(tmp_path, "r") as b:
            va = np.asarray(a.variables[OUT_VAR][:], dtype=np.float64)
            vb = np.asarray(b.variables[OUT_VAR][:], dtype=np.float64)
            ta = np.asarray(a.variables["time"][:]); tb = np.asarray(b.variables["time"][:])
            da = np.asarray(a.variables["soil_node_depth_cm"][:], dtype=np.float64)
            db = np.asarray(b.variables["soil_node_depth_cm"][:], dtype=np.float64)
            la = np.asarray(a.variables["levdcmp"][:]); lb = np.asarray(b.variables["levdcmp"][:])
            ua = getattr(a.variables["time"], "units", None); ub = getattr(b.variables["time"], "units", None)
            ca = getattr(a.variables["time"], "calendar", None); cb = getattr(b.variables["time"], "calendar", None)
            meta_keys = ("source_sha256", "efc_normalization", "normalization_period",
                         "calendar", "n_active_decomp_layers", "site", "control_case")
            ma = {k: getattr(a, k, None) for k in meta_keys}
            mb = {k: getattr(b, k, None) for k in meta_keys}
        ok_units = (ua == ub) and (ca == cb)
        passed = all([np.array_equal(va, vb), np.array_equal(ta, tb),
                      np.array_equal(da, db), np.array_equal(la, lb), ma == mb, ok_units])
        record("F", "Repeatability",
               "identical scalar values, time (raw+units+calendar), depths, "
               "levdcmp, stable metadata (incl. normalization_period)",
               f"values={np.array_equal(va, vb)}, time={np.array_equal(ta, tb)}, "
               f"time_units={ok_units}, depths={np.array_equal(da, db)}, "
               f"levdcmp={np.array_equal(la, lb)}, metadata={ma == mb}", passed)
        return passed
    finally:
        if created_temp and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def test_G_canonical(out_path):
    # CANONICAL exporter-output form (distinct from general validity): the
    # exporter emits contiguous zero-based raw offsets 0..N-1 with units
    # 'days since <first date> 00:00:00'. This is asserted ONLY for the
    # exporter's own output, not for arbitrary equivalent encodings.
    with Dataset(out_path, "r") as ds:
        tvar = ds.variables["time"]
        raw = np.asarray(tvar[:]); ntime = raw.size
        units = getattr(tvar, "units", "")
        cal = getattr(tvar, "calendar", None)
    ok_zero = np.array_equal(raw, np.arange(ntime))
    ok_step = bool(np.all(np.diff(raw) == 1)) if ntime > 1 else True
    ok_units = units.startswith("days since ") and units.endswith("00:00:00")
    ok_cal = cal == CALENDAR
    passed = ok_zero and ok_step and ok_units and ok_cal
    record("G", "Canonical exporter output form",
           "raw offsets 0..N-1 step 1, units 'days since <first date> 00:00:00', "
           "calendar=noleap (exporter-reproducibility, not general validity)",
           f"zero_based={ok_zero}, step1={ok_step}, units='{units}', calendar={cal}",
           passed)
    return passed


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Validate an EFC-lignin ELM forcing (reusable).")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--exporter", default=os.path.join(here, "export_efc_lignin_forcing.py"))
    p.add_argument("--python", default=sys.executable,
                   help="python executable for the repeatability re-export "
                        "(default: current interpreter / active environment)")
    p.add_argument("--expect-each-layer-01", action="store_true",
                   help="fixture-specific: assert each layer min==0 and max==1 "
                        "(known-complete products such as the ABBY full period)")
    p.add_argument("--export-arg", action="append", default=[],
                   help="extra argument to pass through to the exporter during "
                        "the repeatability re-export (repeatable)")
    p.add_argument("--general-only", action="store_true",
                   help="validate GENERAL time-encoding validity only (accept "
                        "equivalent origins/offsets); skip canonical-form (G) and "
                        "exporter repeatability (F), which apply to canonical "
                        "exporter output")
    args = p.parse_args(argv)

    src_path = os.path.abspath(args.source)
    out_path = os.path.abspath(args.output)

    with Dataset(src_path, "r") as ds:
        src_depths = np.asarray(ds.variables[DEPTH_VAR][:], dtype=np.float64)
        stv = ds.variables["time"]
        src_time_units = getattr(stv, "units")
        src_calendar = getattr(stv, "calendar", "standard")
    with Dataset(out_path, "r") as ds:
        ntime = ds.dimensions["time"].size
        nlayer = ds.dimensions["levdcmp"].size

    print("=" * 72)
    print("EFC-lignin forcing validation")
    print(f"  source: {src_path}")
    print(f"  output: {out_path}")
    print(f"  derived: ntime={ntime}, nlayer={nlayer}")
    print("=" * 72)

    test_A_dimensions(out_path, src_depths, nlayer)
    test_B_calendar(out_path, src_path, src_time_units, src_calendar)   # GENERAL validity
    test_C_equivalence(out_path, src_path, ntime, nlayer)
    test_D_normalization(out_path, args.expect_each_layer_01)
    test_E_metadata(out_path, src_path, general_only=args.general_only)  # provenance (sha N/A under general-only)
    if not args.general_only:
        test_G_canonical(out_path)                                     # canonical form
        test_F_repeatability(out_path, src_path, args.exporter, args.python, args.export_arg)
    else:
        print("[SKIP] G/F canonical+repeatability (general-only: equivalent encoding accepted; "
              "provenance attributes still checked, source-sha equality N/A)")

    print("=" * 72)
    all_pass = all(r[4] for r in RESULTS)
    for tid, name, _e, _a, ok in RESULTS:
        print(f"  {tid}  {'PASS' if ok else 'FAIL'}  {name}")
    print("=" * 72)
    print("OVERALL:", "PASS" if all_pass else "FAIL")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
