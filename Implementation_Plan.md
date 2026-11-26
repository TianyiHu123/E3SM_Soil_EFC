# EFC-Lignin Integration into ELM — Campaign Implementation Plan

**Campaign:** Microbial-informed lignin decomposition in vertically resolved ELM soil biogeochemistry  
**Initial site / reference case:** NEON ABBY / `ABBY_ctrlvertsoc`  
**Computing platform:** NERSC Perlmutter CPU  
**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`  
**Document version:** 0.3 · 2026-11-25

> **Purpose and governance.** This document defines the campaign's scientific objectives, numerical contract, architectural decisions, reference assets, and enduring validation requirements. It is **not** a progress tracker, execution handoff, or authorization record. Detailed procedures, phase-specific acceptance checklists, job IDs, validation results, unresolved incidents, and implementation status belong in the corresponding `log/` reports and standalone Codex kickoff prompts. Revise this plan only when the scientific scope or a consequential campaign-level design decision changes.

## 1. Scientific objectives and experiment design

The primary objective is to assess how ELM's lignin litter decomposition and downstream soil carbon dynamics respond when the conventional **temperature × moisture** decomposition multiplier is replaced by a prescribed microbial extracellular enzyme functional class (**EFC**) lignin scalar.

The initial experiment is a controlled, **offline, one-way structural sensitivity test**:

- **Reference:** ABBY `I20TRCNPRDCTCBC`, with CNP nutrients, RD nutrient competition, CTC soil decomposition, and vertically resolved soil carbon (`use_vertsoilc=.true.`).
- **Control:** a scientifically equivalent historical simulation covering **2018-01-01 through 2024-12-31**, retaining full-component restart checkpoints at annual boundaries. The 2019-01-01 control state supplies the common initial condition for the treatment.
- **Treatment:** **2019-01-01 through 2024-12-31**, driven by fixed daily EFC-lignin predictions for ten active decomposition layers.
- **Intervention:** replace only the temperature–moisture multiplier of the lignin litter decomposition rate (`k_l3`, `i_litr3`); preserve all other pool kinetics, depth and oxygen factors, nutrient limitations, transfers, and bookkeeping.
- **Controlled factors:** retain the reference parameter, forcing, surface, domain, CO₂, and relevant initialization configurations unless a difference is explicitly part of a documented experiment.
- **Scope boundary:** no EFC retraining, online Python–Fortran exchange, additional-site generalization, ensemble parameter perturbation, or surrogate–MCMC calibration in the initial ABBY experiment. The workflow enhancements described below should nevertheless support those future activities.

**Interpretation limits.** The prescribed EFC series is inferred from existing control hydrothermal states and does not respond to feedbacks in the EFC-driven run. Option A applies a **per-layer min–max normalization over the full 2019–2024 period**; it is not a physically calibrated kinetic parameterization, removes absolute between-layer abundance information, can set a layer's minimum multiplier to zero, and has a range different from the original `t_scalar * w_scalar` multiplier. Results must be interpreted as retrospective structural sensitivity, not as a prospective or independently calibrated enzyme-kinetics prediction.

## 2. Scientific and numerical contract

### 2.1 Decomposition-rate intervention

In the ELM vertically resolved decomposition pathway, the conceptual change is restricted to the lignin litter rate:

```fortran
! Reference (schematic; actual source controls rate conversion)
decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt

! EFC treatment when explicitly enabled
decomp_k(c,j,i_litr3) = k_l3 * efc_lignin_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt
```

The actual Fortran implementation must follow ELM's existing timestep, index, initialization, and transition conventions; this schematic is not a drop-in code patch. The control formula remains the **default (EFC OFF)**, including any other `t_scalar` and `w_scalar` diagnostic calculations. Do not alter non-lignin decomposition rates, the non-vertical branch, or C/N/P and mass-conservation pathways.

### 2.2 Soil-layer mapping

For the specified ABBY configuration, ELM has `nlevsoi=10`, `nlevgrnd=15`, `nlevdecomp=10`, and `nlevdecomp_full=15`. The active decomposition-rate and flux loops operate over `j=1:nlevdecomp`. Some related history arrays are allocated with a 15-layer dimension, but **layers 11–15 are not active decomposition layers**. The prescribed EFC forcing therefore covers exactly ten layers, without deep-layer extrapolation or a layer-11–15 fallback formula.

### 2.3 EFC forcing specification

**Reference input:** existing EFC comparison NetCDF variable `lignin_mean_minmax(time, soil_layer)` produced by `efc-model-refactor` for ABBY.  
**ELM-compatible product:** `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` (path relative to campaign root).

| Property | Required contract |
|---|---|
| Scalar variable | `efc_lignin_scalar(time, levdcmp)`, dimensionless, `float64` |
| Time coverage | 2019-01-01 through 2024-12-31, 2,190 days |
| Calendar | CF `noleap`, 365 days per year, no February 29 |
| Time coordinate | `days since 2019-01-01 00:00:00`, contiguous day offsets `0..2189` |
| Soil dimension | `levdcmp=10`, layer identifiers `1..10` |
| Depth metadata | `soil_node_depth_cm(levdcmp)` with source-consistent ordering |
| Values | Exactly preserve Option A `lignin_mean_minmax` (no interpolation, clipping, or renormalization) |
| Temporal application | Daily step function, held constant at all subdaily timesteps on the corresponding ELM date |

The ELM interface must check date coverage, layer ordering, value validity, and date-to-record mapping before use; invalid input should fail explicitly rather than silently substitute or interpolate. A resumed model must determine its forcing day from **the current simulation calendar**, not an assumed timestep offset. The implementation should load the small forcing dataset at an appropriate initialization point and avoid I/O in the decomposition hot loop. MPI/thread/device safety and the mapping from site-level values to ELM columns require explicit treatment.

## 3. Model, data, and configuration references

### Source and original control

- **E3SM repository:** `/global/homes/t/tianyihu/E3SM_Hu`; scientific reference branch `v3.1.0-alpha-masterconfig/soil_decomp`; reference revision `c5c57db25b68d8bc87e28f1ff60e6e849939af67`.
- **OLMT repository:** `https://github.com/TianyiHu123/elm-olmt`, branch `pmcpu` (also referred to as `pm-cpu` in earlier project discussions); record the actual revision used for individual builds.
- **Original CIME historical case:** `/global/homes/t/tianyihu/E3SM_Hu/case_run/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC`.
- **Original historical run directory:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run`.
- **Original OLMT configuration:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/config/ABBY_ctrlvertsoc.cfg`.
- **Original baseline SourceMods:** `/global/homes/t/tianyihu/E3SM_Hu/case_run/Scripts/SOIL_project/SourceMods/control/src.elm/` with `CNStateType.F90`, `ColumnDataType.F90`, and `DecompCascadeCNMod.F90`. Their existing vertical-carbon corrections are part of the reference physics and must not be lost.
- **Reference parameter file:** `/global/cfs/cdirs/e3sm/inputdata/lnd/clm2/paramdata/clm_params_c211124.nc`.
- **ABBY domain:** `/pscratch/sd/t/tianyihu/E3SM_out/PTCLM/NEON/CTSM_NEON/ABBY/domain.lnd.1x1pt_ABBY.nc`.
- **ABBY surface dataset:** `/pscratch/sd/t/tianyihu/E3SM_out/PTCLM/NEON/CTSM_NEON/ABBY/surfdata_1x1_NEON_ABBY_hist_2000_c260408.nc`.

### EFC source

- **EFC model development:** `/pscratch/sd/t/tianyihu/efc-model-refactor`.
- **EFC operational products:** `/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/`.
- **Option A source data:** `scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc` beneath that operational directory.

### Campaign-owned reference assets

- **Historical annual-control case:** `case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC`.
- **Annual-control run:** `ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run`.
- **Baseline SourceMods:** `SourceMods/control-baseline/src.elm/`.
- **Reserved EFC SourceMods workspace:** `SourceMods/control-efc/src.elm/` (preserve existing contents until deliberately revised).

Paths are reference identifiers, not a substitute for verifying file presence, checksums, case configuration, and runtime compatibility in a particular execution environment. Protect original controls, validated forcing, original restart sets, and frozen baseline SourceMods against destructive operations. Preserve campaign code and configuration in durable version control because scratch storage is not archival.

## 4. Campaign architecture and workflow requirements

### 4.1 Control reproduction and independent restart

The reference historical control must retain the original scientific configuration and final-spinup initialization while producing annual restart sets across **2019-01-01 through 2025-01-01**. A CIME-cloned case plus an OLMT-style direct Slurm launch is a valid control-reproduction architecture when the executable, SourceMods, input datasets, and namelists are verified equivalent.

A distinct **full-component CIME branch restart** from **2019-01-01** is required to establish exact continuation into the treatment period. That restart must account for ELM, coupler, DATM, relevant ELM history restart files, and date-correct `rpointer.*` entries. `finidat`-only startup is not equivalent to restoring the complete coupled state and cannot replace the exact-continuation test. Restart staging must be non-destructive and case-local. Compare a restarted 2019 control against the corresponding control continuation using aligned model timestamps and scientific state/flux diagnostics.

### 4.2 Reusable OLMT preparation and external initialization

The `pmcpu` OLMT workflow should support two **backward-compatible** capabilities:

1. **Prepare without submission:** generate the standard AD spinup, final spinup, and transient CIME cases; build the shared baseline executable through OLMT's usual first-case build; generate Slurm scripts and serialized case metadata needed by OLMT postprocessing/ensemble tooling; and **submit no jobs**. Creating and building spinup cases does not imply running spinup simulations. Preparation must fail safely on unexpected existing paths or build errors rather than overwrite data or continue with an invalid executable.
2. **External transient initialization:** configure a selected transient case to use an explicitly specified reference restart case, date, and location (initially the 2019 ABBY checkpoint), with the **full branch-restart** behavior verified independently in CIME. The transient must not point to a restart from a newly created but unrun final-spinup case. Restart staging and pointer generation must be explicit, auditable, and suitable for later extension to ensemble-member run directories.

A new **OLMT-generated, freshly built, unmodified control transient** should be able to run from the external 2019 checkpoint using its OLMT-generated Slurm script and reproduce the control continuation within justified numerical criteria. This separates potential restart and compilation issues from subsequent EFC code changes.

The initial OLMT extension targets a single site and single transient. Parameter-specific ensemble restarts, parallel calibration, and surrogate–MCMC integration are **future work** and require a separate scientific design, especially because a shared 2019 checkpoint does not represent parameter-specific equilibrated spinup states.

### 4.3 EFC reader, build integration, and case isolation

The EFC module should have an explicit default-OFF enable control and a forcing-file path; configuration may use ELM's native namelist mechanism or a validated standalone namelist according to the source/build constraints. The implementation must preserve the existing three SourceMods files and correctly register any additional Fortran module in the E3SM build system. EFC-enabled cases require an independently compiled executable; neither the original executable nor the frozen control build should be overwritten.

Case, build, run, data, and analysis outputs must occupy distinct campaign-owned directories. In particular, the annual control, independent restart validation, OLMT-generated baseline, and EFC treatment must not share writable run/build directories. Default-OFF and treatment runs must be reproducibly configured from the same reference 2019 state.

### 4.4 Infrastructure issues outside this scientific integration

The Perlmutter/CIME machine environment may produce module-unload warnings from the `pm-cpu` machine configuration. **General cleanup of `config_machines.xml`, module unload/load policies, or an OLMT environment-mode redesign is an independent infrastructure task**, not a feature of the OLMT prepare-only/external-restart extensions. Use a demonstrably working environment for validation and separately investigate genuine compiler or dynamic-library failures; do not conflate benign warnings with failed runtime initialization.

## 5. Scientific evaluation and durable quality requirements

The campaign's validation strategy is to establish a reference baseline before introducing EFC, then isolate the EFC intervention from all other changes:

- **Source/input equivalence:** record source revisions, compiler/toolchain, executable hashes, original/baseline SourceMods hashes, key case XML/namelists, forcing, parameter, surface/domain files, and restart provenance.
- **Temporal integrity:** compare decoded `noleap` timestamps and complete record coverage; examine first/last model steps, year changes, and the 2020/2024 February transitions without a leap day.
- **Restart integrity:** verify complete component restart sets and pointer files, demonstrate independent full-state continuation, and compare end-of-year scientific restart states rather than requiring binary NetCDF-file identity.
- **Control regression:** with EFC OFF, reproduce the relevant control state and flux variables after introducing new code; prefer elementwise equality when the binary and configuration permit it, otherwise quantify and justify deviations.
- **Intervention specificity:** EFC ON must change only the intended `i_litr3` multiplier. Verify the applied layer/day scalar, `K_LITR3`, unchanged `K_LITR1/2` and original `T_SCALAR/W_SCALAR` diagnostics, with appropriate tolerance for downstream state feedback.
- **Biogeochemical integrity:** check carbon/nitrogen consistency, transfer accounting, decomposition fluxes, missing values, and unexpected pool changes; preserve oxygen and depth effects.
- **Response interpretation:** evaluate `LITR3C`, `LITR3_HR`, `HR`/soil respiration, `TOTSOMC`, `TOTSOMN`, `TSOI`, `H2OSOI`, and other available relevant pools/fluxes. Distinguish direct rate changes from accumulated pool feedback and the limitations of offline, retrospectively normalized forcing.
- **Reproducible execution:** keep scripts, config snapshots, job and validation evidence in `scripts/` and `log/`; run simulations through the scheduler; do not modify accepted controls or delete intermediate restart files.

## 6. High-level workstreams

The campaign is organized into the following logical workstreams, which define **dependencies and scope, not completion status**:

| Workstream | Enduring output or purpose |
|---|---|
| Source and input audit | Pin scientific source, baseline configuration, restart conventions, and EFC data provenance |
| EFC forcing preparation | Produce a validated ten-layer, 2,190-day no-leap Option A NetCDF |
| Annual-control reproduction | Preserve a scientifically equivalent 2018–2024 control and annual full-component restart sets |
| Restart and OLMT workflow validation | Verify independent 2019 branch continuation; introduce OLMT prepare-only/external-initialization support; validate a fresh OLMT baseline build |
| EFC Fortran integration | Implement the opt-in reader and lignin-only decomposition substitution |
| Regression and pilot tests | Establish EFC-OFF equivalence and diagnose short EFC-ON runs |
| Historical sensitivity analysis | Quantify 2019–2024 EFC effects relative to the paired control |

Implementation status, approval gates, file-level coding instructions, and next actions are intentionally omitted from this document; consult the phase-specific kickoff and `log/` materials instead.

## 7. Plan revision history

This history records **campaign-design changes only**, not execution milestones.

| Version | Date | Design change |
|---|---|---|
| 0.1 | 2026-11-24 | Initial ABBY EFC-lignin offline sensitivity design and experiment boundaries |
| 0.2 | 2026-11-25 | Added independent 2019 branch validation and reusable OLMT prepare-only/external-initialization requirements; separated general CIME environment maintenance |
| 0.3 | 2026-11-25 | Refactored the plan into a stable scientific/architecture reference; removed phase status and operational handoff content without changing experiment scope |
