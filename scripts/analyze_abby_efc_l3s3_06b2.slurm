#!/bin/bash
#SBATCH --time=01:20:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=8
#SBATCH --job-name=l3s3_06b2_diag
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_diag_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/slurm_06b2_diag_%j.err

set -euo pipefail
export MPLBACKEND=Agg
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
CAMP=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
cd "$CAMP"

$PY tests/efc/test_hist_lib.py
$PY tests/efc/test_06b2_closeout.py

$PY scripts/validate_olmt_06b2.py --stage all --out log/06b2_l3s3_validation_summary.json

L3S3_ON_RUN=$CAMP/ABBY/efc_l3s3_on_06b2/ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC/run
L3S3_ON_CASE=ABBY_efc_l3s3_on_06b2_I20TRCNPRDCTCBC
L3S3_OFF_RUN=$CAMP/ABBY/efc_l3s3_off_06b2/ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC/run
L3S3_OFF_CASE=ABBY_efc_l3s3_off_06b2_I20TRCNPRDCTCBC
L3_ON_RUN=$CAMP/ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run
L3_ON_CASE=ABBY_efc_on_06b_I20TRCNPRDCTCBC

$PY scripts/analyze_efc_historical_06b2.py \
  --treatment-run "$L3S3_ON_RUN" --treatment-case "$L3S3_ON_CASE" \
  --reference-run "$L3S3_OFF_RUN" --reference-case "$L3S3_OFF_CASE" \
  --treatment-label "LITR3+SOIL3 ON" --reference-label "matched OFF" \
  --pair-name vs_off --treat-efc-pools litr3,soil3 --ref-efc-pools "" \
  --out log/06b2_l3s3_vs_off_summary.json

$PY scripts/analyze_efc_historical_06b2.py \
  --treatment-run "$L3S3_ON_RUN" --treatment-case "$L3S3_ON_CASE" \
  --reference-run "$L3_ON_RUN" --reference-case "$L3_ON_CASE" \
  --treatment-label "LITR3+SOIL3 ON" --reference-label "LITR3-only ON" \
  --pair-name vs_l3only --treat-efc-pools litr3,soil3 --ref-efc-pools litr3 \
  --out log/06b2_l3s3_vs_l3only_summary.json

mkdir -p figures/06b2_l3s3/vs_off figures/06b2_l3s3/vs_l3only

$PY scripts/plot_efc_diagnostics_06b2.py \
  --treatment-run "$L3S3_ON_RUN" --treatment-case "$L3S3_ON_CASE" \
  --reference-run "$L3S3_OFF_RUN" --reference-case "$L3S3_OFF_CASE" \
  --treatment-label "LITR3+SOIL3 ON" --reference-label "matched OFF" \
  --summary log/06b2_l3s3_vs_off_summary.json \
  --outdir figures/06b2_l3s3/vs_off \
  --stats-out log/06b2_l3s3_diagnostic_statistics.json \
  --three-case-table

$PY scripts/plot_efc_diagnostics_06b2.py \
  --treatment-run "$L3S3_ON_RUN" --treatment-case "$L3S3_ON_CASE" \
  --reference-run "$L3_ON_RUN" --reference-case "$L3_ON_CASE" \
  --treatment-label "LITR3+SOIL3 ON" --reference-label "LITR3-only ON" \
  --summary log/06b2_l3s3_vs_l3only_summary.json \
  --outdir figures/06b2_l3s3/vs_l3only \
  --stats-out log/06b2_l3s3_vs_l3only_diagnostic_statistics.json

echo "DIAG_DONE"
