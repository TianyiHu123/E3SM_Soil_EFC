#!/bin/bash
#SBATCH --time=00:20:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --job-name=l3s3_on_06b2_prep
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_on_06b2/slurm_prep_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_on_06b2/slurm_prep_%j.err

set -euo pipefail
EXE=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/bld/e3sm.exe
test -x "$EXE"
mkdir -p /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/ABBY/efc_l3s3_on_06b2
cd /pscratch/sd/t/tianyihu/elm-olmt-efc
/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python elm_olmt_Tianyi.py \
  --config /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/configs/ABBY_efc_l3s3_on_06b2.cfg \
  --prepare-only
echo "PREPARE_ONLY_DONE"
