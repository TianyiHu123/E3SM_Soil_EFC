# Phase 06B2 closeout — LITR3+SOIL3 EFC validation and diagnostics

**Date:** 2026-11-30  
**Baseline reviewed implementation:** `78c5fe50e097cd8d1ab82318b97f253d5e89f2da`  
**Closeout analysis job:** Slurm **62344644** COMPLETED 00:03:57 (`qos=shared`)  
**Python:** `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`  
**Simulations:** unchanged accepted 06B2 OFF/ON and 06B LITR3-only ON. No new ELM jobs.

This is a bounded validation/diagnostic closeout before Phase 06C, not a new experiment. Implementation_Plan.md is unchanged.

## Final acceptance

| Check | Result |
|---|---|
| Unit tests `tests/efc/test_hist_lib.py` | **PASS** |
| Unit tests `tests/efc/test_06b2_closeout.py` (acceptance, effective-input reader, flux aggregation) | **PASS** |
| OFF vs accepted 06B OFF (h0/h1 + restarts 2020–2025) | **PASS** — exact (`max_abs=0`) |
| OFF native K_LITR1/2/3 and K_SOIL3 | **PASS** |
| Dual-pool ON recorded K_LITR3 / K_SOIL3 vs EFC formulas | **PASS** — resid \(7.42\times10^{-15}\) / \(5.31\times10^{-16}\) s⁻¹ |
| Physical coverage 52,560 hours both 06B2 cases | **PASS** |
| vs_off pairwise (required recorded rates, coverage, restarts) | **PASS** |
| vs_l3only pairwise (treatment K_LITR3+K_SOIL3; reference recorded K_LITR3; reconstructed K_SOIL3 diagnostic only) | **PASS** |

**Overall closeout acceptance: PASS.** Ensemble profile choice remains pending review. Phase 06C is not started.

## A — Rate-validation scope

OFF keeps native-formula reconstruction of recorded K_LITR1, K_LITR2, K_LITR3, and K_SOIL3, plus the exact OFF regression.

Dual-pool ON requires recorded K_LITR3 and K_SOIL3 against the EFC formulations using the run’s staged `k_l3`/`k_s3`, `dtime=3600` s, prescribed daily scalar, `decomp_depth_efolding=0.33` m, oxygen scalar, and `ksec(p)=[1-exp(-k_p·dt/86400)]/dt`. LITR1/LITR2 native-formula reconstruction is **not** an ON acceptance criterion. Those pools still use native T×W in the current Fortran; same-run reconstruction is outside the targeted EFC acceptance scope. Hydrothermal feedback does not invalidate a same-run reconstruction; it is simply not required here. Treatment-minus-reference LITR1/LITR2 diagnostics are retained (fig02b).

A missing required recorded treatment rate is never replaced by a reconstructed value. For the LITR3-only reference, recorded K_LITR3 is validated against EFC; missing K_SOIL3 is filled from native T×W as a **labeled diagnostic** (`reconstructed_native_TxW`). Agreement with that construction formula is not independent validation (`independent_validation=false`, `required=false`).

Failed required checks for **both** treatment and reference enter pairwise acceptance.

## B — Effective-input provenance

Runtime namelist is CIME-staged **`lnd_in`** (not `elm_in`). Reader: `scripts/efc_run_inputs.py`. Missing required settings are reported; they are not silently defaulted and marked verified.

| Item | 06B2 OFF / ON (and 06B LITR3-only ON) |
|---|---|
| Namelist | `.../run/lnd_in` |
| `dtime` | 3600 s, from namelist |
| `use_vertsoilc` | `.true.` |
| `finidat` | SHA `07c602a8…` (matches intended 2019-01-01 restart) |
| Staged paramfile | `run/clm_params.nc` SHA `3876806bdaf2c432…` |
| Source paramfile | `clm_params_c211124.nc` — **same SHA** as staged; k_l3=0.0140989243795016, k_s3=0.0014009809156281 day⁻¹ |
| `decomp_depth_efolding` | **0.33 m** from staged paramfile. Namelist entry **absent** (expected). ParamsShareInst reads `decomp_depth_efolding` from the parameter NetCDF (`SharedParamsMod.F90`); that read path was confirmed in the pinned E3SM source. Not inferred from the missing namelist key. |
| `hist_nhtfrq` / `hist_mfilt` | `-8760,-1` / `1,8760` |
| `hist_fincl1` | **absent** from `lnd_in`. Annual stream uses ELM defaults; this is recorded, not treated as a verified explicit list. |
| `hist_fincl2` | multiline list including SR, K_LITR3, and (06B2) K_SOIL3, SOIL3_HR, transfers |
| EFC sidecar | OFF: `use_efc_lignin=.false.` (no file). ON: `.true.` + Option A SHA `650f61d1…` |
| DATM | CLM1PT `2018 2018 2024` (yearAlign, yearFirst, yearLast) |

No runtime input contradiction was found. Rate checks used these run-specific values.

## C — Diagnostic corrections

- fig03 legend moved above the bars; SR (purple) distinct from SOIL3_HR (brown). Footnote states SR ≠ HR and nested HR components are not stacked.
- Endpoint metadata is derived from files present in each rundir. All three cases have restarts 2020-01-01 through 2025-01-01. Instantaneous restart TOTSOMC/TOTLITC, h1 last-hour means, and h0 annual means are labeled separately. The inherited Phase 05 note that OFF retained only the 2025 restart does **not** apply to 06B2.
- vs_l3only event figures label reconstructed native T×W K_SOIL3 (dashed), consistent with fig02c. Event dates remain dynamically selected (TSOI 2022-04-13 22:00 both pairs; H2OSOI 2022-01-07 04:00 vs_off, 2022-02-21 22:00 vs_l3only).

## D — Flux inventory and new figures

Hourly `h1` on all three cases records **SR** (`long_name`: total soil respiration (HR + root resp); `units`: gC/m^2/s; `cell_methods`: time: mean). HR is not substituted for SR. AR and NPP are **annual h0 only**; they are not fabricated into hourly/daily series. Hourly SOIL3_HR and SOIL3 cascade transfers are on the 06B2 cases only, not 06B LITR3-only ON.

Aggregation: decoded physical interval bounds, noleap, beginning-of-interval assignment, init-boundary excluded, incomplete days left missing (not zero). Daily totals = Σ (rate × interval duration) for complete 24 h days, g C m⁻² day⁻¹. Monthly mean daily flux = monthly integral / n complete physical days. 30-day rolling mean is centered, full-window (14 d before + day + 15 d after); incomplete edges are missing. Daily and monthly integrals match hourly-derived annual totals within rtol \(10^{-8}\) / atol \(10^{-6}\) g C m⁻² for every plotted variable.

Products under `figures/06b2_l3s3/`:

- `vs_off/fig08a_daily_flux_abs.{png,pdf}` and `fig08b_daily_flux_diff.{png,pdf}`
- `vs_l3only/fig08a_…`, `fig08b_…`
- Fig09 three-case cadence family (common h1 variables only):
  - `fig09_three_case_monthly_flux.{png,pdf}` — monthly mean of daily totals
  - `fig09b_three_case_daily_flux.{png,pdf}` — daily totals from h1
  - `fig09c_three_case_hourly_flux.{png,pdf}` — native h1 hourly integrals
- CSV daily/monthly/hourly series, pairwise diffs, rolling means, and `flux_variable_provenance.json`

## Fig09 cadence addendum (hourly and daily)

h1 is **hourly** (`hist_nhtfrq=-1`, 52,560 physical hours). It is not a daily history stream. The three Fig09 panels use the same cases (OFF, LITR3-only ON, LITR3+SOIL3 ON), the same variable list, and the same interval rules (noleap, beginning-of-interval, init-boundary excluded, missing records omitted not zero-filled).

| Figure | Native source | What is plotted | Units |
|---|---|---|---|
| fig09c | h1 hourly mean rate | hour integral = rate × 3600 s | g C m⁻² h⁻¹ |
| fig09b | sum of those 24 hour integrals | daily total on complete days | g C m⁻² day⁻¹ |
| fig09 | monthly integral / n complete days | mean daily flux in the month | g C m⁻² day⁻¹ |

Hourly sums match daily totals on all 2,190 noleap days for every plotted variable and case (`max_abs=0`). Job **62347819** COMPLETED 00:01:04 (`qos=debug`).

**On all three h1 streams:** SR, HR, GPP, NEE, ER, LITR3_HR, LITR1_HR, LITR2_HR, CWDC_HR.

**Not on h1 (no hourly/daily Fig09 series):** AR, NPP, SOIL1_HR, SOIL2_HR, SOIL4_HR (annual h0 only). SOIL3_HR and the SOIL3 cascade transfers are on 06B2 h1 but **absent from LITR3-only h1**, so they are omitted from the three-case overlay (not filled from annual means).

The 2019–2024 seasonal envelope in fig09c/09b matches fig09. Hourly GPP/NEE show the expected diurnal band; daily and monthly traces remove that band. Treatment–reference offsets remain largest in 2023–2024 heterotrophic fluxes. No causal mechanism is claimed.

ELM NEE sign convention is preserved (negative = net uptake). Nested respiration components are not summed as independent fluxes.

## Seasonal / interannual findings (descriptive)

LITR3+SOIL3 ON minus matched 06B2 OFF, 2019–2024 duration-integrated hourly totals (g C m⁻²):

| Variable | Cumulative Δ |
|---|---|
| GPP | −33.5 |
| NEE | +42.0 |
| ER | +8.5 |
| SR | +15.7 |
| HR | +22.5 |
| LITR3_HR | +5.3 |
| SOIL3_HR | +18.7 |

Annual h0 mean × duration (not expanded to daily): AR −14.0, NPP −19.5 g C m⁻².

The 2019–2022 ON−OFF differences in GPP, ER, SR, and HR are mostly negative; 2023–2024 reverse sign, so the six-year cumulative NEE difference is dominated by the last two years. Daily fig08b and monthly fig09 show the same seasonal cycle with a larger 2023–2024 heterotrophic offset. SR increases less than HR over the six years (root-respiration contribution to SR is not separated here). This experiment does not establish a causal mechanism or observational improvement.

LITR3+SOIL3 ON minus accepted LITR3-only ON (hourly where both record the field): GPP −76.6, NEE +66.6, ER −10.1, SR +6.4, HR +24.0, LITR3_HR +5.3. Hourly SOIL3_HR is unavailable on that reference; annual h0 SOIL3_HR Δ is +20.8 g C m⁻².

## Changed scripts and artifacts

Scripts: `efc_run_inputs.py`, `efc_hist_lib.py` (`depth_factor` e-folding argument; paramfile now includes `decomp_depth_efolding`), `validate_olmt_06b2.py`, `analyze_efc_historical_06b2.py`, `efc_flux_series_06b2.py`, `plot_efc_diagnostics_06b2.py`, `tests/efc/test_06b2_closeout.py`, analyze/plot Slurm helpers.

JSON: `log/06b2_l3s3_validation_summary.json`, `log/06b2_l3s3_vs_{off,l3only}_summary.json`, diagnostic statistics.

Figures/tables: `figures/06b2_l3s3/`.

## Limitations (not blockers)

- `hist_fincl1` is not listed in staged `lnd_in`; annual defaults are not independently enumerated.
- vs_l3only hourly SOIL3_HR and cascade transfers are absent; annual h0 contrasts are labeled separately.
- AR/NPP have no hourly record; they appear only in annual h0 products.
- fig09 omits SOIL3_HR because it is not common to all three hourly streams.
- CWDC_HR is recorded but near zero in these cases.
- After the analysis job, `reference_K_SOIL3.required` on vs_off was aligned to **true** because that field was fully recorded and the native check had already passed; the code now requires a recorded native reference K_SOIL3 whenever it is present.

Accepted simulation directories, forcing, executables, and both SourceMods profiles were not modified.
