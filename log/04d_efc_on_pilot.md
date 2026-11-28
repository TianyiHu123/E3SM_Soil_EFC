# Phase 04D — 2019 EFC-ON Pilot

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Phase 04C closeout commit:** `5bcbb78e75256225f4d253aee01c77095ce22421` (Stage-A gate PASS → proceeded automatically)
**E3SM:** `c5c57db…` (unchanged); OLMT `9b41863…` (unchanged)
**Date:** 2026-11-28
**Result:** one-calendar-year EFC-ON pilot ran to completion with EFC enabled; the prescribed daily/layer EFC multiplier is applied to `K_LITR3` to within float32 history precision; non-lignin rates keep their native formulas; the ON−OFF response is physically coherent and the offline-prescription assumption holds over one year. **Pilot acceptance: PASS (implementation validated).**

## 1. Phase 04C closeout and progression

The strengthened 04C comparator (coverage/schema/mask/restart structural checks) re-analyzed the existing OFF vs `efc_control` outputs and returned **VERDICT PASS** (exit 0): complete physical coverage (h1 52560/52560 + 1 init; h0 6/6 + 1 init), matching calendar/dims/levdcmp, exact numerical agreement on every required history variable (`max_abs=0, n_diff=0, mask=0`), and the 2025 restart 418 physical arrays `max_abs=0, n_nonzero=0`. Gate conditions met → proceeded directly to the ON pilot (commit `5bcbb78`).

## 2. Executable and input identities

| Item | Value |
|---|---|
| Executable | `build/efc_compile_followup/bld/e3sm.exe`, SHA-256 `0d4fad5a…` (reviewed; `control-efc` SourceMods git-clean) |
| finidat | Phase 03 2019 restart, SHA-256 `07c602a8…` (verified) |
| EFC forcing | `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`, SHA-256 `650f61d1…` (verified; full unchanged file, Option A, reference period 2019–2024) |
| ON 2020 restart | `…elm.r.2020-01-01-00000.nc`, SHA-256 prefix `a38e137f…` |

## 3. Effective ON configuration and forcing alignment

`I20TRCNPRDCTCBC`, CNP/RD/CTC, `use_vertsoilc=.true.`, `use_nofire=.true.`,
`RUN_TYPE=startup`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2019-01-01`,
`STOP_N=1 nyears → 2020-01-01`, `clm_params_c211124.nc`, NEON ABBY surf/domain,
`hist_mfilt=1,8760`/`hist_nhtfrq=-8760,-1`, finidat consistency checks off. DATM
`CLM1PT.ELM_USRDAT 2018 2018 2024` → model 2019 reads forcing 2019.
`<RUNDIR>/efc_lignin.nml`: `use_efc_lignin=.true.`, forcing path verified present/
readable with the accepted checksum. Intended differences from Phase-04C OFF:
isolated case/output paths, one-year stop (`REST_N=1`), EFC enabled.

## 4. Job, termination, coverage

Job `62140313` `COMPLETED`, exit `0:0`, 38 s; `SUCCESSFUL TERMINATION … at
YMD,TOD=20200101 0`. EFC init log: *"EFC lignin forcing ENABLED; records=2190
layers=10"* and *"EFC coverage OK. segment [20190101..20191231] contained in
forcing"* — the live execution-segment coverage check passed (the full 6-year
forcing file legitimately contains records beyond the 2019 pilot segment).
Forcing year read = 2019. Outputs: h0 (2019,2020) + h1 (2019,2020, 8760 hourly) +
the 2020-01-01 restart. **No EFC date/layer/range errors; 0 non-finite values in
the key diagnostics; no CN balance abort** (the `CMASS_BALANCE_ERROR` lines are a
history field-table name, not a raised error).

*Run note:* the first submission (`62140249`) completed with EFC-ON but inherited
`REST_N=6` from the 6-year OFF clone, so it wrote no 1-year restart. A routine
config fix (`REST_N=1`) and resubmission produced the 2020-01-01 restart; the
scientific inputs were unchanged and the first attempt's logs are preserved under
`run/attempt1_norestart/`.

## 5. Rate reconstruction (did the intended scalar get applied?)

### 5.1 Diagnostic semantics (verified from source + output)
`K_LITR3` is the lignin (`i_litr3`) decomposition-rate coefficient, history units
`1/s`, dimensioned `(time, levdcmp, lndgrid)` with 10 active layers; `T_SCALAR`/
`W_SCALAR`/`O_SCALAR` are the temperature/moisture/anoxia modifiers on `levdcmp`.
h1 is hourly (`nhtfrq=-1`); each 1-hour interval is a single model step, so the
per-record average equals the step value — direct comparison is valid. The
initialization-boundary record (interval ending at the start instant) is excluded;
physical intervals use the **beginning-of-interval** date, consistent with the
production helper (startup selects the start date explicitly).

### 5.2 Independent reconstruction (model grid/params; no fitted coefficient)
```
k_l3_sec = (1 - exp(-k_l3_cn * dt/86400)) / dt      = 1.631e-7  1/s   (k_l3_cn=0.01409892 /day, dt=3600 s)
depth(j) = exp(-zsoi(j) / 0.33 m)                   (0.9787 … 2.4e-4 over layers 1..10)
expected_K_LITR3_ON(t,j) = k_l3_sec * EFC(begin_date(t), j) * depth(j) * O_SCALAR_ON(t,j)
```
Compared over **all 8759 physical hours × 10 active layers** against observed
`K_LITR3`:
- **max absolute residual 6.9e-15 1/s** (rate magnitude ~1e-7; max relative ~1.9e-7 — float32 history precision);
- effective-multiplier recovery (observed ÷ non-EFC factors, where `O_SCALAR` and depth are numerically safe) matches the **prescribed** per-layer daily EFC to **1.1e-7**;
- boundary/seasonal begin-dates — 2019-01-01, Feb 28, Mar 1, Jul 15, Dec 31 — all residual ~1e-15, with distinguishable per-layer EFC (e.g. Dec 31 layer-1 0.665 vs layer-10 0.321).

The prescribed daily/layer EFC values are applied correctly at every timestep and
layer, including daily transitions and the final December-31 interval. Tolerance
(~1e-6 absolute at these magnitudes) is set by float32 history precision, not
chosen after inspection.

## 6. Intervention specificity

- Production `control-efc` SourceMods and the executable (`0d4fad5a`) are unchanged from the reviewed implementation (git-clean).
- `K_LITR1` and `K_LITR2` still match their **native** formula `k_lp_sec · T_SCALAR · W_SCALAR · depth · O_SCALAR` (ON run's own scalars) to **1.2e-12 / 7.6e-14** — the non-lignin litter rates are untouched.
- `K_LITR3` differs from the OFF (t·w) formula in **every** physical record (the EFC multiplier replaces the temperature–moisture product); equal values occur only where EFC coincides with t·w or a modifier is zero.

## 7. ON−OFF 2019 response (paired efc_off_04c)

Max absolute change over the 2019 physical hours (relative to OFF magnitude):

| Field | max |Δ| | rel. to OFF | changed/total |
|---|---|---|---|
| K_LITR3 | 1.18e-7 1/s | 0.85 | 87590/87590 |
| K_LITR1 | 1.91e-6 | 0.16 | 66141/87590 (feedback) |
| K_LITR2 | 1.18e-7 | 0.16 | 66133/87590 (feedback) |
| T_SCALAR | 6.5e-3 | 4.0e-3 | feedback |
| W_SCALAR | 5.0e-2 | 5.0e-2 | feedback |
| O_SCALAR | 0.80 | 0.80 | 53 records (anoxia threshold) |
| LITR3C | 11.4 gC/m² | 5.0e-2 | 8759/8759 |
| LITR3_HR | 4.6e-7 | 0.44 | 8759/8759 |
| HR | 1.9e-6 | 0.13 | 8759/8759 |
| TOTSOMC | 6.3 gC/m² | 4.6e-4 | |
| TOTSOMN | 0.65 gN/m² | 4.8e-4 | |
| TSOI | 0.40 K (max over year) | 1.3e-3 | |
| H2OSOI | 5.4e-3 | 8.1e-3 | |

**Preliminary interpretation (sensitivity result, not calibrated kinetics):** the
EFC multiplier directly changes `K_LITR3` everywhere; the lignin litter pool and
its heterotrophic respiration respond (`LITR3C`, `LITR3_HR`), with a modest total
`HR` change. Non-lignin rates and the physical scalars shift only through coupled
feedback (their formulas are verified unchanged). Hydrothermal feedback is small
over one year — `TSOI` end-2019 per-layer |Δ| ≤ 0.0028 K and year-max 0.40 K (a
transient weather-coupled excursion), `H2OSOI` ≤ 5.4e-3 — supporting the offline
one-way prescription assumption at the one-year horizon. No universal hydrothermal
tolerance is asserted; ON/OFF equality of feedback-affected fields is **not** an
acceptance requirement.

## 8. Acceptance and limitations

All seven criteria met: (1) correct isolated configuration + full-year execution;
(2) successful live EFC loading + execution-segment coverage; (3) complete
required diagnostics + 2020 restart; (4) quantitative EFC↔rate consistency
(residual ~float32 precision); (5) native non-lignin calculation preserved;
(6) no implementation / invalid-value / balance problem; (7) documented
preliminary C and hydrothermal response.

**Limitations:** this is a **retrospective sensitivity** experiment with the
accepted Option A product — not calibrated enzyme kinetics, long-term
equilibrium, or cross-site generality. One year only (no accumulation/equilibrium
assessment). History fields are hourly averages; for 1-hour intervals this equals
the step value, so the rate check is exact at output precision. Deferred items
(upstream source-layer labels, physical-depth matching/remapping, Fortran parser
hardening, missing-value handling, spinup/other-modes/regional/online/GPU/
ensembles) remain deferred and untouched.

## 9. Readiness for the full historical treatment

The EFC-ON implementation is validated end-to-end: bitwise EFC-OFF equivalence
(Phase 04C) **and** quantitatively correct EFC-ON application + preserved
specificity (this pilot). The campaign is ready to plan the **full 2019–2024
EFC-ON treatment** (same executable/finidat/alignment, `STOP_N=6`, EFC ON) paired
against the Phase-04C `efc_off_04c` baseline, attributing EFC-ON − EFC-OFF to the
lignin scalar. **The full six-year treatment is not started in this phase.**

## Deliverables
- `log/04d_efc_on_pilot.md` (this report)
- `log/04d_pilot_summary.json` (rate reconstruction, non-lignin native, ON−OFF response, per-layer hydrothermal)
- `log/04d_execution_manifest.json` (provenance/checksums/job)
- `scripts/run_abby_efc_on_pilot_04d.slurm`, `scripts/analyze_efc_on_pilot_04d.py`
