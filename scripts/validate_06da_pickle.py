#!/usr/bin/env python3
"""Independent all-value validation of one staged historical aggregate pickle."""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import resource
import time
from pathlib import Path

import model_ELM  # noqa: F401 - trusted campaign ELMcase pickle class
import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset, date2num
from model_ELM.branch_ensemble import validate_hourly_product


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def equal_metadata(left, right):
    if isinstance(left, np.ndarray) or isinstance(right, np.ndarray):
        return np.array_equal(left, right)
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(equal_metadata(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(equal_metadata(a, b) for a, b in zip(left, right))
    try:
        result = left == right
        return bool(result) if np.ndim(result) == 0 else bool(np.all(result))
    except (TypeError, ValueError):
        return False


def native_early_values(rundir, case, variables):
    """Independently verify the retained one-hour-early native tape."""
    year = int(case.postproc_startyear)
    path = rundir / f"{case.casename}.elm.h1.{year:04d}-01-01-00000.nc"
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            f"missing or aliased native first h1: {path}")
    data = {}
    with Dataset(path) as ds:
        require(getattr(ds, "case", None) == case.casename, f"native case mismatch: {path}")
        t = ds["time"]
        require(t.calendar.lower() in ("noleap", "365_day"), f"native calendar mismatch: {path}")
        units = t.units
        kind = units.lower().split(" since ", 1)[0]
        require(kind in ("days", "hours", "seconds"), f"native time units unsupported: {path}")
        hour = {"days": 1/24, "hours": 1.0, "seconds": 3600.0}[kind]
        origin = float(date2num(DatetimeNoLeap(year, 1, 1), units, calendar="noleap"))
        bounds = np.ma.filled(np.ma.asarray(ds["time_bounds"][:2], dtype=float), np.nan)
        expected_bounds = np.asarray([[origin-hour, origin], [origin, origin+hour]])
        stamp = np.ma.filled(np.ma.asarray(t[:2]), np.nan)
        require(bounds.shape == (2, 2) and np.isfinite(bounds).all() and
                np.max(np.abs(bounds-expected_bounds)) <= 1e-6*24*hour and
                np.array_equal(stamp, bounds[:, 1].astype(stamp.dtype)),
                f"native first two physical intervals mismatch: {path}")
        for name in variables:
            require(name in ds.variables, f"native field missing: {path} {name}")
            field = ds[name]
            dims = tuple(field.dimensions)
            require(dims[0] == "time" and len(dims) in (2, 3, 4) and field.shape[-1] == 1,
                    f"native field axes invalid: {path} {name}")
            selected = field[(slice(0, 2),) + (0,) * (len(dims)-1)]
            require(not np.ma.getmaskarray(selected).any() and
                    np.isfinite(np.asarray(selected)).all(),
                    f"native early selected values invalid: {path} {name}")
            data[name] = {"values": np.asarray(selected), "units": field.units,
                          "dtype": str(field.dtype), "dimensions": dims,
                          "tail_shape": tuple(field.shape[1:])}
    stat = path.stat()
    return data, bounds[1], {"path": str(path), "bytes": stat.st_size,
                             "mtime_ns": stat.st_mtime_ns}


def run(args):
    begin = time.monotonic()
    baseline_path = Path(args.baseline)
    candidate_path = Path(args.candidate)
    inventory_path = Path(args.inventory)
    build_report_path = Path(args.reconstruction_report) if args.reconstruction_report else None
    build_report = json.loads(build_report_path.read_text()) if build_report_path else None
    time_mode = args.time_mode
    require(time_mode in ("physical", "legacy-ppe2-shifted"), "unsupported time mode")
    with baseline_path.open("rb") as stream:
        baseline = pickle.load(stream)
    with candidate_path.open("rb") as stream:
        case = pickle.load(stream)
    require(type(case) is type(baseline) and case.casename == baseline.casename,
            "base/candidate class or case mismatch")
    require(not baseline.output, "archived baseline is not metadata-only")
    require(case.__dict__.keys() == baseline.__dict__.keys(), "case attribute keys changed")
    for name in baseline.__dict__:
        if name != "output":
            require(equal_metadata(case.__dict__[name], baseline.__dict__[name]),
                    f"case metadata changed: {name}")
    ids = list(baseline.output_member_ids)
    rows = list(baseline.output_sample_rows)
    require(ids == [f"g{n:05d}" for n in rows] and len(set(rows)) == len(rows),
            "baseline member mapping invalid")
    variables = list(baseline.postproc_vars)
    ntime = (int(baseline.postproc_endyear) - int(baseline.postproc_startyear) + 1) * 365 * 24
    require(set(case.output) == set(variables) | {"taxis"}, "aggregate key set mismatch")
    taxis = case.output["taxis"]
    expected_taxis = int(baseline.postproc_startyear) + np.arange(ntime, dtype=float) / 8760.0
    require(type(taxis) is np.ndarray and taxis.dtype == np.dtype("f8") and
            np.array_equal(taxis, expected_taxis), "fractional-year taxis mismatch")
    for name in variables:
        value = case.output[name]
        require(type(value) is np.ndarray and value.dtype == np.dtype("f8") and
                value.shape == (ntime, len(ids)) and np.isfinite(value).all(),
                f"aggregate shape/dtype/finite mismatch: {name}")
    records = {}
    with inventory_path.open() as stream:
        for line in stream:
            row = json.loads(line)
            mid = row["member_id"]
            require(mid not in records and row.get("accepted") is True and
                    row.get("sample_row") == int(mid[1:]), f"bad inventory row: {mid}")
            records[mid] = row
    require(set(records) == set(ids), "inventory member set mismatch")
    result = {name: {"exact_mismatches": 0, "max_absolute_difference": 0.0,
                     "compared_values": 0, "source_units": None, "source_dtype": None,
                     "source_axes": None} for name in variables}
    physical_axis = None
    early_sources = []
    build_early = ({x["member_id"]: x for x in build_report.get("early_sources", [])}
                   if build_report else {})
    if build_report and time_mode == "legacy-ppe2-shifted":
        require(set(build_early) == set(ids), "reconstruction early-source member set mismatch")
    for col, mid in enumerate(ids):
        row = records[mid]
        rundir = Path(baseline.runroot) / "UQ" / baseline.casename / mid
        require(row.get("site") == baseline.casename.split("_", 1)[0] and
                Path(row["historical_run_dir"]) == rundir and
                set(row["historical_products"]) == set(variables),
                f"inventory case/path mismatch: {mid}")
        if time_mode == "legacy-ppe2-shifted":
            native_early, bridge_bounds, raw_stat = native_early_values(rundir, baseline, variables)
            if build_report:
                require(raw_stat == {key: build_early[mid][key] for key in raw_stat},
                        f"reconstruction native source metadata changed: {mid}")
            early_sources.append({"member_id": mid, **raw_stat})
        for name in variables:
            meta = row["historical_products"][name]
            path = Path(meta["path"])
            require(path == rundir / f"{name}.nc" and path.is_file() and not path.is_symlink() and
                    path.resolve() == path, f"source path mismatch: {mid} {name}")
            with Dataset(path) as ds:
                bounds = validate_hourly_product(ds, name, baseline.postproc_startyear,
                                                 baseline.postproc_endyear)
                if physical_axis is None:
                    physical_axis = bounds
                else:
                    require(np.array_equal(bounds, physical_axis),
                            f"physical axis mismatch: {mid} {name}")
                field = ds[name]
                require(list(field.shape) == meta["shape"] and field.units == meta["units"] and
                        meta["physical_hours"] == ntime, f"inventory source metadata: {mid} {name}")
                dims = tuple(field.dimensions)
                require(dims[0] == "time" and len(dims) in (2, 3, 4) and field.shape[-1] == 1,
                        f"unsupported source axes: {mid} {name}")
                # Independent direct extraction matching the indexed legacy
                # equation, without calling the reconstruction implementation.
                indices = (slice(None),) + (0,) * (len(dims) - 1)
                selected = field[indices]
                require(not np.ma.getmaskarray(selected).any() and
                        np.isfinite(np.asarray(selected)).all(), f"source fill/nonfinite: {mid} {name}")
                factor = 86400 if field.units in ("gC/m^2/s", "gN/m^2/s", "gP/m^2/s", "mm/s") else 1.0
                if time_mode == "legacy-ppe2-shifted":
                    native = native_early[name]
                    require(np.array_equal(bounds[0], bridge_bounds) and
                            native["units"] == field.units and
                            native["dtype"] == str(field.dtype) and
                            native["dimensions"] == dims and
                            native["tail_shape"] == tuple(field.shape[1:]) and
                            native["values"][1] == np.asarray(selected)[0],
                            f"native/accepted bridge mismatch: {mid} {name}")
                    expected = np.empty(ntime, dtype=np.float64)
                    expected[0] = np.asarray(native["values"] * factor, dtype=np.float64)[0]
                    expected[1:] = np.asarray(selected * factor, dtype=np.float64)[:-1]
                else:
                    expected = np.asarray(selected * factor, dtype=np.float64)
                require(np.isfinite(expected).all(), f"converted nonfinite: {mid} {name}")
                unit_record = result[name]
                metadata = (field.units, str(field.dtype), dims)
                if unit_record["source_units"] is None:
                    unit_record["source_units"], unit_record["source_dtype"], unit_record["source_axes"] = metadata
                    unit_record["factor"] = factor
                else:
                    require(metadata == (unit_record["source_units"], unit_record["source_dtype"],
                                         tuple(unit_record["source_axes"])),
                            f"source units/dtype/axes drift: {mid} {name}")
                observed = case.output[name][:, col]
                mismatch = np.count_nonzero(observed != expected)
                unit_record["exact_mismatches"] += int(mismatch)
                unit_record["max_absolute_difference"] = max(unit_record["max_absolute_difference"],
                    float(np.max(np.abs(observed - expected))))
                unit_record["compared_values"] += int(ntime)
    baseline_sha = digest(baseline_path)
    candidate_sha = digest(candidate_path)
    inventory_sha = digest(inventory_path)
    if build_report:
        require(build_report.get("candidate_sha256") == candidate_sha and
                build_report.get("input_sha256") == baseline_sha and
                build_report.get("inventory_sha256") == inventory_sha and
                build_report.get("time_mode") == time_mode and
                build_report.get("members") == len(ids),
                "reconstruction report/input identity mismatch")
    report = {"schema": "06da-independent-validation-v1", "case": case.casename,
              "time_mode": time_mode, "taxis_label_offset_hours":
              1 if time_mode == "legacy-ppe2-shifted" else 0,
              "early_sources": early_sources,
              "baseline": str(baseline_path), "baseline_sha256": baseline_sha,
              "candidate": str(candidate_path), "candidate_sha256": candidate_sha,
              "inventory_sha256": inventory_sha, "members": len(ids),
              "reconstruction_report": str(build_report_path) if build_report_path else None,
              "reconstruction_report_sha256": digest(build_report_path) if build_report_path else None,
              "hours": ntime, "variable_count": len(variables),
              "compared_values": sum(x["compared_values"] for x in result.values()),
              "variables": result, "elapsed_seconds": time.monotonic() - begin,
              "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    require(all(x["exact_mismatches"] == 0 for x in result.values()), "aggregate values differ")
    with Path(args.report).open("x") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--reconstruction-report")
    parser.add_argument("--time-mode", choices=("physical", "legacy-ppe2-shifted"),
                        default="physical")
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    outcome = run(args)
    print(json.dumps({k: outcome[k] for k in ("case", "members", "hours", "variable_count",
                                                   "compared_values", "elapsed_seconds", "maxrss_kib")}))


if __name__ == "__main__":
    main()
