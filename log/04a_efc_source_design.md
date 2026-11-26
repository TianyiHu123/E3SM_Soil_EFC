# Phase 04A — EFC Lignin-Scalar Implementation Design

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**E3SM reference:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (branch `v3.1.0-alpha-masterconfig/soil_decomp`)
**Date:** 2026-11-26
**Scope:** implementation-ready design only — **no Fortran implementation, build, or run in this phase.**

This report is the authoritative design for the next (04B) implementation phase. It cites exact file/line references in the reference revision so 04B does not need to repeat the investigation.

## 1. Source inspection and call graph

All paths below are under `components/elm/src/`.

**Rate-constant routine (substitution site).** `biogeochem/DecompCascadeCNMod.F90`:
- `subroutine decomp_rate_constants_cn(bounds, num_soilc, filter_soilc, canopystate_vars, soilstate_vars, ch4_vars, cnstate_vars)` — line **626**. **Annotated `!$acc routine seq`** (device routine): no I/O, no allocation, no host-only calls may be added inside.
- `associate` pointers (≈ lines 708–712): `t_scalar => col_cf%t_scalar`, `w_scalar => col_cf%w_scalar`, `o_scalar => col_cf%o_scalar`, `depth_scalar` (local), `decomp_k => col_cf%decomp_k` (from `ColumnDataType`, imported line 25). `t_soisno => col_es%t_soisno`.
- `k_l3` (local, line 662) ← `DecompCNParamsInst%k_l3_cn` (param-file value, line 729), timestep-converted (lines 729–768: `k_l3 = 1 − exp(−k_l3·dtd)`, `decomp_k_pools(i_litr3) = k_l3/dt`, spinup scaling line 782).
- **Vertical branch (ABBY uses this)** — line **1015**:
  `decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt`
  inside `do j=1,nlevdecomp / do fc=1,num_soilc; c=filter_soilc(fc)`. `i_litr1` at 1013, soil pools 1016–1019, `i_cwd` ≈1026.
- **Non-vertical branch** — line **1036** (`… / dt` without `depth_scalar`). ABBY (`use_vertsoilc=.true.`) does **not** use this; keep unchanged.
- Spinup `scalaravg_col` accumulation (≈996–1006) and the `spinup_state==1 .and. year>=40` division (≈1052) use `t_scalar*w_scalar`; **not active** in the 2019–2024 transient (`spinup_state=0`) and must be left untouched.

**Date source (inside the routine).** `main/timeinfoMod.F90` exposes module integers `year_curr`, `mon_curr`, `day_curr` (lines 9–11) and `secs_curr`, with `!$acc declare copyin(...)` (lines 20–21) → device-resident. `DecompCascadeCNMod` already `use timeinfoMod` (line 27) and reads them at line 718 (`year=year_curr; mon=mon_curr; day=day_curr; sec=secs_curr`). So the current model calendar date is available inside the ACC routine **without I/O** and is restart-safe (driven by the model clock, not a timestep counter). `utils/elm_time_manager.F90::get_curr_date` (line 932) is the host-side equivalent, usable only outside the device routine (e.g. at init).

**Downstream flux (confirms lignin-only effect).** `biogeochem/SoilLittDecompMod.F90` consumes the rate at lines 274–277: `… * decomp_k(c,j,cascade_donor_pool(k)) * pathfrac_decomp_cascade(c,j,k)`. Changing only `decomp_k(:,:,i_litr3)` therefore drives only the lignin-litter decomposition flux and its C/N/P transfers; other pools, `pathfrac`, nutrient limitation (FPI), anoxia, and depth are untouched.

**Layer/column dimensions.** `main/elm_varpar.F90`: `nlevdecomp = nlevsoi` for `use_vertsoilc` (line 216); ABBY `nlevsoi=10`, `nlevgrnd=15`, so `nlevdecomp=10`, `nlevdecomp_full=15`. The decomposition loops run `j=1:nlevdecomp` (= 10 active layers). `filter_soilc(1:num_soilc)` indexes soil columns; ABBY is a single column (`num_soilc=1`).

**Caller.** `biogeochem/EcosystemDynMod.F90:452` calls `decomp_rate_constants_cn` (import at line 305).

**I/O utilities (for the reader, host-side init only).** `main/ncdio_pio.F90.in`: `ncd_pio_openfile` (180), `ncd_io` interface (103), `ncd_inqdlen` (417), `ncd_inqvid` (534). `netcdf4_functions`/plain `netCDF` also available. The reader runs at initialization, never inside the ACC routine.

**Call graph (EFC path):**
```
elm driver init  ──▶ [NEW] efc_lignin_init()                 (host; read NetCDF once; fill module array)
timestep loop:
  EcosystemDynMod:452 ──▶ decomp_rate_constants_cn (!$acc seq)
                              └─ [MODIFIED] i_litr3 rate: use efc_lignin_scalar(:,rec) when use_efc_lignin
                                 (rec derived from year_curr/mon_curr/day_curr; module array already resident)
  SoilLittDecompMod:274-277 ──▶ flux uses decomp_k(:,:,i_litr3)  (unchanged code, EFC-affected value)
```

## 2. Exact files/functions requiring modification

All changes are **campaign SourceMods** (`SourceMods/control-efc/src.elm/`); `SourceMods/control-baseline/` stays frozen; `E3SM_Hu` is not modified.

| File | Change | Responsibility |
|---|---|---|
| `EfcLigninForcingMod.F90` (**new**) | New module: EFC state (`use_efc_lignin`, `efc_lignin_file`, `efc_lignin_scalar(nlevdecomp,ndays)`, date→record helper), config read + NetCDF reader + validation, init entry point. | Owns EFC state and loading; keeps I/O out of the decomposition routine. |
| `DecompCascadeCNMod.F90` (**modify existing SourceMod**) | `use EfcLigninForcingMod`; in the vertical branch at line 1015, replace `t_scalar(c,j)*w_scalar(c,j)` with the EFC scalar **only when `use_efc_lignin`**; guard with a conditional so OFF reproduces the original expression exactly. | The lignin-only substitution. |
| ELM init site (**one hook**) | Call `efc_lignin_init()` once after namelist/params are read and `nlevdecomp` is set, before the first `decomp_rate_constants_cn`. | Load forcing once. Candidate hooks in §4. |

`CNStateType.F90` and `ColumnDataType.F90` SourceMods need **no EFC change** (their current content is the frozen vertical-soil-carbon fixes). An optional EFC diagnostic field (`EFC_LIGNIN` multiplier) could later be added to `ColumnDataType`/history, but is not required for the core intervention.

## 3. EFC reader design and interfaces (`EfcLigninForcingMod.F90`)

Module state (host + ACC-resident):
```fortran
module EfcLigninForcingMod
  use shr_kind_mod, only : r8 => shr_kind_r8
  implicit none
  logical,  public :: use_efc_lignin = .false.           ! default OFF
  character(len=256), public :: efc_lignin_file = ' '
  integer,  public :: efc_ndays = 0, efc_nlev = 0
  integer,  public :: efc_year0 = 2019                   ! first forcing year (from file)
  real(r8), allocatable, public :: efc_lignin_scalar(:,:) ! (nlevdecomp, ndays)
  !$acc declare create(use_efc_lignin, efc_lignin_scalar, efc_ndays, efc_nlev, efc_year0)
contains
  subroutine efc_lignin_init()   ! host; read config + NetCDF once; validate; copyin to device
  pure function efc_record_index(yr,mon,day) result(rec)  ! !$acc routine seq
end module
```

`efc_lignin_init()` (host, once at init):
1. Read config (`use_efc_lignin`, `efc_lignin_file`) — §4. If OFF, return immediately (no file access).
2. Open `efc_lignin_file` (`ncd_pio_openfile`), inquire dims: require `levdcmp == nlevdecomp` (=10) and `time` length (= 2190); read `efc_lignin_scalar(time, levdcmp)` as `float64`; read `soil_node_depth_cm` for the layer-order check; read the `time`/`calendar` attributes.
3. **Validate (fail-loud, no repair):** calendar `noleap`; coverage 2019-01-01…2024-12-31 (2190 contiguous no-leap days, 365/yr); exactly 10 layers in the expected order; all finite; all in [0,1]; reject degenerate layers. Abort via `endrun` with a clear message on any failure (not inside the ACC routine — this is host init).
4. Store transposed into `efc_lignin_scalar(nlevdecomp, ndays)` (layer-major for fast per-layer access in the loop), set `efc_year0` from the file, and `!$acc update device`.

`efc_record_index(yr,mon,day)` (`!$acc routine seq`, pure, no I/O): maps the current model date to the 0-based no-leap day offset using the same contiguous-day convention as the file (`days since efc_year0-01-01`, no Feb 29), i.e. `rec = (yr-efc_year0)*365 + cumulative_noleap_doy(mon,day) - 1`, with a bounds check (`0 ≤ rec < efc_ndays`). Because `efc_lignin_file`'s epoch is `2019-01-01` and the model runs 2019→2024, and the date comes from `timeinfoMod` (model calendar), this is **restart-safe** — a resumed run derives the day from the calendar, not an inherited step counter.

Daily step function: the index depends only on `(yr,mon,day)`, so the scalar is automatically held constant across sub-daily timesteps within a date. No per-timestep disk I/O (the array is resident); the only hot-loop cost is an integer index computation per call.

**MPI/thread/device/memory:** load on the I/O/master rank in `efc_lignin_init` and broadcast (single-point here: `num_soilc=1`, trivial column→site mapping — the same site scalar applies to the one column). The module array is `!$acc declare create` + `update device`, mirroring `timeinfoMod`'s pattern, so the device routine reads device memory. Memory is tiny (10×2190 float64 ≈ 170 KB). **Generalization note (not implemented now):** for multisite, extend `efc_lignin_scalar` to `(nlevdecomp, ndays, ncol)` or a per-gridcell map and index by column; the single-site design keeps the interface compatible with that later extension.

## 4. Configuration mechanism

Two options; recommend the **separate lightweight namelist** for minimal risk.

- **(A, recommended) Standalone `efc_lignin.nml`** read directly by `efc_lignin_init()` (Fortran `namelist /efc_lignin_inparm/ use_efc_lignin, efc_lignin_file`). No change to `controlMod.F90` or the ELM `buildnml`; fully contained in SourceMods. The run script must stage `efc_lignin.nml` into the run directory (documented requirement). Trade-off: one extra staged file; but it avoids touching `E3SM_Hu`'s namelist-generation path.
- **(B) Native `elm_inparm`** variables. Cleaner at runtime (auto-staged in `lnd_in`) but requires editing `controlMod.F90` **and** `components/elm/cime_config/buildnml` in `E3SM_Hu` — outside SourceMods, which the campaign forbids without approval. Rejected for 04B unless (A) proves infeasible.

Default OFF: both the compiled default (`use_efc_lignin=.false.`) and an absent/empty `efc_lignin.nml` leave EFC disabled; the baseline control and EFC-OFF regression need no nml. The EFC forcing file is `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` (validated Phase 02; `efc_lignin_scalar(time=2190, levdcmp=10)`, no-leap, 2019–2024).

## 5. SourceMods / build-system compatibility

Verified in Phase 01 against this revision (re-confirmed here): the full-model CMake build gathers each component's sources via `components/cmake/build_model.cmake` → `gather_sources(FILEPATH_DIRS)` (defined in `components/cmake/cmake_util.cmake`), which globs each Filepath dir for `*.F90` keyed **by basename, first-match-wins**, with `${CASEROOT}/SourceMods/src.elm` placed first (`components/CMakeLists.txt` globs `SourceMods/src.*` as a configure dependency). Consequences:
- A **modified** existing basename (`DecompCascadeCNMod.F90`) overrides the upstream file (how the current 3 overrides already work).
- A **new** basename (`EfcLigninForcingMod.F90`) placed in `SourceMods/src.elm/` is appended to the source list and **compiled with no edit to any component `CMakeLists.txt`**. This is the mechanism the design relies on; it has been read in the source and matches how the existing SourceMods are consumed. (04B must still confirm empirically at build time that the new module links and that module-dependency ordering is handled by the build's dependency scan.)

No `E3SM_Hu` modification is required for option (A). If (B) were chosen, the `controlMod.F90`/`buildnml` edits would be outside SourceMods and require approval — documented as the constraint.

## 6. OFF / ON behavior and scientific safeguards

**EFC OFF (default):** the `i_litr3` line executes the **original** expression unchanged; `efc_lignin_init` returns before any file access; no EFC array is required. Goal: bitwise-identical to the baseline where the build permits (the EFC-OFF equivalence test, §7). Implementation pattern:
```fortran
! DecompCascadeCNMod.F90, vertical branch, line ~1015
if (use_efc_lignin) then
   decomp_k(c,j,i_litr3) = k_l3 * efc_lignin_scalar(j, efc_rec) &
                            * depth_scalar(c,j) * o_scalar(c,j) / dt
else
   decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) &
                            * depth_scalar(c,j) * o_scalar(c,j) / dt
end if
```
where `efc_rec = efc_record_index(year_curr,mon_curr,day_curr)` is computed once per call (before the `j` loop) from the ACC-resident `timeinfoMod` date.

**EFC ON:** replaces **only** `t_scalar(c,j)*w_scalar(c,j)` for `i_litr3`; `k_l3`, `depth_scalar`, `o_scalar`, `/dt`, C/N/P accounting, pool transfers, `pathfrac`, nutrient/anoxia factors, and all other pools (`i_litr1/2`, `i_soil1-4`, `i_cwd`) are unchanged. `K_LITR1/2` are not touched. The `T_SCALAR`/`W_SCALAR` diagnostics are still computed and output (the substitution reads them for other pools), so those history fields remain the physical values. The non-vertical branch (1036) is not modified. Layer index `j` maps directly to `efc_lignin_scalar(j,·)` (both 1..10).

**Safeguards:** fail-loud validation at init (coverage/layers/finite/range); abort if the model date maps outside the forcing range; hold the scalar constant within a day; no renormalization of the Option A values; `use_efc_lignin` logged at init.

## 7. Regression and validation strategy (design; not executed here)

1. **EFC-OFF equivalence (gate):** build the EFC-capable executable; run with `use_efc_lignin=.false.` from the same 2019 `finidat`, inputs, corrected DATM alignment (`yearAlign=2018`), and startup init as the accepted `efc_control`. Compare h0/h1 (time_bounds-aligned) and the 2025 restart against `efc_control`; require **bitwise** agreement where the build permits (adding dormant code must not change results). Only on pass proceed.
2. **Short EFC-ON pilot:** `use_efc_lignin=.true.` for a short interval from 2019-01-01. Verify: the correct daily/layer scalar is applied (spot-check `decomp_k(i_litr3)` vs `k_l3*efc*depth*o/dt`), `K_LITR3` responds, `K_LITR1/2` and `T_SCALAR/W_SCALAR` unchanged, finite rates, no NaNs, C/N/P conservation intact, daily transitions at date boundaries.
3. **Full historical treatment:** EFC-ON 2019–2024 vs the **matched EFC-OFF** run (same build/init/forcing). Attribute ON−OFF to the lignin scalar; include mass-conservation checks; evaluate `LITR3C`, `LITR3_HR`, `HR`, `TOTSOMC/N`, `TSOI`, `H2OSOI`. The shared startup transient cancels in ON−OFF.

## 8. Open design questions and recommended implementation order

**Open questions for owner/04B:**
- Config mechanism: confirm option (A) standalone `efc_lignin.nml` (recommended) vs (B) native `elm_inparm` (requires approved `E3SM_Hu` edits). Default assumption: (A).
- Exact init hook: preferred placement for `efc_lignin_init()` — after ELM namelist/params read and `nlevdecomp` set, before the first `decomp_rate_constants_cn`. Candidate: an ELM init path reachable from the driver (e.g. in an existing SourceMod init or a one-line call added to a SourceMod already overridden). 04B should pick the least-invasive call site that is a SourceMod (avoid editing non-overridden `E3SM_Hu` init files); if none exists, lazy one-time init on first routine entry guarded by a host-side `saved` flag is a fallback — but note the ACC routine cannot do I/O, so lazy-init must occur on the host path, not inside `decomp_rate_constants_cn`.
- ACC/GPU: pm-cpu has no GPU, but the `!$acc` annotations mean the EFC array and index function must be ACC-safe (`declare create`/`update device`, `routine seq`). 04B should mirror `timeinfoMod`'s directives; verify a CPU build ignores them cleanly.
- Diagnostic: optionally add an `EFC_LIGNIN` history field for direct inspection (nice-to-have, not required).

**Recommended implementation order (04B):**
1. Add `EfcLigninForcingMod.F90` to `SourceMods/control-efc/src.elm/` with config read + reader + validation + `efc_record_index`; **build EFC-OFF** and confirm the new module compiles/links via SourceMods (no `E3SM_Hu` change).
2. Add the `efc_lignin_init()` call hook; rebuild; run the **EFC-OFF equivalence** regression against `efc_control` (expect bitwise).
3. Add the guarded `i_litr3` substitution in `DecompCascadeCNMod.F90`; rebuild EFC-OFF, re-confirm bitwise equivalence (feature still off).
4. Enable EFC; run the short pilot; then the full 2019–2024 ON vs matched OFF.

Each step changes one thing and is independently verifiable; the EFC-OFF equivalence gate (steps 1–3 with the feature off) isolates "does adding the code change anything" from "does enabling EFC change the lignin pool."

---

**Status:** design complete and implementation-ready. No Fortran was implemented, no build or run performed. The single notable build-system item to confirm empirically in 04B is that the **new `EfcLigninForcingMod.F90` compiles/links from SourceMods** (strongly expected from the gather_sources basename-glob mechanism, but to be verified at first build). Configuration mechanism (A vs B) and the exact init hook are the open decisions for 04B.
