# Phase 03B-F1 — DATM Forcing-Year Alignment Audit (static / read-only)

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Executive conclusion: CONFIRMED forcing-year misalignment.** The soil-temperature/moisture divergence in Phases 03B-C/03B-D is caused by an **off-by-one DATM `yearAlign`**: the OLMT-generated transient (03B-C) and the branch diagnostic (03B-D) drive the model with **2018 meteorology during model-year 2019**, whereas the accepted original control (03B-A) correctly uses **2019 meteorology**. This **overturns the Phase 03B-E conclusion** that the divergence was run-to-run numerical non-determinism (H3); that inference rested on an identical first history hour, which this audit shows was an artifact of the shared DATM restart buffer, not identical forcing.
**Governance:** static/read-only; no jobs, no runs, no rebuild, no case regeneration, no source/OLMT edits, no commits. Phase 03B-E's report is left intact; this report documents where the new evidence contradicts it.

## 1. Executive conclusion

**H1 (forcing-year misalignment) is CONFIRMED by direct evidence**, **H2 (DATM restart-state interaction) is CONFIRMED as the masking mechanism**, and **H3 (non-determinism) is REFUTED**. The 03B-E "identical forcing / non-determinism" finding is incorrect. The two branch runs produced an identical first coupling hour only because they restored the same `datm.rs1.2019-01-01.bin` buffer; from the second coupling step, DATM's `yearAlign` mapping selected different data years (03B-A → 2019, 03B-D → 2018), and the trajectories diverged deterministically.

## 2. Source-code mapping (F1-A)

Build commit `c5c57db25b68…`. The model-year→data-year mapping lives in `share/streams/shr_stream_mod.F90`, `shr_stream_findBounds`:

```
share/streams/shr_stream_mod.F90:1024   mYear   = mDateIn/10000
...:1025   yrFirst = strm%yearFirst
...:1027   yrAlign = strm%yearAlign          ! model year corresponding to yearFirst
...:1028   nYears  = yrLast - yrFirst + 1
...:1032   if (cycle) then
...:1033      dYear = yrFirst + modulo(mYear - yrAlign + (2*nYears), nYears)
...:1035   else
...:1036      dYear = yrFirst + mYear - yrAlign
```

The CLM1PT stream uses `taxmode='cycle'` (verified in `datm_in`), so the first branch applies. With `yrFirst=2018, yrLast=2024, nYears=7`, model-year **2019**:
- `yrAlign=2018` (03B-A): `dYear = 2018 + modulo(2019−2018+14, 7) = 2018 + modulo(15,7) = 2018 + 1 = **2019**` ✓
- `yrAlign=2019` (03B-C/03B-D): `dYear = 2018 + modulo(2019−2019+14, 7) = 2018 + modulo(14,7) = 2018 + 0 = **2018**` ✗

Mapping consequences of `yearAlign=2019` across the run: model 2019→data 2018, 2020→2019, …, 2024→**2023** (it never reaches 2024). So the entire 2019–2024 treatment period would be shifted one year early.

Call chain (per coupling step): `datm_comp_mod.F90` → `shr_strdata_advance` → `shr_dmodel_mod.F90::shr_dmodel_readLBUB` (line 681 calls `shr_stream_findBounds`). The restart path `datm_comp_mod.F90` → `shr_strdata_restRead` → `shr_stream_restRead` restores the stream **time-axis state** (file/record pointer), which seeds the first step; `findBounds` then re-applies `yearAlign` on every subsequent advance. **A branch restart does not override the `datm_in` `yearAlign`** — it restores the stream index, but the per-step mapping uses the (new, possibly wrong) `yearAlign` from the regenerated `datm_in`.

## 3. Effective DATM configuration comparison (F1-B)

| Item | 03B-A (orig, branch) | 03B-C (startup) | 03B-D (branch, new exe) |
|---|---|---|---|
| CLM1PT stream line (`yearAlign yearFirst yearLast`) | `2018 2018 2024` | `2019 2018 2024` | `2019 2018 2024` |
| `taxmode` / `mapalgo` / `tintalgo` | cycle / nn / nearest | same | same |
| `RUN_TYPE` / `RUN_STARTDATE` | branch / 2018-01-01 | startup / 2019-01-01 | branch / 2019-01-01 |
| Model calendar year run | 2019 | 2019 | 2019 |
| **Data year served for model-2019** | **2019** ✓ | **2018** ✗ | **2018** ✗ |
| Other streams (CO2/presaero/topo) | identical | identical | identical |

All stream **files** and other DATM settings are byte-identical across the three; the only material difference is the CLM1PT `yearAlign`.

**Why OLMT generated `yearAlign=2019`.** In `elm-olmt-efc/model_ELM/main.py::get_forcing` the align year is set by an override:
```
main.py:693   self.met_alignyear = (self.startyear - testyear) + self.met_startyear   # original logic
main.py:695   self.met_alignyear = self.startyear                                   # "Tianyi Hu added to set align = start year"
```
and written to the stream as `yearAlign=met_alignyear yearFirst=met_startyear yearLast=met_endyear` (lines 1091–1094). `met_startyear` is the first met-data year (2018). So OLMT uses `yearAlign = startyear`:
- Original control: `startyear=2018 = met_startyear` → `yearAlign=2018` (correct).
- External-init transient (Phase 03B-B set `startyear=2019`): `yearAlign=2019 ≠ met_startyear=2018` → **off-by-one**.

**Generality.** This is **not ABBY-specific**. It is general to the external-`finidat`/startup workflow whenever the run's start year differs from the met-data first year (`met_startyear`): the `met_alignyear = startyear` assumption is only valid when `startyear == met_startyear`. The Phase 03B-B external-init start-year override (which sets the transient `startyear` to the external restart year) triggers it for any such case.

## 4. Restart-state behavior and actual forcing evidence (F1-C)

**Direct `atm.log` evidence (the data files DATM actually read), not inferred from TSOI:**
- **03B-A** reads `CLM1PT_data/2019-01.nc` records 1,2,3,4,5,6,7,8,… through the first model month.
- **03B-D** (and 03B-C) reads `CLM1PT_data/2018-01.nc` records 1,2,3,4,5,6,7,8,… through the first model month.

The 2018-01 and 2019-01 ABBY meteorology differ at every record (e.g. `TBOT` rec0 278.35 vs 275.64 K, rec1 277.76 vs 274.36 K; `FSDS` rec0 19.84 vs 7.95 W/m²; `FLDS` 264.6 vs 307.8). So 03B-D is demonstrably driven by a different (2018) year of weather than 03B-A (2019).

**Reconciliation of the 03B-E hour-1 identity (H2).** Both branch runs restore the identical `datm.rs1.2019-01-01.bin` (created by the original control). Its restored stream state points at the 2019 file (`shr_stream_restRead … 1 13 2019-01.nc`), so the **first coupling step** delivers the restored (2019) forcing for both runs → identical first history record. From the **second** step, `shr_strdata_advance`→`findBounds` applies each run's `yearAlign`: 03B-A continues in 2019-01.nc, 03B-D switches to 2018-01.nc. This is exactly why the first history record (hour 1) was bitwise-identical and the **first differing record was index 1 (hour 2)** — the observation 03B-E mis-attributed to non-determinism is in fact the forcing-year misalignment emerging once the restored buffer is exhausted.

Thus the previous audit's inference ("identical hour-1 TSOI ⇒ identical forcing") is invalid: the identity reflected the shared restart buffer, not the `yearAlign` mapping. The delivered forcing differs from the second timestep onward.

## 5. Revised root-cause assessment (F1-D)

| Hypothesis | Verdict | Evidence |
|---|---|---|
| **H1 forcing-year misalignment** | **CONFIRMED (root cause)** | `findBounds` formula (yrAlign 2019 → data 2018); `atm.log` shows 03B-D reading 2018-01.nc vs 03B-A 2019-01.nc; OLMT `met_alignyear=startyear` origin. |
| **H2 DATM restart-state interaction** | **CONFIRMED (masking mechanism)** | shared `datm.rs1` restores 2019 pointer → identical step 1; divergence begins step 2 when `findBounds` applies `yearAlign`. |
| **H3 non-determinism / other runtime** | **REFUTED** | divergence is deterministic and explained by the data-year difference; seasonal, surface-concentrated signal is consistent with a one-year weather shift, not floating-point chaos. |

Reconciliation with the other established facts: identical executable code sections, identical source/SourceMods, and identical 2019 land/coupler checkpoints are all still true — they simply are **not** sufficient for identical trajectories, because the DATM forcing year differs. The "first identical record then divergence" and "large seasonal near-surface differences" are precisely what a one-year forcing shift (restored buffer for 1 step, then 2018 vs 2019 weather) produces. The small startup-vs-branch difference (03B-C vs 03B-D, both `yearAlign=2019`) stays small because both use the **same (wrong) 2018 forcing** — it isolates init, not forcing, and does not contradict H1.

**Note on 03B-E:** its §6b "forcing identical / no one-year shift" conclusion is **incorrect** and is superseded by this audit. The error was relying on hour-1 identity without tracing record selection past the restart buffer.

## 6. Proposed minimal correction and controlled validation (not implemented)

**Correction (one line of configuration):** set the CLM1PT stream `yearAlign` so model-2019 maps to data-2019. With `yearFirst=2018`, the correct value is **`yearAlign=2018`** (the original control's value), giving model 2019→2019 … 2024→2024. Equivalently `yearFirst=2019, yearAlign=2019`, but `yearAlign=2018` is the minimal, faithful fix.

**Where the fix belongs:**
- **OLMT forcing logic (general):** `model_ELM/main.py::get_forcing` line 695 `self.met_alignyear = self.startyear` is wrong when `startyear != met_startyear`. It should be `met_alignyear = met_startyear` for a cycling transient (so `yearAlign == yearFirst`), or otherwise computed so the model start year maps to the matching data year. This is the real fix and applies to all external-`finidat`/startup transients, not just ABBY.
- **ABBY config:** no change needed to `ABBY_ctrlvertsoc.cfg` itself; the bug is in OLMT's align derivation under the external-init start-year override, so fixing OLMT (or overriding `yearAlign` in the generated `datm_in`) suffices.
- **Startup vs branch:** both external workflows are affected identically (03B-C startup and 03B-D branch both got `yearAlign=2019`). The fix is the same for both; no separate handling needed.

**Minimum controlled validation (single cloned branch case, one factor changed):** clone the 03B-D branch diagnostic case, change **only** the CLM1PT `yearAlign` from 2019 to 2018 (edit the generated `datm_in`/user stream in the clone), keep the same new executable, same 2019 branch restart, same inputs, and run one year (2019→2020). Expected outcome if H1 is correct: the corrected run should reproduce the accepted original control (03B-A) to near-bitwise agreement (it should now read `2019-01.nc`, matching 03B-A's data-year selection), collapsing the ~19.5 K TSOI divergence to roundoff. This is one short job and isolates the alignment factor cleanly.

**Which existing runs need regeneration if confirmed:** 03B-C (OLMT startup transient) and 03B-D (branch diagnostic) were both driven by 2018 forcing and would need regeneration with corrected `yearAlign` before use. 03B-A (original-exe branch) and the Phase 03 annual control (`yearAlign=2018`) are correct and need no change. The Phase 02 EFC forcing file is unaffected (separate artifact). No need to rerun the AD/final spinups or the three-case preparation beyond fixing the transient alignment.

## 7. Impact on OLMT startup initialization and future EFC simulations

- The OLMT external-`finidat`/startup path (Phase 03B-B feature) silently mis-aligns DATM forcing whenever the start year ≠ met first year. **This must be corrected before Phase 04 EFC runs**, because the EFC experiment initializes at 2019 via exactly this path; uncorrected, the EFC treatment would be forced with 2018–2023 weather instead of 2019–2024, confounding the lignin signal with a one-year climate shift.
- Once corrected, the Phase 03B-D "executable/non-determinism" concern dissolves: with matched `yearAlign`, code-identical executables and identical inputs should reproduce the control closely, restoring confidence in bitwise/near-bitwise reproducibility.
- Recommended EFC design remains: compare EFC-ON vs a same-build, same-initialization, **same-(corrected)-yearAlign** EFC-OFF baseline, so any residual is attributable to the lignin scalar.

---

### Deliverable
- `log/03b_f1_datm_alignment_audit.md` (this report).

Evidence is cited inline (source `share/streams/shr_stream_mod.F90:1024–1036`; OLMT `model_ELM/main.py:693–695,1091–1094`; `atm.log` record reads; `datm_in` stream lines). No separate evidence file was needed.

**Status: CONFIRMED misalignment (H1), root cause identified, minimal correction specified.** Stopping for owner review before Phase 03B-F2. The recommended next step is the single `yearAlign=2018` cloned-branch validation run (one year), which requires separate approval.
