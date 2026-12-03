# NEON ABBY EFC-Lignin Integration Campaign

Offline, one-way coupling of microbial **Enzyme Functional Class (EFC)** lignin
predictions into the E3SM Land Model (ELM) soil decomposition cascade, at the
NEON **ABBY** site, on NERSC Perlmutter (CPU). Campaign plan v0.8 extends the
ensemble pathway to ABBY, JERC, OSBS, and SOAP.

## Scientific purpose

Evaluate whether a prescribed, per-layer min–max-normalized EFC-lignin relative
abundance (Option A) can replace the temperature × moisture environmental
multiplier (`t_scalar * w_scalar`) for the **lignin litter decomposition pool**
(`k_l3`, `i_litr3`) in ELM, while retaining the existing depth and oxygen
modifiers and all C/N/P process accounting. This is an **offline, structural
sensitivity test**, not a calibrated kinetic parameterization. See
`Implementation_Plan.md` for the full scientific and architectural contract.

## Repository separation

This repository holds **campaign-specific provenance only**. The model source
and case-generation tooling live in separate repositories:

| Repository | Role | Reference |
|---|---|---|
| `E3SM_Hu` | Accepted E3SM/ELM source revision (unchanged) | commit `c5c57db25b68d8bc87e28f1ff60e6e849939af67`, branch `v3.1.0-alpha-masterconfig/soil_decomp`; on Perlmutter at `/global/homes/t/tianyihu/E3SM_Hu` |
| `elm-olmt` (OLMT) | Case generation, external initialization, DATM forcing alignment, ensemble infra | worktree `/pscratch/sd/t/tianyihu/elm-olmt-efc`, branch `feature/pmcpu-efc` |
| `NEON_ctrlvertc_efc` (this repo) | Campaign SourceMods, forcing products, configs, scripts, documentation, validation results | this directory |

EFC scientific changes are implemented via campaign-owned SourceMods
(`SourceMods/control-efc/`), keeping `E3SM_Hu` unchanged.

## Directory structure (tracked)

```
Implementation_Plan.md     Campaign scientific & architectural reference (controlled updates)
README.md                  This file
configs/                   Curated OLMT configuration snapshots
efc-prediction/            Validated ELM-ready EFC forcing NetCDF (Option A)
scripts/                   Conversion, staging, run, and comparison scripts
log/                       Phase reports (Markdown) + machine-readable summaries (JSON) + audit evidence
SourceMods/
  control-baseline/src.elm/  Frozen baseline ELM overrides (vertical-soil-carbon fixes; no EFC)
  control-efc/src.elm/       Campaign EFC SourceMods (EFC intervention; see Phase 04)
```

Large scientific artifacts are **not** tracked (see `.gitignore`): CIME cases
(`case/`), run/build roots and model outputs (`ABBY/`), executables, object/
module files, history/restart NetCDF, Slurm and component logs, caches.

## Accepted scientific references

- **EFC-OFF operational control (`efc_control`)** — Phase 03B-F4:
  `case/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC` (run root
  `ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run`). Corrected DATM
  forcing alignment (`yearAlign=2018`, model 2019→2019 … 2024→2024), startup
  initialization from the accepted 2019 ELM restart, baseline SourceMods (no
  EFC), six-year 2019–2024 transient. This is the operational EFC-OFF reference
  for the EFC intervention regression.
- **Original continuous control** — Phase 03:
  `ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` (2018–2024), the independent reference for
  hydrothermal/BGC consistency.

## Data provenance

- EFC forcing: `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`
  (`efc_lignin_scalar(time=2190, levdcmp=10)`, no-leap, 2019-01-01…2024-12-31),
  derived from `.../efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/
  scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc`
  (source SHA256 `c2a426ce0218ff0efd9a361796dca84d7b54f979e25e7d5da1ac496f0681cc02`).
  See `log/02_efc_input.md`.
- Parameter file: `clm_params_c211124.nc`; surface/domain: NEON ABBY PTCLM.
- 2019 initialization restart: Phase 03 `ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC
  .elm.r.2019-01-01-00000.nc` (SHA256 `07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f`).

## Phase history

Chronological phase reports are under `log/` (`01_preflight.md` … `03b_f4_…`,
and `04a_efc_source_design.md`). The `Implementation_Plan.md` revision history
summarizes campaign-level architectural decisions.

## Native extended ensemble workflow

The reusable OLMT instructions and config template are in
`/pscratch/sd/t/tianyihu/elm-olmt-efc/examples/README_external_final_branch_ensemble.md`
and its adjacent `external_final_branch_ensemble.cfg`. The actual four-site
native 10+7-year configs are in [`configs/`](configs/). The accepted ABBY
technical pilot and original source inventory are recorded in
[`log/06c1_olmt_ensemble_spinup_extension.md`](log/06c1_olmt_ensemble_spinup_extension.md).
Production preparation, recovery, validation and the 06C3 handoff are in the
chronological [`log/06c2_native_ensemble_preparation.md`](log/06c2_native_ensemble_preparation.md). The
campaign's current operational status is in [`log/CURRENT.md`](log/CURRENT.md);
[`Implementation_Plan.md`](Implementation_Plan.md) holds the scientific and
architectural contract.

## GitHub remote

No remote is configured yet. The owner will create/connect the GitHub repository
and push; commits here are local provenance.
