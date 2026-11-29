# Phase 06B — OLMT single-case EFC OFF/ON validation

**Date:** 2026-11-29  
**Campaign plan:** `Implementation_Plan.md` v0.6 (`5dc5348`)  
**OLMT:** `elm-olmt-efc` `feature/pmcpu-efc` `d25b76ae2610c88fb95118ab1ac8b4dec7ccce5b` (sidecar/logging `d501fcc`; STOP_N alignment `d25b76a`)  
**E3SM:** `/global/homes/t/tianyihu/E3SM_Hu` `c5c57db25b68d8bc87e28f1ff60e6e849939af67` (unchanged)  
**Verdict:** **PASS** — exact scientific-array agreement of OLMT OFF vs Phase 04C OFF and OLMT ON vs Phase 05 ON.

This is the operational record. Code changes live in the OLMT commits above; do not treat this note as a patch log.

## What was implemented

OLMT now reads an explicit `[efc]` section (`use_efc_lignin`, `efc_lignin_file`), stores the resolved settings on the case object, and stages standalone `<RUNDIR>/efc_lignin.nml` (`&efc_lignin_inparm`) after the run directory exists. A durable copy in the case directory is restaged after `preview_namelists` in the generated launcher. Settings are not forwarded as `user_nl_elm`. No `[efc]` section and explicit OFF both write OFF (no NetCDF path) and overwrite a stale ON sidecar. Explicit ON requires an existing forcing file. The ensemble + external-initialization guard is unchanged.

Single-case launchers discard executable stdout and filter only `PIO: WARNING` from stderr into `e3sm_error.txt`. PID wait and skip-postprocessing-on-failure are unchanged. Ensemble launch uses the same log name.

A trans-only prepare (`nyears_ad=0`, `nyears_final=0`) initially inherited `STOP_N=0` because AD nyears was still appended. That was corrected in `d25b76a` and the OFF case was deleted and re-prepared before any production submit.

## Cases (OLMT-created, not cloned)

| | OFF | ON |
|---|---|---|
| Config | `configs/ABBY_efc_off_06b.cfg` | `configs/ABBY_efc_on_06b.cfg` |
| Caseroot | `case/ABBY/efc_off_06b/ABBY_efc_off_06b_I20TRCNPRDCTCBC` | `case/ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC` |
| Rundir | `ABBY/efc_off_06b/ABBY_efc_off_06b_I20TRCNPRDCTCBC/run` | `ABBY/efc_on_06b/ABBY_efc_on_06b_I20TRCNPRDCTCBC/run` |
| Launcher snapshot | `scripts/run_abby_efc_off_06b.slurm` | `scripts/run_abby_efc_on_06b.slurm` |
| Job | `62219342` COMPLETED 0:0, 00:04:09 (e3sm.exe 00:02:22) | `62219343` COMPLETED 0:0, 00:04:08 (e3sm.exe 00:02:52) |
| Sidecar | `use_efc_lignin=.false.` (no file path) | `.true.` + frozen Option A path |

Effective configuration matched the accepted pair: `I20TRCNPRDCTCBC`, `RUN_TYPE=startup`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2019-01-01`, `STOP_N=6 nyears` → 2025-01-01, `REST_N=1`, `RESUBMIT=0`, `ATM_NCPL=24`, `dtime=3600`, DATM `yearAlign/yearFirst/yearLast=2018/2018/2024` (model 2019 opened `2019-01.nc`; last data `2024-12.nc`), `hist_mfilt=1,8760` `hist_nhtfrq=-8760,-1`, `use_vertsoilc=.true.`, `use_nofire=.true.`, `clm_params_c211124.nc`, accepted 2019 finidat, control-efc SourceMods via `SourceMods/control-efc/` (parent of `src.elm`), reused EFC-capable executable. No `RUN_REF*` production path; no AD/final-spinup jobs.

## Identities (verified)

| Asset | SHA-256 |
|---|---|
| `build/efc_compile_followup/bld/e3sm.exe` | `0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d` |
| 2019 ELM finidat | `07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f` |
| Frozen EFC input (ON only) | `650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18` |

## Comparison

Helper: `scripts/validate_olmt_06b.py` (reuses `scripts/compare_efc_off_04c.py` and `scripts/efc_hist_lib.py`). Summary: `log/06b_comparison_summary.json`.

| Check | Result |
|---|---|
| Physical hourly coverage (time_bounds) | 52,560 / 52,560 OFF and ON; one init-boundary record ending 2019-01-01 |
| h0 | 7 files 2019–2025; 6 physical annual means; no 2018 files; calendar `noleap` |
| OLMT OFF vs 04C OFF history | exact (`max_abs=0`, `n_diff=0`) for required h0/h1 arrays |
| OLMT OFF vs 04C OFF restart | 2025-01-01 exact; 2020–2024 04C restarts were never retained (`ref_absent`); 06B OFF did write annual restarts |
| OLMT ON vs 05 ON history | exact (`max_abs=0`, `n_diff=0`) |
| OLMT ON vs 05 ON restarts | 2020 through 2025 exact |
| Compact logging | `e3sm_error.txt` present (empty after PIO filter); no `e3sm_log.txt`; component logs retained; `srun`/e3sm.exe exit 0:0 |
| Termination | `SUCCESSFUL TERMINATION OF CPL7-e3sm` in `cpl.log` both cases |
| EFC activation | sidecar identity as above; Fortran `write(*,*)` banners are on discarded stdout under compact logging; activation is confirmed by sidecar + exact ON/OFF scientific agreement |

Default-OFF without an `[efc]` section is covered by OLMT unit tests (`tests/test_efc_singlecase_06b.py`); no extra spinup run was performed.

## Remaining / not in this phase

- Ensemble external initialization remains unsupported (guard kept).
- PPE2 members still lack native 2019 `finidat` files; a native-bridge replay is an ensemble-prep item (`log/06a_plan_update.md`), not a 06B blocker.
- Joined Phase 06C (exporter metadata, member mapping, ensemble pilot) is **not** started.
- Surrogate/MCMC remain out of campaign scope.
