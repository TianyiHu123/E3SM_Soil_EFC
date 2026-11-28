#!/bin/bash -e
# Phase 05: full historical EFC-ON treatment (2019-01-01 .. 2025-01-01, six years
# 2019-2024) using the EFC-capable executable with EFC ENABLED. Primary
# counterfactual: the Phase-04C efc_off_04c six-year EFC-OFF run.

#SBATCH --time=00:40:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH -J ABBY_efc_on_historical_05_I20TRCNPRDCTCBC
#SBATCH --nodes=1
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_on_historical_05/slurm_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_on_historical_05/slurm_%j.err

CASE=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC
RUNDIR=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC/run
EXE=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/build/efc_compile_followup/bld/e3sm.exe

cd "$CASE"
export LD_LIBRARY_PATH=/opt/intel/oneapi/mkl/2025.3/lib:/opt/intel/oneapi/compiler/2025.3/opt/compiler/lib:/opt/intel/oneapi/compiler/2025.3/lib:/opt/cray/libfabric/2.3.1/lib64

./preview_namelists

cd "$RUNDIR"
if [ ! -f "$RUNDIR/efc_lignin.nml" ]; then echo "ERROR: missing efc_lignin.nml"; exit 2; fi
if ! grep -q 'use_efc_lignin *= *\.true\.' "$RUNDIR/efc_lignin.nml"; then echo "ERROR: efc_lignin.nml is not ON"; exit 2; fi
mkdir -p timing/checkpoints

e3sm_pids=()
srun -n 1 -c 1 "$EXE" > "$RUNDIR/e3sm_log.txt" 2>&1 &
e3sm_pids+=($!)
e3sm_status=0
for pid in "${e3sm_pids[@]}"; do wait $pid || e3sm_status=1; done
if [ $e3sm_status -ne 0 ]; then echo "efc_on_historical_05 FAILED ($e3sm_status); logs retained"; exit $e3sm_status; fi
echo "efc_on_historical_05 completed (rc=0); logs retained."
