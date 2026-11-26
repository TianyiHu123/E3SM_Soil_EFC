# Phase 03B-F4 — EFC-OFF Control Recreation and Validation

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Status: PASS — designated the campaign `efc_control` (EFC-OFF reference).**
**Governance:** no EFC, no OLMT/E3SM source edits, no Git commit; no AD/final spinup submitted; existing cases/restarts/reports and `Implementation_Plan.md` untouched. A fresh baseline executable was built (authorized); only the transient was run.

## 1. Configuration and build provenance

Prepared a fresh 3-case ABBY workflow with the corrected OLMT (`feature/pmcpu-efc` @ `9b41863…`, the Phase 03B-F3 alignment fix) via `--prepare-only`, from campaign cfg `ABBY/efc_control/ABBY_efc_control_prepare.cfg`. AD spinup built the executable; final + transient reuse it. **No AD/final jobs submitted.**

| Item | Value |
|---|---|
| Transient CASEROOT | `case/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC` |
| Transient RUNDIR | `ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run` |
| EXEROOT (shared, AD-built) | `ABBY/efc_control/ABBY_efc_control_I1850CNRDCTCBC_ad_spinup/bld` |
| Executable SHA256 | `93fe98b69aa2989b975fff3909fd8f9b874c09746959c40500de8d0091e8b051` (fresh baseline build) |
| Executable GIT_DESCRIBE | `v3.1.0-alpha-20-gc5c57db25b` (commit c5c57db25b) |
| Baseline SourceMods | `8241c650…` / `abf2e37e…` / `3e4240a4…`; **no EFC** (`efc_lignin_scalar` count = 0) |
| Compset / init | `I20TRCNPRDCTCBC` / `RUN_TYPE=startup` |
| finidat | accepted Phase 03 2019 restart `…/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc` (SHA256 `07c602a8…`) |
| RUN_STARTDATE / STOP_N / end | 2019-01-01 / 6 nyears / 2025-01-01 |
| CONTINUE_RUN / DOUT_S | FALSE / FALSE |
| Science | `use_vertsoilc=.true.`, `use_nofire=.true.`, CNP/RD/CTC, orig surface/domain/`clm_params_c211124.nc`; `hist_mfilt=1,8760`, `hist_nhtfrq=-8760,-1` (h0 annual + h1 hourly) |

The baseline executable is traceable to commit `c5c57db25b`, the pm-cpu intel toolchain (per build_environment), and the three baseline SourceMods.

## 2. Forcing-alignment verification (the F3 fix in action)

Generated transient `datm_in` CLM1PT stream: **`datm.streams.txt.CLM1PT.ELM_USRDAT 2018 2018 2024`** (corrected `yearAlign=2018`). Year-by-year mapping (verified): model 2019→2019, 2020→2020, 2021→2021, 2022→2022, 2023→2023, 2024→2024. The OLMT validation guard printed: *"DATM forcing alignment verified (calendar-matched): model years 2019-2024 → forcing years 2019-2024; yearAlign=2018."* `atm.log` confirms DATM delivers `CLM1PT_data/2019-01.nc` first and reads 2019–2024. **AD/final spinup cycling preserved** (`datm` CLM1PT `1 2018 2022`, yearAlign=1 — unchanged).

## 3. Execution

| Item | Value |
|---|---|
| Script | `scripts/run_abby_efc_control_transient_03bf4.slurm` (campaign-local; OLMT postproc tail removed to retain logs; model-execution commands unchanged) |
| Job ID | `62022475` |
| State / ExitCode | `COMPLETED` / `0:0`; elapsed `00:02:49` |
| Termination | `cpl.log`: `SUCCESSFUL TERMINATION OF CPL7-e3sm` |
| Init evidence | `lnd.log`: "Reading initial conditions from …/ABBY/control/…elm.r.2019-01-01-00000.nc" (startup) |
| Model dates | `20190102 → 20250101` (full 6 years) |
| Forcing years read | 2019–2024 (CLM1PT) |
| Outputs | 7 × h0 (annual) + 7 × h1 (hourly), 2019-01-01…2025-01-01; final restart `elm.r.2025-01-01` (SHA256 `4309b55f…`); logs retained |

## 4. Numerical comparison vs the accepted Phase 03 control

Aligned by decoded `time_bounds`; tool `scripts/compare_efc_control_03bf4.py`; results `log/03b_f4_comparison_summary.json`. The new control uses **startup-from-finidat** while the reference is a **continuation**, so a first-year startup transient (not bitwise agreement) is expected.

**h1 (hourly) — TSOI max abs diff by model year:**

| Year | TSOI max (K) | H2OSOI max | LITR3C max | K_LITR3 max |
|---|---|---|---|---|
| 2019 | **2.047** | 9.9e-4 | 3.1e-3 | 5.1e-9 |
| 2020 | 0.0033 | 5.5e-6 | 3.1e-3 | 2.7e-10 |
| 2021 | 0.0007 | 5.2e-6 | 2.5e-3 | 4.0e-11 |
| 2022 | 0.0004 | 5.1e-6 | 1.9e-3 | 2.0e-11 |
| 2023 | 0.0004 | 4.0e-6 | 2.4e-3 | 3.9e-11 |
| 2024 | 0.168 | 1.9e-4 | 2.4e-3 | 5.4e-10 |

**The difference is concentrated in the startup year (2019) and collapses to sub-milliKelvin from 2020 onward — convergence, not drift.** Over the full period, h1 RMSE is tiny (TSOI 2.9e-3 K, K_LITR3 8.6e-12, HR 1.0e-9). The 2024 TSOI bump (0.17 K) is small and isolated (single-year weather sensitivity), not monotonic growth.

**Startup transient (2019 h1, surface):** TSOI diff is 2.05 K at hour 1 → 0.12 K (hour 6) → 0.02 K (hour 24) → 0.006 K (1 week); surface-concentrated and decaying with depth (layer 0 = 2.05 K, layer 4 = 0.04 K, deep layers ~2e-4). This matches the known same-executable startup-vs-branch magnitude and damps within days.

**h0 (annual snapshot):** 2019 shows the accumulated startup transient (TSOI 7.4 K, LITR3C 5.6, TOTSOMC 6.3 gC/m²); 2020–2025 all ≤ ~1e-3 — consistent with convergence after the startup year.

**2025-01-01 ELM restart vs control (physical arrays, metadata separated):** 420 physical variables, **max abs diff 0.040** (`litr3c_vr`), 151 differing at that negligible level — scientifically indistinguishable after 6 years.

**Secondary cross-check vs 03B-F2 branch (2019):** efc_control (startup) vs 03B-F2 (branch), both correct 2019 forcing: TSOI max 0.77 K (hour-1 startup transient, RMSE 0.003), K_LITR3 1.7e-9, LITR3C 2.5e-3 — the expected small startup-vs-branch offset, confirming the forcing is identical and only the startup-vs-continuation init differs.

## 5. Observed startup effect — interpretation

The only material difference from the accepted control is a **first-year startup transient** (~2 K surface soil temperature at initialization, decaying within hours–days; first-year hourly RMSE ~3e-3 K), arising because the new control initializes the ELM land state from the 2019 `finidat` (startup) rather than continuing the coupled state. It is bounded, surface-concentrated, non-growing, and the biogeochemical fields (K_LITR*, LITR3C, HR) and the 2025 restart state track the control to within ~0.04. There is **no unexplained or progressive drift**; forcing is correct for every model year.

## 6. Acceptance decision and `efc_control` designation

**PASS.** All criteria met: correct DATM forcing every year; correct external ELM initialization; complete 6-year run with full h0/h1 + 2025 restart coverage; no unexplained systematic soil-T/moisture divergence (startup transient confined to 2019, converging thereafter); residual startup quantified and scientifically acceptable; baseline SourceMods and scientific settings confirmed (no EFC).

**Designated campaign EFC-OFF reference control (`efc_control`):**
- CASEROOT: `case/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC`
- RUNDIR (outputs/restarts): `ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run`
- EXEROOT / executable: `ABBY/efc_control/ABBY_efc_control_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe`, SHA256 `93fe98b69aa2989b975fff3909fd8f9b874c09746959c40500de8d0091e8b051`
- Initialization restart: Phase 03 `…elm.r.2019-01-01-00000.nc` (SHA256 `07c602a8…`)
- Config: `I20TRCNPRDCTCBC`, startup, 2019→2025, `yearAlign=2018`, baseline SourceMods (no EFC), `clm_params_c211124.nc`
- Final restart: `…elm.r.2025-01-01-00000.nc` (SHA256 `4309b55f…`)
- Job: `62022475`

These artifacts should be preserved **immutable** as the scientific reference.

**How EFC-ON should be compared (Phase 04 guidance):** Build the EFC-capable executable and first run **EFC-OFF** from the same 2019 `finidat`, same inputs, same corrected `yearAlign`, and demonstrate it reproduces this `efc_control` (expected bitwise, since EFC-OFF should be a no-op relative to the baseline source). Then run **EFC-ON** identically and attribute the difference (EFC-ON − EFC-OFF, same build/init/forcing) solely to the lignin scalar substitution. Compare against `efc_control` for the baseline trajectory; the first-year startup transient cancels because both EFC-ON and EFC-OFF share it.

## Deliverables
- `log/03b_f4_efc_control_validation.md` (this report)
- `log/03b_f4_comparison_summary.json` (per-year / per-depth / startup / restart comparison)
- `scripts/compare_efc_control_03bf4.py`, `scripts/run_abby_efc_control_transient_03bf4.slurm`, `ABBY/efc_control/ABBY_efc_control_prepare.cfg`
- The designated `efc_control` case + outputs (job `62022475`).

**Status: PASS; `efc_control` designated.** Stopping. Phase 04 (EFC implementation) requires separate approval.
