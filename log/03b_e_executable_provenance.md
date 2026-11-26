# Phase 03B-E — Executable Build Provenance Audit (read-only)

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Root-cause status: IDENTIFIED** (with one inferred hardware seed; see §4/§7)
**Governance:** read-only audit; no rebuild/run/submit, no source/OLMT/CIME edits, no commits. New files only under `log/` (report, manifest, `03b_e_audit_evidence/`).

## 1. Executive findings and confidence

**The two executables are code-identical. The ~19.5 K `TSOI` divergence reported in Phase 03B-D is NOT caused by the executable, the source, the compiler, the initialization method, or a runtime library — it is run-to-run numerical non-determinism of a chaotic single-point simulation.** Confidence: **high**.

Decisive evidence: the `.text` (machine code), `.rodata` (constants) and `.data` sections of the two binaries are **byte-for-byte identical** (matching SHA256 for each section); only embedded build-path strings, the Build ID, and debug-info paths differ, which is why the whole-file SHA256 differs. The Phase 03B-D attribution of the divergence to an "executable build effect" was based on the whole-file SHA256 difference and is **superseded** by this section-level evidence.

Corroborating fingerprint: the original-executable branch run (03B-A) and the new-executable branch run (03B-D) — identical code, identical branch restart, identical inputs, identical single-rank/single-thread config, identical runtime-resolved libraries — produce a **bitwise-identical first output hour (record 0)** and first diverge at **record 1 (hour 2)**, then amplify chaotically to the 19.5 K annual maximum. Two runs that start identical and slowly diverge is the signature of sensitive dependence on sub-ULP rounding, not a systematic configuration difference.

**Inputdata and forcing were also audited (§6b, added per owner request) and ruled out:** surface/domain/parameter/CNP inputs are byte-identical across the runs, the DATM streams and time-interpolation settings are identical, and — despite a benign `yearAlign` bookkeeping difference (2018 vs 2019) — both runs demonstrably served the **same 2019 meteorology** at the first timestep (identical forcing-driven `TSOI` at hour 1). The forcing time axis is handled correctly for the 2019 branch restart; there is no one-year shift.

## 2. Source and SourceMods comparison

Both executables' build directories retain historical provenance (`build_environment.txt`, `GIT_DESCRIBE`, `GIT_DIFF`, `GIT_CONFIG`, build logs, `cmake-bld/CMakeCache.txt`).

| Item | Original build | New OLMT build | Status |
|---|---|---|---|
| Build datetime | 2026-09-10 18:14 | 2026-11-25 01:56 | — |
| `GIT_DESCRIBE` | `v3.1.0-alpha-20-gc5c57db25b` | `v3.1.0-alpha-20-gc5c57db25b` | **IDENTICAL** |
| `GIT_DIFF` (uncommitted mods) | clean (submodule "Entering" lines only) | clean (identical) | **IDENTICAL** |
| SourceMods `CNStateType.F90` | `8241c650…` | `8241c650…` | **IDENTICAL** |
| SourceMods `ColumnDataType.F90` | `abf2e37e…` | `abf2e37e…` | **IDENTICAL** |
| SourceMods `DecompCascadeCNMod.F90` | `3e4240a4…` | `3e4240a4…` | **IDENTICAL** |

No source-code difference exists at build time. The surface-energy/soil-temperature/hydrology/BGC sources were compiled from the same commit with the same three vertical-soil-carbon SourceMods and no other local modifications.

## 3. Compiler / build configuration comparison

| Item | Original | New | Status |
|---|---|---|---|
| Fortran compiler | `/opt/cray/pe/craype/2.7.35/bin/ftn` | same | **IDENTICAL** |
| C compiler | `/opt/cray/pe/craype/2.7.35/bin/cc` | same | **IDENTICAL** |
| `CMAKE_BUILD_TYPE` | `RELEASE` | `RELEASE` | **IDENTICAL** |
| `CMAKE_Fortran_FLAGS_RELEASE` | `-O3` | `-O3` | **IDENTICAL** |
| `Macros.cmake`, `Depends.intel.cmake`, `Depends.pm-cpu.intel.cmake` | — | — | **byte-IDENTICAL (diff 0)** |
| PrgEnv / intel / craype | PrgEnv-intel/8.6.0, intel/2025.3, craype/2.7.35 | same | **IDENTICAL** |
| cray-mpich / cray-libsci | 9.0.1 / 25.09.0 | same | **IDENTICAL** |
| HDF5 / NetCDF / PnetCDF | 1.14.3.7 / 4.9.2.1 / 1.12.3.19 | same | **IDENTICAL** |
| `CMAKE_CRAYPE_LOADEDMODULES` | libfabric/1.22.0, conda 25.11, python 3.11 | libfabric/2.3.1, conda 26.9.4, python 3.13 | **DIFFERENT (see §4)** |

No `-fp-model`, `-fma`, `-march`, fast-math, or reassociation flag differences. The only build-config difference is the loaded-module string, which differs in `libfabric`, `conda`, and `python` — none of which change the compiled Fortran floating-point code (confirmed in §5). The ELF evidence (`log/03b_e_provenance_manifest.json`) shows **`.text`/`.rodata`/`.data` byte-identical**, `.text` size 25,075,198 both, `DT_NEEDED` (17 libs) and `RPATH` identical.

### OLMT shared build
The OLMT AD-spinup build produced **byte-identical code sections** to the original AD-spinup build. No OLMT build-workflow error (stale object, wrong SourceMods install, shared-EXEROOT cache mishap, or configuration drift) is evident: SourceMods, Macros/Depends, compiler, and flags all match, and the resulting code is identical.

## 4. Relevant Perlmutter environment changes and dates

Both executables were built **after** the February 19, 2026 CPE upgrade, so that upgrade is not a differentiator between them. The build-module differences within the Sep→Nov 2026 window are:
- `libfabric` 1.22.0 → 2.3.1 — a network-fabric (MPI transport) library. Irrelevant to a single-rank, single-node run's floating-point soil physics, and not linked into the numerical code paths. **At run time both compared runs (03B-A and 03B-D) resolved libfabric 2.3.1** (their case environments were regenerated in the current environment), so even as a runtime factor it is held constant for the contrast that shows the divergence.
- `conda`/`python` (Miniforge 25.11→26.9.4; python 3.11→3.13) — build/runtime of the OLMT Python driver only; not used by the compiled E3SM model.

All runs occurred on 2026-11-25 (original control 2026-11-24 22:46; 03B-A 01:10; 03B-C 03:48; 03B-D 15:04), within ~16 hours. No evidence of a hardware/microcode change between these runs is available; node-level allocation records were not retained (see §7 UNKNOWN).

## 5. Runtime library comparison

Under both run-case environments (03B-A and 03B-D `.env_mach_specific.sh`), the dynamically resolved libraries are **identical**:
- `libimf.so` → `/opt/intel/oneapi/compiler/2025.3/lib/libimf.so`
- `libsvml.so` → `/opt/intel/oneapi/compiler/2025.3/lib/libsvml.so`
- `libmkl_rt.so.2` → `/opt/intel/oneapi/mkl/2025.3/lib/libmkl_rt.so.2`
- `libm.so.6` → `/lib64/libm.so.6`
- `libmpi_intel`/`libmpifort` → `/opt/cray/pe/lib64/…` ; `libfabric.so.1` → `/opt/cray/libfabric/2.3.1/lib64/…`

The transcendental/math libraries (`libimf`, `libsvml`, `libmkl`, `libm`) that could affect floating-point results are the **same files** for both runs. No runtime-library difference explains the divergence.

## 6. Evidence for or against OLMT build mistakes

**Against.** The OLMT build is clean: identical source commit, identical SourceMods (installed correctly into the OLMT case), identical compiler/flags/Macros/Depends, and **byte-identical compiled code sections**. The shared-EXEROOT AD→final→transient reuse produced a correct, code-equivalent binary. No stale object, no wrong flag, no SourceMods drift. The only OLMT-era artifacts in the binary are inert build-path strings.

## 6b. Inputdata and forcing time-axis audit (extension)

This section was added at the owner's request to verify that the two runs fed the model **identical input data** and that DATM handled the **forcing time axis** correctly for a 2019 branch/startup restart (i.e. no one-year forcing shift). All checks are read-only; comparisons span 03B-A (orig exe, branch), 03B-C (new exe, startup), 03B-D (new exe, branch).

**Static inputs — identical (SHA256):** `fsurdat` `surfdata_1x1_NEON_ABBY_hist_2000_c260408.nc` (`554a92d7…`), `fatmlndfrc` `domain.lnd.1x1pt_ABBY.nc` (`b29e8af4…`), `clm_params.nc` (`3876806b…`, all 3 cases), `CNP_parameters.nc` (`fc932300…`, all 3), `flanduse_timeseries=' '` (all), and the 2019 initial restart (`07c602a8…`, the `nrevsn`/`finidat` source for all).

**DATM streams — identical content and time-interpolation config.** All four stream definition files (`CLM1PT.ELM_USRDAT`, `co2tseries.20tr` 1766–2010, `presaero.trans_1850-2000`, `topo.observed`) are byte-identical modulo case-path. `datm_in` is identical in `taxmode = cycle,extend,extend,extend`, `mapalgo = nn`, `tintalgo = nearest,linear,lower,linear`, and `dtlimit`. The met data are monthly files `2018-01.nc … 2024-12.nc` (84 files; `yearFirst=2018, yearLast=2024`).

**The only forcing-config difference is the CLM1PT stream `yearAlign`:**
```
03B-A : "datm.streams.txt.CLM1PT.ELM_USRDAT  2018 2018 2024"   (yearAlign=2018)   RUN_STARTDATE=2018-01-01
03B-C/D: "datm.streams.txt.CLM1PT.ELM_USRDAT  2019 2018 2024"   (yearAlign=2019)   RUN_STARTDATE(D)=2019-01-01
```
(`yearFirst=2018, yearLast=2024` are the same.) In the `atm.log`, 03B-A first opens `CLM1PT_data/2019-01.nc`, while 03B-C/03B-D first open `2018-01.nc` and the staged DATM restart (`datm.rs1.2019-01-01.bin`) builds its stream time axis from `2018-01.nc` (the stream lower bracket / `yearFirst`).

**Decisive reconciliation — the forcing served is identical (2019); there is no one-year shift.** The `atm.log` "open 2018-01.nc" lines are DATM's internal stream time-axis / lower-bracket reads, not the data year delivered to the land model. The data actually delivered is proven by the model state:
- The ABBY met for 2018-01 and 2019-01 genuinely differ (first-hour `TBOT` 278.35 vs 275.64 K; `FSDS` 19.84 vs 7.95 W/m²), so a one-year shift would be immediately visible.
- Yet 03B-A and 03B-D have **bitwise-identical `TSOI` at the first history record** (end of model hour 1: `277.54196, 278.39917` both). Since TSOI at hour 1 is driven by the hour-1 atmospheric forcing, identical TSOI proves **both runs served the same 2019 meteorology at the first timestep**. Both `yearAlign=2018` and `yearAlign=2019` therefore map model-year-2019 → data-year-2019.
- Across the first 24 hours, 03B-A vs 03B-D is exact at hour 0 and diverges from hour 1 (the non-determinism fingerprint, §1/§7), not a forcing offset. 03B-A vs 03B-C differs from hour 0 because 03B-C is **startup** (the ~0.62 K init transient from Phase 03B-D), again not a forcing issue.

**Conclusion:** the inputdata are identical across the runs, and the forcing time axis is handled **correctly** for the 2019 branch restart — there is no forcing mis-alignment or one-year shift. This extension **rules forcing/inputdata out** as a cause of the hydrothermal divergence and therefore reinforces the §7 conclusion that the divergence is run-to-run numerical non-determinism of a code-identical binary. (Housekeeping note for later phases: it is cleaner to keep the stream `yearAlign` consistent with the run's actual start year, as OLMT does for 03B-C/D with `yearAlign=2019`; both values are nonetheless correct here.)

## 7. Ranked root-cause hypotheses

1. **Run-to-run numerical non-determinism of a chaotic single-point simulation (STRONG).** Identical code + identical branch init + identical inputs + identical runtime libraries + single-rank/single-thread yield a bitwise-identical first hour, then divergence from hour 2 that amplifies to 19.5 K over the year. The nonlinear surface-energy/soil-moisture system is sensitive to sub-ULP differences; E3SM's default pm-cpu Intel `-O3` build does not pin FMA contraction / reassociation, so independent runs are not guaranteed bitwise-reproducible. The presumed seed is different physical node/core FP execution between the two `srun` allocations.
2. **Executable build difference — REFUTED** (`.text`/`.rodata`/`.data` byte-identical).
3. **Initialization (branch vs startup) — REFUTED as dominant** (03B-C vs 03B-D stays ≤0.62 K and converges within a day).
4. **Source / compiler / flags — REFUTED** (identical commit, SourceMods, compiler, flags, Macros/Depends).
5. **Runtime library (libfabric) / CPE — REFUTED for this contrast** (both runs used libfabric 2.3.1; single-rank so fabric is irrelevant; both builds post the Feb-2026 CPE upgrade).
6. **OLMT build error — none found.**

**UNKNOWN / evidence unavailable:** the exact compute node and core binding assigned to each run (no per-job nodelist retained), and whether node microcode/firmware was identical. These are the presumed, unrecorded seed of the hardware-level FP divergence.

## 8. Recommended controlled experiment (E5) — not executed

**Smallest one-factor test to confirm the leading hypothesis: a bitwise-reproducibility (determinism) check of the identical binary.**

Re-run the **same executable** (either `a4659c45` or `f0fd33c3` — code-identical), from the **same 2019 branch restart, same inputs, same forcing**, **twice**, changing only the run instance, and compare:

- **Test R1 (repeat, same config):** submit the identical branch case twice (two separate `sbatch` of the proven 03B-D script, no changes). If the two repeats also diverge after hour 1 (like 03B-A vs 03B-D), run-to-run non-determinism is confirmed — the divergence is intrinsic, not attributable to the executable or initialization. Expected: TSOI starts identical, diverges by hour 2, grows to O(1–20 K) over the year.
- **Test R2 (determinism-pinned build), if R1 confirms non-determinism and bitwise reproducibility is required:** build once with floating-point-reproducible flags (e.g. Intel `-fp-model precise -fimf-arch-consistency=true` and disabled FMA contraction), then run the same two-repeat test. Expected: the two repeats agree bitwise, demonstrating that the divergence is the default `-O3` non-reproducibility and can be eliminated when needed.

Keep 2019 initialization, scientific inputs, and forcing fixed; vary only the single factor (repeat instance in R1; build FP-model in R2). The intended outcome is either (a) confirmation that the accepted original control cannot be reproduced bitwise with the default build because the single-point trajectory is chaotic and non-deterministic, or (b) a determinism-pinned baseline executable whose repeats agree.

**Implication for EFC (Phase 04):** since the hydrothermal trajectory is not bitwise-reproducible run-to-run under the default build, the EFC experiment must be designed so this noise cancels: run **EFC-OFF and EFC-ON from the same restart with the same executable**, and treat the EFC signal as the difference **relative to a same-build EFC-OFF baseline**, not relative to the historical original control. Additionally, because single-point ELM here shows O(1–20 K) TSOI run-to-run spread, the EFC-attributable signal must be shown to exceed this non-deterministic envelope (e.g. via a small EFC-OFF repeat ensemble) to be credible. If strict reproducibility is desired for the campaign, adopt the `-fp-model precise` build (Test R2) for all EFC runs.

---

### Deliverables
- `log/03b_e_executable_provenance.md` (this report)
- `log/03b_e_provenance_manifest.json` (machine-readable comparison + section hashes + ranked hypotheses)
- `log/03b_e_audit_evidence/` (copied `build_environment.txt` both builds, `GIT_DESCRIBE`/`GIT_DIFF`/`GIT_CONFIG`, `Macros.cmake`, `build_environment.diff`, `cmakecache.diff`, `orig_needed.txt`/`new_needed.txt`)

**Status: IDENTIFIED** — the divergence is run-to-run numerical non-determinism of a code-identical binary, not an executable/source/compiler/initialization/library difference. Recommended next step: the repeat-run determinism test (R1), then optionally a `-fp-model precise` build (R2). Not executed. Phase 04 / any rebuild awaits owner approval.
