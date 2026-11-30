#!/bin/bash
#SBATCH --time=00:25:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --job-name=l3s3_06b2_validate
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_validate_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_validate_%j.err

set -euo pipefail
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
STAGE=${1:-off}
OUT=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/06b2_l3s3_validation_summary.json
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
$PY scripts/validate_olmt_06b2.py --stage "$STAGE" --out "$OUT"
echo "VALIDATE_${STAGE}_DONE"
