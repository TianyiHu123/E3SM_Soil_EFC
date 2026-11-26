# Phase 04B — EFC Lignin Forcing: Implementation and Compile Validation

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin` (from `main`)
**E3SM reference:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (unchanged)
**Date:** 2026-11-26
**Scope:** implement EFC SourceMods + compile the EFC-capable executable. **No ELM simulation was run.**

## 1. Summary

The EFC lignin-scalar capability is implemented entirely in campaign SourceMods
(`SourceMods/control-efc/src.elm/`), compiled into a complete E3SM executable on
Perlmutter CPU with **no modification to `E3SM_Hu`**. EFC is disabled by default;
the OFF path reproduces the baseline lignin rate expression exactly. A standalone
Fortran test harness exercises the real reader against synthetic and the real
Option A NetCDF (11/11 pass). No simulation, push, or merge was performed.

## 2. Files added and modified

New (campaign SourceMods):

| File | Purpose |
|---|---|
| `SourceMods/control-efc/src.elm/EfcLigninForcingMod.F90` | EFC state, standalone `efc_lignin.nml` config, NetCDF reader + CF-time validation + YYYYMMDD date-key array, 1-based record selection with exact date match, ACC-safe deferred error. |
| `SourceMods/control-efc/src.elm/EcosystemDynMod.F90` | Overridden only to call `efc_check_runtime_error()` immediately after `decomp_rate_constants_cn` (host-side abort on an unmatched model date). |

Modified (existing SourceMod):

| File | Change |
|---|---|
| `SourceMods/control-efc/src.elm/DecompCascadeCNMod.F90` | `use EfcLigninForcingMod`; call `efc_lignin_init(nlevdecomp)` once in `init_decompcascade_cn`; resolve the forcing record once per call; guarded `i_litr3` substitution in the vertical branch. |

Supporting (not model source):

- `configs/efc_lignin.OFF.nml`, `configs/efc_lignin.ON.nml` — example configs + RUNDIR staging docs.
- `tests/efc/` — `make_synthetic_efc.py`, `stubs.F90`, `efc_test_driver.F90`, `run_efc_tests.sh`.

`SourceMods/control-baseline/` was **not modified** (verified: `git status` shows no changes there). The only line removed relative to the baseline `DecompCascadeCNMod.F90` is the single vertical `i_litr3` expression, now reproduced verbatim in the OFF branch (verified by `diff`: exactly one `<` line).

## 3. Initialization and configuration decisions

- **Hook:** `efc_lignin_init(nlevdecomp)` is called from `init_decompcascade_cn` (host), which runs from `elm_initializeMod::initialize2()` after the time manager and parameters are set and before the first `decomp_rate_constants_cn`. `nlevdecomp` (active layers) is in scope and passed in for the layer-count check. Hooking inside this already-overridden SourceMod avoids editing `elm_initializeMod.F90` in `E3SM_Hu`.
- **Once-only:** guarded by `efc_initialized` (first call loads; subsequent calls return).
- **Config:** standalone `efc_lignin.nml` (`&efc_lignin_inparm use_efc_lignin, efc_lignin_file /`), read directly by the module. No change to `controlMod.F90` or ELM `buildnml`. **A missing `efc_lignin.nml` ⇒ OFF**, and OFF performs **no NetCDF access**. Staging: copy the chosen config to `<RUNDIR>/efc_lignin.nml`.
- **Default OFF:** compiled default `use_efc_lignin=.false.`; the EFC-OFF regression needs no nml.
- **Single-rank CPU target:** the single-site forcing (10×2190) is loaded on the running rank; interface preserves a path to a per-column extension later.

## 4. Time-coordinate validation and runtime matching

**Authoritative dates from the CF `time` coordinate.** At init the reader reads the `time` variable, its `units` (`days since YYYY-MM-DD`) and `calendar`, and builds an integer `YYYYMMDD` key per record using a no-leap decode. It fails explicitly on:

- unsupported calendar (must be `noleap`/`365_day`);
- malformed `units` (must parse `days since YYYY-01-01`);
- offsets not contiguous `0..N-1` (catches gaps, duplicates, shifts, non-monotonic);
- any `Feb 29`;
- dates not strictly increasing/unique;
- coverage endpoints not `YYYY-01-01` … `(YYYY+5)-12-31`;
- record count ≠ 2190 or layer count ≠ `nlevdecomp`;
- a dimension-order sentinel mismatch (first/last record must map to records 1 and 2190);
- any non-finite value or any value outside `[0,1]`.

Values are copied exactly (no renormalization/interpolation). The validated date-key array is retained in the module alongside the scalar.

**Runtime selection.** Inside `decomp_rate_constants_cn`, the current model date is taken from `timeinfoMod` (`year_curr/mon_curr/day_curr`, already read into locals). The record is computed once per call (before the layer loop) by `efc_scalar_is_available(year,mon,day,efc_rec)`, which:

1. computes `rec = (yr-efc_year0)*365 + day_of_year` (1-based, no-leap),
2. bounds-checks `1 ≤ rec ≤ 2190`,
3. requires `efc_date_keys(rec) == YYYYMMDD(model date)` — an **exact** match.

Only on success is `efc_lignin_scalar(j,efc_rec)` used for layer `j`. This is restart-safe (date-driven, not step-count driven) and holds the value constant across sub-daily timesteps (the key depends only on the date).

**ACC safety / no silent clamp.** The decomposition routine is `!$acc routine seq`; it performs no I/O. If EFC is ON and the date is unmatched (e.g. the 2025-01-01 end boundary, or any shift), the routine sets a deferred flag `efc_runtime_error` + `efc_bad_date_key` and writes a physically impossible `-1` sentinel rate (never clamps to the last record). The host `efc_check_runtime_error()`, called right after the decomp routine in the `EcosystemDynMod` SourceMod, aborts with a clear message. The record index is resolved **once per call**, not per soil layer.

## 5. Lignin-only rate modification

Vertical branch (`use_vertsoilc`, the ABBY path):

```fortran
if (use_efc_lignin) then
   if (efc_ok) then
      decomp_k(c,j,i_litr3) = k_l3 * efc_lignin_scalar(j,efc_rec) * depth_scalar(c,j) * o_scalar(c,j) / dt
   else
      decomp_k(c,j,i_litr3) = -1._r8   ! sentinel; host aborts
   end if
else
   decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt
end if
```

Only `t_scalar*w_scalar` for `i_litr3` is replaced. Unchanged: `i_litr1`/`i_litr2`, all soil pools, `i_cwd`, `k_l3`, `depth_scalar`, `o_scalar`, `/dt`, nutrient accounting, the non-vertical branch, and the original `T_SCALAR`/`W_SCALAR` computations/diagnostics (still read for the other pools). The OFF branch is the verbatim baseline expression.

## 6. Tests and results

Standalone harness (`tests/efc/run_efc_tests.sh`) compiles the **real** `EfcLigninForcingMod.F90` against minimal ELM-dependency stubs and a driver, using synthetic NetCDF files with distinguishable per-(day,layer) sentinel values `((rec-1)+(lay-1)/100)/3000`. Each case runs as a separate process (valid ⇒ exit 0; malformed ⇒ `endrun`). Result: **11/11 PASS**.

```
ok   off_missing     (no nml -> OFF, no file access)
ok   off_explicit    (use_efc_lignin=.false.)
ok   valid           (ndays=2190, nlev=10, year0=2019;
                       record table 2019-01-01->1, 2019-12-31->365,
                       2020-01-01->366, 2024-12-31->2190;
                       date keys; exact-match availability;
                       dim-order sentinel values; 2025-01-01 & 2018-12-31 unavailable)
ok   badcal          (calendar=gregorian -> reject)
ok   badunits        (hours since ... -> reject)
ok   dup             (duplicated day -> reject)
ok   shift           (dates shifted +1 day -> reject)
ok   short           (one-year coverage -> reject)
ok   badlev          (8 layers -> reject)
ok   range           (value 1.5 out of [0,1] -> reject)
ok   nan             (non-finite value -> reject)
```

Additional direct check: the reader validated the **real production** forcing
`efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` cleanly — records=2190,
layers=10, years 2019–2024, range exactly `[0,1]`, keys `20190101..20241231`,
`2019-01-01` available (rec 1), `2025-01-01` unavailable (no clamp).

These exercise: default-OFF, missing/invalid config, dimensions and layer mapping,
CF `time` decoding, exact model-date→forcing-date matching, 1-based indexing,
missing/duplicated/shifted/noncontiguous dates, malformed units, unsupported
calendar, no-leap/February behavior, 2019–2024 coverage, out-of-range and the
2025 endpoint (no silent clamp), non-finite/out-of-range values, and the
dimension-order fidelity of `efc_lignin_scalar(j,rec)`.

## 7. Compilation result and executable provenance

A fresh campaign-owned case was created by `create_clone` from the accepted
`efc_control` transient case, redirected to an **independent** EXEROOT, with the
`control-efc` SourceMods installed, then `case.setup --reset` + `case.build`.

- Compset `20TR_DATM%QIA_ELM%CNPRDCTCBC_…`, grid `…360x720cru…`, machine `pm-cpu`, compiler `intel`.
- Case: `build/efc_compile/ABBY_efc_build_I20TRCNPRDCTCBC`
- Build root: `build/efc_compile/bld`
- Result: `MODEL BUILD HAS FINISHED SUCCESSFULLY` (total build time ~279 s).

Verified from `e3sm.bldlog`:

- `EfcLigninForcingMod.F90` compiled **from the case `SourceMods/src.elm`** (not from `E3SM_Hu`), producing `efcligninforcingmod.mod` and the `.o`.
- `DecompCascadeCNMod.F90` and `EcosystemDynMod.F90` compiled from SourceMods.
- Module dependencies resolved (both consumers build after the EFC module); no EFC compile errors.
- Executable linked: **`build/efc_compile/bld/e3sm.exe`**, 151445184 bytes,
  **sha256 `088ceab85a785f22c3d9ac73929a5db8f8bce63dce341b257af434bb545c864d`**.

No `E3SM_Hu` source modification was necessary (`git -C E3SM_Hu status` clean).
The accepted `efc_control` executable (a different EXEROOT) was not touched.
The build artifacts (`build/`) are git-ignored.

## 8. Known limitations

- The EFC master switch and the lignin substitution were compiled, but **no ELM run** was performed this phase, so the EFC-ON code path and the deferred-error path have not been exercised inside a live timestep loop (only via the standalone harness). The EFC-OFF equivalence regression (next phase) will confirm the dormant-code / OFF path is bitwise-identical to `efc_control`.
- Reader uses plain `use netcdf` for a one-time single-site global read; a multi-column/gridded generalization would add a column dimension and a column→forcing map (interface preserved, not implemented).
- `!$acc` directives mirror `timeinfoMod`; on this CPU build they are inert. GPU correctness of the deferred-error device write would need verification before any GPU run.
- The single `-1` sentinel assumes the host check runs before the rate is consumed; it is called immediately after the decomp routine in the same `EcosystemDyn` path, before `SoilLittDecompMod` uses `decomp_k`.

## 9. Readiness for EFC-OFF regression

The EFC-capable executable exists and is independent of `efc_control`. The next
(separately approved) step is the EFC-OFF equivalence run: stage
`configs/efc_lignin.OFF.nml` (or no nml) into a run of this executable from the
same 2019 `finidat`, inputs, and corrected DATM alignment as `efc_control`, and
require bitwise agreement of h0/h1 and the 2025 restart. **Not started here.**

---

**Provenance:** EFC exe sha256 `088ceab85a785f22c3d9ac73929a5db8f8bce63dce341b257af434bb545c864d`
at `build/efc_compile/bld/e3sm.exe`. `E3SM_Hu` unchanged. No simulation run; no push/merge.
