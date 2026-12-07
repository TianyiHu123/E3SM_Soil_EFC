# Four-site EFC-Lignin Integration Campaign

Offline, one-way coupling of microbial **Enzyme Functional Class (EFC)** lignin
predictions into the E3SM Land Model (ELM) soil decomposition cascade, at the
NEON **ABBY, JERC, OSBS, and SOAP** sites on NERSC Perlmutter (CPU).

## Scientific purpose

Evaluate whether a prescribed, per-layer min–max-normalized EFC-lignin relative
abundance (Option A) can replace the temperature × moisture environmental
multiplier (`t_scalar * w_scalar`) for the **lignin litter and soil decomposition pools**
(`k_l3`, `i_litr3`; `k_s3`, `i_soil3`) in ELM, while retaining the existing depth and oxygen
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
(`SourceMods/control-efc/` for the original LITR3-only study and
`SourceMods/control-efc-l3s3/` for selected LITR3+SOIL3 ensemble production),
keeping `E3SM_Hu` unchanged.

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
  control-efc/src.elm/       Accepted original LITR3-only EFC profile
  control-efc-l3s3/src.elm/  Accepted LITR3+SOIL3 production profile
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
Production preparation, recovery, and validation are in the chronological
[`log/06c2_native_ensemble_preparation.md`](log/06c2_native_ensemble_preparation.md).
The verified native handoff and future combined EFC artifact contract are in
[`log/06c3a_upstream_handoff.md`](log/06c3a_upstream_handoff.md). The
campaign's current operational status is in [`log/CURRENT.md`](log/CURRENT.md);
[`Implementation_Plan.md`](Implementation_Plan.md) holds the scientific and
architectural contract.

## Four-site ensemble EFC forcing preparation

The campaign-side [06C3-C helper](scripts/prepare_06c3c_ensemble_forcing.py)
consumes each accepted combined normalized member product and its frozen joint
site reference. It writes one 50-year spinup file and one complete historical
file per original `(site, member_id)`. The source predictor dates, joint
normalization period, and ELM execution dates remain distinct. The helper
repeats the five-year spinup prediction sequence ten times on actual
0201–0250 noleap dates; it copies the entire historical prediction slice onto
that site's accepted historical dates. It performs no inference,
renormalization, clipping, or smoothing. The generic single-case exporter and
[frozen ABBY forcing](efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc)
retain their original coverage and values.

For each site, the historical start and duration come from its accepted native
`[run_lengths]` config. The helper cross-checks them against the 06C2 schedule,
06C3-A physical source window, 06C3-B phase slice, year map and decoded
normalized dates. Filenames and day counts are derived from the validated
site window; the current four sites happen to cover 2018–2024 (2,555 noleap
days). A different period requires its own compatible, accepted combined
upstream product and reference. Conflicts fail before export.

Use a **fresh** versioned attempt under
`efc-prediction/ensemble/06c3c_joint_v1/{test|operational}/attemptN/`.
Run `preflight`, then `init --kind ... --attempt-root ...` once. The
[site worker](scripts/run_06c3c_site.sh) runs `export-site` and the separate
`validate-site` readback in order on a compute node. For a pilot, pass ordered
original IDs with `--members` to both commands and use `--kind test`; a full
operational site requires all 1,024 original rows. After all four operational
site validations and recorded Slurm outcomes, run `finalize --kind operational
--attempt-root ...` to publish the four-site root summary. The exact
commands, attempt, source hashes and results are in
[`log/06c3c_ensemble_forcing_preparation.md`](log/06c3c_ensemble_forcing_preparation.md).

Each accepted site has a byte-identical `manifest/shared_reference.json`, an
ordered `manifest/forcing_members.csv`, independently reopened
`manifest/forcing_index.jsonl`, and `manifest/validation_summary.json`.
Files live in `members/gNNNNN/` as
`efc_lignin_spinup_0201_0250.nc` and a historical filename derived from the
site's actual start/end years. The CSV supplies immutable absolute paths and
checksums for later OLMT stage selection; it is not a runtime directory copy.
The root `forcing_summary.json` is published last. Existing differing files
are refused. A failed attempt retains its logs and partial files; with the
same verified inputs, missing member files can be generated in place while
existing files undergo exact provenance, calendar and value validation.
Use a fresh attempt for any changed input or implementation.

## Member/stage EFC ensemble interface

The 06C4 OLMT `[efc] mode = member_manifest` setting consumes each site's
accepted `manifest/forcing_members.csv` by original member ID and sample row.
It selects that member's spinup or historical absolute NetCDF path by case
stage, checks the accepted CSV SHA-256, and leaves all forcing files read-only.
The independent original 0201 checkpoint manifest remains in
`06c2_native/<site>/manifest/<site>_final_0201.csv`; it supplies the branch
state, while the PPE2 parameter list and 1,024-row matrix still supply each
member's parameter values. See the four-site production-style config examples
in [`configs/`](configs/) and the OLMT worktree guide at
`examples/README_external_final_branch_ensemble.md`
for the interface, preparation, annual-only spinup and dependent historical
workflow. The isolated 06D production sibling is
`NEON_ppe2_vertc_efc_l3s3`; the bounded 06C4 ABBY model pilot uses a separate
`NEON_ppe2_vertc_efc_l3s3_pilot/attemptN` sibling.
The actual `attempt1` two-member validation, including its bounded OLMT
postprocessing recovery, independent rate/C/N/history metrics and resource
measurements, is in
[`log/06c4_olmt_efc_ensemble_integration.md`](log/06c4_olmt_efc_ensemble_integration.md)
and its compact index
[`log/06c4_pilot_validation.json`](log/06c4_pilot_validation.json).
Full 06C4 model and validation artifacts remain in the isolated scratch pilot root.

## Phase 06D production quick start and recovery

The current chronological status, exact job IDs, hashes and gate results are in
[`log/06d_efc_ensemble_production.md`](log/06d_efc_ensemble_production.md).
The accepted four-site handoff is indexed by
[`log/06d_completion_summary.json`](log/06d_completion_summary.json), which
points to the independent scratch root manifest and four compatible terminal
C/N products. All 4,096 original members and both stages passed acceptance;
the owner has not pushed these local commits.
The four curated production configs are `configs/<site>_ppe2_vertc_efc_l3s3.cfg` for
ABBY, JERC, OSBS and SOAP. The original `.example.cfg` files remain accepted
preparation evidence. The production root has direct
`<site>/UQ/<case>/gNNNNN` member paths; it does not use the 06C4 pilot cases.

Preparation is one site at a time on shared compute using
`scripts/prepare_06d_site.py --root <production-root> --site <site>`; it invokes
OLMT `elm_olmt_Tianyi.py --config <executed-site-cfg> --prepare-only` exactly
once, copies full prepared pickles, and audits both cases. Do not invoke normal
OLMT mode again on populated targets. ABBY's two annual-only readiness members
use `scripts/stage_06d_readiness.py` and a retained shared launcher; after its
independent `scripts/validate_06d_efc.py --mode readiness` gate passes,
`scripts/restore_06d_full_pickle.py` restores the exact full manager pickle and
proves which two members `--resume_strict` retains. The initial ABBY prepared
audit parser incident and read-only retry are documented in the 06D report.

After all four prepared audits pass, `scripts/submit_06d_pair.py --site <site>`
checks each full pickle and effective six-hour regular-QOS launcher, submits the
final job, records its ID, then submits historical with `afterok:<final-id>`.
ABBY uses its retained `--resume_strict` final launcher; the other sites start
fresh. Validate each completed site independently with
`scripts/validate_06d_efc.py --mode full`, including two frozen-forcing-selected
historical rate members from `scripts/select_06d_rate_members.py`. Only after
full site acceptance, `scripts/preprocess_06d_cn.py` writes the compatible
terminal 0251 soil C/N product under the new root. The four-site summary is
published last by `scripts/summarize_06d_production.py`.

For downstream processing, each accepted site's `manifest/full_validation/validated_members.jsonl`
is ordered by original PPE2 sample row. Its `sample_row` and `member_id` map to
the same numbered `member` row in `spinup_preprocessing/<site>/<site>_spinup_preprocessing.nc`;
`final_terminal.elm.r` identifies the new 0251 stock source,
`historical_run_dir` identifies the member simulation, and
`historical_products` maps all 37 variables to paths and physical-hour coverage.
The site `manifest/cn_summary.json` and root `manifest/production_summary.json`
retain the accepted file hashes. These manifests are published only after the
independent gates pass.

For a final-stage failure, preserve the attempt and check completed member
sidecars, terminal states, reader evidence and inputs before same-input
`--resume_strict`; use OLMT `--postproc_only` when all ELM steps completed and
only postprocessing failed. Historical model-step partial failures require
owner review; do not use final-stage resume there. The [current OLMT
external-final-branch guide](https://github.com/TianyiHu123/elm-olmt/blob/feature/pmcpu-efc/examples/README_external_final_branch_ensemble.md)
documents the member/stage interface and annual-only controls. No surrogate
training or calibration is part of 06D.

## Phase 06D-A historical pickle handoff

The opt-in 06D-A amendment reconstructs the four historical manager pickle
`output` dictionaries from the accepted member products. The canonical
downstream inputs are
`/pscratch/sd/t/tianyihu/elm-olmt-efc/pklfiles/<site>_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl`
for `ABBY`, `JERC`, `OSBS` and `SOAP`; their original metadata-only bytes are
preserved in the amendment root under
`input_metadata/<site>_original_metadata_only.pkl`. The matching terminal
C/N inputs remain
`NEON_ppe2_vertc_efc_l3s3/spinup_preprocessing/<site>/<site>_spinup_preprocessing.nc`.
See [`log/06da_historical_pickle_reconstruction.md`](log/06da_historical_pickle_reconstruction.md)
and [`log/06da_pickle_reconstruction_summary.json`](log/06da_pickle_reconstruction_summary.json)
for the exact paths, checksums, jobs and independent validation.

Each enriched pickle carries the original 1,024 ordered members and 18-parameter
matrix, 37 float64 hourly `(61320,1024)` arrays, and a 61,320-entry fractional
year `taxis`. The standalone OLMT utility applies the original PPE2 direct
variable index and unit conversions; the actual Iter019 source adapter consumes
GPP and SR in gC/m^2/day with model window `[720,61320)`. The legacy aggregate
sequence includes the native hour `2017-12-31 23:00→2018-01-01 00:00`, then
the first 61,319 accepted product hours. Its `taxis` labels are one hour later
than the physical interval starts. The accepted member NetCDFs still contain
their full physical 2018–2024 window and are unchanged. This convention is
retained for original PPE2 pickle compatibility and is explicit in the 06D-A
reports. Phase 06D's metadata-only validation remains the original production
gate; 06D-A has its own independent all-value and consumer gates.

## Repositories

Campaign: [E3SM_Soil_EFC](https://github.com/TianyiHu123/E3SM_Soil_EFC).
OLMT: [elm-olmt](https://github.com/TianyiHu123/elm-olmt).
Upstream predictor: [efc-model-refactor](https://github.com/TianyiHu123/efc-model-refactor).
The owner pushes local commits.
