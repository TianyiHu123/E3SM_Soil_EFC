#!/bin/bash -e

#SBATCH --time=04:00:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --mem=32G
#SBATCH -J ABBY_06c1_nativepilot4_I20TRCNPRDCTCBC
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c1_pilot/runs/slurm_error_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c1_pilot/runs/slurm_error_%j.err
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c1_pilot/cases/ABBY_06c1_nativepilot4_I20TRCNPRDCTCBC
export LD_LIBRARY_PATH=/opt/intel/oneapi/mkl/2025.3/lib:/opt/intel/oneapi/compiler/2025.3/opt/compiler/lib:/opt/intel/oneapi/compiler/2025.3/lib:/opt/cray/libfabric/2.3.1/lib64

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export PYTHONUNBUFFERED=1

./preview_namelists

ulimit -n 2048
cd /pscratch/sd/t/tianyihu/elm-olmt-efc
conda activate OLMT_pm_TianyiPY311
./manage_ensemble.py --case ABBY_06c1_nativepilot4_I20TRCNPRDCTCBC
[ $? -eq 0 ] && rm -v /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c1_pilot/runs/slurm_error_${SLURM_JOB_ID}.*
