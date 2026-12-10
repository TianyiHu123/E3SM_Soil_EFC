#!/bin/bash
#SBATCH --time=04:00:00
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=40
#SBATCH --mem=96G
#SBATCH --job-name=ppe2_efc_plots
#SBATCH --output=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/ppe2_top5_hydrothermal/plot_%j.out
#SBATCH --error=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/log/ppe2_top5_hydrothermal/plot_%j.err

set -euo pipefail
export MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
ROOT=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
TASKS="$ROOT/analysis/ppe2_top5_hydrothermal/plot_tasks.txt"
JOBLOG="$ROOT/analysis/ppe2_top5_hydrothermal/plot_parallel_joblog.tsv"
cd "$ROOT"
[[ $(wc -l < "$TASKS") -eq 20 ]] || { echo "expected 20 immutable plot tasks" >&2; exit 2; }
"$PY" scripts/validate_ppe2_top5_rankings.py
if [[ -e "$JOBLOG" ]]; then
    srun --ntasks=1 --cpus-per-task=40 parallel --jobs 20 --halt soon,fail=1 --resume-failed \
        --joblog "$JOBLOG" "$PY" scripts/plot_ppe2_top5_hydrothermal.py --index {} :::: "$TASKS"
else
    srun --ntasks=1 --cpus-per-task=40 parallel --jobs 20 --halt soon,fail=1 \
        --joblog "$JOBLOG" "$PY" scripts/plot_ppe2_top5_hydrothermal.py --index {} :::: "$TASKS"
fi
"$PY" scripts/audit_ppe2_top5_hydrothermal.py
