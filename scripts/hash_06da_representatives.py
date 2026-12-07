#!/usr/bin/env python3
"""Hash bounded native-source probes before or after pickle reconstruction."""
import argparse
import hashlib
import json
from pathlib import Path


SITES = ("ABBY", "JERC", "OSBS", "SOAP")
IDS = ("g00001", "g00237", "g00819", "g01024")
VARS = ("GPP", "SR", "TSOI", "K_SOIL3")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def identity(path):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            f"missing or aliased protected file: {path}")
    stat = path.stat()
    return {"path": str(path), "bytes": stat.st_size,
            "mtime_ns": stat.st_mtime_ns, "sha256": digest(path)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--efc-root", type=Path, required=True)
    parser.add_argument("--ppe-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--before", type=Path)
    args = parser.parse_args()
    require(not args.output.exists(), "source fingerprint output already exists")
    result = {"schema": "06da-targeted-source-hashes-v1", "member_ids": list(IDS),
              "variables": list(VARS), "sites": {}}
    for site in SITES:
        inventory = args.efc_root / site / "manifest/full_validation/validated_members.jsonl"
        records = {}
        with inventory.open() as stream:
            for line in stream:
                row = json.loads(line)
                if row["member_id"] in IDS:
                    require(row["member_id"] not in records and row["site"] == site and
                            row["sample_row"] == int(row["member_id"][1:]),
                            f"bad selected inventory identity: {site}")
                    records[row["member_id"]] = row
        require(set(records) == set(IDS), f"missing representative inventory: {site}")
        site_result = {}
        for mid in IDS:
            row = records[mid]
            efc_dir = args.efc_root / site / "UQ" / f"{site}_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC" / mid
            ppe_dir = args.ppe_root / site / "UQ" / f"{site}_ppe2_vertc_I20TRCNPRDCTCBC" / mid
            require(Path(row["historical_run_dir"]) == efc_dir, f"EFC run path mismatch: {site} {mid}")
            for name in VARS:
                efc_path = Path(row["historical_products"][name]["path"])
                require(efc_path == efc_dir / f"{name}.nc", f"EFC product path mismatch: {site} {mid} {name}")
                site_result[f"{mid}/{name}/efc"] = identity(efc_path)
                site_result[f"{mid}/{name}/original"] = identity(ppe_dir / f"{name}.nc")
        result["sites"][site] = site_result
    if args.before:
        old = json.loads(args.before.read_text())
        require(old == result, "protected representative source changed")
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({"site_count": len(result["sites"]),
                      "file_count": sum(len(x) for x in result["sites"].values()),
                      "matched_before": bool(args.before)}))


if __name__ == "__main__":
    main()
