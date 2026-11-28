# Phase 04B — Time-Coverage & Site-Reuse Correction

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Plan-update SHA:** `620469c17110e1eb5de9af1a2405f4d5ae681cd5` (docs: revise time coverage & single-site reuse contract; plan v0.5)
**Implementation starting SHA:** `620469c…` (branch HEAD; clean tree)
**E3SM reference:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (unchanged)
**Date:** 2026-11-27
**Nature:** code + standalone tests + isolated CPU build. **No ELM simulation.**

## 1. Scope

Implements the approved generalizations from plan v0.5: arbitrary supported
no-leap daily coverage (partial years, nonzero/negative whole-day first offsets,
midnight origin anywhere), Option 2 coverage containment against the initialized
ELM clock, limited layer cleanup, reusable cross-site preparation, and simplified
normalization validation. Preserves the lignin-only intervention, default-OFF
behavior, existing spinup behavior, the CN initialization location, and all
accepted assets. No deferred features were added.

## 2. Files changed

| File | Change |
|---|---|
| `SourceMods/control-efc/src.elm/EfcLigninForcingMod.F90` | Generalized reader; absolute-no-leap-day record mapping (`efc_abs_noleap_day`, origin + first-offset); removed fixed 2,190 / six-year / Jan-1-origin / zero-first-offset / fixed-10 checks; accepts nonzero and negative whole-day first offsets and any midnight origin; new `efc_check_coverage` (Option 2 containment via the clock). |
| `SourceMods/control-efc/src.elm/DecompCascadeCNMod.F90` | Call `efc_check_coverage()` right after `efc_lignin_init` in `init_decompcascade_cn` (CN init location retained). i_litr3 ON/OFF guard unchanged. |
| `SourceMods/control-efc/src.elm/EcosystemDynMod.F90` | Unchanged this task: runtime `get_prev_date → efc_prepare_record → decomp_rate_constants_cn(…,efc_rec)` already correct. |
| `scripts/export_efc_lignin_forcing.py` | Reusable: dates/records/layers derived from source; site/control-case/normalization from source metadata or CLI; de-hardcoded ABBY + personal paths; dropped degenerate-layer rejection; verifies axis identity + source layer ordering; preserves depth coordinate + units; canonical zero-based origin from first source date. |
| `scripts/validate_efc_lignin_forcing.py` | Dynamic records/coverage; dropped mandatory per-layer 0/1 extrema and constant-layer rejection from general validation (kept as optional `--expect-each-layer-01` fixture); kept finite/[0,1]/exact-preservation/provenance; configurable `--python`. |
| `tests/efc/{make_synthetic_efc.py,efc_test_driver.F90,stubs.F90,run_efc_tests.sh}` | Generalized Fortran harness + controllable `elm_time_manager` stub. |
| `tests/efc/efc_site_prep_test.py` (new) | ABBY regression + synthetic JERC second-site reusability test. |

`SourceMods/control-baseline/` untouched; forcing `ABBY_ctrlvertsoc_efc_lignin_optA.nc` unchanged (SHA-256 `650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18`).

## 3. Clock and execution-coverage interpretation

Established from the pinned `elm_time_manager`:
- `get_curr_date` = end-of-step date; at **initialization** the clock current time equals the segment start.
- `get_prev_date` = beginning-of-interval date (ESMF `prevTime`); at the first runtime step it equals the start date (no off-by-one), and it is restart-safe (interval-based, not nstep-based).
- `get_timemgr_defaults(stop_ymd_out=…)` = configured run stop; `get_calendar()` = calendar name (`NO_LEAP`).

**Initialization coverage (Option 2):** `efc_check_coverage` reads the clock **read-only** (`get_curr_date` for segment begin, `stop_ymd` for segment end, `get_calendar` must be `NO_LEAP`). Required coverage is `[segment-begin … (stop_ymd − 1 day)]` because the final physical interval ends at `stop_ymd 00:00` and integrates the day before it — so a run ending `2025-01-01 00:00` requires `2024-12-31`, not a 2025 record. It requires **containment**, allowing unused records before/after; a continuation segment need only cover itself; no manual start/end namelist is added; no clamping/wrapping. `get_curr_date` (not `get_prev_date`) is used at init to avoid the documented init-time off-by-one (`prevTime = start − dt`).

**Runtime selection:** `EcosystemDynNoLeaching1` passes `get_prev_date` (beginning-of-interval) into `efc_prepare_record`, which resolves a 1-based record via the absolute no-leap day index and requires an EXACT `efc_date_keys(rec)` match. Boundaries use the actual configured timestep (the stub exercises two `dtime` values); no hardcoded hour.

Record mapping uses an absolute no-leap day index (`efc_abs_noleap_day`) so any origin and any (nonzero/negative) whole-day first offset decode consistently; `efc_day0` = origin abs-day + first offset.

## 4. Layer and normalization changes

- Layer: retained `file_nlev == model nlevdecomp`; removed the separate `== 10` literal (a `nlev=12` fixture compiles/loads when the model is told `nlevdecomp=12`). Ordered `1 … N` retained; source axis identity and layer ordering verified before canonical indices are assigned; depth coordinate and units preserved. No physical-depth matching against ELM; this does not establish general-grid support.
- Normalization: general validation requires only finite + `[0,1]` + exact preservation; a constant already-normalized layer is accepted; per-layer statistics are reported; the degenerate-layer rejection was removed from the exporter. Known-complete ABBY extrema remain an optional fixture assertion (`--expect-each-layer-01`). No renormalization/clipping/subsetting.

## 5. Test commands and results

Standalone (no ELM run). Compiler: **GNU Fortran (SUSE) 14.3.0**, `-O0 -g -ffree-line-length-none` + `nf-config` netcdf-fortran. Python: `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python` (configurable via `EFC_PY` / `--python`).

```
# Fortran reader/clock + Python site-prep (one entry point):
tests/efc/run_efc_tests.sh      # honors EFC_PY for the Python interpreter
# Python site-prep only:
<python> tests/efc/efc_site_prep_test.py --python <python>
```

Results:

| Suite | Cases | Result |
|---|---|---|
| Fortran reader/clock (`efc_test_driver`) | 38 | 38/38 PASS |
| Site preparation (ABBY regression + synthetic JERC) | 11 checks | all PASS |

Fortran coverage: default-OFF (incl. coverage no-op and unusable path not accessed); valid int/float coverage + sentinel day/layer mapping; nonzero-offset and negative-offset equivalent representations; partial-year start; `nlev=12` matching count (literal-10 removal); constant layer accepted; Option-2 containment (contained_run, partial_year_run, offset_run, short_contained); clock startup / continuation / midnight / year-boundary with two timestep lengths via the production `get_prev_date → efc_prepare_record` path; rejects (verified reason): uncovered begin/end, non-`NO_LEAP` model calendar, bad calendar/units, non-midnight origin, fractional and negative-fractional offsets, duplicate/gap/reorder, scalar dim order, reversed/permuted/fractional layer coord, file/model layer-count mismatch, out-of-range and non-finite values. The former unconditional “short”/“shift” format errors were reclassified: a one-year file is accepted and judged by decoded coverage containment.

Site-prep: ABBY re-export to a temp destination reproduces the accepted product’s scalar/time/depth arrays exactly and passes the validator with the ABBY fixture extrema; a clearly-labeled **synthetic** JERC source (3 years, 8 layers, 2015 origin — not real JERC data) is prepared purely through inputs, its output metadata is JERC (not ABBY), dates/dims come from the source, and it passes general validation without the ABBY extrema assertion.

## 6. Build outcome and executable provenance

Isolated campaign-owned build (distinct from the accepted `efc_control` and prior reference builds):
- CASEROOT: `build/efc_compile_tscorr/ABBY_efc_tscorr_I20TRCNPRDCTCBC`
- EXEROOT: `build/efc_compile_tscorr/bld`; RUNDIR: `build/efc_compile_tscorr/run`
- E3SM source `c5c57db25b68…`; machine `pm-cpu`, compiler `intel`; established Perlmutter CPU build (`case.setup --reset` + `case.build`).
- Result: **MODEL BUILD HAS FINISHED SUCCESSFULLY** (~291 s). The `e3sm.bldlog` shows `EfcLigninForcingMod.F90`, `DecompCascadeCNMod.F90`, and `EcosystemDynMod.F90` compiled from the case `SourceMods/src.elm`; the changed interface and module dependencies resolved; no EFC compile errors; `efcligninforcingmod.mod` produced; executable linked.
- **Executable:** `build/efc_compile_tscorr/bld/e3sm.exe`, 151,454,992 bytes, **SHA-256 `8668f95851d05466f82a5a77fab1112c4a325a1ecd9c39d9486599517beb640b`**.
- No `E3SM_Hu` modification required (`git -C E3SM_Hu status` clean). Accepted `efc_control` executable untouched.

A successful standalone harness and compile are **not** live ELM validation.

## 7. Preservation confirmation

Lignin-only `t_scalar*w_scalar → EFC` substitution for `i_litr3` unchanged (OFF branch verbatim; diff vs baseline = subroutine signature + the single i_litr3 line). `k_l3`, depth/oxygen, timestep conversion, non-lignin rates, `T_SCALAR`/`W_SCALAR` diagnostics, C/N/P accounting, the non-vertical branch, accelerated-spinup code/behavior, and default-OFF all preserved. Baseline SourceMods, the validated forcing, the accepted `efc_control` and original control, `E3SM_Hu`, and OLMT preserved.

## 8. Deferred and remaining validation

Deferred (not added): EFC-plus-spinup abort/spinup-specific behavior, common init restructuring, CENTURY/BeTR/FATES guards, physical-depth matching / vertical remapping / arbitrary-grid support, regional/global mapping, other calendars, online coupling, GPU, PPE, missing-value handling, new normalization algorithms, production subsetting. Existing finite-value checks retained.

**Remaining runtime validation (next phase, separately approved):** matched **EFC-OFF equivalence** against the accepted `efc_control` from the same 2019 restart / forcing / corrected DATM alignment / startup initialization (bitwise where the build permits), **followed by** the short **EFC-ON pilot**, then the historical treatment. No ELM run was performed in this task.
