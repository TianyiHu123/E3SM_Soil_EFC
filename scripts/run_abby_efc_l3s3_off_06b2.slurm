#!/bin/bash -e

#SBATCH --time=00:30:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH -J ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC
#SBATCH --nodes=1
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/slurm_error_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/slurm_error_%j.err
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC
export LD_LIBRARY_PATH=/opt/intel/oneapi/mkl/2025.3/lib:/opt/intel/oneapi/compiler/2025.3/opt/compiler/lib:/opt/intel/oneapi/compiler/2025.3/lib:/opt/cray/libfabric/2.3.1/lib64:/opt/cray/libfabric/default/lib64

e3sm_pids=()
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/case/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC
./preview_namelists
if [ -f efc_lignin.nml ]; then
  cp -f efc_lignin.nml /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run/efc_lignin.nml
fi
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run
mkdir -p timing/checkpoints
srun -n 1 -c 1 /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/bld/e3sm.exe >/dev/null 2> >(grep -v --line-buffered "PIO: WARNING" > e3sm_error.txt) &
e3sm_pids+=($!)

e3sm_status=0
for pid in "${e3sm_pids[@]}"; do
  wait $pid || e3sm_status=1
done
if [ $e3sm_status -ne 0 ]; then
    echo "Error: e3sm.exe failed. Aborting post-processing."
    exit 1
fi
cd /pscratch/sd/t/tianyihu/elm-olmt-efc
conda activate OLMT_pm_TianyiPY311
postproc_status=0
python manage_postproc.py --case ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC
if [ $? -ne 0 ]; then postproc_status=1; fi
if [ $postproc_status -eq 0 ]; then
    rm -v /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/slurm_error_${SLURM_JOB_ID}.*
fi
