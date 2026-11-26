# Phase 01 — ABBY EFC-Lignin Preflight Report

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Phase:** 01 (inspection and documentation only — no source edits, no builds, no Slurm, no CIME cases)
**Date:** 2026-11-24
**Status:** Preflight complete; awaiting owner review before any Phase 02/03 work
**Governance note:** `Implementation_Plan.md` was read but not modified. Any proposed plan amendments are collected in §8 for owner approval, not applied.

Legend for fact status: **[V] verified** on Perlmutter this session; **[I] inferred** from verified evidence; **[A] assumption / recommendation** (not executed).

---

## 1. Executive findings and recommendation

The campaign is in a clean, well-defined starting state. Every critical asset named in the plan was located and verified on disk, and the control's initialization mechanism is now unambiguous.

Key verified facts:

- **Source** `/global/homes/t/tianyihu/E3SM_Hu` is at HEAD `c5c57db25b68d8bc87e28f1ff60e6e849939af67`, branch `v3.1.0-alpha-masterconfig/soil_decomp`, `git describe = v3.1.0-alpha-20-gc5c57db25b`. Working tree is clean apart from one untracked directory `components/gcam/` (no tracked modifications). **[V]**
- The three campaign SourceMods copies in `SourceMods/control-efc/src.elm/` are **byte-identical** (md5 match) to the original control SourceMods and to the deployed historical case's SourceMods. They are Tianyi Hu's vertical-soil-carbon fixes over upstream ELM. **[V]**
- The original historical control initializes as **`RUN_TYPE=startup` + `finidat`** pointing at the final-spinup restart (0201-01-01). It is **not** hybrid/branch and does **not** use `GET_REFCASE`. **[V]**
- The original run directory contains **only one restart set, dated 2025-01-01**, because it was run with `REST_OPTION=nyears, REST_N=7`. There is **no 2019-01-01 restart and no intermediate annual restart**, confirming the plan's premise. **[V]**
- The EFC comparison file `lignin_mean_minmax` is clean: 2190 daily records × 10 active layers, values exactly in [0,1] per layer, zero NaNs. Its time axis is stored as `proleptic_gregorian` **but Feb 29 is already omitted** in 2020 and 2024, so the data is physically already a 365-day/year series. **[V]**
- The lignin rate-constant substitution point is a **single line** inside `decomp_rate_constants_cn` (`DecompCascadeCNMod.F90`), which is already a SourceMod. A **new** module dropped into `SourceMods/src.elm/` compiles automatically under this E3SM version's CMake build. **[V]**

Primary recommendations:

1. **Reproduce the control first is unnecessary as a strict prerequisite to the EFC export** — Phase 02 (forcing export) and Phase 03 (control reproduction) are independent and can proceed in either order after approval. If forced to pick one, do the **EFC forcing export first** (§8): it is low-cost, needs no compute, and unblocks later validation, while the control reproduction is a longer Slurm run.
2. For the reproduction, use the **authoritative `ABBY_ctrlvertsoc.cfg`** (in `…/ABBY/config/`) or the generated-case `replay.sh`, in either case setting `REST_N=1` to retain annual restarts. The cfg matches the deployed case; the older `ABBY_ctrl.cfg`/`ABBY_ctrl2.cfg` in `elm-olmt` are different experiments and must not be used (see §2 and §4).
3. For the ELM integration, use a **separate lightweight `efc_lignin.nml`** read by a new `EfcLigninForcingMod.F90` and edit only the existing `DecompCascadeCNMod.F90` SourceMod. This avoids touching `controlMod.F90`/`buildnml` and keeps the change minimal and reversible (§6).

No blockers prevent proceeding to Phase 02/03 after approval. Risks are enumerated in §7.

---

## 2. Paths, files and source revision table

| Item | Path | Status | Evidence |
|---|---|---|---|
| Campaign root | `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc` | **[V]** | `ls` |
| `ABBY/config/` | (campaign) | **[V] empty, user-created, preserve** | `ls` |
| `efc-prediction/` | (campaign) | **[V] empty, user-created, preserve** | `ls` |
| Copied SourceMods | `SourceMods/control-efc/src.elm/{CNStateType,ColumnDataType,DecompCascadeCNMod}.F90` | **[V] present** | `ls`, `md5sum` |
| Proposed `ABBY/control`, `ABBY/efc_optA`, `case/`, `scripts/`, `SourceMods/control-baseline` | (campaign) | **[V] do not yet exist** (plan proposes them) | `ls` |
| E3SM source | `/global/homes/t/tianyihu/E3SM_Hu` | **[V]** HEAD `c5c57db25b68…`, branch `v3.1.0-alpha-masterconfig/soil_decomp`, describe `v3.1.0-alpha-20-gc5c57db25b`; clean except untracked `components/gcam/` | `git status -sb`, `git rev-parse`, `git describe` |
| Original control SourceMods | `…/E3SM_Hu/case_run/Scripts/SOIL_project/SourceMods/control/src.elm/` | **[V] present** (3 `.F90`) | `ls` |
| Historical CIME case | `…/E3SM_Hu/case_run/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` | **[V]** | `ls`, `xmlquery` |
| Final-spinup case | `…/ABBY/ABBY_ctrlvertsoc_I1850CNPRDCTCBC` | **[V]** | `ls` |
| AD-spinup case (holds build) | `…/ABBY/ABBY_ctrlvertsoc_I1850CNRDCTCBC_ad_spinup` | **[V]** | `ls` |
| Original historical run dir | `/pscratch/…/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run` | **[V]** | `ls` |
| `finidat` spinup restart | `…/ABBY_ctrlvertsoc_I1850CNPRDCTCBC/run/ABBY_ctrlvertsoc_I1850CNPRDCTCBC.elm.r.0201-01-01-00000.nc` | **[V] exists, 411856 B** | `ls -la` |
| Prebuilt executable | `…/ABBY_ctrlvertsoc_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe` | **[V] exists, ~151 MB** | `ls -la` |
| Staged parameter file | `…/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run/clm_params.nc` | **[V] md5-identical to `clm_params_c211124.nc`** | `md5sum` |
| Original parameter file | `/global/cfs/cdirs/e3sm/inputdata/lnd/clm2/paramdata/clm_params_c211124.nc` | **[V]** | `md5sum` |
| Surface file | `/pscratch/…/PTCLM/NEON/CTSM_NEON/ABBY/surfdata_1x1_NEON_ABBY_hist_2000_c260408.nc` | **[V] exists** | `ls -la` |
| Domain file | `/pscratch/…/PTCLM/NEON/CTSM_NEON/ABBY/domain.lnd.1x1pt_ABBY.nc` | **[V] exists** | `ls -la` |
| EFC comparison NetCDF | `/pscratch/…/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc` | **[V] exists, 1258431 B** | `ncdump -h`, Python |
| EFC raw predictions | `…/attempt3/ABBY_ctrlvertsoc_EFC_predictions.nc` | **[V] exists, 15 layers** | `ncdump -h` |
| EFC provenance | `…/attempt3/ABBY_ctrlvertsoc_provenance.json` | **[V]** | `cat` |
| OLMT repo | `/pscratch/sd/t/tianyihu/elm-olmt` | **[V]** | `ls`, `find` |
| **Authoritative OLMT cfg** | `/pscratch/…/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg` | **[V] exists, 3278 B, matches deployed case** | `cat` |
| Other OLMT ABBY cfgs | `…/elm-olmt/config_files/NEON_ctrl/ABBY_ctrl.cfg`, `ABBY_ctrl2.cfg` | **[V] exist but are DIFFERENT, non-vertsoilc cases — not this control** | `cat` |

**Source revision summary (verified):**

```
HEAD      c5c57db25b68d8bc87e28f1ff60e6e849939af67
branch    v3.1.0-alpha-masterconfig/soil_decomp (tracks origin/same)
describe  v3.1.0-alpha-20-gc5c57db25b
status    clean; untracked only: components/gcam/
```

**Authoritative OLMT cfg (verified, corrected 2026-11-24 after owner pointer).** The authoritative driver config for this control is `/pscratch/…/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg`. (This directory read empty at the start of preflight and was populated/located afterward.) Its contents **match the deployed case exactly**: `case_names = ABBY_ctrlvertsoc`, `caseroot/runroot` = the control paths, `use_vertsoilc = .true.`, `srcmods = …/Scripts/SOIL_project/SourceMods/control`, `paramfile = /global/cfs/…/clm_params_c211124.nc` (md5-verified above), `soil_decomp = CTC`, `nutrients = CNP`, `use_nofire = .true.`, `nyears_ad = 200`, `nyears_final = 200`, `nyears_trans = 7`, `trans_startyear = 2018`, `olmt_condaenv = OLMT_pm_TianyiPY311`. Its `[postprocessing]` variable list matches the case's `hist_fincl2` (includes `K_LITR3`, `T/W/O_SCALAR`, `LITR3C`, `LITR3_HR`).

This **supersedes the earlier caveat**: the config *does* exist and is authoritative. The two files under `elm-olmt/config_files/NEON_ctrl/` (`ABBY_ctrl.cfg`, `ABBY_ctrl2.cfg`) are *different, older non-vertsoilc experiments* (`use_vertsoilc=.false.`, `srcmods=…/control_hyscaler`, `paramfile=…clm_params_c211124_0.nc`, `case_names=ABBY_ctrl/ABBY_ctrl2`) and are **not** this control — do not use them for reproduction. For Phase 03, reproduce from either (a) this authoritative `ABBY_ctrlvertsoc.cfg` via OLMT (transient stage), or (b) the generated-case `replay.sh` + `xmlchange`; both are consistent, and §4 compares the two routes.

---

## 3. SourceMods differences and impact on EFC implementation

**Byte-identity (verified).** The three files are identical across all three locations (md5):

| File | md5 |
|---|---|
| `CNStateType.F90` | `5e3b791508d69facada2ef54d5955220` |
| `ColumnDataType.F90` | `07d0f0107c5a5e3809f275759bc0ebb6` |
| `DecompCascadeCNMod.F90` | `03835af7166c6602dcd457418a120a72` |

Locations checked: campaign `SourceMods/control-efc/src.elm/`, original control `…/Scripts/SOIL_project/SourceMods/control/src.elm/`, and the deployed case `…/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/SourceMods/src.elm/`. All match.

**What the SourceMods change vs upstream ELM (verified by `diff` against `components/elm/src`):**

- **`CNStateType.F90`** — restart I/O of `scalaravg_col` now branches on `use_vertsoilc`: 2D (`column × levgrnd`) when vertical soil C is on, else 1D (`column`). Prevents a dimension mismatch / restart bug for vertical runs.
- **`DecompCascadeCNMod.F90`** — the spinup accumulation of `scalaravg_col` branches on `use_vertsoilc` (per-layer `(c,:)` vs single-layer `(c,1)`), described in-code as fixing an "infinity bug". Also contains a commented-out debug block (no runtime effect).
- **`ColumnDataType.F90`** — history-output and restart fixes for `scalaravg_col`/`sminn`, an added `use elm_time_manager, only : get_curr_date` import, and commented debug writes. It also **corrects a malformed `use` line** present in the checked-out upstream file: upstream reads `use elm_varctl , only : ero_ccycledecomp_cascade_con` (two tokens concatenated); the SourceMod restores `use elm_varctl , only : ero_ccycle`. **[V]** This is a legitimate fix carried by the override, not a comparison artifact.

**Impact on EFC implementation:**

- The EFC change lives in **`DecompCascadeCNMod.F90`**, which is already a SourceMod. The EFC edit therefore layers on top of the existing vertical-soil-carbon fixes in the *same* file — these fixes must be preserved verbatim and the EFC substitution added within the existing `use_vertsoilc` branch.
- `ColumnDataType.F90` already imports `get_curr_date`, demonstrating the sanctioned pattern for pulling the current model date inside a biogeochem/data routine — directly reusable for restart-safe EFC date lookup.
- **Recommendation [A]:** keep an immutable snapshot of these three originals (plan's proposed `SourceMods/control-baseline/`) before any Phase 04 edit, so the EFC diff is auditable against a frozen baseline.

---

## 4. Historical-control clone strategy and annual restart retention (NOT executed)

**Verified initialization mechanism.** From `xmlquery` and `user_nl_elm` on the deployed historical case:

```
RUN_TYPE        = startup
GET_REFCASE     = FALSE
CONTINUE_RUN    = FALSE
RUN_STARTDATE   = 2018-01-01
STOP_OPTION     = nyears   STOP_N = 7
REST_OPTION     = nyears   REST_N = 7      <-- only one restart written (2025-01-01)
DOUT_S          = FALSE                     <-- no short-term archiver; output stays in RUNDIR
EXEROOT         = …/ABBY_ctrlvertsoc_I1850CNRDCTCBC_ad_spinup/bld   (reuses spinup build)
```

`user_nl_elm` sets:

```
finidat = …/ABBY_ctrlvertsoc_I1850CNPRDCTCBC/run/ABBY_ctrlvertsoc_I1850CNPRDCTCBC.elm.r.0201-01-01-00000.nc
check_finidat_fsurdat_consistency = .false.
check_finidat_year_consistency    = .false.
use_vertsoilc = .true.   use_nofire = .true.
paramfile = …/run/clm_params.nc        (md5 == clm_params_c211124.nc)
```

So the historical run is a **startup run initialized from the final-spinup land restart via `finidat`**, with consistency checks disabled so the 0201 spinup state can seed a 2018 start. This is simple to reproduce and does not depend on reference-case staging.

**Verified restart inventory in the original run dir:**

```
ABBY_ctrlvertsoc_I20TRCNPRDCTCBC.cpl.r.2025-01-01-00000.nc
ABBY_ctrlvertsoc_I20TRCNPRDCTCBC.elm.r.2025-01-01-00000.nc
ABBY_ctrlvertsoc_I20TRCNPRDCTCBC.elm.rh0.2025-01-01-00000.nc
ABBY_ctrlvertsoc_I20TRCNPRDCTCBC.elm.rh1.2025-01-01-00000.nc
rpointer.lnd / rpointer.drv / rpointer.atm  -> all point at 2025-01-01
```

No 2019–2024 restarts exist. History output is 8 annual `elm.h0` and 8 hourly `elm.h1` files spanning 2018-01-01 … 2025-01-01. Reproduction is therefore required to obtain a 2019-01-01 restart.

**Reproduction routes — two consistent options (verified sources).**

*Route A — authoritative OLMT cfg.* `/pscratch/…/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg` is the driver that produced the control (verified to match the deployed case: `use_vertsoilc=.true.`, `srcmods=…/SourceMods/control`, `paramfile=clm_params_c211124.nc`, `nyears_trans=7`, `trans_startyear=2018`, condaenv `OLMT_pm_TianyiPY311`). It describes the full AD(200)→final(200)→trans(7) workflow. For reproduction only the **transient** stage is needed; the AD/final spinups and their `e3sm.exe`/finidat already exist and must **not** be regenerated. Re-running OLMT from this cfg must therefore be constrained to the transient stage (and must not overwrite the existing spinup cases or the original control run dir). Copy the cfg into the campaign and edit `caseroot`/`runroot`/`case_names` to campaign-owned paths before any use.

*Route B — generated-case `replay.sh`.* The deployed case's `replay.sh` records the exact self-contained CIME recipe:

```
create_newcase --case <CASEDIR> --mach pm-cpu --compset I20TRCNPRDCTCBC --res hcru_hcru \
               --walltime 00:30:00 --handle-preexisting-dirs u --project m4803 --queue shared
# then xmlchange: EXEROOT, RUNDIR, PIO_VERSION=2, MOSART_MODE=NULL, ROF_GRID=null,
#   DIN_LOC_ROOT, DIN_LOC_ROOT_CLMFORC, ELM_USRDAT_NAME=1x1pt_ABBY, RUN_STARTDATE=2018-01-01,
#   DOUT_S=FALSE, DATM_MODE=CLM1PT, DATM_CLMNCEP_YR_START=2018, DATM_CLMNCEP_YR_END=2024,
#   ATM_NCPL=24, CCSM_BGC=CO2A, ELM_CO2_TYPE=diagnostic, all NTASKS/NTHRDS=1
```

Both routes are consistent. Route B operates purely at the CIME layer (no OLMT), so it cannot accidentally trigger AD/final spinup job generation and does not depend on OLMT's conda env — it is the lower-risk default for a pure transient reproduction. Route A is the most faithful to original provenance and is preferred if OLMT can be run transient-only safely. The owner should choose; neither is executed in this phase.

**Proposed reproduction sequence [A] (NOT executed):**

1. Create a new case under the campaign (names in §6) via Route A (OLMT transient-only from the campaign copy of `ABBY_ctrlvertsoc.cfg`) or Route B (`create_clone`/`replay.sh` into a new CASEDIR). Route B avoids inheriting stale locked files and cannot spawn spinup jobs.
2. Point SourceMods at the campaign's verified `SourceMods/control-efc/src.elm/` (or a frozen `control-baseline/` copy) — all three `.F90` are the required vertical-soil-carbon overrides.
3. Stage the same `finidat`, `fsurdat`, `paramfile` (`clm_params_c211124.nc`), and `fsoilordercon`; keep `check_finidat_*_consistency=.false.`.
4. **Change only the restart cadence:** `./xmlchange REST_OPTION=nyears REST_N=1` (keep `STOP_OPTION=nyears STOP_N=7`, `RUN_STARTDATE=2018-01-01`). This yields restarts at 2019-01-01 … 2025-01-01.
5. Keep `DOUT_S=FALSE` so every restart and its `cpl.r/elm.r/elm.rh*/rpointer` stay in RUNDIR (no archiver purge). Verify after the run that the full 2019–2025 restart set and matching `rpointer` files are present.
6. Build: the existing `EXEROOT` (`…_ad_spinup/bld/e3sm.exe`) can be reused **only if** SourceMods are unchanged from the control; since Phase 03 uses the unmodified control SourceMods, reuse is possible, but a fresh build in a campaign-owned `bld` is safer for provenance. (Decision deferred to owner; no build performed now.)

**Restart-retention caveat [I].** Setting `REST_N=1` is necessary but confirm no later cleanup step removes intermediates. `DOUT_S=FALSE` means no short-term archiver runs, so the main purge risk is the OLMT `manage_postproc.py` post-step seen in the case `.sh` wrapper. The reproduction should **not** invoke that OLMT post-processing (or should be verified not to delete restarts) — run the executable directly via a minimal Slurm script and keep the run dir intact.

**Treatment start [A].** The EFC treatment (2019–2024) should initialize from the reproduced control's **2019-01-01** `elm.r` restart. The exact CIME mode (branch vs hybrid vs startup-from-finidat) will be decided in Phase 04/05 after the restart exists; startup-from-`finidat` (mirroring the control's own mechanism, pointing `finidat` at the 2019-01-01 restart) is the simplest and is consistent with how the control itself was initialized. Branch mode would preserve exact calendar/reference semantics and is the alternative to evaluate.

---

## 5. Existing EFC data verification and no-leap conversion design (NOT executed)

**Verified header — `ABBY_ctrlvertsoc_lignin_vs_scalars.nc`:**

```
dimensions: time = 2190 ; soil_layer = 10 ;
double  lignin_mean(time,soil_layer), lignin_q025, lignin_q975,
        lignin_mean_minmax(time,soil_layer), t_scalar, w_scalar, tw_product
int64   time(time)   units="days since 2019-01-01 00:00:00"  calendar="proleptic_gregorian"
int64   soil_layer(soil_layer)
double  soil_node_depth_cm(soil_layer)
global: n_active_layers=10 ; description notes lignin_mean_minmax is ensemble mean min-max normalized to [0,1] per layer.
```

**Verified values (read-only Python):**

- `time` is monotonic increasing; raw integer values run `0,1,…,2190,2191` (last value 2191) with **exactly two `+2` gaps**: after 2020-02-28→2020-03-01 and after 2024-02-28→2024-03-01. Decoded first/last dates: 2019-01-01 → 2024-12-31. **⇒ Feb 29 of 2020 and 2024 are already absent; the data is already a 365-day/year series (6 × 365 = 2190 records).**
- `soil_node_depth_cm` (10 layers) = `[0.710, 2.792, 6.226, 11.887, 21.219, 36.607, 61.976, 103.803, 172.764, 286.461]` — exactly the first 10 of the 15 `soil_node_depths_cm` in the provenance JSON (the `texture_native_nlevsoi = 10` active layers). `soil_layer` index = 1..10.
- `lignin_mean_minmax`: shape (2190, 10); per-layer min = 0.0 and max = 1.0 for all 10 layers; **0 NaN**.
- `tw_product` range = `[0, 0.752]` — confirms the plan's caveat that min-max EFC differs from the legacy `t_scalar × w_scalar` (which is not bounded by 1 and is not forced to 0).

**Raw predictions file (`…_EFC_predictions.nc`)** is the full 15-layer ensemble across all EFC classes (carbohydrate, lignin, organic_n, monomern, inorganic_n/p, …), `time=2190`. **The derived 10-active-layer `scalar_comparison` file is the correct conversion input**, not the raw predictions, because it is already restricted to the active decomposition layers and aligned to the ELM scalars.

**Verified ELM calendar target.** The control history files use `calendar="noleap"`, `time:units="days since 2018-01-01 00:00:00"`. The EFC treatment covers 2019-01-01 onward.

**Conversion design [A] (to implement in Phase 02, NOT executed):**

- Output file (plan name): `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`.
- Emit `efc_lignin_scalar(time, levdcmp)` with `levdcmp = 10` (active layers), carrying the `lignin_mean_minmax` values **in record order, unchanged** (allow float round-trip only).
- **Rebuild the time coordinate**, do not merely relabel it: set `calendar="noleap"`, `units="days since 2019-01-01 00:00:00"`, and contiguous integer offsets `0..2189`. Because the source already omits Feb 29, mapping is a straight 1:1 record reindex (record *k* → offset *k*); verify this by decoding both axes to the same (year, month, day) and asserting equality for all 2190 records.
- Add a `levdcmp` coordinate and `soil_node_depth_cm` metadata (10 depths, same order) so the Fortran reader can assert layer alignment.
- Store provenance: source file path + checksum, normalization method ("Option A, per-layer min-max to [0,1]"), and the explicit caveat that min=0 and the series uses full-period hindsight.
- Validation gate (independent re-check in Phase 02): 2190 records; strictly monotonic contiguous `noleap` days 0..2189; dates 2019-01-01..2024-12-31 with no Feb 29; 10 depths in the expected order; all values finite and in [0,1]; reject any constant/degenerate layer that would have made min==max.

---

## 6. Proposed ELM reader / namelist / code integration (NOT implemented)

**Verified substitution point.** In `DecompCascadeCNMod.F90`, subroutine `decomp_rate_constants_cn` (signature at line 626; called from `EcosystemDynMod.F90:452` as `decomp_rate_constants_cn(bounds, num_soilc, filter_soilc, canopystate_vars, soilstate_vars, ch4_vars, cnstate_vars)`), the `use_vertsoilc` branch assigns per pool:

```fortran
decomp_k(c,j,i_litr1) = k_l1 * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt
decomp_k(c,j,i_litr2) = k_l2 * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt
decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt   ! <-- EFC target
decomp_k(c,j,i_soil1..4) = k_s* * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt
decomp_k(c,j,i_cwd)      = k_frag * t_scalar(c,j) * w_scalar(c,j) * depth_scalar(c,j) * o_scalar(c,j) / dt
```

**The EFC treatment changes only the `i_litr3` line in this branch**, replacing `t_scalar(c,j) * w_scalar(c,j)` with `efc_lignin_scalar(c,j)` while keeping `k_l3`, `depth_scalar(c,j)`, `o_scalar(c,j)`, and `/ dt`. All other pools and both scalar-diagnostic computations (`T_SCALAR`, `W_SCALAR`, `O_SCALAR`) remain untouched, so those history fields stay identical. **[V]** that this is a one-line structural change in the vertical branch. The non-vertical branch (not used by this case) and the spinup blocks (`scalaravg_col` accumulation; `spinup_state==1 .and. year>=40` division) must be left intact; they are inactive in the 2019–2024 transient run but should not be disturbed.

**Default-OFF requirement [A].** Guard the substitution with a logical (e.g. `use_efc_lignin`, default `.false.`). When off, the original `i_litr3` assignment runs verbatim, giving bitwise-identical decomposition — this is the Phase 05 regression requirement.

**Date lookup / restartability [A].** Inside the routine call `get_curr_date(year, mon, day, sec)` from `elm_time_manager` (public API verified: `get_curr_date`, `get_curr_calday`, `get_step_size`) and map (year, mon, day) to the EFC record index. Deriving the index from the **calendar date** (not an internal step counter) makes it restart-safe. `ColumnDataType.F90` already imports `get_curr_date`, so the pattern is established in this exact source tree. EFC is prescribed daily and held constant across sub-daily steps within a date.

**Namelist choice — recommend a separate `efc_lignin.nml` [A].** `elm_inparm` is declared in `main/controlMod.F90` across many `namelist /elm_inparm/` continuation groups; adding to it requires editing `controlMod.F90` **and** the ELM `buildnml` (`components/elm/cime_config/buildnml`), raising risk and touching the build/namelist generator. A dedicated lightweight `efc_lignin.nml` read directly by the new reader module avoids both and keeps the change confined to SourceMods. Trade-off: a separate nml is not auto-staged by `buildnml`, so the run script must place it in RUNDIR; this is acceptable and explicit.

**New module build mechanism — verified.** This E3SM version uses the full-model CMake build:

- `components/CMakeLists.txt` (L98–99) globs `${CASEROOT}/SourceMods/src.*` and registers them as `CMAKE_CONFIGURE_DEPENDS` (so edits trigger reconfigure).
- `components/cmake/build_model.cmake` (L46) calls `gather_sources(${FILEPATH_DIRS} …)`.
- `gather_sources` in `components/cmake/cmake_util.cmake` (L9–28) globs each Filepath dir for `*.F90` (and `.F`, `.c`, `.cpp`, `.F90.in`), de-duplicated **by basename, first-match-wins**, with the SourceMods directory placed first.

Consequences (verified): a SourceMod with an **existing** basename *overrides* the upstream file (how the three current overrides work); a **new** basename such as `EfcLigninForcingMod.F90` is simply appended to the source list and compiled — **no edit to any component `CMakeLists.txt` is required**. This confirms the plan's preferred modular `EfcLigninForcingMod.F90` is build-compatible.

**I/O placement [A].** Read the small EFC array **once at initialization** (ELM init phase), using the PIO wrapper `ncd_io` (`components/elm/src/main/ncdio_pio.F90.in`) or a plain NetCDF read in the reader module. Keep the loaded array in module state as `efc_lignin_scalar(nlevdecomp, ndays)` or similar. **No per-timestep disk I/O**, and no I/O inside device/accelerator regions. For this single-point run MPI decomposition is trivial (one column), but guard the read to the IO/master rank and broadcast, and keep the array host-resident; validate thread/OpenACC safety before any GPU build (not relevant on pm-cpu).

**Startup validation [A].** On load, abort with an informative error (no silent fallback) if: EFC dates do not cover the run dates; layer count ≠ `nlevdecomp` active layers; depth ordering mismatches; any non-finite or out-of-[0,1] value.

---

## 7. Validation criteria and known risks/blockers

**Baseline reproducibility criteria (diagnostics verified available):**

- Model calendar `noleap`; `ncdump` and `ncks` both on PATH. **[V]**
- **Annual `elm.h0`** (8 files, `hist_nhtfrq=-8760`) contains: `LITR3C`, `LITR3C_vr`, `LITR3_HR`, `T_SCALAR`, `W_SCALAR`, `O_SCALAR`, `TSOI`, `H2OSOI`, `TOTSOMC`, `TOTSOMN`, `TOTLITC`, `HR` (`levgrnd=15`, `levdcmp=15`). **[V]**
- **Hourly `elm.h1`** (8 files, 8760 rec/yr) contains `K_LITR3(time, levdcmp, lndgrid)` units `1/s` ("litter 3 potential loss coefficient"), plus `K_LITR1/2`, `K_SOIL1`, `T/W/O_SCALAR`, `LITR3C`, `LITR3_HR`, `TSOI`, `H2OSOI`. **[V]** `K_LITR3` is the primary EFC-vs-control comparison diagnostic and is only on h1 (hourly), not h0.
- Comparison plan [A]: reproduced control vs original at common timestamps for the fields above; expect near-bitwise agreement if SourceMods/params/forcing/finidat are identical, else document and justify any non-bitwise differences (e.g. build/compiler differences). Use h1 for `K_LITR3` and scalars; h0 for pools/budgets.

**Known risks and blockers:**

1. **Use the correct cfg (resolved).** The authoritative `ABBY_ctrlvertsoc.cfg` (in `…/ABBY/config/`) matches the deployed case and is the correct driver. The residual risk is confusing it with the *different* `elm-olmt/config_files/NEON_ctrl/ABBY_ctrl.cfg`/`ABBY_ctrl2.cfg` (non-vertsoilc experiments), which would silently build the wrong case. Mitigation: reproduce only from the authoritative cfg or the generated-case `replay.sh`; if using OLMT, constrain it to the transient stage so the existing AD/final spinups are not regenerated. **Not a blocker.**
2. **Restart retention.** `REST_N=1` is required and the OLMT post-processing step must not purge intermediates. Mitigation: run the executable via a minimal Slurm script without `manage_postproc.py`, keep `DOUT_S=FALSE`, and verify the 2019–2025 restart set afterward. **[A]**
3. **Build reuse vs provenance.** Reusing the spinup `e3sm.exe` is possible for the unmodified-control reproduction but mixes provenance across cases. A clean campaign-owned build is safer. Decision deferred. **[A]**
4. **Non-bitwise reproduction.** Even with identical inputs, a rebuilt executable or different module environment can cause tiny numerical differences. Capture `software_environment.txt`/module list and compiler, and define a numeric tolerance up front. **[A]**
5. **Option A scientific caveat (from plan).** Min-max normalization sets each layer's minimum to 0, drops absolute cross-layer abundance, uses full-period hindsight, and is not a calibrated kinetic law. This is a structural sensitivity test, not a validated parameterization. Carry this caveat into every downstream log. **[A]**
6. **Separate nml staging.** A standalone `efc_lignin.nml` is not auto-staged by `buildnml`; the run script must copy it into RUNDIR, or the model aborts at the EFC load. **[A]**
7. **Layer-count coupling.** EFC provides 10 active layers; ELM `nlevdecomp` for this surface is 15 `levdcmp` with vertical soil C. The reader must define exactly how the 10 EFC layers map onto `i_litr3`'s `j=1..nlevdecomp` loop (apply to the top 10 active layers; decide behavior for layers 11–15 — likely leave them on the original `t_scalar*w_scalar` or on EFC's deepest value; this is a **science decision for the owner**, flagged for Phase 04). **[A]**

No hard blockers were found that prevent moving to Phase 02 or Phase 03 after approval.

---

## 8. Recommended next phase and proposed plan changes

**Recommended order [A].** Phase 02 (EFC forcing export) and Phase 03 (control reproduction) are independent after this preflight. Recommend **Phase 02 first**: it needs no compute, is quickly and independently verifiable, and produces the forcing the later phases consume. Phase 03 (the 7-year reproduction) can start in parallel as a Slurm job since it does not depend on the forcing file. The model treatment (Phase 05/06) waits for both gates.

**Minimal safe next sequence (Phase 02) [A]:**

1. Write a small, versioned converter in `scripts/` (or within `efc-model-refactor`) that reads the attempt3 comparison NetCDF and emits `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` per §5.
2. Run the §5 validation gate independently and record input checksum + summary in `log/02_efc_input.md`.
3. Do not touch source, cases, or existing data.

**Proposed amendments to `Implementation_Plan.md` (for owner approval — NOT applied):**

- **A1.** Record in the plan that the authoritative driver config is `/pscratch/…/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg` (verified to match the deployed case), and that the similarly named `elm-olmt/config_files/NEON_ctrl/ABBY_ctrl.cfg`/`ABBY_ctrl2.cfg` are *different, older non-vertsoilc experiments* and must not be used for this control. Reproduction may use the authoritative cfg (OLMT, transient stage only) or the generated-case `replay.sh`. (Corrected after owner pointer; supersedes the preliminary "cfg not found" note.)
- **A2.** Clarify that the original control used `REST_N=7` (hence a single 2025-01-01 restart), and that reproduction must set `REST_N=1`; note `DOUT_S=FALSE` so no archiver purge occurs, and that OLMT post-processing must be excluded from the reproduction run to protect intermediate restarts.
- **A3.** State that the control initialization is `RUN_TYPE=startup` + `finidat` (final-spinup 0201-01-01 restart) with `check_finidat_*_consistency=.false.` — not hybrid/branch/`GET_REFCASE` — so the plan's "branch/hybrid/continuation as applicable" language can be narrowed for the control itself.
- **A4.** Add a decision item: mapping of the 10 EFC active layers onto the 15 `levdcmp` decomposition layers for `i_litr3` (behavior for layers 11–15). This is a science choice to settle before Phase 04.
- **A5.** Confirm (and record) that the EFC forcing conversion is a pure 1:1 record reindex because Feb 29 is already omitted in the source; the plan's "regenerate the numerical coordinate" instruction is satisfied by reindexing to contiguous `noleap` offsets with no record dropping.

These are proposals only; the plan file was not edited.

---

## 9. Read-only commands actually executed and important evidence

All commands were read-only inspection (`ls`, `find`, `git status/log/describe/rev-parse`, `cat`, `sed`, `grep`, `diff`, `md5sum`, `ncdump -h`, `xmlquery`, and a read-only Python `netCDF4` check). No files were created or modified except this report. No `git checkout/pull/fetch/reset`, no builds, no `create_newcase`, no Slurm submissions.

Representative commands and evidence:

- `git -C /global/homes/t/tianyihu/E3SM_Hu status -sb / rev-parse HEAD / describe --tags --always --dirty / log --oneline -5`
  → HEAD `c5c57db25b68…`, branch `v3.1.0-alpha-masterconfig/soil_decomp`, describe `v3.1.0-alpha-20-gc5c57db25b`, clean except untracked `components/gcam/`.
- `md5sum` across the three SourceMods locations → identical trio (`5e3b79…`, `07d0f0…`, `03835a…`).
- `diff` of each SourceMod vs `components/elm/src/{data_types,biogeochem}/…` → vertical-soil-carbon fixes described in §3; `ColumnDataType` line 26 corrects malformed upstream `use` line.
- `xmlquery` on `ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` → `RUN_TYPE=startup`, `GET_REFCASE=FALSE`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2018-01-01`, `STOP_N=7`, `REST_N=7`, `DOUT_S=FALSE`, `EXEROOT=…_ad_spinup/bld`.
- `cat user_nl_elm` → `finidat` = final-spinup 0201-01-01 restart; consistency checks `.false.`; `use_vertsoilc=.true.`; rich `hist_fincl2`.
- `ls -la <run dir>` → single restart set at 2025-01-01; `rpointer.*` all point to 2025-01-01; 8× h0 (annual) and 8× h1 (hourly).
- `md5sum` staged `clm_params.nc` vs `/global/cfs/.../clm_params_c211124.nc` → identical (`6b5a2ee2ca7e8dc30e29dc101bace882`).
- `cat replay.sh` → exact `create_newcase --compset I20TRCNPRDCTCBC --res hcru_hcru --mach pm-cpu` + full `xmlchange` list.
- `cat` of authoritative `…/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg` → `case_names=ABBY_ctrlvertsoc`, `use_vertsoilc=.true.`, `srcmods=…/SourceMods/control`, `paramfile=clm_params_c211124.nc`, `nyears_trans=7`, `trans_startyear=2018` — matches the deployed case.
- `cat` of `elm-olmt/.../ABBY_ctrl.cfg`/`ABBY_ctrl2.cfg` → `use_vertsoilc=.false.`, `srcmods=…/control_hyscaler`, `paramfile=…clm_params_c211124_0.nc` — different, older experiments, not this control.
- `ncdump -h` + Python on `ABBY_ctrlvertsoc_lignin_vs_scalars.nc` → `time=2190`, `soil_layer=10`, `lignin_mean_minmax` in [0,1] with 0 NaN, Gregorian time with Feb 29 omitted (two `+2` gaps), 10 depths matching provenance.
- `ncdump -h` on `elm.h1` → `K_LITR3(time, levdcmp, lndgrid)` units `1/s`; calendar `noleap`.
- `grep`/`read` on `DecompCascadeCNMod.F90`, `EcosystemDynMod.F90`, `elm_time_manager.F90`, `controlMod.F90`, `components/CMakeLists.txt`, `components/cmake/build_model.cmake`, `components/cmake/cmake_util.cmake` → substitution line, caller signature, public date API, `elm_inparm` location, and SourceMods/CMake gather-by-basename build behavior.

---

**End of Phase 01 preflight. Awaiting owner review and explicit authorization before Phase 02/03. No implementation, build, or submission was performed.**
