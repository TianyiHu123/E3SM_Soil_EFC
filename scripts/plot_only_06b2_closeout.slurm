#!/bin/bash
#SBATCH --time=00:40:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --job-name=l3s3_06b2_fig09
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_plot_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_plot_%j.err

set -euo pipefail
export MPLBACKEND=Agg
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc

$PY tests/efc/test_06b2_closeout.py
$PY scripts/plot_fig09_cadence_06b2.py
echo "PLOT_DONE"
