#!/usr/bin/env python3
"""Export an ELM-compatible EFC-lignin forcing NetCDF.

Phase 02 of the EFC-lignin / ELM integration campaign.

This converter reads the existing EFC "scalar comparison" NetCDF produced by
``efc-model-refactor`` and writes a new, ELM-ready forcing file that exposes

    efc_lignin_scalar(time, levdcmp)

on ELM's 365-day ``noleap`` calendar.

What it does:
  * Copies the source ``lignin_mean_minmax`` values **exactly** (no re-normalization,
    no interpolation, no clipping). Both source and output are float64.
  * Rebuilds the time coordinate as contiguous no-leap day offsets 0..N-1
    (``days since 2019-01-01``, ``calendar=noleap``). The source already omits
    Feb 29 in leap years, so the record ordering is preserved 1:1 and only the
    numerical coordinate is regenerated.
  * Carries the 10 active decomposition layers and their soil node depths.
  * Records provenance (source path + SHA256, normalization method, revision,
    creation timestamp) and a scientific caveat.

What it deliberately does NOT do:
  * It does not retrain / re-infer / recompute EFC, and does not recompute the
    Option A normalization.
  * It refuses to overwrite an existing destination unless ``--overwrite`` is
    given, and even then it stops if the destination equals the source.
  * It fails loudly (non-zero exit) on any malformed / invalid input rather than
    silently repairing it.

ELM layer-count note (verified Phase 01/02): with ``use_vertsoilc=.true.`` the
ABBY control has ``nlevsoi=10 -> nlevdecomp=10`` and ``nlevgrnd=15 ->
nlevdecomp_full=15``. Active decomposition iterates ``1:nlevdecomp`` (=10), so
the forcing contains exactly 10 layers. No values are produced for layers 11-15.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import os
import sys

import numpy as np
import cftime
from netCDF4 import Dataset

SCRIPT_NAME = "export_efc_lignin_forcing.py"
SCRIPT_VERSION = "1.0.0"

# Expected characteristics of the ABBY source (used only for validation, not to
# fabricate or repair data).
SOURCE_VAR = "lignin_mean_minmax"
DEPTH_VAR = "soil_node_depth_cm"
N_ACTIVE_LAYERS = 10            # ELM nlevdecomp for ABBY_ctrlvertsoc (use_vertsoilc)
TIME_UNITS = "days since 2019-01-01 00:00:00"
CALENDAR = "noleap"
EXPECTED_FIRST = (2019, 1, 1)
EXPECTED_LAST = (2024, 12, 31)
NORMALIZATION = "Option A, per-layer min-max"
CAVEAT = (
    "Option A uses per-layer minimum and maximum EFC abundances from the "
    "complete 2019-2024 historical period. It is intended for a retrospective "
    "structural sensitivity test and is NOT a physically calibrated "
    "decomposition-rate multiplier. Each layer is scaled to [0,1], which sets "
    "the layer minimum to 0, removes absolute across-layer abundance "
    "differences, and uses full-period hindsight."
)


def sha256_of_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def fail(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    raise SystemExit(f"ERROR [{SCRIPT_NAME}]: {msg}")


def read_and_validate_source(src_path: str):
    """Open the source, validate it, and return the arrays needed downstream."""
    if not os.path.isfile(src_path):
        fail(f"source file does not exist: {src_path}")

    with Dataset(src_path, "r") as ds:
        # --- variable presence -------------------------------------------------
        if SOURCE_VAR not in ds.variables:
            fail(f"source is missing variable '{SOURCE_VAR}'")
        if DEPTH_VAR not in ds.variables:
            fail(f"source is missing variable '{DEPTH_VAR}'")
        if "time" not in ds.variables:
            fail("source is missing 'time' coordinate variable")

        var = ds.variables[SOURCE_VAR]
        dims = var.dimensions
        if len(dims) != 2:
            fail(f"'{SOURCE_VAR}' must be 2-D (time, layer); got dims {dims}")
        time_dim, layer_dim = dims  # source order is (time, soil_layer)

        ntime = ds.dimensions[time_dim].size
        nlayer = ds.dimensions[layer_dim].size

        if nlayer != N_ACTIVE_LAYERS:
            fail(
                f"source layer dimension '{layer_dim}' has size {nlayer}, "
                f"expected {N_ACTIVE_LAYERS} active decomposition layers"
            )

        # --- scalar values (exact copy, as float64) ---------------------------
        # Read raw values; do NOT let a _FillValue mask silently drop data.
        values = np.asarray(var[:], dtype=np.float64)
        if values.shape != (ntime, nlayer):
            fail(
                f"'{SOURCE_VAR}' shape {values.shape} does not match "
                f"(time={ntime}, layer={nlayer})"
            )

        # --- finiteness / range (fail, do not repair) -------------------------
        n_nonfinite = int((~np.isfinite(values)).sum())
        if n_nonfinite:
            fail(
                f"'{SOURCE_VAR}' contains {n_nonfinite} non-finite (NaN/Inf) "
                f"values; refusing to export invalid forcing"
            )
        vmin, vmax = float(values.min()), float(values.max())
        if vmin < 0.0 or vmax > 1.0:
            fail(
                f"'{SOURCE_VAR}' out of [0,1]: min={vmin!r}, max={vmax!r}; "
                f"refusing to clip or repair"
            )

        # --- degenerate-layer guard (min==max over the record) ----------------
        per_layer_min = values.min(axis=0)
        per_layer_max = values.max(axis=0)
        degenerate = np.where(per_layer_min == per_layer_max)[0]
        if degenerate.size:
            fail(
                "degenerate/constant layer(s) detected "
                f"(min==max) at 0-based index {degenerate.tolist()}; a valid "
                "per-layer min-max normalization cannot be constant"
            )

        # --- depths -----------------------------------------------------------
        depths = np.asarray(ds.variables[DEPTH_VAR][:], dtype=np.float64)
        if depths.shape != (nlayer,):
            fail(f"'{DEPTH_VAR}' shape {depths.shape} != ({nlayer},)")
        if not np.all(np.isfinite(depths)):
            fail(f"'{DEPTH_VAR}' contains non-finite values")

        # --- layer index coordinate, if present ------------------------------
        if layer_dim in ds.variables:
            src_layer = np.asarray(ds.variables[layer_dim][:])
        else:
            src_layer = None

        # --- source time: decode using the source's own calendar -------------
        tvar = ds.variables["time"]
        src_time_raw = np.asarray(tvar[:])
        src_units = getattr(tvar, "units", None)
        src_calendar = getattr(tvar, "calendar", "standard")
        if src_units is None:
            fail("source 'time' has no 'units' attribute")
        src_dates = cftime.num2date(
            src_time_raw, units=src_units, calendar=src_calendar
        )
        # Derive (y,m,d) tuples from the source records, in order.
        src_ymd = [(d.year, d.month, d.day) for d in src_dates]

        # Monotonic strictly-increasing check on raw offsets.
        if not np.all(np.diff(src_time_raw) > 0):
            fail("source 'time' offsets are not strictly increasing")

        # No Feb 29 anywhere in the source (it should already be excluded).
        feb29 = [ymd for ymd in src_ymd if ymd[1] == 2 and ymd[2] == 29]
        if feb29:
            fail(f"source unexpectedly contains Feb 29 records: {feb29[:5]}")

        if src_ymd[0] != EXPECTED_FIRST:
            fail(f"source first date {src_ymd[0]} != {EXPECTED_FIRST}")
        if src_ymd[-1] != EXPECTED_LAST:
            fail(f"source last date {src_ymd[-1]} != {EXPECTED_LAST}")

        src_meta = {
            "time_dim": time_dim,
            "layer_dim": layer_dim,
            "src_units": src_units,
            "src_calendar": src_calendar,
            "title": getattr(ds, "title", ""),
            "case_name": getattr(ds, "case_name", ""),
        }

    return values, depths, src_layer, src_ymd, src_meta


def build_noleap_time(src_ymd):
    """Build contiguous no-leap offsets 0..N-1 and verify date-tuple identity.

    The source already omits Feb 29, so record k maps to no-leap offset k. We
    reconstruct the no-leap dates from 0..N-1 and require that their (y,m,d)
    tuples equal the source (y,m,d) tuples exactly. This guards against any
    hidden record drop/duplication.
    """
    n = len(src_ymd)
    offsets = np.arange(n, dtype=np.int32)
    new_dates = cftime.num2date(offsets, units=TIME_UNITS, calendar=CALENDAR)
    new_ymd = [(d.year, d.month, d.day) for d in new_dates]

    mismatches = [
        (k, src_ymd[k], new_ymd[k]) for k in range(n) if src_ymd[k] != new_ymd[k]
    ]
    if mismatches:
        preview = mismatches[:5]
        fail(
            f"no-leap remap mismatch for {len(mismatches)} record(s); "
            f"first few (index, source_ymd, noleap_ymd): {preview}"
        )

    # Sanity: exactly 365 records per calendar year present in the data.
    years = sorted({y for (y, _m, _d) in new_ymd})
    for y in years:
        cnt = sum(1 for (yy, _m, _d) in new_ymd if yy == y)
        if cnt != 365:
            fail(f"year {y} has {cnt} records, expected 365 (no-leap)")

    return offsets, new_ymd


def write_output(dst_path, values, depths, offsets, src_path, src_sha256,
                 src_meta):
    ntime, nlayer = values.shape
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)

    created = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with Dataset(dst_path, "w", format="NETCDF4") as out:
        out.createDimension("time", ntime)
        out.createDimension("levdcmp", nlayer)

        # --- efc_lignin_scalar(time, levdcmp) float64 ------------------------
        scalar = out.createVariable(
            "efc_lignin_scalar", "f8", ("time", "levdcmp")
        )
        scalar[:] = values
        scalar.long_name = (
            "EFC-lignin relative-abundance decomposition multiplier "
            "(Option A, per-layer min-max normalized ensemble mean)"
        )
        scalar.units = "1"
        scalar.normalization = NORMALIZATION
        scalar.source_variable = SOURCE_VAR
        scalar.comment = (
            "Prescribed daily multiplier intended to replace t_scalar*w_scalar "
            "for the lignin litter pool (i_litr3) only; depth and oxygen "
            "modifiers are retained in ELM. Values copied exactly from source."
        )

        # --- time(time) ------------------------------------------------------
        tvar = out.createVariable("time", "i4", ("time",))
        tvar[:] = offsets
        tvar.units = TIME_UNITS
        tvar.calendar = CALENDAR
        tvar.long_name = "time"
        tvar.axis = "T"

        # --- levdcmp(levdcmp) integer 1..nlayer ------------------------------
        lvar = out.createVariable("levdcmp", "i4", ("levdcmp",))
        lvar[:] = np.arange(1, nlayer + 1, dtype=np.int32)
        lvar.long_name = (
            "ELM biogeochemically active decomposition layer index (1-based)"
        )
        lvar.comment = (
            "nlevdecomp = 10 active layers for ABBY_ctrlvertsoc "
            "(use_vertsoilc=.true., nlevsoi=10). Layers 11-15 "
            "(nlevdecomp_full=15) do not participate in decomposition and are "
            "intentionally absent."
        )

        # --- soil_node_depth_cm(levdcmp) -------------------------------------
        dvar = out.createVariable("soil_node_depth_cm", "f8", ("levdcmp",))
        dvar[:] = depths
        dvar.units = "cm"
        dvar.long_name = "soil node depth of each active decomposition layer"

        # --- global attributes (provenance) ----------------------------------
        out.title = "ELM-compatible EFC-lignin forcing (Option A), ABBY_ctrlvertsoc"
        out.site = "ABBY"
        out.control_case = "ABBY_ctrlvertsoc"
        out.source_file = os.path.abspath(src_path)
        out.source_sha256 = src_sha256
        out.source_variable = SOURCE_VAR
        out.source_time_units = src_meta["src_units"]
        out.source_time_calendar = src_meta["src_calendar"]
        out.efc_normalization = NORMALIZATION
        out.prediction_period = "2019-2024"
        out.calendar = CALENDAR
        out.n_active_decomp_layers = np.int32(nlayer)
        out.nlevdecomp = np.int32(10)
        out.nlevdecomp_full = np.int32(15)
        out.export_script = SCRIPT_NAME
        out.export_script_version = SCRIPT_VERSION
        out.created = created
        out.scientific_caveat = CAVEAT
        out.conventions_note = (
            "time regenerated as contiguous no-leap day offsets 0..N-1; "
            "source already excluded Feb 29 so records map 1:1."
        )


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Export an ELM-compatible EFC-lignin forcing NetCDF "
                    "(no-leap calendar) from the EFC scalar-comparison file."
    )
    p.add_argument("--source", required=True, help="source scalar-comparison NetCDF")
    p.add_argument("--dest", required=True, help="destination ELM forcing NetCDF")
    p.add_argument(
        "--overwrite", action="store_true",
        help="overwrite an existing destination (still refuses if dest==source)",
    )
    args = p.parse_args(argv)

    src_path = os.path.abspath(args.source)
    dst_path = os.path.abspath(args.dest)

    if src_path == dst_path:
        fail("destination must differ from source")

    if os.path.exists(dst_path) and not args.overwrite:
        fail(
            f"destination already exists: {dst_path}\n"
            f"       refusing to overwrite without --overwrite "
            f"(existing file preserved)"
        )

    src_sha256 = sha256_of_file(src_path)
    values, depths, src_layer, src_ymd, src_meta = read_and_validate_source(src_path)
    offsets, new_ymd = build_noleap_time(src_ymd)
    write_output(dst_path, values, depths, offsets, src_path, src_sha256, src_meta)

    # --- concise summary ------------------------------------------------------
    nt, nl = values.shape
    print("EFC-lignin forcing export complete")
    print(f"  source      : {src_path}")
    print(f"  source sha256: {src_sha256}")
    print(f"  dest        : {dst_path}")
    print(f"  dest sha256 : {sha256_of_file(dst_path)}")
    print(f"  records     : {nt} (time) x {nl} (levdcmp)")
    print(f"  first date  : {new_ymd[0][0]:04d}-{new_ymd[0][1]:02d}-{new_ymd[0][2]:02d}")
    print(f"  last date   : {new_ymd[-1][0]:04d}-{new_ymd[-1][1]:02d}-{new_ymd[-1][2]:02d}")
    print(f"  time offsets: {offsets[0]}..{offsets[-1]} (calendar={CALENDAR})")
    print(f"  value range : [{values.min():.6f}, {values.max():.6f}]")
    print(f"  normalization: {NORMALIZATION}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
