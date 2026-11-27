# Phase 04B Correction — EFC Timestep Alignment & Coordinate Validation

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting commit:** `37c3f471c62affaff9eb725a8115aefc998aa9ee` (reviewed Phase 04B)
**E3SM reference:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (unchanged)
**Date:** 2026-11-27
**Scope:** code corrections + standalone tests + E3SM compile + report + commit. **No ELM simulation.**

This report supplements the original `log/04b_efc_implementation.md` (kept as the historical record). It supersedes the specific statements noted in §9.

## 1. What the review required and what changed

Five corrections, all within `SourceMods/control-efc/src.elm/` (no `E3SM_Hu` edits):

1. **Timestep→day mapping.** The reviewed code used the `timeinfoMod` date (`get_curr_date`, the **end** of the current timestep), so at the normal endpoint `2025-01-01 00:00` it would request record 2191. Corrected to use the **beginning-of-interval** date via `elm_time_manager::get_prev_date` (ESMF `prevTime`), resolved on the host before the decomposition call.
2. **Time-coordinate validation before integer conversion.** The reviewed reader loaded `time` into an integer array first. Corrected to read `time` as `real(r8)`, check finiteness and whole-day integrality, then convert.
3. **Dimension/layer-coordinate validation.** Added scalar rank + dimension-ID + order checks, `time`/`levdcmp` 1-D coordinate association checks, and `levdcmp` values validated as `1..10` in order (read as real, reject fractional/reversed/permuted).
4. **Tests** rewritten to exercise the corrected production helpers (`efc_prepare_record`, the reader) with meaningful timestep and coordinate cases.
5. **Rebuilt** the independent EFC executable in a distinct correction build root.

The obsolete negative-rate sentinel and the deferred-error mechanism
(`efc_runtime_error`, `efc_bad_date_key`, `efc_check_runtime_error`,
`efc_scalar_is_available`) were **removed**; there is now a single host-side
date-validation path.

## 2. Files changed

| File | Change |
|---|---|
| `EfcLigninForcingMod.F90` | Rewritten reader: real-valued time read + pre-conversion validation; strict `days since YYYY-01-01 00:00:00` parse rejecting nonzero reference time-of-day/malformed separators/trailing garbage; scalar rank + `(levdcmp,time)` dim-order + coordinate-association checks; `levdcmp` values `1..10` validated as real; new public host helper `efc_prepare_record(yr,mon,day,rec)` that resolves + date-matches the record and aborts on mismatch/out-of-range; removed sentinel/deferred-error API. |
| `DecompCascadeCNMod.F90` | `decomp_rate_constants_cn` gains `integer, intent(in) :: efc_rec`; in-routine date lookup + sentinel removed; `i_litr3` ON branch uses `efc_lignin_scalar(j,efc_rec)` directly; OFF branch unchanged verbatim. |
| `EcosystemDynMod.F90` | In `EcosystemDynNoLeaching1`, when EFC is ON, call `get_prev_date` then `efc_prepare_record` on the host, and pass the validated `efc_rec` into `decomp_rate_constants_cn`. Removed the old `efc_check_runtime_error` call. |
| `tests/efc/*` | Synthetic generator + driver + runner rewritten for the corrected API and new cases. |
| `configs/efc_lignin.{OFF,ON}.nml` | Unchanged. |

`SourceMods/control-baseline/` unchanged. Diff of `DecompCascadeCNMod.F90` vs baseline removes exactly two lines (the subroutine signature, now with `efc_rec`, and the single `i_litr3` line, now guarded); the OFF `i_litr3` expression is present verbatim.

## 3. Timestep convention and startup handling

Each daily EFC value applies over `[day 00:00, next day 00:00)`. The forcing day
is the **beginning of the timestep's physical interval**, obtained from
`get_prev_date` (`prevTime`). Verified against the pinned source: `get_curr_date`
returns the end-of-step date; `get_prev_date` returns "date components valid at
beginning of current timestep". Because ELM startup sets the clock at the start
date, `prevTime` at the initial step equals the start date — so **no unconditional
`-1 timestep` is applied**, and 2019 forcing is correctly selected at the 2019
start (not 2018). The mapping is interval-based, hence restart-safe. ABBY runs at
`ATM_NCPL=24` (hourly `dtime=3600 s`), which divides the day evenly, so no step
spans an internal midnight; interpolation is not required.

Behavior table (all verified by tests, §6):

| Situation | Record |
|---|---|
| Startup initial step `2019-01-01 00:00` | 1 |
| Ordinary / midnight-ending step within Jan 1 | Jan 1 (1) |
| Step ending `2020-01-01 00:00` | Dec 31 2019 (365) |
| First interval of 2020 | Jan 1 2020 (366) |
| Final interval ending `2025-01-01 00:00` | Dec 31 2024 (2190) |
| First interval beyond forcing (begin `2025-01-01`) | explicit abort |
| Resumed interval after continuation | same record as uninterrupted |

## 4. Host-side record-validation approach

`efc_prepare_record(yr,mon,day,rec)` (host, called from the `EcosystemDyn`
override, inside the clump loop with a **local** `efc_rec` — no shared mutable
state): when OFF returns `rec=0` (no forcing use); when ON computes the arithmetic
candidate `rec`, bounds-checks `1≤rec≤2190`, and requires
`efc_date_keys(rec) == YYYYMMDD(begin-interval date)` — the decoded NetCDF date is
authoritative. On out-of-range or mismatch it calls `endrun` (host, before the
rate calculation). No clamping, no sentinel. The decomposition routine
(`!$acc routine seq`) only indexes `efc_lignin_scalar(j,efc_rec)`; no I/O.

## 5. Time-coordinate, dimension, and layer checks

Added/strengthened in `efc_lignin_init`:

- `time` read as `real(r8)`; per-record finiteness and whole-day integrality (`|off−anint(off)|≤1e-6`) checked **before** `nint`; then contiguous `0..N-1` (catches negative, fractional, gaps, duplicates, shifts, reorder).
- strict units parse: must begin `days since`, date separators at fixed positions, numeric fields, optional time-of-day must parse and equal `00:00:00` (nonzero reference rejected); reference must be `YYYY-01-01`.
- calendar `noleap`/`365_day`; no Feb 29; strictly increasing/unique keys; coverage `2019-01-01..2024-12-31`; exactly 2190 records.
- scalar rank 2; Fortran dim order exactly `(levdcmp,time)` by dimension ID; `time` and `levdcmp` are 1-D coordinates on their respective dimensions; layer count 10; `levdcmp` values exactly `1..10` in order (read as real; fractional/reversed/permuted rejected).
- values finite and in `[0,1]`; copied exactly (no renorm/interpolation).

The misleading first/last-date "dimension-order sentinel" comment from the
reviewed code was removed; dimension order is now checked by dimension ID, and the
day/layer value sentinels live in the tests.

## 6. Test results

Standalone harness `tests/efc/run_efc_tests.sh` compiles the **real**
`EfcLigninForcingMod.F90` against minimal ELM-dependency stubs
(`shr_kind_mod`, `shr_log_mod`, `abortutils::endrun` → `error stop`) and a driver,
using synthetic NetCDF (per-day/per-layer sentinels). Timestep cases call the real
`efc_prepare_record` with beginning-of-interval dates (the values production
`get_prev_date` returns). Compiler: **GNU Fortran (SUSE) 14.3.0**; flags
`-O0 -g -ffree-line-length-none` + `nf-config` netcdf-fortran include/libs. Each
case runs as a separate process; reject cases verified to abort **for the intended
reason** (ENDRUN message inspected). **These are standalone unit tests, not ELM
execution.**

| Group | Cases | Result |
|---|---|---|
| Config/retained (D) | off_missing, off_explicit_unusable, malformed_nml, on_empty_path, on_missing_file | 5/5 |
| Valid + timestep (A,C) | valid, valid_float (header, date keys, startup→1, 365, 366, no-leap 2020/2024 Feb→Mar, 2190, continuation, sentinel values) | 2/2 |
| Endpoint (A) | endpoint_2025 (begin-interval 2025-01-01 aborts, no clamp) | 1/1 |
| Time coord (B) | badcal, badunits, nonmidnight, frac, negfrac, dup, shift, short | 8/8 |
| Dims/layers (C) | dimorder, levrev, levperm, levfrac, badlev | 5/5 |
| Values (retained) | range, nan | 2/2 |
| **Total** | | **23/23 PASS** |

Reject reasons confirmed, e.g. `frac`/`negfrac`→"time offsets must be whole days"
(before int conversion), `nonmidnight`→"time reference must be midnight",
`dimorder`→"scalar dimension order unexpected", `levrev`/`levperm`/`levfrac`→
"levdcmp coordinate must be 1..10 in order", `endpoint_2025`→"model date outside
validated forcing coverage". The real production forcing was also validated by the
corrected reader (2190×10, 2019–2024, `[0,1]`, 2019-01-01→rec 1, 2024-12-31→rec
2190) with its SHA-256 unchanged.

## 7. Missing-value metadata — excluded by owner decision

Per the owner's explicit decision, no `_FillValue`/`missing_value` handling,
masking, imputation, or missing-value fixtures were added. The existing finite and
`[0,1]` range validation are retained.

## 8. Build result and provenance

Fresh clone in a distinct correction build root with distinct paths (verified ≠
the accepted `efc_control`):

- CASEROOT: `build/efc_compile_correction/ABBY_efc_build_corr_I20TRCNPRDCTCBC`
- EXEROOT: `build/efc_compile_correction/bld`
- RUNDIR: `build/efc_compile_correction/run`

`case.setup --reset` + `case.build` → **MODEL BUILD HAS FINISHED SUCCESSFULLY**
(~263 s). The `e3sm.bldlog` confirms `EfcLigninForcingMod.F90`,
`DecompCascadeCNMod.F90`, and `EcosystemDynMod.F90` compiled from the case
`SourceMods/src.elm`; the changed `decomp_rate_constants_cn` interface and module
dependencies resolved; no EFC compile errors; `efcligninforcingmod.mod` produced;
the executable linked.

- **Executable:** `build/efc_compile_correction/bld/e3sm.exe`
- **Size:** 151,450,264 bytes
- **SHA-256:** `680e0bf114cf30cf27e66f21a4ac9ea0dc4fa933c0aa6393c7a25a90f1fdf089`

No `E3SM_Hu` modification required (`git -C E3SM_Hu status` clean). The only caller
of `decomp_rate_constants_cn` in the tree is `EcosystemDynMod` (now overridden);
`CNEcosystemDynBetrMod` and `SoilLittDecompMod` import the name but do not call it,
so the interface change needs no further SourceMods.

## 9. Preservation and superseded statements

Preserved and verified unchanged: the forcing `ABBY_ctrlvertsoc_efc_lignin_optA.nc`
(SHA-256 `650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18`),
`SourceMods/control-baseline/`, the accepted `efc_control` case/exe/outputs/restart,
`E3SM_Hu`, and OLMT.

Supersedes in `log/04b_efc_implementation.md`:
- the runtime date selection "from `timeinfoMod` (end-of-step)" → now beginning-of-interval via `get_prev_date`;
- the `-1` sentinel + `efc_check_runtime_error` deferred mechanism → replaced by a single host-side precheck in `efc_prepare_record`;
- the first/last-date "dimension-order sentinel" description → replaced by dimension-ID/order + `levdcmp` coordinate checks;
- the integer-first time read → real-first, validate-then-convert;
- the earlier executable SHA (`088ceab8…`) is superseded by the corrected `680e0bf1…`.

## 10. Remaining limitations and readiness

- No ELM run this phase; the ON path and `efc_prepare_record` are exercised only via the standalone harness, not a live timestep loop. The EFC-OFF equivalence regression (next, separately approved) will confirm the OFF path is bitwise-identical to `efc_control`.
- Single-site single-column design (interface preserves a per-column extension).
- `!$acc` directives mirror `timeinfoMod`; inert on this CPU build; GPU validation remains out of scope.
- Assumes calendar-day-aligned timesteps (true for ABBY hourly cadence); steps spanning an internal midnight are not handled (not required here).

**Readiness:** the corrected EFC-capable executable exists and is independent of
`efc_control`; the implementation is ready for the EFC-OFF equivalence regression.
**Not started here.**
