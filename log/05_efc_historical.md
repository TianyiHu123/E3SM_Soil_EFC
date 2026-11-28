# Phase 05 — Full Historical ABBY EFC-ON Treatment (2019–2024)

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Pilot-closeout commit:** `fdc3b59bebbe0d74bc50f79be3547cc9d2432776`
**E3SM:** `c5c57db…` unchanged; OLMT `9b41863…` unchanged; production `control-efc` SourceMods + executable `0d4fad5a…` unchanged (git-clean)
**Date:** 2026-11-28
**Result:** the six-year EFC-ON treatment ran to completion; the prescribed daily/layer EFC multiplier is applied correctly across the full record (525,600 layer-hour checks), the first year reproduces the pilot bitwise, non-lignin rates keep their native formulas, and the ON−OFF response is physically coherent with small, bounded hydrothermal feedback. **Validation: PASS.**

## 1. Provenance (verified)

| Item | Value |
|---|---|
| Executable | `build/efc_compile_followup/bld/e3sm.exe`, SHA-256 `0d4fad5a…` (reviewed; `control-efc` git-clean) |
| finidat | 2019 restart SHA-256 `07c602a8…` |
| EFC forcing | `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`, SHA-256 `650f61d1…` (full unchanged 2,190-day product; Option A, reference period 2019–2024; not subset/renormalized) |
| OFF counterfactual | `efc_off_04c` six-year EFC-OFF run |

## 2. Case, job, coverage

CASEROOT `case/ABBY/efc_on_historical_05/ABBY_efc_on_historical_05_I20TRCNPRDCTCBC`;
RUNDIR `ABBY/efc_on_historical_05/…/run`. Effective config: `I20TRCNPRDCTCBC`,
`RUN_TYPE=startup`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2019-01-01`,
`STOP_N=6 nyears → 2025-01-01`, `REST_N=1`, `RESUBMIT=0`, `DOUT_S=FALSE`,
`dt=3600 s`/`ATM_NCPL=24`, `use_vertsoilc=.true.`, `use_nofire=.true.`,
`hist_mfilt=1,8760`/`hist_nhtfrq=-8760,-1`, `clm_params_c211124.nc`, finidat
consistency off. DATM `CLM1PT.ELM_USRDAT 2018 2018 2024` → model 2019–2024 read
forcing 2019–2024. `<RUNDIR>/efc_lignin.nml`: `use_efc_lignin=.true.` + verified
forcing path. Intended differences vs OFF: isolated paths, EFC enabled.

Job **`62143498`** `COMPLETED` exit `0:0`, 3:10; **SUCCESSFUL TERMINATION at
YMD,TOD=20250101 0**. EFC init: *"ENABLED; records=2190 layers=10"*, *"coverage OK
segment [20190101..20241231]"*. Annual restarts **2020, 2021, 2022, 2023, 2024,
2025** written (`REST_N=1`). 7 h0 + 7 h1; forcing years 2019–2024. No EFC errors;
no raised CN balance errors.

## 3. Stage C — Validation (all PASS)

- **Coverage/calendar:** 52,560/52,560 physical hourly intervals (0 missing / 0 extra), 2,190 daily EFC records, **no Feb 29**; month/year transitions present (2020 & 2024 Feb-28→Mar-1; the final interval `2024-12-31 23:00 → 2025-01-01 00:00` uses the 2024-12-31 EFC value — no 2025 record needed). Initialization-boundary records separated by decoded bounds.
- **First-year reproducibility vs the pilot:** **EXACT** — 8,760 shared 2019 physical intervals, `max_abs_diff = 0.0`, `n_diff = 0`. Same executable/inputs/config reproduce the pilot's 2019 bitwise; the longer stop alone does not perturb year 1.
- **Full-period rate application:** reconstructed `K_LITR3 = a_3·EFC(begin_date,j)·exp(−zsoi/0.33)·O_SCALAR_ON` (`a_3 = (1−exp(−k_l3·dt/86400))/dt = 1.63e-7 1/s`) over **525,600 layer-hours**: max abs residual **7.4e-15 1/s** vs magnitude-scaled tolerance **1.6e-12** (float32-justified); **0 missing forcing dates**; **288 zero-EFC layer-hours** checked directly; effective-multiplier recovery within 1e-6; boundary dates (2019-01-01, 2020-02-28/03-01, 2024-02-28, 2024-12-31) all ~1e-15. **ACCEPT.**
- **Intervention specificity:** `K_LITR1`/`K_LITR2` match the native `a_p·T_SCALAR·W_SCALAR·depth·O_SCALAR` (ON's own modifiers) within magnitude-scaled tolerance (1.4e-12 / 8.6e-14). Production source/exe unchanged. **ACCEPT.**

## 4. Stage D — Six-year scientific response (ON − OFF, signed)

### D1 Annual & cumulative carbon fluxes (interval-duration integrated, gC/m²)
| Flux | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | **cumulative** |
|---|---|---|---|---|---|---|---|
| GPP | +2.5 | +16.3 | +23.9 | +3.9 | −1.7 | −1.7 | **+43.1** |
| ER  | +1.2 | +8.2 | +10.2 | +1.6 | −3.9 | +1.3 | **+18.6** |
| HR  | −1.0 | −0.6 | +1.4 | +1.0 | −4.3 | +2.0 | **−1.45** |
| LITR3_HR | −3.3 | −1.8 | +2.2 | +0.7 | +2.2 | +0.0 | **+0.04** |
| NEE | −1.3 | −8.1 | −13.7 | −2.4 | −2.2 | +3.1 | **−24.5** |

(`K_LITR3` is a rate coefficient, not a flux, and is excluded from flux sums;
`LITR3_HR` is a component of `HR` and is not double-counted.) Signs: NEE more
negative (ELM sign: net C uptake) cumulatively, driven by a GPP increase larger
than the respiration increase in 2020–2021. Responses are interannually variable
(weather-coupled), not monotonic.

### D2 Stocks (h0 annual endpoints, signed ON−OFF, gC/m²; TOTSOMN gN/m²)
| Endpoint | LITR3C | TOTLITC | TOTSOMC | TOTSOMN |
|---|---|---|---|---|
| 2020-01-01 | +3.96 | +2.24 | −2.03 | −0.21 |
| 2021-01-01 | +15.89 | +11.82 | −8.58 | −0.87 |
| 2022-01-01 | +14.56 | +13.29 | −6.11 | −0.62 |
| 2023-01-01 | +11.75 | +8.86 | −1.46 | −0.17 |
| 2024-01-01 | +7.11 | +9.52 | −0.44 | −0.03 |
| 2025-01-01 | +0.76 | +8.63 | +2.74 | +0.28 |

Lignin litter C (`LITR3C`) accumulates early (peak +15.9 at 2021, as the EFC
multiplier lowers the mean lignin decomposition rate relative to t·w), then
relaxes toward the OFF level by 2025; total litter C stays elevated (+8.6 at 2025);
SOM C initially declines (less transfer from lignin) then recovers to +2.7 by 2025.
These are endpoint stock differences, not time-summed; the restart layer-sum proxy
(`log/05_historical_summary.json`) is a consistent trajectory indicator only.

### D3 Hydrothermal & oxygen
`TSOI` annual-mean ON−OFF: −0.002 (2019), −0.012 (2020), −0.020 (2021), −0.006
(2022), +0.0003 (2023), +0.0004 K (2024) — small, peaking 2021 and **relaxing**
thereafter (bounded, non-accumulating). `H2OSOI` annual-mean |Δ| ≤ 2.3e-4. Oxygen
(`O_SCALAR`) differs in only **0.23%** of valid layer-hours (1,219/525,600),
consistent with occasional anoxia-threshold crossings. The feedback is small and
does not grow across six years.

### D4 Balance evidence
ELM's own C/N balance checks ran without a raised balance error in `lnd.log`
(0 error lines; the `CMASS_BALANCE_ERROR` token is a history field-table name).
**No independent C/N/P budget reconstruction was performed** — the evidence is the
model's internal balance checks plus finite, physically-ranged diagnostics (0
non-finite values observed in the key fields).

## 5. Conclusions

1. **Implementation & time alignment — correct.** Daily/layer EFC applied exactly (525,600 layer-hour residuals ≤ 7e-15 1/s), complete coverage, correct noleap transitions and final-interval handling, first year bitwise-reproducible vs the pilot, non-lignin formulas preserved.
2. **Treatment response — direction & magnitude.** At ABBY, the Option-A EFC multiplier lowers the mean lignin decomposition rate relative to t·w, transiently accumulating lignin/total litter carbon (peak ~+16 gC/m² LITR3C at 2021, ~+9 gC/m² TOTLITC by 2025) with a modest cumulative net-uptake increase (NEE −24.5 gC/m²) dominated by a GPP response; SOM C ends slightly above OFF.
3. **Offline approximation (this ABBY experiment).** Hydrothermal/oxygen feedbacks are small and bounded over six years (annual-mean |ΔTSOI| ≤ 0.02 K, oxygen affected in 0.23% of layer-hours), supporting the practical use of the one-way prescription here. This does **not** establish general independence of EFC predictions from the altered model state, nor improved predictive skill or calibrated kinetics.
4. **Remaining questions.** A formal C/N/P budget closure was not computed; the GPP-led response pathway and the late SOM recovery warrant a dedicated budget analysis; longer integration (equilibrium), other sites, and calibrated kinetics are out of scope here.

This is a retrospective, prescribed-EFC sensitivity experiment with the accepted
Option A product. Further sites, ensembles, calibration, and coupled EFC
prediction require a subsequent phase.

## Deliverables
- `log/05_efc_historical.md` (this report)
- `log/05_execution_manifest.json`, `log/05_historical_summary.json`
- `scripts/run_abby_efc_on_historical_05.slurm`, `scripts/analyze_efc_historical_05.py`, `scripts/efc_hist_lib.py`
