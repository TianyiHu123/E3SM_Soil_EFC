#!/usr/bin/env python3
"""Export an ELM-compatible EFC-lignin forcing NetCDF (reusable across sites).

Reads an EFC "scalar comparison" NetCDF produced by ``efc-model-refactor`` and
writes an ELM-ready forcing file exposing

    efc_lignin_scalar(time, levdcmp)

on ELM's 365-day ``noleap`` calendar.

Reusability (campaign plan v0.5 §2.3/§3): dates, record count, and active-layer
count are DERIVED FROM THE SOURCE DATA. Site identity, source control-case
identity, and normalization provenance come from source metadata or explicit
command-line inputs. No ABBY-specific constants or personal paths are baked in;
an explicitly named ABBY example is provided in the campaign docs/tests.

What it does:
  * Copies the source normalized-lignin values **exactly** (no re-normalization,
    interpolation, or clipping). Both source and output are float64.
  * Verifies source axis identity and layer ordering, then rebuilds the time
    coordinate as a canonical contiguous no-leap day offset starting at 0 with
    the first source date as origin (``days since <first source date>``,
    ``calendar=noleap``). The source already omits Feb 29, so records map 1:1.
  * Carries the N active decomposition layers and their soil node depths
    (coordinate values and units preserved).
  * Records provenance (source path + SHA256, normalization method/period, site,
    source control case, revision, timestamp) and a scientific caveat.

What it deliberately does NOT do:
  * No retrain/re-infer/recompute; no Option A renormalization or subsetting.
  * No overwrite without ``--overwrite`` (and never when dest == source).
  * No silent repair: it fails loudly on malformed/invalid input.

Layer-count note: with ``use_vertsoilc=.true.`` the active decomposition layers
are ``1:nlevdecomp``. The forcing contains exactly the source's active layers;
the model-side reader additionally requires ``file_nlev == model nlevdecomp``.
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
SCRIPT_VERSION = "2.0.0"

# Source conventions (documented; the accepted ABBY product uses these names).
SOURCE_VAR = "lignin_mean_minmax"
DEPTH_VAR = "soil_node_depth_cm"
CALENDAR = "noleap"
DEFAULT_NORMALIZATION = "Option A, per-layer min-max"


def sha256_of_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def fail(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    raise SystemExit(f"ERROR [{SCRIPT_NAME}]: {msg}")


def read_and_validate_source(src_path):
    """Open the source, validate it, and return arrays + derived metadata.

    Uses the established source schema (SOURCE_VAR / DEPTH_VAR). Dimensions,
    record count, and layer count are derived from the file. Axis identity and
    layer ordering are verified before any canonical relabeling.
    """
    source_var, depth_var = SOURCE_VAR, DEPTH_VAR
    if not os.path.isfile(src_path):
        fail(f"source file does not exist: {src_path}")

    with Dataset(src_path, "r") as ds:
        if source_var not in ds.variables:
            fail(f"source is missing variable '{source_var}'")
        if depth_var not in ds.variables:
            fail(f"source is missing variable '{depth_var}'")
        if "time" not in ds.variables:
            fail("source is missing 'time' coordinate variable")

        var = ds.variables[source_var]
        dims = var.dimensions
        if len(dims) != 2:
            fail(f"'{source_var}' must be 2-D (time, layer); got dims {dims}")
        time_dim, layer_dim = dims  # source order is (time, soil_layer)

        # --- axis identity: 'time' must be the first dimension's coordinate ---
        if time_dim != "time":
            fail(
                f"'{source_var}' first dimension is '{time_dim}', expected 'time'; "
                "refusing to guess axis identity"
            )
        if "time" not in ds.variables or ds.variables["time"].dimensions != ("time",):
            fail("source 'time' is not a 1-D coordinate on the 'time' dimension")

        ntime = ds.dimensions[time_dim].size
        nlayer = ds.dimensions[layer_dim].size
        if ntime < 1 or nlayer < 1:
            fail(f"source has empty dimension(s): time={ntime}, layer={nlayer}")

        # --- scalar values (exact copy, float64) ------------------------------
        values = np.asarray(var[:], dtype=np.float64)
        if values.shape != (ntime, nlayer):
            fail(f"'{source_var}' shape {values.shape} != (time={ntime}, layer={nlayer})")

        n_nonfinite = int((~np.isfinite(values)).sum())
        if n_nonfinite:
            fail(f"'{source_var}' contains {n_nonfinite} non-finite values")
        vmin, vmax = float(values.min()), float(values.max())
        if vmin < 0.0 or vmax > 1.0:
            fail(f"'{source_var}' out of [0,1]: min={vmin!r}, max={vmax!r}; refusing to clip")
        # NOTE: a constant (min==max) already-normalized layer is permitted; it
        # is not rejected here (plan v0.5 §2.3 / normalization simplification).

        # --- depths: must be a 1-D coordinate on the scalar's LAYER dim -------
        if depth_var not in ds.variables:
            fail(f"source is missing variable '{depth_var}'")
        if ds.variables[depth_var].dimensions != (layer_dim,):
            fail(
                f"'{depth_var}' dims {ds.variables[depth_var].dimensions} are not "
                f"('{layer_dim}',) -- depth coordinate not on the scalar's layer "
                "dimension; refusing to associate mismatched coordinates"
            )
        depths = np.asarray(ds.variables[depth_var][:], dtype=np.float64)
        if depths.shape != (nlayer,):
            fail(f"'{depth_var}' shape {depths.shape} != ({nlayer},)")
        if not np.all(np.isfinite(depths)):
            fail(f"'{depth_var}' contains non-finite values")
        depth_units = getattr(ds.variables[depth_var], "units", None)

        # --- source layer coordinate: belong to layer dim, 1..N in order -----
        # Validate as float to avoid unsigned-integer subtraction wrap in the
        # ordering test, and require the established 1..N indexing convention.
        if layer_dim in ds.variables:
            lv = ds.variables[layer_dim]
            if lv.dimensions != (layer_dim,):
                fail(
                    f"layer coordinate '{layer_dim}' dims {lv.dimensions} are not "
                    f"('{layer_dim}',) -- not a 1-D coordinate on its own dimension"
                )
            src_layer = np.asarray(lv[:], dtype=np.float64)
            if src_layer.shape != (nlayer,):
                fail(f"layer coordinate '{layer_dim}' shape {src_layer.shape} != ({nlayer},)")
            # strictly increasing via float differences (no unsigned wrap)
            if nlayer > 1 and not np.all((src_layer[1:] - src_layer[:-1]) > 0.0):
                fail(
                    f"source layer coordinate '{layer_dim}' is not strictly "
                    "increasing (reversed/permuted); refusing to silently reorder"
                )
            # established convention: integer-valued 1..N
            if not np.allclose(src_layer, np.arange(1, nlayer + 1), atol=1e-9):
                fail(
                    f"source layer coordinate '{layer_dim}' = {src_layer.tolist()} "
                    f"is not the established 1..{nlayer} index convention"
                )
        else:
            src_layer = None

        # --- source time decode (source's own calendar) ----------------------
        tvar = ds.variables["time"]
        src_time_raw = np.asarray(tvar[:])
        src_units = getattr(tvar, "units", None)
        src_calendar = getattr(tvar, "calendar", "standard")
        if src_units is None:
            fail("source 'time' has no 'units' attribute")
        src_dates = cftime.num2date(src_time_raw, units=src_units, calendar=src_calendar)
        src_ymd = [(d.year, d.month, d.day) for d in src_dates]

        if not np.all(np.diff(src_time_raw) > 0):
            fail("source 'time' offsets are not strictly increasing")
        feb29 = [ymd for ymd in src_ymd if ymd[1] == 2 and ymd[2] == 29]
        if feb29:
            fail(f"source unexpectedly contains Feb 29 records: {feb29[:5]}")

        src_meta = {
            "time_dim": time_dim,
            "layer_dim": layer_dim,
            "src_units": src_units,
            "src_calendar": src_calendar,
            "title": getattr(ds, "title", ""),
            "case_name": getattr(ds, "case_name", ""),
            "site": getattr(ds, "site", None),
            "control_case": getattr(ds, "control_case", None)
            or getattr(ds, "case_name", None),
            "normalization": getattr(ds, "normalization", None)
            or getattr(ds, "efc_normalization", None),
            "normalization_period": getattr(ds, "normalization_period", None),
            "depth_units": depth_units,
        }

    return values, depths, src_layer, src_ymd, src_meta


def build_noleap_time(src_ymd):
    """Canonical contiguous no-leap offsets 0..N-1 with the FIRST source date as
    origin; verify (y,m,d) identity against the source after reconstruction."""
    n = len(src_ymd)
    y0, m0, d0 = src_ymd[0]
    units = f"days since {y0:04d}-{m0:02d}-{d0:02d} 00:00:00"
    offsets = np.arange(n, dtype=np.int32)
    new_dates = cftime.num2date(offsets, units=units, calendar=CALENDAR)
    new_ymd = [(d.year, d.month, d.day) for d in new_dates]

    mismatches = [
        (k, src_ymd[k], new_ymd[k]) for k in range(n) if src_ymd[k] != new_ymd[k]
    ]
    if mismatches:
        fail(
            f"no-leap remap mismatch for {len(mismatches)} record(s); first few "
            f"(index, source_ymd, noleap_ymd): {mismatches[:5]}"
        )
    return offsets, new_ymd, units


def write_output(dst_path, values, depths, offsets, time_units, src_path,
                 src_sha256, src_meta, site, control_case, normalization,
                 normalization_period, ensemble_metadata=None):
    ntime, nlayer = values.shape
    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    created = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with Dataset(dst_path, "w", format="NETCDF4") as out:
        out.createDimension("time", ntime)
        out.createDimension("levdcmp", nlayer)

        scalar = out.createVariable("efc_lignin_scalar", "f8", ("time", "levdcmp"))
        scalar[:] = values
        scalar.long_name = (
            "EFC-lignin relative-abundance decomposition multiplier "
            "(per-layer normalized)"
        )
        scalar.units = "1"
        scalar.normalization = normalization
        scalar.source_variable = SOURCE_VAR
        scalar.comment = (
            "Prescribed daily multiplier intended to replace t_scalar*w_scalar "
            "for the lignin litter pool (i_litr3) only; depth and oxygen "
            "modifiers are retained in ELM. Values copied exactly from source."
        )

        tvar = out.createVariable("time", "i4", ("time",))
        tvar[:] = offsets
        tvar.units = time_units
        tvar.calendar = CALENDAR
        tvar.long_name = "time"
        tvar.axis = "T"

        lvar = out.createVariable("levdcmp", "i4", ("levdcmp",))
        lvar[:] = np.arange(1, nlayer + 1, dtype=np.int32)
        lvar.long_name = (
            "ELM biogeochemically active decomposition layer index (1-based)"
        )
        lvar.comment = (
            f"{nlayer} active decomposition layers (use_vertsoilc=.true.); "
            "model-side reader requires file layer count == model nlevdecomp."
        )

        dvar = out.createVariable("soil_node_depth_cm", "f8", ("levdcmp",))
        dvar[:] = depths
        if src_meta.get("depth_units"):
            dvar.units = src_meta["depth_units"]
        dvar.long_name = "soil node depth of each active decomposition layer"

        out.title = f"ELM-compatible EFC-lignin forcing ({normalization}), {control_case}"
        out.site = site
        out.control_case = control_case
        out.source_file = os.path.abspath(src_path)
        out.source_sha256 = src_sha256
        out.source_variable = SOURCE_VAR
        out.source_time_units = src_meta["src_units"]
        out.source_time_calendar = src_meta["src_calendar"]
        out.efc_normalization = normalization
        if normalization_period:
            out.normalization_period = normalization_period
        out.calendar = CALENDAR
        out.n_active_decomp_layers = np.int32(nlayer)
        out.export_script = SCRIPT_NAME
        out.export_script_version = SCRIPT_VERSION
        out.created = created
        out.scientific_caveat = (
            f"{normalization} is a retrospective per-layer normalization over "
            "its reference period; it is NOT a physically calibrated "
            "decomposition-rate multiplier. Each layer is scaled to [0,1], "
            "removing absolute across-layer abundance differences."
        )
        out.conventions_note = (
            "time regenerated as contiguous no-leap day offsets 0..N-1 with the "
            "first source date as origin; source already excluded Feb 29 so "
            "records map 1:1."
        )
        if ensemble_metadata is not None:
            # Explicit campaign-side stage mapping; the default single-case
            # exporter keeps its established 1:1 source-date semantics.
            scalar.comment = (
                "Prescribed daily multiplier for the LITR3+SOIL3 profile "
                "(i_litr3 and i_soil3); depth and oxygen modifiers remain native. "
                "Values copied exactly from the accepted combined normalized product."
            )
            out.conventions_note = (
                "Campaign stage split and, for spinup, ten exact repeats of the "
                "five-year normalized sequence; time is the ELM execution "
                "calendar, distinct from the source predictor labels."
            )
            for key, value in ensemble_metadata.items():
                out.setncattr(key, value)


def _resolve(meta_val, arg_val, name, required):
    """Prefer explicit arg; fall back to source metadata; else fail if required."""
    val = arg_val if arg_val is not None else meta_val
    if required and not val:
        fail(
            f"'{name}' is not in source metadata and was not supplied; "
            f"pass --{name.replace('_', '-')}"
        )
    return val


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Export an ELM-compatible EFC-lignin forcing NetCDF "
                    "(no-leap calendar) from an EFC scalar-comparison file. "
                    "Reusable across sites via source metadata or arguments."
    )
    p.add_argument("--source", required=True, help="source scalar-comparison NetCDF")
    p.add_argument("--dest", required=True, help="destination ELM forcing NetCDF")
    p.add_argument("--site", default=None, help="site identity (else from source metadata)")
    p.add_argument("--control-case", default=None,
                   help="SOURCE control-case identity (else from source metadata); "
                        "distinct from the target EFC treatment case")
    p.add_argument("--normalization", default=None,
                   help="normalization method label (else from source metadata; "
                        f"default '{DEFAULT_NORMALIZATION}')")
    p.add_argument("--normalization-period", default=None,
                   help="normalization REFERENCE period; required if the source "
                        "header does not record 'normalization_period' (the "
                        "accepted ABBY source does not -- pass e.g. '2019-2024')")
    p.add_argument("--overwrite", action="store_true",
                   help="overwrite an existing destination (still refuses if dest==source)")
    args = p.parse_args(argv)

    src_path = os.path.abspath(args.source)
    dst_path = os.path.abspath(args.dest)
    if src_path == dst_path:
        fail("destination must differ from source")
    if os.path.exists(dst_path) and not args.overwrite:
        fail(f"destination already exists: {dst_path} (use --overwrite)")

    src_sha256 = sha256_of_file(src_path)
    values, depths, src_layer, src_ymd, src_meta = read_and_validate_source(src_path)

    site = _resolve(src_meta.get("site"), args.site, "site", required=True)
    control_case = _resolve(
        src_meta.get("control_case"), args.control_case, "control_case", required=True
    )
    normalization = (
        args.normalization or src_meta.get("normalization") or DEFAULT_NORMALIZATION
    )
    # Normalization reference period must be explicit: either recorded in the
    # source header or supplied. It is NOT assumed from any prediction window.
    normalization_period = _resolve(
        src_meta.get("normalization_period"), args.normalization_period,
        "normalization_period", required=True
    )

    offsets, new_ymd, time_units = build_noleap_time(src_ymd)
    write_output(dst_path, values, depths, offsets, time_units, src_path,
                 src_sha256, src_meta, site, control_case, normalization,
                 normalization_period)

    nt, nl = values.shape
    print("EFC-lignin forcing export complete")
    print(f"  source      : {src_path}")
    print(f"  source sha256: {src_sha256}")
    print(f"  dest        : {dst_path}")
    print(f"  dest sha256 : {sha256_of_file(dst_path)}")
    print(f"  site        : {site}")
    print(f"  control_case: {control_case}")
    print(f"  normalization: {normalization} (period={normalization_period})")
    print(f"  records     : {nt} (time) x {nl} (levdcmp)")
    print(f"  first date  : {new_ymd[0][0]:04d}-{new_ymd[0][1]:02d}-{new_ymd[0][2]:02d}")
    print(f"  last date   : {new_ymd[-1][0]:04d}-{new_ymd[-1][1]:02d}-{new_ymd[-1][2]:02d}")
    print(f"  time units  : {time_units} (calendar={CALENDAR})")
    print(f"  value range : [{values.min():.6f}, {values.max():.6f}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
