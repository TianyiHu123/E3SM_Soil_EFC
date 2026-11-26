#!/bin/bash
#SBATCH --time=00:30:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH -J ABBY_ctrlvertsoc_restart_alignfix
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC/run/slurm_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC/run/slurm_%j.err
#
# Phase 03B-F2 diagnostic: genuine CIME branch restart from the Phase 03
# 2019-01-01 checkpoint, using the Phase 03B-B OLMT-built executable (no
# rebuild). Follows the proven 03B-A/03B-C execution pattern: source the case
# env, verify the executable checksum, preview_namelists, foreground srun,
# propagate failures, retain all logs, no OLMT postprocessing / no deletion.
#
set -euo pipefail

CASEROOT="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC"
RUNDIR="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC/run"
EXEROOT="/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC/bld"
EXE="${EXEROOT}/e3sm.exe"
EXPECTED_EXE_SHA256="f0fd33c3c902e980726f4517de91f2441d982d3e79b7be45a918014b5ed2f845"

source "${CASEROOT}/.env_mach_specific.sh"

echo "=== Phase 03B-F2 branch diagnostic (new OLMT exe) ==="
echo "date : $(date -u +%Y-%m-%dT%H:%M:%SZ)  job: ${SLURM_JOB_ID:-<int>}"
[ -d "${CASEROOT}" ] || { echo "ERROR: CASEROOT missing"; exit 2; }
[ -x "${EXE}" ] || { echo "ERROR: executable missing: ${EXE}"; exit 2; }
ACTUAL_SHA256="$(sha256sum "${EXE}" | awk '{print $1}')"
echo "exe sha256: ${ACTUAL_SHA256}"
if [ "${ACTUAL_SHA256}" != "${EXPECTED_EXE_SHA256}" ]; then
    echo "ERROR: executable checksum mismatch (expected ${EXPECTED_EXE_SHA256})"; exit 3
fi

cd "${CASEROOT}"
./preview_namelists

cd "${RUNDIR}"
mkdir -p timing/checkpoints
echo "=== launching e3sm.exe at $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
set +e
srun -n 1 -c 1 "${EXE}" > "${RUNDIR}/e3sm_log.txt" 2>&1
RC=$?
set -e
echo "=== e3sm.exe exited rc=${RC} at $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
if [ "${RC}" -ne 0 ]; then
    echo "ERROR: e3sm.exe failed (rc=${RC}); logs retained. Last 40 lines:"
    tail -n 40 "${RUNDIR}/e3sm_log.txt" || true
    exit "${RC}"
fi
echo "=== model log tail ==="; tail -n 12 "${RUNDIR}/e3sm_log.txt" || true
echo "=== rpointers ==="; ls -la "${RUNDIR}"/rpointer.* 2>/dev/null || true
echo "Phase 03B-F2 branch diagnostic completed successfully (rc=0); logs retained."
