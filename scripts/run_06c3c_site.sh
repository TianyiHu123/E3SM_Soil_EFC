#!/bin/bash
# Site-scoped 06C3-C compute worker. Submit a copied, pinned SBATCH wrapper;
# set EFC_SITE, EFC_ATTEMPT_ROOT and EFC_KIND there. No ELM is launched.
set -euo pipefail
: "${EFC_SITE:?set EFC_SITE}"
: "${EFC_ATTEMPT_ROOT:?set EFC_ATTEMPT_ROOT}"
: "${EFC_KIND:?set EFC_KIND}"
EFC_CAMP=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc
EFC_PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
cd "$EFC_CAMP"
/usr/bin/time -v "$EFC_PY" scripts/prepare_06c3c_ensemble_forcing.py export-site \
  --site "$EFC_SITE" --kind "$EFC_KIND" --attempt-root "$EFC_ATTEMPT_ROOT"
/usr/bin/time -v "$EFC_PY" scripts/prepare_06c3c_ensemble_forcing.py validate-site \
  --site "$EFC_SITE" --kind "$EFC_KIND" --attempt-root "$EFC_ATTEMPT_ROOT"
