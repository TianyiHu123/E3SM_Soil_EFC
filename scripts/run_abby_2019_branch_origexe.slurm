#!/bin/bash
#SBATCH --time=00:30:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH -J ABBY_ctrlvertsoc_2019branch
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run/slurm_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run/slurm_%j.err
#
# Phase 03 — run an independent 2019 branch restart from the Phase 03 2019-01-01 checkpoint.
#
# Execution model follows OLMT's model_ELM/ensemble.py::create_multisite_script()
# (pmcpu branch): run `preview_namelists`, then launch the pre-built e3sm.exe
# directly with `srun`, wait for completion, check exit status. For this single
# ABBY case the sole srun runs in the FOREGROUND so its exit status propagates
# reliably. OLMT postprocessing (manage_postproc.py) is intentionally NOT called.
#
# This script does NOT use ./case.submit or ./case.build. The executable was
# copied (checksum-verified) from the original spinup build; CIME still marks the
# case BUILD_COMPLETE=FALSE, which is expected for this external-run workflow.
#
set -euo pipefail

CASEROOT="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC"
RUNDIR="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run"
EXEROOT="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/bld"
EXE="${EXEROOT}/e3sm.exe"
EXPECTED_EXE_SHA256="a4659c455130b6e184509a789d09baec0dc8ec459b712653be2e48b0c25eaf15"

# Runtime environment: source the case's CIME-generated machine environment.
# This loads the correct modules (PrgEnv-intel, intel/2025.3, cray-mpich, cray
# netcdf/hdf5/pnetcdf) and sets LD_LIBRARY_PATH consistently with how the case
# was built. It is preferred over hardcoding library paths because the Perlmutter
# default library versions (e.g. libfabric) change over time.
source "${CASEROOT}/.env_mach_specific.sh"

echo "=== Phase 03 ABBY control reproduction ==="
echo "host        : $(hostname)"
echo "date        : $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "SLURM_JOB_ID: ${SLURM_JOB_ID:-<interactive>}"
echo "CASEROOT    : ${CASEROOT}"
echo "RUNDIR      : ${RUNDIR}"
echo "EXE         : ${EXE}"

# --- path validation ------------------------------------------------------
[ -d "${CASEROOT}" ] || { echo "ERROR: CASEROOT missing"; exit 2; }
[ -d "${RUNDIR}" ]   || { echo "ERROR: RUNDIR missing";   exit 2; }
[ -x "${EXE}" ]      || { echo "ERROR: executable missing/not executable: ${EXE}"; exit 2; }

# --- executable integrity (fail loudly on mismatch) -----------------------
ACTUAL_SHA256="$(sha256sum "${EXE}" | awk '{print $1}')"
echo "exe sha256  : ${ACTUAL_SHA256}"
if [ "${ACTUAL_SHA256}" != "${EXPECTED_EXE_SHA256}" ]; then
    echo "ERROR: executable checksum mismatch; refusing to run."
    echo "  expected ${EXPECTED_EXE_SHA256}"
    echo "  actual   ${ACTUAL_SHA256}"
    exit 3
fi

# --- regenerate namelists in the case, then stage into RUNDIR -------------
cd "${CASEROOT}"
./preview_namelists

cd "${RUNDIR}"
mkdir -p timing/checkpoints

# --- direct foreground execution of the copied binary ---------------------
echo "=== launching e3sm.exe at $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
set +e
srun -n 1 -c 1 "${EXE}" > "${RUNDIR}/e3sm_log.txt" 2>&1
RC=$?
set -e
echo "=== e3sm.exe exited rc=${RC} at $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

if [ "${RC}" -ne 0 ]; then
    echo "ERROR: e3sm.exe failed (rc=${RC}). Last 40 lines of model log:"
    tail -n 40 "${RUNDIR}/e3sm_log.txt" || true
    exit "${RC}"
fi

# --- completion evidence (do NOT delete restarts or history) --------------
echo "=== model log tail ==="
tail -n 15 "${RUNDIR}/e3sm_log.txt" || true
echo "=== restart pointers ==="
ls -la "${RUNDIR}"/rpointer.* 2>/dev/null || true
echo "Phase 03 run script completed successfully (rc=0)."
