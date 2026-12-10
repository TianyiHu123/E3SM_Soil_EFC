#!/bin/bash
#SBATCH --time=02:00:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --array=0-7
#SBATCH --job-name=ppe2_efc_rank
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/ppe2_top5_hydrothermal/rank_%A_%a.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/ppe2_top5_hydrothermal/rank_%A_%a.err

set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
ROOT=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
cd "$ROOT"
srun --ntasks=1 --cpus-per-task=2 "$PY" scripts/rank_ppe2_hydrothermal.py --index "$SLURM_ARRAY_TASK_ID"
