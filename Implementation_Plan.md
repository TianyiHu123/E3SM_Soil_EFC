# EFC-Lignin Integration into ELM — Campaign Implementation Plan

**Campaign:** Microbial-informed lignin decomposition in vertically resolved ELM soil biogeochemistry  
**Initial site / reference case:** NEON ABBY / `ABBY_ctrlvertsoc`  
**Computing platform:** NERSC Perlmutter CPU  
**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`  
**Document version:** 0.4 · 2026-11-26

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

### 2.4 DATM meteorological-forcing alignment

The atmospheric (DATM) meteorological forcing year and the model initialization date are **distinct controls** and must be configured consistently. `RUN_STARTDATE` (and, for a full branch restart, `RUN_REFDATE`) sets the model's calendar start; the DATM stream `yearAlign`/`yearFirst`/`yearLast` sets which meteorological data year is served for each model year via the stream cycling map `dataYear = yearFirst + modulo(modelYear − yearAlign, nYears)`.

For a **calendar-matched historical transient**, the contract is **model year Y → meteorological data year Y**. With a stream whose first data year is `yearFirst`, this requires `yearAlign = yearFirst`, independent of the transient's start year. The validated ABBY configuration is:

```text
yearAlign = 2018
yearFirst = 2018
yearLast  = 2024
```

which serves 2019→2019 … 2024→2024 for the 2019–2024 transient. Deriving `yearAlign` from the transient start year is incorrect whenever the run starts later than `yearFirst` (it shifts the forcing one or more years early). The case-generation workflow must compute `yearAlign` from the meteorological first year for calendar-matched transients and **validate the expected model-year→data-year mapping before simulation**, failing explicitly if calendar-matched forcing cannot be achieved with the available data. The deliberate multi-year forcing **cycling** used by AD/final spinup is a separate, intended mode and must be preserved.

## 3. Model, data, and configuration references

### Source and original control

- **E3SM repository:** `/global/homes/t/tianyihu/E3SM_Hu`; scientific reference branch `v3.1.0-alpha-masterconfig/soil_decomp`; reference revision `c5c57db25b68d8bc87e28f1ff60e6e849939af67`.
- **OLMT repository:** case generation, external initialization, DATM forcing alignment, and ensemble infrastructure. Campaign development worktree `/pscratch/sd/t/tianyihu/elm-olmt-efc`, branch `feature/pmcpu-efc` (derived from `pmcpu`); record the actual revision used for individual builds. The DATM forcing-alignment correction (see §2.4) lives on this branch.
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
- **Accepted EFC-OFF operational control (`efc_control`):** `case/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC` (run `ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run`). The designated EFC-OFF scientific reference (see §4.4).
- **Validated EFC forcing:** `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`.
- **Baseline SourceMods:** `SourceMods/control-baseline/src.elm/` (frozen).
- **Reserved EFC SourceMods workspace:** `SourceMods/control-efc/src.elm/` (preserve existing contents until deliberately revised).
- **Curated OLMT configuration snapshots:** `configs/`.

Two accepted scientific references coexist:
- the **`efc_control`** (startup-from-2019-restart, corrected forcing alignment, baseline SourceMods) is the **operational EFC-OFF reference** for the EFC intervention regression;
- the **original Phase-03 continuous control** `ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` (2018–2024) remains the independent reference for hydrothermal and BGC consistency.

Paths are reference identifiers, not a substitute for verifying file presence, checksums, case configuration, and runtime compatibility in a particular execution environment. Protect original controls, validated forcing, original restart sets, and frozen baseline SourceMods against destructive operations. Preserve campaign code and configuration in durable version control because scratch storage is not archival.

## 4. Campaign architecture and workflow requirements

### 4.1 Control reproduction and branch-restart validation (reference method)

The reference historical control retains the original scientific configuration and final-spinup initialization while producing annual restart sets across **2019-01-01 through 2025-01-01**. A CIME-cloned case plus an OLMT-style direct Slurm launch is a valid control-reproduction architecture when the executable, SourceMods, input datasets, and namelists are verified equivalent.

A **full-component CIME branch restart** from **2019-01-01** is retained as the **exact-continuation validation method**. A correctly configured branch restart (restoring ELM, coupler, DATM, the relevant ELM history restart files, and date-correct `rpointer.*`, with the startup `finidat` cleared so ELM uses `nrevsn`) reproduces the original control **bitwise**; this was demonstrated and used to attribute later differences. The branch restart remains the authoritative exact-continuation reference, but it is **not** the production initialization method (see §4.2). Restart staging must be non-destructive and case-local. Compare a restarted 2019 control against the corresponding control continuation using aligned model timestamps (decoded `time_bounds`) and scientific state/flux diagnostics.

### 4.2 Production initialization: startup-from-`finidat` via OLMT prepare-only

The validated **production** initialization for the treatment and its matched baseline is **startup-from-`finidat`**, not a full branch restart:

- `RUN_TYPE=startup`;
- the accepted 2019-01-01 ELM restart supplied through `finidat` (ELM land state only);
- explicit transient start date `RUN_STARTDATE=2019-01-01`, `STOP_N` covering 2019–2024;
- **no runtime dependency** on newly generated AD/final spinup cases (no initialization or scheduler dependency on unrun spinups);
- consistency checks relaxed as in the accepted control (`check_finidat_*_consistency=.false.`);
- CIME case creation and executable preparation via OLMT **`--prepare-only`** (build the shared baseline executable from the AD case; generate Slurm scripts and serialized case metadata; submit no jobs).

Startup-from-`finidat` restores only the ELM land state, so it incurs a small, bounded **first-year startup transient** relative to a full continuation (surface soil temperature/moisture spin-up that damps within days and converges thereafter); this is accepted and quantified in the `efc_control` validation. The production workflow therefore does **not** require full coupler/DATM branch-restart staging. The distinction between **startup initialization** (production) and **full branch restart** (exact-continuation validation, §4.1) must remain explicit; the two are not interchangeable for bitwise-continuation claims.

The OLMT `feature/pmcpu-efc` workflow provides the backward-compatible capabilities this depends on: **prepare-without-submission** (`--prepare-only`), **external startup `finidat` initialization** for the transient stage (independent of spinup execution), and the **corrected DATM forcing-year alignment** of §2.4. Preparation must fail safely on unexpected existing paths or build errors. The initial scope is a single site and single transient; parameter-specific ensemble restarts, parallel calibration, and surrogate–MCMC integration are **future work** requiring separate design (a shared 2019 checkpoint does not represent parameter-specific equilibrated spinup states).

### 4.3 EFC reader, build integration, and case isolation

The EFC module should have an explicit default-OFF enable control and a forcing-file path; configuration may use ELM's native namelist mechanism or a validated standalone namelist according to the source/build constraints. The implementation must preserve the existing three SourceMods files and correctly register any additional Fortran module in the E3SM build system. EFC-enabled cases require an independently compiled executable; neither the original executable nor the frozen control build should be overwritten.

Case, build, run, data, and analysis outputs must occupy distinct campaign-owned directories. In particular, the annual control, branch-restart validation, OLMT-generated baseline, and EFC treatment must not share writable run/build directories. Default-OFF and treatment runs must be reproducibly configured from the same reference 2019 state.

### 4.4 Accepted EFC-OFF control and required EFC-OFF equivalence

The operational EFC-OFF reference is the accepted control `ABBY_efc_control_I20TRCNPRDCTCBC`, produced with the corrected OLMT forcing alignment (§2.4), startup initialization from the accepted 2019 ELM restart (§4.2), **baseline SourceMods with no EFC changes**, and a six-year historical simulation (2019–2024). Its case/run/executable and the 2025-01-01 restart are preserved as immutable scientific reference artifacts. The original Phase-03 continuous control is retained independently for hydrothermal/BGC consistency.

The EFC intervention must be isolated by a staged equivalence protocol:

1. Build the **EFC-capable** executable (campaign SourceMods, §4.3).
2. Run it with **EFC disabled**, using the **same** external 2019 restart, forcing, inputs, corrected DATM alignment, and startup initialization as the accepted `efc_control`.
3. Demonstrate **equivalence to the accepted `efc_control`** — ideally bitwise where the build permits — before interpreting any EFC effect. This confirms that adding the EFC-capable source with the feature off changes nothing.
4. Only then enable EFC and evaluate **EFC-ON against the matched EFC-OFF** simulation.

EFC-ON must **not** be attributed by direct comparison against an initialization- or forcing-mismatched control. Because the matched EFC-OFF and EFC-ON share the same startup transient (§4.2), that transient cancels in the ON−OFF difference, leaving the lignin intervention as the attributable signal.

### 4.5 Repository separation of responsibilities

- **`E3SM_Hu`** — the accepted E3SM/ELM source revision; unchanged unless an explicitly approved build constraint requires otherwise.
- **`elm-olmt`** (worktree `elm-olmt-efc`, branch `feature/pmcpu-efc`) — model case generation, external startup initialization, DATM forcing alignment, and ensemble infrastructure.
- **`NEON_ctrlvertc_efc`** (this campaign repository) — campaign-specific SourceMods, forcing products, configuration snapshots, scripts, scientific documentation, and validation results.

EFC scientific changes are implemented **through campaign-owned SourceMods** (`SourceMods/control-efc/src.elm/`), keeping `E3SM_Hu` unchanged. Any unavoidable native-build dependency on `E3SM_Hu` must be documented and approved rather than silently introduced.

### 4.6 Infrastructure issues outside this scientific integration

The Perlmutter/CIME machine environment may produce module-unload warnings from the `pm-cpu` machine configuration. **General cleanup of `config_machines.xml`, module unload/load policies, or an OLMT environment-mode redesign is an independent infrastructure task**, not a feature of the OLMT prepare-only/external-restart extensions. Use a demonstrably working environment for validation and separately investigate genuine compiler or dynamic-library failures; do not conflate benign warnings with failed runtime initialization.

## 5. Scientific evaluation and durable quality requirements

The campaign's validation strategy is to establish a reference baseline before introducing EFC, then isolate the EFC intervention from all other changes:

- **Source/input equivalence:** record source revisions, compiler/toolchain, executable hashes, original/baseline SourceMods hashes, key case XML/namelists, forcing, parameter, surface/domain files, and restart provenance.
- **Temporal integrity:** compare decoded `noleap` timestamps and complete record coverage; examine first/last model steps, year changes, and the 2020/2024 February transitions without a leap day.
- **Restart integrity:** verify complete component restart sets and pointer files, demonstrate independent full-state continuation, and compare end-of-year scientific restart states rather than requiring binary NetCDF-file identity.
- **Control regression (EFC-OFF equivalence):** with EFC OFF, the EFC-capable build must reproduce the accepted `efc_control` from the same 2019 restart, forcing, corrected DATM alignment, and startup initialization; prefer elementwise (bitwise) equality where the binary and configuration permit it, otherwise quantify and justify deviations. This precedes any EFC-ON interpretation (§4.4).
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
| Restart and OLMT workflow validation | Retain full 2019 branch restart as the exact-continuation reference; provide OLMT prepare-only/external startup-`finidat` initialization with corrected DATM alignment; validate a fresh OLMT baseline build |
| EFC-OFF operational control | Produce and preserve the accepted startup-initialized `efc_control` (2019–2024) as the EFC-OFF reference |
| EFC Fortran integration | Implement the opt-in reader and lignin-only decomposition substitution in campaign SourceMods |
| Regression and pilot tests | Establish EFC-OFF equivalence to `efc_control`, then diagnose short EFC-ON runs |
| Historical sensitivity analysis | Quantify 2019–2024 EFC effects relative to the paired control |

Implementation status, approval gates, file-level coding instructions, and next actions are intentionally omitted from this document; consult the phase-specific kickoff and `log/` materials instead.

## 7. Plan revision history

This history records **campaign-design changes only**, not execution milestones.

| Version | Date | Design change |
|---|---|---|
| 0.1 | 2026-11-24 | Initial ABBY EFC-lignin offline sensitivity design and experiment boundaries |
| 0.2 | 2026-11-25 | Added independent 2019 branch validation and reusable OLMT prepare-only/external-initialization requirements; separated general CIME environment maintenance |
| 0.3 | 2026-11-25 | Refactored the plan into a stable scientific/architecture reference; removed phase status and operational handoff content without changing experiment scope |
| 0.4 | 2026-11-26 | Adopted the validated campaign architecture: retained the full CIME branch restart as the exact-continuation validation method (§4.1) while making startup-from-`finidat` via OLMT `--prepare-only` the production initialization (§4.2); added the DATM forcing-year alignment contract `yearAlign=yearFirst` for calendar-matched transients with pre-run mapping validation (§2.4); designated the Phase-03B-F4 `ABBY_efc_control_I20TRCNPRDCTCBC` as the operational EFC-OFF reference and required staged EFC-OFF equivalence before EFC-ON attribution (§4.4); documented `E3SM_Hu`/`elm-olmt`/campaign repository separation with EFC via campaign SourceMods (§4.5). Scientific contracts (lignin-only intervention, Option A forcing, ten active layers, daily no-leap forcing, C/N/P accounting, diagnostics) unchanged. |
