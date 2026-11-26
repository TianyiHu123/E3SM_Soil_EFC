# Phase 03 — ABBY Historical Control Reproduction With Annual Restarts

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Phase:** 03 (CIME clone + OLMT-style Slurm execution + reproduction validation)
**Date:** 2026-11-24/25
**Status:** PASS — all acceptance criteria met; ready for owner review
**Governance:** `Implementation_Plan.md` and prior phase logs were read, not modified. The original control case/outputs were not modified.

---

## 1. Executive summary

The ABBY 2018–2024 historical control was reproduced in the campaign directory by cloning the original CIME case (`create_clone`, **no `--keepexe`**), reusing a checksum-verified copy of the original executable, changing **only** the restart cadence to annual (`REST_N=1`), and running the pre-built binary via a campaign-owned Slurm script modeled on OLMT's `create_multisite_script()`. No rebuild, no `case.build`/`case.submit`, no OLMT driver, and no OLMT postprocessing.

**Outcome: numerically EXACT reproduction.** The cloned run completed the full seven years (SUCCESSFUL TERMINATION, Slurm `ExitCode 0:0`), retained **all seven annual restart checkpoints (2019–2025)** for every component, and produced history output **bit-for-bit identical** to the original control: 168 variable-date comparisons across h0 (annual) and h1 (hourly) gave a global maximum absolute difference of **0.0**. The critical **2019-01-01** restart exists, is readable, has the correct vertical-soil-carbon dimensions, and has all companion files — it is ready to initialize the Phase 04/05 EFC treatment.

The original control case, its outputs, source, SourceMods, and the Phase 02 EFC forcing were left unchanged (verified by checksum and XML re-inspection).

---

## 2. Repository / source provenance

| Item | Value |
|---|---|
| E3SM source | `/global/homes/t/tianyihu/E3SM_Hu` |
| Commit (HEAD) | `c5c57db25b68d8bc87e28f1ff60e6e849939af67` ✓ expected |
| Branch | `v3.1.0-alpha-masterconfig/soil_decomp` ✓ expected |
| CIME `create_clone` | `/global/homes/t/tianyihu/E3SM_Hu/cime/scripts/create_clone` |
| Clone SRCROOT | `/global/u1/t/tianyihu/E3SM_Hu/cime/..` (same tree; `/global/u1` ≡ `/global/homes`) |
| Original executable | `…/ABBY_ctrlvertsoc_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe` |
| Original exe SHA256 | `a4659c455130b6e184509a789d09baec0dc8ec459b712653be2e48b0c25eaf15` (151,417,512 B) |
| Copied exe | `…/NEON_ctrlvertc_efc/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/bld/e3sm.exe` |
| Copied exe SHA256 | `a4659c455130b6e184509a789d09baec0dc8ec459b712653be2e48b0c25eaf15` — **identical** |

The executable was copied, not rebuilt. Its SHA256 matches the original exactly.

---

## 3. CIME clone

| Item | Value |
|---|---|
| Original case (clone source) | `/global/homes/t/tianyihu/E3SM_Hu/case_run/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` |
| New case (CASEROOT) | `/pscratch/…/NEON_ctrlvertc_efc/case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC` |
| New RUNDIR | `/pscratch/…/NEON_ctrlvertc_efc/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run` |
| New EXEROOT | `/pscratch/…/NEON_ctrlvertc_efc/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/bld` |
| CIME_OUTPUT_ROOT | `/pscratch/…/NEON_ctrlvertc_efc/ABBY/control` |
| BUILD_COMPLETE | `FALSE` (expected: executable copied, not built through this case) |

**Exact clone command (executed):**

```bash
/global/homes/t/tianyihu/E3SM_Hu/cime/scripts/create_clone \
  --clone  /global/homes/t/tianyihu/E3SM_Hu/case_run/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC \
  --case   /pscratch/…/NEON_ctrlvertc_efc/case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC \
  --cime-output-root /pscratch/…/NEON_ctrlvertc_efc/ABBY/control
# (NO --keepexe)
```

**Clone validation (all passed):**

- CASEROOT/RUNDIR/EXEROOT/CIME_OUTPUT_ROOT are campaign-owned and independent of the original.
- SRCROOT resolves to the verified E3SM tree.
- Case XML and `user_nl_*` present; `case.setup` + `preview_namelists` succeed.
- SourceMods are **independent regular-file copies** (verified with `readlink`: all three return "(regular file)", not symlinks back to the original).
- Original case unchanged: its SourceMods SHA256 are unchanged, `REST_N` is still 7, and its RUNDIR/EXEROOT are intact.

**SourceMods verification.** An immutable baseline snapshot was staged at `SourceMods/control-baseline/src.elm/`, byte-identical to the original control SourceMods, and the clone's SourceMods match it:

| File | SHA256 | clone == baseline == original control |
|---|---|---|
| `CNStateType.F90` | `8241c6506676bc46f1a7e61e4223262a2f2e48ee03f53b355541e34beab5c2ec` | ✓ |
| `ColumnDataType.F90` | `abf2e37ecef25cfc074579cc8adc53662512dd3445a95634271175f174975317` | ✓ |
| `DecompCascadeCNMod.F90` | `3e4240a41aaf94306ad609653ea1665bbc1603e7bfe6a5d926902f39f41289f4` | ✓ |

No EFC modifications are present (`grep efc_lignin_scalar` → 0 matches). `SourceMods/control-efc/` was not touched.

---

## 4. Scientific configuration comparison

**Preserved from the original (verified by `xmlquery` and `preview_namelists`):** compset `I20TRCNPRDCTCBC`, machine pm-cpu, resolution `hcru_hcru`/`1x1pt_ABBY`, `use_vertsoilc=.true.`, `use_nofire=.true.`, CNP/RD/CTC, `RUN_TYPE=startup`, `CONTINUE_RUN=FALSE`, `RUN_STARTDATE=2018-01-01`, `STOP_OPTION=nyears STOP_N=7`, `DOUT_S=FALSE`, DATM 2018–2024, CO2 diagnostic 367 ppmv, `ATM_NCPL=24`, TOTALPES=1, and the original final-spinup `finidat` with `check_finidat_*_consistency=.false.`

**The only intentional change — restart cadence:**

| Setting | Original | Reproduction |
|---|---|---|
| `REST_OPTION` | nyears | nyears |
| `REST_N` | **7** | **1** |

**Input staging (byte-identical copies; paths repointed in the clone):**

| Input | SHA256 | Action |
|---|---|---|
| `clm_params.nc` | `3876806bdaf2c432dde41db748b139b962068f6c1b0a1c86324c60eaf91042e9` | copied to campaign RUNDIR; `paramfile` repointed |
| `CNP_parameters.nc` | `fc9323002ef94ceeb480f1f9b97b1a876a29667f076197c3e1c49216b181357c` | copied to campaign RUNDIR; `fsoilordercon` repointed |
| `finidat` (final-spinup 0201 restart) | — | reference preserved (immutable shared input) |
| `fsurdat`, domain, DATM forcing | — | references preserved (immutable shared inputs) |

**Generated-namelist comparison (clone vs original CaseDocs):**

- `lnd_in`: only differences are the two repointed input paths (`paramfile`, `fsoilordercon` → byte-identical campaign copies) and the build-namelist provenance comment (new case path). All science identical: `-bgc bgc -nutrient cnp -nutrient_comp_pathway rd -soil_decomp ctc -methane`, `use_case 20thC_transient`, `start_ymd=20180101`, `use_vertsoilc=.true.`, `use_nofire=.true.`, `spinup_state=0`, `hist_mfilt=1,8760`, `hist_nhtfrq=-8760,-1`.
- `datm_in`: **identical** (empty diff).
- `drv_in`: only `restart_n 7 → 1` (the intended cadence change).
- All four `datm.streams.txt.*` files: **identical** to the original.
- No clone configuration references the original run directory.

---

## 5. Slurm workflow

**Script:** `scripts/run_abby_control_annual.slurm` (OLMT-style, modeled on `model_ELM/ensemble.py::create_multisite_script()`, simplified for a single site; foreground `srun` for reliable exit-status propagation).

Key elements: SBATCH `--time=00:30:00 --constraint=cpu --qos=shared --account=m4803 --nodes=1 --ntasks=1 --cpus-per-task=1`; sources the case's `.env_mach_specific.sh` for the runtime environment; verifies `e3sm.exe` SHA256 (aborts on mismatch); runs `./preview_namelists`; then `srun -n 1 -c 1 "$EXEROOT/e3sm.exe" > e3sm_log.txt 2>&1`; checks `rc`; preserves all logs/restarts; does **not** call `manage_postproc.py`, `case.build`, or `case.submit`.

**PE layout check:** original `TOTALPES=1`, `NTASKS_LND=NTHRDS_LND=1` → `srun -n 1 -c 1` is correct.

**Runtime-environment correction (documented operational adjustment).** The original `.sh` wrapper hardcoded `LD_LIBRARY_PATH=…/opt/cray/libfabric/1.22.0/lib64`, but that libfabric version is no longer installed on the current Perlmutter nodes (now `2.3.1`). Rather than hardcode a path, the script **sources the case's CIME-generated `.env_mach_specific.sh`**, which loads the correct modules (`PrgEnv-intel/8.6.0`, `intel/2025.3`, `cray-mpich/9.0.1`, cray netcdf/hdf5/pnetcdf) and sets library paths consistently. Verified: after sourcing, `ldd e3sm.exe` reports no "not found" and `libfabric.so.1` resolves to `/opt/cray/libfabric/2.3.1/lib64`. This changes no scientific configuration.

**Submission and status:**

| Item | Value |
|---|---|
| Command | `sbatch scripts/run_abby_control_annual.slurm` |
| Job ID | `61963467` |
| Account / QoS / walltime | `m4803` / `shared` / `00:30:00` |
| Resources | nodes=1, ntasks=1, cpus-per-task=1 |
| sacct State / ExitCode | `COMPLETED` / `0:0` |
| `e3sm.exe` step elapsed | `00:05:10` |
| Model completion evidence | `cpl.log…`: `SUCCESSFUL TERMINATION OF CPL7-e3sm` |
| Logs | `run/slurm_61963467.out`, `run/slurm_61963467.err`, `run/e3sm_log.txt`, `run/cpl.log.261124-224638` |

The model log contains only benign PIO warnings (non-contiguous read buffer; empty-string attributes); no errors. Slurm stderr contains only harmless "module cannot be unloaded" notices.

---

## 6. Restart inventory

All seven annual checkpoints (2019-01-01 … 2025-01-01) were retained for every component; `DOUT_S=FALSE` kept everything in RUNDIR and no cleanup/OLMT postprocessing ran.

| Component | Count | Per-file size | Dates |
|---|---|---|---|
| `elm.r.*.nc` | 7 | 411,864 B | 2019…2025 |
| `cpl.r.*.nc` | 7 | 126,716 B | 2019…2025 |
| `elm.rh0.*.nc` | 7 | 721,356 B | 2019…2025 |
| `elm.rh1.*.nc` | 7 | 721,356 B | 2019…2025 |
| `datm.rs1.*.bin` | 7 | — | 2019…2025 |

DATM writes only a binary `.rs1` restart (no `.datm.r.*.nc`), matching the original control exactly. `rpointer.lnd/drv/atm` point to the latest checkpoint (2025-01-01), as expected for a completed run.

**Per-year checksums (ELM + coupler land/driver restarts), SHA256 (16-char prefix):**

| Year | `elm.r` | `cpl.r` |
|---|---|---|
| 2019 | `07c602a8bdad5f67…` | `519b30dea89db184…` |
| 2020 | `9e9cb2c0152bfebe…` | `4c224db430083a86…` |
| 2021 | `f8841cd6a81a5b7d…` | `3e8fe2b0b82e062e…` |
| 2022 | `e3bca3a0c5281ff9…` | `f52168d95cd1cca8…` |
| 2023 | `c3202dab1e524492…` | `d43a0bddf77287cc…` |
| 2024 | `f0c2a98199f9269d…` | `daaf23c033892b37…` |
| 2025 | `dd900ec569b3bc0f…` | `f6e002d6950d48e4…` |

### 2019-01-01 checkpoint (critical deliverable)

- **Exists and is readable** (`ncdump -k` → `cdf5`).
- Represents the **end of the reproduced 2018 control year** (first annual restart of the 7-year run).
- Correct vertical-carbon dimensions: `column=16`, `levgrnd=15`, `levtot=20`.
- Companion files present: `cpl.r`, `datm.rs1.bin`, `elm.rh0`, `elm.rh1`, plus `elm.h0`/`elm.h1`.
- Full SHA256 set:
  - `elm.r`  `07c602a8bdad5f672c598601eec3de61f6350df602a4e3cdbe7c8d0d169d257f`
  - `cpl.r`  `519b30dea89db1840715eaf1b0fc5527f888b8540804e32f1b253461f71d216a`
  - `elm.rh0` `fff4e6243fcd0fa606e6e0614e5db8f2c91043b7719aac87abc598fa68368c95`
  - `elm.rh1` `f3510f9823d702a988657a303678c5e6e56947aa447e0e5e52760dc1b7791dd4`
  - `datm.rs1` `e85573f91a3b82b3c03348864a559dc1d6aefa6a3b70597080003ece9b53d03b`
- It is **not** the final-spinup 0201 restart (distinct case name, date, and content).

**Note on file size.** The reproduced `elm.r` files are 411,864 B vs the original restart's 411,856 B — an 8-byte difference attributable to the longer case-name string (`…_annual_…`) stored as metadata, not to scientific state. The §7 history comparison confirms identical physics.

**Read-only staging plan for Phase 04/05 (not executed).** To initialize the EFC treatment from 2019-01-01, copy (do not move) the 2019 `elm.r`, `cpl.r`, `datm.rs1.bin`, and `elm.rh0/rh1` into the treatment case's RUNDIR, and point the treatment's `finidat` (startup-from-finidat, mirroring the control's own mechanism) at the copied 2019 `elm.r`, or set up a branch/hybrid run referencing this reproduction as RUN_REFCASE with RUN_REFDATE=2019-01-01. Do not modify the reproduction's active `rpointer.*` files; stage copies instead. Final mechanism to be decided in Phase 04/05.

---

## 7. Numerical reproduction

**Tool:** `scripts/compare_control_reproduction.py` → machine-readable `log/03_comparison_summary.json`. It discovers h0/h1 files, validates no-leap time coordinates, matches timestamps/layers, masks fill values, and reports exact-equality counts, max-abs/relative differences, and RMSE.

**Coverage:** 8 common h0 dates (annual, 2018-01-01…2025-01-01) and 8 common h1 dates (hourly, 8760 records/year); both `calendar="noleap"`, `units="days since 2018-01-01"`. No coverage discrepancies.

**Result: VERDICT = EXACT.**

| Metric | Value |
|---|---|
| Variable-date comparisons | 168 |
| Global max absolute difference | **0.0** |
| All exact-equal | **True** |
| Coverage issues | none |

Per-variable max absolute difference over all dates and streams (all **0.0**): `K_LITR3`, `K_LITR1`, `K_LITR2`, `T_SCALAR`, `W_SCALAR`, `O_SCALAR`, `LITR3C`, `LITR3_HR`, `HR`, `TOTSOMC`, `TOTSOMN`, `TSOI`, `H2OSOI`.

Stream mapping (verified): `K_LITR1/2/3` are hourly-only (h1); `TOTSOMC`/`TOTSOMN` are annual-only (h0); the remaining variables appear on both and were compared on both. Bitwise identity is expected and achieved because the executable, parameters, forcing, initial conditions, and SourceMods are unchanged; only the restart cadence differs, which does not affect the physics time-stepping.

---

## 8. Issues and corrections

1. **Stale libfabric path (resolved).** The original `.sh` wrapper's hardcoded `libfabric/1.22.0` path is gone on current nodes. Corrected by sourcing the case's `.env_mach_specific.sh` (authoritative CIME environment, now `libfabric/2.3.1`); verified all executable libraries resolve. No scientific change.
2. **Restart file size +8 bytes.** Due to the longer case-name string in restart metadata, not scientific state; history comparison is bitwise identical.
3. **`BUILD_COMPLETE=FALSE`.** Expected and acceptable for the approved external-run workflow (executable copied, not built via this case). No locked files were edited and the build status was not falsified.
4. **DATM restart is `.rs1.bin` only.** No `.datm.r.*.nc` is written; this matches the original control (the `rpointer.atm` lists both names but only the `.bin` is produced). Not a missing file.
5. **PIO warnings.** Benign (non-contiguous buffer, empty-string attributes); present in normal ELM output.

No scientific configuration or inputs were changed to force completion. No unresolved concerns.

---

## 9. Phase 04 readiness

The **2019-01-01** restart set is complete, readable, dimensionally correct, and numerically consistent with an exactly reproduced 2018 control year. It can initialize the future EFC treatment (2019–2024) via startup-from-`finidat` (pointing `finidat` at a staged copy of the 2019 `elm.r`) or via branch/hybrid referencing this reproduction (RUN_REFDATE=2019-01-01). The staging must copy restart files and must not modify the reproduction's active `rpointer.*`. The exact CIME restart mode will be finalized in Phase 04/05.

The Phase 02 EFC forcing (`efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`, noleap, 2019–2024, 10 layers) is already validated and independent of this run, so both Phase 04 prerequisites (a 2019 restart and the forcing) are now in place.

---

## 10. Completion status

**PASS.** All Phase 03 acceptance criteria are met:

1. ✅ CIME clone exists in the campaign directory (independent CASEROOT/RUNDIR/EXEROOT).
2. ✅ Scientific configuration matches the original (only restart cadence changed; namelists/streams verified).
3. ✅ SourceMods independently preserved and byte-verified (baseline snapshot; no EFC mods).
4. ✅ Executable reused without recompilation (SHA256 identical).
5. ✅ Original final-spinup initialization retained (`finidat`, consistency checks preserved).
6. ✅ Full 2018–2024 run completed (`SUCCESSFUL TERMINATION`, Slurm `ExitCode 0:0`).
7. ✅ All seven annual restart checkpoints (2019–2025) retained for every component.
8. ✅ 2019 restart set complete, readable, correct dimensions, usable for the future experiment.
9. ✅ Native outputs reproduce the original control **exactly** (168 comparisons, global max abs diff 0.0).
10. ✅ Findings documented here; machine-readable evidence in `log/03_comparison_summary.json`.

**Original control and all protected assets unchanged** (verified: original `REST_N=7`, original SourceMods SHA256, original run dir still holds only the 2025-01-01 restart; `SourceMods/control-efc/`, Phase 02 forcing, and prior phase logs untouched).

Phase 03 is complete. Stopping here; Phase 04 (EFC Fortran implementation) requires separate approval.

---

### Files created this phase
- `scripts/create_abby_control_clone.sh` — reproducibility record of the clone/config steps.
- `scripts/run_abby_control_annual.slurm` — campaign Slurm run script (OLMT-style, foreground `srun`).
- `scripts/compare_control_reproduction.py` — reusable reproduced-vs-original history comparison.
- `SourceMods/control-baseline/src.elm/{CNStateType,ColumnDataType,DecompCascadeCNMod}.F90` — immutable baseline snapshot.
- CIME case `case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC` and its run/build products under `ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/`.
- `log/03_comparison_summary.json` — machine-readable comparison summary.
- `log/03_control_reproduction.md` — this report.
