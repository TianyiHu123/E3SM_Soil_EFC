#!/usr/bin/env python3
"""Stage a complete ELM/CIME branch-restart set for a selected date.

Phase 03B-A utility. Copies the component restart files for a chosen checkpoint
date from a reference run directory into a destination (branch-case) run
directory, verifies checksums, and writes case-local `rpointer.*` files that
match the installed component conventions.

Verified conventions (E3SM commit c5c57db25b, this campaign):
  rpointer.lnd : one line  "./<CASE>.elm.r.<DATE>.nc"
  rpointer.drv : one line  "<CASE>.cpl.r.<DATE>.nc"
  rpointer.atm : TWO lines "<CASE>.datm.r.<DATE>.nc"   (line 1, placeholder)
                           "<CASE>.datm.rs1.<DATE>.bin"(line 2, the real restart)

DATM detail (datm_comp_mod.F90): the reader reads two lines from rpointer.atm
but only uses line 2 (the .rs1 .bin) for the actual restart read; line 1 (the
.nc) is a placeholder that need not exist on disk. We therefore stage the .bin
(required) and the ELM/coupler NetCDF restarts, write both rpointer.atm lines,
and do NOT fabricate a nonexistent datm .nc file.

Required components for a consistent branch restart:
  elm.r (.nc), cpl.r (.nc), datm.rs1 (.bin)
Auxiliary ELM history restarts (staged if present): elm.rh0, elm.rh1 (.nc).

Safety:
  * Never writes to the reference run directory.
  * Refuses to overwrite existing destination files unless --overwrite.
  * Fails if a required component restart is missing.
  * Verifies SHA256 of every copied file.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys

REQUIRED = ["elm.r", "cpl.r", "datm.rs1"]
AUX = ["elm.rh0", "elm.rh1"]


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def fail(msg):
    raise SystemExit(f"ERROR [stage]: {msg}")


def comp_filename(case, comp, date):
    ext = "bin" if comp == "datm.rs1" else "nc"
    return f"{case}.{comp}.{date}-00000.{ext}"


def main(argv=None):
    p = argparse.ArgumentParser(description="Stage a branch-restart set for a date.")
    p.add_argument("--ref-run", required=True, help="reference run dir (source of restarts)")
    p.add_argument("--ref-case", required=True, help="reference case name (restart filename prefix)")
    p.add_argument("--dest-run", required=True, help="destination (branch-case) run dir")
    p.add_argument("--date", required=True, help="restart date YYYY-MM-DD (e.g. 2019-01-01)")
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args(argv)

    ref = os.path.abspath(args.ref_run)
    dst = os.path.abspath(args.dest_run)
    case = args.ref_case
    date = args.date

    if ref == dst:
        fail("destination run dir must differ from reference run dir")
    if not os.path.isdir(ref):
        fail(f"reference run dir missing: {ref}")
    os.makedirs(dst, exist_ok=True)

    manifest = {"ref_run": ref, "dest_run": dst, "ref_case": case, "date": date,
                "copied": [], "pointers": {}}

    # --- resolve + validate required and auxiliary files ------------------
    to_copy = []
    for comp in REQUIRED:
        fn = comp_filename(case, comp, date)
        src = os.path.join(ref, fn)
        if not os.path.isfile(src):
            fail(f"required {comp} restart missing: {src}")
        to_copy.append((comp, fn, src, True))
    for comp in AUX:
        fn = comp_filename(case, comp, date)
        src = os.path.join(ref, fn)
        if os.path.isfile(src):
            to_copy.append((comp, fn, src, False))
        else:
            print(f"  note: auxiliary {comp} not present, skipping ({fn})")

    # --- copy with checksum verification ----------------------------------
    for comp, fn, src, required in to_copy:
        dstf = os.path.join(dst, fn)
        if os.path.exists(dstf) and not args.overwrite:
            fail(f"destination file exists (use --overwrite): {dstf}")
        src_sha = sha256(src)
        shutil.copy2(src, dstf)
        dst_sha = sha256(dstf)
        if src_sha != dst_sha:
            fail(f"checksum mismatch after copy for {fn}: {src_sha} != {dst_sha}")
        manifest["copied"].append(
            {"component": comp, "file": fn, "sha256": dst_sha,
             "bytes": os.path.getsize(dstf), "required": required})
        print(f"  staged {comp:9s} {fn}  sha256={dst_sha[:16]}...")

    # --- write case-local rpointer files ----------------------------------
    elm_r = comp_filename(case, "elm.r", date)
    cpl_r = comp_filename(case, "cpl.r", date)
    datm_r_nc = f"{case}.datm.r.{date}-00000.nc"      # placeholder line 1
    datm_rs1 = comp_filename(case, "datm.rs1", date)   # real restart line 2

    pointers = {
        "rpointer.lnd": f"./{elm_r}\n",
        "rpointer.drv": f"{cpl_r}\n",
        "rpointer.atm": f"{datm_r_nc}\n{datm_rs1}\n",
    }
    for name, content in pointers.items():
        pth = os.path.join(dst, name)
        if os.path.exists(pth) and not args.overwrite:
            fail(f"destination pointer exists (use --overwrite): {pth}")
        with open(pth, "w") as f:
            f.write(content)
        manifest["pointers"][name] = content.strip().split("\n")
        print(f"  wrote  {name}: {content.strip().splitlines()}")

    # --- verify pointers reference staged files (except the datm .nc placeholder)
    def staged(fn):
        return os.path.isfile(os.path.join(dst, fn))

    checks = {
        "rpointer.lnd -> elm.r": staged(elm_r),
        "rpointer.drv -> cpl.r": staged(cpl_r),
        "rpointer.atm[1] -> datm.rs1(.bin)": staged(datm_rs1),
        "rpointer.atm[0] datm.r(.nc) placeholder (not required on disk)":
            not staged(datm_r_nc),  # expected absent, matches convention
    }
    manifest["pointer_checks"] = checks
    ok = checks["rpointer.lnd -> elm.r"] and checks["rpointer.drv -> cpl.r"] and \
        checks["rpointer.atm[1] -> datm.rs1(.bin)"]
    if not ok:
        fail(f"pointer verification failed: {checks}")

    print("\n=== staging manifest ===")
    import json
    print(json.dumps(manifest, indent=2))
    print("\nSTAGING OK for date", date)
    return 0


if __name__ == "__main__":
    sys.exit(main())
