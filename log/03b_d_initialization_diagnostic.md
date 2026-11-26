# Phase 03B-D — Initialization vs Executable Attribution

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Final status: PASS** — the controlled three-way comparison cleanly **attributes** the soil temperature/moisture divergence to the **executable build**, not to startup-vs-branch initialization.
**Governance:** no E3SM/OLMT source changes, no rebuild, no EFC, one new diagnostic job only; existing cases/restarts, `Implementation_Plan.md`, and prior reports untouched.

## 1. Diagnostic setup and executable provenance

| Case | Initialization | Executable | h1 file |
|---|---|---|---|
| 03B-A | CIME **branch** (nrevsn 2019) | original `a4659c45…` | `…restart_origexe….elm.h1.2019-01-01-03600.nc` |
| 03B-C | **startup** `finidat` (2019) | new OLMT `f0fd33c3…` | `…prep….elm.h1.2019-01-01-00000.nc` |
| 03B-D (new) | CIME **branch** (nrevsn 2019) | new OLMT `f0fd33c3…` | `…restart_newexe….elm.h1.2019-01-01-03600.nc` |

03B-D was cloned from the 03B-C OLMT transient (`create_clone`, no `--keepexe`), the new OLMT executable was copied in (SHA256 `f0fd33c3c902e980726f4517de91f2441d982d3e79b7be45a918014b5ed2f845`, verified; **no rebuild**), configured as a genuine branch restart (`RUN_TYPE=branch`, `RUN_REFCASE=ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC`, `RUN_REFDATE=2019-01-01`, `RUN_REFTOD=00000`, `GET_REFCASE=FALSE`, `CONTINUE_RUN=FALSE`, `STOP_N=1`, `REST_N=1`, `DOUT_S=FALSE`), the startup `finidat` cleared (`' '`), and the complete 2019 restart set + `rpointer.*` staged with the verified Phase 03B-A procedure. The generated `lnd_in` uses `nrevsn = 'ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc'` and `finidat=' '` (true branch, not startup). The two executables genuinely differ: `a4659c45…` (03B-A) vs `f0fd33c3…` (03B-C/03B-D).

## 2. Existing-output first-hour and depth-dependent findings (D1)

Comparing the pre-existing 03B-A and 03B-C (which differ in **both** init and exe), hourly, aligned by `time_bounds` (8759 shared 2019 hours):
- `TSOI`: 0.62 K at hour 1 → ~1.9 K by day 1 → **annual max 19.54 K at 2019-07-15 21:00, surface layer 0**.
- `H2OSOI`: ~1e-4 at init → **annual max 0.357 at 2019-08-22, layer 0**; `W_SCALAR` max 1.0 (same time/layer); `T_SCALAR` max 0.971 (mid-July).
- Differences **concentrate in the top layers (0–2) and decay with depth** (layer 14 ~3e-4) — a surface-driven signal whose maximum is **seasonal (summer), not at initialization**.

D1 alone cannot attribute this because 03B-A vs 03B-C conflates initialization and executable. D2/D3 separate them.

## 3. Preflight configuration comparison

03B-D namelists vs the two references (paths filtered):
- **vs 03B-C:** the **only** differences are initialization (`finidat` external-restart → `finidat=' '` + `nrevsn`; `drv_in start_type startup → branch`) plus campaign param-path locations. `datm_in` identical. ⇒ 03B-D vs 03B-C holds executable, physics, and forcing constant and isolates **initialization method**.
- **vs 03B-A:** both use `start_type=branch` and the same `nrevsn`; `use_vertsoilc=.true.`, `use_nofire=.true.`, `spinup_state=0`, `bgc cnp rd ctc methane`, CO2 367 diagnostic, `start_ymd 20190101` all match. The only non-physics difference is the `hist_fincl2` **output-variable list** (03B-D/03B-C use the shorter OLMT list lacking `LITR3_HR`/`TOTSOMC`/`TOTSOMN`); this changes only which diagnostics are written, not the simulation. ⇒ 03B-D vs 03B-A isolates the **executable build** (on the intersection of available variables).

## 4. Slurm execution

| Item | Value |
|---|---|
| Script | `scripts/run_abby_2019_branch_newexe_03bd.slurm` (foreground `srun`, checksum-verified, logs retained) |
| Job ID | `62002539` |
| State / ExitCode | `COMPLETED` / `0:0`; elapsed `00:00:36` |
| Branch evidence | `cpl.log`: `restart file from rpointer= ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.cpl.r.2019-01-01-00000.nc`; `SUCCESSFUL TERMINATION` |
| Model dates | `20190102 → 20200101` (2019 calendar year; did not repeat 2018) |
| Outputs | `elm.h1.2019-01-01-03600` (8760 hourly), `elm.h0.2020-01-01`, `elm.r.2020-01-01`; logs retained |

## 5. Numerical comparisons (D3)

Aligned by decoded `time_bounds`, restricted to the hourly intervals fully within 2019. In-2019 interval counts: 03B-A 8760, 03B-C 8759, 03B-D 8760. Shared: D–C 8759 (1 cmp_only = 03B-D's extra first-hour), D–A 8760. Per-variable max abs diff / RMSE (level/time of max):

**INITIALIZATION effect — 03B-D vs 03B-C (exe constant = new OLMT):**

| Var | max_abs | RMSE | max at | lev |
|---|---|---|---|---|
| TSOI | **0.625 K** | 3.6e-3 | 2019-01-01 01:00 | 1 |
| H2OSOI | 1.21e-3 | 2.0e-5 | 2019-01-02 19:00 | 0 |
| T_SCALAR | 1.12e-2 | 7.7e-5 | 2019-01-01 01:00 | 1 |
| W_SCALAR | 1.37e-3 | 4.8e-5 | 2019-01-01 01:00 | 6 |
| K_LITR3 | 1.45e-9 | 1.1e-11 | 2019-01-29 | 6 |
| LITR3C | 1.63e-3 | 8.8e-4 | 2019-12-29 | 0 |
| HR | 1.32e-7 | 2.3e-9 | 2019-01-01 01:00 | 0 |

The initialization difference is a **small first-hour transient that damps out**: TSOI 0.62 K at hour 1 → 0.14 K (h6) → 0.03 K (h24) → 0.003 K (h720); annual max 0.62 K, annual mean 0.002 K.

**EXECUTABLE effect — 03B-D vs 03B-A (both branch):**

| Var | max_abs | RMSE | max at | lev |
|---|---|---|---|---|
| TSOI | **19.54 K** | 2.26 | 2019-07-15 21:00 | 0 |
| H2OSOI | 0.357 | 4.1e-2 | 2019-08-22 02:00 | 0 |
| T_SCALAR | 0.971 | 7.8e-2 | 2019-07-15 22:00 | 0 |
| W_SCALAR | 1.000 | 1.3e-1 | 2019-08-22 02:00 | 0 |
| K_LITR3 | 1.18e-7 | 1.2e-8 | 2019-08-22 | 0 |
| LITR3C | 3.76 | 1.77 | 2019-10-27 | 0 |
| HR | 9.2e-6 | 2.0e-6 | 2019-09-10 | 0 |

**2020-01-01 ELM restart (physical arrays, fill-masked; metadata separated):**
- D vs C (init only): physical max abs diff **0.058** (`litr2c_vr`), 153/420 arrays differ slightly. Metadata differing includes `timemgr_rst_start_ymd`/`ref_ymd`/`nstep` (branch vs startup bookkeeping).
- D vs A (exe only): physical max abs diff **202** (`cwdc_vr`), then `litr2c_vr` 121, `annsum_npp` 47, `totvegc` 43 — the same magnitude as 03B-C-vs-control. Metadata differing is only `tempavg_*` (both are branch-2019, so `timemgr_rst_*_ymd` are **identical**).

## 6. Attribution of initialization versus executable effects

The two effects differ by ~1.5 orders of magnitude and are cleanly separated:

| Quantity | Initialization (D vs C) | Executable (D vs A) |
|---|---|---|
| TSOI max abs diff | 0.62 K (hour 1, decays) | **19.54 K** (July, surface) |
| TSOI RMSE (2019) | 3.6e-3 K | **2.26 K** |
| H2OSOI max | 1.2e-3 | **0.357** |
| 2020 restart physical max | 0.058 | **202** |

**The executable build is the dominant source of the soil temperature/moisture divergence; startup-vs-branch initialization contributes only a small, rapidly damped first-hour transient (~0.6 K, gone within a day).** The new-executable branch run (03B-D) does **not** reproduce the original-executable branch run (03B-A); it still shows the full ~19.5 K summer surface divergence. The restart-metadata pattern corroborates this: D-vs-A (both branch) shows identical calendar/timestep metadata yet large physical differences, while D-vs-C (same exe) shows negligible physical differences with only init-bookkeeping metadata differing.

This maps to kickoff **Outcome B/C**: a branch restart with the new executable did **not** eliminate the discrepancy, so the divergence is **not** attributable to startup initialization. The remaining cause is the difference between the two executable builds — the Phase 03 reused binary (`a4659c45`, compiled during the earlier AD spinup) versus the Phase 03B-B OLMT build (`f0fd33c3`, built this campaign from the baseline SourceMods). The differences are largest in summer surface soil temperature (the most compiler/optimization-sensitive part of the surface energy balance), consistent with build-level numerical differences (compiler/flags/library versions), not a scientific-configuration or initialization error.

## 7. Recommendation for OLMT initialization architecture

- **Do not** prioritize extending OLMT with `external_branch` as a fix for the soil T/moisture divergence: the diagnostic shows branch restart does **not** remove it (the executable does). Startup-from-`finidat` is adequate for initialization — it adds only a ~0.6 K first-hour transient that damps within a day. (`external_branch` may still be desirable later for exact-restart reproducibility, but it is not the remedy here and is **not** authorized now.)
- **Before EFC (Phase 04), resolve the executable question.** Recommended next step (for owner approval; **not** executed here): characterize the two builds (compiler, flags, module/library versions, `software_environment.txt`), and decide which executable the EFC experiment will use. The cleanest path is to run **both the EFC-ON treatment and its EFC-OFF baseline with the same executable and the same initialization**, so the build-level differences cancel and the residual is attributable solely to the lignin scalar. Under that matched design, the EFC-OFF regression is expected to be bitwise-identical regardless of which build is chosen.
- A further original-executable **startup** test (to confirm the exe effect also appears under startup) could sharpen the attribution but is **not authorized** in this phase; the current branch-vs-branch exe contrast is already conclusive.

## Deliverables
- `log/03b_d_initialization_diagnostic.md` (this report)
- `log/03b_d_comparison_summary.json` (machine-readable three-way + restart comparison)
- `scripts/compare_three_way_03bd.py` (time-bounds-aligned, 8760-interval three-way comparison)
- `scripts/run_abby_2019_branch_newexe_03bd.slurm` (diagnostic run script)
- Diagnostic case `case/ABBY/restart_diagnostic/ABBY_ctrlvertsoc_restart_newexe_I20TRCNPRDCTCBC` + outputs; job `62002539`.

**Status: PASS** — controlled attribution established: the soil T/moisture divergence is driven by the **executable build**, not by startup initialization. Stopping; `external_branch` implementation and Phase 04 require owner approval.
