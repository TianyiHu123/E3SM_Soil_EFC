#!/usr/bin/env python3
"""Compare original PPE2 aggregates to native files on their shifted legacy axis."""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import resource
import time
from pathlib import Path

import model_ELM  # noqa: F401 - trusted OLMT pickle class
import numpy as np
from netCDF4 import Dataset, date2num
from cftime import DatetimeNoLeap


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def validate_legacy_axis(ds, name, startyear, endyear):
    """Require every hour from start-1h through end-1h, including no extras."""
    time = ds["time"]
    require(time.calendar.lower() in ("noleap", "365_day"), "legacy calendar mismatch")
    units = time.units
    kind = units.lower().split(" since ", 1)[0]
    require(kind in ("days", "hours", "seconds"), "legacy CF time unit unsupported")
    hour = {"days": 1/24, "hours": 1.0, "seconds": 3600.0}[kind]
    origin = float(date2num(DatetimeNoLeap(int(startyear), 1, 1), units, calendar="noleap"))
    count = (int(endyear) - int(startyear) + 1) * 365 * 24
    bounds = np.ma.filled(np.ma.asarray(ds["time_bounds"][:], dtype=float), np.nan)
    stamps = np.ma.filled(np.ma.asarray(time[:]), np.nan)
    require(bounds.shape == (count, 2) and stamps.shape == (count,) and
            np.isfinite(bounds).all() and np.isfinite(stamps).all(),
            f"legacy source shape/nonfinite time: {name}")
    expected_lower = origin + (np.arange(count, dtype=float) - 1) * hour
    atol = 1e-6 * 24 * hour
    require(np.all(np.abs(bounds[:, 0] - expected_lower) <= atol) and
            np.all(np.abs(bounds[:, 1] - (expected_lower + hour)) <= atol),
            f"legacy source has a gap, duplicate or incorrect boundary: {name}")
    require(np.array_equal(stamps, bounds[:, 1].astype(stamps.dtype)),
            f"legacy end timestamp mismatch: {name}")
    require(ds[name].shape[0] == count, f"legacy field/time mismatch: {name}")


def run(args):
    begin = time.monotonic()
    path = Path(args.pickle)
    with path.open("rb") as stream:
        case = pickle.load(stream)
    require(path.name == f"{case.casename}.pkl", "reference case/pickle mismatch")
    require(case.casename.startswith(args.site + "_"), "reference site mismatch")
    require(str(case.postproc_freq).lower() == "hourly", "reference frequency mismatch")
    count = (int(case.postproc_endyear) - int(case.postproc_startyear) + 1) * 365 * 24
    ids = [int(x) for x in args.members.split(",")]
    require(len(ids) == len(set(ids)) and min(ids) > 0 and max(ids) <= case.nsamples,
            "invalid probe IDs")
    vars_expected = list(case.postproc_vars)
    require(set(case.output) == set(vars_expected) | {"taxis"}, "reference output keys")
    taxis = np.asarray(case.output["taxis"])
    require(taxis.dtype == np.dtype("f8") and
            np.array_equal(taxis, int(case.postproc_startyear) + np.arange(count) / 8760),
            "reference taxis differs from legacy convention")
    report = {}
    for name in vars_expected:
        saved = np.asarray(case.output[name])
        require(saved.dtype == np.dtype("f8") and saved.shape == (count, case.nsamples),
                f"reference aggregate shape/dtype mismatch: {name}")
        record = {"compared_values": 0, "exact_mismatches": 0,
                  "max_absolute_difference": 0.0, "probes": {}}
        for n in ids:
            source = Path(case.runroot) / "UQ" / case.casename / f"g{n:05d}" / (name + ".nc")
            require(source.is_file() and not source.is_symlink(), f"missing native reference: {source}")
            with Dataset(source) as ds:
                validate_legacy_axis(ds, name, case.postproc_startyear, case.postproc_endyear)
                field = ds[name]
                require(len(field.dimensions) in (2, 3, 4) and field.shape[-1] == 1,
                        f"unsupported reference axes: {name}")
                selected = field[(slice(None),) + (0,) * (len(field.dimensions)-1)]
                require(not np.ma.getmaskarray(selected).any() and
                        np.isfinite(np.asarray(selected)).all(), f"reference selected fill: {name}")
                factor = 86400 if field.units in ("gC/m^2/s", "gN/m^2/s", "gP/m^2/s", "mm/s") else 1.0
                expected = np.asarray(selected * factor, dtype=float)
                actual = saved[:, n-1]
                mismatches = int(np.count_nonzero(actual != expected))
                record["compared_values"] += count
                record["exact_mismatches"] += mismatches
                record["max_absolute_difference"] = max(record["max_absolute_difference"],
                    float(np.max(np.abs(actual - expected))))
                record["probes"][f"g{n:05d}"] = {"source": str(source),
                    "source_units": field.units, "factor": factor,
                    "source_dtype": str(field.dtype), "source_axes": list(field.dimensions),
                    "mismatches": mismatches,
                    "first_last": [float(actual[0]), float(actual[-1])]}
        report[name] = record
    outcome = {"site": args.site, "axis_contract": "native-start-minus-one-hour, 61320 intervals; taxis starts at configured year and is one hour ahead of physical interval starts",
               "reference_pickle": str(path),
               "reference_pickle_sha256": digest(path), "case": case.casename,
               "members": [f"g{n:05d}" for n in ids], "hours": count,
               "variables": report, "exact_mismatches": sum(r["exact_mismatches"] for r in report.values()),
               "compared_values": sum(r["compared_values"] for r in report.values()),
               "elapsed_seconds": time.monotonic()-begin,
               "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    with Path(args.report).open("x") as stream:
        json.dump(outcome, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    require(outcome["exact_mismatches"] == 0, "original producer regression mismatch")
    return outcome


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True)
    parser.add_argument("--pickle", required=True)
    parser.add_argument("--members", default="1,237,819,1024")
    parser.add_argument("--report", required=True)
    result = run(parser.parse_args())
    print(json.dumps({k: result[k] for k in ("site", "hours", "exact_mismatches",
                                                  "compared_values", "elapsed_seconds", "maxrss_kib")}))


if __name__ == "__main__":
    main()
