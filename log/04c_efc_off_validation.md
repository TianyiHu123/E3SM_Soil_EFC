# Phase 04C — Matched EFC-OFF Validation against `efc_control`

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting commit:** `4b0127048a599fac6de3d8f10f3ebed4d947d29e`
**Cleanup commit:** `41e9aa7d5ca703d10d246d77ce4e54b55501ee93` (corrections)
**Execution/comparison commit:** this deliverable set (recorded at commit time)
**E3SM:** `/global/homes/t/tianyihu/E3SM_Hu` @ `c5c57db25b68…` (unchanged); OLMT worktree @ `9b41863…` (unchanged)
**Date:** 2026-11-28
**Result:** EFC-OFF reproduces `efc_control` **bitwise** across all compared history variables and the 2025 restart physical state. **VERDICT: PASS.**

## 1. Production source provenance

The EFC-capable executable from Phase 04B-followup was **reused** (not rebuilt):
`build/efc_compile_followup/bld/e3sm.exe`, SHA-256
`0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d` (verified).
Built from the reviewed production SourceMods (`control-efc`) and pinned E3SM
`c5c57db`, intel/pm-cpu. Only Python/standalone-test/documentation edits were
made this phase, which do not require a new production build. The compile-time
component settings (`I20TRCNPRDCTCBC`, vertsoilc, CNP/RD/CTC, nofire) match the
transient. `E3SM_Hu`, OLMT, baseline SourceMods, and production EFC Fortran are
unchanged.

## 2. Source-layer-ordering deferral

Per the owner's decision, correct preparation of source EFC layer ordering is
**deferred to `efc-model-refactor`** (upstream). This phase did **not** implement
the proposed missing-coordinate / fractional-layer-label exporter corrections,
did not add remapping, and did not change the supplied layer order; the existing
exporter and Fortran layer checks are retained unchanged. `efc-model-refactor`
was not modified.

## 3. Cleanup changes and test results (commit `41e9aa7`)

- **Validator (3.1):** separated **general time-encoding validity** (test B, on
  decoded instants — accepts equivalent midnight origins / nonzero or negative
  whole-day first offsets representing the same daily series) from **canonical
  exporter reproducibility** (new test G: raw offsets `0..N-1`, `days since <first
  date> 00:00:00`; plus the existing repeatability test F). Added `--general-only`
  mode. Scalar values and the exporter's canonical convention are unchanged; no
  subsetting/normalization added.
- **README (3.2):** corrected the documented validation command to forward
  preparation inputs on the repeatability re-export
  (`--export-arg=--site --export-arg=ABBY`,
  `--export-arg=--normalization-period --export-arg=2019-2024`), documented
  `--control-case` forwarding, and the general-vs-canonical modes. The documented
  ABBY sequence was verified end-to-end (A–G PASS).
- **Clock tests (3.3):** added a non-midnight-stop **negative** case
  (`nonmidnight_stop_uncovered`: forcing ends 2019-12-31, stop 2020-01-01 01:00,
  dt=1 h → final interval begins 2020-01-01 00:00 → coverage fails specifically for
  the missing 2020-01-01 record, matched diagnostic); retained the midnight-stop
  success; replaced the two-timestep "non-crash" with explicit assertions that the
  clock-derived current-time responds to the configured timestep (3600 vs 21600 s)
  while the forcing record resolves correctly. Startup/continuation/OFF retained;
  production helpers are exercised, not reimplemented.
- **Test evidence description (3.4):** the standalone clock tests are documented as
  **ESMF 8.9.1 clock-backed adapter tests of the production EFC helpers**, distinct
  from the production ELM `esmf_wrf_timemgr` backend, the production compile/link
  result, and a live ELM run. Documented that the adapter re-creates the
  destination clock (ESMF 8.9.1 forbids `ESMF_ClockSet` of bounds, rc=556) whereas
  the production `get_clock` follows the pinned ELM copy.

Standalone suite (`tests/efc/run_efc_tests.sh`, GNU Fortran 14.3.0 / ESMF 8.9.1 /
nf-config; `EFC_PY`/`EFC_ESMF_MK` honored): **29 reader + 12 clock conformity +
site-preparation all PASS** (reader 29/29; clock 12/12 incl. the new negative;
site-prep incl. the 3.1 equivalent/±offset/shifted/noon/gap/Feb28 regressions).
Negative cases match the intended diagnostic.

## 4. Case / run / executable / input / restart identities

| Item | Value |
|---|---|
| OFF CASEROOT | `case/ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC` |
| OFF RUNDIR | `ABBY/efc_off_04c/ABBY_efc_off_04c_I20TRCNPRDCTCBC/run` |
| OFF EXEROOT | `build/efc_compile_followup/bld` (EFC-capable) |
| Executable SHA-256 | `0d4fad5a030be808790e8c8544c947f7a8d5de3e3632265f2c9f3ae540595f0d` |
| finidat | Phase 03 2019 restart `…ABBY_ctrlvertsoc_annual…elm.r.2019-01-01-00000.nc` |
| finidat SHA-256 | `07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f` (verified) |
| OFF 2025 restart | `…ABBY_efc_off_04c…elm.r.2025-01-01-00000.nc` SHA-256 `5c3c4ec3acf40565…` |
| efc_control 2025 restart | `…elm.r.2025-01-01-00000.nc` SHA-256 `4309b55f5a51f972…` |
| forcing product (unused; OFF) | `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` SHA-256 `650f61d1…` |

Accepted references (`efc_control` case/exe/outputs/restart, original control,
baseline SourceMods, forcing) were not modified.

## 5. Effective settings (matched to `efc_control`)

`RUN_TYPE=startup`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2019-01-01`, `STOP_N=6
nyears → 2025-01-01`; `check_finidat_*_consistency=.false.`; DATM
`datm.streams.txt.CLM1PT.ELM_USRDAT 2018 2018 2024` (yearAlign=2018; model
2019→2019 … 2024→2024; `datm_in` byte-identical to efc_control); `ATM_NCPL=24`
(hourly dtime=3600 s); `hist_mfilt=1,8760`, `hist_nhtfrq=-8760,-1`;
`use_nofire=.true.`, `use_vertsoilc=.true.`, CNP/RD/CTC, `clm_params_c211124.nc`.
`lnd_in` is scientifically identical to efc_control (only the build-namelist
comment path differs). **EFC OFF:** `<RUNDIR>/efc_lignin.nml` =
`use_efc_lignin=.false.` with no NetCDF path; `lnd.log`: "EFC lignin forcing
DISABLED"; no EFC NetCDF opened. Intended differences vs efc_control:
case/output paths, EFC-capable executable, EFC SourceMods present (feature off),
explicit OFF nml.

## 6. Job, termination, dates, coverage

| Item | Value |
|---|---|
| Job ID | `62137627` |
| State / exit | `COMPLETED` / `0:0`; elapsed `00:02:56` |
| Termination | `SUCCESSFUL TERMINATION OF CPL7-e3sm` |
| Model dates | 2019-01-01 → **2025-01-01** (full 6 years; nstep 0…52560) |
| Forcing years read | 2019–2024 (CLM1PT) |
| EFC init | DISABLED (default); no EFC NetCDF initialization/read |
| Outputs | 7 × h0 (2019…2025) + 7 × h1 (2019-01-01…2025-01-01) + 2025-01-01 restart; logs retained |

## 7. History / restart comparison and acceptance (commit of this report)

Tool: `scripts/compare_efc_off_04c.py`; results `log/04c_comparison_summary.json`.
Aligned by decoded `time_bounds` end-instant; calendar, dimensions, record
inventory, and coverage checked before differencing. Target: **exact** agreement
(same startup + forcing; EFC OFF is a no-op). The earlier startup-vs-continuation
tolerance does not apply (both runs are the same startup-from-finidat).

- **Coverage:** complete — h1 52561/52561 shared, h0 7/7; no records only-in-one; calendars `noleap`/`noleap`.
- **h1 (hourly, 2019–2024):** every compared variable (`TSOI`, `H2OSOI`, `T_SCALAR`, `W_SCALAR`, `O_SCALAR`, `K_LITR1`, `K_LITR2`, `K_LITR3`, `LITR3C`, `LITR3_HR`, `HR`) — `max_abs=0.0`, `rmse=0.0`, `n_diff=0`, exact.
- **h0 (annual, 2019–2025):** `TSOI`, `H2OSOI`, `T/W/O_SCALAR`, `LITR3C`, `LITR3_HR`, `HR`, `TOTSOMC`, `TOTSOMN` — `max_abs=0.0`, `n_diff=0`, exact. (`K_LITR1/2/3` are h1-only diagnostics, not in h0 for either run — not a coverage gap.)
- **First-day / first-week / per-layer (2019 h1):** `TSOI`, `K_LITR3`, `LITR3C`, `HR` all `0.0` at hour 1, first day, first week, full year; per-layer all `0.0` (all 15 layers) — **no initialization adjustment period whatsoever.**
- **2025-01-01 ELM restart:** 420 physical arrays, **max_abs_diff=0.0, n_nonzero=0** — bitwise-identical physical state. The restart **file** SHA-256 differs (`5c3c4ec3…` vs `4309b55f…`) only because of metadata (case name, paths, creation info, file container); no whole-file checksum equality was required or used as a substitute for the physical-array comparison.
- **Earliest divergence:** none (no differing element anywhere).

**Acceptance: PASS.** Adding the EFC-capable source with the feature OFF changes
nothing relative to the baseline `efc_control`: the default (EFC-OFF) decomposition
path is a verified bitwise no-op. This is the strongest possible EFC-OFF regression
result.

## 8. Unresolved issues

None. Full exact agreement with complete coverage; the only file-level restart
SHA difference is attributable, isolated metadata (quantified as zero physical
difference).

## 9. Readiness for the EFC-ON pilot

The default-path (EFC-OFF) regression is established: the EFC-capable executable
reproduces `efc_control` bitwise. The **matched EFC-OFF reference** for the EFC-ON
attribution now exists (`efc_off_04c`, this phase). The next phase is a short
**EFC-ON pilot** (same executable, same 2019 finidat / forcing alignment /
startup, with `use_efc_lignin=.true.` and the validated Option A product staged),
attributing EFC-ON − EFC-OFF to the lignin scalar substitution. A successful
EFC-OFF result does **not** validate the live EFC-ON forcing selection/coverage
path; that is exercised first by the pilot. **EFC-ON is not started in this phase.**

## Deliverables
- `log/04c_efc_off_validation.md` (this report)
- `log/04c_comparison_summary.json` (full-period/per-year/first-day-week/per-layer/restart statistics, verdict)
- `log/04c_execution_manifest.json` (provenance/checksums/job)
- `scripts/compare_efc_off_04c.py`, `scripts/run_abby_efc_off_transient_04c.slurm`
- Cleanup corrections (commit `41e9aa7`): validator general-vs-canonical, README, clock tests, test-evidence description.

Raw model/build/Slurm evidence retained on Perlmutter under the OFF RUNDIR and
`build/` (not committed). **Stopping before EFC-ON.**
