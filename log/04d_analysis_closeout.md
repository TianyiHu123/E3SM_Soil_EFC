# Phase 04D — Analysis Closeout (coverage + rate-validation + interpretation)

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting commit:** `3b6cafb11efe2851926c52ed4b3cad5fedd5841a`
**Date:** 2026-11-28
**Result:** the 2019 pilot analysis is corrected and re-run over the **existing** pilot/OFF outputs (no model rerun). With complete 8760-hour coverage and an explicit, magnitude-justified rate-acceptance check, the pilot **PASSES**. The implementation conclusion is unchanged; several reported statistics and the interpretation wording are corrected. Supersedes the affected statements in `log/04d_efc_on_pilot.md` (retained as provenance).

## 1. Corrections (analysis only; existing outputs)

### A1 — complete physical coverage
The initial pilot analysis read only the `…h1.2019-01-01…nc` file (`glob(...)[0]`),
which holds the init-boundary record + 8759 physical hours ending 2019-01-01 01:00
… 2019-12-31 23:00. The **final physical hour** `2019-12-31 23:00 → 2020-01-01
00:00` is stored in the `…h1.2020-01-01…nc` file (1 record) and was **missed**
(reported "physical=8759"). A shared helper (`scripts/efc_hist_lib.py`) now reads
**all** files, keys records by full decoded interval bounds (incl. seconds, noleap),
separates the initialization-boundary record (end = run start instant), detects
duplicates/gaps, and verifies the expected hourly schedule. Corrected coverage:
**8760/8760 physical hours, 0 missing, 0 extra** (the final hour restored).

### A2 — dependable comparisons
The shared helper checks variable presence, keeps original dims before flattening,
reads layer vs column vars by rank, and reports duplicate/gap/one-sided issues.
The three rate diagnostics (`K_LITR1/2/3`) are checked only in the **hourly** stream
(they are not in the annual h0). Targeted regressions (`tests/efc/test_hist_lib.py`,
all pass): final-hour-in-next-named-file collected; exact-day complete; omitted
final hour flagged missing; duplicate interval detected.

### A3 — rate reconstruction as explicit acceptance
`K_LITR3_expected = a_3 · EFC(begin_date,j) · D_j · O_SCALAR_ON`, with
`a_p = (1−exp(−k_lp·dt/86400))/dt`, `D_j = exp(−zsoi_j/decomp_depth_efolding)`,
read from the effective inputs: `k_l3=0.0140989243795016 /day` (→ `a_3=1.631e-7 1/s`),
`decomp_depth_efolding=0.33 m`, `dt=3600 s`, `zsoi` = 10 active-layer node depths
(`clm_params.nc` in the matched case; the accepted `clm_params_c211124.nc`). Checked
over **all 8760 physical hours × 10 layers = 87,600 layer-hours**:
- **max abs residual 6.9e-15 1/s** vs a per-rate **tolerance 1.6e-12 1/s** (= 1e-5 × max rate magnitude ~1.6e-7; justified by float32 history precision, not chosen after inspection);
- **0 missing forcing dates**; **96 zero-EFC layer-hours** present and checked directly (not by division); **0 zero-`O_SCALAR`**; effective-multiplier recovery residual 1.1e-7;
- boundary dates (Jan 1, Feb 28, Mar 1, Jul 15, Dec 31) all residual ~1e-15 with distinguishable per-layer EFC. **ACCEPT.**
Non-lignin `K_LITR1/K_LITR2` match their **native** `a_p·T_SCALAR·W_SCALAR·D_j·O_SCALAR`
(ON's own modifiers) to 1.2e-12 / 7.6e-14, within magnitude-scaled tolerance. **ACCEPT.**
The analysis returns **nonzero** if coverage or either acceptance check fails.

### A4 — interpretation corrections (signed; proper labels)
ON−OFF responses are now **signed** (mean difference), separating direction from
magnitude; percentages only where a meaningful annual denominator exists (deferred
to the six-year analysis). "Changed layer-hour entries" are distinguished from
distinct hours. Endpoint: the 2019 segment ends at the `2019-12-31 23:00 →
2020-01-01 00:00` interval.

## 2. Changed values and whether conclusions changed

| Item | Before | After |
|---|---|---|
| Physical hours (2019 pilot) | 8759 (final hour missed) | **8760** |
| Rate acceptance | reported residual, no pass/fail gate | **explicit ACCEPT**, tol 1.6e-12 1/s, residual 6.9e-15, 0 missing dates, 96 zero-EFC handled |
| `LITR3C` ON−OFF | "max |Δ| 11.4 gC/m²" (magnitude only) | **mean signed +3.955 gC/m²** (accumulation; max |Δ| 11.4) |
| `K_LITR3` ON−OFF | rel 0.85 of pointwise maxima | mean signed **−3.97e-9 1/s**; changed in all 87600 layer-hours |
| `HR`/`LITR3_HR` ON−OFF | magnitude only | mean signed **−3.0e-8 / −1.0e-7** (reduced respiration) |
| `TOTSOMC` / `TOTSOMN` | magnitude only | mean signed **−2.03 gC/m² / −0.21 gN/m²** |
| Offline assumption | "holds well" | small (`TSOI` mean −1.7e-3 K; year-max 0.40 K transient); **supports practical use over 1 yr; does not establish general independence** |

**Scientific conclusion unchanged:** the prescribed daily/layer EFC multiplier is
applied correctly to `K_LITR3` at every timestep and layer (now over the complete
8760-hour period with an explicit acceptance gate); non-lignin rates keep their
native formulas; the EFC treatment lowers the mean lignin rate at ABBY in 2019,
accumulating lignin litter C and modestly reducing respiration, with small
hydrothermal feedback. No implementation issue found → proceed to the full
six-year treatment.

## Deliverables
- `log/04d_analysis_closeout.md` (this report)
- `scripts/efc_hist_lib.py` (shared coverage/reconstruction helper)
- `scripts/analyze_efc_on_pilot_04d.py` (corrected), `log/04d_pilot_summary.json` (updated)
- `tests/efc/test_hist_lib.py` (coverage/duplicate/final-hour regressions)
