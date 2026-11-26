# Phase 03B-F3 — OLMT DATM Forcing-Year Alignment Fix

**OLMT worktree:** `/pscratch/sd/t/tianyihu/elm-olmt-efc` (branch `feature/pmcpu-efc`)
**Date:** 2026-11-25 **Status: PASS** (source fixed, tests pass, committed; not pushed)
**Governance:** OLMT source change + tests + one commit only; no simulations, no rebuild, no EFC, no changes to existing cases/forcing namelists or prior reports; original `pmcpu` worktree untouched.

## Git reference
- **Branch:** `feature/pmcpu-efc` (built on reviewed `17e71054…`; **not pushed/merged**)
- **Commit SHA:** `9b418630762a9475e4142032683db14f21c5835a`
- **Files changed:** `model_ELM/main.py` (fix), `tests/test_datm_alignment_03bf3.py` (new regression tests)

## Implemented alignment policy
The buggy unconditional `self.met_alignyear = self.startyear` in `get_forcing` is replaced by `ELMcase.compute_met_alignyear()`:
- **Historical calendar-matched transient (`20TR` / `trans`):** `yearAlign = met_startyear`. With the stream `yearFirst = met_startyear`, DATM's cycling map `dYear = yearFirst + modulo(mYear − yearAlign, nYears)` becomes the identity (model year Y → data year Y), **independent of the simulation start year**. For ABBY (met 2018–2024) this yields `yearAlign=2018`, so a transient starting 2019 correctly uses 2019 forcing.
- **Spinup / other cycling cases:** `yearAlign = startyear` — the previous default is preserved (these deliberately cycle forcing).

The alignment is not derived from `RUN_STARTDATE` or the external `finidat` year. `phase2`, CPL-bypass, and non-site branches are untouched; the `elif phase2` branch and the stream-writer are unchanged.

### Transient vs spinup distinction
- Transient: calendar-matched, `yearAlign = met_startyear`, **validated** (see below).
- Spinup: cycling, `yearAlign = startyear`, behavior preserved, not validated against calendar-matching (cycling is intended).

## Future-misalignment guard
`ELMcase.validate_transient_forcing_alignment()` (called only for transients) recomputes DATM's actual cycling formula for every model year in `[startyear, startyear+run_n−1]`, requires `dYear == mYear`, and **raises `SystemExit` with a diagnostic** (reporting met-year range, model-year range, computed `yearAlign`, and the first mismatches) if calendar-matched forcing cannot be achieved — e.g. when requested model years fall outside the available met data. No silent wrap to another year.

## Regression test results
`tests/test_datm_alignment_03bf3.py` — **10/10 PASS**:

| Scenario | Result |
|---|---|
| ABBY transient start 2018, met 2018–2024 | `yearAlign=2018` ✓ |
| ABBY external-`finidat` transient start 2019, met 2018–2024 | **`yearAlign=2018`** ✓ (was 2019) |
| Historical 2019–2024, met 2018–2024 | calendar-matched, validation passes ✓ |
| AD spinup (cycling, start 1) | `yearAlign=1` (preserved) ✓ |
| Final spinup | preserved ✓ |
| Requested years unavailable (2025) | explicit `SystemExit` ✓ |
| Shifted alignment (yearAlign=2019) | guard rejects, no silent remap ✓ |
| Rendered CLM1PT stream entry (ABBY ext-finidat & orig) | `datm.streams.txt.CLM1PT.ELM_USRDAT 2018 2018 2024` (not `2019 2018 2024`) ✓ |

**No regressions:** prior Phase 03B-B tests (`--prepare-only`, external-`finidat`) 21/21 PASS; full `tests/` discover = 61 tests with only the 2 pre-existing unrelated import errors (`pytest`, `aggregate_iter001`), none introduced by this change. External `finidat` still controls land init; `RUN_STARTDATE` for the ABBY external-startup case remains 2019; no CIME branch settings introduced; prepare/submit behavior unchanged. (The rendered-stream test asserts the `yearAlign yearFirst yearLast` entry string that the generator writes from `met_alignyear/met_startyear/met_endyear`; the end-to-end `datm_in` render is exercised at case-prep time in Phase 03B-F4.)

## Remaining limitations
- The fix is verified by unit/logic tests; end-to-end confirmation (a freshly prepared ABBY transient whose generated `datm_in` reads `2018 2018 2024` and reproduces the control) is deferred to Phase 03B-F4.
- Spinup alignment was preserved untouched (no spinup bug demonstrated); if a spinup misalignment is later found it would be a separate change.
- No explicit "intentionally shifted forcing" override was added (not needed this phase); it can be added separately if a deliberately shifted historical cycle is ever required.

## Readiness for correcting/rerunning the ABBY startup transient
Ready for Phase 03B-F4. With this fix, OLMT will generate the ABBY external-`finidat`/startup transient with `yearAlign=2018` (calendar-matched), and the validation guard will fail the prep if alignment is ever wrong. The existing 03B-C (OLMT startup transient) and 03B-D (branch diagnostic) were generated with the old (wrong) alignment and should be regenerated under the corrected OLMT before scientific use; 03B-A and the Phase 03 annual control are already correct. The corrected EFC transient (Phase 04) depends on this fix being in place.

**Stop.** Branch committed locally at `9b41863…`, not pushed. Phase 03B-F4 (prepare + validate the corrected ABBY transient) requires separate approval.
