# Phase 03B-A — Independent ABBY Branch-Restart Validation

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Subphase:** 03B-A (independent CIME `branch` restart using the original executable)
**Date:** 2026-11-25
**Final status: PASS**
**Governance:** `Implementation_Plan.md` (now v0.3), prior phase reports, the Phase 03 annual control, original cases, E3SM source, machine config, baseline/EFC SourceMods, Phase 02 forcing, and `elm-olmt` were all read-only / untouched.

---

## 1. Executive summary

An independent CIME case was cloned from the accepted Phase 03 annual control (`create_clone`, **no `--keepexe`**), configured as a genuine `RUN_TYPE=branch` restart from the **2019-01-01** checkpoint, given a staged 2019 restart set with case-local `rpointer.*`, and run for one year using the original checksum-verified executable through the proven OLMT-style direct-Slurm workflow.

**Result: the branch restart is genuine and reproduces the Phase 03 control exactly.**

- The coupler log confirms the run initialized from the staged 2019 coupler restart and advanced model date `20190101 → 20200101` (the 2019 calendar year only; it did **not** repeat 2018).
- Comparing the branch's 2019 history to the Phase 03 control, aligned by history `time_bounds`, every core variable is **bitwise identical** (global max absolute difference **0.0** over 21 variable comparisons; h1: 8759 shared hourly intervals; h0: the end-of-2019 annual record).
- The branch produced a complete, readable **2020-01-01** checkpoint whose ELM restart matches the Phase 03 2020 restart **bitwise** across 462 numeric scientific arrays (global max abs diff 0.0).

The 2019 Phase 03 checkpoint is therefore validated as a reusable branch-restart initial state for later OLMT-generated control and EFC experiments. One operational issue occurred (a missing `.env_mach_specific.sh` because `case.setup` had not been run) and was corrected within the validation case; the architecture was not changed.

---

## 2. Source and case provenance

| Item | Value |
|---|---|
| E3SM source | `/global/homes/t/tianyihu/E3SM_Hu` |
| Commit | `c5c57db25b68d8bc87e28f1ff60e6e849939af67` ✓ |
| Branch | `v3.1.0-alpha-masterconfig/soil_decomp` ✓ |
| Git working tree | clean except untracked `components/gcam/` (unchanged) |
| Reference (clone source) case | `…/case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC` (Phase 03) |
| New branch CASEROOT | `…/case/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC` |
| New branch RUNDIR | `…/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/run` |
| New branch EXEROOT | `…/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC/bld` |
| Executable (reused) SHA256 | `a4659c455130b6e184509a789d09baec0dc8ec459b712653be2e48b0c25eaf15` (identical to Phase 03) |

**Baseline SourceMods (SHA256, clone == `SourceMods/control-baseline/src.elm`):**

| File | SHA256 |
|---|---|
| `CNStateType.F90` | `8241c6506676bc46f1a7e61e4223262a2f2e48ee03f53b355541e34beab5c2ec` |
| `ColumnDataType.F90` | `abf2e37ecef25cfc074579cc8adc53662512dd3445a95634271175f174975317` |
| `DecompCascadeCNMod.F90` | `3e4240a41aaf94306ad609653ea1665bbc1603e7bfe6a5d926902f39f41289f4` |

The clone's SourceMods are independent regular-file copies (not symlinks) and contain **no** EFC modifications (`grep efc_lignin_scalar` → 0).

---

## 3. CIME branch-restart configuration

**Clone command (executed, no `--keepexe`):**

```bash
/global/homes/t/tianyihu/E3SM_Hu/cime/scripts/create_clone \
  --clone  …/case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC \
  --case   …/case/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC \
  --cime-output-root …/ABBY/restart_validation
```

**Branch XML (via `xmlchange`):**

```
RUN_TYPE     = branch
RUN_REFCASE  = ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC
RUN_REFDATE  = 2019-01-01
RUN_REFTOD   = 00000
GET_REFCASE  = FALSE
CONTINUE_RUN = FALSE
STOP_OPTION  = nyears    STOP_N = 1
REST_OPTION  = nyears    REST_N = 1
DOUT_S       = FALSE
```

**`finidat` vs branch (verified from source).** In `components/elm/src/main/controlMod.F90`, at branch (`nsrest==nsrBranch`) ELM requires `nrevsn` (the reference restart) and aborts if it is blank; `finidat` is used only for startup. The cloned case inherited the Phase 03 historical `finidat` (the 0201 final-spinup restart). To remove any ambiguity (and per the kickoff requirement that the branch restore 2019, not 0201), `finidat` was **cleared** (`finidat = ' '`) in the validation case's `user_nl_elm` only. The generated `lnd_in` then shows `finidat = ' '` and `nrevsn = 'ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc'`. No restart data was modified.

**Meaningful namelist differences vs Phase 03 control (expected):**

- `lnd_in`: `finidat` cleared; `nrevsn` set to the 2019 ELM restart; `clm_start_type branch` (vs `default`); case-path provenance comment.
- `drv_in`: `start_type "branch"` (vs `startup`); `stop_n 1` (vs 7); `tprof_n` (cosmetic timing cadence).
- `datm_in`: **identical** (empty diff).
- DATM streams: identical.

`RUN_STARTDATE` remained `2018-01-01` in XML, but a branch run takes its actual model date from the reference coupler restart (2019-01-01); confirmed in §6 from the coupler log.

---

## 4. Restart staging

**Utility:** `scripts/stage_abby_2019_branch_restart.py` — inventories component restarts for a date, copies them with SHA256 verification, writes case-local `rpointer.*` matching the installed conventions, rejects missing required files, refuses unexpected overwrites, and prints a manifest. It never writes to the reference (Phase 03) run directory.

**DATM pointer convention (verified from `datm_comp_mod.F90`).** The DATM reader reads **two lines** from `rpointer.atm`: line 1 → the `.datm.r.*.nc` name, line 2 → the `.datm.rs1.*.bin`. It uses only line 2 (the `.bin`) for the actual restart read; line 1 is a placeholder that need not exist on disk. The staging tool therefore stages the `.bin` (required) and writes both pointer lines, and does **not** fabricate a nonexistent DATM `.nc`.

**Staged 2019 set (checksums match the Phase 03 report / kickoff table exactly):**

| Component | File | Bytes | SHA256 |
|---|---|---|---|
| ELM restart | `…annual….elm.r.2019-01-01-00000.nc` | 411,864 | `07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f` |
| Coupler restart | `…annual….cpl.r.2019-01-01-00000.nc` | 126,716 | `519b30dea89db1840715eaf1b0fc5527f888b8540804e32f1b253461f71d216a` |
| DATM rs1 | `…annual….datm.rs1.2019-01-01-00000.bin` | 238,108 | `e85573f91a3b82b3c03348864a559dc1d6aefa6a3b70597080003ece9b53d03b` |
| ELM rh0 | `…annual….elm.rh0.2019-01-01-00000.nc` | 721,356 | `fff4e6243fcd0fa606e6e0614e5db8f2c91043b7719aac87abc598fa68368c95` |
| ELM rh1 | `…annual….elm.rh1.2019-01-01-00000.nc` | 721,356 | `f3510f9823d702a988657a303678c5e6e56947aa447e0e5e52760dc1b7791dd4` |

**Case-local `rpointer.*` written for 2019 (contents):**

```
rpointer.lnd : ./ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.elm.r.2019-01-01-00000.nc
rpointer.drv : ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.cpl.r.2019-01-01-00000.nc
rpointer.atm : ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.datm.r.2019-01-01-00000.nc     (line 1, placeholder)
               ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.datm.rs1.2019-01-01-00000.bin  (line 2, real restart)
```

Pointer checks: lnd→elm.r present, drv→cpl.r present, atm line-2→datm.rs1 present, atm line-1 `.nc` correctly absent on disk (placeholder, per convention). The staged restarts/pointers were unchanged by the later `case.setup` and `preview_namelists` (md5 verified before/after).

---

## 5. Pre-submission validation

| Check | Result |
|---|---|
| E3SM commit matches accepted revision | ✅ `c5c57db25b68…` |
| New CIME case independent of Phase 03 | ✅ separate CASEROOT/RUNDIR/EXEROOT |
| Copied executable checksum | ✅ `a4659c45…` identical |
| SourceMods match immutable baseline | ✅ all 3 SHA256 match |
| No EFC Fortran changes | ✅ none |
| Branch config points to 2019-01-01 | ✅ `RUN_TYPE=branch`, `RUN_REFDATE=2019-01-01`, `nrevsn`=2019 restart |
| All required 2019 component restarts staged | ✅ elm.r, cpl.r, datm.rs1 (+rh0/rh1) |
| Restart pointers reference 2019 | ✅ |
| No 2025 pointers in use | ✅ (grep for 2025 → none) |
| No startup override of the 2019 restart | ✅ `finidat` cleared; branch uses `nrevsn` |
| Original forcing / parameters preserved | ✅ `datm_in` identical; params inherited from Phase 03 campaign copies |
| Run duration exactly one year | ✅ `STOP_N=1 nyears` |
| `preview_namelists` succeeds | ✅ exit 0 |
| Generated namelists / streams / coupler consistent | ✅ only expected branch/path/cadence diffs |
| Outputs isolated from the accepted control | ✅ separate run dir |
| No build or spinup jobs | ✅ no `case.build`/`case.submit`; executable copied |

---

## 6. Slurm execution

**Script:** `scripts/run_abby_2019_branch_origexe.slurm` — adapted from the proven Phase 03 script (`run_abby_control_annual.slurm`), with branch-case paths. It sources the case's `.env_mach_specific.sh` (per the Phase 03B-A environment policy — the module-unload warnings are expected and were not "fixed"), verifies the executable SHA256, runs `./preview_namelists`, then executes `srun -n 1 -c 1 e3sm.exe` in the **foreground** with reliable exit-status propagation; it preserves all logs and does not call OLMT postprocessing or delete outputs.

**Submission (two attempts; see §9 for the first):**

| Item | Value |
|---|---|
| Command | `sbatch scripts/run_abby_2019_branch_origexe.slurm` |
| Job ID (accepted run) | `61969358` |
| Account / QoS / nodes / tasks | `m4803` / `shared` / 1 / `-n 1 -c 1` |
| sacct State / ExitCode | `COMPLETED` / `0:0` |
| Elapsed | `00:00:48` |
| Model completion | `cpl.log…`: `SUCCESSFUL TERMINATION OF CPL7-e3sm` |
| Logs | `run/slurm_61969358.out`, `run/slurm_61969358.err`, `run/e3sm_log.txt`, `run/cpl.log.261125-011042` |

**Genuine branch-restart evidence (coupler log):**

- `(seq_infodata_Init) restart file from rpointer= ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.cpl.r.2019-01-01-00000.nc`
- Model date sequence: `20190101 → 20190102 → … → 20191231 → 20200101`.

The run began at 2019-01-01 (not 2018), advanced exactly one calendar year, and stopped at 2020-01-01. Only benign PIO warnings appeared; Slurm stderr held only the expected module-unload notices.

---

## 7. Numerical reproduction

**Tool:** `scripts/compare_branch_restart_2019.py` (separate entry point; the Phase 03 `compare_control_reproduction.py` is unchanged). Output: `log/03b_a_comparison_summary.json`.

**Time alignment (decisive).** ELM history records carry averaging intervals in `time_bounds`, and a continuous multi-year control does not share record indices with a one-year branch:

- The Phase 03 control's first 2019 h1 record covers `time_bounds (364.958, 365.0)` days — the **last hour of 2018**.
- The branch's first h1 record covers `(365.0, 365.042)` — the **first hour of 2019**.

Aligning by index would compare different hours (and indeed produced a spurious ~1.2e-7 "difference"). The comparison therefore aligns records by their `time_bounds` interval and compares only the shared intervals.

**Result (aligned by time-bounds): VERDICT = EXACT.**

| Stream | File (branch vs control) | Shared intervals | ctrl-only | br-only | Vars | Global max abs diff |
|---|---|---|---|---|---|---|
| h0 (annual, end-2019) | `…restart_origexe….elm.h0.2020-01-01` vs `…annual….elm.h0.2020-01-01` | 1 | 0 | 0 | T/W/O_SCALAR, LITR3C, LITR3_HR, HR, TOTSOMC, TOTSOMN, TSOI, H2OSOI | 0.0 |
| h1 (hourly, 2019) | `…restart_origexe….elm.h1.2019-01-01-03600` vs `…annual….elm.h1.2019-01-01` | 8759 | 1 | 1 | K_LITR1/2/3, T/W/O_SCALAR, LITR3C, LITR3_HR, HR, TSOI, H2OSOI | 0.0 |

- Every variable: `max_abs_diff = 0.0`, `frac_exact_equal = 1.0`, `rmse = 0.0`. 21 variable comparisons, **global max abs diff 0.0**.
- The 1 `ctrl_only` interval is the control's final-2018 hour; the 1 `br_only` interval is the branch's first-2020 hour. These are the expected non-overlapping boundary hours, not missing/dropped data. No omission of the first or last day: coverage is the full 2019 year on the 8759 intervals both runs share.

All history times are `noleap`; h1 is hourly (8760 records/file); h0 is the single end-of-period annual snapshot. No fill-value or coverage anomalies.

---

## 8. 2020 checkpoint validation

The branch produced a complete, readable end-of-year checkpoint set:
`…restart_origexe….{cpl.r, datm.rs1.bin, elm.r, elm.rh0, elm.rh1}.2020-01-01-00000` plus `elm.h0.2020-01-01`.

**Scientific-state comparison (branch 2020 ELM restart vs Phase 03 2020 ELM restart):** 462 numeric variables compared element-wise; **global maximum absolute difference 0.0; zero variables with any nonzero difference** (2 char/metadata variables skipped, e.g. case-name strings). The one-year branch therefore reaches a **bitwise-identical scientific state** to the Phase 03 control at 2020-01-01.

Branch 2020 restart checksums (differ from Phase 03 only by case-name metadata; scientific arrays identical): `elm.r` `dcd125df…`, `cpl.r` `30a64ec3…`.

---

## 9. Problems and resolutions

1. **First submission failed (job `61969271`, rc 1, 2 s).** The run script's `source "${CASEROOT}/.env_mach_specific.sh"` failed because that file did not exist: I had run `preview_namelists` but not `case.setup`, and CIME generates `.env_mach_specific.sh` during `case.setup`. **Resolution:** ran `./case.setup` (exit 0), which created `.env_mach_specific.sh`; verified the staged restarts and `rpointer.*` were unchanged (md5 identical before/after). Resubmitted → job `61969358` COMPLETED. This was an operational sequencing fix within the validation case; no architecture, environment policy, or scientific configuration was changed. (Lesson for the staging/clone procedure: run `case.setup` before staging/submission.)
2. **h1 index-vs-time-bounds misalignment.** A naive index-aligned comparison showed a spurious ~1.2e-7 difference because the control and branch h1 series are offset by one hour. **Resolution:** aligned by `time_bounds`; the result is exactly 0.0 on all shared intervals. Documented as a required comparison technique (not floating-point nondeterminism).
3. **Benign PIO warnings and module-unload notices.** Present in normal ELM output / the CIME environment; left as-is per the environment policy.

No unresolved issues. The branch was not switched to startup/hybrid; the executable was not rebuilt; no original or Phase 03 data was modified.

---

## 10. Readiness for Phase 03B-B

This test establishes the exact external-initialization procedure OLMT should implement as reusable "prepare-only + external restart" functionality:

1. **Clone** the reference (control) case with `create_clone` **without `--keepexe`**; keep independent CASEROOT/RUNDIR/EXEROOT/SourceMods.
2. **Reuse the executable** by copying `e3sm.exe` into the new EXEROOT and verifying SHA256 (no rebuild; `BUILD_COMPLETE=FALSE` acceptable for external Slurm execution).
3. **Set branch XML:** `RUN_TYPE=branch`, `RUN_REFCASE=<ref case>`, `RUN_REFDATE=<YYYY-MM-DD>`, `RUN_REFTOD=00000`, `GET_REFCASE=FALSE`, `CONTINUE_RUN=FALSE`, plus `STOP_*`/`REST_*`.
4. **Clear any startup `finidat`** in the new case's `user_nl_elm` (branch uses `nrevsn`, which CIME sets from `RUN_REFCASE`/`RUN_REFDATE`). Do not alter restart data.
5. **Run `case.setup`** (required to generate `.env_mach_specific.sh`) **before** staging/submission.
6. **Stage the complete component restart set** for the chosen date into the new RUNDIR (the logic in `scripts/stage_abby_2019_branch_restart.py`): ELM `.elm.r`, coupler `.cpl.r`, DATM `.datm.rs1.bin` (required) and ELM `.elm.rh0/.rh1` (auxiliary), with checksum verification and no writes to the reference run dir.
7. **Write case-local `rpointer.*`** with the verified conventions: `rpointer.lnd = ./<case>.elm.r.<date>.nc`; `rpointer.drv = <case>.cpl.r.<date>.nc`; `rpointer.atm` = two lines (`datm.r.<date>.nc` placeholder, then `datm.rs1.<date>.bin`). Do not fabricate a DATM `.nc`.
8. **Execute** via the OLMT-style foreground `srun` script that sources the case `.env_mach_specific.sh`.

**OLMT metadata/ordering requirements discovered:** (a) `case.setup` must precede any run that sources `.env_mach_specific.sh`; (b) the restart reference filenames keep the **reference case name** (`RUN_REFCASE`), not the new case name — the staging and pointers must use the reference prefix; (c) `rpointer.atm` must retain the two-line convention even though only the `.bin` is read; (d) `preview_namelists`/`case.setup` do not overwrite staged `rpointer.*`, so staging can occur before or after namelist generation as long as `case.setup` has run. OLMT itself was not modified in this subphase.

---

## 11. Final status

**PASS.**

- ✅ Independent CIME case created; scientific configuration retained (only branch/cadence/path differences).
- ✅ Original executable reused with identical SHA256 (`a4659c45…`); no rebuild.
- ✅ Baseline SourceMods unchanged; no EFC mods.
- ✅ Complete 2019 checkpoint staged safely (checksums match Phase 03) with correct 2019 `rpointer.*`; no 2025 pointers used.
- ✅ Simulation genuinely initialized via `RUN_TYPE=branch` from the 2019 coupler/land restart (coupler log confirms) and completed the 2019 calendar year (`20190101 → 20200101`).
- ✅ 2019 scientific outputs reproduce Phase 03 **exactly** (time-bounds-aligned; global max abs diff 0.0 over 21 variable comparisons; 8759 shared hourly intervals + annual record).
- ✅ 2020-01-01 checkpoint complete, readable, and bitwise-identical in scientific state (462 restart arrays, max abs diff 0.0).
- ✅ Original control and Phase 03 annual-control assets untouched (2019 `elm.r` SHA256 intact; Phase 03 case `RUN_TYPE=startup`, `REST_N=1`; `Implementation_Plan.md` and prior reports unchanged).
- ✅ Procedure documented and reproducible via the scripts below.

The 2019 Phase 03 checkpoint is validated as a reusable branch-restart initial state. **Stopping here; Phase 03B-B requires separate owner approval.**

---

### Files created this subphase
- `scripts/stage_abby_2019_branch_restart.py` — reusable restart-staging + `rpointer` utility.
- `scripts/run_abby_2019_branch_origexe.slurm` — branch-run Slurm script (OLMT-style, foreground `srun`).
- `scripts/compare_branch_restart_2019.py` — time-bounds-aligned branch-vs-control comparison (separate entry point; Phase 03 comparator untouched).
- Branch CIME case `case/ABBY/restart_validation/ABBY_ctrlvertsoc_restart_origexe_I20TRCNPRDCTCBC` and its run/build products under `ABBY/restart_validation/…`.
- `log/03b_a_comparison_summary.json` — machine-readable comparison summary.
- `log/03b_a_branch_restart.md` — this report.

### Jobs
- `61969271` — FAILED (missing `.env_mach_specific.sh`; `case.setup` not yet run). Diagnosed and corrected.
- `61969358` — COMPLETED (ExitCode 0:0); the accepted branch run.
