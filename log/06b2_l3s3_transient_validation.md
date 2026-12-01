# Phase 06B2 — LITR3+SOIL3 EFC transient experiment

**Date:** 2026-11-30  
**Campaign plan:** `Implementation_Plan.md` v0.7 (`3acc580`)  
**Implementation:** `f06ec9de5a02899f9b4f236cbac3f79113d16af4`  
**OLMT:** `elm-olmt-efc` `d25b76ae2610c88fb95118ab1ac8b4dec7ccce5b`  
**E3SM:** `/global/homes/t/tianyihu/E3SM_Hu` `c5c57db25b68d8bc87e28f1ff60e6e849939af67` (unchanged)  
**Host:** Perlmutter `login26`; compile/run/analysis on pm-cpu.

This is the operational record. Fortran and scripts live in git; do not treat this note as a patch log.

## Verdicts

| Gate | Result |
|---|---|
| Isolated LITR3+SOIL3 executable (not LITR3-only) | **PASS** — SHA `e163e451…` ≠ `0d4fad5a…` |
| New OFF vs accepted 06B OFF (h0/h1 common scientific arrays + all annual restarts 2020–2025) | **PASS** — exact (`max_abs=0`, `n_diff=0`) |
| Dual-pool ON coverage, sidecar, termination | **PASS** — 52,560 physical hours; `use_efc_lignin=.true.` + frozen Option A |
| ON `K_LITR3` and `K_SOIL3` EFC formula | **PASS** — max resid \(7.4\times10^{-15}\) and \(5.3\times10^{-16}\) s⁻¹ |
| OFF native formulas for LITR3, SOIL3, LITR1, LITR2 | **PASS** |
| vs_off / vs_l3only diagnostic acceptance | **PASS** (no 04D pilot equality required) |

The ensemble profile choice (LITR3-only vs LITR3+SOIL3) remains **pending review**. Phase 06C is not started.

## Implementation

`SourceMods/control-efc-l3s3/` is a complete copy of `SourceMods/control-efc/`. The only scientific-code change is in `DecompCascadeCNMod.F90` inside the existing `use_vertsoilc` loop: `use_efc_lignin` assigns both `i_litr3` (`k_l3`) and `i_soil3` (`k_s3`) with the same prescribed scalar; the later unconditional native `i_soil3` assignment is removed so each target is written once. OFF arithmetic, non-vertical branch, `is_lignin(i_soil3)`, transfer fractions, and C/N/P accounting are unchanged. SOIL3 turnover is of the **whole** pool.

Comment-only: `EfcLigninForcingMod.F90` header now names both target pools. Reader/clock/scalar mapping are unchanged.

## Build and cases

OLMT empty `exeroot` compiled into  
`<campaign>/ABBY/efc_l3s3_off_06b2/.../bld/e3sm.exe`  
(job **62282972**, `qos=regular_1`, 00:18:07; intel / mpich / craype `ftn` 2.7.35, `-O2`). Shared was first submitted and cancelled while stuck on Priority. ON reuses this binary (launcher `srun` path verified). Compact logging retained.

| | OFF | ON |
|---|---|---|
| Config | `configs/ABBY_efc_l3s3_off_06b2.cfg` | `configs/ABBY_efc_l3s3_on_06b2.cfg` |
| Job | **62283934** COMPLETED 00:04:07 (e3sm.exe 00:02:43) | **62284746** COMPLETED 00:04:11 (e3sm.exe 00:02:50) |
| Sidecar | `use_efc_lignin=.false.` (no file) | `.true.` + frozen Option A path |
| Launcher snapshot | `scripts/run_abby_efc_l3s3_off_06b2.slurm` | `scripts/run_abby_efc_l3s3_on_06b2.slurm` |

Effective setup matches accepted 06B: `I20TRCNPRDCTCBC`, startup, 2019-01-01 → 2025-01-01 exclusive, `STOP_N=6`, `REST_N=1`, `RESUBMIT=0`, `ATM_NCPL=24`, `dtime=3600`, DATM CLM1PT `2018 2018 2024`, `hist_mfilt=1,8760` `hist_nhtfrq=-8760,-1`, `use_vertsoilc=.true.`, `use_nofire=.true.`, `spinup_state=0`, same 2019 finidat and `clm_params_c211124.nc`. Hourly `hist_fincl2` adds `K_SOIL3`, `SOIL3_HR`, `LITR3C_TO_SOIL3C`, `SOIL2C_TO_SOIL3C`, `SOIL3C_TO_SOIL4C`, `SOIL3C_vr`.

`decomp_depth_efolding` is not present in staged `lnd_in`. Closeout established 0.33 m from the staged `clm_params.nc` via the ParamsShareInst read path (see `log/06b2_l3s3_closeout.md`). `k_l3` / `k_s3` were read from that staged file and match `clm_params_c211124.nc` (`k_s3=0.0014009809156281` day⁻¹). For this historical run, `ksec(p)=[1-exp(-k_p·dt/86400)]/dt`.

## OFF regression (required before ON)

Compared to `ABBY/efc_off_06b/.../run`. Common scientific h0/h1 variables agree exactly. All six annual restarts 2020-01-01 through 2025-01-01 agree exactly on physical state arrays. Additional new-only fields (`K_SOIL3` hourly) are excluded from the byte-identity requirement. 52,560 physical hours; one init-boundary record ending 2019-01-01.

## Dual-pool ON formula check

Both recorded potential coefficients match:

`K_LITR3 = ksec(l3) × EFC(day,j) × depth(j) × O`  
`K_SOIL3 = ksec(s3) × EFC(day,j) × depth(j) × O`

using beginning-of-interval dates. Zero-valued EFC layers (288 layer-hours) were not used as divisors. Unchanged `K_LITR1`/`K_LITR2` remain native T×W on the treatment. Same-run native-formula reconstruction of those pools is outside the targeted EFC acceptance scope (closeout); hydrothermal feedback does not invalidate a same-run reconstruction. Treatment-minus-reference LITR1/LITR2 diagnostics are retained.

Native reconstruction of `K_SOIL3` from T×W on the new OFF run matches the recorded field (max resid \(1.6\times10^{-15}\) s⁻¹). That same reconstruction is used for 06B LITR3-only ON, which did not save `K_SOIL3`; those curves are labeled reconstructed.

## Scientific response (noleap 2019–2024)

Duration-weighted hourly integrals except where noted. LITR3_HR and SOIL3_HR are HR components (not stacked with HR). No independent C/N/P budget reconstruction.

**LITR3+SOIL3 ON minus matched new OFF** (both `K_SOIL3` recorded):

| Quantity | Cumulative Δ (g C m⁻²) |
|---|---|
| GPP | −33.5 |
| ER | +8.5 |
| HR | +22.5 |
| LITR3_HR | +5.3 |
| SOIL3_HR | +18.7 |
| NEE | +42.0 |
| LITR3C→SOIL3C | +13.0 |
| SOIL2C→SOIL3C | −0.8 |
| SOIL3C→SOIL4C | +15.3 |

Annual-mean h0 stocks in 2024 vs OFF: LITR3C −19.6, SOIL3C −16.0, TOTLITC −23.2, TOTSOMC −1.8 g C m⁻². Hydrothermal |ΔTSOI| peak **2022-04-13 22:00** layer 1 (0.71 cm), +5.41 K. |ΔH2OSOI| peak **2022-01-07 04:00** layer 4 (11.9 cm), +0.060 m³ m⁻³. O_SCALAR changed in 0.29% of layer-hours. That divergence is evidence about the prescribed-forcing approximation, not an implementation failure.

**LITR3+SOIL3 ON minus accepted 06B LITR3-only ON** (incremental SOIL3 extension, including feedback):

| Quantity | Cumulative Δ | Source |
|---|---|---|
| GPP | −76.6 g C m⁻² | hourly |
| ER | −10.1 | hourly |
| HR | +24.0 | hourly |
| LITR3_HR | +5.3 | hourly |
| NEE | +66.6 | hourly |
| SOIL3_HR | +20.8 | annual h0 mean × duration |
| LITR3C→SOIL3C | +12.9 | annual h0 |
| SOIL2C→SOIL3C | −0.6 | annual h0 |
| SOIL3C→SOIL4C | +17.0 | annual h0 |

Hourly `SOIL3_HR` and cascade transfers are **unavailable** on the 06B LITR3-only reference (not in that hourly `hist_fincl2`); they were not manufactured from annual means. 2024 annual-mean stocks vs LITR3-only: LITR3C −20.3, SOIL3C −20.8, TOTLITC −31.8, TOTSOMC −4.5 g C m⁻². TSOI peak remains 2022-04-13 22:00 layer 1 (+5.52 K vs LITR3-only). H2OSOI peak for this pair is **2022-02-21 22:00** layer 1 (+0.057 m³ m⁻³), not the vs-OFF date.

Three-case annual h0 means: `figures/06b2_l3s3/tables/three_case_annual_h0.csv`.

## Figures

`figures/06b2_l3s3/vs_off/` and `figures/06b2_l3s3/vs_l3only/`. Event titles/dates/layers are taken from each pair. `K_SOIL3` vs LITR3-only uses a dashed reconstructed native T×W reference. Three-case flux cadence: monthly `fig09`, daily `fig09b`, native h1 hourly `fig09c` (see closeout).

Closeout (effective inputs, simplified ON rate scope, flux time series Fig08/09, figure/metadata fixes): `log/06b2_l3s3_closeout.md`.

## Remaining decision

Which SourceMods profile to use for Phase 06C ensemble production is **not** decided here. Accepted LITR3-only implementation and 06B cases remain available. No ensemble, surrogate, MCMC, AD, or final-spinup jobs were launched.
