#!/usr/bin/env python3
"""Independent validation of the ELM-compatible EFC-lignin forcing.

Phase 02 validator. This intentionally re-opens BOTH the original source
NetCDF and the converted output NetCDF from scratch and checks their
equivalence, rather than trusting any assertion made by the exporter.

Tests implemented (see Phase 02 kickoff):
  A  Dimensions and layer correspondence
  B  Calendar conversion (incl. both leap-year boundaries + date-tuple match)
  C  Numerical equivalence (elementwise, max-abs-diff, mismatch count, stats)
  D  Normalization integrity (finite, in [0,1], per-layer min/max)
  E  Metadata and compatibility (netCDF4 + xarray reopen, CF decode, checksum)
  F  Repeatability (re-export to a temp file and compare arrays/coords/metadata)

Exit code is 0 only if every test passes.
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
N_LAYERS = 10
N_TIME = 2190
TIME_UNITS = "days since 2019-01-01 00:00:00"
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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
def test_A_dimensions(out_path, src_depths):
    with Dataset(out_path, "r") as ds:
        dims = ds.variables[OUT_VAR].dimensions
        ntime = ds.dimensions["time"].size
        nlev = ds.dimensions["levdcmp"].size
        levdcmp = np.asarray(ds.variables["levdcmp"][:])
        depths = np.asarray(ds.variables["soil_node_depth_cm"][:], dtype=np.float64)
        extra_decomp_dims = [
            d for d in ds.dimensions
            if d not in ("time", "levdcmp")
        ]

    ok_time = ntime == N_TIME
    ok_nlev = nlev == N_LAYERS
    ok_order = dims == ("time", "levdcmp")
    ok_index = np.array_equal(levdcmp, np.arange(1, N_LAYERS + 1))
    ok_depth = np.array_equal(depths, src_depths)
    ok_noextra = len(extra_decomp_dims) == 0
    passed = all([ok_time, ok_nlev, ok_order, ok_index, ok_depth, ok_noextra])
    record(
        "A", "Dimensions & layer correspondence",
        "time=2190, levdcmp=10, dims=(time,levdcmp), levdcmp=1..10, "
        "depths==source, no extra dims",
        f"time={ntime}, levdcmp={nlev}, dims={dims}, "
        f"levdcmp_match={ok_index}, depth_match={ok_depth}, "
        f"extra_dims={extra_decomp_dims}",
        passed,
    )
    return passed


def test_B_calendar(out_path, src_path, src_time_units, src_calendar):
    with Dataset(out_path, "r") as ds:
        tvar = ds.variables["time"]
        cal = getattr(tvar, "calendar", None)
        units = getattr(tvar, "units", None)
        raw = np.asarray(tvar[:])
    with Dataset(src_path, "r") as ds:
        src_raw = np.asarray(ds.variables["time"][:])

    out_ymd = ymd_tuples(raw, units, cal)
    src_ymd = ymd_tuples(src_raw, src_time_units, src_calendar)

    ok_cal = cal == CALENDAR
    ok_units = units == TIME_UNITS
    ok_offsets = np.array_equal(raw, np.arange(N_TIME))
    ok_step = bool(np.all(np.diff(raw) == 1))
    ok_first = out_ymd[0] == (2019, 1, 1)
    ok_last = out_ymd[-1] == (2024, 12, 31)
    per_year_ok = all(
        sum(1 for (yy, _m, _d) in out_ymd if yy == y) == 365
        for y in range(2019, 2025)
    )
    # Full date-tuple identity source vs output
    ok_tuples = out_ymd == src_ymd

    # Leap-year boundaries: 02-28 immediately followed by 03-01 in output.
    def adjacent(y):
        try:
            i = out_ymd.index((y, 2, 28))
        except ValueError:
            return False
        return i + 1 < len(out_ymd) and out_ymd[i + 1] == (y, 3, 1)

    ok_2020 = adjacent(2020)
    ok_2024 = adjacent(2024)
    # Ordinary boundary 2019-12-31 -> 2020-01-01
    try:
        j = out_ymd.index((2019, 12, 31))
        ok_ordinary = out_ymd[j + 1] == (2020, 1, 1)
    except (ValueError, IndexError):
        ok_ordinary = False

    passed = all([
        ok_cal, ok_units, ok_offsets, ok_step, ok_first, ok_last,
        per_year_ok, ok_tuples, ok_2020, ok_2024, ok_ordinary,
    ])
    record(
        "B", "Calendar conversion",
        "calendar=noleap, units correct, offsets 0..2189 step 1, "
        "first=2019-01-01, last=2024-12-31, 365/yr, all 2190 date tuples "
        "match source, 2020/2024 02-28->03-01 adjacent, 2019-12-31->2020-01-01",
        f"calendar={cal}, units_ok={ok_units}, offsets_ok={ok_offsets}, "
        f"step1={ok_step}, first={out_ymd[0]}, last={out_ymd[-1]}, "
        f"365_per_year={per_year_ok}, date_tuples_match={ok_tuples}, "
        f"leap2020_adj={ok_2020}, leap2024_adj={ok_2024}, "
        f"ordinary_adj={ok_ordinary}",
        passed,
    )
    return passed


def test_C_equivalence(out_path, src_path):
    with Dataset(src_path, "r") as ds:
        src = np.asarray(ds.variables[SOURCE_VAR][:], dtype=np.float64)
    with Dataset(out_path, "r") as ds:
        out = np.asarray(ds.variables[OUT_VAR][:], dtype=np.float64)

    ok_shape = src.shape == out.shape == (N_TIME, N_LAYERS)
    if ok_shape:
        diff = np.abs(out - src)
        max_abs = float(diff.max())
        n_mismatch = int((out != src).sum())
        n_bad = int((~np.isfinite(out)).sum())
        total = out.size
        per_layer_min = out.min(axis=0)
        per_layer_max = out.max(axis=0)
        per_layer_mean = out.mean(axis=0)
    else:
        max_abs = float("nan")
        n_mismatch = -1
        n_bad = -1
        total = -1
        per_layer_min = per_layer_max = per_layer_mean = np.array([])

    passed = ok_shape and max_abs == 0.0 and n_mismatch == 0 and n_bad == 0
    record(
        "C", "Numerical equivalence (elementwise)",
        "shapes equal (2190,10), max_abs_diff=0, mismatches=0, non-finite=0",
        f"shape_ok={ok_shape}, total={total}, max_abs_diff={max_abs}, "
        f"mismatches={n_mismatch}, non_finite={n_bad}",
        passed,
    )
    print("        per-layer min :", np.array2string(per_layer_min, precision=6))
    print("        per-layer max :", np.array2string(per_layer_max, precision=6))
    print("        per-layer mean:", np.array2string(per_layer_mean, precision=6))
    return passed


def test_D_normalization(out_path):
    with Dataset(out_path, "r") as ds:
        out = np.asarray(ds.variables[OUT_VAR][:], dtype=np.float64)
    finite = bool(np.all(np.isfinite(out)))
    in_range = bool(out.min() >= 0.0 and out.max() <= 1.0)
    per_min = out.min(axis=0)
    per_max = out.max(axis=0)
    each_layer_0 = bool(np.allclose(per_min, 0.0, atol=0.0))
    each_layer_1 = bool(np.allclose(per_max, 1.0, atol=0.0))
    passed = finite and in_range and each_layer_0 and each_layer_1
    record(
        "D", "Normalization integrity",
        "all finite, all in [0,1], each layer min==0 and max==1 (ABBY source)",
        f"finite={finite}, in_[0,1]={in_range}, "
        f"each_layer_min0={each_layer_0}, each_layer_max1={each_layer_1}",
        passed,
    )
    return passed


def test_E_metadata(out_path, src_path):
    # netCDF4 reopen
    nc_ok = True
    nc_detail = {}
    try:
        with Dataset(out_path, "r") as ds:
            nc_detail["units"] = ds.variables[OUT_VAR].units
            nc_detail["time_cal"] = ds.variables["time"].calendar
            recorded_sha = getattr(ds, "source_sha256", None)
            nc_detail["has_provenance"] = all(
                hasattr(ds, a) for a in
                ("source_file", "source_sha256", "efc_normalization",
                 "created", "export_script", "scientific_caveat")
            )
    except Exception as exc:  # noqa: BLE001
        nc_ok = False
        nc_detail["error"] = repr(exc)
        recorded_sha = None

    # xarray reopen + CF decode
    xr_ok = True
    xr_detail = {}
    try:
        import xarray as xr
        with xr.open_dataset(out_path, decode_times=True) as dx:
            tvals = dx["time"].values
            xr_detail["time_dtype"] = str(getattr(tvals, "dtype", type(tvals)))
            first = tvals[0]
            last = tvals[-1]
            # cftime noleap objects expose year/month/day
            xr_detail["first"] = (first.year, first.month, first.day)
            xr_detail["last"] = (last.year, last.month, last.day)
            xr_detail["cf_first_ok"] = xr_detail["first"] == (2019, 1, 1)
            xr_detail["cf_last_ok"] = xr_detail["last"] == (2024, 12, 31)
            xr_detail["var_present"] = OUT_VAR in dx.variables
            xr_detail["units"] = dx[OUT_VAR].attrs.get("units")
    except Exception as exc:  # noqa: BLE001
        xr_ok = False
        xr_detail["error"] = repr(exc)

    actual_sha = sha256_of_file(src_path)
    sha_ok = recorded_sha == actual_sha

    cf_ok = xr_ok and xr_detail.get("cf_first_ok") and xr_detail.get("cf_last_ok")
    passed = (
        nc_ok and xr_ok and cf_ok and sha_ok
        and nc_detail.get("units") == "1"
        and nc_detail.get("time_cal") == CALENDAR
        and nc_detail.get("has_provenance", False)
        and xr_detail.get("var_present", False)
    )
    record(
        "E", "Metadata & compatibility",
        "netCDF4+xarray reopen OK, CF decode first/last correct, units='1', "
        "calendar=noleap, provenance present, recorded source_sha256==actual",
        f"netCDF4_ok={nc_ok}, xarray_ok={xr_ok}, cf_decode_ok={cf_ok}, "
        f"units={nc_detail.get('units')}, time_cal={nc_detail.get('time_cal')}, "
        f"provenance={nc_detail.get('has_provenance')}, "
        f"sha_match={sha_ok}, xr_first={xr_detail.get('first')}, "
        f"xr_last={xr_detail.get('last')}",
        passed,
    )
    return passed


def test_F_repeatability(out_path, src_path, exporter):
    """Re-export to a temp file and compare arrays/coords/metadata."""
    tmp = tempfile.NamedTemporaryFile(
        prefix="efc_lignin_repeat_", suffix=".nc", delete=False
    )
    tmp_path = tmp.name
    tmp.close()
    os.unlink(tmp_path)  # exporter creates it fresh

    created_temp = False
    try:
        cmd = [
            sys.executable, exporter,
            "--source", src_path, "--dest", tmp_path,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            record("F", "Repeatability",
                   "second export succeeds and matches",
                   f"re-export failed rc={proc.returncode}: {proc.stderr.strip()}",
                   False)
            return False
        created_temp = os.path.exists(tmp_path)

        with Dataset(out_path, "r") as a, Dataset(tmp_path, "r") as b:
            va = np.asarray(a.variables[OUT_VAR][:], dtype=np.float64)
            vb = np.asarray(b.variables[OUT_VAR][:], dtype=np.float64)
            ta = np.asarray(a.variables["time"][:])
            tb = np.asarray(b.variables["time"][:])
            da = np.asarray(a.variables["soil_node_depth_cm"][:], dtype=np.float64)
            db = np.asarray(b.variables["soil_node_depth_cm"][:], dtype=np.float64)
            la = np.asarray(a.variables["levdcmp"][:])
            lb = np.asarray(b.variables["levdcmp"][:])
            # metadata that must be stable across runs (exclude 'created')
            meta_keys = ("source_sha256", "efc_normalization", "calendar",
                         "n_active_decomp_layers")
            ma = {k: getattr(a, k, None) for k in meta_keys}
            mb = {k: getattr(b, k, None) for k in meta_keys}

        ok_vals = np.array_equal(va, vb)
        ok_time = np.array_equal(ta, tb)
        ok_depth = np.array_equal(da, db)
        ok_lev = np.array_equal(la, lb)
        ok_meta = ma == mb
        passed = all([ok_vals, ok_time, ok_depth, ok_lev, ok_meta])
        record(
            "F", "Repeatability",
            "identical scalar values, time, depths, levdcmp, stable metadata",
            f"values={ok_vals}, time={ok_time}, depths={ok_depth}, "
            f"levdcmp={ok_lev}, metadata={ok_meta}",
            passed,
        )
        return passed
    finally:
        # Remove ONLY our temp file.
        if created_temp and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Validate EFC-lignin ELM forcing.")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--exporter", default=os.path.join(here, "export_efc_lignin_forcing.py"))
    args = p.parse_args(argv)

    src_path = os.path.abspath(args.source)
    out_path = os.path.abspath(args.output)

    with Dataset(src_path, "r") as ds:
        src_depths = np.asarray(ds.variables[DEPTH_VAR][:], dtype=np.float64)
        stv = ds.variables["time"]
        src_time_units = getattr(stv, "units")
        src_calendar = getattr(stv, "calendar", "standard")

    print("=" * 72)
    print("EFC-lignin forcing validation")
    print(f"  source: {src_path}")
    print(f"  output: {out_path}")
    print("=" * 72)

    test_A_dimensions(out_path, src_depths)
    test_B_calendar(out_path, src_path, src_time_units, src_calendar)
    test_C_equivalence(out_path, src_path)
    test_D_normalization(out_path)
    test_E_metadata(out_path, src_path)
    test_F_repeatability(out_path, src_path, args.exporter)

    print("=" * 72)
    all_pass = all(r[4] for r in RESULTS)
    for tid, name, _exp, _act, ok in RESULTS:
        print(f"  {tid}  {'PASS' if ok else 'FAIL'}  {name}")
    print("=" * 72)
    print("OVERALL:", "PASS" if all_pass else "FAIL")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
