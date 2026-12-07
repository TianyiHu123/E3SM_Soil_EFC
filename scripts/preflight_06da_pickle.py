#!/usr/bin/env python3
"""Read-only compute-node schema probe for trusted Phase 06D-A pickle inputs."""

import argparse
import gc
import hashlib
import json
import pickle
from pathlib import Path

import model_ELM  # noqa: F401 - registers trusted ELMcase pickle class
import numpy as np


SITES = ("ABBY", "JERC", "OSBS", "SOAP")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def describe(path, original):
    with path.open("rb") as stream:
        case = pickle.load(stream)
    out = {
        "path": str(path), "bytes": path.stat().st_size, "sha256": digest(path),
        "class": f"{type(case).__module__}.{type(case).__name__}",
        "protocol_prefix": path.open("rb").read(2).hex(),
        "casename": str(getattr(case, "casename", "")),
        "OLMTdir": str(getattr(case, "OLMTdir", "")),
        "runroot": str(getattr(case, "runroot", "")),
        "rundir_UQ": str(getattr(case, "rundir_UQ", "")),
        "site": str(getattr(case, "site", "")),
        "postproc_vars": list(getattr(case, "postproc_vars", [])),
        "postproc_freq": str(getattr(case, "postproc_freq", "")),
        "postproc_startyear": getattr(case, "postproc_startyear", None),
        "postproc_endyear": getattr(case, "postproc_endyear", None),
        "per_variable_only": getattr(case, "per_variable_only", None),
        "nsamples": getattr(case, "nsamples", None),
        "selected_members_first_last": [list(getattr(case, "selected_members", []))[:4], list(getattr(case, "selected_members", []))[-4:]],
        "output_member_ids_first_last": [list(getattr(case, "output_member_ids", []))[:4], list(getattr(case, "output_member_ids", []))[-4:]],
        "output_sample_rows_first_last": [list(getattr(case, "output_sample_rows", []))[:4], list(getattr(case, "output_sample_rows", []))[-4:]],
        "ensemble_parms": list(getattr(case, "ensemble_parms", [])),
        "samples_shape": list(np.shape(getattr(case, "samples", []))),
        "attribute_names": sorted(case.__dict__),
        "output": {},
    }
    for key, value in case.output.items():
        a = np.asarray(value)
        record = {"shape": list(a.shape), "dtype": str(a.dtype)}
        if key == "taxis":
            record["first_last"] = [a[:3].tolist(), a[-3:].tolist()]
        elif original and a.ndim == 2:
            record["probes"] = {str(col): a[[0, 1, 719, 720, -1], col].tolist() for col in (0, 236, 818, 1023) if col < a.shape[1]}
        out["output"][key] = record
    del case
    gc.collect()
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--efc-olmt", type=Path, required=True)
    parser.add_argument("--ppe-olmt", type=Path, required=True)
    parser.add_argument("--efc-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {"sites": {}, "root_summary_sha256": digest(args.efc_root / "manifest/production_summary.json")}
    for site in SITES:
        efc = args.efc_olmt / "pklfiles" / f"{site}_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl"
        ppe = args.ppe_olmt / "pklfiles" / f"{site}_ppe2_vertc_I20TRCNPRDCTCBC.pkl"
        result["sites"][site] = {"efc": describe(efc, False), "original_ppe2": describe(ppe, True)}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({site: list(value) for site, value in result["sites"].items()}, sort_keys=True))


if __name__ == "__main__":
    main()
