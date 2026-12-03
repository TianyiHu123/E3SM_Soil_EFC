#!/bin/bash
set -euo pipefail
# scrontab's SLURM_MEM_PER_CPU can leak into sbatch; clear all inherited
# SLURM_* settings before submitting a regular-QOS validator.
for name in ${!SLURM_@}; do unset "$name"; done
cd /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
exec /global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python scripts/retry_06c2_validators_once.py
