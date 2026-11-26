#!/bin/bash
#
# create_abby_control_clone.sh
#
# Phase 03 reproducibility record: how the campaign-owned ABBY historical
# control clone was created and configured. This documents the EXACT steps
# that were executed interactively during Phase 03 so they can be audited or
# repeated. Running it again would RE-CREATE the clone; by default it only
# prints the steps. Pass --execute to actually run them (it refuses if the
# target case already exists).
#
# Workflow (fixed, per Phase 03 kickoff):
#   1. CIME create_clone of the original historical case WITHOUT --keepexe.
#   2. Independent SourceMods copies (baseline, no EFC mods).
#   3. Reuse the checksum-verified original e3sm.exe (copied, not rebuilt).
#   4. REST_N=1 (annual restarts); all other scientific settings preserved.
#   5. Stage campaign-owned parameter files; repoint only those two paths.
#   6. case.setup + preview_namelists (NO case.build / case.submit).
#
set -euo pipefail

CAMP="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc"
SRCROOT="/global/homes/t/tianyihu/E3SM_Hu"
CREATE_CLONE="${SRCROOT}/cime/scripts/create_clone"
ORIG_CASE="${SRCROOT}/case_run/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC"
ORIG_RUN="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run"
ORIG_EXE="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe"
EXPECTED_EXE_SHA256="a4659c455130b6e184509a789d09baec0dc8ec459b712653be2e48b0c25eaf15"

NEW_CASE="${CAMP}/case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC"
OUTROOT="${CAMP}/ABBY/control"
NEW_RUN="${OUTROOT}/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run"
NEW_BLD="${OUTROOT}/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/bld"
BASELINE_SM="${CAMP}/SourceMods/control-baseline/src.elm"
ORIG_SM="${ORIG_CASE}/SourceMods/src.elm"

EXECUTE=0
[ "${1:-}" = "--execute" ] && EXECUTE=1

run() {
    echo "+ $*"
    if [ "${EXECUTE}" -eq 1 ]; then eval "$@"; fi
}

echo "### Step 0: verify source revision"
run "git -C '${SRCROOT}' rev-parse HEAD   # expect c5c57db25b68d8bc87e28f1ff60e6e849939af67"
run "git -C '${SRCROOT}' rev-parse --abbrev-ref HEAD   # expect v3.1.0-alpha-masterconfig/soil_decomp"

echo "### Step 1: stage immutable baseline SourceMods (byte-identical to original control)"
run "mkdir -p '${BASELINE_SM}'"
for f in CNStateType.F90 ColumnDataType.F90 DecompCascadeCNMod.F90; do
    run "cp -p '${ORIG_SM}/${f}' '${BASELINE_SM}/${f}'"
    run "sha256sum '${ORIG_SM}/${f}' '${BASELINE_SM}/${f}'   # must match"
done

echo "### Step 2: CIME create_clone WITHOUT --keepexe"
if [ -d "${NEW_CASE}" ] && [ "${EXECUTE}" -eq 1 ]; then
    echo "ERROR: target case already exists: ${NEW_CASE} (refusing to overwrite)"; exit 1
fi
run "mkdir -p '${CAMP}/case/ABBY/control' '${OUTROOT}'"
run "'${CREATE_CLONE}' --clone '${ORIG_CASE}' --case '${NEW_CASE}' --cime-output-root '${OUTROOT}'"

echo "### Step 3: reuse checksum-verified executable (copy, do NOT rebuild)"
run "mkdir -p '${NEW_BLD}' '${NEW_RUN}'"
run "cp -p '${ORIG_EXE}' '${NEW_BLD}/e3sm.exe'"
run "sha256sum '${ORIG_EXE}' '${NEW_BLD}/e3sm.exe'   # must both equal ${EXPECTED_EXE_SHA256}"

echo "### Step 4: stage campaign-owned parameter files (byte copies, verify sha256)"
run "cp -p '${ORIG_RUN}/clm_params.nc'     '${NEW_RUN}/clm_params.nc'"
run "cp -p '${ORIG_RUN}/CNP_parameters.nc' '${NEW_RUN}/CNP_parameters.nc'"
run "sha256sum '${ORIG_RUN}/clm_params.nc' '${NEW_RUN}/clm_params.nc'"
run "sha256sum '${ORIG_RUN}/CNP_parameters.nc' '${NEW_RUN}/CNP_parameters.nc'"

echo "### Step 5: annual restarts (only cadence changes; all science preserved)"
run "cd '${NEW_CASE}' && ./xmlchange REST_OPTION=nyears,REST_N=1"

echo "### Step 6: repoint ONLY paramfile + fsoilordercon in user_nl_elm to campaign copies"
echo "    (finidat -> final-spinup 0201 restart is preserved; consistency checks preserved)"
run "sed -i \"s#${ORIG_RUN}/clm_params.nc#${NEW_RUN}/clm_params.nc#; s#${ORIG_RUN}/CNP_parameters.nc#${NEW_RUN}/CNP_parameters.nc#\" '${NEW_CASE}/user_nl_elm'"

echo "### Step 7: case.setup + preview_namelists (NO case.build, NO case.submit)"
run "cd '${NEW_CASE}' && ./case.setup"
run "cd '${NEW_CASE}' && ./preview_namelists"

echo "### Done. Execute the model via: sbatch scripts/run_abby_control_annual.slurm"
