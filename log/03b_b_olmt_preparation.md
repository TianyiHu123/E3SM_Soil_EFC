# Phase 03B-B — OLMT Prepare-Only and External `finidat` Initialization

**OLMT worktree:** `/pscratch/sd/t/tianyihu/elm-olmt-efc` (branch `feature/pmcpu-efc`)
**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25 **Status: PASS** (code + tests + ABBY 3-case prepare-only + committed; no jobs submitted)

## Summary

Two reusable OLMT features were added on `feature/pmcpu-efc` and verified:

1. **`--prepare-only`** — creates, configures, and builds the cases, generates the normal OLMT Slurm scripts and case pickles, then exits **without** submitting any scheduler job. Default behavior (submit) is unchanged.
2. **External startup-`finidat` initialization** — an optional `[external_initialization]` config section lets the transient stage initialize `RUN_TYPE=startup` from an externally supplied ELM restart, independent of the OLMT spinup init/Slurm dependency (no CIME branch restart, no `RUN_REFCASE/REFDATE/REFTOD`, no coupler/DATM/rpointer staging).

All 9 new unit tests pass; the ABBY three-case preparation built the shared executable and prepared an independently runnable 1-year (2019→2020) transient initialized from the Phase 03 2019-01-01 restart, with **no Slurm jobs submitted**. The commit contains only the intended source, tests, and example config.

## Git reference

- **Branch:** `feature/pmcpu-efc` (committed, **not pushed** — owner will push)
- **Commit SHA:** `11a076550f35907c9f145618e6de401f2b0f3f79`
- **Changed files (4):**
  - `elm_olmt_Tianyi.py` — `--prepare-only` CLI; parse `[external_initialization]`; apply external startup finidat to the transient and sever its init/Slurm dependency; branch submit-vs-prepare.
  - `model_ELM/main.py` — `prepare_only`/`external_finidat` init fields; fix `set_finidat_file()` explicit-file year parsing; add `set_external_startup_finidat()` and `prepare_case()`.
  - `tests/test_prepare_only_external_finidat_03bb.py` — lightweight mocked tests.
  - `examples/external_finidat_prepare_only.cfg` — documented reusable example.

## Implementation decisions

- **`--prepare-only` interface:** a CLI flag threaded to each `ELMcase` as `self.prepare_only`. The driver always generates the multisite Slurm script and (via the new `ELMcase.prepare_case()`) writes the case pickle to both the case dir and `pklfiles/`, then returns job id `0` instead of calling `submit_case()`. Preparation, metadata generation, and submission are thereby separated. Build failures still propagate (unchanged `build_case()`); existing-case overwrite protection is unchanged.
- **External-`finidat` interface (final syntax):**
  ```ini
  [external_initialization]
  target_stage = transient        # only 'transient' supported
  mode         = startup_finidat  # only 'startup_finidat' supported
  finidat      = /abs/path/<case>.elm.r.YYYY-01-01-00000.nc
  start_year   = 2019             # optional; else parsed from the filename
  ```
  For the transient stage this sets `RUN_STARTDATE` to the external year, sets the effective ELM-namelist `finidat` to the external restart (reusing the explicit-file path in `set_finidat_file()`), and sets `depends[transient] = -1` so there is **no** init dependency on the new final spinup and **no** Slurm `--dependency` on the unexecuted spinups. OLMT never sets `RUN_TYPE`/`RUN_REFCASE`, so the compset default `startup` holds (verified). The external file is validated (exists, readable NetCDF, ≥ required vertical levels) and never modified; its path and SHA256 are recorded in the case pickle. Existing dependent-`finidat` workflow is untouched.
- **Ensemble awareness:** external init is designed as reusable `ELMcase` state (`external_finidat`, `external_finidat_sha256`). For now the driver **rejects** external-init + ensemble (`parm_list` set) with a clear error rather than silently falling back to dependent `finidat`. Future member-specific restarts should be wired in `ensemble.py::ensemble_copy()` (the `has_finidat` branch at lines ~359–380 that rewrites per-member `finidat`), which currently assumes a dependent UQ restart path; that is the documented integration point.
- **Bug fix:** `set_finidat_file(finidat=...)` previously derived `finidat_yst` from the unset `finidat_year` parameter (default 0); it now parses the year from the restart filename.

## Validation

- **Automated tests:** `python -m unittest tests.test_prepare_only_external_finidat_03bb` → **9/9 OK**. Covered: explicit-finidat parsing; dependent-finidat branch unchanged; external startup finidat (checksum recorded, `startyear`=2019, source mtime unchanged, no branch attrs); missing-file and insufficient-levels hard-exit; `prepare_case()` writes pickle and calls no subprocess; `[external_initialization]` config parsing. Full `unittest discover` on `tests/` = 37 relevant tests pass; the only 2 errors are pre-existing and unrelated (one needs `pytest`, one imports a missing `aggregate_iter001`), not caused by these changes.
- **ABBY three-case `--prepare-only`** (exit 0, config `ABBY/olmt_prepare/ABBY_ctrlvertsoc_prepare_only.cfg`):
  - 3 cases created (AD spinup, final spinup, transient).
  - AD executable **built** (151 MB); final + transient reuse it (shared `EXEROOT`).
  - **No Slurm jobs submitted** (`squeue` empty; driver printed "Preparing case").
  - Transient XML: `RUN_TYPE=startup`, `RUN_STARTDATE=2019-01-01`, `STOP_N=1`, `REST_N=1`, `CONTINUE_RUN=FALSE`, `RUN_REFCASE=case.std` (inert default — **no branch**).
  - Transient `lnd_in` `finidat` = Phase 03 `…annual….elm.r.2019-01-01-00000.nc` (sha `07c602a8…`), consistency checks `.false.` (matches the accepted control); no `nrevsn`.
  - Transient SourceMods = baseline (all 3 byte-identical); forcing align year 2019, run length 1 year.
  - Transient Slurm script runs the reused AD-built `e3sm.exe` via `preview_namelists` + `srun`, with **no `--dependency`** on the spinups → independently runnable.

## Prepared artifacts

- Cases: `…/NEON_ctrlvertc_efc/case/ABBY/olmt_prepare/{ABBY_ctrlvertsoc_prep_I1850CNRDCTCBC_ad_spinup, ABBY_ctrlvertsoc_prep_I1850CNPRDCTCBC, ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC}`
- Run/build root: `…/NEON_ctrlvertc_efc/ABBY/olmt_prepare/…`
- Built executable: `…/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe` (sha `f0fd33c3c902e980726f4517de91f2441d982d3e79b7be45a918014b5ed2f845`)
- Transient Slurm script: `…/case/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC/ABBY_ctrlvertsoc_prep_I20TRCNPRDCTCBC.sh`
- Pickles: `/pscratch/sd/t/tianyihu/elm-olmt-efc/pklfiles/ABBY_ctrlvertsoc_prep_{I1850CNRDCTCBC_ad_spinup,I1850CNPRDCTCBC,I20TRCNPRDCTCBC}.pkl`
- Test config: `…/NEON_ctrlvertc_efc/ABBY/olmt_prepare/ABBY_ctrlvertsoc_prepare_only.cfg`

## Issues and next phase

- The ABBY prepared executable (`f0fd33c3…`) is a **fresh OLMT build** from the baseline SourceMods, distinct from the Phase 03 reused binary (`a4659c45…`). This is expected; Phase 03B-C is the phase that validates model execution with a freshly built baseline executable.
- Pre-existing unrelated test-suite errors (`pytest`, `aggregate_iter001`) remain; out of scope.
- Ensemble + external-init is intentionally rejected (not implemented); `ensemble_copy()` integration documented for the future.
- **Transient readiness for 03B-C:** the transient case is fully prepared, built (via shared exe), startup-initialized from the 2019 restart, one-year, with no spinup execution dependency — ready for execution validation under separate approval. **No transient was submitted.**

Branch `feature/pmcpu-efc` committed locally at `11a0765…`; not pushed. No model jobs submitted. Stop; do not begin Phase 03B-C without approval.

---

## Code Review Corrections

**New commit SHA:** `17e71054bd9f2d5e7c9e6316774b5e24f53ce66d` (on `feature/pmcpu-efc`, after `11a0765…`; **not pushed**). Files changed: `model_ELM/main.py`, `model_ELM/ensemble.py`, `tests/test_03bb_review_corrections.py`.

**Corrections:**
1. **Build/setup failure handling** (`build_case`): now checks return codes of `case.setup`, `case.build --clean-all`, and `case.build` and fails fast (`sys.exit(1)`) on any failure (the previous `sys.exit` was commented out); after a successful build it verifies `e3sm.exe` exists; for executable reuse it verifies the prebuilt `e3sm.exe` exists before marking the case built.
2. **External finidat protection** (`create_multisite_script`): rejects `external_finidat` combined with any `restart_*` modification option before any file write (prevents `modify_netcdf.py` from writing to the source checkpoint). Normal non-external restart-modification behavior is preserved.
3. **Startup cleanup**: external startup-finidat now explicitly sets `RUN_TYPE=startup` and `CONTINUE_RUN=FALSE` and does **not** set `RUN_REFDATE`; the dependent-finidat path still sets `RUN_REFDATE` (unchanged). No branch-restart logic introduced.
4. **Stronger restart validation** (`set_external_startup_finidat`): requires a parseable `…elm.r.YYYY-MM-DD-SSSSS.nc` date; allows only January-1 restarts; rejects a `start_year` that disagrees with the filename year; enforces vertical-level validation by default (`min_levels=10` for the vertsoilc case) instead of an opt-in check; original file and checksum preserved.
5. **Safe preparation** (`create_case`): in `--prepare-only` mode, a pre-existing case directory is rejected non-interactively (no prompt, no deletion). Normal interactive behavior preserved for non-prepare runs.

**Focused test results:** `tests/test_03bb_review_corrections.py` (13 tests) + `tests/test_prepare_only_external_finidat_03bb.py` (9 tests) = **21/21 OK**. Full `unittest discover` on `tests/` = 51 tests, only the 2 pre-existing unrelated errors (`pytest`, `aggregate_iter001`); no new failures. The expensive three-case preparation/build was **not** rerun (corrections are unit-testable); no Slurm jobs submitted.

**Remaining limitations:** external-init + ensemble is still rejected (member-specific restarts remain a future `ensemble_copy()` integration point); a private-copy restart-modification workflow for external initialization is deferred (currently guarded by fail-fast rejection). Branch not pushed — owner will push for final review before Phase 03B-C.
