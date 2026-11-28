# Phase 04C — Analysis Closeout (corrected acceptance)

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting commit:** `d432bbe93dd14d5a3d49879c142a49ff6a328176`
**Date:** 2026-11-28
**Result:** corrected comparison establishes **complete coverage + matching schema/masks + exact numerical agreement** of required history and the 2025 restart. **VERDICT: PASS.** This supersedes the acceptance/equality wording of `log/04c_efc_off_validation.md` with the strengthened structural analysis (same underlying model outputs; the OFF job was not rerun).

## 1. What changed (analysis only)

The Phase 04C model job (`62137627`, EFC-OFF, 2019–2024) is accepted as completed; this closeout **re-ran the analysis only** with a corrected comparator and added regressions. No simulation was repeated; `E3SM_Hu`, OLMT, baseline SourceMods, production EFC Fortran, accepted inputs/cases/outputs, and the accepted forcing file are unchanged. Deferred items (upstream source-layer labels, physical-depth matching/remapping, Fortran parser hardening, missing-value handling, spinup/other-modes/regional/online/GPU/ensembles) remain deferred; no checks were weakened.

## 2. Comparator corrections (`scripts/compare_efc_off_04c.py`)

- Records are keyed by the **full decoded interval** (start,end incl. seconds); **duplicate** interval keys within a run are detected, not silently overwritten.
- The **initialization-boundary** record (interval ending at the run start instant, `2018-12-31 23:00 → 2019-01-01 00:00`) is identified and **excluded** from the physical-hour statistics and counted separately.
- **Coverage** is verified by physical-interval set equality (only-in-one reported), not by comparing "two identical subsets."
- **Non-time dimensions**, the `levdcmp` coordinate, and **required-variable availability** are checked; asymmetric availability is reported.
- **Valid/missing masks** are compared **before** values; one-sided invalids are counted and surface in the verdict.
- The **final restart** is required and must yield a nonempty comparison; restart scientific-variable inventory reports one-sided absence and incompatible shapes; metadata exclusions are **explicit** (`timemgr_*`, `*_counter`, `nstep`, `mcdate`, `mcsec`, `annsum_counter`, `tempavg_*`).
- The **verdict is structural**: PASS requires complete coverage, matching schema/masks, and exact numerical agreement; the command returns **nonzero** unless PASS.
- First-day/first-week/annual labels use the **actual physical intervals** (initialization output is not counted as a simulated hour).
- "Exact numerical agreement" is reported for the compared logical scientific records; legitimate file-packaging/case-name/path differences are preserved (not attributed as physical difference), and the restart file-SHA difference is explained by the excluded metadata rather than used as evidence either way.

Focused regressions (`tests/efc/test_compare_04c.py`, 12 checks, all pass) exercise the actual functions: equal example accepted; missing restart rejected; duplicate interval detected; numeric/shape differences reported; asymmetric mask reported; verdict gates on issues / missing restart.

## 3. Small validator & documentation cleanup

- README (`configs/README_efc_staging.md`): moved the inline comment off the command's continuation-backslash line so the validation command is executable; documented the fixture-assertion flag separately.
- Validator: **provenance attributes remain required** in general forcing validation (test E runs in all modes); under `--general-only` only the source-SHA **equality** to `--source` is treated as N/A (that mode validates a re-encoded equivalent time axis, not a fresh export). General reader-compatibility (test B) now also asserts **whole-day raw offsets** (supported-encoding restriction) in addition to midnight-aligned decoded instants, while continuing to accept equivalent positive/negative whole-day offsets and supported alternative midnight origins. The general-validity vs canonical-reproducibility (G/F) separation is retained. No Fortran parser broadening; exporter scientific values unchanged; accepted forcing untouched (SHA-256 `650f61d1…`).

## 4. Corrected comparison result (`log/04c_comparison_summary.json`)

Tool: `scripts/compare_efc_off_04c.py` over the completed OFF (`efc_off_04c`) and accepted `efc_control` outputs. Provenance consistent: same finidat (`07c602a8…`), same corrected DATM alignment (`yearAlign=2018`, model 2019→2019 … 2024→2024), same inputs/params; differing only by executable (EFC-capable `0d4fad5a…` vs baseline `93fe98b6…`), EFC SourceMods (feature OFF), and case/output paths.

- **Coverage (physical intervals, init excluded):** h1 **52560 off / 52560 ctl / 52560 shared** (+1 init each, separated); h0 **6/6/6** (+1 init each); no only-in-one; calendars `noleap`/`noleap`; non-time dims match; `levdcmp` coordinates match.
- **History — every required variable (h0 and h1):** `max_abs = 0.0`, `n_diff = 0`, `one_sided_mask = 0`, **exact = True** (`TSOI`, `H2OSOI`, `T_SCALAR`, `W_SCALAR`, `O_SCALAR`, `K_LITR1/2/3` (h1), `LITR3C`, `LITR3_HR`, `HR`, `TOTSOMC`, `TOTSOMN`).
- **First physical day / week / year (2019 h1, 8759 physical hours):** `TSOI`, `K_LITR3`, `LITR3C`, `HR` all `0.0` — no initialization adjustment in the compared physical period.
- **2025-01-01 restart:** 418 physical scientific arrays (explicit metadata excluded), `max_abs_diff = 0.0`, `n_nonzero = 0`, mask-mismatch = 0, no one-sided variables, no shape mismatches.
- **Aggregate:** `global_max_abs = 0.0`, no issues. **VERDICT: PASS** (command exit 0).

## 5. Closeout decision

All Stage-A gate conditions are met: complete required coverage; matching required scientific schema and valid-value masks; exact numerical agreement of the required history and restart values; consistent input/initialization/forcing/executable provenance. **Phase 04C is closed: the EFC-capable executable with EFC OFF reproduces the accepted `efc_control` exactly on all compared scientific arrays.** Per the authorized progression, the campaign proceeds directly to the 2019 EFC-ON pilot (Phase 04D).

**Supersedes:** the equality wording in `log/04c_efc_off_validation.md` is superseded by this structural analysis; both are retained as provenance. No model re-run; the conclusion (bitwise-exact EFC-OFF no-op) is unchanged and now rests on complete coverage + schema/mask verification.
