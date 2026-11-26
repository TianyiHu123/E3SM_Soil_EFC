#!/bin/bash -e

#SBATCH --time=00:30:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH -J ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC
#SBATCH --nodes=1
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/olmt_prepare/slurm_error_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/olmt_prepare/slurm_error_%j.err
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC
export LD_LIBRARY_PATH=/opt/intel/oneapi/mkl/2025.3/lib:/opt/intel/oneapi/compiler/2025.3/opt/compiler/lib:/opt/intel/oneapi/compiler/2025.3/lib:/opt/cray/libfabric/2.3.1/lib64

e3sm_pids=()
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC
./preview_namelists
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC/run
mkdir -p timing/checkpoints
srun -n 1 -c 1 /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe > /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC/run/e3sm_log.txt &
e3sm_pids+=($!)

e3sm_status=0
for pid in "${e3sm_pids[@]}"; do
  wait $pid || e3sm_status=1
done
if [ $e3sm_status -ne 0 ]; then
    echo "Error: e3sm.exe failed. Aborting post-processing."
    exit 1
fi

# Phase 03B-C campaign-local run script.
# Only change vs the OLMT-generated script: the OLMT postprocessing tail
# (conda activate + manage_postproc.py + rm of slurm_error logs) is removed
# so diagnostic logs are RETAINED. Model-execution commands are unchanged
# (same preview_namelists + srun of the same executable + log path).
if [ $e3sm_status -ne 0 ]; then
    echo "Phase 03B-C: e3sm.exe FAILED (status=$e3sm_status). Logs retained."
    exit $e3sm_status
fi
echo "Phase 03B-C: e3sm.exe completed successfully. Logs retained; no postprocessing."
