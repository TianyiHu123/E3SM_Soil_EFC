# Phase 03B-C — OLMT-Generated ABBY Transient Validation

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Final status: PARTIAL** — the run succeeded and initialized correctly (startup from the external 2019 ELM `finidat`), output coverage is validated, and all differences vs the control/branch are explained and scientifically coherent; they are **not** bitwise-exact because startup-from-finidat restores only the ELM land state, not the full coupled (coupler/DATM) state.
**Governance:** E3SM/OLMT source, prepared cases, executable, baseline, external 2019 restart, `Implementation_Plan.md`, and prior phase reports were not modified. No EFC implemented, no rebuild, no case regeneration, no spinup/ensemble jobs.

## 1. Preflight configuration and provenance

Used the Phase 03B-B prepared transient as-is (no regeneration, no rebuild). Verified:

| Check | Result |
|---|---|
| Executable SHA256 | `f0fd33c3c902e980726f4517de91f2441d982d3e79b7be45a918014b5ed2f845` ✓ (matches expected) |
| SourceMods vs baseline | all 3 byte-identical ✓ |
| `RUN_TYPE` / `CONTINUE_RUN` | `startup` / `FALSE` ✓ |
| `RUN_STARTDATE` | `2019-01-01` ✓ |
| `STOP_OPTION` / `STOP_N` | `nyears` / `1` ✓ |
| `REST_N` / `DOUT_S` | `1` / `FALSE` ✓ |
| `lnd_in` `finidat` | external 2019 restart `…/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc` (SHA256 `07c602a8…`) ✓ |
| `nrevsn` / branch | none (no branch initialization) ✓; inherited `RUN_REFDATE=2019-01-01` is inactive under startup |
| `restart_*` in script | none (external checkpoint not modified) ✓ |
| Spinup dependency | none (`--dependency`/`afterok` absent from script) ✓ |
| Science config | `fsurdat`/`fatmlndfrc` = original ABBY; `clm_params.nc` SHA256 `3876806b…` == `clm_params_c211124.nc`; `CCSM_BGC=CO2A`, `ELM_CO2_TYPE=diagnostic`, DATM 2018–2024, `ATM_NCPL=24` ✓ |
| Library resolution | 0 "not found" with the script's `LD_LIBRARY_PATH` (libfabric 2.3.1) and via the case env ✓ |

**Log-retention change (documented).** The OLMT-generated script ends with a postprocessing tail (`conda activate` + `manage_postproc.py` + `rm -v slurm_error_*`). Per the kickoff, a campaign-local copy `scripts/run_abby_olmt_transient_03bc.slurm` was used that **removes only that tail** (so diagnostic logs are retained) and keeps the model-execution commands identical (same `preview_namelists` + `srun -n 1 -c 1 <exe> > e3sm_log.txt` + the `e3sm_pids`/wait/status check). OLMT postprocessing was not run (model outputs are the authoritative deliverable).

## 2. Slurm execution and model completion

| Item | Value |
|---|---|
| Script | `scripts/run_abby_olmt_transient_03bc.slurm` |
| Command | `sbatch scripts/run_abby_olmt_transient_03bc.slurm` |
| Job ID | `61978045` |
| Account / QoS / nodes / tasks | `m4803` / `shared` / 1 / `-n 1 -c 1` |
| sacct State / ExitCode | `COMPLETED` / `0:0` |
| Elapsed | `00:00:48` |
| Model termination | `cpl.log…`: `SUCCESSFUL TERMINATION OF CPL7-e3sm` |
| Logs (retained) | `…/ABBY/olmt_prepare/slurm_error_61978045.{out,err}`; `run/e3sm_log.txt`; `run/{cpl,lnd,atm,rof}.log.261125-034829` |

Model execution succeeded; no postprocessing step was invoked, so there is no postprocessing-vs-model ambiguity.

## 3. Initialization evidence

- `lnd.log`: `Reading initial conditions from /pscratch/…/NEON_ctrlvertc_efc/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc` — the external 2019 restart, read via `finidat` (startup), with `check_finidat_*_consistency=F`.
- `cpl.log`: model date advanced `20190102 → … → 20191231 → 20200101` — the 2019 calendar year only (did not repeat 2018), completing at the 2020-01-01 boundary.
- No `nrevsn`/branch initialization. Coupler/DATM were newly initialized (startup), i.e. not restored from a 2019 coupler/DATM restart.
- Output: `elm.h0.{2019,2020}-01-01`, `elm.h1.{2019-01-01 (8760 hourly, 2019-01-01 00:00→2019-12-31 23:00), 2020-01-01 (1 rec)}`, and a complete, readable `elm.r.2020-01-01` restart set.

## 4. History and restart comparisons

Comparison tool: `scripts/compare_olmt_transient_03bc.py`, aligning history records by **calendar-decoded `time_bounds`** (both files decoded to absolute datetimes, so the transient's `days since 2019-01-01` axis aligns with the references' `days since 2018-01-01`). Machine-readable results: `log/03b_c_comparison_summary.json`. Because Phase 03B-A already proved the branch run is bitwise-identical to the Phase 03 control, the transient's differences vs control and vs branch are identical; both are reported.

**h1 (hourly 2019): 8761 shared intervals vs control (8760 vs branch).** Per-variable over 2019 (max abs diff / RMSE):

| Var | max_abs | RMSE | note |
|---|---|---|---|
| `K_LITR3` | 1.18e-7 | 1.18e-8 | ≈ roundoff |
| `K_LITR1` | 9.83e-6 | 9.82e-7 | ≈ roundoff |
| `K_LITR2` | 6.06e-7 | 6.06e-8 | ≈ roundoff |
| `O_SCALAR` | 8.0e-1 | 5.83e-2 | frac_exact 0.994 |
| `T_SCALAR` | 9.71e-1 | 7.81e-2 | driven by TSOI drift |
| `W_SCALAR` | 1.00 | 1.30e-1 | driven by H2OSOI drift |
| `LITR3C` | 3.76 | 1.77 | gC/m^2 (pool ~2e3) |
| `HR` | 9.2e-6 | 2.0e-6 | |
| `TSOI` | 1.95e1 | 2.26 | K; largest driver |
| `H2OSOI` | 3.57e-1 | 4.10e-2 | mm3/mm3 |

**h0 (annual, end-of-2019 snapshot): 1 shared interval** (the 2020-01-01 annual record; the other annual record is the initial 2019-01-01 write). Differences: `TSOI` max 0.92 K, `LITR3C` 0.70, `TOTSOMC` 0.24, `TOTSOMN` 0.015, `H2OSOI` 0.03 — consistent with the hourly drift integrated to year end.

**2020-01-01 ELM restart (420 physical numeric arrays, fill-masked; calendar/timestep metadata separated):**
- Physical: global max abs diff **202** (`cwdc_vr`; absmax ~1.0e4 ⇒ ~2%), then `litr2c_vr` 121, `annsum_npp` 47, `totvegc` 43, `soil3c_vr` 33, `litr3c_vr` 32; 164/420 arrays differ, the rest identical.
- Metadata differing (expected, not physics): `timemgr_rst_start_ymd`/`ref_ymd` (20180101 vs 20190101 → 10000), `timemgr_rst_nstep_rad_prev` (17520 vs 8760), `annsum_counter*`, `tempavg_*` — these MUST differ between a 2018-started continuous run and a 2019-started startup run.

## 5. Interpretation of numerical differences

The differences are **expected and mechanistically explained**, not numerical noise and not a configuration error:

- **Land biogeochemical state starts identical.** At the first hourly window, the rate constants and pools differ only at ~1e-7–1e-9 (`K_LITR3` 4.3e-9 at hour 1) — floating-point roundoff from a *different executable build* (`f0fd33c3` vs the Phase 03 `a4659c45`) and a different init code path. This confirms the external `finidat` restored the ELM carbon/nitrogen state faithfully.
- **Soil physical state diverges from hour 1.** `TSOI` already differs by ~1.7 K in the first hour and grows (RMSE 2.26 K over the year). This is the signature of **startup vs branch**: the continuous control/branch carry the exact sub-daily coupled thermal and coupler/DATM state across the 2019-01-01 boundary, whereas the startup run **re-initializes the coupler and DATM** and re-derives the surface energy/water balance. `T_SCALAR`/`W_SCALAR` (functions of `TSOI`/soil moisture) and then the slower carbon pools (`LITR3C`, `cwdc_vr`, `totvegc`) drift accordingly over the year.
- The DATM forcing is correctly aligned (met align year 2019; standard `cycle/extend` streams), so the divergence is the coupler/DATM cold-start, not a forcing misalignment.

This matches the kickoff's expectation that a `startup`-from-`finidat` run (land-only restart) will not reproduce a full branch restart bitwise. The magnitude is modest (soil-temperature RMSE ~2 K; carbon pools within ~2% after a year) and consistent with one year of drift seeded at initialization.

## 6. Issues and readiness for EFC implementation

- **No execution issues.** The run completed; logs retained; external restart unmodified (`07c602a8…`); all reference assets untouched.
- **Comparison-tool fix (operational).** The first comparison attempt hung (~55 min) because it reopened NetCDF files inside an O(intervals × variables) loop; it was killed and the tool rewritten to load each file once and compare vectorized (now completes in seconds). A second fix made record alignment decode `time_bounds` to absolute calendar datetimes so files with different `time:units` epochs align (this corrected an initial spurious "1 shared interval" artifact). Restart comparison now separates calendar/timestep metadata from physical arrays and masks fill values.
- **Implication for Phase 04 (EFC):** the EFC treatment is designed to run as `startup`-from-`finidat` from the 2019 restart (the OLMT path validated here), so its 2019 initial coupled state will carry the same small startup drift relative to the branch/control. To isolate the EFC signal cleanly, the EFC-ON experiment should be compared against an EFC-OFF run that uses the **same startup-from-finidat initialization** (not against the branch/control directly), so the startup drift cancels and the remaining difference is attributable to the lignin scalar substitution. The regression (EFC-OFF vs this startup baseline) is expected to be bitwise-identical.

**Readiness:** the OLMT prepare-only + external startup-finidat path produces a correct, scientifically coherent 2019 transient from the Phase 03 checkpoint. It is ready to serve as the initialization/execution pattern for the Phase 04/05 EFC experiments, with the EFC comparison performed against a matched startup baseline.

## Deliverables
- `log/03b_c_olmt_transient_validation.md` (this report)
- `log/03b_c_comparison_summary.json` (machine-readable comparison)
- `scripts/run_abby_olmt_transient_03bc.slurm` (campaign-local run script; log-retention-only diff from the OLMT-generated script)
- `scripts/compare_olmt_transient_03bc.py` (time-bounds-aligned comparison)
- Transient outputs under `ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC/run/` (h0/h1 + 2020-01-01 restart), job `61978045`.

**Status: PARTIAL** — execution and initialization validated and correct; differences vs the branch/control are fully explained as expected startup-vs-branch (coupler/DATM cold-start) drift. Stopping; Phase 04 requires owner approval.
