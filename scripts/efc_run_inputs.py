#!/usr/bin/env python3
"""Read effective ELM runtime inputs for a completed 06B2 case.

This is a closeout helper, not a general parameter-management framework.
Missing required namelist settings are reported; defaults are not silently
substituted and then marked verified.
"""
from __future__ import annotations
import hashlib, os, re
from pathlib import Path

from netCDF4 import Dataset
import numpy as np

import efc_hist_lib as L

INTENDED_PARAMFILE = L.DEFAULT_PARAMFILE
INTENDED_FINIDAT_SHA = "07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f"
INTENDED_EFC_SHA = "650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18"
INTENDED_EFC = (
    "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/"
    "efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc"
)
# ParamsShareInst%decomp_depth_efolding is read from the parameter NetCDF
# (SharedParamsMod.F90, tString='decomp_depth_efolding'), not from elm_in.
PARAMSHARE_SOURCE = (
    "/global/homes/t/tianyihu/E3SM_Hu/components/elm/src/biogeochem/"
    "SharedParamsMod.F90"
)
NML_KEYS = [
    "dtime", "use_vertsoilc", "use_nofire", "finidat", "paramfile", "fsurdat",
    "hist_fincl1", "hist_fincl2", "hist_nhtfrq", "hist_mfilt",
    "decomp_depth_efolding", "spinup_state",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _unquote(val):
    v = val.strip().rstrip(",").strip()
    if len(v) >= 2 and v[0] in "'\"" and v[-1] == v[0]:
        return v[1:-1]
    return v


def find_namelist(rundir):
    rundir = Path(rundir)
    for name in ("lnd_in", "elm_in"):
        p = rundir / name
        if p.is_file():
            return p
    return None


def parse_nml_scalars(text, keys=None):
    """Parse selected namelist scalars, including Fortran continued array lines."""
    keys = keys or NML_KEYS
    lines = text.splitlines()
    found = {}
    i = 0
    while i < len(lines):
        m = re.match(r"^\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        name, rest = m.group(1), m.group(2)
        raw = rest.rstrip()
        i += 1
        # Continuation: subsequent indented lines without '=' belong to this value.
        while i < len(lines):
            nxt = lines[i]
            if re.match(r"^\s*[A-Za-z0-9_]+\s*=", nxt):
                break
            if re.match(r"^\s*/\s*$", nxt) or re.match(r"^\s*&", nxt):
                break
            if nxt.strip() == "":
                break
            if nxt.startswith(" ") or nxt.startswith("\t"):
                raw = raw.rstrip() + " " + nxt.strip()
                i += 1
                continue
            break
        found[name] = raw.strip().rstrip(",")
    out = {}
    for k in keys:
        if k in found:
            out[k] = {"present": True, "raw": found[k]}
        else:
            out[k] = {"present": False, "raw": None}
    return out


def resolve_path(raw, rundir):
    if raw is None:
        return None
    p = Path(_unquote(raw))
    if not p.is_absolute():
        p = (Path(rundir) / p).resolve()
    return p


def parse_sidecar(rundir):
    p = Path(rundir) / "efc_lignin.nml"
    if not p.is_file():
        return {"path": None, "exists": False}
    text = p.read_text()
    on = bool(re.search(r"use_efc_lignin\s*=\s*\.true\.", text, re.I))
    off = bool(re.search(r"use_efc_lignin\s*=\s*\.false\.", text, re.I))
    m = re.search(r"efc_lignin_file\s*=\s*'([^']+)'", text)
    fpath = m.group(1) if m else None
    rec = {
        "path": str(p), "exists": True, "text": text,
        "use_efc_lignin_true": on, "use_efc_lignin_false": off,
        "efc_lignin_file": fpath,
    }
    if fpath and Path(fpath).is_file():
        rec["forcing_sha256"] = sha256(fpath)
        rec["forcing_exists"] = True
    else:
        rec["forcing_sha256"] = None
        rec["forcing_exists"] = bool(fpath)
    return rec


def parse_datm(rundir):
    p = Path(rundir) / "datm_in"
    if not p.is_file():
        return {"path": None, "exists": False}
    text = p.read_text()
    rec = {"path": str(p), "exists": True, "streams": []}
    for line in text.splitlines():
        if "datm.streams.txt.CLM1PT" in line:
            rec["clm1pt_stream_line"] = line.strip()
            nums = re.findall(r"\b(20\d{2}|19\d{2})\b", line)
            if len(nums) >= 3:
                rec["yearAlign"], rec["yearFirst"], rec["yearLast"] = nums[:3]
    return rec


def read_param_identity(path):
    if path is None or not Path(path).is_file():
        return {"path": None if path is None else str(path), "exists": False}
    rec = {"path": str(path), "exists": True, "sha256": sha256(path)}
    rec["params"] = L.read_cn_decomp_params(str(path))
    return rec


def read_effective_inputs(rundir, intended_paramfile=INTENDED_PARAMFILE,
                          intended_finidat_sha=INTENDED_FINIDAT_SHA):
    """Assemble provenance for one completed rundir. Does not invent values."""
    rundir = Path(rundir)
    issues = []
    nml_path = find_namelist(rundir)
    nml = {
        "path": str(nml_path) if nml_path else None,
        "exists": nml_path is not None,
        "kind": nml_path.name if nml_path else None,
        "fields": {},
    }
    text = nml_path.read_text() if nml_path else ""
    fields = parse_nml_scalars(text)
    nml["fields"] = fields
    if nml_path is None:
        issues.append("effective ELM namelist (lnd_in/elm_in) missing")

    def nml_float(key):
        f = fields.get(key, {})
        if not f.get("present"):
            return None, False
        try:
            return float(_unquote(f["raw"]).split()[0].strip().strip("dD")), True
        except (TypeError, ValueError):
            issues.append(f"cannot parse {key}={f.get('raw')}")
            return None, False

    dtime, dtime_from_nml = nml_float("dtime")
    if not dtime_from_nml:
        issues.append("dtime missing from effective namelist")

    vert = fields.get("use_vertsoilc", {})
    use_vert = None
    if vert.get("present"):
        use_vert = ".true." in vert["raw"].lower()
    else:
        issues.append("use_vertsoilc missing from effective namelist")

    finidat = resolve_path(fields["finidat"]["raw"], rundir) if fields["finidat"]["present"] else None
    fin = {"path": str(finidat) if finidat else None, "exists": bool(finidat and finidat.is_file())}
    if fin["exists"]:
        fin["sha256"] = sha256(finidat)
        fin["matches_intended"] = fin["sha256"] == intended_finidat_sha
    else:
        issues.append("finidat missing or unreadable")
        fin["sha256"] = None
        fin["matches_intended"] = False

    fsurdat = resolve_path(fields["fsurdat"]["raw"], rundir) if fields["fsurdat"]["present"] else None
    surf = {"path": str(fsurdat) if fsurdat else None,
            "exists": bool(fsurdat and fsurdat.is_file())}

    staged_param = resolve_path(fields["paramfile"]["raw"], rundir) if fields["paramfile"]["present"] else None
    source_param = Path(intended_paramfile)
    staged = read_param_identity(staged_param)
    source = read_param_identity(source_param)
    param_match = (
        staged.get("exists") and source.get("exists")
        and staged.get("params") == source.get("params")
    )
    if not staged.get("exists"):
        issues.append("staged paramfile missing")
    elif not param_match:
        issues.append("staged paramfile decomposition parameters differ from intended source")

    # decomp_depth_efolding: namelist is not the source. ParamsShareInst reads
    # the parameter NetCDF. Record both the absent namelist entry and the file value.
    fold_nml = fields.get("decomp_depth_efolding", {})
    efold = {
        "namelist_present": bool(fold_nml.get("present")),
        "namelist_raw": fold_nml.get("raw"),
        "source_module": PARAMSHARE_SOURCE,
        "source_read": "ParamsShareInst%decomp_depth_efolding from paramfile variable decomp_depth_efolding",
        "staged_paramfile_value": staged.get("params", {}).get("decomp_depth_efolding") if staged.get("exists") else None,
        "source_paramfile_value": source.get("params", {}).get("decomp_depth_efolding") if source.get("exists") else None,
        "verified_from": None,
        "value": None,
    }
    src = Path(PARAMSHARE_SOURCE)
    efold["source_module_exists"] = src.is_file()
    efold["source_module_read_confirmed"] = False
    if src.is_file():
        txt = src.read_text(errors="replace")
        efold["source_module_read_confirmed"] = (
            "decomp_depth_efolding" in txt and "ParamsShareInst" in txt
            and "tString" in txt)
    if efold["staged_paramfile_value"] is not None and efold["source_module_read_confirmed"]:
        efold["value"] = efold["staged_paramfile_value"]
        efold["verified_from"] = "staged_paramfile via ParamsShareInst read path"
        if efold["source_paramfile_value"] is not None and abs(
                efold["staged_paramfile_value"] - efold["source_paramfile_value"]) > 1e-12:
            issues.append("decomp_depth_efolding differs between staged and source paramfiles")
    elif efold["staged_paramfile_value"] is not None:
        efold["value"] = efold["staged_paramfile_value"]
        efold["verified_from"] = "staged_paramfile (ParamsShareInst source not confirmed)"
        efold["limitation"] = (
            "Parameter-file value is available, but the ParamsShareInst Fortran "
            "read path could not be confirmed from the pinned source file."
        )
    else:
        issues.append("decomp_depth_efolding not independently established from staged paramfile")
        efold["limitation"] = (
            "Value is not inferred from a missing namelist entry. Direct "
            "verification requires the staged paramfile and the ParamsShareInst read path."
        )

    sidecar = parse_sidecar(rundir)
    datm = parse_datm(rundir)

    hist = {
        "hist_fincl2": fields["hist_fincl2"]["raw"] if fields["hist_fincl2"]["present"] else None,
        "hist_nhtfrq": fields["hist_nhtfrq"]["raw"] if fields["hist_nhtfrq"]["present"] else None,
        "hist_mfilt": fields["hist_mfilt"]["raw"] if fields["hist_mfilt"]["present"] else None,
    }
    for k in ("hist_nhtfrq", "hist_mfilt"):
        if not fields[k]["present"]:
            issues.append(f"{k} missing from effective namelist")

    return {
        "rundir": str(rundir),
        "namelist": nml,
        "dtime_s": dtime,
        "dtime_from_namelist": dtime_from_nml,
        "use_vertsoilc": use_vert,
        "finidat": fin,
        "fsurdat": surf,
        "paramfile_staged": staged,
        "paramfile_source": source,
        "paramfile_values_match_source": param_match,
        "decomp_depth_efolding": efold,
        "sidecar": sidecar,
        "datm": datm,
        "history": hist,
        "issues": issues,
        "ok": not issues,
    }


def k_parameters(eff):
    """Return run-specific k_* / efolding / dtime for rate reconstruction."""
    p = eff["paramfile_staged"].get("params") or {}
    return {
        "dtime_s": eff["dtime_s"],
        "k_l1": p.get("k_l1"), "k_l2": p.get("k_l2"),
        "k_l3": p.get("k_l3"), "k_s3": p.get("k_s3"),
        "decomp_depth_efolding": eff["decomp_depth_efolding"].get("value"),
        "from_namelist": {
            "dtime": eff["dtime_from_namelist"],
            "use_vertsoilc": eff["use_vertsoilc"],
        },
        "from_staged_paramfile": list(p.keys()),
    }
