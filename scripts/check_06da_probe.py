#!/usr/bin/env python3
"""Independent selected-value check for one OLMT reconstruction probe report."""
import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", required=True)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    probe = json.loads(Path(args.probe).read_text())
    require(probe["schema"] == "olmt-legacy-ppe2-probe-v1", "wrong probe schema")
    ids = probe["member_ids"]
    time_mode = probe.get("time_mode", "physical")
    require(time_mode in ("physical", "legacy-ppe2-shifted"), "probe time mode unsupported")
    early = {r["member_id"]: r for r in probe.get("early_sources", [])}
    require(set(early) == (set(ids) if time_mode == "legacy-ppe2-shifted" else set()),
            "probe native early-source set mismatch")
    require(len(ids) == len(set(ids)) and len(ids) > 0, "probe ID list invalid")
    records = {}
    with Path(args.inventory).open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["member_id"] in ids:
                require(row["member_id"] not in records, "duplicate selected inventory ID")
                records[row["member_id"]] = row
    require(set(records) == set(ids), "missing probe inventory ID")
    result = {}
    require(set(probe["probes"]) == set(probe["variables"]), "probe field set mismatch")
    for name, columns in probe["probes"].items():
        require(set(columns) == set(ids), f"probe member set mismatch: {name}")
        mismatches = 0
        compared = 0
        for mid in ids:
            meta = records[mid]["historical_products"][name]
            with Dataset(meta["path"]) as ds:
                field = ds[name]
                factor = 86400 if field.units in ("gC/m^2/s", "gN/m^2/s", "gP/m^2/s", "mm/s") else 1.0
                require(factor == probe["variables"][name]["factor"] and
                        field.units == probe["variables"][name]["source_units"],
                        f"probe unit contract mismatch: {mid} {name}")
                source = field[(slice(None),) + (0,) * (field.ndim - 1)]
                require(not np.ma.getmaskarray(source).any() and
                        np.isfinite(np.asarray(source)).all(),
                        f"selected missing probe: {mid} {name}")
                converted = np.asarray(source * factor, dtype=float)
                if time_mode == "legacy-ppe2-shifted":
                    raw_path = Path(early[mid]["path"])
                    require(raw_path.parent == Path(meta["path"]).parent and
                            raw_path.is_file() and not raw_path.is_symlink(),
                            f"probe native path mismatch: {mid} {name}")
                    with Dataset(raw_path) as raw:
                        native = raw[name][(slice(0, 2),) + (0,) * (field.ndim - 1)]
                        require(not np.ma.getmaskarray(native).any() and
                                np.asarray(native)[1] == np.asarray(source)[0],
                                f"probe native bridge mismatch: {mid} {name}")
                        first = float(np.asarray(native * factor, dtype=float)[0])
                    expected = [first, float(converted[719]), float(converted[probe["hours"] - 2])]
                else:
                    expected = [float(converted[i]) for i in (0, 720, probe["hours"] - 1)]
                observed = columns[mid]
                require(len(observed) == 3, f"probe sample count mismatch: {mid} {name}")
                mismatches += sum(a != b for a, b in zip(observed, expected))
                compared += 3
        result[name] = {"values_compared": compared, "exact_mismatches": mismatches}
    require(all(x["exact_mismatches"] == 0 for x in result.values()), "probe numerical mismatch")
    output = {"schema": "06da-independent-probe-v1", "case": probe["case"],
              "time_mode": time_mode,
              "members": ids, "hours": probe["hours"], "variables": result,
              "values_compared": sum(x["values_compared"] for x in result.values()),
              "exact_mismatches": sum(x["exact_mismatches"] for x in result.values())}
    with Path(args.report).open("x") as stream:
        json.dump(output, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({k: output[k] for k in ("case", "values_compared", "exact_mismatches")}))


if __name__ == "__main__":
    main()
