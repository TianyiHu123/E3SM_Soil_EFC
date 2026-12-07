#!/usr/bin/env python3
"""Atomically promote one independently accepted 06D-A candidate pickle."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import shutil
import stat
import tempfile
from pathlib import Path

import model_ELM  # noqa: F401 - register the trusted OLMT ELMcase class
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def regular_unaliased(path):
    require(path.is_absolute() and stat.S_ISREG(path.lstat().st_mode) and
            path.resolve(strict=True) == path, f"not an unaliased regular file: {path}")


def fsync_parent(path):
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def rollback(backup, canonical, expected):
    with tempfile.NamedTemporaryFile(prefix=f".{canonical.name}.rollback.",
                                     dir=canonical.parent, delete=False) as stream:
        temporary = Path(stream.name)
        with backup.open("rb") as source:
            shutil.copyfileobj(source, stream, 8 * 1024 * 1024)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        require(digest(temporary) == expected, "rollback copy differs from baseline")
        os.replace(temporary, canonical)
        fsync_parent(canonical)
        require(digest(canonical) == expected, "rollback canonical differs from baseline")
    finally:
        temporary.unlink(missing_ok=True)


def run(args):
    candidate, backup, canonical = map(Path, (args.candidate, args.backup, args.canonical))
    validation, smoke, report_path = map(Path, (args.validation, args.smoke, args.report))
    for path in (candidate, backup, canonical, validation, smoke):
        regular_unaliased(path)
    require(report_path.is_absolute() and not report_path.exists() and
            not report_path.is_symlink() and report_path.parent.is_dir() and
            report_path.parent.resolve(strict=True) == report_path.parent,
            "publication report path must be fresh")
    require(candidate != canonical and backup != canonical and
            canonical.parent.resolve(strict=True) == canonical.parent,
            "publication path identity mismatch")
    require(candidate.name == canonical.name and backup.name.startswith(args.site + "_"),
            "candidate/canonical/backup name mismatch")
    require(canonical.name.startswith(args.site + "_") and
            candidate.stat().st_dev == canonical.stat().st_dev,
            "site or filesystem mismatch")
    require(digest(backup) == args.preimage_sha256 and
            digest(canonical) == args.preimage_sha256,
            "canonical preimage or immutable backup changed")
    candidate_sha = digest(candidate)
    require(candidate_sha == args.candidate_sha256, "candidate digest changed")
    accepted = json.loads(validation.read_text())
    consumer = json.loads(smoke.read_text())
    require(accepted.get("candidate_sha256") == candidate_sha and
            accepted.get("baseline_sha256") == args.preimage_sha256 and
            accepted.get("members") == 1024 and accepted.get("hours") == 61320 and
            accepted.get("variable_count") == 37 and
            accepted.get("compared_values") == 2323292160 and
            accepted.get("time_mode") == "legacy-ppe2-shifted" and
            len(accepted.get("variables", {})) == 37 and
            all(v.get("exact_mismatches") == 0 for v in accepted.get("variables", {}).values()),
            "independent all-value acceptance missing")
    require(consumer.get("candidate_sha256") == candidate_sha and
            consumer.get("source_time_mode") == "legacy-ppe2-shifted" and
            consumer.get("site") == args.site and
            consumer.get("adapter_result", {}).get("member_count") == 1024 and
            consumer.get("adapter_result", {}).get("hour_count") == 61320 and
            consumer.get("adapter_result", {}).get("model_window") == [720, 61320] and
            set(consumer.get("targets", {})) == {"GPP", "SR"} and
            all(v.get("exact_mismatches") == 0 for v in consumer["targets"].values()),
            "actual downstream adapter gate missing")
    require(accepted.get("case") == canonical.stem and
            accepted.get("candidate") == str(candidate) and
            consumer.get("candidate") == str(candidate),
            "validation paths do not bind this candidate")
    with backup.open("rb") as stream:
        baseline = pickle.load(stream)
    require(not baseline.output and baseline.casename == canonical.stem,
            "archived original manager identity mismatch")
    if getattr(args, "check_only", False):
        return {"schema": "06da-canonical-publication-preflight-v1", "site": args.site,
                "canonical": str(canonical), "preimage_sha256": args.preimage_sha256,
                "backup": str(backup), "candidate": str(candidate),
                "candidate_sha256": candidate_sha,
                "validation_sha256": digest(validation),
                "smoke_sha256": digest(smoke)}
    temporary = None
    promoted = False
    try:
        with tempfile.NamedTemporaryFile(prefix=f".{canonical.name}.publish.",
                                         dir=canonical.parent, delete=False) as stream:
            temporary = Path(stream.name)
        temporary.unlink()
        os.link(candidate, temporary)
        require(digest(temporary) == candidate_sha and
                digest(canonical) == args.preimage_sha256,
                "publication staging or preimage drift")
        os.replace(temporary, canonical)
        temporary = None
        promoted = True
        fsync_parent(canonical)
        require(digest(canonical) == candidate_sha, "promoted digest mismatch")
        with canonical.open("rb") as stream:
            case = pickle.load(stream)
        variables = list(baseline.postproc_vars)
        require(type(case) is type(baseline) and case.casename == baseline.casename and
                list(case.output_member_ids) == list(baseline.output_member_ids) and
                list(case.output_sample_rows) == list(baseline.output_sample_rows) and
                set(case.output) == set(variables) | {"taxis"} and
                case.output["taxis"].shape == (61320,) and
                case.output["taxis"].dtype == np.dtype("f8") and
                all(type(case.output[v]) is np.ndarray and
                    case.output[v].shape == (61320, 1024) and
                    case.output[v].dtype == np.dtype("f8") for v in variables),
                "promoted pickle schema unreadable or incorrect")
        record = {"schema": "06da-canonical-publication-v1", "site": args.site,
                  "canonical": str(canonical), "canonical_sha256": candidate_sha,
                  "canonical_bytes": canonical.stat().st_size,
                  "candidate": str(candidate), "candidate_sha256": candidate_sha,
                  "backup": str(backup), "backup_sha256": args.preimage_sha256,
                  "validation": str(validation), "validation_sha256": digest(validation),
                  "smoke": str(smoke), "smoke_sha256": digest(smoke),
                  "members": 1024, "hours": 61320, "variables": len(variables),
                  "compared_values": accepted["compared_values"],
                  "time_mode": "legacy-ppe2-shifted"}
        with report_path.open("x") as stream:
            json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        return record
    except BaseException:
        if promoted:
            rollback(backup, canonical, args.preimage_sha256)
        raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("site", "candidate", "candidate-sha256", "backup",
                 "preimage-sha256", "canonical", "validation", "smoke", "report"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--check-only", action="store_true",
                        help="verify all publication inputs without changing the canonical pickle")
    result = run(parser.parse_args())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
