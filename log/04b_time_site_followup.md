# Phase 04B — Follow-up: Initialized-Clock Access & Forcing Validation

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting SHA:** `36754b6f9193f9655a09ab9e184e400ad8a99f42` (reviewed)
**Governing plan:** `Implementation_Plan.md` v0.5 (`620469c…`)
**E3SM reference:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (unchanged)
**Date:** 2026-11-27
**Nature:** code + standalone tests (incl. pinned ESMF backend) + isolated CPU build. **No ELM simulation.**

## 0. Superseded claims

This report **supersedes** two incorrect statements in `log/04b_time_site_correction.md`:

1. That `get_timemgr_defaults` was usable from the initialized EFC coverage path. It is **not**: the pinned routine calls `shr_sys_abort` once `timemgr_init`/`timemgr_restart` has run (`elm_time_manager.F90`, `if (timemgr_set) call shr_sys_abort(...)`). The coverage check now reads the **actual initialized clock** via `get_clock` + ESMF.
2. That an unconditional `get_prev_date` already handled the initial startup correctly. It does not in general: at the initialization-time call (nstep==0) `prevTime` can precede the start. The production path now selects the startup date at `is_first_step()` and uses `get_prev_date` only post-advance.

The prior report is retained as provenance; this one documents the corrected behavior.

## 1. Reviewed failures reproduced

- **Forbidden post-init defaults:** the clock-conformity adapter mirrors the pinned restriction (`get_timemgr_defaults` aborts after init). Case `forbidden_defaults` calls it and the adapter aborts with a `FORBIDDEN` diagnostic; the corrected coverage path never calls it (all other coverage cases pass without triggering it).
- **Startup off-by-one:** case `initial_step_zero` asserts `is_first_step()` is true at nstep==0 and that `efc_forcing_date` returns the **start date** via the `is_first_step` branch (equal to `get_start_date`), i.e. not a blind `get_prev_date`. Establishes the helper does not depend on step-0 `prevTime`.

## 2. Clock interpretation (Stage A)

- **Shared helper `efc_forcing_date(yr,mon,day)`** (production, used by BOTH init coverage and runtime): `is_first_step()` → `get_start_date` (startup, nstep==0); else `get_prev_date` (beginning-of-interval; correct for ordinary steps and for restart continuation, where `timemgr_restart` has already advanced the clock once before initialization returns). `EcosystemDynNoLeaching1` now calls this helper, not raw `get_prev_date`.
- **Coverage (`efc_check_coverage`, Option 2):** reads the ACTUAL initialized clock via `get_clock` into a temporary `ESMF_Clock` (created with valid seed times, then overwritten by `get_clock`; destroyed afterwards; the live clock is only read, never advanced/modified). The final required day is the **beginning of the final physical interval = `stopTime − timeStep`** (read from the clock), correct for midnight and non-midnight stops and for runs whose stop was computed from an elapsed duration. No fixed day/hour is subtracted. Segment begin uses the shared helper. Reversed bounds are now an **explicit** diagnostic (the former `rec_end = rec_begin` silent repair was removed). The immediate OFF early-return is retained (no clock/forcing inspection when disabled). Model calendar must be `NO_LEAP`.

## 3. Forcing validation (Stage B)

- **B1 (reader):** month-specific no-leap date validation (`efc_valid_noleap_date`) rejects invalid origins such as April 31 and Feb 29 before absolute-day conversion; strict units grammar rejects trailing text / timezone suffixes after `HH:MM:SS` (only exact midnight `HH:MM:SS` or bare date accepted); whole-day offsets validated before integer conversion; arbitrary valid origins and nonzero/negative whole-day first offsets preserved.
- **B2 (Python validator):** Feb-28 boundary fixed — a file ending on Feb 28 does not require a Mar 1 record; decoded **instants (date + time-of-day)** are compared to the source (a noon-origin product can no longer pass on y/m/d alone) and the output is asserted midnight-aligned; repeatability now also compares `time` units + calendar and the metadata includes `normalization_period`; `--expect-each-layer-01` remains the exporter-/ABBY-specific extrema assertion, distinct from general validation.
- **B3 (exporter):** depth and layer coordinates must belong to the scalar variable's actual layer dimension; the layer coordinate is validated as the established `1..N` convention using float differences (no unsigned-integer subtraction wrap); reversed/permuted/wrong-dimension coordinates are rejected; depth values and units are preserved. Fixtures: reversed **unsigned** layer coordinate and an equal-length coordinate on the wrong dimension.
- **B4 (templates/provenance):** `configs/efc_lignin.ABBY.ON.nml` (ABBY example, real path), `configs/efc_lignin.TEMPLATE.ON.nml` (generic, **no active ABBY default** — placeholder path), and `configs/README_efc_staging.md` (preparation + staging). The ambiguous `efc_lignin.ON.nml` was removed. The runner honors `EFC_PY` (and `EFC_ESMF_MK`). The `prediction_period` normalization assumption was removed: the normalization **reference period** must be explicit (source header or `--normalization-period`; ABBY passes `2019-2024`), and it is recorded in output provenance and checked in repeatability. The unused `--source-var`/`--depth-var` overrides were removed (the established schema is used consistently).

Scientific scope unchanged: lignin-only `t_scalar*w_scalar → EFC` for `i_litr3` (OFF verbatim; diff vs baseline = subroutine signature + the single i_litr3 line), depth/oxygen/k_l3/dt/non-lignin rates/diagnostics/CNP preserved, default-OFF, accelerated-spinup behavior untouched (no EFC-plus-spinup abort), CN init location retained, no mode guards.

## 4. Tests and clock-backend evidence

Standalone, no ELM run. Compiler: **GNU Fortran (SUSE) 14.3.0** (the pinned ESMF's own `mpif90`), ESMF **8.9.1** (gcc-14) via `esmf.mk`, netcdf-fortran via `nf-config`; `MPICH_GPU_SUPPORT_ENABLED=0`. One entry point: `tests/efc/run_efc_tests.sh` (honors `EFC_PY`, `EFC_ESMF_MK`).

| Suite | Backend | Cases | Result |
|---|---|---|---|
| NetCDF reader / record mapping / layers / values | production module + ESMF adapter | 29 | 29/29 PASS |
| Clock conformity (`efc_forcing_date`, `efc_check_coverage`) | **pinned ESMF clock backend** via adapter | 11 | 11/11 PASS |
| Site preparation (ABBY regression + synthetic JERC + B3 rejects) | real exporter/validator | 15 checks | all PASS |

Clock cases (ESMF-backed): initial-step-zero (startup date, not prev−dt), first ordinary, continuation entry (restart advance), continuation crossing midnight (coverage-begin and runtime agree), midnight stop (no next-day record), aligned non-midnight stop (stop-date record required), two timestep lengths, insufficient begin/end coverage (rejected for the coverage diagnostic), forbidden post-init defaults (adapter abort), and EFC OFF (no clock inspection). Negative cases are matched against the **intended diagnostic category**, not a bare nonzero exit. The adapter uses the real ESMF `ESMF_Clock`/`ESMF_Time` arithmetic (prevTime, advance, stop−timeStep); it does NOT emulate the coupler driver loop or NetCDF I/O — those remain for the live-run phase.

Reader rejects verified by reason include the new `aprday31` (invalid origin) and `tzsuffix` (trailing timezone). Site-prep verified: ABBY re-export reproduces the accepted product's scalar/time arrays exactly with the explicit `2019-2024` period recorded; synthetic JERC (labeled, not real) prepared through inputs; exporter rejects reversed-unsigned layer, depth-on-wrong-dim, and missing normalization period.

## 5. Build result and executable provenance

Isolated campaign-owned build (distinct from the accepted `efc_control` and all prior reference builds):
- CASEROOT `build/efc_compile_followup/ABBY_efc_followup_I20TRCNPRDCTCBC`; EXEROOT `build/efc_compile_followup/bld`; RUNDIR `build/efc_compile_followup/run`.
- E3SM `c5c57db25b68…`, machine `pm-cpu`, compiler `intel`; `case.setup --reset` + `case.build`.
- **MODEL BUILD HAS FINISHED SUCCESSFULLY** (~262 s). The `e3sm.bldlog` shows `EfcLigninForcingMod.F90` (now `use ESMF` + `get_clock`/`is_first_step`/`get_start_date`), `DecompCascadeCNMod.F90`, and `EcosystemDynMod.F90` compiled from the case `SourceMods/src.elm`; dependencies/interfaces resolved; no EFC errors; `.mod` produced; executable linked. This confirms the ESMF-based coverage path compiles against the ELM build.
- **Executable:** `build/efc_compile_followup/bld/e3sm.exe`, 151,460,296 bytes, **SHA-256 `0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d`**.
- No `E3SM_Hu` change (`git -C E3SM_Hu status` clean). Prior executables preserved (efc_control `93fe98b6…`, and `088ceab8…`/`680e0bf1…`/`8668f958…`).

A successful standalone harness and compile are **not** live ELM validation.

## 6. Preservation and limitations

Preserved: lignin-only intervention, non-lignin rates, depth/oxygen/k_l3/dt, diagnostics, CNP, default-OFF, accelerated-spinup behavior, CN init location, accepted `efc_control`/original control, baseline SourceMods, validated forcing (SHA-256 `650f61d1…` unchanged), `E3SM_Hu`, OLMT.

Limitations: no ELM run this phase. The clock conformity test exercises the production helper against the real ESMF clock backend but not the ELM coupler advance sequence or NetCDF I/O inside a live loop. The ESMF-8.9 standalone backend forbids `ESMF_ClockSet` of clock bounds (rc=556); the adapter works around this by re-creating the destination clock in `get_clock`, which faithfully delivers the live clock's fields to the production code — the production `get_clock` usage is unchanged and compiles/links in the ELM build (esmf_wrf_timemgr).

## 7. Next required validation

After code review: the matched **EFC-OFF equivalence** run against the accepted `efc_control` (same 2019 restart / forcing / corrected DATM alignment / startup init; bitwise where the build permits), **then** the short **EFC-ON pilot**, then the historical treatment. No ELM run was performed here.
