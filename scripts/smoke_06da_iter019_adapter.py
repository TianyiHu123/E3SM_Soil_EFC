#!/usr/bin/env python3
"""Run the exact Iter019 source-to-prepared adapter on one staged EFC pickle."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import pickle
import resource
import sys
import time
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(args):
    begin = time.monotonic()
    checkout = Path(args.downstream_checkout)
    require(checkout.is_dir() and (checkout / ".git").exists(), "missing read-only checkout")
    sys.path.insert(0, str(checkout / "development/three_stage_surrogate/slurm/iter019"))
    convert = importlib.import_module("run_iter019")
    require(Path(convert.__file__).resolve() ==
            (checkout / "development/three_stage_surrogate/slurm/iter019/run_iter019.py").resolve(),
            "unexpected downstream adapter")
    expected_adapter_sha = args.adapter_sha256
    require(digest(Path(convert.__file__)) == expected_adapter_sha, "adapter source digest drift")
    site = args.site
    candidate = Path(args.candidate)
    reconstruction_report = Path(args.reconstruction_report)
    spinup = Path(args.spinup)
    prepared = Path(args.prepared)
    report_path = Path(args.report)
    require(candidate.is_file() and spinup.is_file() and reconstruction_report.is_file() and
            not prepared.exists() and not report_path.exists(), "missing source or existing output")
    source_report = json.loads(reconstruction_report.read_text())
    candidate_sha = digest(candidate)
    require(source_report.get("candidate_sha256") == candidate_sha and
            source_report.get("time_mode") == "legacy-ppe2-shifted" and
            source_report.get("taxis_label_offset_hours") == 1,
            "reconstruction report does not bind explicit legacy time convention")
    with candidate.open("rb") as stream:
        case = pickle.load(stream)  # explicit trusted campaign-produced candidate
    require(case.casename.startswith(site + "_") and
            list(case.output_member_ids) == [f"g{i:05d}" for i in range(1, 1025)] and
            list(case.output_sample_rows) == list(range(1, 1025)),
            "candidate member identity mismatch")
    config = {"source_root": args.ppe_root, "forcing_root": args.forcing_root}
    names, matrix, _ = convert.parameters(config)
    paths = convert.sources(config, site)
    outcome = convert.write_site(prepared, site, case, matrix, spinup,
                                 paths["surface"], paths["forcing"], names)
    require(outcome["hour_count"] == 61320 and outcome["member_count"] == 1024 and
            outcome["model_window"] == [720, 61320], "downstream model window mismatch")
    totals = {}
    with Dataset(prepared) as ds, Dataset(spinup) as cn:
        require(np.array_equal(ds["member"][:], np.arange(1, 1025)) and
                np.array_equal(cn["member"][:], ds["member"][:]),
                "prepared/CN member coordinates differ")
        for name in ("TOTSOMC", "TOTSOMN"):
            require(np.array_equal(ds[name][:], cn[name][:]), f"prepared CN mismatch: {name}")
        for name in ("GPP", "SR"):
            var = ds[name]
            require(var.units == "gC/m^2/day" and var.shape == (1024, 61320),
                    f"prepared target units/shape mismatch: {name}")
            mismatch = 0
            max_abs = 0.0
            for j in range(1024):
                actual = np.asarray(var[j, :])
                expected = np.asarray(case.output[name][:, j])
                mismatch += int(np.count_nonzero(actual != expected))
                max_abs = max(max_abs, float(np.max(np.abs(actual - expected))))
            totals[name] = {"values_compared": 1024 * 61320,
                            "exact_mismatches": mismatch,
                            "max_absolute_difference": max_abs,
                            "units": var.units}
            require(mismatch == 0, f"prepared target differs from candidate: {name}")
    report = {"schema": "06da-iter019-adapter-smoke-v1", "site": site,
              "source_time_mode": "legacy-ppe2-shifted",
              "source_taxis_label_offset_hours": 1,
              "source_time_note": "Iter019 prepared time labels are one hour later than the physical interval starts of EFC aggregate GPP/SR values, following the original PPE2 pickle convention",
              "reconstruction_report": str(reconstruction_report),
              "reconstruction_report_sha256": digest(reconstruction_report),
              "downstream_checkout": str(checkout), "adapter_sha256": expected_adapter_sha,
              "candidate": str(candidate), "candidate_sha256": candidate_sha,
              "spinup": str(spinup), "spinup_sha256": digest(spinup),
              "prepared": str(prepared), "prepared_sha256": digest(prepared),
              "prepared_bytes": prepared.stat().st_size,
              "adapter_result": outcome, "targets": totals,
              "parameter_names": names, "parameter_count": len(names),
              "elapsed_seconds": time.monotonic() - begin,
              "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    with report_path.open("x") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    return report


def main():
    parser = argparse.ArgumentParser()
    for name in ("site", "downstream-checkout", "adapter-sha256", "candidate",
                 "reconstruction-report",
                 "spinup", "ppe-root", "forcing-root", "prepared", "report"):
        parser.add_argument("--" + name, required=True)
    report = run(parser.parse_args())
    print(json.dumps({k: report[k] for k in ("site", "prepared_bytes", "adapter_result",
                                                 "targets", "elapsed_seconds", "maxrss_kib")}, sort_keys=True))


if __name__ == "__main__":
    main()
