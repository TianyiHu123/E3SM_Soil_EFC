# Phase 06A — campaign-plan update and PPE2 inventory

**Date:** 2026-11-29  
**Campaign HEAD before this note:** `94418dec5fddb767749c3b352190fd0836629deb`  
**Plan revision:** `Implementation_Plan.md` v0.6  
**Scope:** documentation and a read-only PPE2 inventory. No model run. No OLMT code change in this commit.

This note is an operational record. The stable scientific/architectural decisions live in `Implementation_Plan.md` v0.6.

## Revised sequence (plan §6)

- **Parallel Track A** (`efc-model-refactor`, other session): ensemble handling, lignin-only production, two-pass raw prediction, frozen shared-reference normalization, exporter-ready member products.
- **Phase 06A:** this plan update and inventory.
- **Phase 06B:** OLMT single-case EFC OFF/ON, compact logging, default-case reproduction.
- **Joined Phase 06C:** exporter metadata passthrough, member exports, minimal `member_id`/`finidat`/`efc_lignin_file` mapping, OLMT ensemble external initialization, small paired OFF/ON pilot.
- **Phase 06D:** full EFC ensemble production and output-format validation.

The campaign ends with compatible ELM outputs. Surrogate and MCMC remain out of scope.

This session owns the campaign plan and OLMT single-case work. It does not edit `efc-model-refactor` and does not wait for Track A ensemble products.

## PPE2 inventory (read-only)

Source root: `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/`.

Completed spinup C/N preprocessing was **not** redone.

| Item | Location / finding |
|---|---|
| Parameter list | `params/NEON_ppe2_vertc_parmfile` — 18 parameters (`k_l1`–`k_s4`, `k_frag`, `rf_*`, `act25`, `leaf_long`, `leafcn`, `frootcn`) |
| Sample matrix | `params/sobol18_1024.txt` — 1024 scrambled Sobol rows, seed 2026, `n_log2=10`; metadata `params/sobol18_1024_meta.json` |
| CN / k_s4 constraints | recorded in the metadata (CN: `frootcn` conditional on `leafcn`; k_s4 log-uniform conditional on `k_s3`) |
| Sites | ABBY, JERC, OSBS, SOAP |
| ABBY case settings | `ABBY/config/ABBY_ppe2_vertc.cfg`: CNP/RD/CTC, `use_vertsoilc=.true.`, `use_nofire=.true.`, `clm_params_c211124.nc`, `nyears_trans=7`, `trans_startyear=2018`, `parm_list` + `ensemble_file` above, `nsamples=1024` |
| Member IDs | OLMT `g00001`–`g01024` (preserve these original PPE2 IDs) |
| Member population | 1024 transient + 1024 final-spinup directories per site under `*/UQ/` |

### Member 2019 restart availability

Inspected `g00001` on all four sites (pattern is uniform):

- Transient (`I20TRCNPRDCTCBC`): ELM restart at **2025-01-01** only. No `elm.r.2019-01-01`. History files exist for 2018–2025 (PPE2 trans starts 2018).
- Final spinup (`I1850CNPRDCTCBC`): ELM restart at **0201-01-01** (1024 members).

A native 2019 `finidat` matching the default-case 2019–2024 execution window is **not** present in the PPE2 tree. Ensemble preparation will need a **native-bridge replay** (or an explicitly documented alternative start date) to obtain member-specific 2019 ELM restarts. That work belongs to ensemble preparation / Phase 06C. It does **not** block Phase 06B default-case OLMT OFF/ON.

The detailed EFC-driver inventory for Track A products remains with the parallel upstream session.

## Phase 06B ownership (this session, after this commit)

Implement OLMT `[efc]` sidecar generation and compact `e3sm_error.txt` logging; create isolated `efc_off_06b` / `efc_on_06b` ABBY historical cases through OLMT; run and compare against Phase 04C OFF and Phase 05 ON. Stop before joined Phase 06C.
