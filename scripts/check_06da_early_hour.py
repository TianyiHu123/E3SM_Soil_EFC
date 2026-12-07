#!/usr/bin/env python3
"""Audit the native pre-window hour needed for legacy PPE2 pickle ordering."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset, date2num


SITES = ("ABBY", "JERC", "OSBS", "SOAP")
IDS = ("g00001", "g00237", "g00819", "g01024")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def selected(field, index):
    value = field[(index,) + (0,) * (field.ndim - 1)]
    need(not np.ma.is_masked(value) and np.isfinite(value),
         f"missing or nonfinite selected {field.name} record {index}")
    return np.asarray(value).item()


def audit_member(root, site, row):
    mid = row["member_id"]
    case = f"{site}_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC"
    rundir = root / site / "UQ" / case / mid
    need(row["accepted"] is True and row["site"] == site and
         row["sample_row"] == int(mid[1:]) and
         Path(row["historical_run_dir"]) == rundir,
         f"inventory identity mismatch: {site} {mid}")
    raw_path = rundir / f"{case}.elm.h1.2018-01-01-00000.nc"
    need(raw_path.is_file() and not raw_path.is_symlink() and
         raw_path.resolve() == raw_path, f"missing/aliased native first h1: {raw_path}")
    fields = {}
    with Dataset(raw_path) as raw:
        need(getattr(raw, "case", None) == case, f"native case mismatch: {raw_path}")
        t = raw["time"]
        need(t.calendar.lower() in ("noleap", "365_day"), "native calendar mismatch")
        units = t.units
        origin = float(date2num(DatetimeNoLeap(2018, 1, 1), units, calendar="noleap"))
        one_hour = float(date2num(DatetimeNoLeap(2018, 1, 1, 1), units, calendar="noleap")) - origin
        bounds = np.asarray(raw["time_bounds"][:2], dtype=float)
        expected = np.asarray([[origin-one_hour, origin], [origin, origin+one_hour]])
        need(np.allclose(bounds, expected, rtol=0, atol=1e-6 * one_hour * 24),
             f"native first two bounds differ from legacy pattern: {raw_path}")
        time = np.asarray(t[:2])
        need(np.array_equal(time, bounds[:, 1].astype(time.dtype)),
             f"native first two end timestamps mismatch: {raw_path}")
        need(len(row["historical_products"]) == 37,
             f"historical field count mismatch: {site} {mid}")
        for name, meta in row["historical_products"].items():
            source = Path(meta["path"])
            need(source == rundir / f"{name}.nc" and source.is_file() and
                 not source.is_symlink() and source.resolve() == source,
                 f"accepted product path mismatch: {site} {mid} {name}")
            need(name in raw.variables, f"native first h1 missing field: {site} {mid} {name}")
            native_var = raw[name]
            need(native_var.dimensions[0] == "time" and native_var.ndim in (2, 3, 4) and
                 native_var.shape[-1] == 1 and native_var.units == meta["units"],
                 f"native field axis/unit mismatch: {site} {mid} {name}")
            early = selected(native_var, 0)
            second = selected(native_var, 1)
            with Dataset(source) as accepted:
                field = accepted[name]
                need(field.dimensions == native_var.dimensions and field.units == native_var.units and
                     field.dtype == native_var.dtype and list(field.shape) == meta["shape"],
                     f"native/accepted metadata mismatch: {site} {mid} {name}")
                first_product = selected(field, 0)
                need(second == first_product,
                     f"native second record differs from accepted first: {site} {mid} {name}")
                at = accepted["time"]
                need(at.units == units and at.calendar == t.calendar and
                     np.allclose(np.asarray(accepted["time_bounds"][0], dtype=float), expected[1],
                                 rtol=0, atol=1e-6 * one_hour * 24),
                     f"accepted first physical bound mismatch: {site} {mid} {name}")
            fields[name] = {"units": native_var.units, "source_dtype": str(native_var.dtype),
                            "source_dimensions": list(native_var.dimensions),
                            "first_native_value": float(early),
                            "second_native_equals_accepted_first": True}
    return {"native_first_file": str(raw_path), "native_first_sha256": sha256(raw_path),
            "native_first_bytes": raw_path.stat().st_size,
            "native_first_mtime_ns": raw_path.stat().st_mtime_ns,
            "first_two_bounds": bounds.tolist(), "time_units": units,
            "fields": fields}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--efc-root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    need(not args.report.exists(), "early-hour report already exists")
    result = {"schema": "06da-native-early-hour-audit-v1", "members": list(IDS), "sites": {}}
    for site in SITES:
        inventory = args.efc_root / site / "manifest/full_validation/validated_members.jsonl"
        rows = {}
        with inventory.open() as stream:
            for line in stream:
                row = json.loads(line)
                if row["member_id"] in IDS:
                    need(row["member_id"] not in rows, f"duplicate representative: {site}")
                    rows[row["member_id"]] = row
        need(set(rows) == set(IDS), f"missing representative members: {site}")
        result["sites"][site] = {mid: audit_member(args.efc_root, site, rows[mid]) for mid in IDS}
    with args.report.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"sites": len(result["sites"]), "members_per_site": len(IDS),
                      "fields_per_member": len(next(iter(next(iter(result["sites"].values())).values()))["fields"])}))


if __name__ == "__main__":
    main()
